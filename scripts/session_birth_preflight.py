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

NOT WIRED INTO THE LADDER, DELIBERATELY. This is a pre-sitting reading, not a whole-set scan: it needs the CLASS
the sitting asserts, which only the sitting knows, and a rail that guessed one would be inventing the very value it
exists to check. `just health` keeps the declaration-side questions (check_harness_homes, route_seat --check,
goose_profile --check); this answers the birth-side question they structurally cannot.

Usage:
  python3 scripts/session_birth_preflight.py --class orchestration
  python3 scripts/session_birth_preflight.py --class delegation --record
  python3 scripts/session_birth_preflight.py --selftest
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[1]
POLICY = REPO / "config" / "escalation_policy.yaml"
WRITER = "scripts/session_birth_preflight.py"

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
             burn: tuple[int, dict[str, Any], dict[str, Any]] | None) -> tuple[int, list[str]]:
    """The whole reading: birth, tier, requirement, verdict, cost. Every input is injectable for the controls.

    Args:
        class_name: the class the sitting asserts.
        law: `law_of` output.
        tiers: `tiers_of` output.
        rows: `birth_rows` output (newest first).
        burn: `burn_now` output, or None when the cost was not taken.

    Returns:
        (rc, the lines to print).
    """
    out = ["BIRTH PREFLIGHT — what this conversation was born on, and whether its class allows it"]
    out.append(_row("class asserted", str(class_name or "(none stated)")))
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
    requirement, rule = required_for(class_name, law)
    out.append(_row("requirement", requirement, "from " + rule))
    rc, reason = verdict_for(requirement, tier, law)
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


def record(path: pathlib.Path, class_name: str, tiers: dict[str, Any], rows: list[dict[str, Any]],
           burn: tuple[int, dict[str, Any], dict[str, Any]], rc: int) -> int:
    """Append one receipt row to the ledger the declaration names — through the append guard (C6).

    Args:
        path: the resolved ledger path.
        class_name: the class the sitting asserted.
        tiers: `tiers_of` output, recorded so the receipt states the mapping it was judged under.
        rows: `birth_rows` output.
        burn: `burn_now` output.
        rc: the verdict that was returned.

    Returns:
        0 on an accepted append, 2 when the ledger refuses — a receipt that was not written is loud.
    """
    sys.path.insert(0, str(REPO))
    from scripts.lib.write_guard import append_lines

    users = _user_rows(rows)
    reading = (burn[1] or {}).get("reading") or {}
    capacity = burn[2] or {}
    row = {
        "schema_version": "1.0",
        "stamp": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "writer": WRITER,
        "class": str(class_name or ""),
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
                        help="the task class this sitting asserts (see task_class_routing)")
    parser.add_argument("--record", action="store_true", help="append a receipt row to the declared ledger")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls over fixtures only")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.class_name:
        print(f"FATAL ({WRITER}): --class is required — this instrument may not invent the class it exists to "
              f"check (an absent assertion is not a default)")
        return EXIT_CANNOT_DECIDE
    try:
        policy = _yaml(POLICY)
        law = law_of(policy)
        tiers = tiers_of(policy)
        rows = birth_rows()
        burn = burn_now()
    except SystemExit as exc:
        print(str(exc))
        return EXIT_CANNOT_DECIDE
    rc, lines = do_check(args.class_name, law=law, tiers=tiers, rows=rows, burn=burn)
    for line in lines:
        print(line)
    if args.record:
        block = (policy.get("birth_preflight") or {})
        declared = str(block.get("ledger") or "")
        if not declared:
            print("  !! NOT RECORDED: the declaration names no birth_preflight.ledger")
            return EXIT_CANNOT_DECIDE if rc == EXIT_OK else rc
        recorded = record(REPO / declared.lstrip("@"), args.class_name, tiers, rows, burn, rc)
        if recorded != EXIT_OK and rc == EXIT_OK:
            rc = EXIT_CANNOT_DECIDE
    return rc


if __name__ == "__main__":
    sys.exit(main())
