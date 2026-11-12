#!/usr/bin/env python3
"""scripts/apply_source_rename.py - THE RENAME LANE'S ACT (T-377 / BUG-1408).

THE HOLE THIS CLOSES, MEASURED. The lane had a policy (`config/ingest_identity_gate.yaml#source_library.name_policy`),
a recommender (`scripts/plan_source_rename.py`, READ-ONLY by its own sealed control), an owner word given
2026-10-17 and a published plan - and **no act**. `grep -l apply_source_rename scripts/` returned nothing, so the
owner disposition "ACCEPT the eligible rows and apply them as a pre-ingest ride" named an act with no instrument.
That is the exact shape D-3445 closed for the reclaim lane: a recommender can never be the executor (D-3406,
D-3013), and a lane that cannot execute is a lane that reads as merely unfinished.

WHAT THIS FILE IS, AND WHAT IT REFUSES TO BE.
  * It DERIVES NO NAME. The name arrives from the plan, which derived it from a DECLARED metadata source
    (`metadata_priority: [epub_opf, pdf_info]`). An applier that re-derived would be a second policy.
  * It REFUSES A PLAN THAT IS NOT TODAY'S DERIVATION. The library is the only witness, and it changes: a row that
    has since become coupled to an ingest, lost its metadata or would collide is refused BY NAME, never renamed on
    a stale reading. A rename is the one act that cannot be undone by re-deriving.
  * It REFUSES BY NAME, one declared reason per row, so a plan can be audited row by row - which the plan file
    itself could not be (BUG-1408's third finding: refusals recorded as counts with no labels).
  * It REFUSES TO RUN UNDER AN INGEST. The admission door reads this same library row by row; a rename that lands
    between its stat and its copy would hand S0 a source that moved. No bypass parameter exists, deliberately.
  * It writes ONE RECEIPT carrying BOTH NAMES for every row, so the act is reversible by construction - and
    `--revert` performs exactly that reversal, refusing any row whose bytes moved since.

MODES
  (default)             print the act it would perform. Writes NOTHING - not even a receipt (BUG-577's shape).
  --apply               perform it: one rename per row, one receipt line per row, fsynced as it goes.
  --revert <receipt>    restore both names from a receipt this act wrote, refusing any row whose bytes moved.
  --selftest            known-answer controls over a synthetic library: both directions, and the refusals.

EXIT CODES: 0 the act ran (or the dry run priced it) / 1 a fault (unreadable declaration, unrenamable state) /
2 OWNER-OWED: the plan carries no owner word, or it is no longer today's derivation - re-run the recommender.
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

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))
sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))

GATE = _PROJECT_ROOT / "config" / "ingest_identity_gate.yaml"
RC_OK, RC_FAULT, RC_OWNER_OWED = 0, 1, 2
#: The process this act will not run beside: the admission door reads the same library row by row.
INGEST_NEEDLE = "apply_admission.py"

#: EVERY refusal this act can raise. Each must ALSO be declared in `rename_lane.refusals`, asserted at load time -
#: a reason that exists only in code is a message, not a policy (C12), and that control is in the selftest.
REFUSALS = (
    "plan_carries_no_owner_word",
    "plan_row_absent_from_todays_derivation",
    "plan_row_target_disagrees_with_todays_derivation",
    "source_no_longer_on_disk",
    "bytes_changed_since_the_plan",
    "target_already_exists",
    "rename_would_cross_a_volume",
    "ingest_is_in_flight",
)

#: The act's own controls, as labels: a control whose name is not attached to a decision is a test nobody reads.
CONTROL_LABELS = (
    "a_row_todays_derivation_agrees_with_IS_renamed_and_the_old_path_is_gone",
    "a_row_todays_derivation_does_NOT_plan_is_REFUSED_by_name_and_the_file_is_untouched",
    "a_row_whose_derived_name_MOVED_is_REFUSED_because_the_plan_is_stale",
    "a_target_that_already_exists_is_REFUSED_and_the_existing_file_is_never_overwritten",
    "a_source_whose_bytes_CHANGED_since_the_plan_is_REFUSED",
    "a_bare_run_writes_NOTHING_not_even_a_receipt",
    "the_receipt_names_BOTH_paths_for_every_row_so_the_act_is_reversible",
    "--revert_restores_both_names_the_receipt_IS_the_reversal",
    "a_plan_carrying_no_owner_word_REFUSES_the_whole_act",
    "every_refusal_this_act_can_raise_is_declared_in_the_gate",
    "the_in_flight_guard_sees_the_door_and_ignores_this_acts_own_recommender",
    "a_reversal_over_CHANGED_bytes_is_REFUSED_rather_than_guessed",
    "the_receipt_is_READ_BACK_and_the_SOURCE_must_be_GONE_not_merely_copied",
    "a_CONTROL_batch_writes_its_receipt_under_its_own_root_and_never_into_the_evidence_tree",
)


class RenameError(SystemExit):
    """Fail-closed: an unreadable declaration, or an act that would lose a file (C16)."""


def load_lane(path: Path = GATE) -> tuple[dict[str, Any], str]:
    """The lane's declaration and the owner word in force. One home for both (C12)."""
    import yaml

    try:
        gate = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise RenameError(f"FATAL: cannot read {path}: {exc} - the lane's only authority") from exc
    lane = (gate or {}).get("rename_lane")
    if not isinstance(lane, dict):
        raise RenameError(f"FATAL: {path.name} declares no `rename_lane` block - this act has no authority")
    declared = lane.get("refusals") or {}
    missing = [r for r in REFUSALS if r not in declared]
    if missing:
        raise RenameError(f"FATAL: this act can refuse with {missing}, which `rename_lane.refusals` does not "
                          f"declare - an undeclared reason is a message, not a policy (C12)")
    word = str(((gate.get("source_library") or {}).get("name_policy") or {}).get("owner_word") or "")
    return lane, word


def load_plan(path: Path) -> dict[str, Any]:
    """The plan this act will spend. A plan is a proposal; the act is the permission being used."""
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RenameError(f"FATAL: cannot read the plan {path}: {exc}") from exc
    if not isinstance(plan, dict) or not isinstance(plan.get("rows"), list):
        raise RenameError(f"FATAL: {path.name} is not a rename plan (no `rows` list)")
    return plan


def derive_today() -> dict[str, dict[str, Any]]:
    """Today's derivation, keyed by source path - the ONLY witness of what the library says now.

    Imported late and called, never restated: the recommender owns the reading (D-2646), so a change to the
    metadata policy reaches this act without a second implementation drifting from it.
    """
    import plan_source_rename as planner

    plan = planner.build(planner.census.policy(planner.POLICY))
    return {str(row["path"]): row for row in plan["rows"]}


def in_flight_reason(cmdlines: list[str], needle: str = INGEST_NEEDLE) -> str:
    """PURE: is an admission run among these command lines? The guard's decision, so it can be controlled.

    `--apply` is required: this act's own dry run of the door, and every other reader of the library, are not an
    admission and must not block a rename.
    """
    for line in cmdlines:
        if needle in line and "--apply" in line and " --dry-run" not in line:
            return line.strip()[:160]
    return ""


def ingest_in_flight() -> str:
    """The live reading the pure guard is fed from. Unreadable process table -> the act proceeds (it is a
    guard, not the act's authority) but SAYS so, because a silent guard is worse than a named one."""
    try:
        import psutil
    except ImportError:
        print("  note: psutil absent - the in-flight guard could not be read", file=sys.stderr)
        return ""
    try:
        lines = [" ".join(proc.info.get("cmdline") or []) for proc in psutil.process_iter(["cmdline"])]
    except Exception as exc:  # noqa: BLE001 - a process table that cannot be read must not stop a rename
        print(f"  note: the in-flight guard could not be read ({type(exc).__name__})", file=sys.stderr)
        return ""
    return in_flight_reason(lines)


def decide(plan: dict[str, Any], today: dict[str, dict[str, Any]], lane: dict[str, Any],
           owner_word: str) -> tuple[list[dict[str, Any]], list[dict[str, str]], list[str]]:
    """The ONE judgment: which rows this act may rename, which it must refuse, and the faults that stop it whole.

    PURE (no disk, no clock): every input is an argument, so the controls can drive it with a synthetic library.
    A row is renamed only when TODAY's derivation names it, prices the same bytes and derives the SAME target. Any
    other row keeps its declared reason in the receipt (D-3038) - never a silent skip.
    """
    faults: list[str] = []
    if not str(owner_word or "").strip():
        faults.append("the gate declares no owner word for this lane - nothing may be renamed on no word")
    plan_word = str(plan.get("owner_word") or "").strip()
    if plan_word != str(owner_word or "").strip():
        faults.append(f"the plan carries {plan_word!r}, which is not the owner word in force - a plan whose word "
                      f"has moved is a different permission")

    acts: list[dict[str, Any]] = []
    refused: list[dict[str, str]] = []

    def refuse(source: str, reason: str, detail: str = "") -> None:
        if reason not in (lane.get("refusals") or {}):
            raise RenameError(f"FATAL: refusing with undeclared reason {reason!r} (C12)")
        refused.append({"path": source, "reason": reason, "detail": detail})

    for row in plan.get("rows") or []:
        source = str(row.get("path") or "")
        target = str(row.get("target") or "")
        if not source or not target:
            refuse(source, "plan_row_absent_from_todays_derivation", "the row names no path or no target")
            continue
        now = today.get(source)
        if now is None:
            refuse(source, "plan_row_absent_from_todays_derivation",
                   "the row would no longer be planned from today's library")
            continue
        if str(now.get("target") or "") != target:
            refuse(source, "plan_row_target_disagrees_with_todays_derivation",
                   f"today derives {Path(str(now.get('target'))).name!r}, the plan prices {Path(target).name!r}")
            continue
        if not Path(source).is_file():
            refuse(source, "source_no_longer_on_disk")
            continue
        priced = row.get("bytes")
        if isinstance(priced, int) and Path(source).stat().st_size != priced:
            refuse(source, "bytes_changed_since_the_plan",
                   f"plan {priced} bytes, disk {Path(source).stat().st_size} bytes")
            continue
        if Path(target).exists():
            refuse(source, "target_already_exists", str(Path(target).name))
            continue
        if Path(target).anchor != Path(source).anchor:
            refuse(source, "rename_would_cross_a_volume", f"{Path(source).anchor} -> {Path(target).anchor}")
            continue
        acts.append(row)
    return acts, refused, faults


def verify_receipt(receipt: Path, expected: int) -> list[str]:
    """READ THE RECEIPT BACK and prove it describes the act that happened (R5's own requirement of an act).

    WHY THIS EXISTS AND WHY NOT A WHOLE-FILE ATOMIC WRITE. A batch renames row by row, so a crash mid-batch must
    leave a receipt for every name already moved - a whole-file rewrite would lose exactly the rows that were
    done, and a lost receipt is an irreversible rename. `safe_write_jsonl` is therefore the wrong helper here;
    the discipline it provides (write, verify, never trust) is provided instead by reading the file back and
    checking it against the DISK: every line parses, the count agrees with what was performed, and every renamed
    row's destination exists with the byte count the row carries.
    """
    faults: list[str] = []
    try:
        text = receipt.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"the receipt {receipt} cannot be read back: {exc}"]
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            faults.append(f"line {number} does not parse: {exc}")
    renamed = [r for r in rows if r.get("record") == "renamed"]
    if len(renamed) != expected:
        faults.append(f"the receipt names {len(renamed)} rename(s), the act performed {expected}")
    for row in renamed:
        before = Path(str(row.get("path_before") or ""))
        after = Path(str(row.get("path_after") or ""))
        if not after.is_file():
            faults.append(f"{after.name} is named by the receipt but is not on disk")
        elif after.stat().st_size != row.get("bytes"):
            faults.append(f"{after.name} is {after.stat().st_size} bytes, the receipt says {row.get('bytes')}")
        #: A RENAME MOVES: the destination existing is half the claim, and the half a copy would also satisfy. The
        #: other half is that the source is GONE - otherwise the tree holds the work twice under two names, which
        #: is BUG-780's work-pair shape produced by the act that was meant to tidy the list.
        #: an EMPTY `path_before` is not a source that stayed behind: `Path("")` is `.`, which always exists.
        if str(row.get("path_before") or "") and before.exists():
            faults.append(f"{before.name} is still on disk after being renamed to {after.name} - the source did "
                          f"not move (the tree would hold one work twice)")
    return faults


def _stamp() -> str:
    """The batch's own stamp, in the shape every receipt in this tree carries."""
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _append(handle: Any, record: dict[str, Any]) -> None:
    """One complete line, flushed and fsynced: a crash leaves a receipt for every rename already done (C6)."""
    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def perform(acts: list[dict[str, Any]], refused: list[dict[str, str]], plan_path: Path,
            lane: dict[str, Any], dry_run: bool, limit: int | None = None,
            root: Path = _PROJECT_ROOT) -> tuple[int, Path | None]:
    """Perform the act. Dry by default: a bare run writes NOTHING, not even a receipt (BUG-577).

    `root` exists so the CONTROLS write their receipts into their own tempdir. MEASURED 2026-11-12, on the first
    run of this file's own selftest: a control that called `perform` with no root left FIVE synthetic receipts in
    `governance/evidence/`, each naming a plan under /var/folders - i.e. the test harness forged evidence, and a
    later reader auditing the rename lane would have counted five batches that never happened. A test may not write
    where the act writes; the parameter is the seam, and control 17 asserts the receipt lands under it.
    """
    chosen = acts if limit is None else acts[:limit]
    if dry_run:
        for row in chosen:
            print(f"  would  {Path(str(row['path'])).name[:70]}\n      -> {Path(str(row['target'])).name[:70]}")
        for row in refused:
            print(f"  REFUSED {Path(row['path']).name[:60]}: {row['reason']} {row['detail']}".rstrip())
        print(f"\nDRY RUN {{'would_rename': {len(chosen)}, 'refused': {len(refused)}}} | nothing written | "
              f"--apply to perform")
        return RC_OK, None

    receipt = root / f"{lane['receipt_prefix']}{_stamp()}.jsonl"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    plan_digest = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    done = 0
    with receipt.open("w", encoding="utf-8") as handle:
        _append(handle, {"record": "run", "act": "T-176 source-library rename", "plan": str(plan_path),
                         "plan_sha256": plan_digest, "owner_word": lane.get("owner_word_source"),
                         "rows": len(chosen), "refused": len(refused), "pipeline_commit": _commit()})
        for row in chosen:
            before, after = Path(str(row["path"])), Path(str(row["target"]))
            os.rename(before, after)
            done += 1
            _append(handle, {
                "record": "renamed", "path_before": str(before), "path_after": str(after),
                "name_before": before.name, "name_after": after.name, "bytes": after.stat().st_size,
                "author": row.get("author", ""), "title": row.get("title", ""), "year": row.get("year", ""),
                "source": row.get("source", ""),
            })
        for row in refused:
            _append(handle, {"record": "refused", "path": row["path"], "reason": row["reason"],
                             "detail": row.get("detail", "")})
        _append(handle, {"record": "summary", "renames": done, "refused": len(refused), "receipt": str(receipt)})
    faults = verify_receipt(receipt, done)
    print(f"renamed {done} of {len(chosen)} priced row(s); {len(refused)} refused by name; receipt {receipt}")
    if faults:
        for fault in faults:
            print(f"RECEIPT FAULT: {fault}", file=sys.stderr)
        return RC_FAULT, receipt
    print(f"receipt verified: {done} rename(s) re-read from disk and matched by name and byte count")
    return RC_OK, receipt


def _commit() -> str:
    """The pipeline commit, stamped onto the receipt (R14). A receipt that cannot say which tree wrote it is a
    receipt a later reader has to guess at."""
    import subprocess

    try:
        out = subprocess.run(["git", "-C", str(_PROJECT_ROOT), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else "unknown"
    except (OSError, ValueError, subprocess.SubprocessError):  # a stamp is not worth failing an act over
        return "unknown"


def revert(receipt_path: Path, dry_run: bool = True) -> int:
    """Undo a batch by name, refusing any row whose bytes moved since. The receipt IS the reversal (D-3445)."""
    rows = [json.loads(line) for line in receipt_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    renamed = [r for r in rows if r.get("record") == "renamed"]
    restored, refused = 0, 0
    for row in reversed(renamed):
        after, before = Path(str(row["path_after"])), Path(str(row["path_before"]))
        if not after.is_file() or after.stat().st_size != row.get("bytes"):
            print(f"  REFUSED {after.name[:60]}: the bytes moved since this receipt - a reversal cannot guess")
            refused += 1
            continue
        if before.exists():
            print(f"  REFUSED {after.name[:60]}: {before.name[:60]} exists again - refusing to overwrite")
            refused += 1
            continue
        if dry_run:
            print(f"  would restore {after.name[:60]} -> {before.name[:60]}")
        else:
            os.rename(after, before)
        restored += 1
    print(f"{'DRY RUN ' if dry_run else ''}{{'restored': {restored}, 'refused': {refused}}} of {len(renamed)}")
    return RC_OK if refused == 0 else RC_FAULT


def selftest() -> int:
    """Known-answer controls over a synthetic library. No disk outside a tempdir, no model, no network."""
    import tempfile

    failures: list[tuple[str, str]] = []

    def control(label: str, ok: bool, detail: str = "") -> None:
        if not ok:
            failures.append((label, detail or "control failed"))

    lane, word = load_lane()
    with tempfile.TemporaryDirectory(prefix="rename_act_") as tmp:
        lib = Path(tmp) / "lib"
        lib.mkdir()
        plan_file = Path(tmp) / "plan.json"

        def plan_path_for(doc: dict[str, Any]) -> Path:
            """A real plan file, because the act DIGESTS the plan it spends - a synthetic name would hide that."""
            plan_file.write_text(json.dumps(doc), encoding="utf-8")
            return plan_file

        def book(name: str, payload: str = "x") -> Path:
            path = lib / name
            path.write_text(payload, encoding="utf-8")
            return path

        def priced(path: Path, target: Path, **extra: Any) -> dict[str, Any]:
            return {"path": str(path), "target": str(target), "bytes": path.stat().st_size, **extra}

        # (1) a row today's derivation agrees with IS renamed, and the old path is gone
        one = book("Marker One (z-lib.org).epub")
        plan = {"owner_word": word, "rows": [priced(one, lib / "Ada Lovelace - One - 1999.epub")]}
        today = {str(one): {"target": plan["rows"][0]["target"]}}
        acts, refused, faults = decide(plan, today, lane, word)
        kept = perform(acts, refused, plan_path_for(plan), lane, dry_run=False, root=Path(tmp))
        moved = lib / "Ada Lovelace - One - 1999.epub"
        control(CONTROL_LABELS[0], moved.is_file() and not one.exists() and not refused and not faults,
                f"act={bool(acts)} moved={moved.is_file()} old_gone={not one.exists()} refusals={refused}")

        # (17) a control's batch may NOT write where the act writes: its receipt must land under the tempdir
        control(CONTROL_LABELS[13], kept[1] is not None and Path(str(kept[1])).is_relative_to(Path(tmp)),
                f"a control batch wrote its receipt to {kept[1]} - a test may not forge evidence")

        # (7) the receipt names BOTH paths, so the act is reversible by construction
        lines = [json.loads(line) for line in kept[1].read_text(encoding="utf-8").splitlines()] if kept[1] else []
        renamed = [r for r in lines if r.get("record") == "renamed"]
        control(CONTROL_LABELS[6], len(renamed) == 1 and renamed[0]["path_before"] != renamed[0]["path_after"]
                and Path(renamed[0]["path_before"]).name in renamed[0]["name_before"],
                f"receipt rows {renamed!r}")

        # (8) --revert restores both names, and refuses a row whose bytes moved
        revert(kept[1], dry_run=False)
        control(CONTROL_LABELS[7], one.is_file() and not moved.exists(), "the reversal did not restore the name")
        moved.write_text("grew", encoding="utf-8")
        other = lib / "Marker Two (z-lib.org).epub"
        other.write_text("y", encoding="utf-8")
        two_plan = {"owner_word": word, "rows": [priced(other, lib / "Grace Hopper - Two - 2001.epub")]}
        two_today = {str(other): {"target": two_plan["rows"][0]["target"]}}
        two_acts, two_refused, _ = decide(two_plan, two_today, lane, word)
        _, two_receipt = perform(two_acts, two_refused, plan_path_for(two_plan), lane, dry_run=False, root=Path(tmp))
        restored_path = Path(str(two_plan["rows"][0]["target"]))
        restored_path.write_text("moved on", encoding="utf-8")
        rc = revert(two_receipt, dry_run=False)
        control(CONTROL_LABELS[11], rc == RC_FAULT and restored_path.is_file() and not other.exists(),
                f"a reversal over changed bytes returned rc={rc}; the refusal must leave both names alone")

        # (2) a row today does not plan is REFUSED by name and the file is untouched
        three = book("Marker Three (z-lib.org).epub")
        plan3 = {"owner_word": word, "rows": [priced(three, lib / "Nobody - Three - 2000.epub")]}
        acts3, refused3, _ = decide(plan3, {}, lane, word)
        control(CONTROL_LABELS[1], not acts3 and refused3 and refused3[0]["reason"] ==
                "plan_row_absent_from_todays_derivation" and three.exists(), f"{refused3!r}")

        # (3) a derived name that MOVED makes the plan stale
        four = book("Marker Four (z-lib.org).epub")
        plan4 = {"owner_word": word, "rows": [priced(four, lib / "X - Four - 2000.epub")]}
        acts4, refused4, _ = decide(plan4, {str(four): {"target": str(lib / "Y - Four - 2000.epub")}}, lane, word)
        control(CONTROL_LABELS[2], not acts4 and refused4 and
                refused4[0]["reason"] == "plan_row_target_disagrees_with_todays_derivation", f"{refused4!r}")

        # (4) an existing target is refused and never overwritten
        five = book("Marker Five (z-lib.org).epub", "five")
        taken = book("Taken - Five - 2000.epub", "existing")
        plan5 = {"owner_word": word, "rows": [priced(five, taken)]}
        acts5, refused5, _ = decide(plan5, {str(five): {"target": str(taken)}}, lane, word)
        control(CONTROL_LABELS[3], not acts5 and refused5 and refused5[0]["reason"] == "target_already_exists"
                and taken.read_text(encoding="utf-8") == "existing", f"{refused5!r}")

        # (5) bytes that changed since the plan
        six = book("Marker Six (z-lib.org).epub", "six")
        plan6 = {"owner_word": word, "rows": [{**priced(six, lib / "A - Six - 2000.epub"), "bytes": 1}]}
        acts6, refused6, _ = decide(plan6, {str(six): {"target": str(lib / "A - Six - 2000.epub")}}, lane, word)
        control(CONTROL_LABELS[4], not acts6 and refused6 and refused6[0]["reason"] == "bytes_changed_since_the_plan",
                f"{refused6!r}")

        # (6) a bare run writes nothing - not even a receipt
        seven = book("Marker Seven (z-lib.org).epub")
        plan7 = {"owner_word": word, "rows": [priced(seven, lib / "B - Seven - 2000.epub")]}
        acts7, refused7, _ = decide(plan7, {str(seven): {"target": plan7["rows"][0]["target"]}}, lane, word)
        before = set(p.name for p in lib.iterdir())
        _, none = perform(acts7, refused7, plan_path_for(plan7), lane, dry_run=True, root=Path(tmp))
        control(CONTROL_LABELS[5], none is None and seven.exists()
                and set(p.name for p in lib.iterdir()) == before, "a dry run wrote something")

        # (9) a plan carrying no owner word refuses the WHOLE act
        _, _, faults9 = decide({"owner_word": "", "rows": []}, {}, lane, word)
        control(CONTROL_LABELS[8], bool(faults9) and "owner word" in faults9[0], f"{faults9!r}")

    # (16) the receipt is verified against the DISK, not trusted: a row that vanished is a fault, and a truthful
    # receipt is not. Both directions, because a check that only fails would also pass if it always failed.
    with tempfile.TemporaryDirectory(prefix="rename_verify_") as tmp:
        good = Path(tmp) / "good.jsonl"
        target = Path(tmp) / "kept.txt"
        target.write_text("abc", encoding="utf-8")
        good.write_text(json.dumps({"record": "renamed", "path_after": str(target), "bytes": 3}) + "\n",
                        encoding="utf-8")
        control(CONTROL_LABELS[12], verify_receipt(good, 1) == [], f"{verify_receipt(good, 1)!r}")
        # the SOURCE must be GONE: the destination existing is the half a COPY would also satisfy
        stayed = Path(tmp) / "stayed.txt"
        stayed.write_text("abc", encoding="utf-8")
        copy_receipt = Path(tmp) / "copy.jsonl"
        copy_receipt.write_text(json.dumps({"record": "renamed", "path_before": str(stayed),
                                            "path_after": str(target), "bytes": 3}) + "\n", encoding="utf-8")
        control(CONTROL_LABELS[12], any("did not move" in f for f in verify_receipt(copy_receipt, 1)),
                f"a receipt whose source still exists must be a FAULT: {verify_receipt(copy_receipt, 1)!r}")
        target.unlink()
        control(CONTROL_LABELS[12], bool(verify_receipt(good, 1)) and bool(verify_receipt(good, 2)),
                "a receipt naming a file that is gone, or a count that disagrees, must be a FAULT")

    # (10) every refusal this act can raise is declared in the gate (the C12 control, asserted at load time)
    declared_ok = all(r in (lane.get("refusals") or {}) for r in REFUSALS)
    control(CONTROL_LABELS[9], declared_ok, "an undeclared refusal exists in this act's own vocabulary")

    # (11) the in-flight guard: the door is SEEN, this act's own recommender is not
    door = "python3 scripts/apply_admission.py --apply --limit 20"
    planner = "python3 scripts/plan_source_rename.py --plan"
    dry = "python3 scripts/apply_admission.py --apply --dry-run"
    control(CONTROL_LABELS[10], bool(in_flight_reason([door])) and not in_flight_reason([planner])
            and not in_flight_reason([dry]), "the guard is blind to the door or blocks a dry run")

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
    """CLI: (default) the act it would perform | --apply | --revert <receipt> | --selftest."""
    parser = argparse.ArgumentParser(description="The rename lane's ACT (T-377): plan-first, receipted, reversible.")
    parser.add_argument("--plan", help="the plan file the recommender wrote (required unless --selftest/--revert)")
    parser.add_argument("--apply", action="store_true", help="perform the act (default is a dry run)")
    parser.add_argument("--limit", type=int, help="rename at most N rows of this plan")
    parser.add_argument("--revert", help="restore both names from a receipt this act wrote")
    parser.add_argument("--revert-apply", action="store_true", help="perform the reversal (default is a dry run)")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.revert:
        return revert(Path(args.revert), dry_run=not args.revert_apply)

    lane, word = load_lane()
    if not args.plan:
        print("FATAL: --plan <file> is required (the recommender writes it: plan_source_rename.py --plan)",
              file=sys.stderr)
        return RC_FAULT
    plan_path = Path(args.plan)
    plan = load_plan(plan_path)

    print("re-deriving today's plan (the plan is only as good as its own reading; ~60 s over the library)")
    acts, refused, faults = decide(plan, derive_today(), lane, word)
    if faults:
        for fault in faults:
            print(f"REFUSED (whole act): {fault}", file=sys.stderr)
        print(f"\nOWNER-OWED {{'would_rename': 0, 'refused': {len(refused)}}} | nothing written | re-derive the plan",
              file=sys.stderr)
        return RC_OWNER_OWED
    in_flight = ingest_in_flight()
    if in_flight and args.apply:
        print(f"REFUSED (whole act): ingest_is_in_flight - {in_flight}\n"
              f"  the admission door reads this same library row by row; a rename under it hands S0 a source that\n"
              f"  moved. Wait for the door to finish (there is no bypass parameter, deliberately).", file=sys.stderr)
        return RC_OWNER_OWED
    if in_flight:
        print(f"  note: an ingest is in flight ({in_flight}) - a dry run is safe, --apply would be refused")
    return perform(acts, refused, plan_path, lane, dry_run=not args.apply, limit=args.limit)[0]


if __name__ == "__main__":
    raise SystemExit(main())
