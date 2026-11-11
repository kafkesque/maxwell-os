#!/usr/bin/env python3
"""apply_reclaim.py — THE ACT BETWEEN THE READING AND THE DOOR (BUG-1402, D-3406/D-3444).

WHY THIS FILE EXISTS, AND WHY IT IS THE THIRD INSTRUMENT. Since D-3406 the tree has had a RECOMMENDER
(`scripts/reclaim_audit.py`, read-only by construction) and a DOOR (`pipeline/safe_delete.py`, the only
sanctioned deletion path), and NOTHING BETWEEN THEM. MEASURED 2026-11-11: the recommender wrote a receipt
naming 549 rotatable pre-images and a human who acted on it would have had to retype 549 paths into the door,
one command at a time - i.e. the only executable route from a reading to an act ran through a hand. Every
property the audit had just bought (a measured licence, a receipt, a keep-rule, a byte test) would be re-derived
by the typist, and a mistyped path is exactly what a deletion guard exists to prevent.

WHAT IT PROVES BEFORE IT ACTS, per row, and refusal is BY NAME:
  1. THE ROW IS IN THE RECEIPT. The unit of selection is a row of the audit's own receipt, so an act cannot be
     invented: there is no path argument, and no glob. `--only` narrows the receipt, it never widens it.
  2. THE RECEIPT IS FROM TODAY. A receipt is a reading of a moment: bytes move, files get cited, a keep-rule
     changes. Acting on yesterday's classification is acting on a description of a disk that no longer exists,
     and a re-take costs ~22 s - so an hourglass is cheaper than a stale act. (D-3407: the population is
     measured at execution time, never carried.)
  3. THE ROW STILL DESCRIBES THE ENTRY: it exists, it is a file, and its size is the size the audit recorded.
     A grown or shrunk entry is a DIFFERENT byte-set and re-enters as a question, never as a licence.
  4. THE LICENCE IS PRESENT AND VERIFIED BY THE DOOR, not by this file: `git_blob` from the receipt goes to
     `safe_delete._prove_git_holds`, which demands the four facts (a file, the blob IS these bytes, present,
     reachable). This module deliberately does NOT re-implement them - a second home for the class's premise is
     how the two homes come to disagree (D-2646).

WHAT IT REFUSES TO TOUCH, and the refusal is a declared boundary rather than an omission:
  * `sole_copy` — the ONE class that is a decision. Its word was granted for the RULE "keep the 3 newest
    distinct states plus every CITED name" (D-2989) and it stays UNSPENT here, because a sole copy has no vault
    of its own: copying it into `backup/deletions/` moves the bytes and reclaims nothing (the same BUG-1402
    net-zero, one class over). Spending that word needs a vault that rotates, not an executor.
  * `cited` — evidence is retired by a superseding RECEIPT, never by a size argument (D-3013).

Usage:
    python3 scripts/apply_reclaim.py                  # dry run: what it would rotate, and the proof for each row
    python3 scripts/apply_reclaim.py --apply          # rotate (git-licensed: no vault copy)
    python3 scripts/apply_reclaim.py --receipt <path> # a specific audit receipt (default: the newest)
    python3 scripts/apply_reclaim.py --only <substr>  # narrow to entries whose home/name contains <substr>
    python3 scripts/apply_reclaim.py --selftest       # known answers over SYNTHETIC rows, no deletion

EXIT: 0 every row acted or provably would be | 2 at least one row REFUSED by name (a reading is owed) |
1 a fault (no receipt, an unreadable receipt, a receipt that is not today's, an undeclared config).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipeline"))

import reclaim_audit  # noqa: E402  (the ONE home of the route classifier and the keep-rule)
import safe_delete  # noqa: E402  (the ONE door, and the ONE proof of a git licence)

RECEIPT_DIR = ROOT / "governance" / "evidence"

#: The routes this file may act on. Anything else is REFUSED BY NAME with the reason, never silently skipped:
#: a fixed vocabulary is what makes "it did nothing" readable (BUG-457's shape).
ACTABLE = ("git_duplex", "regenerable")
UNTOUCHABLE = {
    "sole_copy": "the only class that is a DECISION - its word is granted for a keep-RULE, and a sole copy has "
                 "no vault of its own, so deleting it here would reclaim nothing (BUG-1402, one class over)",
    "cited": "evidence is retired by a superseding receipt, never by a size argument (D-3013)",
}


def newest_receipt(directory: Path = RECEIPT_DIR) -> Path | None:
    """The newest `reclaim_audit_<date>.json`, by the DATE IN ITS NAME (never by mtime, which any copy resets)."""
    found = sorted(directory.glob("reclaim_audit_*.json"))
    return found[-1] if found else None


def load_receipt(path: Path) -> dict[str, Any]:
    """Read and validate the audit receipt. FAIL CLOSED: an unusable reading is exit 1, never an empty plan."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"FATAL: cannot read the audit receipt {path} ({exc}) - nothing was done") from exc
    for key in ("authority", "measured", "rows"):
        if key not in doc:
            raise SystemExit(f"FATAL: {path} declares no '{key}' - it is not an audit receipt")
    if not isinstance(doc["rows"], list):
        raise SystemExit(f"FATAL: {path} rows is not a list - it is not an audit receipt")
    return doc


def fresh_enough(doc: dict[str, Any], today: str | None = None) -> tuple[bool, str]:
    """A receipt is a reading of a MOMENT: an act may only execute the one taken today (see the module note)."""
    today = today or date.today().isoformat()
    measured = str(doc.get("measured") or "")
    if measured != today:
        return False, (f"the receipt was measured on {measured or 'an unstated date'}, not {today} - the disk it "
                       "describes may have moved; re-take it (python3 scripts/reclaim_audit.py --receipt)")
    return True, f"measured {measured}"


def select(rows: list[dict[str, Any]], keep: dict[str, Any], route: str, only: str = "") -> list[dict[str, Any]]:
    """The rows this file may act on: the receipt's own rows, narrowed - never widened.

    `rotation_targets` is CALLED, not re-implemented: the keep-rule the owner read in the proposal is the rule
    that executes. Regenerable entries have no keep-rule (their content is a pure function of a command).
    """
    narrowed = [r for r in rows if only in f"{r.get('home', '')}/{r.get('name', '')}"] if only else list(rows)
    if route == "git_duplex":
        return reclaim_audit.rotation_targets(narrowed, keep)
    if route == "regenerable":
        return [r for r in narrowed if r.get("route") == "regenerable"]
    if route in UNTOUCHABLE:
        raise SystemExit(f"REFUSED: {route} is not actable here: {UNTOUCHABLE[route]}")
    raise SystemExit(f"FATAL: '{route}' is not a declared route (actable: {', '.join(ACTABLE)})")


def _shown(path: Path, root: Path) -> str:
    """The path as a reader should see it: repo-relative when it is inside the root, absolute when it is not.

    NOT `relative_to` BARE (measured 2026-11-11, in this file's own first selftest): it RAISES when the entry
    sits outside the root, and a raise inside a batch driver would abort the act on a row that is merely
    mislocated - i.e. the one case where a NAME is the whole message. A receipt row outside its root is still
    refused (the git proof refuses it), but it is refused with a sentence.
    """
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def row_path(row: dict[str, Any], root: Path = ROOT) -> Path:
    """The entry a receipt row names, resolved against the repo root (the audit's own coordinate system).

    `root` exists so a control can name a FIXTURE coordinate system without reaching into this module's globals:
    a selftest that rewrites a global to point somewhere else is a test that changes the thing it measures.
    """
    return Path(root) / str(row.get("home") or "") / str(row.get("name") or "")


def prove(row: dict[str, Any], root: Path = ROOT) -> tuple[bool, str]:
    """Rows 3 and 4 of the module note: the entry still exists as recorded, and the DOOR verifies the licence.

    The licence is verified by `safe_delete._prove_git_holds` - CALLED, never restated: the four facts (a file,
    the blob IS these bytes, present, reachable) have one home, and this file is not it.
    """
    path = row_path(row, root)
    if not path.exists():
        return False, f"{_shown(path, Path(root))}: the receipt names an entry that is gone (stale reading)"
    if not path.is_file():
        return False, f"{_shown(path, Path(root))}: not a file - one blob names one byte-set"
    recorded = row.get("bytes")
    try:
        live = path.stat().st_size
    except OSError as exc:
        return False, f"{_shown(path, Path(root))}: cannot stat ({exc})"
    if recorded is not None and int(recorded) != live:
        return False, (f"{_shown(path, Path(root))}: {live} B on disk vs {recorded} B in the receipt - a different "
                       "byte-set, so it re-enters as a question rather than as a licence")
    blob = str(row.get("git_blob") or "")
    if not blob:
        return False, (f"{_shown(path, Path(root))}: the receipt carries no git_blob - a receipt minted before the "
                       "licence travelled cannot license an act (BUG-1402)")
    proven, detail = safe_delete._prove_git_holds(path, blob, repo=Path(root))
    if not proven:
        return False, f"{_shown(path, Path(root))}: {detail}"
    return True, detail


def run(rows: list[dict[str, Any]], apply: bool, receipt: Path) -> tuple[list[dict[str, Any]], int]:
    """Prove every row, then act. ONE record per row, whether it acted, would act, or refused by name."""
    records: list[dict[str, Any]] = []
    refused = 0
    for row in rows:
        ok, detail = prove(row)
        record = {
            "path": str(row_path(row).relative_to(ROOT)),
            "bytes": row.get("bytes"),
            "route": row.get("route"),
            "class": row.get("class"),
            "git_blob": row.get("git_blob"),
            "state": "would_rotate" if ok else "refused",
            "detail": detail,
        }
        if ok and apply:
            reason = (f"D-3406/D-3444 git-licensed rotation: the audit receipt {receipt.name} licensed these "
                      f"bytes and git holds blob {str(row.get('git_blob'))[:16]}...")
            try:
                safe_delete.backup_then_delete(
                    row_path(row), reason=reason, maxwell_confirmed=reason, git_proof=str(row.get("git_blob"))
                )
                record["state"] = "rotated"
            except SystemExit as exc:  # the door refuses by exiting: record the refusal, never swallow it
                code = exc.code if isinstance(exc.code, int) else 1
                record["state"] = "rotated" if code == 0 else "refused"
                record["detail"] = f"the door exited {code}: {exc.code if isinstance(exc.code, str) else ''}".strip()
        if record["state"] == "refused":
            refused += 1
        records.append(record)
    return records, refused


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Execute the audit's rotation proposal (git-licensed, receipted).")
    ap.add_argument("--apply", action="store_true", help="act; without it every row is proved and reported only")
    ap.add_argument("--receipt", help="path to a reclaim_audit_<date>.json (default: the newest)")
    ap.add_argument("--route", default="git_duplex",
                    help=f"which route to execute (actable: {', '.join(ACTABLE)}); any other is refused by name")
    ap.add_argument("--only", default="", help="narrow to entries whose home/name contains this substring")
    ap.add_argument("--selftest", action="store_true", help="known answers over synthetic rows, no deletion")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    receipt = Path(args.receipt) if args.receipt else newest_receipt()
    if receipt is None:
        raise SystemExit("FATAL: no audit receipt on file - run `python3 scripts/reclaim_audit.py --receipt` first")
    doc = load_receipt(receipt)
    fresh, why = fresh_enough(doc)
    if not fresh:
        raise SystemExit(f"REFUSED: {receipt.name}: {why} - nothing was done")
    cfg = reclaim_audit._load_cfg()
    rows = select(doc["rows"], cfg["keep"], args.route, args.only)
    if not rows:
        print(f"nothing to do: {receipt.name} holds no surplus {args.route} entr(y/ies) under --only {args.only!r}")
        return 0
    total = sum(int(r.get("bytes") or 0) for r in rows)
    print(f"apply-reclaim: {receipt.name} ({why}), route {args.route}, {len(rows)} entr(ies), "
          f"{total / 2**30:.2f} GiB" + ("" if args.apply else "  [DRY RUN]"))

    records, refused = run(rows, args.apply, receipt)
    acted = [r for r in records if r["state"] == "rotated"]
    freed = sum(int(r.get("bytes") or 0) for r in acted)
    for r in records:
        print(f"  {r['state']:<12} {r['path']}")
        if r["state"] == "refused":
            print(f"     !! {r['detail']}")
    print(f"  {'ROTATED' if args.apply else 'WOULD ROTATE'}: {len(acted) if args.apply else len(records) - refused}"
          f" of {len(records)}" + (f", {freed / 2**30:.2f} GiB freed" if args.apply else ""))
    if refused:
        print(f"  REFUSED BY NAME: {refused} - each carries its reason above; nothing else was touched")

    from lib.write_guard import OWNED_ANY, write_document  # noqa: E402,I001 - scripts/ is sys.path[0]

    out = RECEIPT_DIR / f"reclaim_applied_{date.today():%Y%m%d}.json"
    payload = {
        "schema_version": "1",
        "authority": "D-3406",
        "licence": "D-3444",
        "measured": date.today().isoformat(),
        "source_receipt": receipt.name,
        "route": args.route,
        "applied": bool(args.apply),
        "rows": records,
    }
    rep = write_document(
        out, json.dumps(payload, indent=1) + "\n", writer="scripts/apply_reclaim.py", owned_keys={OWNED_ANY}
    )
    print(f"  receipt: {out.relative_to(ROOT)} ({rep.mode})")
    return 2 if refused else 0


def selftest() -> int:
    """Known answers over SYNTHETIC rows and a FIXTURE repository: no deletion, no live object store (D-2676)."""
    import subprocess
    import tempfile

    fails = 0
    checks = 0

    def check(label: str, cond: bool, detail: str = "") -> None:
        nonlocal fails, checks
        checks += 1
        if not cond:
            fails += 1
            print(f"  !! FAIL {label}{(' - ' + detail) if detail else ''}")

    keep = {"git_duplex": {"keep_newest_per_name": 2}}
    rows = [
        {"home": "backups", "name": f"decisions.PRE_2026010{i}T000000.yaml", "class": "pre_image",
         "bytes": 10, "mtime": "2026-01-01", "route": "git_duplex", "git_blob": "sha"}
        for i in range(1, 6)
    ] + [
        {"home": "temp", "name": "__pycache__", "class": "bytecode", "bytes": 1, "mtime": "2026-01-01",
         "route": "regenerable", "git_blob": None},
        {"home": "backups", "name": "maxwell.db.bak_20260101", "class": "db_snapshot", "bytes": 5,
         "mtime": "2026-01-01", "route": "sole_copy", "git_blob": None},
        {"home": "backups", "name": "cited.PRE_20260101T000000.yaml", "class": "pre_image", "bytes": 5,
         "mtime": "2026-01-01", "route": "cited", "git_blob": None},
    ]

    # 1. the keep-rule is DELEGATED, not restated: the executor's selection must equal the recommender's.
    ours = select(rows, keep, "git_duplex")
    theirs = reclaim_audit.rotation_targets(rows, keep)
    check("the keep-rule executes the RECOMMENDER's own computation (one home, no restatement)",
          ours == theirs and len(ours) == 3, f"ours={len(ours)} theirs={len(theirs)}")

    # 2. a path ABSENT from the receipt is not selectable - the unit is a row, and --only narrows only.
    check("a path the receipt does not name selects NOTHING (an act cannot be invented)",
          select(rows, keep, "git_duplex", only="not-in-this-receipt") == [])

    # 3/4. the two classes this file may never touch are refused BY NAME, not skipped in silence.
    for route, why in UNTOUCHABLE.items():
        try:
            select(rows, keep, route)
        except SystemExit as exc:
            check(f"route '{route}' is refused by name with its reason", route in str(exc) or why[:20] in str(exc),
                  str(exc)[:120])
        else:
            check(f"route '{route}' is refused by name with its reason", False, "select() accepted it")

    # 5. freshness: yesterday's reading is refused, today's is accepted.
    stale_ok, stale_why = fresh_enough({"measured": "2020-01-01"}, today="2026-11-11")
    check("a receipt measured before today is refused (a reading is of a moment)", stale_ok is False, stale_why)
    check("today's receipt passes the freshness gate", fresh_enough({"measured": "2026-11-11"},
                                                                   today="2026-11-11")[0] is True)
    check("an UNDATED receipt is refused rather than assumed fresh",
          fresh_enough({}, today="2026-11-11")[0] is False)

    # 6. row 3: a receipt whose size no longer matches the entry re-opens the question.
    with tempfile.TemporaryDirectory() as td:
        repo = Path(td) / "repo"
        (repo / "backups").mkdir(parents=True)
        entry = repo / "backups" / "decisions.PRE_20260101T000000.yaml"
        entry.write_text("ten bytes!", encoding="utf-8")
        ok, detail = prove({"home": "backups", "name": entry.name, "bytes": 10, "git_blob": "a" * 40}, root=repo)
        check("a licence the receipt NAMES but the bytes do not match is refused by the DOOR, "
              "never trusted from the file",
              ok is False and "not aaaaaaaa" in detail, detail[:140])
        ok, detail = prove({"home": "backups", "name": entry.name, "bytes": 99, "git_blob": "a" * 40}, root=repo)
        check("a size that no longer matches is REFUSED - a different byte-set is a question", ok is False
              and "different byte-set" in detail, detail[:120])
        ok, detail = prove({"home": "backups", "name": "gone.yaml", "bytes": 1, "git_blob": "a" * 40}, root=repo)
        check("an entry the receipt names but the disk does not hold is REFUSED", ok is False
              and "gone" in detail, detail[:120])

        # 7. row 4, BOTH DIRECTIONS, on a FIXTURE repository: the licence lives in the door.
        git = ["git", "-c", "user.email=st@example.invalid", "-c", "user.name=st"]
        subprocess.run([*git, "init", "-q"], cwd=repo, capture_output=True, check=False)
        subprocess.run([*git, "add", "-A"], cwd=repo, capture_output=True, check=False)
        subprocess.run([*git, "commit", "-qm", "fixture"], cwd=repo, capture_output=True, check=False)
        #: the fixture's own repo-relative path, because a hash asked for a name the repo does not hold answers
        #: NOTHING - and an empty blob would then read as "the receipt carries no licence", testing control 8
        #: by accident instead of control 7 on purpose.
        blob = subprocess.run(["git", "hash-object", f"backups/{entry.name}"], cwd=repo, capture_output=True,
                              text=True, check=False).stdout.strip()
        check("the fixture repository resolved a blob", len(blob) == 40, blob[:60])
        ok, detail = prove({"home": "backups", "name": entry.name, "bytes": 10, "git_blob": blob}, root=repo)
        check("a receipt row whose bytes git holds AND reaches is PROVEN", ok is True, detail[:120])
        ok, detail = prove({"home": "backups", "name": entry.name, "bytes": 10, "git_blob": "b" * 40}, root=repo)
        check("a wrong blob in the receipt is REFUSED by the door, not trusted from the file", ok is False,
              detail[:120])
    print(f"apply-reclaim --selftest: {checks - fails}/{checks} known answers")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
