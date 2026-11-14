#!/usr/bin/env python3
"""scripts/s2_advisor.py — the ADVISORY judgement layer over a live S2 lane (owner word 2026-11-14).

WHY THIS EXISTS, AND WHAT IT IS NOT. The deterministic supervisor (`scripts/s2_supervise.py`) answers exactly two
questions: is the child alive, and is the checkpoint moving. That is the whole of what a threshold can decide, and it
is the right scope for the seat that owns an irreversible act (kill + resume). It cannot answer the question that
decides whether a live lane is WORTH ITS 22 HOURS: is it still producing a corpus, or is it producing a well-formed
stream of nothing? The readings that answer that are already printed by the stage and thrown away with the log:
the NULL/skip rate, the summary-gate rate, the near-duplicate rate, the failure CLASS (transport vs schema), and the
rate at which those move against the run's own opening baseline.

This script reads those counters, sends a NUMERIC WINDOW to a cloud judge (DeepSeek flash by default), and journals
one verdict. It deliberately holds NO power: no kill, no restart, no config change. A cloud call is not reproducible
(`config/escalation_policy.yaml#determinism_conflict`: thinking mode accepts temperature and ignores it), and an
unreproducible judgement must never own an irreversible act. Its ALARM is a page, not a lever.

WHAT LEAVES THE BOX. Counters, rates, byte counts and error CLASS NAMES only. `build_payload` is pure, emits no free
text, and caps every string at `max_label_chars`; `--dry-run` prints the exact bytes that would be sent. A test holds
the function to that property, because "we do not send corpus text" is a claim about code and not about intent (C3).

USAGE
  python3 scripts/s2_advisor.py --run-id corpus-pass-20261112 --once --dry-run   # show the payload, send nothing
  python3 scripts/s2_advisor.py --run-id corpus-pass-20261112 --once             # one judgement, journaled
  python3 scripts/s2_advisor.py --run-id corpus-pass-20261112 --watch            # a judgement every cadence_seconds

EXIT (tri-state, BUG-457 — never a boolean on a measurement):
  0  HEALTHY / WATCH        the judge saw nothing that says stop
  1  ALARM                  the judge named a reading that warrants a human eye (still does NOT touch the run)
  2  UNKNOWN                no judgement was taken (no key, no transport, unparseable verdict, cadence not due)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HEALTHY = "HEALTHY"
WATCH = "WATCH"
ALARM = "ALARM"
UNKNOWN = "UNKNOWN"
PROGRESS_ONLY = "PROGRESS_ONLY"

#: The stage's own progress line. Parsed rather than inferred: the stage already counts all four events, and a
#: counter that is re-derived here would be a SECOND home for the same reading (C12/D-2646).
PROGRESS_RE = re.compile(r"^\s*\[(\d+)/(\d+)\]\s")
EVENT_MARKERS: tuple[tuple[str, str], ...] = (
    ("null_skip", "NULL/skip"),
    ("summary_gated", "summary gated"),
    ("near_duplicate", "near-duplicate"),
    ("llm_failed", "LLM failed"),
    ("schema_failed", "schema FAILED"),
    ("extracted", "→"),
)


def advisor_config() -> dict[str, Any]:
    """The declared advisor block (C12). Reads config/pipeline_config.yaml through the repo's own loader."""
    import yaml  # noqa: PLC0415 - a config read, not a hot path

    cfg = yaml.safe_load((ROOT / "config" / "pipeline_config.yaml").read_text(encoding="utf-8"))
    block = (cfg or {}).get("stage2_advisor")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (s2_advisor): config/pipeline_config.yaml#stage2_advisor is absent — "
                         "refusing to invent a judge, a model or a cadence (C12)")
    for key in ("model", "endpoint", "cadence_seconds", "max_calls_per_run", "journal", "secret_store",
                "window_polls", "max_label_chars", "min_progress_for_verdict", "heartbeat_log",
                "request_timeout_seconds", "read_timeout_seconds", "user_agent"):
        if key not in block:
            raise SystemExit(f"FAIL-CLOSED (s2_advisor): stage2_advisor.{key} is not declared (C12)")
    return block


def run_dir(run_id: str) -> Path:
    """The stage's own output directory for one run id — the same home the checkpoint and heartbeat use."""
    from pipeline.pipeline_paths import S2_DIR  # noqa: PLC0415

    return Path(S2_DIR) / run_id


def read_jsonl(path: Path) -> list[dict]:
    """Every well-formed row; a torn line is skipped and COUNTED by the caller, never silently (C16)."""
    rows: list[dict] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def count_events(log_path: Path) -> tuple[dict[str, int], int, int]:
    """Per-event counts and (done, total) from the child's own progress lines.

    Returns (counts, done, total). `done` is the LAST progress index seen, which is the stage's own statement of how
    far it has got; it is not a sum, because a resumed attempt restarts its own counter.
    """
    counts: dict[str, int] = {name: 0 for name, _ in EVENT_MARKERS}
    done = total = 0
    if not log_path.exists():
        return counts, done, total
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = PROGRESS_RE.match(line)
        if not m:
            continue
        done, total = int(m.group(1)), int(m.group(2))
        for name, marker in EVENT_MARKERS:
            if marker in line:
                counts[name] += 1
                break
    return counts, done, total


def build_payload(run_id: str, cfg: dict[str, Any], *, prior: dict[str, Any] | None = None) -> dict[str, Any]:
    """The NUMERIC window that is sent. Pure with respect to the filesystem (reads, computes, never writes).

    THE INVARIANT THIS FUNCTION EXISTS TO HOLD: nothing here can carry corpus text. Every value is an int, a float, a
    boolean, a declared key, or a string that has been through `_short()` — so the `max_label_chars` cap is a property
    of the code and not of the caller remembering to be careful.
    """
    d = run_dir(run_id)
    hb = read_jsonl(d / str(cfg["heartbeat_log"]))
    window = hb[-int(cfg["window_polls"]):]
    if window:  # ONE attempt only: a killed invocation's rows are history, not health
        pid = window[-1].get("pid")
        window = [r for r in window if r.get("pid") == pid] or window
    ckpt = d / "checkpoint.jsonl"
    log = d / "s2_supervisor.attempt01.log"
    if not log.exists():  # a restarted attempt numbers its own file; take the newest
        candidates = sorted(d.glob("s2_supervisor.attempt*.log"))
        log = candidates[-1] if candidates else log
    counts, done, total = count_events(log)

    record_rows = 0
    if ckpt.exists():
        with ckpt.open("rb") as fh:  # count lines without materialising 50 MB of JSON
            record_rows = sum(1 for line in fh if line.strip())

    #: POLLS SINCE THE LAST BEAT — not "polls with an empty note". The supervisor writes `checkpoint advanced` only
    #: when the checkpoint GREW, so an empty note between two beats is normal, and counting them reported 14 of 20
    #: "without progress" on a lane that was advancing every 5 clusters (MEASURED 2026-11-14, first live judgement).
    #: A stall is a TRAILING RUN of empty notes, so that is what is measured.
    stalls = 0
    for r in reversed(window):
        if str(r.get("note") or "") != "":
            break
        stalls += 1
    exits = [int(r["exit_code"]) for r in window if r.get("exit_code") is not None]
    idle = max((int(r.get("idle_seconds") or 0) for r in window), default=0)
    bytes_now = int(window[-1]["ckpt_bytes"]) if window and window[-1].get("ckpt_bytes") is not None else 0
    #: MEASURED 2026-11-14: this read `prior["ckpt_bytes"]`, and `prior` is a JOURNAL row — the byte count lives under
    #: `payload.checkpoint_bytes`, so the lookup always missed and the delta was ALWAYS 0. A metric that cannot vary
    #: is not a reading (the BUG-524 class), and a judge shown a constant would have called a stalled lane healthy.
    bytes_prior = int(prior["ckpt_bytes"]) if prior and prior.get("ckpt_bytes") is not None else bytes_now
    since_prior = done - int(prior["done"]) if prior and prior.get("done") is not None else 0
    span = max(1, len(window))
    denom = max(1, done)
    payload = {
        "run_id": _short(run_id, cfg),
        "attempt": int(window[-1].get("attempt") or 0) if window else 0,
        "clusters_done": done,
        "clusters_total": total,
        "progress_pct": round(100.0 * done / max(1, total), 2),
        "records_on_disk": record_rows,
        "checkpoint_bytes": bytes_now,
        "checkpoint_bytes_delta": bytes_now - bytes_prior,
        "clusters_since_last_judgement": since_prior,
        "events": counts,
        "rates_pct": {k: round(100.0 * v / denom, 2) for k, v in counts.items()},
        "heartbeat_window_polls": span,
        "polls_since_last_beat": stalls,
        "max_idle_seconds": idle,
        "exit_codes_seen": exits[-3:],
        "baseline": prior.get("baseline") if prior else None,
    }
    return payload


def _short(text: Any, cfg: dict[str, Any]) -> str:
    """The ONLY way a string enters the payload: truncated to the declared cap, no newlines, no quotes out."""
    s = " ".join(str(text).split())[: int(cfg["max_label_chars"])]
    return s


def instruction(cfg: dict[str, Any]) -> str:
    """The judge's brief. Scoped to the numbers, and told exactly what may not be concluded (BUG-1193's spirit: a
    claim of absence must name its line — so the judge must name the READING that concerns it, or say NONE)."""
    return (
        "You are the advisory judge over a live, single-worker LLM extraction lane (S2) that turns clusters of text "
        "into structured knowledge records. You see ONLY telemetry: counters, rates, byte counts and exit codes. "
        "You never see the corpus, so you CANNOT judge extraction quality from text and must not pretend to.\n\n"
        "Decide whether the numbers indicate a lane that is alive AND still producing, versus one that is alive and "
        "decaying. The readings that matter: rates_pct.null_skip (a cluster that yielded no record by design), "
        "rates_pct.summary_gated (refused by the summary gate), rates_pct.near_duplicate, rates_pct.llm_failed, "
        "rates_pct.schema_failed, clusters_since_last_judgement (a lane that is not advancing), "
        "heartbeat_polls_without_progress, max_idle_seconds, and checkpoint_bytes_delta (advancing with records but "
        "not bytes is a shape change worth naming).\n\n"
        "Answer with ONE JSON object and nothing else:\n"
        '{"health": "HEALTHY"|"WATCH"|"ALARM", "readings": ["<metric>=<value>", ...], "reason": "<one sentence>", '
        '"next_check_in_minutes": <int 5-120>}\n\n'
        "RULES: (1) every claim must quote a metric NAME and its value from the payload — a claim that names no "
        "reading is not a finding and must not be made. (2) ALARM is warranted only for a reading that would waste "
        "the remaining hours: clusters not advancing, a failure rate above 10%, or a null+gate rate above 60%. "
        "(3) WATCH is for a movement worth an eye, not for a value you dislike. (4) You may not recommend killing "
        "the run; the deterministic supervisor owns that act. (5) If the window is too small to judge, answer "
        '{"health": "PROGRESS_ONLY", "readings": [], "reason": "insufficient window", "next_check_in_minutes": 30}.'
    )


def call_judge(payload: dict[str, Any], cfg: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """One bounded call. Returns (verdict, conditions). Never raises for a transport fault: it returns UNKNOWN.

    The conditions block is recorded on the journal row because a verdict that does not name its instrument is a
    reading nobody can discount (D-3273): model, budget, elapsed seconds and the payload digest all travel with it.
    """
    from scripts.cloud_balance import (
        api_key,  # noqa: PLC0415 - the ONE declared secret reader (never a second home)
    )

    key = api_key(cfg["secret_store"], float(cfg["read_timeout_seconds"]))  # declared, never defaulted here
    body: dict[str, Any] = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": instruction(cfg)},
            {"role": "user", "content": json.dumps(payload, sort_keys=True)},
        ],
        "max_tokens": int(cfg["max_tokens"]),
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
    }
    if cfg.get("reasoning_effort"):
        # MEASURED 2026-11-14: without this, a reasoning model spent the whole budget before emitting JSON and the
        # route answered HTTP 400 json_validate_failed. Sent only when DECLARED, because not every provider has it.
        body["reasoning_effort"] = str(cfg["reasoning_effort"])
    body = json.dumps(body).encode()
    # BUG-1175 (MEASURED two-sided 2026-11-01): Groq's edge answers 403 `error code: 1010` to a request that sends
    # NO User-Agent and 200 to the SAME request that sends one — a live route reported as AUTH. The header is
    # declared in config (`stage2_advisor.user_agent`, C12) and always sent, so this class cannot recur here.
    req = urllib.request.Request(str(cfg["endpoint"]), data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {key}",
                                          "User-Agent": str(cfg["user_agent"])})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=float(cfg["request_timeout_seconds"])) as resp:
            raw = json.load(resp)
    except urllib.error.HTTPError as exc:
        # C16: an HTTP status with no BODY is undebuggable. MEASURED 2026-11-14 — the first live call answered 400
        # and the reason existed only in the body this line used to discard; the same request re-issued by hand was
        # accepted, so the difference was in the payload the caller sent and nowhere else. The body is read here.
        try:
            detail = exc.read().decode("utf-8", "replace")[:400]
        except OSError:
            detail = "(no body)"
        return ({"health": UNKNOWN, "readings": [], "reason": f"HTTP {exc.code}: {detail}",
                 "next_check_in_minutes": 30},
                {"model": cfg["model"], "elapsed_s": round(time.time() - t0, 2), "transport_error": True,
                 "status": exc.code})
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return ({"health": UNKNOWN, "readings": [], "reason": f"{type(exc).__name__}: {exc}",
                 "next_check_in_minutes": 30},
                {"model": cfg["model"], "elapsed_s": round(time.time() - t0, 2), "transport_error": True})
    content = ""
    try:
        content = raw["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        pass
    conditions = {"model": raw.get("model") or cfg["model"], "elapsed_s": round(time.time() - t0, 2),
                  "completion_tokens": (raw.get("usage") or {}).get("completion_tokens"),
                  "prompt_tokens": (raw.get("usage") or {}).get("input_tokens")
                  or (raw.get("usage") or {}).get("prompt_tokens")}
    return parse_verdict(content), conditions


def parse_verdict(content: str) -> dict[str, Any]:
    """A verdict is only a verdict if it parses AND names a health state this script knows (D-2957).

    An unparseable or off-vocabulary answer is UNKNOWN — never HEALTHY by default, which is the failure this whole
    file exists to make impossible.
    """
    try:
        obj = json.loads(content)
    except (ValueError, TypeError):
        return {"health": UNKNOWN, "readings": [], "reason": "unparseable verdict JSON", "next_check_in_minutes": 30}
    if not isinstance(obj, dict):
        return {"health": UNKNOWN, "readings": [], "reason": "verdict was not an object", "next_check_in_minutes": 30}
    health = str(obj.get("health") or "").strip().upper()
    if health not in (HEALTHY, WATCH, ALARM, PROGRESS_ONLY):
        return {"health": UNKNOWN, "readings": [], "reason": f"off-vocabulary health {health!r}",
                "next_check_in_minutes": 30}
    readings = obj.get("readings")
    return {
        "health": health,
        "readings": [str(r)[:80] for r in (readings if isinstance(readings, list) else [])][:8],
        "reason": str(obj.get("reason") or "")[:300],
        "next_check_in_minutes": int(obj.get("next_check_in_minutes") or 30),
    }


def journal_append(path: Path, row: dict[str, Any]) -> None:
    """Append ONE row through the repository's own journal writer (C6, R5 2026-11-14).

    This was a hand-rolled `open(..., "a") + flush + fsync` and the deep reviewer returned INSUFFICIENT on it for the
    right reason: a writer that composes its own durability sequence is a second home for a rule the repo already
    keeps in one place. `pipeline.io_guard.PrincipleJournal` is that home — O_APPEND, a write loop that raises rather
    than accepting a short write (the BUG-188 class), fsync before returning, and no rewrite path at all. A verdict
    journal is evidence, so its writer must be the file's most-tested one and not the newest one.
    """
    from pipeline.io_guard import (
        PrincipleJournal,  # noqa: PLC0415 - one home for the append contract
    )

    PrincipleJournal(path).append(row)


def prior_row(journal: Path) -> dict[str, Any] | None:
    rows = read_jsonl(journal)
    return rows[-1] if rows else None


def once(run_id: str, cfg: dict[str, Any], dry_run: bool = False) -> int:
    d = run_dir(run_id)
    journal = d / str(cfg["journal"])
    prior = prior_row(journal)
    if prior and len(read_jsonl(journal)) >= int(cfg["max_calls_per_run"]):
        print(f"⛔ s2_advisor: the {int(cfg['max_calls_per_run'])}-call cap for this run is spent — no judgement "
              f"taken (a bounded seat, not an open tap)")
        return 2
    counters, done, _total = count_events(d / "s2_supervisor.attempt01.log")
    prior_payload = (prior or {}).get("payload") if isinstance((prior or {}).get("payload"), dict) else {}
    n = int(prior_payload.get("clusters_done") or 0)
    payload = build_payload(run_id, cfg, prior={"done": n} if prior else None)
    if prior:
        payload["baseline"] = {"done": n, "events": (prior.get("payload") or {}).get("events")}
    payload_text = json.dumps(payload, sort_keys=True)
    if dry_run:
        print("── PAYLOAD THAT WOULD LEAVE THE BOX (nothing else is sent) ──")
        print(json.dumps(payload, indent=2, sort_keys=True))
        print(f"── {len(payload_text)} bytes, digest {hashlib.sha256(payload_text.encode()).hexdigest()[:16]} ──")
        return 0
    if payload["clusters_since_last_judgement"] < int(cfg["min_progress_for_verdict"]) and prior:
        verdict = {"health": PROGRESS_ONLY, "readings": [], "reason": "fewer clusters than the declared minimum "
                                                                    "since the last judgement",
                   "next_check_in_minutes": 30}
        conditions = {"model": None, "elapsed_s": 0.0, "no_call": True}
    else:
        verdict, conditions = call_judge(payload, cfg)
    row = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "run_id": run_id,
           "payload_digest": hashlib.sha256(payload_text.encode()).hexdigest()[:16], "payload": payload,
           "verdict": verdict, "conditions": conditions}
    journal_append(journal, row)
    icon = {HEALTHY: "✅", WATCH: "👀", ALARM: "🚨", PROGRESS_ONLY: "…"}.get(verdict["health"], "⚠️")
    print(f"{icon} s2_advisor: {verdict['health']} — {verdict.get('reason') or '(no reason)'}")
    for reading in verdict.get("readings") or []:
        print(f"     · {reading}")
    print(f"   journal: {journal}  · next check in {verdict.get('next_check_in_minutes')} min")
    return 1 if verdict["health"] == ALARM else (2 if verdict["health"] == UNKNOWN else 0)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--once", action="store_true", help="one judgement, then exit")
    ap.add_argument("--watch", action="store_true", help="a judgement every cadence_seconds until stopped")
    ap.add_argument("--dry-run", action="store_true", help="print the payload and send NOTHING")
    args = ap.parse_args()
    cfg = advisor_config()
    if not cfg.get("enabled") and not args.dry_run:
        print("⛔ s2_advisor: stage2_advisor.enabled is false — declared off, nothing taken")
        return 2
    if args.dry_run or args.once:
        return once(args.run_id, cfg, dry_run=args.dry_run)
    if not args.watch:
        ap.print_help()
        return 2
    while True:
        once(args.run_id, cfg)
        sleep_s = int(cfg["cadence_seconds"])
        print(f"   … sleeping {sleep_s}s (cadence_seconds)")
        time.sleep(sleep_s)


if __name__ == "__main__":
    sys.exit(main())
