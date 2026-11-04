#!/usr/bin/env python3
"""route_seat.py — resolve WHICH model a seat actually runs on, and audit that every link EXISTS.

WHY THIS SCRIPT EXISTS (A1/A3, 2026-11-01). `config/escalation_policy.yaml` declares
`role_assignment.seats` — seven seats, each with a primary and up to three fallbacks — and a `free_quota` block.
MEASURED at the time of writing: `grep -rn "role_assignment|free_quota"` over `*.py/*.sh`/justfile returned
ZERO consumers, so the whole table was a RATIFIED PROPOSAL with nothing executing it, the same shape as
BUG-1148 (`config/model_roles.yaml`, then a GENERATED FACE WITH ZERO READERS). A declaration whose referent
is absent (D-3034) reads as a capability and behaves as a wish. This script is the consumer.

⚠ THAT ANALOGY IS NOW HISTORY, AND IT IS KEPT AS HISTORY RATHER THAN DELETED (D-3038: a stale promise in a comment
is how a later reader rebuilds a model a measurement already refuted). `config/model_roles.yaml` is no longer
reader-less: `scripts/check_seat_claim.py` contests it on the `health` ladder against a side-effect-free
re-derivation (BUG-1148 FIXED 2026-11-03, `d2dc9715`). What survives is the part that matters here — the generated
face still carries NO ROUTE, and neither does its reader. A READER is not a ROUTE.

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
  FREE-OK     a free provider, wired AND the child surface measured clean — executable
  FREE-HELD   a free provider, wired, but its reading is not CLEAN (ABSENT, VOID, HELD or STALE) — REFUSED by
              check_free_tier_delegate.py; VOID means the reading was taken by an instrument that could not see
              the surface (BUG-1220)
  UNWIRED     the seat names a provider that goose has no registry entry for — the link does not exist
  OWNER-OWED  the provider exists but the account/key is blocked by an owner console act (e.g. Alibaba)
  UNKNOWN     the resolver cannot decide — an answerable third state, never a guess

  * MEASURED (D-3285, 2026-11-02): whether the table obeys its OWN declared law —
    `role_assignment.seat_invariants`. This half was MISSING and its absence had a measured cost: on 2026-11-02
    this script returned rc 0 over a `session_host` seat whose primary was LOCAL, one day after D-3284 was
    ratified to forbid exactly that. The instrument was not broken; it answered the only question it was asked
    ("does a link exist?") and its verdict was READ as a statement about the table (D-3273). A link that exists
    and may not hold its seat is a fault, so it is now asked: a hosting seat that resolves LOCAL is a FAULT
    (S2), a seat that hosts without being declared a host is a FAULT (S1), and a seat with no `what` or no
    `proprietary` flag is a FAULT (S3) — the two fields the routing contract joins on.

EXIT (BUG-457 tri-state, the ladder's own contract):
  0  every seat has at least ONE executable link (free links may be HELD — that is a warning, not a fault)
     AND the table obeys every declared seat invariant
  1  at least one seat has NO executable link (the role table promises work nothing can do), OR the table
     CONTRADICTS its own invariants (a link that exists but may not hold its seat — D-3285)
  2  the resolver could not read its own authorities, or its own known-answer controls did not fire — loud,
     never green
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "escalation_policy.yaml"
SURFACE = ROOT / "config" / "agent_surface.yaml"
ENGINE = ROOT / "config" / "engine.yaml"
WRITER = "route_seat.py"

LOCAL_MARKERS = ("local",)
PAID_MARKERS = ("deepseek",)

sys.path.insert(0, str(ROOT))
# C21 / BUG-1216: the canary has ONE reader. This file carried its own copy of canary_state(), and BOTH copies
# read a receipt's verdict without its PROVIDER — so a clean canary on one free rung marked every free link
# FREE-OK, which is what the audit below would have printed to the next reader. One receipt, one reader.
from scripts.check_free_tier_delegate import read_canary, state_for  # noqa: E402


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
                return "FREE-OK", f"wired{alias}, and the CHILD SURFACE is measured clean on this wire"
            # D-3038 2026-11-03: this sentence read "the canary does not read NONE (BUG-1176)" while the actual
            # state had become VOID — a reading taken on a child carrying the client's own skill library. "Does
            # not read NONE" is true of VOID and tells the reader nothing about WHY, so the state is named.
            return "FREE-HELD", (f"wired{alias}, but free delegation is HELD: the free child reads {canary or 'ABSENT'} "
                                 f"— not CLEAN, so check_free_tier_delegate.py refuses it (BUG-1220/BUG-1176)")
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


def conformance_faults(policy: dict[str, Any], states: dict[str, list[tuple[str, str, str]]]) -> list[str]:
    """The seat table's OWN law (D-3285) — every way the declared table contradicts `seat_invariants`.

    `states` maps a seat role to its resolved chain, in the SAME rows the audit prints, so the check can never
    drift from the reading it judges. An EMPTY list means the table obeys its invariants; None (returned by the
    caller as rc 2) means the declaration is absent and the question cannot be asked at all — refusing to infer
    is not declining to check (D-3273).
    """
    invariants = (policy.get("role_assignment") or {}).get("seat_invariants") or {}
    hosting = [str(x) for x in (invariants.get("hosting_seats") or [])]
    local_may_host = invariants.get("local_may_host_a_session")
    seats = ((policy.get("role_assignment") or {}).get("seats")) or []
    faults: list[str] = []

    for seat in seats:
        role = str(seat.get("role") or "?")
        hosting_flag = seat.get("hosts_a_session") is True
        # S3 — the two fields the routing contract joins on.
        for field in ("what", "proprietary"):
            if seat.get(field) in (None, ""):
                faults.append(f"S3 {role}: declares no `{field}`, so the table cannot be matched to a task class "
                              f"(or to the material it may carry)")
        # S1 — a host nobody declared is a route nothing governs.
        if hosting_flag and role not in hosting:
            faults.append(f"S1 {role}: declares hosts_a_session: true but is not named in hosting_seats "
                          f"{hosting} — a host the invariants do not know about")
        # S2 — the 2026-11-02 shape: a hosting seat whose link is the tier D-3284 measured as unfit to host.
        if hosting_flag and local_may_host is False:
            for field, state, _reason in states.get(role, []):
                if state.split(":")[0] == "LOCAL":
                    faults.append(f"S2 {role}.{field} resolves LOCAL while local_may_host_a_session is false — "
                                  f"this is the geometry+lifecycle failure D-3284 measured, so it is a FAULT "
                                  f"and not a fallback (point the seat at the paid host; do not raise the flag)")
    return faults


def provider_home(name: str, policy: dict, surface: dict, engine: dict) -> tuple[str, str]:
    """WHICH HOME speaks for ONE provider the CLIENT declares — the join BUG-1169 asked for, and nothing more.

    MEASURED 2026-11-04, and it is why this function exists in the SHAPE it has. The client's registry carried
    `configured: true` on TEN of ten ids, including the seven it had DISABLED, so a flag that survives disablement
    cannot be a capability reading — it records that a credential was once stored, not that a vendor answers.
    `enabled: true` is not reachability either: nvidia and zai read `enabled: false` and BOTH ANSWERED this sitting
    (sessions 20261104_22/23), because an explicit `--provider` overrides the client's default set. So this join
    never grades a provider by its flags. It answers the only mechanical question left: does any home in this
    repository hold a claim about it?

    THE STATES ARE ABOUT HOMES, NOT HEALTH (D-3273). A provider with a home is one an instrument can SPEAK about;
    a provider with no home is one where nothing would notice if it died. That distinction is the defect BUG-1169
    names ("a future reader can believe it has three fallbacks when it has none"), and it is invisible to every
    reading that starts from the flag.
    """
    bindings = ((surface.get("adapter") or {}).get("provider_bindings") or {}).get("goose") or {}
    harnesses = (engine.get("harnesses") or {})
    if name and name == str(bindings.get("provider") or "").strip():
        return "LOCAL-IDENTITY", "agent_surface.yaml#adapter.provider_bindings.goose.provider"
    if name and name in (str(harnesses.get("goose_provider_id") or "").strip(),
                         str(harnesses.get("escalation_provider_id") or "").strip()):
        return "ESCALATION-IDENTITY", "config/engine.yaml#harnesses.*_provider_id"
    tier = tier_for(policy, name) or {}
    if tier:
        cost = tier.get("cost_usd_per_m")
        kind = "LADDER-FREE" if cost == 0.0 else "LADDER-PAID"
        return kind, f"ladder tier {tier.get('id')} (cost {cost} USD/M tok)"
    return "UNWATCHED", "no home in this repository holds a claim about it — nothing here would notice if it died"


def provider_report(policy: dict, registry: dict, active: str) -> int:
    """Print the client's provider set joined to the homes that can speak for each one. NEVER changes the rc.

    WHY IT CANNOT FAIL THE LADDER, stated so a future reader does not "fix" it into a rail. Enabling or disabling
    a client provider is an OWNER ACT, not a repository fault (BUG-1169's own word: OWNER-OWED), and a rail that
    turned red on an owner decision would spend its authority on the owner's configuration instead of on defects
    (D-3273/BUG-1136). The finding this prints — a provider ENABLED with no home — is loud in exactly the place a
    reader looks when they are about to trust a fallback.
    """
    surface = load_yaml(SURFACE)
    engine = load_yaml(ENGINE)
    enabled = [name for name, entry in registry.items() if (entry or {}).get("enabled")]
    configured = [name for name, entry in registry.items() if (entry or {}).get("configured")]
    print()
    print(f"client providers: {len(registry)} declared · {len(enabled)} enabled · {len(configured)} configured "
          f"· active_provider={active or '?'}")
    if configured and len(configured) == len(registry):
        print("  NOTE: `configured:` is true on EVERY id, so it is not evidence of anything — it survives "
              "disablement (BUG-1169, MEASURED 2026-11-04)")
    for name in sorted(registry, key=lambda n: (not (registry[n] or {}).get("enabled"), n)):
        entry = registry.get(name) or {}
        home, why = provider_home(name, policy, surface, engine)
        flag = "enabled " if entry.get("enabled") else "disabled"
        mark = "" if home != "UNWATCHED" else "  <- enabled and UNWATCHED" if entry.get("enabled") else ""
        print(f"  {name:22s} {flag}  {home:18s} {why}{mark}")
    unwatched_enabled = [n for n in enabled if provider_home(n, policy, surface, engine)[0] == "UNWATCHED"]
    if unwatched_enabled:
        print(f"  OWNER-OWED: {', '.join(sorted(unwatched_enabled))} is ENABLED in the client and no home here "
              f"measures it. Either declare it (a ladder tier, or an identity slot) or disable it — a route with "
              f"no home is a capability a reader can only take on faith")
    return 0


def conformance_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the conformance check (BUG-492/D-3036): a probe never seen to answer is a comment.

    Each control is a SYNTHETIC table whose expected verdict is known by construction, so the check is proved to
    FIRE on the defect as well as to stay quiet on the correct table — one direction alone is a rubber stamp.
    """
    def table(seats: list[dict[str, Any]], hosting: list[str], local_may_host: bool) -> dict[str, Any]:
        return {"role_assignment": {"seats": seats,
                                    "seat_invariants": {"hosting_seats": hosting,
                                                        "local_may_host_a_session": local_may_host}}}
    local_seat = {"role": "conductor", "what": "holds the plan", "proprietary": True, "hosts_a_session": True}
    paid_seat = dict(local_seat)
    local_states = {"conductor": [("primary", "LOCAL:local", "host-served")]}
    paid_states = {"conductor": [("primary", "PAID:deepseek", "declared paid provider")]}
    undeclared_host = table([{**paid_seat, "role": "side_hustle"}], ["conductor"], False)
    missing_fields = table([{"role": "conductor", "hosts_a_session": True}], ["conductor"], False)
    plain = table([{"role": "instrument", "what": "one bounded hop", "proprietary": False}], ["conductor"], False)
    return [
        ("the 2026-11-02 shape: a HOSTING seat on a LOCAL link is a FAULT", bool(
            conformance_faults(table([local_seat], ["conductor"], False), local_states))),
        ("the same seat pointed at the PAID link is NOT a fault (the check is about the link, not the seat)",
         conformance_faults(table([paid_seat], ["conductor"], False), paid_states) == []),
        ("a seat that hosts WITHOUT being declared a host is a FAULT (S1)", bool(
            conformance_faults(undeclared_host, {"side_hustle": paid_states["conductor"]}))),
        ("a seat with no `what`/`proprietary` is a FAULT (S3)", bool(
            conformance_faults(missing_fields, {"conductor": paid_states["conductor"]}))),
        ("an instrument seat that never hosts is quiet in both directions (no false positive)",
         conformance_faults(plain, {}) == []),
        ("local_may_host_a_session: true LICENSES a local host, so the check is read from the declaration",
         conformance_faults(table([local_seat], ["conductor"], True), local_states) == []),
        # ── BUG-1169: the provider join. Each control is a HOME question, never a health question, and the pair
        #    matters: one asserts a declared id RESOLVES, the other asserts an undeclared one does not get a home
        #    by being enabled (a flag that could manufacture a home would reintroduce the defect).
        ("a provider named by the surface's goose.provider resolves to LOCAL-IDENTITY",
         provider_home("maxwell_omlx", {}, {"adapter": {"provider_bindings": {"goose": {"provider": "maxwell_omlx"}}}},
                       {})[0] == "LOCAL-IDENTITY"),
        ("a provider named by engine.yaml's escalation slot resolves to ESCALATION-IDENTITY",
         provider_home("custom_deepseek", {}, {},
                       {"harnesses": {"escalation_provider_id": "custom_deepseek"}})[0] == "ESCALATION-IDENTITY"),
        ("a provider with no home is UNWATCHED even when the client ENABLES it (a flag cannot buy a home)",
         provider_home("ollama", {}, {}, {})[0] == "UNWATCHED"),
        ("a ladder rung resolves by its DECLARED cost, not by its name",
         provider_home("nvidia", {"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0}]}}, {}, {})[0] == "LADDER-FREE"),
    ]


def audit(policy: dict[str, Any], registry: dict[str, Any], active: str) -> int:
    """Print the whole seat table with each link's state; return the tri-state rc."""
    seats = ((policy.get("role_assignment") or {}).get("seats")) or []
    if not seats:
        print(f"FATAL ({WRITER}): role_assignment.seats is empty — nothing to resolve")
        return 2
    reading = read_canary(policy.get("free_delegate_gate") or {})
    canary, canary_detail = str(reading.get("state") or "ABSENT"), str(reading.get("detail") or "")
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
    by_role: dict[str, list[tuple[str, str, str]]] = {}
    held_seats: list[str] = []
    dead_seats: list[str] = []
    known_down: list[str] = []
    for seat in seats:
        role = str(seat.get("role") or "?")
        states: list[tuple[str, str, str]] = []
        for field, sentence, _ in seat_chain(seat):
            provider, _pos = first_provider(sentence, vocab)
            # BUG-1216: the receipt is asked about THIS provider. Reading it once for the whole table is what
            # let one clean canary mark every free link FREE-OK.
            state, reason = classify(provider, policy, registry, state_for(reading, str(provider or ""))[0])
            states.append((field, f"{state}:{provider}", reason))
        by_role[role] = states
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
    invariants = (policy.get("role_assignment") or {}).get("seat_invariants")
    if not isinstance(invariants, dict) or not invariants.get("hosting_seats"):
        print(f"FATAL ({WRITER}): role_assignment.seat_invariants declares no hosting_seats — the table's own law "
              f"is absent, so 'does every seat obey it?' cannot be asked (D-3285/D-3273: refuse, never infer)")
        return 2
    faults = conformance_faults(policy, by_role)
    if faults:
        print("  !! the table CONTRADICTS its own seat invariants (D-3285) — a link that exists and may not hold"
              " its seat is a fault, and it is the shape this rail was blind to until 2026-11-02:")
        for fault in faults:
            print("     " + fault)
    if dead_seats:
        print(f"  !! seat(s) with NO executable link: {', '.join(dead_seats)}")
    if dead_seats or faults:
        print(f"VERDICT role table NOT executable ({len(dead_seats)} seat(s) promise work nothing can do, "
              f"{len(faults)} invariant fault(s))")
        return 1
    print(f"VERDICT role table executable: {executable_seats}/{len(seats)} seat(s) have a link that exists"
          f" and obeys every declared seat invariant")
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
    reading = read_canary(policy.get("free_delegate_gate") or {})
    vocab = provider_vocabulary(policy, registry)
    print(f"seat: {name}")
    print(f"  what: {seat.get('what')}")
    print(f"  proprietary material allowed? {seat.get('proprietary')}")
    for field, sentence, _ in seat_chain(seat):
        provider, _pos = first_provider(sentence, vocab)
        state, reason = classify(provider, policy, registry, state_for(reading, str(provider or ""))[0])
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
    ap.add_argument("--selftest", action="store_true",
                    help="the conformance check's KNOWN-ANSWER controls, no policy read (D-3285/BUG-492)")
    ap.add_argument("--seat", metavar="ROLE", help="resolve one seat by role name")
    ap.add_argument("--providers", action="store_true",
                    help="print the client's provider set joined to the homes that can speak for each (BUG-1169)")
    args = ap.parse_args(argv)

    controls = conformance_controls()
    if args.selftest:
        for name, ok in controls:
            print(("  PASS" if ok else "  FAIL") + "  " + name)
        fired = sum(1 for _, ok in controls if ok)
        print(f"selftest: {fired}/{len(controls)} control(s) answered as declared")
        return 0 if fired == len(controls) else 1

    policy = load_yaml(POLICY)
    if args.providers:
        active, registry = goose_registry()
        return provider_report(policy, registry, active)
    if args.seat:
        active, registry = goose_registry()
        return show_seat(policy, registry, args.seat)
    if args.check or not args.seat:
        # A control nothing runs is a comment (BUG-492): the check proves it FIRES on a synthetic fault table
        # before it is trusted to judge the live one, and a control that does not fire makes the LIVE verdict
        # unreadable rather than green (rc 2 — "cannot measure", never "no faults").
        print(f"seat-conformance controls: {sum(1 for _, ok in controls if ok)}/{len(controls)}")
        for name, ok in controls:
            if not ok:
                print(f"  !! control did not fire: {name}")
        if any(not ok for _, ok in controls):
            print(f"FATAL ({WRITER}): the conformance check's own controls did not answer — its live verdict is "
                  f"unreadable, so this is NOT a quiet pass (D-3273)")
            return 2
        active, registry = goose_registry()
        rc = audit(policy, registry, active)
        # BUG-1169: the client's own provider flags joined to the homes that can speak for each one. Printed,
        # never merged into the rc: see provider_report's docstring for why an owner act is not a fault.
        provider_report(policy, registry, active)
        return rc
    return 2


if __name__ == "__main__":
    sys.exit(main())
