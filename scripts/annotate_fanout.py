#!/usr/bin/env python3
"""scripts/annotate_fanout.py — fan the T-383 gold-set bundles out to ONE declared free-tier seat.

WHY THIS EXISTS (2026-11-24, owner word: *"we have 3 free tier api ... fan them out for this task ... do it here"*).
The gold set had two independent annotators per bundle (Claude 40/40 + ChatGPT 40/40) and three declared free-tier
rungs sitting unused, because nothing in the tree could hand a bundle to them: `scripts/cloud_route_health.py` is
written for a TOOL-CALL probe, not for a 2 500-token reading task, and a hand-typed curl loop is what produces
unlabelled artifacts.

WHAT IT GUARANTEES, and each one is a defect it was written to avoid:
  * ONE BUNDLE, ONE REQUEST. MEASURED 2026-11-24 against the real accounts: Groq's free tier refuses a 26 k-token
    pack outright (`HTTP 413`, "Limit 8000 TPM"), Z.AI answers a 16-token probe in 1.5 s and the same pack with
    `HTTP 429` in 0.4 s, and one bundle costs ~6 k tokens on Groq. So the unit of work is the BUNDLE, never the pack.
  * THE SEAT IS THE MODEL, NOT THE PACK. Every row of one model goes to ONE file (`<seat>.jsonl`), because the
    verifier treats a FILE as one annotator; three pack files of the same model would compute meaningless agreement.
  * NO UNPARSED OBJECT EVER REACHES THE FILE. The reply is scanned with a brace counter (a truncated object is
    DROPPED, never repaired by guesswork) and the content field falls back to `reasoning_content`, because two of
    these routes put the whole answer in the reasoning channel on a small `max_tokens`.
  * RESUMABLE. Bundles already present in the seat file are skipped, so a 429 storm costs the bundles it hit and
    nothing else — a partial run is a smaller run, never a corrupted one.
  * DECLARED, NOT TYPED. The endpoint and the key NAME come from `config/escalation_policy.yaml#free_cloud_ladder`
    and the value from goose's ONE secret store (`security find-generic-password`), never a literal (C12/BUG-1229).

USAGE
  python3 scripts/annotate_fanout.py --seat zai_glm45_005 --tier F2_zai_glm_flash --model glm-4.5-flash
  python3 scripts/annotate_fanout.py --seat groq_005 --tier F0_groq_free --model openai/gpt-oss-120b \
      --min-interval 22 --concurrency 1 --max-tokens 4096
  python3 scripts/annotate_fanout.py --seat x --tier ... --model ... --only 12164,13935 --dry-run

EXIT: 0 every requested bundle is in the seat file | 1 at least one is missing (the file still holds what worked).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
from lib import yaml_fast  # noqa: E402, I001 - the ONE YAML entry point (C parser when libyaml exists)

from pipeline.io_guard import safe_write  # noqa: E402, I001 - C6: the repo's ONE writer rule

BUNDLES = ROOT / "governance" / "evidence" / "annotator_bundles_txt"
SEATS = ROOT / "governance" / "evidence" / "s2_annotations"
LADDER = ROOT / "config" / "escalation_policy.yaml"
#: R7: generation is temperature 0.0 everywhere. Declared once here because an HTTP payload is not a config surface
#: the repo registers — but the VALUE is the rule's, not this script's invention.
TEMPERATURE = 0.0
#: Answered-but-empty and refused-but-retryable are different states; only these HTTP codes are worth retrying.
RETRY_CODES = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})


def tier(base: str) -> dict[str, Any]:
    """Return the declared ladder rung with this id, failing closed when the declaration or its key name is absent."""
    doc = yaml_fast.load(LADDER)
    for row in ((doc.get("free_cloud_ladder") or {}).get("tiers") or []):
        if str(row.get("id")) == base:
            if not row.get("base_url") or not row.get("api_key_env"):
                raise SystemExit(f"annotate_fanout: tier {base!r} declares no base_url/api_key_env "
                                 f"(config/escalation_policy.yaml#free_cloud_ladder) - C12/C16")
            return row
    raise SystemExit(f"annotate_fanout: no declared tier with id {base!r} in config/escalation_policy.yaml")


def secrets() -> dict[str, str]:
    """Read goose's ONE secret store (BUG-1229): the credential never comes from a file or a literal."""
    proc = subprocess.run(["security", "find-generic-password", "-s", "goose", "-a", "secrets", "-w"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"annotate_fanout: the secret store did not resolve (rc={proc.returncode}) - C16")
    return json.loads(proc.stdout)


def objects(text: str) -> list[dict[str, Any]]:
    """Return every COMPLETE top-level JSON object in `text` that carries a cluster_id; drop truncated ones.

    A brace counter, not a regex: a quote may contain braces, and a truncated object must be DROPPED rather than
    half-swallowed (the 2026-11-24 run lost `cluster_28353` exactly this way, and a silent partial would have been
    a fabricated principle in the answer key).
    """
    found: list[dict[str, Any]] = []
    depth = 0
    start: int | None = None
    in_string = False
    escaped = False
    for index, char in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    parsed = json.loads(text[start:index + 1])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, dict) and parsed.get("cluster_id"):
                    found.append(parsed)
                start = None
        if depth < 0:  # an unbalanced close means the stream is not what we think; stop rather than guess
            depth = 0
            start = None
    return found


def ask(url: str, key: str, model: str, prompt: str, max_tokens: int, timeout: int) -> tuple[int, str, float]:
    """POST one completion. Returns (http_status, body, seconds); never raises for an HTTP fault."""
    payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
               "temperature": TEMPERATURE, "max_tokens": max_tokens, "stream": False}
    request = urllib.request.Request(
        url.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": "maxwell-annotate-fanout/1"})
    began = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return int(response.status), response.read().decode(), round(time.time() - began, 1)
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode(), round(time.time() - began, 1)
    except Exception as exc:  # noqa: BLE001 - a transport fault is a fact about the route, reported not raised
        return -1, repr(exc), round(time.time() - began, 1)


def key_of(cluster_id: str) -> str:
    """Return the NUMBER of a cluster id, so `cluster_25732`, `cluster_25732_s20` and `25732` are one key.

    MEASURED 2026-11-24: two of the forty bundles are emitted with an `_sNN` suffix and every seat echoes it, so an
    exact-string key loses those two bundles and the seat file silently rewrites itself smaller.
    """
    digits = re.findall(r"\d+", str(cluster_id))
    return digits[0] if digits else ""


def bundle_files() -> dict[str, Path]:
    """Return {cluster_number: path} for every bundle on disk, keyed by the NUMBER so an `_sNN` suffix cannot miss."""
    out: dict[str, Path] = {}
    for path in sorted(BUNDLES.glob("bundle_*.txt")):
        number = path.stem.split("cluster_")[-1].split("_")[0]
        out[number] = path
    return out


def main(argv: list[str] | None = None) -> int:
    """Run the fan-out for one seat, resuming whatever the seat file already holds."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seat", required=True, help="output file stem under governance/evidence/s2_annotations/")
    ap.add_argument("--tier", required=True, help="declared ladder tier id, e.g. F2_zai_glm_flash")
    ap.add_argument("--model", required=True, help="model id as the route spells it")
    ap.add_argument("--only", default="", help="comma-separated cluster numbers to run (default: every bundle)")
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--min-interval", type=float, default=0.0, help="seconds between request starts (TPM pacing)")
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--retries", type=int, default=4)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    row = tier(args.tier)
    key = secrets().get(str(row["api_key_env"]), "")
    if not key:
        raise SystemExit(f"annotate_fanout: {row['api_key_env']} is absent from the secret store - C16")
    files = bundle_files()
    wanted = [c.strip() for c in args.only.split(",") if c.strip()] or sorted(files)

    out_path = SEATS / f"{args.seat}.jsonl"
    have: dict[str, dict[str, Any]] = {}
    if out_path.exists():
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row_obj = json.loads(line)
                have[str(row_obj["cluster_id"])] = row_obj
    covered = {key_of(i) for i in have}
    todo = [c for c in wanted if c not in covered]
    print(f"annotate_fanout: seat={args.seat} tier={args.tier} model={args.model} "
          f"have={len(have)} wanted={len(wanted)} todo={len(todo)}")
    if args.dry_run:
        print("  dry-run: would request " + ", ".join(todo[:12]) + ("..." if len(todo) > 12 else ""))
        return 0

    results: dict[str, dict[str, Any]] = dict(have)
    state: list[str] = []
    lock = threading.Lock()

    def persist() -> None:
        """Write the seat file after EVERY success (C6 safe_write), so a timeout costs one bundle, never the run."""
        with lock:
            ordered_now = [results[k] for k in sorted(results, key=key_of)]
            safe_write(out_path, "".join(json.dumps(o, ensure_ascii=False) + "\n" for o in ordered_now))

    def one(number: str) -> None:
        prompt = files[number].read_text(encoding="utf-8")
        for attempt in range(args.retries + 1):
            status, body, took = ask(str(row["base_url"]), key, args.model, prompt, args.max_tokens, args.timeout)
            if status == 200:
                try:
                    payload = json.loads(body)
                    message = payload["choices"][0]["message"]
                except (json.JSONDecodeError, KeyError, IndexError):
                    state.append(f"  !!  cluster_{number}: 200 with an unreadable envelope ({took}s)")
                    return
                text = message.get("content") or message.get("reasoning_content") or ""
                got = objects(text)
                if not got:
                    state.append(f"  !!  cluster_{number}: 200 but no complete object "
                                 f"(finish={payload['choices'][0].get('finish_reason')}, {len(text)} chars)")
                    return
                results[str(got[0]["cluster_id"])] = got[0]
                persist()
                state.append(f"  ok  cluster_{number}: {len(got[0].get('principles') or [])} principle(s) "
                             f"({took}s, {len(text)} chars)")
                return
            if status in RETRY_CODES and attempt < args.retries:
                time.sleep(min(30.0, 4.0 * (attempt + 1)))
                continue
            state.append(f"  !!  cluster_{number}: HTTP {status} {body[:120]}")
            return

    with ThreadPoolExecutor(args.concurrency) as pool:
        for number in todo:
            pool.submit(one, number)
            if args.min_interval:
                time.sleep(args.min_interval)

    persist()
    ordered = [results[k] for k in sorted(results, key=key_of)]
    for line in sorted(state):
        print(line)
    covered_final = {key_of(i) for i in results}
    missing = [c for c in wanted if c not in covered_final]
    print(f"annotate_fanout: {len(results)}/{len(wanted)} bundle(s) in {out_path.relative_to(ROOT)} "
          f"({sum(len(o.get('principles') or []) for o in ordered)} principles), missing={missing}")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
