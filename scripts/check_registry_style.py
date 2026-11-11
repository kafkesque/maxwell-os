#!/usr/bin/env python3
"""scripts/check_registry_style.py - THE CANONICAL-RENDERING COMMIT RAIL (BUG-1390).

WHY THIS EXISTS, IN THE BUG'S OWN NUMBERS. `just health-full` ran `write_guard.py --check-style` and
`task_register.py --check` and reported ONE fault twice: config/task_register.yaml no longer equalled its own
canonical rendering (width 200), because four commits that evening appended long lines through small
purpose-built appliers whose semantic checks were all green. Both rails that could see it run on the LADDER,
twenty minutes after the bytes were published; the pre-commit hook declared RAIL 0, 3, 5, 6, 7 and 8 and neither
of them. A registry whose bytes nobody can re-derive is a second home for its own content (D-3280 clause 5), and
the door that already exists for it - write_guard.write_document calls checked_style_faults - is only a DOOR: an
applier that writes bytes itself walks around it, which is exactly what BUG-1390 measured.

WHAT THIS IS. A COMMIT-BOUNDARY rail (deterministic, ZERO LLM calls, ZERO writes): for every registry declared in
config/artifact_ownership.yaml#document_style.checked that is STAGED, it compares the STAGED blob to that file's
own canonical rendering and REFUSES the commit when they differ.

WHY THE SUBJECT IS THE INDEX AND NOT THE WORKTREE (the one design decision this rail had to make, D-3273). The
bytes a commit PUBLISHES are the index bytes. `write_guard.style_faults` measures the WORKTREE, and that is right
for the ladder rail it serves ("is the live tree canonical"), but at the boundary the same reading measures an
ADJACENT subject: a registry re-rendered on disk and never re-staged would PASS here while the commit landed the
OLDER bytes - BUG-1390's shape one layer over (a rail measuring something other than what it gates). So this rail
reads the blob git would commit (`git cat-file blob :<rel>`), never the file on disk. The worktree reading is not
absent - it is `python3 scripts/lib/write_guard.py --check-style`, on the ladder - and the two are deliberately
DIFFERENT subjects, each measured by the instrument that fits it. Partial staging is therefore IN SCOPE here,
unlike scripts/check_registry_receipt.py, whose subject is the live tree and whose docstring says so.

WHY IT READS GIT PLAINLY AND NEEDS NO SUBJECT TOLERANCE. RAIL 0 (scripts/check_repo_integrity.py) precedes this
line in the hook, so a repository whose git metadata is broken has already been refused, and at a PARTIAL commit
git hands the hook its own minted index through GIT_INDEX_FILE, which the inherited environment carries into the
`git cat-file` below - the RAIL 6 precedent (scripts/check_r5_verdicts.py) for reading the staged blob, including
its `ambient_note: none` declaration in config/boundary_rehearsal.yaml.

WHAT IT MEASURES vs WHAT IT CLAIMS (D-3273). It measures "do the STAGED bytes of a checked registry equal that
registry's own canonical rendering". The verdict it promotes is exactly that. It does NOT claim anything about the
unstaged worktree, about the register's STRUCTURAL legality (`task_register.py --check`'s other half, which stays
a ladder rail - named, not bundled, D-3038), or about a checked registry that is not staged.

THE POPULATION IS DECLARED, NEVER PATTERN-MATCHED (C12), AND THE COMPARISON IS IMPORTED, NEVER RE-IMPLEMENTED
(C21). `document_style.checked` is the ONE home of "which artifacts must be their own canonical rendering"; it is
read through write_guard.document_style(), and the comparison is write_guard.checked_style_faults() fed the staged
text. This module holds NO path literal and NO emitter setting. The fault sentence it prints is that function's
own - the writer's - and is quoted verbatim because a second copy of the rule is the defect, not the remedy.

EXIT: 0 no checked registry is staged, or every staged one equals its canonical rendering | 1 at least one does
not, or the declaration/git state is unreadable (fail closed, C16).
--selftest: known-answer controls, no git, no LLM, no network, no writes (BUG-492).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from lib import write_guard  # noqa: E402


def population(style: dict) -> list[str]:
    """The DECLARED checked registries (C12). An EMPTY population is a REFUSAL here, never a green verdict.

    write_guard.checked_style_faults may be lenient about an absent declaration - the WRITER also serves fixtures
    outside the tree - but a boundary rail that gates nothing while printing "ok" is the vacuity C16 exists to
    refuse. The two dispositions are deliberate and belong to two different subjects.
    """
    checked = [str(c) for c in (style.get("checked") or [])]
    if not checked:
        raise SystemExit(
            "FAIL-CLOSED (C16): config/artifact_ownership.yaml#document_style declares no `checked` list, so this "
            "rail would gate NOTHING and still print a green verdict. Declare the population in that ONE home "
            "(C12) - it may not be pattern-matched here."
        )
    return checked


def checked_registries() -> list[str]:
    """The declared population, read from its ONE home; an undeliverable declaration is a refusal (C16)."""
    try:
        style = write_guard.document_style()
    except write_guard.WriteRefused as exc:
        raise SystemExit("FAIL-CLOSED: " + str(exc)) from None
    return population(style)


def staged_paths() -> list[str]:
    """The STAGED added/copied/modified/renamed paths, from git's own answer (never a worktree walk)."""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise SystemExit("FAIL-CLOSED: git diff --cached failed: " + (proc.stderr or "").strip())
    return [p for p in proc.stdout.splitlines() if p.strip()]


def staged_text(rel: str) -> str:
    """The STAGED bytes of a path - the blob that would be committed - decoded, or a refusal (C16)."""
    proc = subprocess.run(["git", "cat-file", "blob", ":" + rel], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("FAIL-CLOSED: git cat-file blob :" + rel + " failed: "
                         + proc.stderr.decode("utf-8", "replace").strip())
    try:
        return proc.stdout.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit("FAIL-CLOSED: the STAGED blob of " + rel + " is not UTF-8 (" + str(exc) + "): bytes that "
                         "cannot be read cannot be shown to equal their own canonical rendering") from None


def faults_for(rel: str, text: str, checked: list[str]) -> list[str]:
    """The ONE comparison (C21): write_guard's own reader, fed the STAGED text - never re-implemented here."""
    return list(write_guard.checked_style_faults(REPO / rel, text, checked))


def judge(staged: list[str], checked: list[str], read_text: Callable[[str], str]) -> list[tuple[str, list[str]]]:
    """(rel, faults) for every declared registry that is STAGED - the ONE decision both modes share (D-3036).

    `read_text` is INJECTED so the selftest can prove the rail reads the index and never the disk: a control that
    had to shell out to git could not distinguish the two subjects, which is the whole of BUG-1390 one layer over.
    """
    staged_set = set(staged)
    return [(rel, faults_for(rel, read_text(rel), checked)) for rel in checked if rel in staged_set]


def check_staged() -> int:
    """The live commit-boundary reading: every STAGED checked registry must be its own canonical rendering."""
    checked = checked_registries()
    judged = judge(staged_paths(), checked, staged_text)
    bad = [(rel, faults) for rel, faults in judged if faults]
    if not judged:
        print("ok registry-style commit rail: no declared registry is staged (" + str(len(checked))
              + " checked; the subject is the INDEX, never the worktree)")
        return 0
    if not bad:
        print("ok registry-style commit rail: " + str(len(judged)) + " staged registry(ies) equal their own "
              "canonical rendering at the STAGED blob (" + ", ".join(rel for rel, _ in judged) + ")")
        return 0
    for _rel, faults in bad:
        for fault in faults:
            print("  !! " + fault)
    print("FAIL registry-style commit rail: " + str(len(bad)) + " staged registry(ies) are NOT their own canonical "
          "rendering (BUG-1390). THE SUBJECT MEASURED IS THE STAGED BLOB, not the file on disk: these are the "
          "bytes the commit would PUBLISH.")
    print("  Remedy: re-render through the writer that OWNS the registry (scripts/task_register.py#write; "
          "scripts/recompute_decision_summary.py --mint / --restore-rendering), then `git add` the result. If the "
          "worktree copy is already canonical, the commit would still land the OLDER bytes - staging it is the "
          "act, and re-rendering a worktree copy is not a substitute for it.")
    return 1


def selftest() -> int:
    """Known-answer controls (D-355): a control must assert the state it is in. No git, no LLM, no writes."""
    results: list[bool] = []

    def check(label: str, ok: bool, got: object) -> None:
        results.append(ok)
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    def refused(fn: Callable[[], object]) -> bool:
        try:
            fn()
        except SystemExit:
            return True
        return False

    checked = checked_registries()
    probe = checked[0]

    check("the population is the DECLARED checked list, and it is not empty (C12)",
          checked == [str(c) for c in write_guard.document_style().get("checked")] and bool(checked), checked)

    # The POSITIVE case: a document's own canonical rendering must be accepted.
    doc = {"note": " ".join("word" + str(i) for i in range(120))}
    good = write_guard.canonical_text(doc)
    check("a registry whose bytes ARE its own canonical rendering is ACCEPTED",
          faults_for(probe, good, checked) == [], faults_for(probe, good, checked))

    # The NEGATIVE case is MATERIAL, never a second home: a hand-chosen width exists here only to be WRONG, and
    # the control also proves the fault is about RENDERING - the two texts parse to the SAME document.
    bad_width = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, default_flow_style=False, width=40)
    same_meaning = yaml.safe_load(bad_width) == yaml.safe_load(good)
    check("the SAME document rendered at a hand-chosen width is REFUSED (a rendering fault, not a meaning fault)",
          bool(faults_for(probe, bad_width, checked)) and same_meaning and bad_width != good,
          (bool(faults_for(probe, bad_width, checked)), same_meaning))

    check("an UNPARSEABLE staged blob is a FAULT, never a crash (C16)",
          bool(faults_for(probe, "a: [1,\n  b: {\n", checked)), faults_for(probe, "a: [1,\n  b: {\n", checked)[:1])

    # THE LOAD-BEARING CONTROL (BUG-1390's shape one layer over). The live file on disk IS canonical, while the
    # STAGED bytes are not: a rail that read the worktree would print "ok" and the commit would land the old
    # bytes. This asserts BOTH halves, so rewiring the rail to the worktree turns THIS control red.
    disk_is_canonical = write_guard.style_faults(REPO / probe) == []
    staged_is_bad = bool(judge([probe], checked, lambda _rel: bad_width)[0][1])
    check("a NON-canonical STAGED blob is REFUSED even when the live file on disk IS canonical (subject: the INDEX)",
          disk_is_canonical and staged_is_bad, (disk_is_canonical, staged_is_bad))

    def boom(_rel: str) -> str:
        raise AssertionError("a reader was called for a registry this rail must not judge")

    check("a declared registry that is NOT staged is never judged (the rail judges what it is given)",
          judge([], checked, boom) == [], judge([], checked, boom))
    check("a staged path that is NOT a declared registry is never judged (the population is the declaration)",
          judge(["governance/buglog.md", "justfile"], checked, boom) == [], judge(["governance/buglog.md"], checked, boom))

    staged_bad = judge([checked[0], checked[-1]] if len(checked) > 1 else [checked[0]], checked, lambda _rel: bad_width)
    check("EVERY staged registry is reported, so one run fixes them all",
          len(staged_bad) == min(2, len(checked)) and all(bool(f) for _rel, f in staged_bad), len(staged_bad))

    check("an EMPTY declared population is a REFUSAL, never a green verdict (C16)",
          refused(lambda: population({"checked": []})) and refused(lambda: population({})),
          refused(lambda: population({"checked": []})))

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staged", action="store_true", help="the commit-boundary reading (staged registry blobs)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls, no git, no LLM, no writes")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.staged:
        ap.error("one of --staged or --selftest is required")
    return check_staged()


if __name__ == "__main__":
    sys.exit(main())
