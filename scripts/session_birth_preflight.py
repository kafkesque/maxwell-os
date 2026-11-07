#!/usr/bin/env python3
"""session_birth_preflight.py — THE BIRTH READING: may the provider this conversation was BORN on carry the class
this sitting asserts, and what does that provider cost per hour?

WHY THIS EXISTS (BUG-1174). The routing contract in config/escalation_policy.yaml#task_class_routing governs what
may ESCALATE. It cannot see what a SESSION is, and a session keeps the provider it is born with — so an agentic
sitting born on a paid provider bills every turn of that sitting, including the majority whose content is reading
state and choosing the next step. MEASURED 2026-10-29: one user session ran 2,137 calls / 206.4 M input tokens /
4.93 USD on the ESCALATION provider while the declaration called its high-volume classes local. Every individual
escalation was legitimate; the BIRTH was never a decision anyone looked at. Birth is the one decision in the turn
with no announcement, which is the same shape `just health-boot` (BUG-1157) and the engine guard (BUG-1160) were
made whole-set for.

WHAT IT MEASURES, AND WHAT IT MAY NOT CLAIM (D-3273 — a verdict may not claim more than its instrument).
  MEASURED: which provider the newest USER session was actually BORN on, read from the harness's own store
    through scripts/goose_profile.py (the ONE birth reader — this file never opens that store itself); the TIER
    that provider occupies, READ from the declarations and never sniffed
    (config/engine.yaml#harnesses.local_provider_id, goose_provider_id and escalation_provider_id, and
    config/escalation_policy.yaml#free_cloud_ladder); the REQUIREMENT the asserted class implies, READ from
    task_class_routing and role_assignment.seat_invariants; and the session's own burn, through
    pipeline/delegation_economy.py's burn_report (the ONE burn reader).
  READ, NOT VERIFIED: that a provider the declaration calls LOCAL is in fact served on this machine. The tier is a
    DECLARATION reading; the engine's own liveness is a different instrument (scripts/check_harness_homes.py reads
    the engine's counter witness). A green here is not greenness about the engine.
  MAY NOT CLAIM: that a correct birth is a correct SITTING. This decides the birth, and nothing downstream of it.

THE ASYMMETRY THAT MAKES THIS MORE THAN A NAG (D-3284/D-3285). A LOCAL birth is NOT "better", and this instrument
must not be read as a preference for one. `orchestration` is the CONDUCTOR seat, and
role_assignment.seat_invariants declares `local_may_host_a_session: false`: a local model is an INSTRUMENT, never a
conductor, because a sitting hosted locally MEASURED 3.81 h of engine wall clock over 245 completions for 0 commits
(D-3284 §1) on GEOMETRY and LIFECYCLE, not on preference. So the requirement is TWO-SIDED: a `local_mandatory`
class must not leave the machine, and a session-hosting class must not be hosted on it. An instrument that only
checked the first side would report the ratified configuration as a fault — which is exactly the mistake
scripts/route_seat.py made on 2026-11-02 and now has a control against.

STATES (each is an answer, never a silence):
  LOCAL        the born provider IS the declared local instrument (local_provider_id)
  PAID         the born provider IS the declared conductor (goose_provider_id)
  FREE         the born provider IS a tier of the free ladder
  UNDECLARED   none of the three — an undeclared route is not "probably paid" (D-3034)

EXIT (BUG-457 tri-state, the ladder's own contract):
  0  the birth matches the class the sitting asserts, and a PAID birth states a MEASURED cost
  1  BREACH: a `local_mandatory` class born off LOCAL (the BUG-1174 hole), a session-hosting class born LOCAL
     (seat_invariants S2, D-3284), or a class the declaration's own `unrecognised_class_verdict` DENIES
  2  CANNOT DECIDE: no session row, no USER row, a row recording no provider, an undeclared provider, a FREE birth
     of a session-hosting class (the ladder's sovereignty_rule is PROSE this instrument cannot machine-read), or a
     PAID birth whose burn is UNMEASURED — a cost nobody measured cannot be ACKNOWLEDGED

WHERE THE CLASS COMES FROM (BUG-222, D-3317) — THE HOLE THIS CLOSES. The class is not this instrument's to
invent, and it is not a CLI default. It is DECLARED ON THE BOOT FACE — `agent/session_seed.yaml#sitting.class`,
whose home and key names are themselves declarations (`config/escalation_policy.yaml#
birth_preflight.sitting_declaration`) — TOGETHER WITH the moment it was declared (`sitting.declared_at`). The
sitting writes it; this instrument only reads it. MEASURED BEFORE THE CHANGE: the justfile line carried
`class="orchestration"`, so every invocation answered for the sitting with a value the sitting never asserted —
and `just birth-preflight class=delegation`, the form the declaration itself printed, passes the LITERAL string
`class=delegation` to `--class` (just binds recipe parameters POSITIONALLY; `name=value` overrides a VARIABLE,
not a parameter), so the one documented override ran an unrecognised class. Two rules make the declaration bind,
and neither of them guesses:

  * NO DECLARATION IS NOT A DEFAULT. No class on the boot face and no `--class` is CANNOT DECIDE. An absent
    assertion read as a default is the BUG-1174 disease one level up (D-3034/D-3283).

  * A DECLARATION DATED BEFORE THE SESSION WAS BORN IS NOT THIS SITTING'S. `declared_at` is joined to the newest
    USER session's own `created_at` (MEASURED 2026-11-05: the store records `created_at` in UTC), so an inherited
    declaration is LOUD — CANNOT DECIDE with both stamps printed — instead of reading as this sitting's claim.
    The asymmetry mirrors the burn rule on purpose: this gate may only DOWNGRADE A GREEN, never launder a
    BREACH, because a stale class cannot make a real breach look better.

An explicit `--class` still works and is recorded as `class_source: argument`. The two sources are NEVER collapsed
on the receipt: "the sitting said so" and "the boot face said so" are different evidence.

WHAT THIS INSTRUMENT MAY NOT CLAIM ABOUT THE DECLARATION (D-3273). `declared_at` is a DECLARATION, corroborated by
the commit that carries the seed edit, and NOT verified here — a date is a number a human can type. The gate is a
join, not a signature.

NOT WIRED INTO THE LADDER, DELIBERATELY. This is a pre-sitting reading, not a whole-set scan: only the sitting can
DECLARE its class, and a rail that answered for it would be inventing the value it exists to check (that is exactly
what the removed `orchestration` default was doing). `just health` keeps the declaration-side questions
(check_harness_homes, route_seat --check, goose_profile --check); this answers the birth-side question they
structurally cannot.

Usage:
  just birth-preflight                                            # the class is READ from the boot face
  python3 scripts/session_birth_preflight.py --record
  python3 scripts/session_birth_preflight.py --class delegation --record   # an explicit assertion
  python3 scripts/session_birth_preflight.py --selftest
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from datetime import datetime, timezone
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[1]
POLICY = REPO / "config" / "escalation_policy.yaml"
WRITER = "scripts/session_birth_preflight.py"

#: BUG-222/D-3317: the two sources a class can come from, RECORDED APART and never collapsed. "The sitting said
#: so" and "the boot face said so" are different evidence, and a later reader must be able to tell which he has.
SOURCE_ARGUMENT, SOURCE_SEED = "argument", "seed"

#: The declaration block's own keys. The HOME (which file) is a declaration too, and is read from
#: config/escalation_policy.yaml#birth_preflight.sitting_declaration — never typed here (C12).
SITTING_KEYS = ("home", "class_key", "stamp_key")

#: THE ABI. 0 / 1 / 2 are the ladder's own tri-state (BUG-457) and are not configuration.
EXIT_OK, EXIT_BREACH, EXIT_CANNOT_DECIDE = 0, 1, 2

#: The four tiers a born provider can occupy. LOCAL/PAID/FREE are the ladder's vocabulary; UNDECLARED is the
#: absence of a classification and is NEVER folded into PAID (D-2957/D-3034).
LOCAL, PAID, FREE, UNDECLARED = "LOCAL", "PAID", "FREE", "UNDECLARED"

#: What a class REQUIRES of its birth. NOT_LOCAL is a requirement in its own right (D-3284 S2), not a negation.
REQ_LOCAL, REQ_NOT_LOCAL, REQ_ANY, REQ_DENY = "LOCAL", "NOT_LOCAL", "ANY", "DENY"

#: The required keys, named once so a missing one is a FATAL instead of a silent default (C16).
LAW_KEYS = ("local_mandatory", "conductor_seat", "cloud_eligible", "unrecognised_class_verdict",
            "local_may_host_a_session")


def _yaml(path: pathlib.Path) -> dict[str, Any]:
    """Parse one declared YAML home.

    Args:
        path: the file to read.

    Returns:
        The parsed document.

    Raises:
        SystemExit: when the file cannot be read or parsed — this instrument never falls back to a default.
    """
    import yaml

    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 — any failure means the law cannot be read
        raise SystemExit(f"FATAL ({WRITER}): {path} cannot be read ({type(exc).__name__}: {exc}) — a law this "
                         f"instrument cannot read is not a law it may assume") from exc


def law_of(policy: dict[str, Any]) -> dict[str, Any]:
    """The class law, read out of the declaration rather than restated here (C12).

    Args:
        policy: the parsed config/escalation_policy.yaml.

    Returns:
        dict with the three class lists, the unrecognised-class verdict and the S2 flag.

    Raises:
        SystemExit: when any part of the law is absent — an absent law reads as a capability and behaves as a wish
            (D-3034).
    """
    routing = policy.get("task_class_routing") or {}
    invariants = (policy.get("role_assignment") or {}).get("seat_invariants") or {}
    law = {
        "local_mandatory": routing.get("local_mandatory"),
        "conductor_seat": routing.get("conductor_seat"),
        "cloud_eligible": routing.get("cloud_eligible"),
        "unrecognised_class_verdict": routing.get("unrecognised_class_verdict"),
        "local_may_host_a_session": invariants.get("local_may_host_a_session"),
    }
    absent = [key for key in LAW_KEYS if law[key] is None or law[key] == ""]
    if absent:
        raise SystemExit(f"FATAL ({WRITER}): config/escalation_policy.yaml declares no "
                         f"{absent[0]!r} — the birth preflight's requirement cannot be derived without it (C16)")
    # A CLASS IN TWO LISTS CANNOT BE JUDGED, and resolving it by list order would make the verdict depend on the
    # ORDER of a declaration — a property nobody reading the file can see (C16). Refuse instead.
    declared = [name for key in ("local_mandatory", "conductor_seat", "cloud_eligible") for name in law[key]]
    doubled = sorted({name for name in declared if declared.count(name) > 1})
    if doubled:
        raise SystemExit(f"FATAL ({WRITER}): the class {doubled[0]!r} appears in more than one "
                         f"task_class_routing list — two requirements for one class is a declaration that cannot "
                         f"be judged, and picking one by list order would be an invented rule (C16)")
    return law


def sitting_declaration(policy: dict[str, Any]) -> dict[str, str]:
    """WHERE a sitting's class is declared — read from the declaration, never restated here (C12).

    WHY THE HOME IS A DECLARATION AND NOT A CONSTANT IN THIS FILE. BUG-222's residue was not a missing reader: it
    was that the class had NO home at all, so the only place anyone could name it was a caller's argument. Putting
    the home here would repeat D-2642's second-home defect one step further out — a reader that knows a path the
    rest of the repo does not is a path that silently stops matching.

    Args:
        policy: the parsed config/escalation_policy.yaml.

    Returns:
        dict with `home` (repo-relative path), `class_key` and `stamp_key` (dotted keys inside that file).

    Raises:
        SystemExit: when any of the three is absent — an absent home reads as a capability and behaves as a wish
            (D-3034), and a fallback path here would be exactly the inventing this instrument forbids.
    """
    block = (policy.get("birth_preflight") or {}).get("sitting_declaration") or {}
    absent = [key for key in SITTING_KEYS if not str(block.get(key) or "").strip()]
    if absent:
        raise SystemExit(f"FATAL ({WRITER}): config/escalation_policy.yaml#birth_preflight.sitting_declaration "
                         f"declares no {absent[0]!r} — without it the class has no declared home to read, and "
                         f"this instrument may not invent one (D-3034/C16)")
    return {key: str(block[key]).strip() for key in SITTING_KEYS}


def _dotted(document: Any, dotted: str) -> Any:
    """Follow one dotted key path through parsed YAML; None when any hop is absent.

    Args:
        document: the parsed document.
        dotted: e.g. `sitting.class`.

    Returns:
        The value, or None when a hop is missing — the caller distinguishes absent from empty.
    """
    node: Any = document
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def read_sitting(policy: dict[str, Any]) -> tuple[str, str, str]:
    """The class THIS sitting declared on the boot face, when it declared it, and where it read them.

    A BOOT FACE THAT CANNOT BE PARSED IS A FATAL, not an absent declaration: the two failures look the same to a
    caller and mean opposite things (C16). An absent BLOCK, by contrast, is returned as an empty class so the
    verdict can be CANNOT DECIDE with a message naming the path the reader was told to look at.

    Args:
        policy: the parsed config/escalation_policy.yaml (its `sitting_declaration` names the home).

    Returns:
        (class, declared_at, home). Both values are "" when the declaration is absent; `home` is always the
        repo-relative path that was read, so a refusal can name it.

    Raises:
        SystemExit: when the declared home cannot be read or parsed, or a key holds a non-scalar.
    """
    spec = sitting_declaration(policy)
    home = REPO / spec["home"]
    document = _yaml(home)
    declared = _dotted(document, spec["class_key"])
    stamp = _dotted(document, spec["stamp_key"])
    for label, value in ((spec["class_key"], declared), (spec["stamp_key"], stamp)):
        if value is not None and not isinstance(value, str):
            raise SystemExit(f"FATAL ({WRITER}): {spec['home']}#{label} is a {type(value).__name__}, not a scalar "
                             f"— a declaration this instrument cannot read as one value is not a declaration it "
                             f"may judge (C16)")
    return str(declared or "").strip(), str(stamp or "").strip(), spec["home"]


def stamp_of(text: str) -> datetime | None:
    """Parse an ISO-8601 stamp into an AWARE UTC datetime, or None when the text is not one.

    MEASURED 2026-11-05: the harness store records `sessions.created_at` as `YYYY-MM-DD HH:MM:SS` in **UTC** (session
    20261105_1 read 08:46:57 while local time was 09:53 CET). Both sides of the join therefore go through THIS
    parser, so a declaration written `...T09:00:00Z` and a store row written `... 08:46:57` meet on one clock.

    Args:
        text: an ISO-8601 stamp, with or without a `T`, `Z` or offset.

    Returns:
        An aware datetime in UTC, or None. A None never passes the freshness gate — an unreadable stamp is not a
        fresh one (D-2957: absent is not zero).
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def declaration_age(class_name: str, declared_at: str, created: str, home: str) -> tuple[bool, str]:
    """Is this declaration the SITTING's own, or an inherited default? PURE, so every control is exact.

    THE ONE FACT ONLY THIS JOIN CAN ANSWER. The boot face is read at step 2 of every session, so a class written by
    the PREVIOUS sitting is indistinguishable — to a reader of the file alone — from one written by this sitting.
    The join against `created_at` separates them. It is deliberately a REFUSAL and not a correction: D-3283/BUG-1136
    established that a rail which guesses the value it exists to check spends its own authority.

    Args:
        class_name: the declared class ("" when there is no declaration).
        declared_at: the stamp beside it ("" when undated).
        created: the newest USER session's own `created_at` ("" when the store records none).
        home: the repo-relative path read, so the message names it.

    Returns:
        (is_stale, reason). `reason` is "" when the declaration is this sitting's own.
    """
    if not class_name:
        return True, (f"{home} declares no class and --class was not given — an absent assertion is not a default, "
                      f"and a rail that filled it in would be inventing the value it exists to check (D-3034)")
    if not declared_at:
        return True, (f"{home} declares a class but no declaration date, so it cannot be told apart from an "
                      f"inherited default — write the class and the moment you wrote it in ONE act")
    declared, born = stamp_of(declared_at), stamp_of(created)
    if declared is None:
        return True, (f"the declaration's date {declared_at!r} is not an ISO-8601 stamp, so the declaration cannot "
                      f"be joined to this session's birth (an unreadable date is not a fresh one)")
    if born is None:
        return True, (f"the newest USER session records no readable `created_at` ({created or 'NOT RECORDED'}), so "
                      f"the declaration cannot be joined to a birth — a declaration nobody can date is not "
                      f"evidence about this sitting (D-2957: absent is not zero)")
    if declared < born:
        return True, (f"the class was declared at {declared_at} and this session was BORN at {created} — the "
                      f"declaration predates its own subject, so it is the PREVIOUS sitting's claim about a "
                      f"session that had not started. Re-declare the class this sitting asserts, then re-run")
    return False, ""


def tiers_of(policy: dict[str, Any]) -> dict[str, Any]:
    """The three declared provider tiers: LOCAL, PAID, and every FREE tier id.

    THE TIER IS A DECLARATION READING, NOT A SNIFF. engine.yaml names the local instrument (local_provider_id)
    and the conductor (goose_provider_id — the paid host that owns the session); the free ladder owns the free
    ids. A base_url is never examined — "looks local" is not a declaration, and a provider this instrument has to
    guess about is UNDECLARED.

    Args:
        policy: the parsed config/escalation_policy.yaml.

    Returns:
        dict with `local` (str), `paid` (str) and `free` (sorted tuple of str).

    Raises:
        SystemExit: when the harness declaration or the free ladder cannot supply its ids.
    """
    sys.path.insert(0, str(REPO))
    from scripts.goose_profile import engine_providers  # the ONE home of the three provider ids

    local, conductor, _ = engine_providers()
    # D-3284/D-3285: LOCAL is the instrument (local_provider_id); PAID is the CONDUCTOR (goose_provider_id), the
    # seat that hosts the session. escalation_provider_id is the SAME paid host whose MODEL is chosen per class by
    # escalation_policy.yaml#model_choice, so it is not a distinct tier — model-choice, not provider-identity.
    paid = conductor
    ladder = policy.get("free_cloud_ladder") or {}
    free_costs: dict[str, float] = {}
    for tier in ladder.get("tiers") or []:
        name = str(tier.get("provider") or "").strip()
        cost = tier.get("cost_usd_per_m")
        if name and isinstance(cost, (int, float)):
            free_costs[name] = float(cost)
    if not free_costs:
        raise SystemExit(f"FATAL ({WRITER}): config/escalation_policy.yaml#free_cloud_ladder declares no tier "
                         f"carrying both a provider id and a cost — without it a FREE birth would read UNDECLARED "
                         f"and a declaration gap would be reported as a routing fault (C16)")
    return {"local": local, "paid": paid, "free": tuple(sorted(free_costs)),
            "free_cost_usd_per_m": free_costs}


def tier_of(provider: str, tiers: dict[str, Any]) -> str:
    """Which declared tier a provider id occupies.

    Args:
        provider: the provider id a session was born on.
        tiers: `tiers_of` output.

    Returns:
        LOCAL, PAID, FREE or UNDECLARED.
    """
    name = (provider or "").strip()
    if not name:
        return UNDECLARED
    if name == tiers["local"]:
        return LOCAL
    if name == tiers["paid"]:
        return PAID
    if name in tiers["free"]:
        return FREE
    return UNDECLARED


def required_for(class_name: str, law: dict[str, Any]) -> tuple[str, str]:
    """What the asserted class REQUIRES of its birth, and which declaration says so.

    Args:
        class_name: the class the sitting asserts.
        law: `law_of` output.

    Returns:
        (requirement, rule id). The rule id is always the declaration's own key, so a reader can check the reading.
    """
    name = (class_name or "").strip()
    if name in law["local_mandatory"]:
        return REQ_LOCAL, "task_class_routing.local_mandatory"
    if name in law["conductor_seat"]:
        return REQ_NOT_LOCAL, "task_class_routing.conductor_seat"
    if name in law["cloud_eligible"]:
        return REQ_ANY, "task_class_routing.cloud_eligible"
    return REQ_DENY, "task_class_routing.unrecognised_class_verdict"


def verdict_for(requirement: str, tier: str, law: dict[str, Any]) -> tuple[int, str]:
    """Judge one birth against one requirement — PURE, so every control is exact.

    Args:
        requirement: `required_for` output.
        tier: `tier_of` output.
        law: `law_of` output.

    Returns:
        (rc, the reason in one sentence). A reason always names the rule that decided it.
    """
    if tier == UNDECLARED:
        return EXIT_CANNOT_DECIDE, ("the born provider is not the harness provider, the escalation provider, nor a "
                                    "free-ladder tier — an undeclared route is not a paid one and is never a pass "
                                    "(D-3034)")
    if requirement == REQ_DENY:
        verdict = str(law["unrecognised_class_verdict"]).strip().upper()
        if verdict == "DENY":
            return EXIT_BREACH, ("the class is not declared in task_class_routing, and the declaration's own "
                                 "verdict for an unrecognised class is DENY")
        return EXIT_CANNOT_DECIDE, (f"the class is not declared in task_class_routing and the declaration's verdict "
                                    f"for an unrecognised class is {verdict!r}, which this instrument does not "
                                    f"recognise — an unknown verdict is not a permission (C16)")
    if requirement == REQ_LOCAL:
        if tier == LOCAL:
            return EXIT_OK, "a local_mandatory class is hosted on the declared LOCAL provider"
        return EXIT_BREACH, ("a local_mandatory class must not leave the machine, and this session was born " + tier
                             + " — every turn since birth billed on the class the contract calls local (BUG-1174)")
    if requirement == REQ_NOT_LOCAL:
        if tier == LOCAL:
            if law["local_may_host_a_session"] is True:
                return EXIT_OK, ("a LOCAL birth of a session-hosting class, LICENSED by "
                                 "role_assignment.seat_invariants.local_may_host_a_session: true — the flag is "
                                 "read, not assumed")
            return EXIT_BREACH, ("a session-hosting class may not be born LOCAL while "
                                 "role_assignment.seat_invariants.local_may_host_a_session is false (S2, D-3284)")
        if tier == FREE:
            return EXIT_CANNOT_DECIDE, ("a FREE birth of a session-hosting class: the ladder's sovereignty_rule "
                                        "forbids repo content on a tier that may retain and train, but that rule is "
                                        "PROSE and the conductor seat's `proprietary` flag is not machine-joined "
                                        "to a class — owner word is required to decide this one")
        return EXIT_OK, "a session-hosting class on the PAID host (D-3284 §2)"
    return EXIT_OK, "a cloud_eligible class may run on any declared tier"


def birth_rows() -> list[dict[str, Any]]:
    """The newest sessions and the provider each was born on, read through the ONE birth reader.

    Returns:
        Rows newest-first: id, created, name, type, provider ("" = NOT RECORDED).

    Raises:
        SystemExit: when the harness store is absent — a reading of nothing is not a reading.
    """
    sys.path.insert(0, str(REPO))
    from scripts.goose_profile import PROVIDER_SCAN_DEPTH, born_sessions, sessions_db

    return born_sessions(sessions_db(), PROVIDER_SCAN_DEPTH)


def _user_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The USER rows only — the predicate comes from the ONE birth reader, never restated here (C12).

    Args:
        rows: `birth_rows` output, newest first.

    Returns:
        The rows whose type is the user-session type, in the same order.
    """
    sys.path.insert(0, str(REPO))
    from scripts.goose_profile import SESSION_TYPE_USER

    return [row for row in rows if str(row.get("type") or "").strip().lower() == SESSION_TYPE_USER]


def burn_now() -> tuple[int, dict[str, Any], dict[str, Any]]:
    """The session's own burn, through the ONE burn reader.

    Returns:
        burn_report's (rc, payload, capacity). An unreadable economy returns (2, {}, {}) rather than raising: the
        birth verdict must survive a broken ledger, and the caller downgrades a PAID birth on an UNMEASURED burn.
        The reason is still PRINTED — a swallowed failure reads as "no reading", which is a different fact (C16).
    """
    sys.path.insert(0, str(REPO))
    from pipeline.delegation_economy import RC_UNMEASURED, burn_report, load_config

    try:
        return burn_report(load_config())
    except SystemExit as exc:
        print(f"  !! the burn reader refused: {str(exc).strip()}")
        return RC_UNMEASURED, {}, {}


def _row(label: str, value: str = "", note: str = "") -> str:
    """One aligned reading line — the width lives here so every line of every run agrees."""
    text = f"  {label:<16}{value:>18}"
    return (text + "  " + note) if note else text


def do_check(class_name: str, *, law: dict[str, Any], tiers: dict[str, Any], rows: list[dict[str, Any]],
             burn: tuple[int, dict[str, Any], dict[str, Any]] | None,
             class_source: str = SOURCE_ARGUMENT, declared_at: str = "",
             home: str = "") -> tuple[int, list[str]]:
    """The whole reading: birth, tier, requirement, verdict, cost. Every input is injectable for the controls.

    Args:
        class_name: the class the sitting asserts ("" = nothing was declared anywhere).
        law: `law_of` output.
        tiers: `tiers_of` output.
        rows: `birth_rows` output (newest first).
        burn: `burn_now` output, or None when the cost was not taken.
        class_source: SOURCE_ARGUMENT or SOURCE_SEED — recorded on the receipt, never collapsed.
        declared_at: the boot face's declaration stamp (only meaningful for SOURCE_SEED).
        home: the repo-relative declaration home (only meaningful for SOURCE_SEED).

    Returns:
        (rc, the lines to print).
    """
    out = ["BIRTH PREFLIGHT — what this conversation was born on, and whether its class allows it"]
    out.append(_row("class asserted", str(class_name or "(none declared)")))
    out.append("  declared tiers  LOCAL={}  PAID={}  FREE={}".format(
        tiers["local"], tiers["paid"], ", ".join(tiers["free"])))
    users = _user_rows(rows)
    if not rows:
        out.append("  !! CANNOT DECIDE — the harness store returned no session row at all: a birth nobody recorded "
                   "is not a LOCAL birth (D-2957)")
        return EXIT_CANNOT_DECIDE, out
    if not users:
        out.append(f"  !! CANNOT DECIDE — no USER session in the newest {len(rows)} row(s): a sub-agent is born on "
                   f"the provider its delegate call names, so it can never answer for the conversation")
        return EXIT_CANNOT_DECIDE, out
    newest = users[0]
    ahead = rows.index(newest)
    session = str(newest.get("id") or "?")
    provider = str(newest.get("provider") or "").strip()
    created = str(newest.get("created") or "?")
    where = str(newest.get("where") or "").strip()
    provenance = f"session {session} at {created}"
    if where:
        provenance += f", born in {where}"
    if ahead:
        provenance += (f"; {ahead} newer row(s) sit above it, and a sub-agent is born on the provider its own "
                       f"delegate call names")
    out.append(_row("born on", provider or "(NOT RECORDED)", provenance))
    if born_outside_repo(where):
        out.append(f"  !! CANNOT DECIDE — the newest USER session was born OUTSIDE this repository ({where}): it "
                   f"carries no project loader (MEASURED, BUG-1176/BUG-1213), so it is not a sitting of this repo "
                   f"and its provider cannot answer for one. A canary or a scratch run is not a birth reading.")
        return EXIT_CANNOT_DECIDE, out
    if not provider:
        out.append("  !! CANNOT DECIDE — the newest USER session records NO provider: absent is not LOCAL, and this "
                   "row is the only evidence of what the conversation costs (D-2957)")
        return EXIT_CANNOT_DECIDE, out
    tier = tier_of(provider, tiers)
    out.append(_row("tier", tier, "read from the declarations above, never sniffed"))
    # BUG-222/D-3317: WHICH SOURCE SPOKE, printed before anything is judged, so a reader can tell "the sitting
    # said so" from "the boot face said so" without opening the receipt.
    out.append(_row("class source", class_source,
                    "asserted on the command line for this run" if class_source == SOURCE_ARGUMENT
                    else f"declared {declared_at or '(undated)'} in {home or 'the boot face'}"))
    if not class_name:
        out.append(_row("VERDICT", "CANNOT DECIDE",
                        f"{home or 'the boot face'} declares no class and --class was not given — an absent "
                        f"assertion is not a default, and a rail that filled it in would be inventing the value "
                        f"it exists to check (D-3034)"))
        return EXIT_CANNOT_DECIDE, out
    stale, why_stale = ((declaration_age(class_name, declared_at, created, home or "the boot face"))
                        if class_source == SOURCE_SEED else (False, ""))
    requirement, rule = required_for(class_name, law)
    out.append(_row("requirement", requirement, "from " + rule))
    rc, reason = verdict_for(requirement, tier, law)
    # THE FRESHNESS GATE MAY ONLY DOWNGRADE A GREEN (the same asymmetry the burn rule uses): a class the sitting
    # never declared cannot make a real breach look better, so a BREACH is left standing and merely noted.
    if stale:
        if rc == EXIT_OK:
            rc, reason = EXIT_CANNOT_DECIDE, why_stale
        else:
            out.append("  note            this class is NOT this sitting's own declaration, so the verdict above "
                       "is about the class as declared and not about this sitting — " + why_stale)
    rc_burn, payload, capacity = burn if burn else (EXIT_CANNOT_DECIDE, {}, {})
    reading = (payload or {}).get("reading") or {}
    rate = reading.get("rate_usd_per_hour")
    runway = reading.get("runway_hours")
    if tier == PAID:
        if rate is None:
            out.append(_row("cost", "UNMEASURED", "the burn cannot be taken: "
                            + str(reading.get("why_no_rate") or "no reading")))
            if rc == EXIT_OK:
                rc = EXIT_CANNOT_DECIDE
                reason = ("the birth matches its class, but it is PAID and its cost is UNMEASURED — a paid birth "
                          "nobody priced cannot be ACKNOWLEDGED (BUG-1171/BUG-1208)")
        else:
            age = capacity.get("age_hours")
            runway_text = f"{runway:.1f} h" if runway is not None else "UNMEASURED"
            age_text = f"{age:.1f} h" if age is not None else "unreadable"
            out.append(_row("cost", f"{rate:.4f} USD/h", f"runway {runway_text}; balance age {age_text}"))
            #: D-3378: THE OWNER'S NOTIFY TRIGGER, on the first screen of the sitting. The owner asked to be TOLD at a
            #: BALANCE rather than at a runway, and a trigger printed only by a recipe the owner may never run is a
            #: trigger nobody hears (BUG-492's invocation gap). REPORTED, never gated: the birth verdict is unchanged,
            #: because an alarm that reddens the boot is an alarm the next sitting disables (D-3101). The reading is
            #: the burn payload's OWN `notify` cell — no second computation, no second home (C21), and the threshold is
            #: read from that cell rather than restated here.
            _notify = (payload or {}).get("notify") or {}
            if _notify.get("fires") or _notify.get("stale") or _notify.get("balance_usd") is None:
                _bal = _notify.get("balance_usd")
                _head = "TRIGGER" if _notify.get("fires") else ("STALE" if _notify.get("stale") else "UNMEASURED")
                _detail = (f"balance {float(_bal):,.2f} USD at/below the owner's "
                           f"{float(_notify['threshold_usd']):,.2f} USD trigger — TELL THE OWNER"
                           if _bal is not None else
                           "no balance reading, so the owner's trigger cannot be evaluated")
                out.append(_row("NOTIFY", _head, _detail + (f"; {_notify['why']}" if _notify.get("why") else "")))
            #: D-3375: the HORIZON, on the first screen of every sitting. `--burn` states it in full; a reader who
            #: never runs `--burn` still has to meet the one fact that can invalidate a 29-day plan — the runway is
            #: in ACTIVE hours and the deadline is in WALL hours, so the join goes through the measured density.
            #: Skipped when COVERS or undeclared: a row that always says the same word is a row nobody reads.
            #: DECLARED GAP: this file is NOT in D-3375's `files:` list, because the record was minted before this
            #: line existed and a record's file list may only be amended by a decision that ORDERS the amendment
            #: (the --amend route refuses a self-licence, D-2972). The tie is therefore declared HERE rather than
            #: left as a silent mismatch, and a future amendment record folds it into the lineage.
            horizon = (payload or {}).get("horizon") or {}
            if horizon.get("verdict") in ("ENDS EARLY", "UNPROJECTABLE", "UNMEASURED", "PASSED"):
                dry = horizon.get("depletion_at")
                dry_text = (datetime.fromtimestamp(float(dry)).strftime("%Y-%m-%d %H:%M") if dry
                            else "no date")
                left = horizon.get("wall_hours_left")
                out.append(_row("horizon", str(horizon["verdict"]),
                                f"{dry_text} is the projected dry date ({left / 24.0:,.1f} d to the declared end)"
                                f" — {horizon.get('why', '')}" if left is not None
                                else str(horizon.get("why", ""))))
            if rc == EXIT_OK:
                runway_note = f" with {runway:.1f} h of runway" if runway is not None else ""
                out.append(f"  ACKNOWLEDGE     this sitting is BORN PAID at {rate:.4f} USD/h{runway_note} — the "
                           f"class is stated deliberately, not inherited, and the birth is on the record "
                           f"(BUG-1174)")
        if rc_burn == EXIT_BREACH:
            out.append("  note            the burn gate's OWN reading is rc 1 (a ceiling is exceeded) — see "
                       "`delegation_economy.py --burn`; this preflight does not restate that verdict")
    elif tier == FREE:
        out.append(_row("cost", f"{tiers['free_cost_usd_per_m'][provider]:g} USD/M tok",
                        "the ladder's OWN declared price for this tier — a free tier bills nothing, and this is a "
                        "price per MILLION TOKENS, which is not a per-hour rate"))
    elif tier == LOCAL:
        out.append(_row("cost", "0 USD/h",
                        "a sovereign call is not a purchase (C1); the engine's wall clock is a separate quantity "
                        "(D-3284 §1)"))
    else:
        out.append(_row("cost", "UNPRICED",
                        "the born provider occupies no declared tier, so no declaration prices it (D-3034)"))
    state = {EXIT_OK: "OK", EXIT_BREACH: "BREACH", EXIT_CANNOT_DECIDE: "CANNOT DECIDE"}[rc]
    out.append(_row("VERDICT", state, reason))
    return rc, out


def receipt_faults(last_line: str, row: dict[str, Any], rc: int) -> list[str]:
    """Why the receipt ON DISK is not the receipt that was offered — EMPTY means it is exactly that.

    WHY THIS EXISTS (R5 review 2026-11-03, INSUFFICIENT on the first submission). `append_lines` proves the bytes it
    appended are the bytes it was offered, so BYTE equality is the CALLEE's contract and this function does not
    re-check it. It checks the one fact only the caller can check: that the row on disk carries the verdict this run
    actually returned. A receipt recording a different verdict is a measurement that lies to the next reader, and the
    ledger is the only artifact a later sitting can inherit (D-3034).

    The two comparisons are deliberately not the same test. The first compares the row offered against the row on
    disk (did the write carry it?). The second compares the ROW ON DISK against `rc` — so a row built wrongly, then
    written faithfully, still fails: self-consistency alone would pass it.

    Args:
        last_line: the ledger's final line, read back after the append.
        row: the row that was offered to the ledger.
        rc: the verdict this run returned.

    Returns:
        One string per difference; empty when the row on disk is the row offered AND carries `rc`.
    """
    try:
        on_disk = json.loads(last_line)
    except (TypeError, ValueError) as exc:
        return [f"the last line of the ledger does not parse ({type(exc).__name__}: {exc})"]
    if not isinstance(on_disk, dict):
        return [f"the last line of the ledger is a {type(on_disk).__name__}, not a receipt row"]
    faults = [f"{key}: offered {value!r}, on disk {on_disk.get(key)!r}"
              for key, value in row.items() if on_disk.get(key) != value]
    if on_disk.get("verdict_rc") != rc:
        faults.append(f"verdict_rc on disk is {on_disk.get('verdict_rc')!r}, but this run returned {rc}")
    return faults


#: The fields that make two readings THE SAME READING. `stamp` is deliberately absent: it is the moment of the
#: observation, so including it would make every re-run unique and the dedupe vacuous. `burn_*` are absent for the
#: same reason the identity is not a re-measurement: this row answers "which class, on which birth, what verdict",
#: and a later burn reading is a DIFFERENT instrument's receipt (pipeline/delegation_economy.py), not a new birth.
ROW_IDENTITY = ("session", "class", "class_source", "sitting_declared_at", "verdict_rc")


def already_recorded(ledger_text: str, row: dict[str, Any]) -> str:
    """The stamp of an IDENTICAL reading already in the ledger, or "" when this reading is new.

    WHY THIS EXISTS (BUG-1262). The birth reading became a BOOT step on 2026-11-05 (`just health-boot`), and the
    ledger is a TRACKED file. An appender that wrote on every invocation would therefore dirty the governance tree
    at every boot and at every resumed session — a re-run is not a new observation, and creating a diff for it is
    the "6-8 bookkeeping acts per logical change" pattern this repository is trying to delete. The identity is
    the DECLARATION plus its VERDICT, never the clock, so a genuinely different reading (a re-declaration, a
    changed class, a verdict that moved) is always appended.

    Args:
        ledger_text: the ledger's bytes before the append ("" when it does not exist yet).
        row: the row this run would append.

    Returns:
        The matching row's `stamp`, or "" when no row shares this reading's identity.
    """
    for line in ledger_text.splitlines():
        if not line.strip():
            continue
        try:
            on_disk = json.loads(line)
        except (TypeError, ValueError):
            continue  # a corrupt line is the write_guard's/reader's fault to report, never grounds to skip
        if isinstance(on_disk, dict) and all(on_disk.get(key) == row.get(key) for key in ROW_IDENTITY):
            return str(on_disk.get("stamp") or "")
    return ""


def record(path: pathlib.Path, class_name: str, tiers: dict[str, Any], rows: list[dict[str, Any]],
           burn: tuple[int, dict[str, Any], dict[str, Any]], rc: int, *,
           class_source: str = SOURCE_ARGUMENT, declared_at: str = "") -> int:
    """Append one receipt row to the ledger the declaration names — through the append guard (C6).

    Args:
        path: the resolved ledger path.
        class_name: the class the sitting asserted.
        tiers: `tiers_of` output, recorded so the receipt states the mapping it was judged under.
        rows: `birth_rows` output.
        burn: `burn_now` output.
        rc: the verdict that was returned.
        class_source: which source spoke (SOURCE_ARGUMENT / SOURCE_SEED) — the receipt keeps them apart (D-3317).
        declared_at: the boot face's declaration stamp, "" when none was read.

    Returns:
        0 on an accepted append, 2 when the ledger refuses — a receipt that was not written is loud.
    """
    sys.path.insert(0, str(REPO))
    from scripts.lib.write_guard import append_lines

    users = _user_rows(rows)
    reading = (burn[1] or {}).get("reading") or {}
    capacity = burn[2] or {}
    row = {
        "schema_version": "1.1",
        "stamp": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "writer": WRITER,
        "class": str(class_name or ""),
        "class_source": str(class_source or ""),
        "sitting_declared_at": str(declared_at or ""),
        "session": str(users[0].get("id") or "") if users else "",
        "provider": str(users[0].get("provider") or "") if users else "",
        "tier": tier_of(str(users[0].get("provider") or ""), tiers) if users else UNDECLARED,
        "declared_tiers": {"local": tiers["local"], "paid": tiers["paid"], "free": list(tiers["free"])},
        "verdict_rc": rc,
        "burn_rc": burn[0],
        "rate_usd_per_hour": reading.get("rate_usd_per_hour"),
        "runway_hours": reading.get("runway_hours"),
        "balance_age_hours": capacity.get("age_hours"),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
        # BUG-1262: a re-run of the SAME reading is not a new observation — see `already_recorded`.
        prior = already_recorded(path.read_text(encoding="utf-8"), row)
        if prior:
            print(f"  ALREADY RECORDED (stamp {prior}) — this reading is on the ledger; no row appended")
            return EXIT_OK
        append_lines(path, [json.dumps(row, sort_keys=True, default=str)], writer=WRITER)
        lines = path.read_text(encoding="utf-8").strip("\n").splitlines()
    except (Exception, SystemExit) as exc:  # WriteRefused subclasses SystemExit — both are refused writes
        print(f"  !! NOT RECORDED — the ledger refused the row ({type(exc).__name__}: {exc})")
        return EXIT_CANNOT_DECIDE
    faults = receipt_faults(lines[-1] if lines else "", row, rc)
    if faults:
        print(f"  !! the receipt on disk is NOT the receipt offered: {faults[0]}")
        return EXIT_CANNOT_DECIDE
    print(f"  RECORDED -> {path.relative_to(REPO) if path.is_relative_to(REPO) else path}")
    return EXIT_OK


#: Fixture vocabulary for the controls. The ids are deliberately NOT any provider the repo declares: a control that
#: used a real id would pass even if the module restated a value of its own (BUG-1180).
FIXTURE_TIERS = {"local": "fixture-local-engine", "paid": "fixture-paid-host", "free": ("fixture-free-tier",),
                 "free_cost_usd_per_m": {"fixture-free-tier": 0.0}}
FIXTURE_LAW = {
    "local_mandatory": ["fixture_local_class"],
    "conductor_seat": ["fixture_host_class"],
    "cloud_eligible": ["fixture_cloud_class"],
    "unrecognised_class_verdict": "DENY",
    "local_may_host_a_session": False,
}
FIXTURE_BURN = (0, {"reading": {"rate_usd_per_hour": 1.5, "runway_hours": 4.0, "why_no_rate": ""}},
                {"age_hours": 0.25, "spendable": 6.0, "balance": 6.0, "spent_usd": 1.0})
FIXTURE_BURN_UNMEASURED = (2, {}, {})


def _rows(provider: str, kind: str = "user", where: str | None = None) -> list[dict[str, Any]]:
    """One fixture session row born on `provider`, optionally recording WHERE it was born."""
    row: dict[str, Any] = {"id": "fixture_session", "type": kind, "provider": provider,
                           "created": "2026-01-01 00:00:00"}
    if where is not None:
        row["where"] = where
    return [row]


def born_outside_repo(where: str) -> bool:
    """True only when a session RECORDS a birth directory that resolves outside this repository.

    WHY THIS IS A REFUSAL AND NOT A SKIP (BUG-1213, MEASURED 2026-11-03). The harness builds its project-hints
    block from the nearest AGENTS.md at or above the session's working directory. MEASURED four ways the same day:
    a child born in the repo root, and a child born in a hints-free SUBDIRECTORY of the repo, both reproduced the
    root loader's own post-restructure filenames (`AGENTS.md.bak-20261102`, `governance/AGENT_RULES.md`); a child
    born in /tmp named NOTHING; and a child born there obeyed a staged AGENTS.md of its own. So a session born
    outside the repository carries NO project loader - it is a canary or a scratch run, never a sitting of this
    OS, and its provider cannot answer for one. The absent case is NOT swept in with it: D-2957 says absent is not
    zero, so an unrecorded birth directory leaves the reading exactly as it was.

    Args:
        where: the session's recorded working directory ("" = NOT RECORDED).

    Returns:
        True when the path is readable AND lies outside REPO; False when it is inside, unrecorded or unreadable.
    """
    if not where:
        return False
    try:
        candidate = pathlib.Path(where).expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    return not candidate.is_relative_to(REPO)


def selftest() -> int:
    """Known-answer controls over FIXTURES — the live store and the live ledger are never read.

    A control that would still pass with the code it tests broken is not a control (BUG-1180: a control with the
    bulb removed), so the two structural controls at the end read THIS file's bytes and are paired with a witness
    that the value they look for still resolves — otherwise "nothing found" and "nothing looked for" read alike.
    """
    checks: list[tuple[str, bool]] = []

    def verdict(class_name: str, tier: str, *, law: dict[str, Any] | None = None,
                burn: tuple[int, dict[str, Any], dict[str, Any]] | None = FIXTURE_BURN) -> tuple[int, str]:
        rc, lines = do_check(class_name, law=law or FIXTURE_LAW, tiers=FIXTURE_TIERS, rows=_rows(tier),
                             burn=burn)
        return rc, "\n".join(lines)

    checks.append(("a_LOCAL_birth_of_a_local_mandatory_class_is_OK",
                   verdict("fixture_local_class", FIXTURE_TIERS["local"])[0] == EXIT_OK))
    checks.append(("a_PAID_birth_of_a_local_mandatory_class_is_the_BUG-1174_HOLE",
                   verdict("fixture_local_class", FIXTURE_TIERS["paid"])[0] == EXIT_BREACH))
    checks.append(("a_FREE_birth_of_a_local_mandatory_class_also_leaves_the_machine",
                   verdict("fixture_local_class", FIXTURE_TIERS["free"][0])[0] == EXIT_BREACH))
    checks.append(("a_LOCAL_birth_of_a_session_hosting_class_is_the_S2_FAULT",
                   verdict("fixture_host_class", FIXTURE_TIERS["local"])[0] == EXIT_BREACH))

    rc, text = verdict("fixture_host_class", FIXTURE_TIERS["paid"])
    checks.append(("a_PAID_birth_of_a_session_hosting_class_is_OK", rc == EXIT_OK))
    checks.append(("a_PAID_birth_SAYS_so_the_acknowledgement_is_printed", "ACKNOWLEDGE" in text))

    # THE S2 FLAG IS CONSULTED, NOT ASSUMED. While the declaration forbids a local host the same birth is a FAULT;
    # when the flag licenses it the identical birth must read OK. A verdict that ignores the flag passes the first
    # half of this pair and fails the second.
    licensed = dict(FIXTURE_LAW, local_may_host_a_session=True)
    checks.append(("the_S2_flag_is_READ_a_LOCAL_hosting_birth_is_OK_when_the_declaration_licenses_it",
                   verdict("fixture_host_class", FIXTURE_TIERS["local"], law=licensed)[0] == EXIT_OK))

    checks.append(("a_cloud_eligible_class_may_run_on_any_tier",
                   verdict("fixture_cloud_class", FIXTURE_TIERS["paid"])[0] == EXIT_OK))
    checks.append(("an_undeclared_class_takes_the_DECLARED_verdict_DENY",
                   verdict("fixture_undeclared_class", FIXTURE_TIERS["local"])[0] == EXIT_BREACH))

    # THE VERDICT WORD IS READ. A token this instrument does not recognise is NOT a permission: it must stop at
    # CANNOT-DECIDE and say the token out loud, so a typo in the declaration is loud instead of green.
    unknown = dict(FIXTURE_LAW, unrecognised_class_verdict="ALLOW")
    rc, text = verdict("fixture_undeclared_class", FIXTURE_TIERS["local"], law=unknown)
    checks.append(("an_unrecognised_verdict_TOKEN_is_CANNOT_DECIDE_and_is_quoted_back_C16",
                   rc == EXIT_CANNOT_DECIDE and "ALLOW" in text))

    moved = dict(FIXTURE_LAW, local_mandatory=["fixture_moved_class"], cloud_eligible=["fixture_local_class"])
    checks.append(("the_class_LISTS_are_READ_and_not_restated_here_C12",
                   verdict("fixture_local_class", FIXTURE_TIERS["paid"], law=moved)[0] == EXIT_OK))

    checks.append(("an_UNDECLARED_provider_is_CANNOT_DECIDE_never_silently_PAID",
                   verdict("fixture_local_class", "fixture-undeclared-provider")[0] == EXIT_CANNOT_DECIDE))
    rc, text = verdict("fixture_local_class", "fixture-undeclared-provider")
    checks.append(("an_UNDECLARED_provider_is_never_priced_at_zero",
                   "UNPRICED" in text and "declares this tier at zero" not in text))

    checks.append(("a_FREE_birth_of_a_session_hosting_class_is_CANNOT_DECIDE_not_green",
                   verdict("fixture_host_class", FIXTURE_TIERS["free"][0])[0] == EXIT_CANNOT_DECIDE))

    checks.append(("a_scan_with_no_USER_row_is_CANNOT_DECIDE_never_a_pass",
                   do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS,
                            rows=_rows(FIXTURE_TIERS["paid"], kind="sub_agent"), burn=FIXTURE_BURN)[0]
                   == EXIT_CANNOT_DECIDE))
    checks.append(("an_EMPTY_store_is_CANNOT_DECIDE_absent_is_not_LOCAL",
                   do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS, rows=[],
                            burn=FIXTURE_BURN)[0] == EXIT_CANNOT_DECIDE))
    checks.append(("a_row_recording_NO_provider_is_CANNOT_DECIDE",
                   do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS, rows=_rows(""),
                            burn=FIXTURE_BURN)[0] == EXIT_CANNOT_DECIDE))

    # BUG-1213: the birth reading names its SUBJECT. A session born outside the repository carries no loader, so
    # its provider cannot answer for a sitting — and the control is PAIRED with the same birth inside the repo, so
    # a guard that refused everything (or nothing) fails one half of the pair.
    rc_out, text_out = do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS,
                                rows=_rows(FIXTURE_TIERS["paid"], where="/tmp/fixture_outside"),
                                burn=FIXTURE_BURN)
    checks.append(("a_session_born_OUTSIDE_the_repo_is_CANNOT_DECIDE_and_quotes_the_path",
                   rc_out == EXIT_CANNOT_DECIDE and "/tmp/fixture_outside" in "\n".join(text_out)))
    checks.append(("the_SAME_birth_INSIDE_the_repo_still_reads_OK_so_the_guard_is_not_a_blanket_refusal",
                   do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS,
                            rows=_rows(FIXTURE_TIERS["paid"], where=str(REPO)), burn=FIXTURE_BURN)[0]
                   == EXIT_OK))
    checks.append(("a_PAID_birth_on_an_UNMEASURED_burn_is_not_green",
                   verdict("fixture_host_class", FIXTURE_TIERS["paid"], burn=FIXTURE_BURN_UNMEASURED)[0]
                   == EXIT_CANNOT_DECIDE))
    checks.append(("a_BREACH_is_still_a_breach_when_the_burn_is_unmeasured",
                   verdict("fixture_local_class", FIXTURE_TIERS["paid"], burn=FIXTURE_BURN_UNMEASURED)[0]
                   == EXIT_BREACH))

    # A CLASS DECLARED TWICE cannot be judged, and the refusal must be a FATAL rather than a first-match.
    doubled = dict(FIXTURE_LAW, local_mandatory=["fixture_local_class", "fixture_host_class"])
    try:
        law_of({"task_class_routing": dict(doubled, unrecognised_class_verdict="DENY"),
                "role_assignment": {"seat_invariants": {"local_may_host_a_session": False}}})
        checks.append(("a_class_declared_in_TWO_lists_is_FATAL_not_first_match", False))
    except SystemExit:
        checks.append(("a_class_declared_in_TWO_lists_is_FATAL_not_first_match", True))

    # THE RECEIPT IS READ BACK, and the read-back is proved able to FAIL (three ways: the row does not parse, the
    # row on disk differs, or the row on disk is self-consistent but carries a verdict this run did not return).
    offered = {"session": "fixture", "verdict_rc": 0}
    checks.append(("the_receipt_read_back_ACCEPTS_the_row_it_wrote",
                   receipt_faults('{"session": "fixture", "verdict_rc": 0}', offered, 0) == []))
    checks.append(("the_receipt_read_back_FIRES_when_the_row_on_disk_DIFFERS",
                   bool(receipt_faults('{"session": "other", "verdict_rc": 0}', offered, 0))))
    checks.append(("the_receipt_read_back_FIRES_when_the_row_matches_itself_but_not_the_RETURNED_verdict",
                   bool(receipt_faults('{"session": "fixture", "verdict_rc": 0}', offered, 1))))

    # BUG-1262: A RE-RUN IS NOT A NEW OBSERVATION. The pair is the control: the same reading must be recognised,
    # and a reading that differs in ANY identity field must be appended rather than swallowed.
    same = {"session": "fixture", "class": "host", "class_source": SOURCE_SEED,
            "sitting_declared_at": "2026-01-01T00:30:00Z", "verdict_rc": 0, "stamp": "20260101T010000Z"}
    checks.append(("an_IDENTICAL_reading_is_recognised_so_a_re_run_writes_no_row",
                   already_recorded(json.dumps(same), dict(same, stamp="20260101T020000Z")) == "20260101T010000Z"))
    checks.append(("a_reading_whose_VERDICT_moved_is_appended_not_swallowed",
                   already_recorded(json.dumps(same), dict(same, verdict_rc=1)) == ""))
    checks.append(("a_re_DECLARATION_is_appended_not_swallowed",
                   already_recorded(json.dumps(same), dict(same, sitting_declared_at="2026-01-01T02:00:00Z")) == ""))
    checks.append(("a_CORRUPT_line_is_not_grounds_to_skip_a_good_row",
                   already_recorded("{not json}\n" + json.dumps(same), dict(same, verdict_rc=1)) == ""))

    # BUG-222/D-3317: THE DECLARATION IS JOINED TO ITS SUBJECT. The fixture session is born 2026-01-01 00:00:00, so
    # one stamp sits before the birth and one after it, and every control below is a PAIR — a guard that refused
    # everything and a guard that refused nothing both fail one half.
    def seeded(class_name: str, tier: str, declared: str, *, rows: list[dict[str, Any]] | None = None,
               law: dict[str, Any] | None = None) -> tuple[int, str]:
        rc_s, lines = do_check(class_name, law=law or FIXTURE_LAW, tiers=FIXTURE_TIERS,
                               rows=_rows(tier) if rows is None else rows, burn=FIXTURE_BURN,
                               class_source=SOURCE_SEED, declared_at=declared, home="fixture/sitting_seed.yaml")
        return rc_s, "\n".join(lines)

    stale_rc, stale_text = seeded("fixture_host_class", FIXTURE_TIERS["paid"], "2025-12-31T23:00:00Z")
    checks.append(("a_seed_class_declared_BEFORE_the_session_was_born_is_CANNOT_DECIDE",
                   stale_rc == EXIT_CANNOT_DECIDE))
    checks.append(("the_stale_refusal_STATES_both_the_declaration_and_the_birth_C16",
                   "2025-12-31T23:00:00Z" in stale_text and "2026-01-01 00:00:00" in stale_text))
    fresh_rc, fresh_text = seeded("fixture_host_class", FIXTURE_TIERS["paid"], "2026-01-01T00:30:00Z")
    checks.append(("the_SAME_declaration_dated_AFTER_the_birth_reads_OK_so_the_gate_is_no_blanket_refusal",
                   fresh_rc == EXIT_OK))
    checks.append(("the_class_SOURCE_is_printed_so_the_two_evidences_are_never_collapsed",
                   SOURCE_SEED in fresh_text and "class source" in fresh_text))
    checks.append(("a_seed_class_with_NO_declaration_date_is_CANNOT_DECIDE",
                   seeded("fixture_host_class", FIXTURE_TIERS["paid"], "")[0] == EXIT_CANNOT_DECIDE))
    checks.append(("a_boot_face_declaring_NO_class_is_CANNOT_DECIDE_not_a_default",
                   seeded("", FIXTURE_TIERS["paid"], "2026-01-01T00:30:00Z")[0] == EXIT_CANNOT_DECIDE))
    checks.append(("an_unreadable_declaration_date_is_CANNOT_DECIDE_never_fresh",
                   seeded("fixture_host_class", FIXTURE_TIERS["paid"], "yesterday-ish")[0] == EXIT_CANNOT_DECIDE))
    # THE SAME ASYMMETRY AS THE BURN RULE: a stale declaration may DOWNGRADE a green, never launder a breach.
    checks.append(("the_freshness_gate_cannot_launder_a_BREACH",
                   seeded("fixture_local_class", FIXTURE_TIERS["paid"], "2025-12-31T23:00:00Z")[0]
                   == EXIT_BREACH))
    checks.append(("an_ARGUMENT_class_is_never_scored_against_the_boot_face_date",
                   do_check("fixture_host_class", law=FIXTURE_LAW, tiers=FIXTURE_TIERS,
                            rows=_rows(FIXTURE_TIERS["paid"]), burn=FIXTURE_BURN,
                            class_source=SOURCE_ARGUMENT)[0] == EXIT_OK))
    iso, stored = stamp_of("2026-01-01T00:30:00Z"), stamp_of("2026-01-01 00:30:00")
    checks.append(("stamp_of_reads_the_store_UTC_form_and_the_declared_ISO_form_on_ONE_clock",
                   iso is not None and iso == stored and stamp_of("not-a-date") is None))

    source = pathlib.Path(__file__).read_text(encoding="utf-8")
    try:
        live = tiers_of(_yaml(POLICY))
    except SystemExit as exc:
        print(f"  !! the live declaration could not be read for the C12 controls: {exc}")
        live = None
    own_ids = [live["local"], live["paid"], *live["free"]] if live else []
    checks.append(("the_preflight_restates_no_declared_provider_id_of_its_own_C12",
                   bool(own_ids) and all(identifier not in source for identifier in own_ids)))
    checks.append(("the_declared_tiers_STILL_RESOLVE_and_DIFFER_so_the_control_cannot_pass_vacuously",
                   bool(live) and bool(live["local"]) and bool(live["paid"])
                   and live["local"] != live["paid"] and len(live["free"]) > 0))

    bad = [label for label, ok in checks if not ok]
    for label, ok in checks:
        print(("  PASS " if ok else "  FAIL ") + label)
    print(f"selftest: {len(checks) - len(bad)}/{len(checks)}")
    return EXIT_OK if not bad else EXIT_BREACH


def main(argv: list[str] | None = None) -> int:
    """Entry point: the reading, the optional receipt, the controls."""
    parser = argparse.ArgumentParser(description="BUG-1174: the session-birth preflight.")
    parser.add_argument("--class", dest="class_name", metavar="CLASS",
                        help="an EXPLICIT assertion of this sitting's class; when absent the class is READ from "
                             "the boot face named by birth_preflight.sitting_declaration (BUG-222/D-3317)")
    parser.add_argument("--record", action="store_true", help="append a receipt row to the declared ledger")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls over fixtures only")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        policy = _yaml(POLICY)
        law = law_of(policy)
        tiers = tiers_of(policy)
        rows = birth_rows()
        burn = burn_now()
        if args.class_name:
            # AN EXPLICIT ASSERTION WINS AND IS RECORDED AS SUCH. It is never silently preferred over the boot
            # face: the receipt says which source spoke, so a reader can audit the divergence (D-3317).
            class_name, class_source, declared_at, home = args.class_name, SOURCE_ARGUMENT, "", ""
        else:
            class_name, declared_at, home = read_sitting(policy)
            class_source = SOURCE_SEED
    except SystemExit as exc:
        print(str(exc))
        return EXIT_CANNOT_DECIDE
    rc, lines = do_check(class_name, law=law, tiers=tiers, rows=rows, burn=burn,
                         class_source=class_source, declared_at=declared_at, home=home)
    for line in lines:
        print(line)
    if args.record:
        block = (policy.get("birth_preflight") or {})
        declared = str(block.get("ledger") or "")
        if not declared:
            print("  !! NOT RECORDED: the declaration names no birth_preflight.ledger")
            return EXIT_CANNOT_DECIDE if rc == EXIT_OK else rc
        recorded = record(REPO / declared.lstrip("@"), class_name, tiers, rows, burn, rc,
                          class_source=class_source, declared_at=declared_at)
        if recorded != EXIT_OK and rc == EXIT_OK:
            rc = EXIT_CANNOT_DECIDE
    return rc


if __name__ == "__main__":
    sys.exit(main())
