#!/usr/bin/env python3
"""apply_library_move.py — THE ARRANGEMENT'S ACT (D-3450, owner word 2026-11-12).

WHY THIS EXISTS. `config/ingest_identity_gate.yaml#source_library.placement` declares WHERE each root's files
belong (the kind axis for `books`, the DOMAIN axis for `journals:notes`) and who may move them ("the owner, by
hand or in Finder - NO engine moves a file because of its name"). A file that is in the wrong place is therefore
never corrected by the pipeline: it is corrected by the OWNER, and an owner act over 24 files needs the same
things every other act in this tree needs - a list you can read first, a digest per row, ONE receipt naming both
paths, and a reversal that does not depend on memory.

THIS IS NOT THE RENAME LANE AND MUST NOT BECOME IT. `scripts/apply_source_rename.py` DERIVES the name it lands on
from a declared metadata source; this act DERIVES NOTHING - every target arrives from a plan that the owner's own
declaration explains, and a row whose basename would change is REFUSED rather than performed (`move_would_rename_
the_file`), because two acts that can both rename a work is two policies for one decision. `plan_source_rename.py`
stays the only thing in this tree that may decide a name.

THE PLAN IS INTENT; THIS ACT IS PROOF. The plan is a JSON file of rows {source, target, bytes, sha256, why}. No
row is trusted: every one is re-proved against the disk at the moment of the act - the source is a file, it is
inside a DECLARED root, its bytes are still the bytes the plan priced, the target is inside a DECLARED root, the
target does not exist, and the two ends are on one volume. A row that fails any of those keeps its reason in the
receipt (D-3038: never silently skipped) and the rest of the batch still runs, so one stale row cannot hold 23
good ones hostage.

DECLARED, NOT HARDCODED (C12): the receipt prefix, the refusals and the roots all come from
`config/ingest_identity_gate.yaml#move_lane` and `#source_library.roots`. At load the act asserts that every
refusal it can raise is declared in the gate - a refusal the declaration does not carry is a fault, not a print.

CLI
  python3 scripts/apply_library_move.py --plan PLAN.json     # CHECK: prints every row and its verdict, writes nothing
  python3 scripts/apply_library_move.py --plan PLAN.json --apply
  python3 scripts/apply_library_move.py --revert RECEIPT.jsonl            # reverses in memory, writes nothing
  python3 scripts/apply_library_move.py --revert RECEIPT.jsonl --revert-apply
  python3 scripts/apply_library_move.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

_POLICY = Path(__file__).resolve().parent.parent / "config" / "ingest_identity_gate.yaml"
_PROJECT_ROOT = Path(__file__).resolve().parent.parent

RC_OK, RC_FAULT, RC_OWNER_OWED = 0, 1, 2

#: the door this act must never move files under (the mid-run-edit lesson, applied to a file move)
INGEST_NEEDLE = "apply_admission.py"
CHUNK = 1 << 20

#: every way this act can refuse a row. The set is asserted EQUAL to the gate's declaration at load time.
REFUSALS = (
    "plan_carries_no_owner_word",
    "source_outside_a_declared_root",
    "target_outside_a_declared_root",
    "source_no_longer_on_disk",
    "bytes_changed_since_the_plan",
    "target_already_exists",
    "move_would_cross_a_volume",
    "move_would_rename_the_file",
    "ingest_is_in_flight",
)

CONTROL_LABELS = (
    "a_row_inside_the_declared_roots_IS_moved_and_the_source_is_GONE_afterwards",
    "a_source_outside_every_declared_root_is_REFUSED_by_name_and_the_file_is_untouched",
    "a_target_outside_every_declared_root_is_REFUSED_and_nothing_is_created_there",
    "a_target_that_already_exists_is_REFUSED_and_the_existing_file_is_never_overwritten",
    "a_source_whose_bytes_CHANGED_since_the_plan_is_REFUSED",
    "a_source_that_is_gone_from_disk_is_REFUSED",
    "a_row_that_would_ALSO_rename_the_file_is_REFUSED_so_this_act_never_becomes_a_second_renamer",
    "a_bare_CHECK_run_writes_NOTHING_not_even_a_receipt",
    "the_receipt_names_BOTH_paths_for_every_row_and_the_target_PARENT_is_recorded_when_it_was_made",
    "--revert_restores_both_names_and_the_receipt_IS_the_reversal",
    "a_plan_carrying_no_owner_word_REFUSES_the_whole_act",
    "every_refusal_this_act_can_raise_is_declared_in_the_gate",
    "the_in_flight_guard_sees_the_door_and_ignores_this_acts_own_readers",
    "a_move_across_volumes_is_REFUSED_rather_than_copied",
    "a_CONTROL_batch_writes_its_receipt_under_its_own_root_and_never_into_the_evidence_tree",
)


class MoveError(SystemExit):
    """Fail-closed: an undeclared or unresolvable input is a fault, never a silent zero (C16/D-795)."""


def lane() -> dict[str, Any]:
    """The declared lane block, fail-closed (C12: the act owns no prefix and no refusal of its own)."""
    doc = yaml.safe_load(_POLICY.read_text(encoding="utf-8"))
    block = doc.get("move_lane")
    if not isinstance(block, dict) or not block:
        raise MoveError(f"FATAL: {_POLICY.name}#move_lane is not declared - the prefix, the refusals and the "
                        f"authority come from the declaration, never from this file (C12)")
    for key in ("authority", "receipt_prefix", "refusals"):
        if key not in block:
            raise MoveError(f"FATAL: {_POLICY.name}#move_lane does not declare {key!r} (C12/D-795)")
    return block


def declared_refusals(block: dict[str, Any] | None = None) -> dict[str, str]:
    """The gate's own refusal vocabulary, and the ASSERTION that this act can raise nothing outside it."""
    block = block or lane()
    refusals = block.get("refusals")
    if not isinstance(refusals, dict) or not refusals:
        raise MoveError(f"FATAL: {_POLICY.name}#move_lane.refusals is empty - a refusal with no declaration is a "
                        f"print with no policy (D-3038)")
    declared = {str(k): str(v) for k, v in refusals.items()}
    missing = [name for name in REFUSALS if name not in declared]
    extra = [name for name in declared if name not in REFUSALS]
    if missing or extra:
        raise MoveError(
            f"FATAL: the act and its declaration disagree - undeclared {missing}, declared-but-unreachable {extra}. "
            f"A refusal the gate does not carry cannot be read as policy, and one the act cannot raise is dead "
            f"vocabulary (C12/C19)."
        )
    return declared


def roots() -> list[dict[str, Any]]:
    """The declared roots, expanded. An absent root is fatal: a move into a root that is not THERE is a guess."""
    doc = yaml.safe_load(_POLICY.read_text(encoding="utf-8"))
    declared = (doc.get("source_library") or {}).get("roots")
    if not isinstance(declared, list) or not declared:
        raise MoveError(f"FATAL: {_POLICY.name}#source_library.roots is empty - this act moves between DECLARED "
                        f"roots and cannot invent one (C12)")
    out = []
    for entry in declared:
        path = Path(str(entry.get("path") or "")).expanduser()
        if not path.is_dir():
            raise MoveError(f"FATAL: the declared root {entry.get('id')!r} does not resolve ({path}) - an absent "
                            f"root is never a zero (D-3038)")
        out.append({"id": str(entry.get("id")), "path": path.resolve()})
    return out


def root_of(path: Path, declared: list[dict[str, Any]]) -> str:
    """The DEEPEST declared root containing `path`, or "" — never a nearest guess (C16)."""
    best = ""
    best_len = -1
    try:
        resolved = path.resolve()
    except OSError:
        return ""
    for entry in declared:
        try:
            if resolved.is_relative_to(entry["path"]) and len(str(entry["path"])) > best_len:
                best, best_len = entry["id"], len(str(entry["path"]))
        except (OSError, ValueError):
            continue
    return best


def sha256_of(path: Path) -> str:
    """The digest the plan priced, recomputed at the moment of the act."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def crosses_volume(source_device: int, target_device: int) -> bool:
    """PURE. A move across volumes is a copy plus a delete, which is not what this act promises to be."""
    return source_device != target_device


def in_flight_reason(cmdlines: list[str], needle: str = INGEST_NEEDLE) -> str:
    """PURE: is an admission run among these command lines?

    `--apply` is required: this act's own CHECK run and every other reader of the library are not an admission
    and must not block a move.
    """
    for line in cmdlines:
        if needle in line and "--apply" in line and " --dry-run" not in line:
            return line.strip()[:160]
    return ""


def ingest_in_flight() -> str:
    """The live reading the pure guard is fed from. An unreadable process table is SAID, never silent."""
    try:
        import psutil
    except ImportError:
        print("  note: psutil absent - the in-flight guard could not be read", file=sys.stderr)
        return ""
    try:
        lines = [" ".join(proc.info.get("cmdline") or []) for proc in psutil.process_iter(["cmdline"])]
    except Exception as exc:  # noqa: BLE001 - the guard must not be the act's authority, but it must say so
        print(f"  note: the process table could not be read ({exc}) - the in-flight guard is unarmed",
              file=sys.stderr)
        return ""
    return in_flight_reason(lines)


def plan_rows(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """The plan's rows, or FATAL. A plan that names no row is a permission with nothing to spend it on."""
    rows = plan.get("rows")
    if not isinstance(rows, list) or not rows:
        raise MoveError("FATAL: the plan carries no rows - an empty permission is not an act")
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise MoveError(f"FATAL: plan row {number} is {type(row).__name__}, not an object")
        for key in ("source", "target"):
            if not str(row.get(key) or "").strip():
                raise MoveError(f"FATAL: plan row {number} does not name a {key}")
    return rows


def decide(plan: dict[str, Any], declared: list[dict[str, Any]], in_flight: str = ""
           ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read every row against the DISK and split it into (acts, refused). Nothing is moved here."""
    acts: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    owner_word = str(plan.get("owner_word") or "").strip()

    def refuse(row: dict[str, Any], reason: str, detail: str = "") -> None:
        refused.append({"source": str(row.get("source")), "target": str(row.get("target")),
                        "reason": reason, "detail": detail})

    for row in plan_rows(plan):
        if not owner_word:
            refuse(row, "plan_carries_no_owner_word")
            continue
        if in_flight:
            refuse(row, "ingest_is_in_flight", in_flight)
            continue
        source = Path(str(row["source"])).expanduser()
        target = Path(str(row["target"])).expanduser()
        if not root_of(source, declared):
            refuse(row, "source_outside_a_declared_root", str(source))
            continue
        if not root_of(target, declared):
            refuse(row, "target_outside_a_declared_root", str(target))
            continue
        if not source.is_file():
            refuse(row, "source_no_longer_on_disk", str(source))
            continue
        if source.name != target.name:
            refuse(row, "move_would_rename_the_file", f"{source.name} -> {target.name}")
            continue
        if target.exists():
            refuse(row, "target_already_exists", str(target))
            continue
        priced_bytes = row.get("bytes")
        priced_sha = str(row.get("sha256") or "")
        if (priced_bytes is not None and source.stat().st_size != int(priced_bytes)) or \
                (priced_sha and sha256_of(source) != priced_sha):
            refuse(row, "bytes_changed_since_the_plan",
                   f"{source.stat().st_size} bytes now, {priced_bytes} priced")
            continue
        #: the target's PARENT may not exist yet (a new subtopic folder). The volume test is made on the nearest
        #: existing ancestor, because a directory that does not exist has no device to compare.
        parent = target.parent
        probe = parent
        while not probe.exists() and probe != probe.parent:
            probe = probe.parent
        try:
            if crosses_volume(source.stat().st_dev, probe.stat().st_dev):
                refuse(row, "move_would_cross_a_volume", str(parent))
                continue
        except OSError as exc:
            refuse(row, "source_no_longer_on_disk", str(exc))
            continue
        acts.append({"source": source, "target": target, "bytes": source.stat().st_size,
                     "sha256": priced_sha or sha256_of(source), "why": str(row.get("why") or "")})
    return acts, refused


def _stamp() -> str:
    """The batch's own stamp, in the shape every receipt in this tree carries."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _append(handle: Any, record: dict[str, Any]) -> None:
    """One complete line, flushed and fsynced: a crash leaves a receipt for every file already moved (C6).

    WHY NOT `pipeline.io_guard.safe_write` / `safe_write_jsonl` (the tree's verified atomic-write helpers), which a
    reviewer rightly looks for first: those helpers write a WHOLE FILE and replace it in one step, which is exactly
    right for a plan, a config or a receipt built in memory - and exactly WRONG here. This batch mutates the
    filesystem ROW BY ROW, so between row 1 and row 24 there is no moment at which the full receipt exists. A
    whole-file rewrite would have to hold every row until the end and would lose precisely the rows already moved
    if the act died in between: a lost receipt is an IRREVERSIBLE move, because the old path is the only record of
    where the file came from. The discipline those helpers provide is therefore provided a different way and is not
    optional: one line per row, flushed to the OS and fsynced to disk BEFORE the next rename, and then the whole
    file is READ BACK and every row proved against the DISK by `verify_receipt` below - destination present, byte
    count equal, digest equal, source gone. A receipt this act writes is never trusted until it has been re-read.
    """
    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def verify_receipt(receipt: Path, expected: int) -> list[str]:
    """Read the receipt BACK and prove every row against the DISK — a receipt is evidence only if it is re-read."""
    faults: list[str] = []
    try:
        text = receipt.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"the receipt {receipt} cannot be read back: {exc}"]
    rows = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            faults.append(f"line {number} is not JSON: {exc}")
    moved = [row for row in rows if row.get("record") == "moved"]
    if len(moved) != expected:
        faults.append(f"the receipt carries {len(moved)} moved row(s), {expected} were performed")
    for row in moved:
        before = Path(str(row.get("path_before") or ""))
        after = Path(str(row.get("path_after") or ""))
        if not after.is_file():
            faults.append(f"{after} is not on disk after the move")
            continue
        if after.stat().st_size != row.get("bytes"):
            faults.append(f"{after} is {after.stat().st_size} bytes, the row says {row.get('bytes')}")
        digest = str(row.get("sha256") or "")
        if digest and sha256_of(after) != digest:
            faults.append(f"{after} no longer digests to the bytes the plan priced")
        #: an EMPTY `path_before` is not a source that stayed behind: `Path("")` is `.`, which always exists.
        if str(row.get("path_before") or "") and before.exists():
            faults.append(f"{before} is still on disk after being moved to {after} - the source did not move "
                          f"(the tree would hold one file twice)")
    return faults


def perform(acts: list[dict[str, Any]], refused: list[dict[str, Any]], plan_path: Path, block: dict[str, Any],
            dry_run: bool, owner_word: str = "", root: Path | None = None) -> tuple[Path | None, list[str]]:
    """Do the move, one row at a time, and write the one receipt that makes it reversible."""
    root = root or _PROJECT_ROOT
    if dry_run:
        for act in acts:
            print(f"  move {act['source']} -> {act['target']}")
        for row in refused:
            print(f"  REFUSE {row['source']} [{row['reason']}]")
        return None, []
    #: a NEW stamped file per run: an existing receipt is never opened, never truncated and never amended, because
    #: a receipt is evidence of an act that happened and evidence is append-only across runs, one file per batch.
    receipt = root / f"{block['receipt_prefix']}{_stamp()}.jsonl"
    if receipt.exists():
        raise MoveError(f"FATAL: {receipt} already exists - a receipt is never overwritten, so this batch refuses "
                        f"rather than mixing two acts into one file (C6)")
    receipt.parent.mkdir(parents=True, exist_ok=True)
    plan_bytes = plan_path.read_bytes() if plan_path.is_file() else b""
    performed = 0
    made_dirs: list[str] = []
    with receipt.open("w", encoding="utf-8") as handle:
        _append(handle, {"record": "run", "act": block.get("authority"), "plan": str(plan_path),
                         "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
                         "owner_word": owner_word, "rows": len(acts),
                         "refused": len(refused),
                         "pipeline_commit": _pipeline_commit(), "receipt": str(receipt)})
        for row in refused:
            _append(handle, {"record": "refused", **row})
        for act in acts:
            made = str(act["target"].parent)
            if not act["target"].parent.is_dir():
                act["target"].parent.mkdir(parents=True, exist_ok=True)
                made_dirs.append(made)
            os.rename(act["source"], act["target"])
            performed += 1
            _append(handle, {"record": "moved", "path_before": str(act["source"]), "path_after": str(act["target"]),
                             "name": act["target"].name, "bytes": act["bytes"], "sha256": act["sha256"],
                             "why": act["why"], "made_parent": made})
        _append(handle, {"record": "summary", "moved": performed, "refused": len(refused),
                         "made_parents": sorted(set(made_dirs)), "receipt": str(receipt)})
    return receipt, verify_receipt(receipt, performed)


def _pipeline_commit() -> str:
    """The tree's current commit, or "" — provenance that may be absent on an unclean tree, never invented."""
    try:
        import subprocess
        done = subprocess.run(["git", "rev-parse", "--short=8", "HEAD"], cwd=_PROJECT_ROOT,
                              capture_output=True, text=True, timeout=30)
        return done.stdout.strip() if done.returncode == 0 else ""
    except Exception:  # noqa: BLE001 - provenance is best-effort and must never break the act
        return ""


def revert_rows(receipt: Path) -> list[dict[str, Any]]:
    """The reversal, read from the receipt alone: every moved row, newest batch only."""
    rows = [json.loads(line) for line in receipt.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [row for row in rows if row.get("record") == "moved"]


def apply_revert(receipt: Path, rows: list[dict[str, Any]], dry_run: bool) -> list[str]:
    """Put every file back where the receipt says it came from, refusing rather than guessing on any mismatch."""
    faults: list[str] = []
    for row in rows:
        before = Path(str(row.get("path_before") or ""))
        after = Path(str(row.get("path_after") or ""))
        if not after.is_file():
            faults.append(f"{after} is not on disk - nothing to put back")
            continue
        if before.exists():
            faults.append(f"{before} already exists - a reversal may never overwrite")
            continue
        if after.stat().st_size != row.get("bytes") or sha256_of(after) != str(row.get("sha256") or ""):
            faults.append(f"{after} changed since the move - a reversal over changed bytes would lose the change")
            continue
        if dry_run:
            print(f"  revert {after} -> {before}")
            continue
        before.parent.mkdir(parents=True, exist_ok=True)
        os.rename(after, before)
    return faults


def selftest() -> int:
    """Known-answer controls over synthetic roots. Every receipt lands under the control's OWN root."""
    import tempfile

    failures: list[tuple[str, str]] = []

    def expect(label: str, condition: bool, detail: str) -> None:
        if not condition:
            failures.append((label, detail))

    def fixture(base: Path) -> list[dict[str, Any]]:
        books = base / "books"
        notes = base / "notes"
        (books / "pdf").mkdir(parents=True)
        (notes / "DOMAIN 2 Design").mkdir(parents=True)
        return [{"id": "books", "path": books.resolve()}, {"id": "notes", "path": notes.resolve()}]

    def write(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    with tempfile.TemporaryDirectory(prefix="move_") as tmp:
        base = Path(tmp)
        declared = fixture(base)
        books, notes = base / "books", base / "notes"
        block = {"authority": "D-XXXX-fixture", "receipt_prefix": "EVIDENCE_",
                 "refusals": {name: f"fixture meaning of {name}" for name in REFUSALS}}

        # (1)(2)(3)(4)(5)(6)(7) — one batch exercising every non-global refusal plus a good row.
        good = write(books / "pdf" / "DM1" / "Good Note.md", "good")
        outside = write(base / "elsewhere" / "Outside.md", "outside")
        changed = write(books / "pdf" / "DM2" / "Changed.md", "changed")
        gone = books / "pdf" / "DM3" / "Gone.md"
        overshadowed = write(notes / "DOMAIN 2 Design" / "Taken.md", "already here")
        renamed = write(books / "pdf" / "DM4" / "Renamed.md", "renamed")
        plan = {
            "owner_word": "fixture word", "act": "fixture",
            "rows": [
                {"source": str(good), "target": str(notes / "DOMAIN 2 Design" / "Good Note.md"),
                 "bytes": good.stat().st_size, "sha256": sha256_of(good), "why": "a good row"},
                {"source": str(outside), "target": str(notes / "DOMAIN 2 Design" / "Outside.md"), "why": "out"},
                {"source": str(good), "target": str(base / "outside-root" / "Good Note.md"), "why": "out target"},
                {"source": str(changed), "target": str(notes / "DOMAIN 2 Design" / "Changed.md"),
                 "bytes": changed.stat().st_size + 99, "sha256": sha256_of(changed), "why": "changed bytes"},
                {"source": str(gone), "target": str(notes / "DOMAIN 2 Design" / "Gone.md"), "why": "gone"},
                {"source": str(renamed), "target": str(notes / "DOMAIN 2 Design" / "Renamed Elsewhere.md"),
                 "why": "names"},
                {"source": str(overshadowed), "target": str(books / "pdf" / "Taken.md"), "why": "target exists"},
            ],
        }
        #: the target that already exists: proof it is never overwritten
        write(books / "pdf" / "Taken.md", "do not lose me")
        plan_path = write(base / "PLAN.json", json.dumps(plan))
        acts, refused = decide(plan, declared)
        reasons = {row["reason"] for row in refused}
        expect(CONTROL_LABELS[0], len(acts) == 1 and acts[0]["source"] == good,
               f"acts {[str(a['source']) for a in acts]}")
        expect(CONTROL_LABELS[1], "source_outside_a_declared_root" in reasons and outside.is_file(), f"{reasons}")
        expect(CONTROL_LABELS[2], "target_outside_a_declared_root" in reasons and not (base / "outside-root").exists(),
               f"{reasons}")
        expect(CONTROL_LABELS[3], "target_already_exists" in reasons
               and (books / "pdf" / "Taken.md").read_text(encoding="utf-8") == "do not lose me", f"{reasons}")
        expect(CONTROL_LABELS[4], "bytes_changed_since_the_plan" in reasons, f"{reasons}")
        expect(CONTROL_LABELS[5], "source_no_longer_on_disk" in reasons, f"{reasons}")
        expect(CONTROL_LABELS[6], "move_would_rename_the_file" in reasons, f"{reasons}")

        # (10)(11) — the vocabulary and the word, both sides: a declared set that disagrees with the act is FATAL,
        # and a plan with no word refuses rather than moves.
        good_block = dict(block, refusals=dict(block["refusals"]))
        short_block = dict(block, refusals={k: v for k, v in block["refusals"].items() if k != "ingest_is_in_flight"})
        try:
            declared_refusals(short_block)
            failures.append((CONTROL_LABELS[11], "a gate missing a refusal the act can raise did not raise"))
        except MoveError:
            expect(CONTROL_LABELS[11], declared_refusals(good_block) == block["refusals"], "fixture vocabulary")
        wordless = dict(plan, owner_word="")
        acts_w, refused_w = decide(wordless, declared)
        expect(CONTROL_LABELS[10], not acts_w and {r["reason"] for r in refused_w} == {"plan_carries_no_owner_word"},
               f"{[r['reason'] for r in refused_w]}")

        # (7)(8) — a bare CHECK writes NOTHING; the real batch writes ONE receipt naming both paths, plus the parent
        # it had to make, and the receipt re-reads clean against the disk. Also (15): the receipt lands under the
        # control's OWN root, never in governance/evidence/.
        with tempfile.TemporaryDirectory(prefix="move_receipt_") as evidence:
            ev = Path(evidence)
            before = sorted(str(p) for p in ev.rglob("*"))
            receipt, _ = perform(acts, refused, plan_path, block, dry_run=True, owner_word=plan["owner_word"], root=ev)
            expect(CONTROL_LABELS[7], receipt is None and sorted(str(p) for p in ev.rglob("*")) == before,
                   "a check run wrote something")
            receipt, faults = perform(acts, refused, plan_path, block, dry_run=False,
                                      owner_word=plan["owner_word"], root=ev)
            rows = [json.loads(line) for line in receipt.read_text(encoding="utf-8").splitlines() if line.strip()]
            moved = [row for row in rows if row["record"] == "moved"]
            expect(CONTROL_LABELS[8],
                   receipt is not None and receipt.parent == ev and not faults and len(moved) == 1
                   and Path(moved[0]["path_before"]) and Path(moved[0]["path_after"]).is_file()
                   and not Path(moved[0]["path_before"]).exists()
                   and moved[0]["made_parent"].endswith("DOMAIN 2 Design")
                   and any(row["record"] == "summary" for row in rows),
                   f"receipt {receipt} faults {faults} rows {len(moved)}")
            expect(CONTROL_LABELS[14], str(ev) in str(receipt) and _PROJECT_ROOT not in receipt.parents,
                   f"the control's receipt landed at {receipt}")
            # (9) the reversal, from the receipt alone
            faults_r = apply_revert(receipt, revert_rows(receipt), dry_run=False)
            expect(CONTROL_LABELS[9],
                   not faults_r and Path(moved[0]["path_before"]).is_file()
                   and not Path(moved[0]["path_after"]).exists(),
                   f"revert faults {faults_r}")

        # (12)(13) — the in-flight guard: the door blocks the act, this act's own readers do not.
        expect(CONTROL_LABELS[12],
               in_flight_reason(["python3 scripts/apply_admission.py --apply --limit 5"]) != ""
               and in_flight_reason(["python3 scripts/apply_admission.py --apply --dry-run"]) == ""
               and in_flight_reason(["python3 scripts/apply_library_move.py --plan P --apply"]) == ""
               and in_flight_reason(["python3 scripts/plan_admission.py --brief"]) == "",
               "the guard read the wrong process")
        acts_i, refused_i = decide(plan, declared, in_flight="python3 scripts/apply_admission.py --apply")
        expect(CONTROL_LABELS[12],
               not acts_i and {r["reason"] for r in refused_i} == {"ingest_is_in_flight"},
               f"an admission in flight did not stop the act: {[r['reason'] for r in refused_i]}")

    # (14) — a cross-volume move is refused, not copied. PURE, so the control needs no second filesystem.
    expect(CONTROL_LABELS[13], crosses_volume(1, 2) and not crosses_volume(7, 7), "the volume test is not two-sided")

    failed = {label for label, _ in failures}
    for label in CONTROL_LABELS:
        print(f"  {'FAIL' if label in failed else 'ok  '} {label}")
    for label, detail in failures:
        print(f"CONTROL FAILED [{label}]: {detail}", file=sys.stderr)
    if failures:
        return RC_FAULT
    print(f"selftest: {len(CONTROL_LABELS)}/{len(CONTROL_LABELS)} controls green")
    return RC_OK


def main(argv: list[str] | None = None) -> int:
    """CLI: --plan (CHECK) | --plan --apply | --revert [--revert-apply] | --selftest."""
    parser = argparse.ArgumentParser(description="The library's arrangement act: move declared rows, one receipt.")
    parser.add_argument("--plan", type=Path, help="the plan to check or apply")
    parser.add_argument("--apply", action="store_true", help="perform the move (a bare run only prints)")
    parser.add_argument("--revert", type=Path, help="a receipt whose moves are to be reversed")
    parser.add_argument("--revert-apply", action="store_true", help="perform the reversal")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    block = lane()
    declared_refusals(block)
    if args.revert:
        rows = revert_rows(args.revert)
        if not rows:
            raise MoveError(f"FATAL: {args.revert} carries no moved row - nothing to reverse")
        print(f"reversal of {len(rows)} row(s) from {args.revert}")
        faults = apply_revert(args.revert, rows, dry_run=not args.revert_apply)
        for fault in faults:
            print(f"  REFUSED {fault}", file=sys.stderr)
        if faults:
            return RC_FAULT
        print("reversed." if args.revert_apply else "nothing was written (pass --revert-apply to perform it)")
        return RC_OK

    if not args.plan:
        raise MoveError("FATAL: name a plan (--plan) or a receipt (--revert) - this act has no default")
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    declared = roots()
    acts, refused = decide(plan, declared, in_flight_reason([]) or ingest_in_flight())
    print(f"plan {args.plan}: {len(acts)} move(s), {len(refused)} refused")
    for row in refused:
        print(f"  REFUSED [{row['reason']}] {row['source']}  {row['detail']}")
    if not args.apply:
        for act in acts:
            print(f"  would move {act['source']} -> {act['target']}")
        print("nothing was written (pass --apply to perform it)")
        return RC_OK
    receipt, faults = perform(acts, refused, args.plan, block, dry_run=False,
                              owner_word=str(plan.get("owner_word") or "").strip())
    print(f"receipt: {receipt}")
    for fault in faults:
        print(f"  FAULT {fault}", file=sys.stderr)
    return RC_FAULT if faults else (RC_OWNER_OWED if refused else RC_OK)


if __name__ == "__main__":
    sys.exit(main())
