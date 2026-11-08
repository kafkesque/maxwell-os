#!/usr/bin/env python3
"""cloud_balance.py — the MEASURED cloud spend ceiling (replaces an estimate with a bill).

WHY (D-3273 / D-3109): before this script the only word the repo had for cloud spend was
`cost_source: estimated` — arithmetic over a vendor rate table, written by the harness. A CEILING computed
from an estimate is not a ceiling: during the provider's peak window the invoice is 2x the table, so the
gate could read half of what the owner is actually billed and permit the breach silently.

WHAT IS MEASURED, AND WHAT IS NOT. The provider answers `GET /user/balance` with an authoritative balance
(read 2026-11-01: HTTP 200, `{"total_balance":"0.45"}`). This script appends that reading to an append-only
ledger, and derives spend as

    spend = sum of NEGATIVE deltas between consecutive ledger rows inside the window

so a TOP-UP (a POSITIVE delta) can never be mistaken for negative spend, and a spend can never hide inside
a top-up. No baseline bookkeeping, no top-up log: the deltas say it. Every threshold and path is READ from
config/escalation_policy.yaml#pricing.spend_instrument — this file restates no value of its own (C12).

TRI-STATE EXIT (BUG-457): 0 measured under the ceiling; 1 measured AT/OVER the ceiling (a real breach);
2 UNKNOWN — fewer than two rows inside the window, so nothing can be derived (loud, never red: a gate that
sits permanently red is the D-3101 anti-pattern, and a gate that invents a zero is worse).

    python3 scripts/cloud_balance.py --record       # take one reading (network) and append it
    python3 scripts/cloud_balance.py --check        # offline: derive spend for the current calendar month
    python3 scripts/cloud_balance.py --selftest     # known-answer controls, touching nothing else

`--check` is deliberately OFFLINE: a ceiling must be readable when the network is down, and a gate in
`just health` must never depend on a third party answering.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import yaml  # noqa: E402

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "scripts/cloud_balance.py"
SURFACE_REL = "config/escalation_policy.yaml"
PRICING_KEY = "pricing"
INSTRUMENT_KEY = "spend_instrument"
REQUIRED_KEYS: tuple[str, ...] = ("reader", "endpoint", "ledger", "method", "fail_mode", "secret_store",
                                  "ceiling_home", "max_reading_age_hours", "secret_read_timeout_seconds")
ROW_SCHEMA = "1"
REF_RE = re.compile(r"^@?(?P<path>[^#]+)#(?P<dotted>.+)$")
MONTHLY_WINDOW = "calendar_month"
VERDICT_OK, VERDICT_BREACH, VERDICT_UNKNOWN = 0, 1, 2


def _as_float(value: Any) -> float | None:
    """Parse a money string ('0.45') or number to float; None when it is not a number (never a silent zero)."""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def instrument() -> dict[str, Any]:
    """Read the DECLARED instrument block fail-closed — an absent key is the error, never a default (D-2644)."""
    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / SURFACE_REL).read_text(encoding="utf-8")) or {}
    block = (cfg.get(PRICING_KEY) or {}).get(INSTRUMENT_KEY)
    if not isinstance(block, dict):
        raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + PRICING_KEY + "." + INSTRUMENT_KEY
                         + " is ABSENT — a meter with no declared endpoint is a meter that measures nothing (C12)")
    for key in REQUIRED_KEYS:
        if block.get(key) in (None, "", []):
            raise SystemExit("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + PRICING_KEY + "." + INSTRUMENT_KEY
                             + "." + key + " is ABSENT — a missing declaration is the error (D-2644)")
    return block


def resolve_ref(ref: str) -> Any:
    """Resolve '@config/x.yaml#a.b.c' to the value there — one home, read not restated (D-3034)."""
    m = REF_RE.match(str(ref))
    if m is None:
        raise SystemExit("FATAL (" + WRITER + "): ceiling_home " + repr(ref) + " is not '@path#dotted.key'")
    path = Path(__file__).resolve().parents[1] / m.group("path")
    doc: Any = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for part in m.group("dotted").split("."):
        if not isinstance(doc, dict) or part not in doc:
            raise SystemExit("FATAL (" + WRITER + "): ceiling_home " + repr(ref) + " does not resolve at "
                             + repr(part) + " — a ceiling that points nowhere bounds nothing")
        doc = doc[part]
    return doc


def _run_quiet(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Run a command with a HARD bound; a timeout is UNKNOWN, never a hang (BUG-1351, D-3273).

    The bound is an argument because the caller reads it from the declaration: a literal here would be a second
    home for a number the config owns (C12). A command that does not answer in time is the same fact as one
    that answers with an error — *no reading was taken* — so both arrive as the tri-state's UNKNOWN, with the
    reason named rather than a terminal left holding.
    """
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise SystemExit("UNKNOWN (" + WRITER + "): the secret store did not answer within " + str(timeout)
                         + "s — no reading was taken, so nothing is claimed. The keychain reveal is gated "
                         "behind a GUI authorization dialog here; grant it once (Always Allow) and re-run "
                         "(BUG-1351)") from exc


def api_key(store: dict[str, Any], timeout: float) -> str:
    """Read the key from the store the CONFIG names — never the class of item this script assumes (BUG-1161)."""
    raw = _run_quiet(["security", "find-generic-password", "-s", str(store["service"]),
                      "-a", str(store["account"]), "-w"], timeout)
    if raw.returncode != 0:
        raise SystemExit("UNKNOWN (" + WRITER + "): the secret store did not answer ('"
                         + raw.stderr.strip().splitlines()[-1] + "') — no reading was taken, so nothing is claimed")
    try:
        return str(json.loads(raw.stdout)[str(store["field"])])
    except (ValueError, KeyError) as exc:
        raise SystemExit("UNKNOWN (" + WRITER + "): the store answered but carries no " + repr(store["field"])
                         + " (" + type(exc).__name__ + ")") from exc


def fetch_balance(block: dict[str, Any]) -> dict[str, Any]:
    """Take ONE authoritative reading. Raises SystemExit(UNKNOWN) rather than returning a fabricated zero."""
    req = urllib.request.Request(str(block["endpoint"]),
                                 headers={"Authorization": "Bearer "
                                          + api_key(block["secret_store"],
                                                    float(block["secret_read_timeout_seconds"]))})
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = json.loads(response.read())
    except Exception as exc:  # noqa: BLE001 - every failure here means "no reading", which is UNKNOWN
        raise SystemExit("UNKNOWN (" + WRITER + "): " + type(exc).__name__ + ": " + str(exc)
                         + " — the endpoint did not answer, so spend is UNKNOWN, not zero") from exc
    infos = payload.get("balance_infos") or []
    if not infos:
        raise SystemExit("UNKNOWN (" + WRITER + "): the answer carries no balance_infos — nothing was measured")
    info = infos[0]
    total = _as_float(info.get("total_balance"))
    if total is None:
        raise SystemExit("UNKNOWN (" + WRITER + "): total_balance " + repr(info.get("total_balance"))
                         + " is not a number")
    return {"schema_version": ROW_SCHEMA, "kind": "cloud_balance",
            "taken_utc": dt.datetime.now(dt.UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "currency": str(info.get("currency") or ""), "total_balance": total,
            "granted_balance": _as_float(info.get("granted_balance")),
            "topped_up_balance": _as_float(info.get("topped_up_balance")),
            "is_available": bool(payload.get("is_available")), "writer": WRITER}


def read_ledger(path: Path) -> list[dict[str, Any]]:
    """Every readable row, oldest first. An unreadable line is a NAMED fault, never a shorter history (C16)."""
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise SystemExit("FATAL (" + WRITER + "): " + str(path) + ":" + str(number)
                             + " is not JSON — a reader that skips it reports a shorter history as the whole one"
                             ) from exc
        if row.get("total_balance") is None:
            raise SystemExit("FATAL (" + WRITER + "): " + str(path) + ":" + str(number) + " carries no total_balance")
        rows.append(row)
    return rows


def month_start(now: dt.datetime) -> dt.datetime:
    """The first instant of the current calendar month — the window the owner's ceiling is stated in."""
    return dt.datetime(now.year, now.month, 1, tzinfo=dt.UTC)


def spend_in_window(rows: list[dict[str, Any]], start: dt.datetime) -> dict[str, Any]:
    """PURE: sum of NEGATIVE deltas inside the window; a positive delta is a top-up and is NOT spend.

    Rows are summed as consecutive deltas, so a reading taken before the window contributes only through the
    delta that crosses into it. Returns the measured spend, the top-ups seen (reported, never subtracted) and
    the row count that made the number derivable.
    """
    inside = [r for r in rows if _parse_ts(str(r.get("taken_utc") or "")) is not None
              and _parse_ts(str(r.get("taken_utc") or "")) >= start]
    spent = 0.0
    topped_up = 0.0
    for previous, current in zip(inside, inside[1:], strict=False):
        delta = float(previous["total_balance"]) - float(current["total_balance"])
        if delta > 0:
            spent += delta
        else:
            topped_up += -delta
    # BUG-1167 (D-3273 clause 2): spend between the LAST reading before the window and the FIRST inside it is
    # split across two months and CANNOT be attributed to one of them. It is neither counted (that would bill a
    # month for its predecessor's spend) nor dropped in silence (that would under-read a ceiling). It is NAMED.
    before = [r for r in rows if _parse_ts(str(r.get("taken_utc") or "")) is not None
              and _parse_ts(str(r.get("taken_utc") or "")) < start]
    boundary = None
    if before and inside:
        boundary = round(float(before[-1]["total_balance"]) - float(inside[0]["total_balance"]), 6)
    return {"rows": len(inside), "spent_usd": round(spent, 6), "topped_up_usd": round(topped_up, 6),
            "boundary_usd": boundary, "first": inside[0] if inside else None,
            "last": inside[-1] if inside else None}


def _parse_ts(text: str) -> dt.datetime | None:
    """Parse an ISO stamp with a Z suffix; None when unreadable (a fault, never the epoch)."""
    if not text:
        return None
    try:
        return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def verdict(measured: dict[str, Any], ceiling: float) -> int:
    """PURE tri-state: a breach is 1, an underivable month is 2, a measured month under the ceiling is 0."""
    if measured["rows"] < 2:
        return VERDICT_UNKNOWN
    return VERDICT_BREACH if measured["spent_usd"] >= float(ceiling) else VERDICT_OK


def reading_age_hours(measured: dict[str, Any], now: dt.datetime) -> float | None:
    """How old the newest reading is, in hours — None when it cannot be dated (a fault, never 'fresh').

    PURE, so a control's answer is known rather than clock-dependent.
    """
    last = measured.get("last")
    if not last:
        return None
    stamp = _parse_ts(str(last.get("taken_utc") or ""))
    return None if stamp is None else (now - stamp).total_seconds() / 3600.0


def resolve_state(state: int, age: float | None, max_age: float) -> int:
    """A GREEN verdict may not survive an UNBOUNDED reading (BUG-1208) — PURE, and the whole of the repair.

    MEASURED 2026-11-03 on this account: a balance reading 46.2 h old said 10.05 USD where 5.33 existed, because
    spend is the sum of NEGATIVE DELTAS between readings and money that left after the newest row is a GAP, not a
    delta. `spent` is therefore a LOWER bound and `balance` an UPPER bound while the gap is open — so rc 0 over it
    is a verdict claiming more than the instrument measured (D-3273). The asymmetry is deliberate: a measured
    BREACH (1) is NOT downgraded, because money that provably left is spent whether or not the reading is fresh;
    only the GREEN reading depends on the balance being current.
    """
    if state == VERDICT_OK and (age is None or age > float(max_age)):
        return VERDICT_UNKNOWN
    return state


def spendable(measured: dict[str, Any], ceiling: float) -> dict[str, Any]:
    """How much can ACTUALLY be spent now — the smaller of the ceiling's headroom and the balance held.

    WHY THIS EXISTS (D-3273, measured 2026-11-01). `--check` used to print `remaining = ceiling - spent`,
    which answered "how much of the CEILING is left" while a reader hears "how much money I can spend".
    MEASURED that day: ceiling headroom 49.93 USD against a provider balance of 0.37 USD — the printed
    number overstated what was spendable by 135x. Two different quantities had been collapsed into one word,
    and the wrong one was printed. So they are now named SEPARATELY and the binding one is labelled:
    a ceiling PERMITS, a balance ENABLES, and the smaller of the two is what a turn can rely on.
    """
    remaining_ceiling = max(0.0, float(ceiling) - float(measured["spent_usd"]))
    balance = _as_float((measured.get("last") or {}).get("total_balance"))
    if balance is None:
        return {"remaining_ceiling": remaining_ceiling, "balance": None,
                "spendable": remaining_ceiling, "binding": "ceiling (NO BALANCE READING — unverified)"}
    spendable_usd = max(0.0, min(remaining_ceiling, balance))
    binding = "balance" if balance < remaining_ceiling else "ceiling"
    return {"remaining_ceiling": remaining_ceiling, "balance": balance,
            "spendable": spendable_usd, "binding": binding}


def do_record(block: dict[str, Any]) -> int:
    """Take one reading and append it. Appending is the whole act, so the row IS the artifact (D-3036)."""
    ledger = Path(__file__).resolve().parents[1] / str(block["ledger"])
    row = fetch_balance(block)
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.touch(exist_ok=True)          # the first ROW is this file's creation; an empty ledger is zero readings
    append_lines(ledger, [json.dumps(row, sort_keys=True)], writer=WRITER)
    print("RECORDED " + str(row["taken_utc"]) + " balance " + str(row["total_balance"]) + " "
          + str(row["currency"]) + " -> " + str(block["ledger"]))
    return VERDICT_OK


def do_check(block: dict[str, Any], now: dt.datetime | None = None) -> int:
    """Derive the month's spend from the ledger alone, and compare it with the ceiling it points at.

    `now` is injectable so a control can render this function's OWN OUTPUT (labels, staleness line, rc) at a known
    instant: every BUG-1208 control that tested a PURE helper still passed while the labels below were unreachable
    (declared 2026-11-03 by audit), so the wiring needs an answer that is known, not a clock.
    """
    ledger = Path(__file__).resolve().parents[1] / str(block["ledger"])
    ceiling = _as_float(resolve_ref(str(block["ceiling_home"])))
    if ceiling is None:
        raise SystemExit("FATAL (" + WRITER + "): " + str(block["ceiling_home"]) + " is not a number")
    now = now or dt.datetime.now(dt.UTC)
    measured = spend_in_window(read_ledger(ledger), month_start(now))
    #: TWO readings, kept apart because they are measured by TWO things (D-3273): the MONEY comes from the ledger's
    #: deltas alone, the STATE is that money reading BOUNDED BY THE AGE of the sample it is derived from. Folding
    #: them into one name is how BUG-1208 read as green: `verdict()` was the whole answer, so a month derived from a
    #: 46.2 h old balance printed rc 0.
    money = verdict(measured, ceiling)
    max_age = _as_float(block.get("max_reading_age_hours"))
    if max_age is None:
        raise SystemExit("FATAL (" + WRITER + "): max_reading_age_hours is not a number — a reading with no age "
                         "ceiling is read as fresh forever, which is BUG-1208 (C16)")
    age = reading_age_hours(measured, now)
    #: `spend_in_window` keeps ONLY rows it can date, so a derivable month always yields a number here; the
    #: `age is None` arm stays as the fail-closed guard for a PURE helper whose contract could change (C16).
    bounded = age is None or age > float(max_age)
    state = resolve_state(money, age, float(max_age))
    print("cloud spend — MEASURED from " + str(block["ledger"]) + " (window " + MONTHLY_WINDOW
          + ", since " + month_start(now).date().isoformat() + ")")
    if money == VERDICT_UNKNOWN:
        #: The ONE reason the money lines are withheld: there is no DELTA to report yet. Deliberately keyed on the
        #: money reading and not on `state`, so a stale-but-measured month still prints its (bounded) numbers.
        print("  UNKNOWN: " + str(measured["rows"]) + " reading(s) in the window — spend needs TWO (a delta needs "
              "a before and an after). Take one with --record; this is loud, NOT red (BUG-457).")
        if measured["last"] is not None:
            print("  current balance " + str(measured["last"]["total_balance"]) + " " + str(measured["last"]["currency"]))
        return state
    print("  spent      {:>10,.4f} USD{}".format(
        measured["spent_usd"],
        "  LOWER BOUND — spend since the newest reading is not a delta (BUG-1208)" if bounded else ""))
    print("  topped up  {:>10,.4f} USD (a TOP-UP is not negative spend; it is reported, never subtracted)"
          .format(measured["topped_up_usd"]))
    print("  ceiling    {:>10,.4f} USD  ({})".format(ceiling, block["ceiling_home"]))
    capacity = spendable(measured, ceiling)
    print("  ceiling rem{:>10,.4f} USD  what the CEILING still permits".format(capacity["remaining_ceiling"]))
    if capacity["balance"] is None:
        print(f"  balance    {0.0:>10,.4f} USD  NO READING — capacity is UNVERIFIED (take one with --record)"
              )
    else:
        print("  balance    {:>10,.4f} USD  {}".format(
            capacity["balance"],
            "UPPER BOUND — spend after the newest reading is invisible to a delta (BUG-1208)"
            if bounded else "what the account actually HOLDS"))
    print("  spendable  {:>10,.4f} USD  smaller of the two — BOUND BY: {}".format(
        capacity["spendable"], capacity["binding"]))
    if capacity["binding"] == "balance":
        print("             ^ the BALANCE, not the ceiling, is the binding constraint: the ceiling permits "
              "more than exists.")
    if measured.get("boundary_usd") is not None:
        print("  boundary   {:>10,.4f} USD moved between the last reading BEFORE the window and the first one "
              "inside it".format(measured["boundary_usd"]))
        print("             ^ that amount straddles two months and is COUNTED IN NEITHER: it is named, not "
              "guessed (D-3273). A --record on the 1st closes the gap.")
    if age is not None:
        print(f"  staleness  {age:>10,.1f} h since the last reading (declared ceiling "
              f"{max_age:g} h; take one with --record)")
    if state == VERDICT_UNKNOWN:
        #: Reachable ONLY as a GREEN reading downgraded by age (a delta-less month returned above, a BREACH is
        #: never downgraded) — so this line always names the bound the staleness opened.
        print("  !! UNVERIFIED — the newest reading is " + ("undateable" if age is None else f"{age:.1f} h old")
              + f", past the declared {max_age:g} h ceiling: `spent` is a LOWER bound, so `ceiling rem`, `balance` "
              "and `spendable` are UPPER bounds and every runway derived from them is too — no GREEN verdict can "
              "be given (BUG-1208/D-3273). Take one with --record.")
    if state == VERDICT_BREACH:
        print("  !! CEILING REACHED — a ceiling is a GATE, not a budget: raising it is an OWNER word with a reason")
    return state


def selftest() -> int:
    """Known-answer controls: the delta arithmetic, the top-up trap, the window edge, and the unknown state."""
    passed, failed = 0, []

    def control(name: str, got: Any, want: Any, why: str) -> None:
        nonlocal passed
        if got == want:
            passed += 1
        else:
            failed.append(name + ": got " + str(got) + ", want " + str(want) + " (" + why + ")")

    now = dt.datetime(2026, 11, 15, 12, tzinfo=dt.UTC)
    start = month_start(now)

    def row(day: int, balance: float, month: int = 11) -> dict[str, Any]:
        return {"taken_utc": dt.datetime(2026, month, day, 9, tzinfo=dt.UTC).isoformat().replace("+00:00", "Z"),
                "total_balance": balance, "currency": "USD"}

    spend_down = spend_in_window([row(1, 10.0), row(5, 7.5)], start)
    control("spend_is_a_negative_delta", spend_down["spent_usd"], 2.5, "10.00 -> 7.50 is 2.50 of spend")
    control("two_rows_are_derivable", spend_down["rows"], 2, "a delta needs a before and an after")
    spend_up = spend_in_window([row(1, 1.0), row(5, 21.0)], start)
    control("a_top_up_is_not_spend", spend_up["spent_usd"], 0.0, "a balance that ROSE spent nothing")
    control("a_top_up_is_reported", spend_up["topped_up_usd"], 20.0, "the rise is visible without being spend")
    mixed = spend_in_window([row(1, 10.0), row(5, 4.0), row(6, 30.0), row(9, 29.0)], start)
    control("spend_around_a_top_up", mixed["spent_usd"], 7.0, "6.00 spent, then 1.00 spent after the top-up")
    across = spend_in_window([row(1, 10.0, month=10), row(3, 9.0)], start)
    control("window_is_the_calendar_month", across["spent_usd"], 0.0,
            "an October row is OUTSIDE a November window, and the window's own first row is the baseline")
    control("boundary_delta_is_named", spend_in_window([row(28, 20.0, month=10), row(2, 15.0)], start)["boundary_usd"],
            5.0, "spend straddling the window edge is NAMED so the reader knows it is counted in neither month")
    control("no_boundary_without_a_pre_window_row", spend_in_window([row(1, 10.0), row(5, 7.5)], start)["boundary_usd"],
            None, "no earlier reading means no boundary claim exists to make")
    control("one_row_is_unknown", verdict({"rows": 1, "spent_usd": 0.0}, 50.0), VERDICT_UNKNOWN,
            "nothing can be derived from one reading")
    control("empty_is_unknown", verdict({"rows": 0, "spent_usd": 0.0}, 50.0), VERDICT_UNKNOWN,
            "an absent ledger is UNKNOWN, never a measured zero")
    control("under_ceiling_is_ok", verdict({"rows": 2, "spent_usd": 49.99}, 50.0), VERDICT_OK, "under the gate")
    control("at_ceiling_is_a_breach", verdict({"rows": 2, "spent_usd": 50.0}, 50.0), VERDICT_BREACH,
            "the ceiling is a GATE: reaching it is the breach, not crossing it")
    control("ceiling_resolves", _as_float(resolve_ref(instrument()["ceiling_home"])) is not None, True,
            "the declared ceiling pointer must resolve, or the gate bounds nothing")
    control("instrument_declares_reader", str(instrument()["reader"]), WRITER,
            "the declared reader IS this file (a meter that names another script is a second home)")
    control("money_parse_refuses_junk", _as_float("abc"), None, "junk is None, never 0.0")

    # ── BUG-1351: A METER THAT CAN HANG IS NOT TRI-STATE ────────────────────────────────────────────
    # `--record` used to block forever on a keychain reveal the OS gates behind a GUI dialog, emitting no exit
    # code at all — the one state (UNKNOWN, 2) the contract exists to produce, and the reason both readings had
    # gone stale. The bound is proven in BOTH directions: a command that answers is read, a command that does
    # not is UNKNOWN within its declared bound and never holds the terminal.
    timed_out = "did not raise"
    try:
        _run_quiet(["sleep", "5"], 0.2)
    except SystemExit as exc:
        timed_out = "UNKNOWN" if "UNKNOWN" in str(exc) else "OTHER: " + str(exc)[:40]
    control("a_hung_secret_read_is_UNKNOWN_not_a_hang", timed_out, "UNKNOWN",
            "MEASURED 2026-11-08: the keychain reveal does not answer in 10 s, so --record blocked silently")
    answered = _run_quiet(["echo", "ok"], 5.0)
    control("a_command_that_answers_is_still_read", (answered.returncode, answered.stdout.strip()), (0, "ok"),
            "the bound may not turn a working read into a refusal")
    control("the_bound_is_declared_in_its_one_home",
            float(instrument()["secret_read_timeout_seconds"]) > 0, True,
            "a literal bound in code would be a second home for a number the config owns (C12)")
    #: The OTHER half of the same defect: the tri-state was implemented for DERIVED verdicts only. Every UNKNOWN
    #: reading raised SystemExit("UNKNOWN (...") and CPython exits 1 for a string payload — an UNKNOWN a reviewer
    #: reads as a BREACH. The marker is the token, not the word appearing somewhere in the text.
    control("an_UNKNOWN_reading_exits_2_not_1", unknown_is_exit_2("UNKNOWN (" + WRITER + "): no reading"), 2,
            "BUG-1351: rc 1 is the BREACH state; an UNKNOWN reading may not borrow it (BUG-457)")
    control("a_FATAL_is_not_an_UNKNOWN", unknown_is_exit_2("FATAL (" + WRITER + "): a missing declaration"), None,
            "only the UNKNOWN marker maps; a FATAL keeps CPython's own code")
    control("the_word_alone_is_not_the_token",
            unknown_is_exit_2("an UNKNOWN-ish thing happened"), None,
            "a substring test would map prose about UNKNOWN onto the UNKNOWN code")
    balance_binds = spendable({"rows": 2, "spent_usd": 0.07,
                               "last": {"total_balance": "0.37"}}, 50.0)
    control("balance_binds_capacity", round(balance_binds["spendable"], 4), 0.37,
            "MEASURED 2026-11-01: 49.93 of ceiling headroom against 0.37 of balance — the balance is spendable")
    control("balance_binds_is_named", balance_binds["binding"], "balance",
            "the binding quantity must be LABELLED, not left for the reader to infer")
    ceiling_binds = spendable({"rows": 2, "spent_usd": 49.0,
                               "last": {"total_balance": "100.00"}}, 50.0)
    control("ceiling_binds_capacity", round(ceiling_binds["spendable"], 4), 1.0,
            "a fat balance does not license spending past the ceiling")
    control("ceiling_binds_is_named", ceiling_binds["binding"], "ceiling",
            "the ceiling still governs when money is plentiful")
    unread = spendable({"rows": 2, "spent_usd": 1.0, "last": None}, 50.0)
    control("no_balance_reading_is_unverified", unread["binding"].endswith("unverified)"),
            True, "an absent balance must say UNVERIFIED rather than silently claim the ceiling")

    # ── BUG-1208: A GREEN VERDICT MAY NOT SURVIVE AN UNBOUNDED READING ─────────────────────────────
    # Each control is a way that statement could be false again: a stale reading read as fresh, an undateable
    # stamp read as fresh, a measured BREACH downgraded to "cannot decide" (which would hide money already gone),
    # or an age ceiling that nobody declared and the reader therefore invented.
    def stamp(hours_ago: float) -> dict[str, Any]:
        return {"taken_utc": (now - dt.timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z"),
                "total_balance": 10.0}

    control("a_fresh_reading_keeps_its_green_verdict",
            resolve_state(VERDICT_OK, reading_age_hours({"last": stamp(0.5)}, now), 12.0), VERDICT_OK,
            "a reading inside the declared age still decides")
    control("a_stale_reading_cannot_keep_a_GREEN_verdict",
            resolve_state(VERDICT_OK, reading_age_hours({"last": stamp(46.2)}, now), 12.0), VERDICT_UNKNOWN,
            "MEASURED 2026-11-03: 46.2 h old said 10.05 USD where 5.33 existed, and rc was 0 (BUG-1208)")
    control("a_measured_BREACH_is_not_downgraded_by_staleness",
            resolve_state(VERDICT_BREACH, reading_age_hours({"last": stamp(100.0)}, now), 12.0), VERDICT_BREACH,
            "money that provably left is spent whether or not the reading is fresh")
    control("an_undateable_reading_is_never_fresh",
            resolve_state(VERDICT_OK, reading_age_hours({"last": {"taken_utc": "not-a-stamp"}}, now), 12.0),
            VERDICT_UNKNOWN, "an absent stamp is not a zero age")
    control("the_age_ceiling_is_declared_and_read_from_its_one_home",
            _as_float(instrument().get("max_reading_age_hours")) is not None, True,
            "the ceiling is in pricing.spend_instrument, not restated in this file (C12/D-2646)")

    # ── THE WIRING (found by audit 2026-11-03, BEFORE any reviewer saw the repair) ────────────────────
    # Every control above tests a PURE helper, and every one of them passed while the labels those helpers feed
    # were UNREACHABLE in `do_check`: the pre-existing `if state == VERDICT_UNKNOWN` branch returned before them,
    # so a 46.2 h old reading would have printed the "spend needs TWO readings" text instead of its bounds. A pure
    # function cannot be wrong about a line nobody prints. These controls RENDER `do_check` and read its output,
    # so "labels its spend LOWER BOUND" is an answer this file gives rather than a claim about a helper.
    def rendered(rows: list[dict[str, Any]], max_age: float = 12.0) -> tuple[int, str]:
        """Run `do_check` against a temp ledger at the fixture instant; return (rc, stdout)."""
        with tempfile.TemporaryDirectory() as tmp:
            led = Path(tmp) / "ledger.jsonl"
            led.write_text("\n".join(json.dumps(r, sort_keys=True) for r in rows) + "\n", encoding="utf-8")
            block = {"ledger": str(led), "max_reading_age_hours": max_age,
                     "ceiling_home": str(instrument()["ceiling_home"])}
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = do_check(block, now=now)
            return rc, buf.getvalue()

    def bal(hours_ago: float, amount: float) -> dict[str, Any]:
        return {"taken_utc": (now - dt.timedelta(hours=hours_ago)).isoformat().replace("+00:00", "Z"),
                "total_balance": amount, "currency": "USD"}

    # The fixture's spend is 0.05 USD: inside any plausible ceiling, and the ceiling itself is READ from its one
    # home (never restated here) so this control cannot pin a number of its own (C12).
    stale_rc, stale_out = rendered([bal(48.0, 10.10), bal(46.2, 10.05)])
    control("a_STALE_run_returns_2_and_still_PRINTS_its_numbers", stale_rc, VERDICT_UNKNOWN,
            "the numbers are the best measurement available; the VERDICT is what staleness withholds (BUG-1208)")
    control("the_LOWER_bound_label_is_REACHABLE", "LOWER BOUND" in stale_out, True,
            "spend since the newest reading is a gap, and the label that says so is printed, not dead code")
    control("the_UPPER_bound_label_is_REACHABLE", "UPPER BOUND" in stale_out, True,
            "the balance is an upper bound for the same reason — and 'HOLDS' must NOT be claimed here")
    control("a_stale_run_names_the_age_and_the_declared_ceiling",
            ("46.2 h old" in stale_out, "declared 12 h ceiling" in stale_out), (True, True),
            "a bound is useful only with the age that opened it and the ceiling that age is judged against")
    control("a_stale_run_names_the_DERIVED_bound_too",
            "`spendable` are UPPER bounds" in stale_out, True,
            "`ceiling rem` and `spendable` are computed FROM the bounds, so they inherit the direction (D-3273)")
    fresh_rc, fresh_out = rendered([bal(2.0, 10.10), bal(0.5, 10.05)])
    control("a_FRESH_run_keeps_rc_0_and_claims_no_bound",
            (fresh_rc, "LOWER BOUND" in fresh_out, "UPPER BOUND" in fresh_out), (VERDICT_OK, False, False),
            "labeling a current reading as a bound would make the labels meaningless")
    breach_rc, breach_out = rendered([bal(48.0, 100.10), bal(46.2, 10.05)])
    control("a_STALE_BREACH_stays_rc_1_and_never_becomes_cannot_decide",
            (breach_rc, "CEILING REACHED" in breach_out), (VERDICT_BREACH, True),
            "90.05 USD of provable spend does not become invisible because the sample is old")

    print(("OK " if not failed else "FAILED ") + str(passed) + "/" + str(passed + len(failed))
          + " known-answer controls (" + WRITER + ")")
    return 0 if not failed else 1


def unknown_is_exit_2(code: object) -> int | None:
    """Map a raised `SystemExit` payload to the tri-state's exit code; None when it is not an UNKNOWN (BUG-1351).

    THE DEFECT THIS EXISTS FOR. Every UNKNOWN path in this file raised `SystemExit("UNKNOWN (...)")`, and CPython
    exits **1** for a string payload — so the docstring's contract (0 ok / 1 breach / 2 UNKNOWN, BUG-457's
    tri-state) was implemented for the DERIVED verdicts and silently not for the READINGS. A reviewer that
    branches on rc saw an UNKNOWN reading as a breach, and `just health` would have read it as a hard failure
    rather than the loud-but-not-red state the contract exists to provide. A string that merely CONTAINS the word
    is not the token: the marker is `UNKNOWN (` at position 0.
    """
    if isinstance(code, str) and code.startswith("UNKNOWN ("):
        return VERDICT_UNKNOWN
    return None


def main(argv: list[str]) -> int:
    """One verb exactly: --record (network), --check (offline), --selftest (controls)."""
    ap = argparse.ArgumentParser(description="Measured cloud spend ceiling (see docstring).")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", action="store_true")
    group.add_argument("--check", action="store_true")
    group.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    block = instrument()
    try:
        return do_record(block) if args.record else do_check(block)
    except SystemExit as exc:
        unmapped: int | None = unknown_is_exit_2(exc.code)
        if unmapped is None:
            raise
        #: BUG-1351: the message is PRINTED before the code replaces it — a code without its reason is the
        #: fabricated-absence class, and the reason is the only thing that tells an operator what to do.
        print(str(exc.code), file=sys.stderr)
        raise SystemExit(unmapped) from None


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
