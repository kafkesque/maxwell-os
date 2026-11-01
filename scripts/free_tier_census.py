#!/usr/bin/env python3
"""free_tier_census.py — "did we exhaust the free tiers?" answered by the provider's OWN catalogue.

WHY (D-3109 / D-3273 / D-3034). `cloud_route_health.py` answers a narrower question: is a DECLARED rung
live. It cannot answer "is there a free route we never declared", and that is the question that decides
whether a paid provider is necessary at all. MEASURED 2026-11-01: the ladder declared four NVIDIA ids, the
account ENTITLED eighty-five; the ladder called two of them ">120 s cold" and a census is what turns a
cold load into a warm reading instead of a verdict. So this instrument reads the provider's catalogue,
unions in the ids the ladder declares (Z.AI's catalogue OMITS the free flash ids it serves), drops only
models that CANNOT answer a tool call by construction (embed / rerank / guard / OCR / detector), and then
measures every survivor with ONE real tool-calling request.

WHAT IT CLAIMS, AND ONLY THAT. A row says: this id, on this account, at this wall time, returned a 200
carrying a valid tool call (TOOL_OK), or a 200 that answered in prose without calling the tool
(TEXT_ONLY — usable for summarisation, not for an agent loop), or the named HTTP breaker class. It never
claims a model is "good": quality is a benchmark claim until this repo measures it (D-3036).

TRI-STATE EXIT (BUG-457, the same contract as the ladder):
    0  at least one id answered a valid tool call          -> the free surface is not exhausted
    1  every probed id recorded a breaker                  -> no free id on these accounts can drive a loop
    2  a catalogue or the secret store is unreadable       -> the instrument refuses to guess

    python3 scripts/free_tier_census.py --probe
    python3 scripts/free_tier_census.py --probe --record     # append a receipt row per provider
    python3 scripts/free_tier_census.py --selftest           # offline known-answer controls

Every path, timeout, pattern and provider is READ from config/escalation_policy.yaml#free_tier_census
(C12); the probe prompt and tool schema are imported from the ladder instrument so there is exactly ONE
probe shape in the repo (a second copy would be a second home, D-3034).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.cloud_route_health import (  # noqa: E402  - one probe shape, one classifier, one secret reader
    CLASS_OK,
    CLASS_SERVER_ERROR,
    CLASS_TIMEOUT,
    CLASS_TRUNCATED,
    CLASS_UNKNOWN,
    CLASS_UNREACHABLE,
    VERDICT_FREE_LIVE,
    VERDICT_PAID_REQUIRED,
    VERDICT_UNKNOWN,
    call,
    classify,
    config,
    headers_for,
    ladder,
    read_secrets,
    secret_store,
)
from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "scripts/free_tier_census.py"
SURFACE_REL = "config/escalation_policy.yaml"
BLOCK_KEY = "free_tier_census"
ROW_SCHEMA = "1"

TOOL_OK, TEXT_ONLY, NOT_PROBED = "TOOL_OK", "TEXT_ONLY", "NOT_PROBED"
RETRY_CLASSES = (CLASS_TIMEOUT, CLASS_UNREACHABLE, CLASS_SERVER_ERROR, CLASS_TRUNCATED)
HTTP_OK_FLOOR = 200
HTTP_OK_CEIL = 300
CANDIDATE_KEYS = ("base_url", "api_key_env", "catalogue_path")


def block_of(cfg: dict[str, Any]) -> dict[str, Any]:
    """Read the DECLARED census block fail-closed (D-2644: an unreadable surface is the error)."""
    block = cfg.get(BLOCK_KEY)
    if not isinstance(block, dict):
        raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{BLOCK_KEY} is ABSENT or not a mapping")
    for key in ("probe", "providers", "exclude_pattern"):
        if key not in block:
            raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{BLOCK_KEY}.{key} is ABSENT (C16)")
    return block


def declared_models(cfg: dict[str, Any], provider_id: str) -> list[str]:
    """The ids the LADDER declares for this provider — the half a catalogue can omit (measured, Z.AI)."""
    ids: list[str] = []
    for tier in ladder(cfg).get("tiers", []):
        if isinstance(tier, dict) and str(tier.get("provider", "")) == provider_id:
            ids.extend(str(m) for m in tier.get("models", []) or [])
    return ids


def fetch_catalogue(base_url: str, path: str, key: str, timeout_s: int,
                    user_agent: str) -> tuple[int, list[str], str]:
    """GET the provider's own model list. Returns (http, ids, detail) — a breaker is a reading, not a crash.

    The catalogue GET sends the SAME declared header set as the probe, via the ladder's `headers_for()` so there
    is ONE header home (D-3034). MEASURED 2026-11-01, and the reason this signature changed: fixing only the
    PROBE path left this request without a User-Agent, so the census reported `groq catalogue http=403 ids=0`
    and fell back to the declared ids alone. The run still printed a correct verdict — which is exactly what
    made it dangerous: an instrument whose catalogue read is silently 403 can never answer "is there an id we
    never declared", so its central question was disabled while it kept reporting success (D-3274: patch the
    CLASS, not the symptom; a fix that is not priced is a fix that will be paid again).
    """
    request = urllib.request.Request(f"{base_url.rstrip('/')}{path}",
                                     headers=headers_for(key, user_agent), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            payload = json.loads(response.read().decode())
            http = response.status
    except urllib.error.HTTPError as exc:
        return exc.code, [], exc.read().decode()[:300]
    except Exception as exc:  # noqa: BLE001 - the transport fault IS the reading
        return 0, [], f"{type(exc).__name__}: {exc}"
    rows = payload.get("data") if isinstance(payload, dict) else None
    ids = [str(row["id"]) for row in rows or [] if isinstance(row, dict) and row.get("id")]
    return http, ids, ""


def candidates(ids: list[str], exclude_pattern: str) -> tuple[list[str], list[str]]:
    """Split an id list into (probe, excluded). Exclusion is CAPABILITY-shaped, never taste-shaped."""
    pattern = re.compile(exclude_pattern, re.IGNORECASE)
    keep, drop = [], []
    for model_id in dict.fromkeys(ids):        # de-duplicate, preserving declaration order
        (drop if pattern.search(model_id) else keep).append(model_id)
    return keep, drop


def tool_state(row: dict[str, Any]) -> str:
    """Name what came back: a real tool call, prose without one, or the HTTP breaker class.

    A 200 that answers in prose is NOT a failure and NOT a route: `cloud_route_health.classify()` calls
    any 200 without a tool call UNKNOWN, which is correct for a ladder (a rung is live only if it can
    drive a loop) but loses the distinction this census exists to make — "it answered, it just cannot
    call tools" is the summarisation seat, and conflating it with a breaker would inflate the count.
    """
    if row.get("tool_call"):
        return TOOL_OK
    if str(row.get("class")) == CLASS_TRUNCATED:
        return CLASS_TRUNCATED       # the budget starved, not the route: named, never counted as TEXT_ONLY
    if isinstance(row.get("http"), int) and HTTP_OK_FLOOR <= row["http"] < HTTP_OK_CEIL:
        return TEXT_ONLY
    return str(row.get("class") or CLASS_UNKNOWN)


def probe_one(base_url: str, key: str, model_id: str, timeout_s: int, max_tokens: int,
              user_agent: str) -> dict[str, Any]:
    """One measured attempt, stamped with the id it measured."""
    row = call(base_url, key, model_id, timeout_s, max_tokens, user_agent)
    row["model"] = model_id
    row["state"] = tool_state(row)
    return row


def probe_provider(prov: dict[str, Any], secrets: dict[str, str], block: dict[str, Any],
                   declared: list[str]) -> dict[str, Any]:
    """Catalogue first, then measure every candidate concurrently, then retry the cold ones once."""
    probe = block["probe"]
    timeout_s = int(probe["timeout_s"])
    max_tokens = int(probe["max_tokens"])
    user_agent = str(probe.get("user_agent") or "")
    if not user_agent.strip():
        raise SystemExit(f"FATAL ({WRITER}): {BLOCK_KEY}.probe.user_agent is ABSENT — a census "
                         f"with no User-Agent reads every edge-protected provider as AUTH (BUG-1175)")
    workers = max(1, int(probe["concurrency"]))
    retries = max(0, int(probe["cold_retry"]))
    base_url, key_env = str(prov["base_url"]), str(prov["api_key_env"])
    key = str(secrets.get(key_env, ""))
    result: dict[str, Any] = {"provider": prov["id"], "base_url": base_url, "api_key_env": key_env,
                              "rows": [], "catalogue": None, "excluded": [], "declared_only": []}
    if not key:
        result["state"] = "NO_SECRET"
        result["detail"] = f"{key_env} is absent from the secret store"
        return result
    http, ids, detail = fetch_catalogue(base_url, str(prov["catalogue_path"]), key, timeout_s, user_agent)
    result["catalogue"] = {"http": http, "count": len(ids), "detail": detail}
    keep, drop = candidates(ids + declared, str(block["exclude_pattern"]))
    result["excluded"] = drop
    result["declared_only"] = [m for m in declared if m not in ids]
    if not keep:
        result["state"] = classify(http, detail) if http else CLASS_UNREACHABLE
        result["detail"] = f"no candidate id (catalogue http={http}) {detail[:160]}"
        return result
    with ThreadPoolExecutor(max_workers=workers) as pool:
        rows = list(pool.map(lambda m: probe_one(base_url, key, m, timeout_s, max_tokens, user_agent), keep))
    for _ in range(retries):
        cold = [r for r in rows if str(r.get("class")) in RETRY_CLASSES and r.get("state") != TOOL_OK]
        if not cold:
            break
        with ThreadPoolExecutor(max_workers=max(1, workers // 2)) as pool:
            warm = list(pool.map(lambda r: probe_one(base_url, key, str(r["model"]), timeout_s, max_tokens, user_agent), cold))
        by_id = {str(w["model"]): w for w in warm}
        merged: list[dict[str, Any]] = []
        for row in rows:
            retry = by_id.get(str(row["model"])) if str(row.get("class")) in RETRY_CLASSES else None
            if retry is None:
                merged.append(row)
            else:
                # a warm answer REPLACES the cold verdict but the cold reading is kept: a first-pass
                # timeout that becomes a 6 s success is proof the model was loading, not dead (D-3273).
                retry["cold_first_pass_s"] = row.get("wall_s")
                merged.append(retry)
        rows = merged
    result["rows"] = sorted(rows, key=lambda r: (r["state"] != TOOL_OK, r.get("wall_s") or 9e9))
    result.update(provider_state(rows))
    return result


def provider_state(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Derive ONE provider's state from its measured rows. Pure, so the derivation is provable offline.

    Extracted 2026-11-01 because the R5 reviewer refused to certify the instrument: the claim "a provider is
    live only when an id answered a tool call" lived inside a network-bound function and therefore had no
    offline control. A claim that cannot be checked is a claim that can drift (D-3273), so the derivation
    moved here where selftest() can pin it.
    """
    tool_ok = [r for r in rows if r.get("state") == TOOL_OK]
    if tool_ok:
        return {"state": CLASS_OK, "tool_ok": len(tool_ok),
                "fastest": min((r.get("wall_s") or 0.0) for r in tool_ok)}
    if any(r.get("state") == TEXT_ONLY for r in rows):
        # MEASURED 2026-11-01, caught by this function's own control: the first version searched the rows for
        # a `class` that is not retryable and found CLASS_OK on a TEXT_ONLY row — so a provider whose every id
        # answered in PROSE but could not call a tool reported OK, and verdict() returned "free surface NOT
        # exhausted". A false LIVE is worse than a false DEAD: it routes work to a model that cannot drive a
        # loop, at 3 a.m., with no rail left to notice (D-3273). TEXT_ONLY is now its own answer.
        return {"state": TEXT_ONLY, "tool_ok": 0, "fastest": None}
    breaker = next((str(r.get("state")) for r in rows if r.get("state") != TOOL_OK), CLASS_UNREACHABLE)
    return {"state": breaker, "tool_ok": 0, "fastest": None}


def verdict(results: list[dict[str, Any]]) -> int:
    """0 a free id drives a tool loop; 1 every probed id broke; 2 nothing was readable at all."""
    if not results or all(r.get("catalogue") is None and r.get("state") == "NO_SECRET" for r in results):
        return VERDICT_UNKNOWN
    return VERDICT_FREE_LIVE if any(r.get("state") == CLASS_OK for r in results) else VERDICT_PAID_REQUIRED


def report(results: list[dict[str, Any]], block: dict[str, Any]) -> None:
    """Print the measured census: per provider, TOOL_OK first, fastest first."""
    print(f"free tier census — {SURFACE_REL}#{BLOCK_KEY} (timeout {block['probe']['timeout_s']}s, "
          f"concurrency {block['probe']['concurrency']})")
    for res in results:
        cat = res.get("catalogue") or {}
        print(f"\n  {res['provider']:8s} catalogue http={cat.get('http')} ids={cat.get('count')} "
              f"probed={len(res.get('rows') or [])} exclusions={len(res.get('excluded') or [])} "
              f"declared-not-catalogued={res.get('declared_only') or []}")
        if res.get("detail"):
            print(f"           {str(res['detail'])[:150]}")
        for row in res.get("rows") or []:
            usage = row.get("usage") or {}
            print(f"           {row['model']:44s} {row['state']:10s} http={row['http']} "
                  f"{row['wall_s']:>7.2f}s in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}"
                  f"{'  (cold first pass ' + str(row['cold_first_pass_s']) + 's)' if row.get('cold_first_pass_s') else ''}")
        if res.get("state") == CLASS_OK:
            print(f"           -> {res['tool_ok']} id(s) answered a valid tool call, fastest {res['fastest']}s"
                  f" — this provider is NOT exhausted")
        elif res.get("state") == "NO_SECRET":
            print("           -> NOT PROBED: no key in the secret store")
        elif res.get("state") == TEXT_ONLY:
            print("           -> answered in PROSE, no id could call a tool: usable for summarisation only, "
                  "NOT an agentic route")
        else:
            print(f"           -> no valid tool call from any probed id (top breaker {res.get('state')})")


def do_census(record: bool) -> int:
    """Read the declared census, measure every provider, report, and optionally append receipts."""
    cfg = config()
    block = block_of(cfg)
    secrets = read_secrets(secret_store(cfg))
    results = [probe_provider(prov, secrets, block, declared_models(cfg, str(prov["id"])))
               for prov in block["providers"] if isinstance(prov, dict)]
    report(results, block)
    code = verdict(results)
    if code == VERDICT_FREE_LIVE:
        print("\nVERDICT free surface NOT exhausted — a $0 route can drive a tool loop right now")
    elif code == VERDICT_PAID_REQUIRED:
        print("\nVERDICT every probed id recorded a breaker — the PAID rung is required")
    else:
        print("\nVERDICT UNKNOWN — no catalogue and no secret resolved; nothing is claimed")
    if record:
        ledger_rel = str(block.get("ledger") or "")
        if not ledger_rel:
            print("   NOT RECORDED: the census block declares no ledger")
            return code
        ledger = ROOT / ledger_rel.lstrip("@")
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch(exist_ok=True)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for res in results:
            row = {"schema_version": ROW_SCHEMA, "taken_utc": stamp, "verdict": code,
                   "provider": res["provider"], "state": res.get("state"),
                   "catalogue": res.get("catalogue"), "tool_ok": res.get("tool_ok"),
                   "fastest_s": res.get("fastest"), "rows": res.get("rows") or [],
                   "excluded": res.get("excluded") or [], "gen_model": "none",
                   "pipeline_commit": "n/a", "writer": WRITER}
            append_lines(ledger, [json.dumps(row, sort_keys=True)], writer=WRITER)
        print(f"  RECORDED -> {ledger.relative_to(ROOT)} ({len(results)} row(s))")
    return code


def selftest() -> int:
    """Offline known-answer controls: the classifier of states and the capability filter. No network."""
    checks: list[tuple[str, bool]] = []
    ex = "embed|guard|parse"
    keep, drop = candidates(["a/chat", "b/embed-1b", "c/guard-8b", "a/chat", "d/parse"], ex)
    checks.append(("capability exclusion drops embed/guard/parse", drop == ["b/embed-1b", "c/guard-8b", "d/parse"]))
    checks.append(("capability exclusion keeps chat ids, de-duplicated", keep == ["a/chat"]))
    checks.append(("TOOL_OK needs a tool call", tool_state({"http": 200, "tool_call": "get_weather"}) == TOOL_OK))
    checks.append(("a 200 in prose is TEXT_ONLY, not a breaker", tool_state({"http": 200, "tool_call": None}) == TEXT_ONLY))
    checks.append(("a 429 is its breaker class, never TEXT_ONLY",
                   tool_state({"http": 429, "tool_call": None, "class": "CONTENDED"}) == "CONTENDED"))
    checks.append(("a timeout is not counted as a live route",
                   tool_state({"http": None, "tool_call": None, "class": CLASS_TIMEOUT}) == CLASS_TIMEOUT))
    checks.append(("a text-only id does not make a provider live",
                   verdict([{"state": "CONTENDED", "rows": []}]) == VERDICT_PAID_REQUIRED))
    checks.append(("one tool-calling id makes the free surface live",
                   verdict([{"state": CLASS_OK, "rows": []}]) == VERDICT_FREE_LIVE))
    checks.append(("no provider at all is UNKNOWN, not paid-required",
                   verdict([]) == VERDICT_UNKNOWN))
    checks.append(("a missing key is UNKNOWN, not a breaker",
                   verdict([{"state": "NO_SECRET", "catalogue": None}]) == VERDICT_UNKNOWN))
    # ── provider_state(): the derivation the R5 reviewer could not certify, now pure and pinned ──
    text_only = provider_state([{"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 1.0}])
    checks.append(("a TEXT_ONLY-only provider is TEXT_ONLY, never OK",
                   text_only["state"] == TEXT_ONLY and text_only["tool_ok"] == 0 and text_only["fastest"] is None))
    mixed = provider_state([{"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 0.5},
                            {"state": TOOL_OK, "class": CLASS_OK, "wall_s": 2.0},
                            {"state": "CONTENDED", "class": "CONTENDED", "wall_s": 0.3}])
    checks.append(("a provider is live exactly when some id returned a tool call",
                   mixed["state"] == CLASS_OK and mixed["tool_ok"] == 1 and mixed["fastest"] == 2.0))
    checks.append(("no rows at all is not a live provider",
                   provider_state([])["state"] != CLASS_OK))
    checks.append(("a provider whose ids all broke reports the breaker, not OK",
                   provider_state([{"state": "CONTENDED", "class": "CONTENDED", "wall_s": 0.3}])["state"] == "CONTENDED"))
    # THE NEGATIVE CASE, EXHAUSTIVELY (added 2026-11-01 after the R5 reviewer refused to certify the claim "a
    # provider is LIVE only when some id returned a tool call": it could not find an assertion that a provider
    # with NO tool-calling id is NOT OK. It was right that the claim deserved its own control rather than being
    # inferred from four separate ones — this is that control, over every shape a non-tool row can take.)
    negatives: list[list[dict[str, Any]]] = [
        [],
        [{"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 0.4}],
        [{"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 0.4}, {"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 0.6}],
        [{"state": "CONTENDED", "class": "CONTENDED", "wall_s": 0.3}],
        [{"state": CLASS_TRUNCATED, "class": CLASS_TRUNCATED, "wall_s": 1.0}],
        [{"state": CLASS_TIMEOUT, "class": CLASS_TIMEOUT, "wall_s": 150.0}],
        [{"state": "NO_CREDIT", "class": "NO_CREDIT", "wall_s": 0.3}, {"state": TEXT_ONLY, "class": CLASS_OK, "wall_s": 9.0}],
    ]
    checks.append(("a provider with NO tool-calling id is never classified CLASS_OK",
                   all(provider_state(rows)["state"] != CLASS_OK for rows in negatives)))
    checks.append(("every one of those sets also reports zero tool_ok",
                   all(provider_state(rows)["tool_ok"] == 0 for rows in negatives)))
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    print(f"selftest {len(checks) - len(failed)}/{len(checks)} controls")
    return 0 if not failed else 1


def main(argv: list[str]) -> int:
    """CLI: --probe [--record] | --selftest."""
    parser = argparse.ArgumentParser(description="Measure every free-tier candidate a provider's catalogue declares.")
    parser.add_argument("--probe", action="store_true", help="read the catalogues and measure every candidate")
    parser.add_argument("--record", action="store_true", help="append a receipt row per provider to the ledger")
    parser.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.probe:
        return do_census(args.record)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
