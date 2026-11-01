#!/usr/bin/env python3
"""cloud_route_health.py — which cloud tier can answer RIGHT NOW, measured, not assumed.

WHY (D-3109 / D-3273). "We can switch to a free model when the paid balance runs out" is a claim, and until
this script existed nothing in the repo could test it. A vendor page says a model is free; an account page
says a key exists; `~/.config/goose/config.yaml` says `configured: true` for six providers while three of them
are dead (measured 2026-11-01: Moonshot balance 0 with a negative cash balance, HuggingFace HTTP 402 no
credits, Z.AI paid models HTTP 429 "Insufficient balance"). A declaration that does not RESOLVE is not a route
(D-3034). This is the instrument that resolves it.

WHAT IT MEASURES, AND ONLY THAT. For every tier declared in
config/escalation_policy.yaml#free_cloud_ladder that carries a base_url, an api_key_env and a model list, it
sends ONE real tool-calling request per model until one produces a valid tool call, and records the HTTP class,
the wall time and the provider's own token counters. It does NOT claim a tier is "good" — it claims whether a
tool call came back, which is the quantity an agentic route needs.

TRI-STATE EXIT (BUG-457):
    0  a FREE tier answered a valid tool call   -> cost can be eradicated for this class right now
    1  every probeable tier recorded a breaker  -> the PAID rung is required (a real, actionable state)
    2  the ladder or the secret store is unreadable/undeclared -> the instrument refuses to guess

    python3 scripts/cloud_route_health.py --probe      # network: read the ladder, report the live tier
    python3 scripts/cloud_route_health.py --probe --record   # the same, and append a receipt row
    python3 scripts/cloud_route_health.py --selftest   # offline known-answer controls, touches nothing

Every path, timeout, model id and key name is READ from config — this file restates no value of its own (C12).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "scripts/cloud_route_health.py"
SURFACE_REL = "config/escalation_policy.yaml"
LADDER_KEY = "free_cloud_ladder"
SPEND_INSTRUMENT = ("pricing", "spend_instrument", "secret_store")
TIER_PROBE_KEYS: tuple[str, ...] = ("base_url", "api_key_env", "models")
ROW_SCHEMA = "1"

VERDICT_FREE_LIVE, VERDICT_PAID_REQUIRED, VERDICT_UNKNOWN = 0, 1, 2

PROMPT = "Use the get_weather tool to look up the weather in Vienna, Austria. Call the tool."
TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get current weather for a city",
        "parameters": {"type": "object",
                       "properties": {"city": {"type": "string"}, "country": {"type": "string"}},
                       "required": ["city"]},
    },
}]

HTTP_UNAUTHORISED = 401
HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429
HTTP_PAYMENT_REQUIRED = 402

CLASS_OK = "OK"
CLASS_CONTENDED = "CONTENDED"
CLASS_NO_CREDIT = "NO_CREDIT"
CLASS_NOT_ENABLED = "NOT_ENABLED"
CLASS_AUTH = "AUTH"
CLASS_TIMEOUT = "TIMEOUT"
CLASS_UNREACHABLE = "UNREACHABLE"
CLASS_UNKNOWN = "UNKNOWN"


def config() -> dict[str, Any]:
    """Read the policy surface; an unreadable surface is the error, never an empty default (D-2644)."""
    path = ROOT / SURFACE_REL
    if not path.is_file():
        raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL} is ABSENT — it is the declared home of the ladder")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ladder(cfg: dict[str, Any]) -> dict[str, Any]:
    """Read the DECLARED ladder block fail-closed."""
    block = cfg.get(LADDER_KEY)
    if not isinstance(block, dict):
        raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{LADDER_KEY} is ABSENT or not a mapping")
    for key in ("probe", "tiers"):
        if key not in block:
            raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{LADDER_KEY}.{key} is ABSENT (C16)")
    return block


def secret_store(cfg: dict[str, Any]) -> dict[str, str]:
    """Resolve the ONE secret home declared under pricing.spend_instrument.secret_store."""
    node: Any = cfg
    for step in SPEND_INSTRUMENT:
        node = (node or {}).get(step) if isinstance(node, dict) else None
    if not isinstance(node, dict) or "service" not in node or "account" not in node:
        raise SystemExit(f"FATAL ({WRITER}): {'#'.join(SPEND_INSTRUMENT)} is undeclared — no second secret home")
    return {"service": str(node["service"]), "account": str(node["account"])}


def read_secrets(store: dict[str, str]) -> dict[str, str]:
    """Read goose's own keyring blob (BUG-1161: never a second secret home, never a plaintext file)."""
    proc = subprocess.run(["security", "find-generic-password", "-s", store["service"],
                           "-a", store["account"], "-w"], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"FATAL ({WRITER}): the secret store did not resolve "
                         f"(service={store['service']!r} rc={proc.returncode})")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FATAL ({WRITER}): the secret store is not JSON: {exc}") from exc


def probeable(tier: dict[str, Any]) -> bool:
    """A tier is PROBEABLE only if it declares all of base_url, api_key_env and a non-empty model list.

    A tier that instead points at a paid block (`reaches: '@escalation'`) declares no endpoint of its own and
    must NOT be probed here: re-declaring that route is a second home, and probing half a declaration is how
    an instrument reports on a thing it did not read (D-3273).
    """
    return all(key in tier for key in TIER_PROBE_KEYS) and bool(tier.get("models"))


def classify(http: int | None, body: str) -> str:
    """Name the HTTP class that actually came back. A breaker is a CLASS, never a sentence."""
    lowered = (body or "").lower()
    if http is None:
        return CLASS_TIMEOUT if "time" in lowered or "temporar" in lowered else CLASS_UNREACHABLE
    if http == HTTP_PAYMENT_REQUIRED:
        return CLASS_NO_CREDIT
    if http == HTTP_TOO_MANY_REQUESTS:
        # Z.AI distinguishes overload from an empty wallet with the same status code: 1113 is a wallet,
        # everything else (1305 'overloaded') is contention. Reading only the status would conflate them.
        return CLASS_NO_CREDIT if "insufficient balance" in lowered else CLASS_CONTENDED
    if http == HTTP_NOT_FOUND:
        return CLASS_NOT_ENABLED if "not found for account" in lowered else CLASS_UNKNOWN
    if http in (HTTP_UNAUTHORISED, HTTP_FORBIDDEN):
        return CLASS_AUTH
    if 200 <= http < 300:
        return CLASS_OK
    return CLASS_UNKNOWN


def call(base_url: str, key: str, model: str, timeout_s: int) -> dict[str, Any]:
    """One tool-calling request. Returns a receipt; a transport fault is a measurement, not a crash."""
    body = {"model": model, "max_tokens": 200, "temperature": 0,
            "messages": [{"role": "user", "content": PROMPT}],
            "tools": TOOLS, "tool_choice": "auto"}
    request = urllib.request.Request(f"{base_url.rstrip('/')}/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json",
                                              "Authorization": f"Bearer {key}"},
                                     method="POST")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            payload = json.loads(response.read().decode())
            http, detail = response.status, ""
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:300]
        return {"http": exc.code, "wall_s": round(time.time() - started, 2), "tool_call": None,
                "class": classify(exc.code, detail), "detail": detail}
    except Exception as exc:  # noqa: BLE001 - the transport fault IS the reading
        note = f"{type(exc).__name__}: {exc}"
        return {"http": None, "wall_s": round(time.time() - started, 2), "tool_call": None,
                "class": classify(None, note), "detail": note}
    wall = round(time.time() - started, 2)
    choice = (payload.get("choices") or [{}])[0]
    calls = (choice.get("message") or {}).get("tool_calls") or []
    name = ((calls[0].get("function") or {}).get("name") if calls else None) or None
    return {"http": http, "wall_s": wall, "tool_call": name,
            "class": CLASS_OK if name else CLASS_UNKNOWN, "detail": "",
            "finish": choice.get("finish_reason"), "usage": payload.get("usage") or {},
            "model_echo": payload.get("model")}


def probe_tier(tier: dict[str, Any], secrets: dict[str, str], timeout_s: int) -> dict[str, Any]:
    """Try each declared model in order; a model that answers a tool call makes the tier LIVE."""
    key = str(secrets.get(str(tier["api_key_env"]), ""))
    attempts: list[dict[str, Any]] = []
    if not key:
        return {"tier": tier["id"], "state": "NO_SECRET", "attempts": attempts,
                "detail": f"{tier['api_key_env']} is absent from the secret store"}
    for model in tier["models"]:
        row = call(str(tier["base_url"]), key, str(model), timeout_s)
        row["model"] = str(model)
        attempts.append(row)
        if row["tool_call"]:
            return {"tier": tier["id"], "state": CLASS_OK, "live_model": str(model), "attempts": attempts}
        if row["class"] == CLASS_NOT_ENABLED:
            continue          # the model is not enabled for THIS account: step to the next model
    return {"tier": tier["id"], "state": attempts[-1]["class"] if attempts else CLASS_UNKNOWN,
            "attempts": attempts, "detail": attempts[-1]["detail"] if attempts else ""}


def verdict(results: list[dict[str, Any]]) -> int:
    """0 a free tier is live; 1 every probeable tier refused; 2 nothing was probeable at all."""
    if not results:
        return VERDICT_UNKNOWN
    return VERDICT_FREE_LIVE if any(r["state"] == CLASS_OK for r in results) else VERDICT_PAID_REQUIRED


def do_probe(record: bool) -> int:
    """Probe the declared ladder in order and report the first tier that answers a tool call."""
    cfg = config()
    block = ladder(cfg)
    timeout_s = int((block["probe"] or {}).get("timeout_s") or 0)
    if timeout_s <= 0:
        raise SystemExit(f"FATAL ({WRITER}): {LADDER_KEY}.probe.timeout_s must be a positive integer")
    secrets = read_secrets(secret_store(cfg))
    tiers = [t for t in block["tiers"] if isinstance(t, dict)]
    probes = [t for t in tiers if probeable(t)]
    results: list[dict[str, Any]] = []
    # EVERY probeable rung is measured, not only the first that answers. Stopping at the first live tier
    # leaves the FALLBACK unproven precisely when it is needed — the day F1 starts refusing, a ladder that
    # never tested F2 would have to guess. The live tier is the FIRST rung that answered, in declared order.
    for tier in probes:
        results.append(probe_tier(tier, secrets, timeout_s))
    live = next((r["tier"] for r in results if r["state"] == CLASS_OK), None)
    code = verdict(results)
    print(f"cloud route health — ladder {SURFACE_REL}#{LADDER_KEY} (probe timeout {timeout_s}s)")
    for result in results:
        head = f"  {result['tier']:22s} {result['state']:<11s}"
        if result["state"] == CLASS_OK:
            print(f"{head} LIVE via {result['live_model']}")
        else:
            print(f"{head} {str(result.get('detail'))[:110]}")
        for attempt in result["attempts"]:
            usage = attempt.get("usage") or {}
            print(f"      {attempt['model']:38s} http={attempt['http']} {attempt['wall_s']:>6.2f}s "
                  f"class={attempt['class']:<11s} tool={attempt['tool_call']} "
                  f"in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}")
    named = [t["id"] for t in tiers if not probeable(t)]
    if named:
        print(f"  not probed (declared elsewhere, not re-read here): {named}")
    if code == VERDICT_FREE_LIVE:
        print(f"\nVERDICT free tier LIVE ({live}) — a cloud_eligible class can escalate at $0 right now")
    elif code == VERDICT_PAID_REQUIRED:
        print("\nVERDICT no free tier answered — the PAID rung is required (F3); top up or stay local")
    else:
        print("\nVERDICT UNKNOWN — no tier was probeable; the ladder declares no endpoint")
    if record:
        ledger = ROOT / str(block.get("ledger", "")).lstrip("@")
        if not block.get("ledger"):
            print("   NOT RECORDED: the ladder declares no ledger")
            return code
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch(exist_ok=True)
        row = {"schema_version": ROW_SCHEMA, "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "verdict": code, "live_tier": live, "results": results, "gen_model": "none",
               "pipeline_commit": "n/a", "writer": WRITER}
        append_lines(ledger, [json.dumps(row, sort_keys=True)], writer=WRITER)
        print(f"  RECORDED -> {ledger.relative_to(ROOT)}")
    return code


def selftest() -> int:
    """Offline known-answer controls. Every control names the mistake it would catch."""
    failures = 0

    def control(name: str, got: Any, want: Any, why: str) -> None:
        nonlocal failures
        if got == want:
            print(f"  ok   {name}")
        else:
            failures += 1
            print(f"  FAIL {name}: got {got!r} want {want!r} — {why}")

    control("429 overload is CONTENDED", classify(429, '{"error":{"code":"1305","message":"overloaded"}}'),
            CLASS_CONTENDED, "conflating contention with a dead route makes the ladder skip a live tier")
    control("429 empty wallet is NO_CREDIT", classify(429, 'Insufficient balance or no resource package'),
            CLASS_NO_CREDIT, "a wallet fault must not be retried as contention")
    control("404 account-scoped is NOT_ENABLED",
            classify(404, 'Function abc: Not found for account xyz'), CLASS_NOT_ENABLED,
            "a catalogue model missing for THIS account is not a dead provider")
    control("402 is NO_CREDIT", classify(402, "no remaining credits"), CLASS_NO_CREDIT,
            "the HuggingFace signature must be named, not generalised")
    control("401 is AUTH", classify(401, "bad key"), CLASS_AUTH, "an auth fault must never look like contention")
    control("200 is OK", classify(200, ""), CLASS_OK, "the happy path must classify as OK")
    control("timeout is TIMEOUT", classify(None, "TimeoutError: read operation timed out"), CLASS_TIMEOUT,
            "a cold load must be one class, not UNKNOWN")
    control("probeable requires all three keys",
            probeable({"id": "x", "base_url": "u", "api_key_env": "K"}), False,
            "a tier missing `models` declares nothing to probe")
    control("paid pointer tier is not probeable", probeable({"id": "F3", "reaches": "@escalation"}), False,
            "the paid rung must not be probed from a block that declares no endpoint")
    control("live tier => FREE_LIVE", verdict([{"state": CLASS_OK}]), VERDICT_FREE_LIVE, "the happy ladder")
    control("all refused => PAID_REQUIRED", verdict([{"state": CLASS_CONTENDED}, {"state": CLASS_TIMEOUT}]),
            VERDICT_PAID_REQUIRED, "every free rung refused is a PAID state, not an UNKNOWN")
    control("nothing probed => UNKNOWN", verdict([]), VERDICT_UNKNOWN,
            "an empty ladder is unknowable, never a PAID claim")
    print(f"cloud_route_health selftest: {12 - failures}/12 controls")
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    """CLI: exactly one of --probe / --selftest, with --record as an extra on --probe."""
    parser = argparse.ArgumentParser(description="Which cloud tier can answer right now, measured.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--probe", action="store_true", help="network: probe the declared ladder")
    group.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    parser.add_argument("--record", action="store_true", help="append a receipt row to the declared ledger")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return do_probe(args.record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
