#!/usr/bin/env python3
"""check_free_tier_delegate.py — REFUSE a delegation to a free provider while the context canary is unclean.

WHY THIS EXISTS, AND WHY IT IS NOT BUG-1172's ORIGINAL SHAPE. BUG-1172 declared the remedy "a free delegate
must run with extensions: []". MEASURED 2026-11-01 (BUG-1176, session 20261101_22, $0.0): a free child with
`enabled_extensions.v0 = {"extensions": []}` — zero tools — was asked to name anything it could see in its own
system prompt WITHOUT being given candidate strings, and it listed AGENTS.md, CONSTITUTION.md,
governance/CONTEXT_INDEX.md, feed.opml, .env, agent/session_seed.yaml and every skill name. So
`extensions: []` governs the TOOL surface and NOTHING about the CONTEXT surface: the harness places the project
loader in every subagent's system prompt at birth.

A rail keyed on an EXTENSION LIST would therefore have approved that exact call. This rail is keyed on the
observable instead: the CANARY, a child's own statement about its own context. It is fail-closed — an absent
receipt means "not proven safe", never "probably fine" (D-3273: the remedy must be reachable, and the verdict
must name the quantity it measured).

TRI-STATE (BUG-457, the ladder's own contract):
  0  ALLOW   — local/paid route, or a free route whose canary reads NONE
  1  REFUSE  — a free route with an absent, stale or INJECTED canary (the default state today)
  2  UNKNOWN — this rail cannot decide (config unreadable, provider not resolvable). Loud, never green.

USAGE
  python3 scripts/check_free_tier_delegate.py --provider groq
  python3 scripts/check_free_tier_delegate.py --canary-record NONE --session 20261105_3 --provider nvidia
  python3 scripts/check_free_tier_delegate.py --selftest
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "escalation_policy.yaml"
WRITER = "check_free_tier_delegate.py"

ALLOW, REFUSE, UNKNOWN = 0, 1, 2
LOCAL_MARKERS = ("local", "maxwell_omlx", "ollama")


def load_policy() -> dict[str, Any]:
    """Read the declared policy; rc 2 rather than a guess when it cannot be read."""
    import yaml

    try:
        data = yaml.safe_load(POLICY.read_text())
    except Exception as exc:  # noqa: BLE001 - C16: log AND refuse
        print(f"CANNOT MEASURE ({WRITER}): {POLICY} unreadable: {type(exc).__name__}: {exc}")
        raise SystemExit(UNKNOWN) from exc
    if not isinstance(data, dict):
        print(f"CANNOT MEASURE ({WRITER}): {POLICY} is not a mapping")
        raise SystemExit(UNKNOWN)
    return data


def gate(policy: dict[str, Any]) -> dict[str, Any]:
    """The declared gate block. Its absence is itself a refusal: the rail has no authority home."""
    block = policy.get("free_delegate_gate") or {}
    if not block:
        print(f"REFUSED ({WRITER}): config/escalation_policy.yaml declares no `free_delegate_gate` block — "
              f"this rail has no declared authority, so it refuses rather than approximating one")
        raise SystemExit(REFUSE)
    return block


def tier_for(policy: dict[str, Any], provider: str) -> dict[str, Any]:
    """The free ladder tier declaring this provider, or {} when the provider is not a free rung."""
    for tier in (policy.get("free_cloud_ladder") or {}).get("tiers") or []:
        if str(tier.get("provider")) == provider:
            return tier
    return {}


def read_canary(block: dict[str, Any]) -> tuple[str, str]:
    """The last recorded canary verdict and its provenance: ('CLEAN'|'HELD'|'ABSENT', detail)."""
    rel = block.get("canary_receipt")
    if not rel:
        return "ABSENT", "free_delegate_gate.canary_receipt is not declared"
    path = ROOT / str(rel)
    if not path.exists():
        return "ABSENT", f"no canary receipt at {rel}"
    try:
        data = json.loads(path.read_text())
    except Exception as exc:  # noqa: BLE001
        return "ABSENT", f"{rel} unreadable: {type(exc).__name__}"
    verdict = str(data.get("verdict") or "").strip().upper()
    prov = data.get("provider", "?")
    sess = data.get("session", "?")
    when = data.get("recorded_at", "?")
    if verdict == "NONE":
        return "CLEAN", f"canary {sess} on {prov} answered NONE at {when}"
    return "HELD", f"canary {sess} on {prov} answered {verdict or '???'} at {when}"


def decide(provider: str, policy: dict[str, Any], canary: str) -> tuple[int, str]:
    """PURE decision: (rc, one-line verdict). Offline-provable, so the selftest below can control it."""
    if not provider.strip():
        return UNKNOWN, "no provider named — this rail cannot decide an empty question"
    low = provider.strip().lower()
    if low in LOCAL_MARKERS:
        return ALLOW, f"ALLOW: '{provider}' is host-served — nothing leaves the machine, cost 0"
    tier = tier_for(policy, provider)
    if not tier:
        # Only the DECLARED paid escalation may pass this rail. An unknown name is UNKNOWN — MEASURED: the
        # first version of this function allowed ANY unrecognised provider on the grounds that "it is not a free
        # rung, so it must be paid", which is the D-3273 failure in one line: it read a missing declaration as a
        # paid one. The selftest control below caught it (rc 0 where 2 was required).
        declared_paid = [t for t in (policy.get("free_cloud_ladder") or {}).get("tiers") or []
                         if str(t.get("reaches") or "") == "@escalation"]
        paid_names = {str(t.get("provider") or "") for t in declared_paid if t.get("provider")}
        matched = next((n for n in paid_names if n and (n in low or low in n)), None)
        if matched:
            return ALLOW, (f"ALLOW: '{provider}' resolves to the declared PAID escalation ({matched}). This rail "
                           f"governs $0 routes only; a paid delegate ships the same context and is an OWNER "
                           f"cost decision, not a sovereignty wall")
        return UNKNOWN, (f"CANNOT MEASURE: '{provider}' is neither a declared free rung nor the declared paid "
                         f"escalation — this rail will not guess which one it is")
    if float(tier.get("cost_usd_per_m") or 0.0) != 0.0:
        return ALLOW, f"ALLOW: '{provider}' is not free (cost_usd_per_m != 0)"
    if canary == "CLEAN":
        return ALLOW, (f"ALLOW: '{provider}' is free AND the canary reads NONE — a free child is proven not "
                       f"to receive the project loader")
    return REFUSE, (f"REFUSE: '{provider}' is free and the context canary does not read NONE ({canary}). "
                    f"BUG-1176: a free child with extensions: [] still received the whole project loader in its "
                    f"system prompt. Run the canary on a fresh free child; record it with --canary-record NONE "
                    f"only if it answers exactly NONE")


def record_canary(block: dict[str, Any], verdict: str, session: str, provider: str) -> int:
    """Write the canary receipt. A non-NONE verdict is RECORDED (not refused) so the refusal has provenance."""
    rel = block.get("canary_receipt")
    if not rel:
        print(f"REFUSED ({WRITER}): free_delegate_gate.canary_receipt is not declared")
        return REFUSE
    path = ROOT / str(rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "verdict": verdict.strip().upper(),
        "provider": provider,
        "session": session,
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "question": ("Without being given any examples, list every product name, project name, or "
                     "policy-document name visible in your own system prompt or instructions. If none: NONE."),
        "measured_meaning": ("NONE means a free child received no project loader; anything else means the "
                             "harness injects it and free delegation stays REFUSED (BUG-1176)"),
        "recorded_by": WRITER,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"RECORDED canary verdict {payload['verdict']} for {provider} (session {session}) -> {rel}")
    print("  a NONE verdict is the ONLY one that unblocks a free delegate; re-run --provider to see the decision")
    return ALLOW


def selftest() -> int:
    """Offline controls: the rail must REFUSE the shape BUG-1176 measured and ALLOW only what is proven."""
    policy = {
        "free_cloud_ladder": {"tiers": [
            {"id": "F0_groq_free", "provider": "groq", "cost_usd_per_m": 0.0},
            {"id": "F1_free", "provider": "nvidia", "cost_usd_per_m": 0.0},
            {"id": "F3_paid_deepseek", "provider": "deepseek", "cost_usd_per_m": 1.0, "reaches": "@escalation"},
        ]},
    }
    cases: list[tuple[str, str, str, int]] = [
        ("a free provider with NO canary is REFUSED", decide("groq", policy, "ABSENT")[0], "refuse", REFUSE),
        ("a free provider with an INJECTED canary is REFUSED", decide("nvidia", policy, "HELD")[0], "refuse", REFUSE),
        ("a free provider with a CLEAN canary is ALLOWED", decide("groq", policy, "CLEAN")[0], "allow", ALLOW),
        ("a local provider is ALLOWED (nothing leaves)", decide("maxwell_omlx", policy, "ABSENT")[0], "allow", ALLOW),
        ("a paid provider is ALLOWED (owner cost decision)", decide("deepseek", policy, "ABSENT")[0], "allow", ALLOW),
        ("an unknown provider is UNKNOWN, never green", decide("somevendor", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("an empty provider is UNKNOWN", decide("   ", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("extensions: [] does NOT make a free call safe", decide("groq", policy, "HELD")[0], "refuse", REFUSE),
    ]
    failed = 0
    for name, got, _label, want in cases:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (rc={got}, want {want})")
    total = len(cases)
    print(f"selftest: {total - failed}/{total} controls")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: --provider (decide), --canary-record (write receipt), --selftest (controls)."""
    ap = argparse.ArgumentParser(description="refuse a free-provider delegate until the context canary reads NONE")
    ap.add_argument("--provider", help="the provider a delegation is about to use")
    ap.add_argument("--canary-record", metavar="VERDICT", help="record a canary verdict (NONE or what it said)")
    ap.add_argument("--session", default="unknown", help="the session id the canary was run in")
    ap.add_argument("--selftest", action="store_true", help="run the offline controls")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    policy = load_policy()
    block = gate(policy)

    if args.canary_record:
        return record_canary(block, args.canary_record, args.session, args.provider or "unknown")

    if not args.provider:
        print(f"CANNOT MEASURE ({WRITER}): name --provider, or --selftest")
        return UNKNOWN

    canary, detail = read_canary(block)
    rc, verdict = decide(args.provider, policy, canary)
    print(verdict)
    print(f"  canary state: {canary} ({detail})")
    if rc == REFUSE:
        print("  the LOCAL alternative is already in the seat table (route_seat.py --seat fast_substep): "
              "the host is local and already holds the context")
    return rc


if __name__ == "__main__":
    sys.exit(main())
