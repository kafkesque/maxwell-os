#!/usr/bin/env python3
"""check_rail_currency.py - per rail: its TIER, the AGE of its last receipt, and a refusal past the budget (T-447).

WHY THIS EXISTS, MEASURED RATHER THAN ARGUED. The ladder has 391 declaring lines and the commit boundary runs 9 of
them (2.3 %). Everything else is measured only when somebody chooses to run it, and a rail that does not run
produces NO evidence at all - not a red, not a green, nothing. So the tree's silence has been read as assent:
BUG-1566's mutation gate sat red for 23 hours, and the isor drift of BUG-1393/1394 was live in the fast tier for at
least 26 hours before this sitting measured it. `run_ladder --receipt-check` answers that question ONE level up - is
the whole set current? - in the tri-state it must (0 clean / 1 recorded red / 2 unknown). What it cannot say is
WHICH rail is old, because a whole-set verdict is one claim about 391 subjects.

THE RULE, AND IT HAS EXACTLY ONE FORM: a rail is CURRENT when a scan that COVERED it is inside the declared budget
(`config/rail_registry.yaml#ladder_receipt.max_age_hours`). No second number is invented here, and no per-rail budget
is declared, because coverage is a property of the TIER and the tier is already declared:

  * a DEEP rail is covered only by a WHOLE-SET scan (tier `all`) - a fast scan SKIPS it by declaration;
  * an ALWAYS rail is covered by any scan, because skipping it is what the always list exists to forbid;
  * every other rail is FAST and is covered by any scan.

WHY A SCAN OF A DIFFERENT LADDER COVERS NOTHING. The scan's `line_set_fingerprint` is a digest of the exact lines it
ran. A line added since the last full scan has never been measured, however recent that scan is, so the fingerprint is
compared BEFORE the age and a mismatch reports UNMEASURED rather than fresh (D-2660: a verdict is a claim about the
ladder at the moment of measurement). The same rule rejects a record whose `state` is not `finished` - a killed scan
is a NAMED state (BUG-1010), not a partial credit.

WHICH HOME IS READ, AND WHY IT IS TRACKED. The evidence is `config/rail_registry.yaml#ladder_receipt.journal`, an
append-only TRACKED ledger: one compact row per scan. The verbose record in `temp/` stays the working copy - it holds
every line's text and cost - but a verdict whose ONLY home is a gitignored file can be deleted, and deleting a red
record turns a measured fault (rc 1) into an owner-owed silence (rc 2) that several ladder lines tolerate. That is a
verdict bought by `rm` (BUG-1508). The tracked row keeps the CLAIM: tier, recipe, moment, ladder fingerprint, commit,
state, and how many faults were measured, at ~500 B per scan instead of 82 KB.

THREE ANSWERS, THE LADDER'S OWN TRI-STATE (BUG-457), and the middle one is the point of the whole file:
  0 every declared rail is covered by a scan inside the budget;
  1 a NAMED rail has no covering receipt inside the budget - stale, or never measured on this ladder at all;
  2 the journal itself is absent or unreadable, so NOTHING is known - LOUD and owner-owed, never green.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_rail_families as families  # noqa: E402 - the ONE declared pattern for a rail named in a line
import run_ladder as ladder  # noqa: E402 - the ladder OWNS the receipt, the tier cut and the line parser

REGISTRY = ROOT / "config" / "rail_registry.yaml"
EXIT_CLEAN, EXIT_FATAL, EXIT_OWED = 0, 1, 2
CURRENT, STALE, UNMEASURED = "current", "stale", "unmeasured"
NAMED = 12  # how many offenders a reading names before it reports the remainder as a count


def fingerprint_of(recipe: str, lines: list[str]) -> str:
    """The ladder's identity as the receipt spells it - READ from its one home, never re-derived here."""
    return ladder.line_set_fingerprint(recipe, lines)


def rail_of(line: str) -> str:
    """The rail a declaring line names, or the line's own head when it names no path (a `just` sub-recipe, say)."""
    found = families.SUBJECT.search(line)
    if found:
        return found.group(1)
    head = line.strip().split(" ")[0] if line.strip() else ""
    return head or line.strip()


def tier_of(line: str, deep: dict[str, float], always: dict[str, str]) -> tuple[str, str]:
    """(tier, rail) for ONE declaring line. `always` WINS over `deep`, exactly as the fast partition decides."""
    for rail in always:
        if ladder.names_rail(line, rail):
            return "always", rail
    for rail in deep:
        if ladder.names_rail(line, rail):
            return "deep", rail
    return "fast", rail_of(line)


def age_hours(moment: Any, now: datetime) -> float | None:
    """Hours between a recorded moment and `now`, or None when the moment cannot be read (an ABSENT, never a zero)."""
    text = str(moment or "").strip()
    if not text:
        return None
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return (now - stamp).total_seconds() / 3600.0


def covering_age(tier: str, scans: list[dict], now: datetime, fingerprint: str) -> float | None:
    """The age of the NEWEST scan that COVERS this tier of THIS ladder, or None when nothing covers it (PURE).

    Coverage is asked before age, and both are asked of the RECORD rather than of any file's mtime: a scan of a
    different ladder, or one that never finished, covers nothing however recent it is.
    """
    best: float | None = None
    for row in scans:
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "") != "finished":
            continue
        if str(row.get("line_set_fingerprint") or "") != fingerprint:
            continue
        if tier == "deep" and str(row.get("tier") or "all") != "all":
            continue
        age = age_hours(row.get("measured_at"), now)
        if age is None:
            continue
        if best is None or age < best:
            best = age
    return best


def currency_rows(lines: list[str], deep: dict[str, float], always: dict[str, str], scans: list[dict],
                  now: datetime, budget_hours: float, fingerprint: str) -> list[dict]:
    """PURE: one row per RAIL - {rail, tier, age_hours, verdict} - never one per line.

    A rail may be named by two lines (a `--selftest` arm and a live arm). Both arms are run by the SAME scan, so
    the two lines share one coverage fact and reporting them twice would double a rail in a count a reader uses to
    judge the tree. The dedupe is by (rail, tier) and keeps the FIRST line, which is the ladder's own order.
    """
    per_line: list[dict] = []
    for line in lines:
        tier, rail = tier_of(line, deep, always)
        age = covering_age(tier, scans, now, fingerprint)
        if age is None:
            verdict = UNMEASURED
        elif age > budget_hours:
            verdict = STALE
        else:
            verdict = CURRENT
        per_line.append({"line": line, "rail": rail, "tier": tier, "age_hours": age, "verdict": verdict})
    first: dict[tuple[str, str], dict] = {}
    for row in per_line:
        first.setdefault((row["rail"], row["tier"]), row)
    return sorted(first.values(), key=lambda r: (r["verdict"] != CURRENT, -(r["age_hours"] or 0.0), r["rail"]))


def scan_journal(path: Path) -> tuple[list[dict], str]:
    """Every recorded scan row, or ([], reason): absent and unreadable are NAMED states, never an empty ledger."""
    if not path.is_file():
        return [], "no scan journal is recorded at " + str(path.relative_to(ROOT))
    rows: list[dict] = []
    try:
        for position, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not raw.strip():
                continue
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                return [], "line " + str(position) + " of " + str(path.relative_to(ROOT)) + " is not an object"
            rows.append(parsed)
    except (OSError, ValueError) as err:
        return [], "the scan journal " + str(path.relative_to(ROOT)) + " cannot be read (" + str(err) + ")"
    return rows, ""


def reading(now: datetime) -> tuple[int, list[str]]:
    """The live reading: (exit code, lines). Every refusal names the rail, its tier and its age (BUG-1570's rule)."""
    doc = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    block = ladder.receipt_declaration()
    recipe = str(block["recipe"])
    budget = float(block["max_age_hours"])
    journal = block.get("journal")
    if journal in (None, ""):
        return EXIT_OWED, ["rail currency: UNKNOWN - config/rail_registry.yaml#ladder_receipt declares no journal, "
                           "so no scan has a tracked home and nothing can be aged (T-447/BUG-1508)"]
    lines = ladder.body(recipe)
    deep, always = ladder.tier_doc(doc)
    fingerprint = fingerprint_of(recipe, lines)
    scans, why = scan_journal(ROOT / str(journal))
    if why:
        return EXIT_OWED, ["rail currency: UNKNOWN - " + why + " - a ladder whose scans are not recorded cannot "
                           "say which of its " + str(len(lines)) + " declaring line(s) has been measured, and "
                           "silence is not assent (T-447)"]
    rows = currency_rows(lines, deep, always, scans, now, budget, fingerprint)
    counts: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = counts.setdefault(row["tier"], {CURRENT: 0, STALE: 0, UNMEASURED: 0})
        bucket[row["verdict"]] += 1
    stale = [r for r in rows if r["verdict"] != CURRENT]
    finished = [r for r in scans if str(r.get("state") or "") == "finished"]
    known = [r for r in finished if str(r.get("line_set_fingerprint") or "") == fingerprint]
    newest_any = max(((age_hours(r.get("measured_at"), now) or 0.0, r) for r in finished), default=None)
    newest = max(((age_hours(r.get("measured_at"), now) or 0.0) for r in known), default=None)
    out: list[str] = ["rail currency: " + str(len(rows)) + " rail(s) over " + str(len(lines)) + " declaring line(s), "
                      + "budget " + f"{budget:.0f}" + "h, journal " + str(journal)
                      + ("; newest scan of THIS ladder " + f"{newest:.1f}" + "h ago" if newest is not None
                         else "; NO scan of this ladder is recorded")]
    #: A LADDER THAT MOVED IS OWED, NOT FAULTED. A governed edit to the justfile changes the line set, and the
    #: previous scan's coverage then belongs to a ladder that no longer exists - so every rail reads UNMEASURED
    #: through no rail's fault. Reporting that as FATAL would paint the ladder red after every legitimate edit and
    #: the line would be muted within a week (the noise that kills a rail); reporting it as GREEN would be the
    #: defect this file exists to end. It is the third answer the ladder already speaks: UNKNOWN, loud, owner-owed.
    if not known:
        detail = ("newest recorded scan of ANY ladder: " + f"{newest_any[0]:.1f}" + "h ago, "
                  + str(newest_any[1].get("line_count")) + " line(s), tier " + str(newest_any[1].get("tier"))
                  if newest_any else "no scan of any ladder is recorded")
        return EXIT_OWED, out + ["rail currency: UNKNOWN - no recorded scan covers THESE " + str(len(lines))
                                 + " declaring line(s) (fingerprint " + fingerprint + "), so every rail on this "
                                 "ladder is UNMEASURED however recently the ladder changed; " + detail
                                 + " - run `just health-full`; the cost is owed, never green (T-447)"]
    for tier in ("always", "deep", "fast"):
        if tier in counts:
            bucket = counts[tier]
            out.append("  " + tier + ": " + str(bucket[CURRENT]) + " current, " + str(bucket[STALE]) + " stale, "
                       + str(bucket[UNMEASURED]) + " unmeasured")
    if not stale:
        return EXIT_CLEAN, out + ["  ok every declared rail is covered by a receipt inside the budget"]
    for row in stale[:NAMED]:
        age = "never" if row["age_hours"] is None else f"{row['age_hours']:.1f}h"
        out.append("  " + row["verdict"].upper() + "  " + row["tier"] + "  " + row["rail"] + "  last " + age
                   + "  <- " + row["line"].strip()[:110])
    if len(stale) > NAMED:
        out.append("  ... and " + str(len(stale) - NAMED) + " more")
    return EXIT_FATAL, out + ["FAIL rail currency: " + str(len(stale)) + " of " + str(len(rows)) + " rail(s) have no "
                              "covering receipt inside the " + f"{budget:.0f}" + "h budget - a rail that has not run "
                              "is UNKNOWN, never green; run `just health-full` (T-447)"]


def selftest() -> int:
    """Known-answer controls, BOTH directions: a currency reader that cannot say 'current' is as useless as one
    that always does (BUG-492)."""
    now = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    deep = {"scripts/slow.py": 300.0}
    always = {"scripts/pinned.py": "the boundary would be a licence without it"}
    lines = ["python3 scripts/fast.py || exit 1", "python3 scripts/slow.py", "python3 scripts/pinned.py",
             "python3 scripts/fast.py --selftest"]
    print_new = hashlib.sha256(b"ladder").hexdigest()[:16]
    results: list[bool] = []

    def scan(tier: str, hours: float, *, state: str = "finished", mark: str | None = None) -> dict:
        moment = (now.timestamp() - hours * 3600.0)
        return {"tier": tier, "state": state, "line_set_fingerprint": mark or print_new,
                "measured_at": datetime.fromtimestamp(moment, tz=UTC).isoformat(timespec="seconds"),
                "worst_rc": 0, "fault_count": 0}

    def check(label: str, ok: bool, got: object) -> None:
        results.append(bool(ok))
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    full = [scan("all", 1.0)]
    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, full, now, 72.0, print_new)}
    check("a whole-set scan inside the budget makes a DEEP rail CURRENT",
          rows["scripts/slow.py"]["verdict"] == CURRENT, rows["scripts/slow.py"]["verdict"])
    check("...and the fast rails with it", all(rows[r]["verdict"] == CURRENT
                                               for r in ("scripts/fast.py", "scripts/pinned.py")),
          {k: v["verdict"] for k, v in rows.items()})

    fast_only = [scan("fast", 1.0)]
    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, fast_only, now, 72.0, print_new)}
    check("a FAST scan NEVER covers a deep rail, however recent",
          rows["scripts/slow.py"]["verdict"] == UNMEASURED, rows["scripts/slow.py"]["verdict"])
    check("a fast scan DOES cover the fast rails it ran", rows["scripts/fast.py"]["verdict"] == CURRENT,
          rows["scripts/fast.py"]["verdict"])
    check("an ALWAYS rail is covered by a fast scan - that is why it is on the list",
          rows["scripts/pinned.py"]["verdict"] == CURRENT, rows["scripts/pinned.py"]["verdict"])

    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, [scan("all", 74.0)], now, 72.0, print_new)}
    check("a whole-set scan PAST the budget reads STALE, not current", rows["scripts/slow.py"]["verdict"] == STALE,
          rows["scripts/slow.py"]["verdict"])

    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, [scan("all", 1.0, mark="0" * 16)],
                                                now, 72.0, print_new)}
    check("a scan of a DIFFERENT ladder covers nothing, however recent (D-2660)",
          all(r["verdict"] == UNMEASURED for r in rows.values()), {k: v["verdict"] for k, v in rows.items()})

    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, [scan("all", 1.0, state="running")],
                                                now, 72.0, print_new)}
    check("a scan that never FINISHED covers nothing (BUG-1010)",
          all(r["verdict"] == UNMEASURED for r in rows.values()), {k: v["verdict"] for k, v in rows.items()})

    rows = {r["rail"]: r for r in currency_rows(lines, deep, always, [scan("all", 1.0), scan("all", 50.0)],
                                                now, 72.0, print_new)}
    check("a rail named by TWO lines is reported ONCE, so a count of the tree is not doubled",
          len(currency_rows(lines, deep, always, [scan("all", 1.0)], now, 72.0, print_new)) == 3,
          len(currency_rows(lines, deep, always, [scan("all", 1.0)], now, 72.0, print_new)))
    check("...and the age it reports is the NEWEST covering scan, which is the one that last ran it",
          rows["scripts/fast.py"]["age_hours"] == 1.0, rows["scripts/fast.py"]["age_hours"])

    rows = currency_rows(lines, deep, always, [], now, 72.0, print_new)
    check("with NO scan at all every rail reads UNMEASURED - silence is not assent",
          all(r["verdict"] == UNMEASURED for r in rows), [r["verdict"] for r in rows])

    absent_rows, why = scan_journal(ROOT / "no-such-journal.jsonl")
    check("an ABSENT journal is a NAMED state, not an empty ledger",
          absent_rows == [] and "no scan journal" in why, why)
    check("an unreadable moment is None, never a zero that would age as fresh",
          age_hours("not-a-moment", now) is None and age_hours("", now) is None and age_hours(None, now) is None,
          [age_hours("not-a-moment", now), age_hours("", now), age_hours(None, now)])
    print("  controls " + str(sum(1 for r in results if r)) + "/" + str(len(results)) + " held")
    return EXIT_CLEAN if all(results) else EXIT_FATAL


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        return selftest()
    rc, lines = reading(datetime.now(UTC))
    for line in lines:
        print(line)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
