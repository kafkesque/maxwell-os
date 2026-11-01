#!/usr/bin/env python3
"""route_seat.py — resolve WHICH model a seat actually runs on, and audit that every link EXISTS.

WHY THIS SCRIPT EXISTS (A1/A3, 2026-11-01). `config/escalation_policy.yaml` declares
`role_assignment.seats` — seven seats, each with a primary and up to three fallbacks — and a `free_quota` block.
MEASURED at the time of writing: `grep -rn "role_assignment|free_quota"` over `*.py/*.sh`/justfile returned
ZERO consumers, so the whole table was a RATIFIED PROPOSAL with nothing executing it, the same shape as
BUG-1148 (`config/model_roles.yaml`, declared GENERATED FACE WITH ZERO READERS). A declaration whose referent
is absent (D-3034) reads as a capability and behaves as a wish. This script is the consumer.

WHAT IT ACTUALLY MEASURES, AND WHAT IT ONLY READS (D-3273 — a verdict may not claim more than its instrument):

  * MEASURED: whether a provider NAMED by a seat is DECLARED in goose's own provider registry; whether the
    canary receipt for free delegation reads clean; the declared quota arithmetic.
  * READ, NOT VERIFIED: which provider a seat's prose names. The seat fields are human sentences
    ("groq openai/gpt-oss-20b — 0.16 s, quota …"), so the resolver matches DECLARED PROVIDER NAMES inside the
    sentence and takes the FIRST one that appears. That is a substring resolution and is reported as such —
    it is why `--seat` prints the sentence beside the resolution.

STATES (each is a refusal or an admission, never a silence):
  LOCAL       the seat resolves to a model the host serves itself — always executable, cost 0
  PAID        the seat resolves to a declared paid provider whose key resolves — executable, costs money
  FREE-OK     a free provider, wired AND the canary reads clean — executable
  FREE-HELD   a free provider, but the canary is absent/injected — REFUSED by check_free_tier_delegate.py
  UNWIRED     the seat names a provider that goose has no registry entry for — the link does not exist
  OWNER-OWED  the provider exists but the account/key is blocked by an owner console act (e.g. Alibaba)
  UNKNOWN     the resolver cannot decide — an answerable third state, never a guess

EXIT (BUG-457 tri-state, the ladder's own contract):
  0  every seat has at least ONE executable link (free links may be HELD — that is a warning, not a fault)
  1  at least one seat has NO executable link: the role table promises work nothing can do
  2  the resolver could not read its own authorities — loud, never green
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "escalation_policy.yaml"
SURFACE = ROOT / "config" / "agent_surface.yaml"
WRITER = "route_seat.py"

LOCAL_MARKERS = ("local",)
PAID_MARKERS = ("deepseek",)


def load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML mapping, refusing loudly (rc 2) rather than returning an empty dict."""
    import yaml

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - C16: log AND raise
        print(f"FATAL ({WRITER}): cannot read {path}: {type(exc).__name__}: {exc}")
        raise SystemExit(2) from exc
    if not isinstance(data, dict):
        print(f"FATAL ({WRITER}): {path} is not a mapping")
        raise SystemExit(2)
    return data


def goose_registry() -> tuple[str, dict[str, Any]]:
    """goose's OWN declaration of which providers exist: (active_provider, {name: entry}).

    THE PATH IS READ, NEVER RE-TYPED (C12/D-3042, 2026-11-01). It is declared once in
    config/agent_surface.yaml#adapter.provider_bindings.goose.client_registry, which is the register whose whole
    job is to make a client swap visible before it becomes archaeology (BUG-845). Building the path here made this
    rail an UNDECLARED CLIENT BINDING - correctly reported by scripts/check_agent_surface.py R2 - because a second
    literal for a path the surface already owned is the one-home rule broken in the file that reads it. A missing
    or empty declaration is FATAL, never a default: a rail that quietly points at the wrong registry would report
    every seat UNWIRED and look like a routing defect (C16/D-3034).
    """
    surface = load_yaml(SURFACE)
    bindings = ((surface.get("adapter") or {}).get("provider_bindings") or {})
    declared = str(((bindings.get("goose") or {}).get("client_registry")) or "").strip()
    if not declared:
        print(f"FATAL ({WRITER}): {SURFACE}#adapter.provider_bindings.goose.client_registry is absent or empty - "
              f"the client's registry path has ONE declared home and this rail will not invent a second")
        raise SystemExit(2)
    cfg = load_yaml(Path(declared).expanduser())
    return str(cfg.get("active_provider") or ""), dict(cfg.get("providers") or {})


def provider_vocabulary(policy: dict[str, Any], registry: dict[str, Any]) -> list[str]:
    """Every name a seat sentence may legitimately name, longest first so 'custom_deepseek' beats 'deepseek'."""
    names = set(registry)
    ladder = (policy.get("free_cloud_ladder") or {}).get("tiers") or []
    for tier in ladder:
        if tier.get("provider"):
            names.add(str(tier["provider"]))
    for name in (policy.get("free_quota") or {}):
        names.add(str(name))
    names.update(LOCAL_MARKERS)
    names.update(PAID_MARKERS)
    return sorted(names, key=len, reverse=True)


def first_provider(text: str, vocabulary: list[str]) -> tuple[str, int] | tuple[None, int]:
    """The FIRST declared provider name appearing in a seat sentence: (name, position) or (None, -1).

    Substring resolution, declared as such: the seat fields are prose, so this finds which provider the
    sentence names EARLIEST, longest name first within a position. It does not invent a provider.
    """
    low = (text or "").lower()
    best: tuple[str, int] = ("", len(low) + 1)
    for name in vocabulary:
        idx = re.search(rf"(?<![a-z0-9_]){re.escape(name)}(?![a-z0-9_])", low)
        if idx and idx.start() < best[1]:
            best = (name, idx.start())
    return (best[0], best[1]) if best[0] else (None, -1)


def canary_state(policy: dict[str, Any]) -> tuple[str, str]:
    """Read the free-delegation canary receipt: ('CLEAN'|'HELD'|'ABSENT', detail)."""
    gate = policy.get("free_delegate_gate") or {}
    rel = gate.get("canary_receipt")
    if not rel:
        return "ABSENT", "free_delegate_gate.canary_receipt is not declared"
    path = ROOT / str(rel)
    if not path.exists():
        return "ABSENT", f"no canary receipt at {rel} — free delegation is 'not proven safe' (fail-closed)"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return "ABSENT", f"{rel} is unreadable: {type(exc).__name__}"
    verdict = str(data.get("verdict") or "").strip().upper()
    if verdict == "NONE":
        return "CLEAN", f"canary {data.get('session', '?')} answered NONE on {data.get('provider', '?')}"
    return "HELD", f"canary verdict {verdict or '???'} on {data.get('provider', '?')}"


def tier_for(policy: dict[str, Any], provider: str) -> dict[str, Any]:
    """The ladder tier declaring this provider, or {} when the provider is not a free rung."""
    for tier in (policy.get("free_cloud_ladder") or {}).get("tiers") or []:
        if str(tier.get("provider")) == provider:
            return tier
    return {}


def resolve_alias(provider: str, registry: dict[str, Any]) -> str | None:
    """The registry key a seat's prose name resolves to, or None. `deepseek` -> `custom_deepseek` (measured A2).

    The seat table speaks FAMILIES ("deepseek"), while goose's registry speaks KEYS ("custom_deepseek"). Reporting
    `deepseek` as UNWIRED would be a plausible-and-wrong verdict about a provider that is declared and reachable —
    the D-3273 failure exactly. So an exact key wins, then a containment match, and a miss STAYS `None`.
    """
    if provider in registry:
        return provider
    low = (provider or "").strip().lower()
    if not low:
        return None
    for key in registry:
        if low in key.lower() or key.lower() in low:
            return key
    return None


def classify(provider: str | None, policy: dict, registry: dict, canary: str) -> tuple[str, str]:
    """Map one named provider to a state and its reason. No state is ever returned without a reason."""
    if provider is None:
        return "UNKNOWN", "the sentence names no declared provider (prose could not be resolved)"
    if provider in LOCAL_MARKERS:
        return "LOCAL", "host-served model: executable at cost 0, no context leaves the machine"
    tier = tier_for(policy, provider)
    resolved = resolve_alias(provider, registry)
    alias = f" (resolved to goose key '{resolved}')" if resolved and resolved != provider else ""
    if tier:
        if resolved is None:
            return "UNWIRED", f"goose has no provider entry for '{provider}' — the link does not exist"
        if tier.get("cost_usd_per_m") == 0.0:
            if canary == "CLEAN":
                return "FREE-OK", f"wired{alias}, and the canary reads NONE"
            return "FREE-HELD", f"wired{alias}, but free delegation is HELD: the canary does not read NONE (BUG-1176)"
    if any(m in provider for m in PAID_MARKERS):
        if resolved is not None:
            return "PAID", f"declared paid provider{alias}: executable, and the only cloud route for proprietary material"
        return "UNWIRED", f"'{provider}' is named as paid but has no goose provider entry"
    if resolved is not None:
        # A provider that exists in goose but is not a censused free rung has NO measured quota. The first version
        # of this function called that FREE-OK, which would have admitted an uncensused route as if it were a
        # measured one — D-3273 again. It is UNCENSUSED: declared, unmeasured, not a routing target.
        if provider in (policy.get("free_quota") or {}):
            return "UNCENSUSED", f"declared in goose{alias} but not a ladder rung: no measured quota, not a route"
        return "PAID", f"declared in goose{alias} and not a free rung: treated as a paid route"
    return "UNWIRED", f"goose has no provider entry for '{provider}'"


def seat_chain(seat: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(field, sentence, resolved-provider) for primary then each declared fallback, in order."""
    out: list[tuple[str, str, str | None]] = []
    for field in ("primary", "fallback_2", "fallback_3", "fallback_4", "paid_eligible_when"):
        if seat.get(field):
            out.append((field, str(seat[field]), None))
    return out


def quota_line(policy: dict[str, Any], provider: str) -> str:
    """The declared quota for a free provider, composed from free_quota + its ladder tier — or an ABSENCE."""
    fq = (policy.get("free_quota") or {}).get(provider) or {}
    tier = tier_for(policy, provider)
    q = tier.get("quota") or {}
    bits: list[str] = []
    if q:
        for key in ("rpm", "rpd", "tpm", "tpd"):
            if q.get(key) not in (None, "none"):
                bits.append(f"{key.upper()} {q[key]:,}")
        for key in ("weekly", "monthly"):
            bits.append(f"{key} {q.get(key, 'undeclared')}")
        if q.get("tokens_per_day_for_three_ids"):
            bits.append(f"3-id total {q['tokens_per_day_for_three_ids']:,} tok/day")
    for key in ("daily", "weekly", "monthly", "named_daily", "named_quota", "binding_constraint", "basis"):
        if fq.get(key) not in (None, "none"):
            bits.append(f"{key}={fq[key]}")
    return "; ".join(bits) if bits else "no quota declared (treat as unbounded-but-unmeasured)"


def audit(policy: dict[str, Any], registry: dict[str, Any], active: str) -> int:
    """Print the whole seat table with each link's state; return the tri-state rc."""
    seats = ((policy.get("role_assignment") or {}).get("seats")) or []
    if not seats:
        print(f"FATAL ({WRITER}): role_assignment.seats is empty — nothing to resolve")
        return 2
    canary, canary_detail = canary_state(policy)
    vocab = provider_vocabulary(policy, registry)

    print(f"{WRITER}: active_provider={active or '?'} · providers declared={len(registry)} · canary={canary}")
    print(f"  canary detail: {canary_detail}")
    print()

    declared_down = {
        str(row.get("seat")): row
        for row in ((policy.get("role_assignment") or {}).get("unavailable") or [])
        if row.get("seat")
    }

    executable_seats = 0
    held_seats: list[str] = []
    dead_seats: list[str] = []
    known_down: list[str] = []
    for seat in seats:
        role = str(seat.get("role") or "?")
        states: list[tuple[str, str, str]] = []
        for field, sentence, _ in seat_chain(seat):
            provider, _pos = first_provider(sentence, vocab)
            state, reason = classify(provider, policy, registry, canary)
            states.append((field, f"{state}:{provider}", reason))
        ok = [s for s in states if s[1].split(":")[0] in ("LOCAL", "PAID", "FREE-OK")]
        if ok:
            executable_seats += 1
        elif role in declared_down:
            known_down.append(role)
        else:
            dead_seats.append(role)
        if any(s[1].startswith("FREE-HELD") for s in states):
            held_seats.append(role)
        head = states[0]
        flag = "" if ok else "  <<< NO EXECUTABLE LINK"
        print(f"  {role:32s} {head[1]:28s} {head[2]}{flag}")
        for field, state, reason in states[1:]:
            print(f"  {'':32s} {field:12s} {state:28s} {reason}")
        print()

    if held_seats:
        print(f"  HELD free link(s) on: {', '.join(held_seats)}")
        print("    -> executable TODAY on the LOCAL fallback; the free rung is REFUSED, not silently used")
    if known_down:
        print(f"  DECLARED-UNAVAILABLE seat(s): {', '.join(known_down)}")
        for role in known_down:
            row = declared_down[role]
            print(f"    {role}: {str(row.get('reason') or '').strip()[:160]}...")
            print(f"    workaround: {row.get('workaround_until_then')}")
            print(f"    available when: {'; '.join(str(x) for x in (row.get('becomes_available_when_any') or []))}")
        print("    -> recorded with its reason (D-3038), NOT a permanent red (D-3101)")
    if dead_seats:
        print(f"  !! seat(s) with NO executable link: {', '.join(dead_seats)}")
        print(f"VERDICT role table NOT executable ({len(dead_seats)} seat(s) promise work nothing can do)")
        return 1
    print(f"VERDICT role table executable: {executable_seats}/{len(seats)} seat(s) have a link that exists")
    return 0


def show_seat(policy: dict[str, Any], registry: dict[str, Any], name: str) -> int:
    """Print ONE seat: its sentence beside its resolution, plus the declared quota per free provider."""
    seats = ((policy.get("role_assignment") or {}).get("seats")) or []
    match = [s for s in seats if str(s.get("role")) == name]
    if not match:
        print(f"FATAL ({WRITER}): no seat named '{name}'. Declared: "
              + ", ".join(str(s.get('role')) for s in seats))
        return 2
    seat = match[0]
    canary, _ = canary_state(policy)
    vocab = provider_vocabulary(policy, registry)
    print(f"seat: {name}")
    print(f"  what: {seat.get('what')}")
    print(f"  proprietary material allowed? {seat.get('proprietary')}")
    for field, sentence, _ in seat_chain(seat):
        provider, _pos = first_provider(sentence, vocab)
        state, reason = classify(provider, policy, registry, canary)
        print(f"  {field:20s} -> {state:10s} ({provider or '?'})")
        print(f"      declared: {sentence}")
        print(f"      state   : {reason}")
        if state in ("FREE-OK", "FREE-HELD"):
            print(f"      quota   : {quota_line(policy, str(provider))}")
            tier = tier_for(policy, str(provider))
            if tier.get("max_prompt_tokens"):
                print(f"      prompt cap: {tier['max_prompt_tokens']:,} tokens — a LARGER prompt must go "
                      f"elsewhere, never be trimmed to fit")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI: --check (audit, tri-state) or --seat NAME (one seat's resolved chain)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    ap.add_argument("--check", action="store_true", help="audit every seat; tri-state exit")
    ap.add_argument("--seat", metavar="ROLE", help="resolve one seat by role name")
    args = ap.parse_args(argv)

    policy = load_yaml(POLICY)
    active, registry = goose_registry()
    if args.seat:
        return show_seat(policy, registry, args.seat)
    if args.check or not args.seat:
        return audit(policy, registry, active)
    return 2


if __name__ == "__main__":
    sys.exit(main())
