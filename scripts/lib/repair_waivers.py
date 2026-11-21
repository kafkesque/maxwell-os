"""repair_waivers.py — the FIX | WAIVED join as a pure guard (D-3613 clause 2; owner word 2026-11-21).

WHY THE JOIN LIVES HERE AND NOT IN buglog.md. The register has no word for "decided not to fix", so a waiver
either lives somewhere joinable or it does not exist. It lives in `config/repair_waivers.yaml` and this module
joins it to the parsed register by bug id. `governance/buglog.md` is 5.5 MB, append-only under D824, and is the
register's only durable evidence: rewriting it in bulk to carry a status that changes weekly is the largest
unrecoverable risk in the governance layer, and the owner's instruction was explicit — adopt the MECHANISM,
reject the SCHEMA.

WHAT A WAIVER MAY AND MAY NOT DO (each bound is checked, and each check has a control below):
  · it may only waive a bug the register actually carries      — an id that resolves to nothing waives nothing
  · it may only waive the SCOPE it names                        — a waiver is a surface, never an existence
  · it may not waive a CLOSED bug                               — a permission that outlived its subject (BUG-542)
  · it may not exist without an owner word                      — nobody waives on the owner's behalf
  · it may not exist without an EXPIRY, and it stops waiving on that date — the bug reports MUST_FIX again
The default direction is unchanged: an unwritten waiver is MUST_FIX. So the only thing that can shrink the open
list is a dated, scoped, owner-signed act — which is the difference between a decision and a forgotten bug.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
WAIVERS_PATH = ROOT / "config" / "repair_waivers.yaml"
REQUIRED_FIELDS: tuple[str, ...] = ("bug_id", "scope", "reason", "owner_word", "expires")


def load(path: Path | None = None) -> dict:
    """The waiver declaration, or an EMPTY declaration when the file is absent.

    ABSENT IS NOT MALFORMED (D-2957): a repository that has never opened a waiver carries none, and that is a
    reading. A file that exists and cannot be parsed is a hard failure — silently reading it as empty would
    turn an expired permission into a permanent one.
    """
    p = path or WAIVERS_PATH
    if not p.exists():
        return {"waivers": [], "absent": True}
    doc = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(doc, dict):
        raise ValueError(f"{p} must hold a mapping, not {type(doc).__name__}")
    return doc


def _as_date(value: object) -> date | None:
    """Parse a declared expiry. Absent or unparsable is None — and None never waives anything."""
    if value is None:
        return None
    try:
        if isinstance(value, date):
            return value
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def join(bugs: dict, doc: dict, today: date | None = None) -> tuple[list[dict], list[str], list[dict]]:
    """Join the waiver declaration to the parsed register.

    Returns `(waived, faults, expired)`:
      waived  — one row per bug that is ACTUALLY waived today (open in the register, valid unexpired waiver)
      faults  — declarations that are invalid and therefore waive NOTHING (never silently ignored)
      expired — declarations that were valid and have run out, reported so the owner sees the debt return
    """
    today = today or date.today()
    faults: list[str] = []
    waived: list[dict] = []
    expired: list[dict] = []
    entries = doc.get("waivers") or []
    if not isinstance(entries, list):
        return [], [f"`waivers:` must be a list of mappings, not {type(entries).__name__}"], []
    seen: set[str] = set()
    for i, entry in enumerate(entries, 1):
        where = f"waivers[{i}]"
        if not isinstance(entry, dict):
            faults.append(f"{where}: not a mapping")
            continue
        missing = [f for f in REQUIRED_FIELDS if str(entry.get(f) or "").strip() == ""]
        if missing:
            faults.append(f"{where}: missing {missing} — a waiver without a scope, a reason, an owner word and an expiry is a silence")
            continue
        bug_id = str(entry["bug_id"]).strip()
        where = f"{where} ({bug_id})"
        if bug_id in seen:
            faults.append(f"{where}: declared TWICE — one bug, one waiver")
            continue
        seen.add(bug_id)
        rec = bugs.get(bug_id)
        if rec is None:
            faults.append(f"{where}: names no bug in governance/buglog.md — a waiver of nothing waives nothing")
            continue
        status = str(rec.get("status") or "")
        expires = _as_date(entry.get("expires"))
        if expires is None:
            faults.append(f"{where}: `expires: {entry.get('expires')!r}` is not a date — an expiry that cannot be read never expires")
            continue
        row = {
            "bug_id": bug_id,
            "title": rec.get("title") or rec.get("last_title") or "",
            "scope": str(entry["scope"]).strip(),
            "reason": str(entry["reason"]).strip(),
            "owner_word": str(entry["owner_word"]).strip(),
            "expires": expires.isoformat(),
        }
        if expires < today:
            expired.append({**row, "register_status": status})
            continue
        if status != "open":
            faults.append(
                f"{where}: the register says {status!r}, so the waiver has OUTLIVED its subject — a permission "
                "for a bug that is no longer open is the BUG-542 class; delete the entry"
            )
            continue
        waived.append(row)
    return waived, faults, expired


def split_populations(open_ids: list[str], waived: list[dict]) -> tuple[list[str], list[str]]:
    """`(must_fix, waived_ids)` — two NAMED populations, never a subtraction from the register's own count."""
    waived_ids = {w["bug_id"] for w in waived}
    return [b for b in open_ids if b not in waived_ids], sorted(waived_ids)


# ── controls: both directions, including the shape that would let a permanent silence pass as a decision ────
def selftest() -> int:
    bugs = {
        "BUG-1": {"status": "open", "title": "open one"},
        "BUG-2": {"status": "closed", "title": "closed one"},
        "BUG-3": {"status": "open", "title": "open three"},
    }
    today = date(2026, 11, 21)
    ok_entry = {
        "bug_id": "BUG-1",
        "scope": "S4 pre-pass only",
        "reason": "below the ship bar; repair costs a full re-run",
        "owner_word": '"waive it" — 2026-11-21',
        "expires": "2027-01-31",
    }
    controls: list[tuple[str, bool, str]] = []

    waived, faults, expired = join(bugs, {"waivers": [ok_entry]}, today)
    must, wids = split_populations(["BUG-1", "BUG-3"], waived)
    controls.append((
        "a valid scoped waiver moves ONE bug out of MUST_FIX and keeps the rest",
        not faults and [w["bug_id"] for w in waived] == ["BUG-1"] and must == ["BUG-3"] and wids == ["BUG-1"],
        f"{faults} {must} {wids}",
    ))

    _, faults, expired = join(bugs, {"waivers": [{**ok_entry, "expires": "2026-11-20"}]}, today)
    controls.append((
        "an EXPIRED waiver stops waiving and is reported (the bug returns to MUST_FIX)",
        not faults and [e["bug_id"] for e in expired] == ["BUG-1"],
        f"{faults} {expired}",
    ))

    _, faults, _ = join(bugs, {"waivers": [{k: v for k, v in ok_entry.items() if k != "expires"}]}, today)
    controls.append(("no expiry -> refused (an unexpiring waiver is a permanent silence)", bool(faults), str(faults)))

    _, faults, _ = join(bugs, {"waivers": [{**ok_entry, "bug_id": "BUG-9999"}]}, today)
    controls.append(("an id that resolves to nothing is refused", any("names no bug" in f for f in faults), str(faults)))

    _, faults, _ = join(bugs, {"waivers": [{**ok_entry, "bug_id": "BUG-2"}]}, today)
    controls.append((
        "waiving a CLOSED bug is refused (a permission that outlived its subject)",
        any("OUTLIVED" in f for f in faults),
        str(faults),
    ))

    _, faults, _ = join(bugs, {"waivers": [{**ok_entry, "scope": "  "}]}, today)
    controls.append(("an empty scope is refused (a waiver is a surface, never an existence)", bool(faults), str(faults)))

    waived, faults, expired = join(bugs, {"waivers": []}, today)
    must, wids = split_populations(["BUG-1", "BUG-3"], waived)
    controls.append((
        "an EMPTY waiver list waives nothing — the default direction is unchanged",
        not faults and not expired and must == ["BUG-1", "BUG-3"] and not wids,
        f"{faults} {must}",
    ))

    ok = 0
    for label, passed, detail in controls:
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
        if not passed:
            print(f"      join said: {detail}")
        ok += 1 if passed else 0
    print(f"{ok}/{len(controls)} repair-waiver controls")
    return 0 if ok == len(controls) else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
