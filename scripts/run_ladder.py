#!/usr/bin/env python3
"""run_ladder.py - D-2680 / BUG-573: the ladder is run for EVERY fault, not until the FIRST one.

WHY. MEASURED 2026-09-27 (BUG-573): `just health` stood RED at one line for a whole session. Repairing that red
let the recipe CONTINUE, and the rail registry immediately reported a fault it had NEVER reported - a stale
dormancy left behind by an earlier decision. The fix did not create the fault, it UNHID it, and the same prefix
hid every line after it. A recipe that stops at the first failing line reports a PREFIX while it is read as a
VERDICT: every repair round then costs a new session to discover the next fault, and "how much is left?" has no
measured answer - which is exactly what makes a repair programme look like it is running in circles.

WHAT THIS IS. Two modes over ONE subject, the ladder itself:
  --banner RECIPE --full RECIPE   says, in the ladder's OWN units, that a prefix is what `just RECIPE` reports,
                                  and names the entry point that reports the whole set. Printed BEFORE any rail
                                  can abort, because a declaration printed after the abort is read by nobody.
  --collect RECIPE                every declaring line of that recipe is RUN, in order, and EVERY fault is
                                  reported with its own return code and elapsed time. The exit code is the WORST
                                  collected code (1 FATAL outranks 2 owner-owed), never the FIRST one.

THE ONE HOME IS THE LADDER. This script never names a rail or a line: it READS the recipe body from the ladder
file declared in config/rail_registry.yaml#ladder, for a recipe that same declaration names in #recipes. Adding a
line to the ladder is therefore collected without editing anything here (C12: no path, pattern or count in code).
A recipe the declaration does not govern is REFUSED, fail closed (C16), and so is a ladder that is absent, empty
or unreadable - a report about a ladder nobody declared is a verdict about nothing (D-405).

FIDELITY. Each line is executed AS WRITTEN, through a POSIX shell, from the repository root, so the line's OWN
guard decides what counts as a fault: `cmd || exit 1` yields 1, `cmd || [ $? -eq 2 ]` yields 0 for an owner-owed
rail. A line that invokes THIS script is SKIPPED and reported: a ladder that collects itself would recurse, and
that is the only line whose behaviour is not the ladder's own.

TRI-STATE (BUG-457): 0 every line green | 1 FATAL (a hard gate red) | 2 owner-owed only (loud, NOT fatal).
--selftest: known-answer controls over SYNTHETIC ladders, executing only lines this file writes itself - no
filesystem fixture at all, so this rail adds no second home of the "a fixture resolves OUTSIDE the tree it
audits" rule (BUG-577); the RECEIPT it writes is declared, gitignored runtime state (see below).

THE RECEIPT (D-2983, BUG-759). A prefix report is a verdict about the lines it RAN and says nothing about the
lines it never reached. MEASURED 2026-10-13, that cost a whole-session blindness: the full ladder stood RED on
SEVEN lines and nobody knew, because a session that mints a decision cannot get past the commit-frontier rail
and a session that never runs the whole set never sees the rest. So the whole set is now a MEASUREMENT that
outlives the run. --collect records {coverage fingerprint, line count, worst rc, every fault, cost, the OPENING
state, HEAD at START and at END, and the worktree's tracked readings at both ends} to the path declared in
config/rail_registry.yaml#ladder_receipt (C12: no path in code), and both readers of that record derive the
whole-set entry point from the ladder's own bytes:
  --banner         prints the recorded verdict FIRST, before any rail can abort the recipe (a declaration
                   printed after the abort is read by nobody) and NEVER aborts on it itself;
  --receipt-check  exits with the same tri-state: 0 the whole ladder was MEASURED GREEN under exactly this
                   coverage | 1 a red is RECORDED under exactly this coverage (a measured fault may not go
                   quiet, C16) | 2 UNKNOWN - never measured here, measured against a DIFFERENT ladder, or older
                   than the declared budget (owner-owed and loud, never fatal: only a full scan clears it). It
                   stands LAST in the recipe, because a whole-set report placed early would hide the very lines
                   it speaks for.
The record is held OUT of version control (gitignored, declared in the registry): it is THIS clone's
observation, so committing it would dress a machine-local measurement as durable evidence.

WHICH BYTES (BUG-1010; D-3152 clause 2 - a receipt NAMES the subject it measured). The record's claim is not
"the ladder is green" in the abstract: it is "the ladder was green over THIS SET OF BYTES", and a commit names
that set only while the worktree EQUALS it. Two readings were missing and both were MEASURED to be missing:
HEAD was read when the record was WRITTEN, i.e. after every rail (so a commit landed mid-scan was recorded as
though its bytes had run, and `--receipt-check` returned rc=0 CLEAN naming a commit the tree had already left),
and nothing recorded whether the tree was clean (so a scan of a MODIFIED tree named a commit whose bytes it never
ran, and a clean run and a dirty run produced BYTE-IDENTICAL records). The record now carries `state`,
`started_at`, `head_at_start`, `head_at_end` and
`worktree:{modified_at_start, modified_at_end, untracked_at_start, minted_during_scan}`, and a record that cannot
be ATTRIBUTED to its bytes is OWNER-OWED (rc=2) naming why - never green and never fatal, because only a clean
tree measured again can clear it. `state: "running"` is written BEFORE the first rail, so a scan that is KILLED
leaves a record that says so instead of leaving a tree indistinguishable from one never scanned (MEASURED
2026-10-25: a detached whole-set scan ran 6+ minutes, reached rail ~180 of 194 and vanished - no traceback, no
crash report, receipt untouched).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from typing import Any

import yaml

REPO = pathlib.Path(__file__).resolve().parents[1]
#: BUG-1574 (MEASURED 2026-11-17): this module's deferred imports read `lib.*`, which resolves only when `scripts/`
#: is on sys.path - true when the file is RUN (`sys.path[0]` is its own directory) and FALSE when it is IMPORTED
#: (`scripts.run_ladder` from the suite, where the repo root is `sys.path[0]`). The suite found the difference:
#: `record_scan` reached `from lib import write_guard` and the import itself failed, so a module that is correct as
#: a script was broken as a library. One line, and the same bootstrap the other importable rails already use.
_SCRIPTS = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
CFG = REPO / "config/rail_registry.yaml"
SELF = pathlib.Path(__file__).name
RECIPE = re.compile(r"^([A-Za-z0-9_-]+):")
# BUG-1008 (MEASURED 2026-10-25): ONE line may carry `{{just_executable()}}` - a function the LADDER expands
# BEFORE any shell exists. `--collect` hands every line to /bin/sh RAW, so that line was a SYNTAX ERROR
# ("near unexpected token `}}'", rc=2) and the whole-set receipt recorded it as a FAULT - which turned
# `just health` from OWNER-OWED (2) to FATAL (1) the moment the ladder was first measured end to end.
TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
EXIT_CLEAN, EXIT_FATAL, EXIT_OWED = 0, 1, 2
Fault = tuple[str, int, float]
RECEIPT_SCHEMA = "3"  # v3 adds line_seconds: per-line cost of EVERY declaring line, not only faults (D-3263 F2)
# git's OWN override variables: they are INHERITED by every child process, and this file now reads the worktree to
# decide WHICH BYTES a verdict is about. MEASURED on this clone 2026-10-25: with an inherited EMPTY GIT_INDEX_FILE,
# `git status --porcelain -uall` answered 3973 lines (every tracked path as deleted) against 0 on the real index -
# so an unscrubbed reading would mark EVERY scan un-attributable and turn a green ladder permanently owner-owed
# from a variable nobody in this file set (BUG-527/BUG-568's class, one level up).
GIT_OVERRIDES = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")
# How many dirty paths a MESSAGE names before it reports the remainder as a count: the record carries them ALL.
PATHS_NAMED = 3


def declared() -> tuple[str, list[str]]:
    """The ladder file and the recipes the registry governs - READ from their one home, never restated here."""
    if not CFG.is_file():
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml is absent - the ladder this script "
                         "collects has no declared home, and a ladder nobody declares is a ladder nobody can "
                         "verify (D-2680)")
    doc = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    ladder, recipes = doc.get("ladder"), doc.get("recipes")
    if not ladder or not recipes:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml must declare 'ladder' and 'recipes' - a "
                         "collector with no declared subject would report a verdict about nothing (D-2680)")
    return str(ladder), [str(r) for r in recipes]


def shell_split(lines: list[str]) -> tuple[list[str], list[str]]:
    """Split a recipe's lines by WHO CAN RUN THEM: (a shell can run it, only the LADDER can).

    MEASURED 2026-10-25 (BUG-1008). The collector hands a declaring line to /bin/sh as WRITTEN, while `just`
    interpolates `{{...}}` first, so ONE declared line has TWO execution semantics. `{{just_executable()}}`
    reached the shell literally and died on "syntax error near unexpected token `}}'" (rc=2), and the first
    end-to-end `--collect` recorded that as a fault of the LADDER - a false verdict about the tree produced by a
    fact about the COLLECTOR (BUG-375/BUG-1001 class, one instrument over).

    The census is therefore the set of lines a SHELL can run: a line only the ladder interpreter can run is
    EXCLUDED from it and COUNTED. A narrowed census that is REPORTED is neither a blind spot nor a fault - and
    the property such a line tests is entailed anyway, because a justfile that does not parse cannot start a
    recipe at all. Re-implementing just's expansion here would be a SECOND home for just's semantics (D-2642),
    so the exclusion is the answer and the count is its receipt.
    """
    return ([ln for ln in lines if not TEMPLATE.search(ln)], [ln for ln in lines if TEMPLATE.search(ln)])


def parse_report(text: str, recipe: str) -> tuple[list[str], list[str]]:
    """The declaring lines of ONE recipe, SPLIT BY WHO CAN RUN THEM - the ONE home of that split.

    PURE, and read by BOTH the census the scan RUNS (`parse`) and the count the scan REPORTS (`uncollectable`),
    so the reported narrowing cannot drift from the executed set (D-2642). The self-exclusion (a ladder that
    collects itself would recurse) is applied FIRST, so a template line that invokes the collector stays dropped
    for the older reason rather than being counted twice.
    """
    return shell_split([line for name, lines in recipes_of(text) for line in lines
                        if name == recipe and SELF not in line])


def parse(text: str, recipe: str) -> list[str]:
    """The SHELL-RUNNABLE declaring lines of ONE recipe, in order, with only the call syntax removed.

    PURE on purpose: the known-answer controls drive it on synthetic ladders, so the rule that decides WHICH
    lines are collected is testable without running the live ladder (and without writing a fixture).
    """
    return parse_report(text, recipe)[0]


def uncollectable(recipe: str) -> list[str]:
    """The lines of a DECLARED recipe that only the LADDER can run - consulted only to REPORT the narrowing.

    Steps through `body`'s rejection first, so a recipe no declaration governs is refused here with the same
    named refusal instead of quietly reporting zero exclusions (an empty answer is not a clean answer, D-405).
    """
    body(recipe)
    return parse_report((REPO / declared()[0]).read_text(encoding="utf-8"), recipe)[1]


def recipes_of(text: str) -> list[tuple[str, list[str]]]:
    """Every recipe of a ladder's TEXT with its declaring lines, in order - the ONE rule for reading a line.

    PURE, and the single home of "which lines does a recipe own": `parse` (ONE recipe, self-calls DROPPED,
    because a ladder that collects itself would recurse) and the whole-set entry point (EVERY recipe, self-calls
    KEPT, because that invocation IS the subject) read the same bytes the same way instead of each carrying its
    own copy of the rule (D-2642).
    """
    out: list[tuple[str, list[str]]] = []
    for raw in text.splitlines():
        m = RECIPE.match(raw)
        if m and not raw.startswith((" ", "\t")):
            out.append((m.group(1), []))
            continue
        if not out or not raw.strip() or raw.strip().startswith("#"):
            continue
        out[-1][1].append(raw.strip().lstrip("@"))
    return out


def duplicate_declaring_lines(lines: list[str]) -> list[tuple[str, int]]:
    """Every declaring line that stands MORE THAN ONCE, with its count - one line, one home, EXACTLY ONCE.

    BUG-584: this census IS the ladder's own size, and every line in it is EXECUTED, so a duplicated line is two
    defects at once - the census over-reports the ladder AND the work is done twice. The registry's own census
    (config/rail_registry.yaml) keys by INVOCATION + FLAGS, so a duplicate collapses into ONE key BY CONSTRUCTION
    and cannot be counted twice THERE; the counted unit is decided HERE, so the refusal lives HERE.
    PURE on purpose: a known-answer control drives it on a synthetic ladder (BUG-582 is the zero case, this is
    the twice case).
    """
    seen: dict[str, int] = {}
    for line in lines:
        seen[line] = seen.get(line, 0) + 1
    return [(line, n) for line, n in seen.items() if n > 1]


def duplicated_refusal(recipe: str, ladder: str, dups: list[tuple[str, int]]) -> str:
    """The refusal a duplicated declaring line earns: it NAMES the ladder, the count and the line itself."""
    return ("FAIL-CLOSED (C16): recipe " + recipe + " in the declared ladder " + ladder + " declares "
            + str(len(dups)) + " line(s) MORE THAN ONCE ("
            + "; ".join("x" + str(n) + " " + line for line, n in dups)
            + ") - one line, one home, EXACTLY ONCE: a duplicated declaring line inflates this collector's own "
            "census AND is executed twice (BUG-584; BUG-582 is the zero case, this is the twice case)")


def body(recipe: str) -> list[str]:
    """The declaring lines of one recipe of the DECLARED ladder, refused unless that declaration
    governs it AND unless every line in it stands exactly ONCE (BUG-584).
    """
    ladder, recipes = declared()
    if recipe not in recipes:
        raise SystemExit("FAIL-CLOSED (C16): " + repr(recipe) + " is not one of the recipes that config/"
                         "rail_registry.yaml#recipes governs (" + ", ".join(recipes) + ") - a ladder no "
                         "declaration governs is a report about nothing (D-2680)")
    path = REPO / ladder
    if not path.is_file():
        raise SystemExit("FAIL-CLOSED (C16): the declared ladder " + ladder + " does not exist on disk - the "
                         "collector would otherwise report an empty ladder as a clean one (D-405)")
    lines = parse(path.read_text(encoding="utf-8"), recipe)
    if not lines:
        raise SystemExit("FAIL-CLOSED (C16): recipe " + recipe + " in the declared ladder " + ladder + " has no "
                         "declaring line - an empty scan is not a clean scan (D-405/D-2680)")
    dups = duplicate_declaring_lines(lines)
    if dups:
        raise SystemExit(duplicated_refusal(recipe, ladder, dups))
    return lines


def run_lines(lines: list[str], quiet: bool = False) -> tuple[int, list[Fault], list[tuple[str, float]]]:
    """RUN every line as written; return (worst tri-state code, every fault with its own rc and seconds, and the
    per-line seconds of EVERY line in order).

    The line's own text carries its guard, so the collector never decides what a rail MEANT - it reports what the
    ladder DID. Never short-circuits: a fault is recorded and the scan continues, which is the whole rule. The
    third return is the cost of EVERY line, not only the red ones: a slow rail is usually a GREEN line, and a
    declared slow-rail exclusion list (D-3263 F2) is grounded in the green lines' measured cost, which the old
    `faults`-only shape discarded (green timings were printed and dropped).
    """
    worst, faults, timings = EXIT_CLEAN, [], []
    env = child_env()
    for line in lines:
        t0 = time.monotonic()
        p = subprocess.run(line, shell=True, cwd=str(REPO), capture_output=True, text=True, env=env)
        dt = time.monotonic() - t0
        timings.append((line, dt))
        if not quiet:
            sys.stdout.write(p.stdout)
            sys.stderr.write(p.stderr)
        rc = p.returncode
        if rc:
            faults.append((line, rc, dt))
            if rc == EXIT_OWED and worst == EXIT_CLEAN:
                worst = EXIT_OWED
            elif rc != EXIT_OWED:
                worst = EXIT_FATAL
            if not quiet:
                print("  FAULT rc=" + str(rc) + " after " + f"{dt:.1f}" + "s: " + line, flush=True)
        elif not quiet:
            print("  ok   " + f"{dt:6.1f}" + "s " + line, flush=True)
    return worst, faults, timings


# --------------------------------------------------------------------- receipt (D-2983)
def receipt_declaration() -> dict:
    """The receipt's ONE declared home: path, recipe and age budget, read from config/rail_registry.yaml.

    NO KEY IS DEFAULTED IN CODE (D-2644/C12): a home or a budget invented here would be a setting living in
    THIS file instead of in the declaration, so a missing key is REFUSED, never filled in (C16).
    """
    doc = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    block = doc.get("ladder_receipt")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml declares no ladder_receipt block - a "
                         "recorded verdict with no declared home is a file nobody accounts for (D-2983/D-405)")
    missing = [key for key in ("path", "recipe", "max_age_hours") if block.get(key) in (None, "")]
    if missing:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#ladder_receipt declares no "
                         + ", ".join(missing) + " - where the receipt lives, which recipe it is a verdict "
                         "about and how long it stays evidence are DECLARED values, never code defaults "
                         "(D-2644/D-2983)")
    return block


def tier_doc(doc: dict) -> tuple[dict[str, float], dict[str, str]]:
    """PURE: the declared tier boundary as `({deep rail: seconds}, {always rail: why})`, or a NAMED refusal.

    T-447 / D-2983. A fast scan may SKIP a declared deep rail; it may never skip a rail whose absence would make
    the fast scan a licence instead of a reading, so `always` is subtracted here rather than left to the author of
    a line.

    WHAT IS NOT HERE, AND WHY (MEASURED 2026-11-16). The existence check ("every declared rail must EXIST") used to
    live in this function, and it made the function a pure parser that judged a TREE. That is not a style point:
    `config/rail_mutations.yaml#fixture` copies `scripts`, `config` and `tools/r5_fixture_items` and never `pipeline`,
    and four of this file's own mutations run `--selftest` as their oracle - so the moment the live control below
    asserted that the boundary resolves against the tree, those four baselines read "already red" and the rules they
    exist to prove became UNPROVABLE, in a sandbox that is BY CONSTRUCTION a partial copy of the repository. A
    control that demands the sandbox be the host is the same defect as a control that speaks about a version the
    host never had (D-3526 clause 6). The refusal therefore stays, unchanged in wording, in `tier_declaration()` -
    the IMPURE edge that owns the root - where a real scan meets it, and `ghost_rails()` holds the pure half.
    """
    block = doc.get("tiers")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml declares no tiers block, so a fast scan "
                         "has no declared boundary - a tier inferred in code is a second home for "
                         "\"which rails matter\" (T-447/C12)")
    deep: dict[str, float] = {}
    always: dict[str, str] = {}
    fast_budget({"tiers": block})
    for kind, _into in (("deep", deep), ("always", always)):
        rows = block.get(kind)
        if not isinstance(rows, list) or not rows:
            raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers." + kind + " is missing or empty "
                             "- an empty " + kind + " list would make the tier boundary vacuous (D-2644/T-447)")
        for row in rows:
            rail = str((row or {}).get("rail") or "")
            if not rail:
                raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers." + kind + " carries a row "
                                 "with no rail - a skip list entry that names nothing skips nothing (T-447)")
            if kind == "always":
                always[rail] = str((row or {}).get("why") or "")
                if not always[rail]:
                    raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers.always admits " + rail
                                     + " with no reason - an exception without an argument is an edit, not a "
                                     "judgement (T-447)")
            else:
                seconds = (row or {}).get("seconds")
                if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
                    raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers.deep admits " + rail
                                     + " with no measured seconds - the number is the EVIDENCE the cut was drawn "
                                     "on, and a skip without its evidence cannot be re-argued (T-447/D-3273)")
                deep[rail] = float(seconds)
    overlap = sorted(set(deep) & set(always))
    if overlap:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers admits " + ", ".join(overlap)
                         + " as BOTH deep and always - one rail, one verdict; an overlap is a boundary that "
                         "depends on which list is read first (T-447/D-2646)")
    return deep, always


def ghost_rails(deep: dict[str, float], always: dict[str, str], root: pathlib.Path) -> list[str]:
    """PURE: the declared boundary entries that do NOT resolve to a real file under `root`, sorted.

    T-447/D-405: a typo in a skip list is a rail that silently stops running, which is the one failure mode a fast
    path introduces - so the list must be checked. The check takes its ROOT as an argument rather than reading the
    repository, so a control can drive it with a known answer and a sandbox can answer honestly (see `tier_doc`).
    """
    return sorted(rail for rail in list(deep) + list(always) if not (root / rail).is_file())


def fast_budget(doc: dict) -> float:
    """PURE: the interactive tier's DECLARED wall-clock budget, or a NAMED refusal (T-447 clause 2).

    A tier with no declared budget cannot be said to COMPLETE inside one, and that completion is the whole claim:
    without a number, "the fast scan is affordable" is an impression that decays silently as rails grow.
    """
    block = doc.get("tiers") if isinstance(doc, dict) else None
    budget = (block or {}).get("fast_budget_seconds")
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or budget <= 0:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers declares no usable "
                         "fast_budget_seconds - a tier with no declared wall-clock budget cannot be said to "
                         "COMPLETE inside one, which is the whole claim T-447 makes")
    return float(budget)


def tier_declaration() -> tuple[dict[str, float], dict[str, str]]:
    """The IMPURE edge: read the declared registry and hand the pure reader its document."""
    try:
        doc = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as err:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml cannot be read (" + str(err) + "), so no "
                         "tier boundary can be known - an unreadable boundary is not an absent one (T-447)") from err
    return declared_boundary(doc, REPO)


def declared_boundary(doc: dict, root: pathlib.Path) -> tuple[dict[str, float], dict[str, str]]:
    """PURE given (doc, root): the declared tier boundary, or a NAMED refusal naming the rail that is absent.

    T-447/D-405. The composition lives HERE rather than inside `tier_declaration()` so that the refusal has a
    control that is SEEN to fire: the ROOT is a parameter, so a known-answer declaration and a temporary root can
    drive both directions without a test needing to be the live repository (BUG-492 - a rule never seen to refuse
    is a comment).
    """
    deep, always = tier_doc(doc)
    missing = ghost_rails(deep, always, root)
    if missing:
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#tiers names " + ", ".join(missing)
                         + ", which does not exist - a typo in a skip list is a rail that silently stops "
                         "running, which is the one failure a fast path introduces (D-405/T-447)")
    return deep, always


def names_rail(line: str, rail: str) -> bool:
    """Does this declaring line invoke `rail`? PURE, and BOUNDARY-AWARE: `check_tests.py` must not match
    `check_tests_extra.py`, because a substring rule would let a future rail inherit a skip it never asked for."""
    return re.search(re.escape(rail) + r"(?![\w.])", line) is not None


def tier_partition(lines: list[str], deep: dict[str, float],
                   always: dict[str, str]) -> tuple[list[str], list[tuple[str, str, float]]]:
    """Split a recipe's declaring lines into (RUN, SKIPPED) for a FAST scan. PURE, so a control can drive it.

    A line is DEEP when it names a deep rail and no always-rail: the always list WINS, because the only reason to
    be on it is that skipping it would make the fast scan a licence. Order is preserved on both sides - the fast
    scan runs the ladder in the ladder's own order, so a reader diffing two runs sees the same sequence.
    """
    run: list[str] = []
    skipped: list[tuple[str, str, float]] = []
    for line in lines:
        if any(names_rail(line, rail) for rail in always):
            run.append(line)
            continue
        hit = next((rail for rail in deep if names_rail(line, rail)), "")
        if hit:
            skipped.append((line, hit, deep[hit]))
            continue
        run.append(line)
    return run, skipped


def receipt_path(tier: str = "all") -> pathlib.Path:
    """Where THIS clone records its last scan OF THIS TIER: the declared path, resolved against the repository.

    T-447: TWO PATHS, TWO CLAIMS. A fast record must never land on the full one, or the first use of the fast door
    would replace the only whole-set measurement with a record that cannot discharge it (see the declaration).
    """
    block = receipt_declaration()
    key = "path" if tier == "all" else "fast_path"
    value = block.get(key)
    if value in (None, ""):
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#ladder_receipt declares no " + key
                         + " - a tier whose record has no declared home cannot be told apart from the whole-set "
                         "verdict, which is the confusion T-447 exists to prevent")
    return REPO / str(value)


def file_sha16(path: pathlib.Path) -> str:
    """The first 16 hex chars of a file's sha256, or "absent" when it is not there (BUG-1257).

    THE SAME SPELLING as scripts/lib/write_guard.sha16, deliberately: the receipt's by-product rows sit beside
    write_guard's own `pre_sha16`/`post_sha16` journal fields, and two spellings of "the digest of these bytes"
    would make a reader compare a truncated hex to a full one. A missing file is named, never hashed as empty -
    "absent" and "empty" are different states and E3B0C44298FC1C14 is a real digest.
    """
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    except OSError:
        return "absent"


def by_products_declaration() -> list[dict]:
    """The TRACKED paths this scan's own rails may legitimately rewrite, as DECLARED in the rail registry (D-3315).

    An ABSENT key returns an EMPTY list, which is the pre-D-3315 rule exactly: nothing is excused, and every
    tracked difference at the close still gates. This is the one place a code default would be fatal, so it is
    named here rather than left implicit - the default IS the fail-closed rule, not a convenience.

    Each row must NAME a path and say WHY, and no row may be a pattern: a glob or a directory would let a future
    writer dirty the tree without anyone writing its name down - a by-product set that grows by itself (D-3191).
    """
    block = receipt_declaration().get("by_products")
    if block is None:
        return []
    if not isinstance(block, list):
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#ladder_receipt.by_products is not a list - "
                         "a by-product set must be an explicit, reviewable set of NAMED paths (D-3315)")
    declared_rows: list[dict] = []
    for position, row in enumerate(block):
        if not isinstance(row, dict):
            raise SystemExit("FAIL-CLOSED (C16): by_products[" + str(position) + "] is not a mapping - every "
                             "by-product must carry its path AND the reason it is a by-product (D-3315)")
        path = str(row.get("path") or "").strip()
        why = str(row.get("why") or "").strip()
        if not path or not why:
            raise SystemExit("FAIL-CLOSED (C16): by_products[" + str(position) + "] declares no "
                             + ("path" if not path else "why") + " - a by-product with no reason is an exception "
                             "nobody reads, and a by-product with no path excuses nothing (D-3315)")
        if any(ch in path for ch in "*?[") or path.endswith("/"):
            raise SystemExit("FAIL-CLOSED (C16): by_products declares the PATTERN '" + path + "' - a by-product "
                             "must be ONE NAMED file (D-3191): a glob would let a future writer dirty the tree "
                             "without anyone declaring it")
        declared_rows.append({"path": path, "why": why})
    return declared_rows


def by_product_ledger(opening: dict) -> list[dict]:
    """Each declared by-product ACCOUNTED for this scan: its declared reason, and its own before/after digest.

    The point of the digest pair is that the receipt does not say "dirtiness here is fine" - it says WHICH bytes
    changed (D-3273: the record may not be wider than the instrument). `changed` is derived, never assumed, and a
    declared path that did NOT move is still reported, because "declared but untouched" and "declared and
    rewritten" are different facts about the run.
    """
    before = opening.get("by_products") if isinstance(opening.get("by_products"), dict) else {}
    ledger: list[dict] = []
    for row in by_products_declaration():
        path = row["path"]
        post = file_sha16(REPO / path)
        pre = str(before.get(path) or "absent")
        ledger.append({"path": path, "why": row["why"], "pre_sha16": pre, "post_sha16": post,
                       "changed": pre != post})
    return ledger


def keep_awake_declaration() -> dict:
    """How a scan holds the machine awake, read from config/rail_registry.yaml#keep_awake (D-3313).

    A whole-set scan MEASURED 730.2 s on this host. A Mac that idle-sleeps mid-scan does not fail it: it SUSPENDS
    it, and the remaining rails resume against a clock, an engine and a worktree that all moved - a verdict with a
    hole in it that the receipt cannot see (D-3273). So the flags are DECLARED here and never spelled in this file
    (C12). A host whose registry predates the block gets an EMPTY declaration, which is reported as a NOTE rather
    than filled with a default: an assertion nobody declared is not an assertion this collector may claim.
    """
    if not CFG.is_file():
        return {}
    doc = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    block = doc.get("keep_awake")
    return block if isinstance(block, dict) else {}


def power_assertion(command: str | None = None, flags: list[str] | None = None,
                    absence: str = "note") -> tuple[object | None, str]:
    """Hold the machine awake for as long as THIS process lives; return (handle, a line to print).

    The release is the process's own exit (`-w <pid>`), not a cleanup step: MEASURED 2026-11-04, a killed
    process tree does not run its `finally`, so an assertion released only in `finally` can leak and pin the
    display awake for the rest of the day. A command that is not present is a DECLARED degradation: the returned
    line says the scan could not hold the line, so the risk is loud and never a silent absence (C16).

    Args:
        command: the executable to hold the assertion with. None/"" means the registry declared none.
        flags: the flags to pass it. Never defaulted here.
        absence: the declared disposition when the command is missing or undeclared ("note" | "fatal").

    Returns:
        (handle, message): the child to release at the end, or None, plus the one line the caller prints.
    """
    declared_flags = list(flags or [])
    wait_flag = "-w"
    block = keep_awake_declaration()
    if command is None and block:
        command = str(block.get("command") or "")
        declared_flags = [str(f) for f in (block.get("flags") or [])]
        wait_flag = str(block.get("wait_flag") or "")
    if not command or not declared_flags or not wait_flag:
        state = "fatal" if absence == "fatal" else "note"
        return None, ("FAIL-CLOSED (C16): a scan that cannot hold a power assertion may be SUSPENDED mid-verdict, "
                      "and config/rail_registry.yaml#keep_awake declares no command/flags/wait_flag (D-3313)"
                      if state == "fatal" else
                      "note ladder scan: NO power assertion held - config/rail_registry.yaml#keep_awake declares "
                      "none, so an idle sleep could suspend this scan mid-verdict (D-3313)")
    argv = [command, *declared_flags, wait_flag, str(os.getpid())]
    try:
        handle = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return None, ("note ladder scan: " + command + " could not start (" + type(exc).__name__ + ") - this scan "
                      "holds NO power assertion, so an idle sleep could suspend it mid-verdict (D-3313)")
    return handle, ("ladder scan: power assertion HELD (" + " ".join(argv) + ") - the scan cannot be suspended by "
                    "idle sleep (D-3313)")


def release_power_assertion(handle: object | None) -> None:
    """End the assertion at the END of a scan; a handle that is already gone is not an error (the scan still ran)."""
    if handle is None:
        return
    try:
        handle.terminate()  # type: ignore[attr-defined]
    except OSError:
        return


def ladder_text() -> str:
    """The declared ladder's BYTES - the ruler a whole-set verdict is a verdict about (D-404)."""
    ladder, _recipes = declared()
    path = REPO / ladder
    if not path.is_file():
        raise SystemExit("FAIL-CLOSED (C16): the declared ladder " + ladder + " does not exist on disk - a "
                         "receipt about a ladder nobody can read is a claim about nothing (D-405/D-2680)")
    return path.read_text(encoding="utf-8")


#: THE WHOLE-SET TIER, named once: `--tier all` is what a line must declare (or omit) to be an entry point that
#: collects a recipe in ONE run. `fast` exists so a partial scan can be taken and REPORTED (T-447), and a partial
#: scan is the opposite of the whole-set verdict, so the two must not be readable as the same entry point.
WHOLE_SET_TIER = "all"


def whole_set_entry(recipe: str, text: str) -> str:
    """The ladder's OWN entry point that collects a recipe in ONE run - DERIVED from the bytes, never restated.

    D-2680 gave the ladder a whole-set mode; nothing then required the ladder to HAVE an entry point that uses
    it, so the name lived in one comment and one argument. Here it is derived: the recipe whose declaring line
    invokes this script with --collect <recipe>. Returns "" when the ladder declares none - the remedy then says
    so, because a remedy naming a recipe the ladder does not declare is prose (D-405), and a whole-set mode
    nothing invokes is a control nothing runs (BUG-492).

    A LINE THAT NARROWS THE TIER IS NOT A WHOLE-SET ENTRY POINT (BUG-1574, MEASURED 2026-11-17): when T-447 added
    `health-fast` with `--collect health --tier fast`, this derivation matched BOTH recipes and the whole-set
    remedy became "run the whole set in ONE run: `just health-fast, health-full`" - i.e. it named a fast scan as
    the whole-set verdict, which is the one thing T-447 declared a fast scan can never be. The tier is read from
    the line, and only the whole-set tier (or its absence, which is the same default) qualifies.
    """
    pattern = re.compile(r"--collect\s+" + re.escape(recipe) + r"(?![-\w])")
    tier = re.compile(r"--tier\s+([-\w]+)")

    def whole(line: str) -> bool:
        """Does THIS declaring line collect the recipe over the whole set rather than one declared tier?"""
        if not pattern.search(line):
            return False
        found = tier.search(line)
        return found is None or found.group(1) == WHOLE_SET_TIER

    return ", ".join(name for name, lines in recipes_of(text) if any(whole(ln) for ln in lines))


def remedy_for(recipe: str, text: str) -> str:
    """The remedy a whole-set verdict owes: the DERIVED entry point, or the absence of one named as a fault."""
    entry = whole_set_entry(recipe, text)
    if entry:
        return "run the whole set in ONE run: `just " + entry + "`"
    return ("the ladder declares NO entry point that collects `" + recipe + "` in one run - that is itself a "
            "fault (a whole-set mode nothing invokes is a control nothing runs, BUG-492)")


def line_set_fingerprint(recipe: str, lines: list[str]) -> str:
    """sha16 over a recipe and its ORDERED declaring lines - the COVERAGE a recorded verdict is about (D-2982).

    The same defect the census paid for, one level down: a debt that ROTATES leaves a count untouched. A verdict
    taken over one ladder and compared to another ladder is that defect in the instrument that measures
    everything, and the fingerprint is derived from the lines the scan ITSELF runs, so there is no second census
    of the ladder (D-2642).
    """
    return hashlib.sha256("\n".join([recipe] + list(lines)).encode("utf-8")).hexdigest()[:16]


def age_hours(measured_at: Any, now: datetime) -> float | None:
    """How old a recorded scan is, or None when its timestamp is absent or unusable (never a silent 0)."""
    try:
        measured = datetime.fromisoformat(str(measured_at))
    except (TypeError, ValueError):
        return None
    if measured.tzinfo is None:
        measured = measured.replace(tzinfo=UTC)
    return (now - measured).total_seconds() / 3600.0


def scan_payload(recipe: str, lines: list[str], worst: int | None, faults: list[Fault], elapsed: float | None, *,
                 ladder: str, opening: dict, head_at_end: str, worktree: dict, now: datetime, state: str,
                 timings: list[tuple[str, float]] | None = None,
                 by_products: list[dict] | None = None,
                 tier: str = "all", skipped: list[str] | None = None) -> dict:
    """What ONE scan measured, as a record: the verdict, its coverage, ITS BYTES, its cost and its moments.

    PURE, so a control can drive it without running a ladder. The record IS the measurement - a receipt that can
    drift from the run it describes would be read as evidence, which is worse than no receipt at all.

    TWO MOMENTS, TWO ROLES (BUG-1010). `started_at` is when the scan BEGAN; `measured_at` is when this record was
    WRITTEN, and it is the one the declared age budget is applied to (INV-1), so the opening is named in a field
    of its own rather than by overloading one timestamp. `head_at_start` comes from `opening` and `head_at_end`
    from the close, and `state` says whether the run FINISHED: a record that cannot say it finished is not a
    verdict, whatever else it carries. `timings` is OPTIONAL: a caller that did not measure per-line cost records
    an EMPTY `line_seconds` list rather than inventing a cost it never took (C12/D-2644).

    `by_products` is OPTIONAL and EMPTY by default, which is the pre-D-3315 rule (D-3315/BUG-1257): the record
    carries the ledger of DECLARED by-products this scan may rewrite, each with its own before/after digest, and
    `worktree.modified_at_end` stays COMPLETE. The record reports everything git saw; `attribution()` is the one
    place that decides which of those differences may be read as a by-product. A record that pre-filtered its own
    dirtiness would be reporting its defence instead of its state.
    """
    opened = opening.get("worktree") or {}
    untracked_at_start = [str(p) for p in (opened.get("untracked") or [])]
    untracked_at_end = [str(p) for p in (worktree.get("untracked") or [])]
    return {
        "schema_version": RECEIPT_SCHEMA,
        "rail": SELF,
        "ladder": ladder,
        "recipe": recipe,
        "state": state,
        # WHICH INTERPRETER PRODUCED THE VERDICT (BUG-1212, MEASURED 2026-11-03). The same 215 declaring lines read
        # GREEN under one `python3` and rc=1 under another, because scripts/check_tests.py fails closed when the
        # RUNNING interpreter cannot import pytest and that rail uses `sys.executable` on purpose. The receipt
        # recorded neither, so the two runs were indistinguishable and the green one could not be reproduced: a
        # verdict that does not say what produced it is wider than its instrument (D-3273). This is the SUBJECT.
        "interpreter": {"path": sys.executable, "version": sys.version.split()[0]},
        "line_count": len(lines),
        #: T-447: WHICH TIER produced this record. `line_count` and the fingerprint stay over the WHOLE ladder, so
        #: a fast scan and a full scan of the same ladder are COMPARABLE - only this field may tell them apart.
        #: An absent tier reads as "all", which is what every record written before this field did.
        "tier": tier,
        "skipped_deep": list(skipped or []),
        "line_set_fingerprint": line_set_fingerprint(recipe, lines),
        "worst_rc": worst,
        "faults": [{"line": line, "rc": rc, "seconds": round(seconds, 1)} for line, rc, seconds in faults],
        # EVERY declaring line's cost, in order - the durable evidence a slow-rail exclusion list is derived from
        # (D-3263 F2). Green lines are the slow ones a smoke lane must exclude, and `faults` never carries them.
        "line_seconds": [{"line": line, "seconds": round(seconds, 1)} for line, seconds in (timings or [])],
        "elapsed_seconds": None if elapsed is None else round(elapsed, 1),
        "started_at": opening.get("started_at"),
        "measured_at": now.isoformat(timespec="seconds"),
        "head_at_start": str(opening.get("head") or ""),
        "head_at_end": head_at_end,
        "worktree": {
            "modified_at_start": [str(p) for p in (opened.get("modified") or [])],
            "modified_at_end": [str(p) for p in (worktree.get("modified") or [])],
            "untracked_at_start": untracked_at_start,
            # UNTRACKED AT END minus UNTRACKED AT START: these are the scan's own OUTPUTS (a rail mints an
            # evidence file), and they are kept apart from the opening reading on purpose - see attribution().
            "minted_during_scan": [p for p in untracked_at_end if p not in untracked_at_start],
            # D-3315/BUG-1257: the DECLARED by-products, each ACCOUNTED (pre/post digest) rather than excused.
            "by_products": [dict(row) for row in (by_products or [])],
        },
    }


def cleared(environ: dict[str, str] | None = None) -> dict[str, str]:
    """The environment git is run with: this process's, minus git's OWN overrides (GIT_OVERRIDES).

    BUG-527/BUG-568's class, and here it feeds a VERDICT. An inherited index or git dir is somebody else's
    repository: MEASURED on this clone 2026-10-25, an empty inherited GIT_INDEX_FILE made `git status --porcelain
    -uall` answer 3973 lines against 0, and `GIT_DIR` pointed at a decoy made git refuse to answer at all. Both
    readings now decide whether a green record may be believed, so both are taken through THIS worktree only.
    """
    source = dict(os.environ if environ is None else environ)
    for name in GIT_OVERRIDES:
        source.pop(name, None)
    return source


def _prepend_path(path: str, head: str) -> str:
    """`path` with `head` PREPENDED via the OS separator; `head == ""` returns `path` unchanged (idempotent).

    A pure helper so the prepend rule has ONE testable body (the selftest control below), not a line living
    inside a larger function that no control can reach.
    """
    return head + os.pathsep + path if head else path


def canonical_python_dir() -> str:
    """The directory of the canonical stage interpreter (config/pipeline_config.yaml#run.python_bin), or "".

    BUG-1000 (MEASURED 2026-10-29): a bare `python3` inside a rail inherits the CALLER's PATH, which drifted
    between shells (login zsh -> conda base, non-login -> framework 3.12). A whole-set scan run under a PARTIAL
    venv (.venv_laya) therefore faulted 5 rails deep on modules the pin HAS (mcp/pydantic/pytest/ruff). The pin is
    the same value scripts/resolve_python.sh proves (BUG-607), and it is config-managed (C12): this file names no
    path. An absent/empty/unreadable pin is "" - the caller then inherits its own PATH unchanged, never a guessed
    rewrite (C16: the wrong pin stays LOUD in the rail's own fault, it is not silently re-pointed).
    """
    try:
        doc = yaml.safe_load((REPO / "config/pipeline_config.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return ""
    pin = (doc.get("run") or {}).get("python_bin")
    return str(pathlib.Path(pin).parent) if pin else ""


def child_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """The environment a rail runs under: the caller's (or `base`), with the canonical interpreter's directory
    PREPENDED to PATH so a rail's bare `python3` resolves to the pin, not the caller's drift (BUG-1000). The
    prepend is idempotent - a justfile prefix and this injection compose without duplicating - and an unresolved
    pin leaves PATH untouched. `base` exists only so the selftest can prove the rule against a KNOWN path, not
    this clone's pin."""
    env = dict(os.environ if base is None else base)
    head = canonical_python_dir()
    if head:
        env["PATH"] = _prepend_path(env.get("PATH", ""), head)
    return env


def head_sha(environ: dict[str, str] | None = None) -> str:
    """git's own short answer for HEAD at the moment it is ASKED, or "" when git cannot answer (never a guess).

    An EMPTY answer is not a clean answer: attribution() REFUSES on it, because a verdict that names no bytes is
    a verdict about nothing (D-405/BUG-1018's class).
    """
    done = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(REPO), capture_output=True, text=True,
                          env=cleared(environ))
    return done.stdout.strip() if done.returncode == 0 else ""


def worktree_state(environ: dict[str, str] | None = None) -> dict[str, list[str]]:
    """The worktree as git sees it, with TRACKED changes and UNTRACKED files kept APART because they mean apart.

    `git status --porcelain` answers in two letters: `??` is a path git does not know, everything else is a
    TRACKED path that differs from the commit. attribution() turns on the distinction - a tracked difference means
    the bytes that ran are NOT the commit's, while an untracked path is a candidate input whose reach a status
    line cannot decide. An unanswerable read returns empty lists and is therefore NOT a clean reading; the caller
    asks head_sha() separately, and attribution() refuses when either reading is missing.
    """
    done = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=str(REPO), capture_output=True,
                          text=True, env=cleared(environ))
    if done.returncode != 0:
        return {"modified": [], "untracked": []}
    modified: list[str] = []
    untracked: list[str] = []
    for line in done.stdout.splitlines():
        if not line.strip():
            continue
        path = line[3:].strip() if len(line) > 3 else line.strip()
        (untracked if line.startswith("??") else modified).append(path)
    return {"modified": modified, "untracked": untracked}


def snapshot(now: datetime | None = None, environ: dict[str, str] | None = None) -> dict:
    """The state a scan is a measurement OF, read ONCE at its OPENING: the moment, the commit, the worktree.

    Each DECLARED by-product's digest is taken here as well (D-3315), because a by-product's "before" can only be
    read before the first rail runs: taking it at the close would hash the state the scan itself created and
    report `pre == post` about every by-product, which is the one reading that makes the accounting worthless.
    """
    return {"started_at": (now or datetime.now(UTC)).isoformat(timespec="seconds"),
            "head": head_sha(environ),
            "worktree": worktree_state(environ),
            "by_products": {row["path"]: file_sha16(REPO / row["path"]) for row in by_products_declaration()}}


def attribution(payload: dict) -> str:
    """WHY this record may not be read as a verdict about the bytes it names - "" when it may (BUG-1010).

    The claim is about a SET OF BYTES, and a commit names that set only while the worktree equals it. Three shapes
    break the equality, and each is NAMED rather than averaged into one boolean:
      * HEAD MOVED between the opening and the close - the bytes measured are neither commit's;
      * a TRACKED file differed from HEAD when the scan BEGAN - the scan ran code no commit contains;
      * a TRACKED file differed when it ENDED - something the scan ran rewrote the tree it was measuring;
      * no commit at all was named at one end - a verdict whose subject is missing (D-405).

    THE SHAPE IT DOES NOT GATE, named so it cannot be mistaken for coverage (D-3152 clause 4): a path that was
    UNTRACKED when the scan began. A status line cannot decide whether a rail imported it, and the alternative -
    gating on the record's own outputs - would mark every scan that mints an evidence file un-attributable, so the
    rule would be bypassed (D-3151). Both readings therefore TRAVEL in the record and are reported by
    uncommitted_note(); neither turns the verdict.

    A DECLARED BY-PRODUCT (D-3315/BUG-1257) is the same shape one rung down and is handled the same way: it is
    EXCLUDED from the gating set and REPORTED with its own pre/post digest. The exclusion is narrow by
    construction - the set is read off the record, every path in it is named in config/rail_registry.yaml, and
    anything not named still gates. MEASURED 2026-11-04: without this, EVERY green whole-set scan was
    un-attributable, because the rails' own selftests append a receipt row to governance/MUTATION_JOURNAL.jsonl;
    the refusal then printed a remedy ("re-measure on a clean tree") that no clean-tree scan can satisfy.
    """
    start = str(payload.get("head_at_start") or "")
    end = str(payload.get("head_at_end") or "")
    if not start or not end:
        return ("it names no commit (" + ("start" if not start else "end")
                + " reading empty), and a verdict that cannot name its bytes is a verdict about nothing")
    if start != end:
        return ("HEAD MOVED while the rails ran (" + start + " -> " + end + "), so the bytes measured are neither "
                "commit's - the scan spans a commit and no single byte set")
    worktree = payload.get("worktree") or {}
    excused = {str(row.get("path") or "") for row in (worktree.get("by_products") or []) if isinstance(row, dict)}
    for field, when in (("modified_at_start", "when the scan BEGAN"), ("modified_at_end", "when it ENDED")):
        dirty = [str(p) for p in (worktree.get(field) or []) if str(p) not in excused]
        if dirty:
            named = ", ".join(dirty[:PATHS_NAMED])
            if len(dirty) > PATHS_NAMED:
                named += ", +" + str(len(dirty) - PATHS_NAMED) + " more"
            return (str(len(dirty)) + " TRACKED file(s) differed from " + end + " " + when + " (" + named
                    + "), so the scan ran code that commit does not contain")
    return ""


def uncommitted_note(payload: dict) -> str:
    """What the record saw that git did not know, as a NOTE: reported, never gating (D-3151, see attribution()).

    `minted_during_scan` is the scan's own output and `untracked_at_start` is state the run inherited; both are
    counted here so a reader can see that a green verdict was taken on an impure tree WITHOUT the rule turning
    every artefact-producing scan un-attributable.

    A declared by-product that MOVED is named here WITH its digest pair (D-3315/BUG-1257). This line is what makes
    the exclusion falsifiable: a reader who doubts the accounting can re-hash the file and compare, and a by-product
    that was declared but did NOT move is left out of the note rather than reported as if it had been touched.
    """
    worktree = payload.get("worktree") or {}
    before = len(worktree.get("untracked_at_start") or [])
    minted = len(worktree.get("minted_during_scan") or [])
    moved = [row for row in (worktree.get("by_products") or []) if isinstance(row, dict) and row.get("changed")]
    products = ([] if not moved else
                [str(len(moved)) + " declared by-product(s) changed (" + ", ".join(
                    str(row.get("path")) + " " + str(row.get("pre_sha16")) + "->" + str(row.get("post_sha16"))
                    for row in moved) + ")"])
    parts = ([] if not before else [str(before) + " file(s) untracked at start"]) \
        + ([] if not minted else [str(minted) + " minted during the scan"]) + products
    return ("; " + ", ".join(parts)) if parts else ""


def head_moved_note(payload: dict, current_head: str) -> str:
    """The NOTE that the tree has moved since the scan - "" when it has not (T-204, D-3152 clause 4).

    A green receipt naming `head_at_end = c49f618` is TRUE about the bytes it ran even after a
    documentation-only commit moves the tree to `fa913db`, but a reader cannot tell from the message whether
    "head c49f618" means "still here" or "left behind". This clause names BOTH when they differ, and says
    NOTHING when they agree (a message that always adds it is noise the eye learns to skip). It is a NOTE,
    never a gate: the rc is unchanged, because forcing a 17-minute rescan after every documentation commit is
    a discipline nobody keeps (D-3151).
    """
    end = str(payload.get("head_at_end") or "")
    current = str(current_head or "")
    if not end or not current or end == current:
        return ""
    return ", measured at " + end + ", the tree now stands at " + current


def cross_recipe_refusal(existing: dict | None, recipe: str) -> str:
    """Why writing a `recipe` record may NOT replace `existing` - "" when it may (BUG-1021).

    The receipt has ONE declared home (config/rail_registry.yaml#ladder_receipt.path) and the recipe it records
    is part of its SUBJECT: `--collect health-deep` writing over a `health` verdict destroys a green whole-set
    measurement and says nothing until the NEXT reader asks (BUG-1021). The refusal fires at WRITE time and
    names both recipes. A same-recipe rewrite is ALLOWED - the ledger is meant to be replaced, so a killed
    `health` run is recovered by re-running `health`; a rule that refuses both is not a rule (BUG-492). A record
    with no readable recipe is treated as absent (the writer must not brick the ladder over recoverable runtime
    state; the strict reader reports the corrupt record separately).
    """
    if not isinstance(existing, dict):
        return ""
    prior = str(existing.get("recipe") or "")
    if not prior or prior == recipe:
        return ""
    return ("a `" + prior + "` record already stands here; refusing to replace it with a `" + recipe
            + "` scan - re-run `--collect " + prior + "` to completion, or remove the record first")


def write_record(payload: dict, tier: str = "all") -> pathlib.Path:
    """Write the record crash-safely (C6): tempfile -> fsync -> os.replace, or REFUSE loudly (never a silent loss).

    A cross-recipe replace is REFUSED before the write (BUG-1021): the receipt's recipe is part of its subject,
    so a deep scan may not destroy a whole-set verdict by occupying its one home. T-447 adds the SAME discipline
    one axis over: each TIER has its own declared home, so a fast record can never occupy the full-scan record.
    """
    path = receipt_path(tier)
    existing: dict | None = None
    if path.is_file():
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
            existing = parsed if isinstance(parsed, dict) else None
        except (OSError, ValueError):
            existing = None  # unreadable carries no recipe to compare; the strict reader reports it separately
    refusal = cross_recipe_refusal(existing, str(payload.get("recipe") or ""))
    if refusal:
        raise SystemExit("FAIL-CLOSED (C16): " + refusal + " (record home " + str(path.relative_to(REPO))
                         + " - one home must serve one recipe, BUG-1021)")
    text = json.dumps(payload, indent=1, sort_keys=True) + "\n"
    try:
        handle, tmp = tempfile.mkstemp(dir=str(path.parent), prefix="." + path.name + ".", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        #: READ THE RESULT BACK (C6, and the MISSING HALF this writer had - MEASURED 2026-11-16 by an R5 draw that
        #: refused to approve: "`write_record` ... does not re-read the file to confirm the contents"). The declared
        #: helper (write_guard.write_document) already does this, so this writer was the one path in the ladder
        #: whose success was unverified: tempfile+fsync+replace proves the BYTES ARRIVED SOMEWHERE, never that they
        #: are the bytes the verdict was made of. A receipt that differs from its payload is worse than no receipt,
        #: because --receipt-check would answer a question about a scan nobody ran (D-3273/D-2983).
        if path.read_text(encoding="utf-8") != text:
            raise SystemExit("FAIL-CLOSED (C16): the ladder's receipt at " + str(path.relative_to(REPO))
                             + " does not read back the bytes that were written - the recorded verdict is not the "
                             "verdict measured, so it is refused rather than trusted (C6/D-2983)")
    except OSError as err:
        raise SystemExit("FAIL-CLOSED (C16): the ladder's receipt could not be written to " + str(path) + " ("
                         + str(err) + ") - a whole-set verdict nobody records is a verdict reasoned about from "
                         "memory, which is how BUG-759 went unnoticed (D-2983)") from err
    #: T-447 (2026-11-17): THE TRACKED MIRROR, appended by the SAME act that lands the receipt or by neither. The
    #: working record above lives in a gitignored temp/ path, so `rm temp/ladder_receipt*.json` could turn a
    #: RECORDED RED into an owner-owed UNKNOWN that several ladder lines tolerate - a verdict bought by `rm`
    #: (BUG-1508). One compact row keeps the CLAIM in a tracked, append-only ledger; the verbose per-line detail
    #: stays here, where it belongs. Appended AFTER the read-back, because a row describing a receipt that never
    #: landed would be evidence for an act that did not happen.
    append_journal(payload)
    return path


def journal_path() -> pathlib.Path:
    """The TRACKED, append-only home of every scan record, READ from its declared cell and never defaulted.

    NO DEFAULT (C16/D-2644): a scan that quietly skipped the journal would leave the tree with no evidence it can
    keep, and the whole point of the cell is that its absence is REFUSED instead of absorbed.
    """
    block = receipt_declaration()
    value = block.get("journal")
    if value in (None, ""):
        raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#ladder_receipt declares no journal - the "
                         "scan's evidence would live only in a gitignored temp/ file, where DELETING a red record "
                         "converts a measured fault into an owner-owed silence (BUG-1508/T-447)")
    return REPO / str(value)


def journal_row(payload: dict) -> dict:
    """PURE: the COMPACT, tracked projection of one scan record (T-447). Never the whole receipt, and why.

    `line_seconds` carries every declaring line's full text, so a receipt is ~82 KB; appending THAT per scan would
    grow a tracked file by about a megabyte a week for detail the receipt already holds while it exists. What has
    to SURVIVE DELETION is the claim: which tier, which recipe, which moment, which ladder (fingerprint and line
    count), which commit, how it ended, and HOW MANY faults. Per-rail freshness is then a JOIN against the
    DECLARED tiers - a full scan covers every declared line by construction and a fast scan covers all but the
    declared deep set - so coverage is a property of the TIER and never a list restated on every row.
    """
    faults = [f for f in (payload.get("faults") or []) if isinstance(f, dict)]
    return {
        "schema_version": str(payload.get("schema_version") or ""),
        "rail": str(payload.get("rail") or SELF),
        "recipe": str(payload.get("recipe") or ""),
        "tier": str(payload.get("tier") or "all"),
        "state": str(payload.get("state") or ""),
        "started_at": payload.get("started_at"),
        "measured_at": payload.get("measured_at"),
        "head_at_start": str(payload.get("head_at_start") or ""),
        "head_at_end": str(payload.get("head_at_end") or ""),
        "line_count": int(payload.get("line_count") or 0),
        "line_set_fingerprint": str(payload.get("line_set_fingerprint") or ""),
        "skipped_deep": len(payload.get("skipped_deep") or []),
        "elapsed_seconds": payload.get("elapsed_seconds"),
        "worst_rc": payload.get("worst_rc"),
        "fault_count": len(faults),
    }


def append_journal(payload: dict) -> pathlib.Path:
    """APPEND this scan's row to the tracked journal, suffix-only, through the declared emitter (C6/D-2685).

    A journal that cannot be written is FATAL and not a warning: the receipt has already landed, so the pair of
    writes is incomplete and the only evidence left would be the one that can be deleted.
    """
    from lib import (
        write_guard,  # noqa: PLC0415 - the emitter is imported where it is used, as the plans are
    )

    path = journal_path()
    row = json.dumps(journal_row(payload), sort_keys=True)
    try:
        write_guard.append_lines(path, [row], writer="scripts/" + SELF)
    except SystemExit:
        raise
    except OSError as err:
        raise SystemExit("FAIL-CLOSED (C16): the scan record could not be appended to "
                         + str(path.relative_to(REPO)) + " (" + str(err) + ") - the tracked evidence and the "
                         "receipt are written by one act or the verdict rests on the file that can be deleted "
                         "(T-447/BUG-1508)") from err
    return path


def opening_payload(recipe: str, lines: list[str], opening: dict, tier: str = "all") -> dict:
    """PURE: the OPEN record for a scan of THIS tier - the payload that must land on THIS tier's home.

    MEASURED 2026-11-16, and it cost the whole-set door its only reading: the OPEN record carried NO tier and was
    written with `write_record`'s `tier="all"` DEFAULT, while the FINISH record carried the scan's own tier. So one
    `just health-fast` wrote "state=running, tier=all" onto the WHOLE-SET home and closed on the FAST home - the
    full door then read UNKNOWN ("a scan BEGAN and never recorded a finish") and could not be cleared except by a
    1,219 s full scan. That is precisely the failure T-447 exists to prevent, one writer over from where the
    declaration was applied: two paths, two claims, and the claim belongs to the PAIR of writes, not to the finish.
    """
    ladder, _recipes = declared()
    return scan_payload(recipe, lines, None, [], None, ladder=ladder, opening=opening, head_at_end="",
                        worktree={}, now=datetime.now(UTC), state="running", timings=[], tier=tier)


def record_open(recipe: str, lines: list[str], opening: dict, tier: str = "all") -> pathlib.Path:
    """Record that a scan has BEGUN, BEFORE the first rail, so a killed scan is a NAMED state (BUG-1010).

    MEASURED 2026-10-25: a detached whole-set scan reached rail ~180 of 194 and vanished - no traceback, no crash
    report, the receipt untouched - leaving a tree indistinguishable from one never scanned. `worst_rc` is None
    and never 0 here, so even a reader that ignored `state` cannot read a half-run as green.

    `tier` reaches BOTH the payload and the home (BUG-1533): the two halves of one scan must agree about which
    claim they are part of, or the record opens a claim on one door and closes it on another.
    """
    return write_record(opening_payload(recipe, lines, opening, tier=tier), tier=tier)


def record_scan(recipe: str, lines: list[str], worst: int, faults: list[Fault], elapsed: float, *,
                opening: dict, environ: dict[str, str] | None = None,
                timings: list[tuple[str, float]] | None = None,
                tier: str = "all", skipped: list[str] | None = None) -> pathlib.Path:
    """Record what this run measured. Crash-safe (C6), and written for a RED ladder too: a red is a measurement.

    `opening` is REQUIRED, not defaulted: a record whose opening was invented at the close would name a moment
    and a commit it never read, which is the defect this parameter exists to end (D-3152 clause 2). `timings`
    carries every declaring line's measured seconds, so the record persists the per-line cost a slow-rail
    exclusion list is derived from (D-3263 F2) - `None` is tolerated here (a caller may not have measured), and
    the payload records an empty list rather than inventing a cost (C12/D-2644).
    """
    ladder, recipes = declared()
    payload = scan_payload(recipe, lines, worst, faults, elapsed, ladder=ladder, opening=opening,
                           head_at_end=head_sha(environ), worktree=worktree_state(environ),
                           now=datetime.now(UTC), state="finished", timings=timings or [],
                           by_products=by_product_ledger(opening), tier=tier, skipped=skipped)
    return write_record(payload, tier=tier)


def recorded_scan() -> tuple[dict | None, str]:
    """The recorded scan, or (None, why not). An unreadable record is a REPORTED condition, never an abort.

    The banner reads this BEFORE any rail runs, so raising here would hide the whole ladder - the very defect
    (BUG-759) this record exists to end. The fail-closed reading is the LAST line of the recipe instead.
    """
    path = receipt_path()
    shown = str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)
    if not path.is_file():
        return None, "no full scan is recorded at " + shown
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        return None, "the recorded receipt " + shown + " cannot be read (" + str(err) + ")"
    if not isinstance(payload, dict):
        return None, "the recorded receipt " + shown + " is not an object"
    return payload, ""


def receipt_verdict(payload: Any, fingerprint: str, line_count: int, *, recipe: str, now: datetime,
                    max_age_hours: float, absent: str = "", remedy: str = "",
                    current_head: str = "") -> tuple[int, str]:
    """PURE: what a recorded full scan is evidence FOR, at THIS moment, about THIS ladder (D-2983/BUG-759).

    Three answers, in the tri-state the ladder already speaks (BUG-457):
      0 the whole ladder was MEASURED GREEN under exactly this coverage;
      1 a red is RECORDED under exactly this coverage - a measured fault may not go quiet (C16);
      2 UNKNOWN - never measured here, measured against a DIFFERENT ladder, or older than the declared budget.
        Owner-owed and loud, never fatal: only a full scan can clear it, and "unknown" is not "clean".
    """
    tail = ("; " + remedy) if remedy else ""
    if not isinstance(payload, dict):
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: "
                           + (absent or "no full scan is recorded on this machine")
                           + " - a prefix report is not a verdict (BUG-573)" + tail)
    # WHICH BYTES, before WHICH LADDER (BUG-1010): a record that cannot say it FINISHED is not a verdict about
    # anything, and both shapes are NAMED - a scan still running or killed, and a record written by a collector
    # younger than this rule, which had no field in which to say it.
    state = str(payload.get("state") or "")
    if state == "running":
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: a scan BEGAN at "
                           + str(payload.get("started_at") or "an unrecorded moment") + " and never recorded a "
                           "finish, so it was killed or is still running - a half-run is not a verdict (BUG-1010)"
                           + tail)
    if state != "finished":
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: the recorded scan cannot "
                           "say it FINISHED (schema " + str(payload.get("schema_version") or "?")
                           + " carries no state) - a record that cannot say it finished is not a verdict "
                           "(BUG-1010)" + tail)
    #: T-447: A FAST SCAN IS A READING, NOT THE WHOLE-SET VERDICT. Absent reads as "all" - that is what every
    #: record written before the field existed did - so this refusal can only ever fire on a record that NAMES its
    #: narrower tier, which is the only record that could otherwise pass itself off as the full claim.
    recorded_tier = str(payload.get("tier") or "all")
    if recorded_tier != "all":
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: the recorded scan ran at "
                           "tier " + recorded_tier + " and skipped " + str(len(payload.get("skipped_deep") or []))
                           + " declared deep rail(s) - a fast scan is a READING of the ladder and never the "
                           "whole-set verdict, and this is the line that stops a fast path from satisfying the "
                           "full-scan obligation (T-447/D-2983)" + tail)
    recorded = str(payload.get("line_set_fingerprint") or "")
    if recorded != fingerprint:
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: the ladder CHANGED "
                           "since the recorded scan (" + str(payload.get("line_count")) + " -> " + str(line_count)
                           + " declaring line(s), " + (recorded or "<none>") + " -> " + fingerprint + ") - a "
                           "verdict is a claim about the ladder at the MOMENT OF MEASUREMENT (D-2660)" + tail)
    age = age_hours(payload.get("measured_at"), now)
    if age is None:
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: the recorded scan "
                           "carries no usable measured_at, and a record with no moment cannot be aged" + tail)
    if age > max_age_hours:
        return EXIT_OWED, ("the WHOLE-SET fault set of `just " + recipe + "` is UNKNOWN: the last full scan is "
                           + f"{age:.1f}" + "h old, beyond the declared " + f"{max_age_hours:.0f}" + "h budget"
                           + tail)
    if payload.get("faults"):
        recorded_faults = payload.get("faults") or []
        named = "; ".join(str(one.get("line")) for one in recorded_faults if isinstance(one, dict))
        return EXIT_FATAL, ("a red is RECORDED for `just " + recipe + "` under exactly this coverage: "
                            + str(len(recorded_faults)) + " fault(s) measured " + f"{age:.1f}" + "h ago ("
                            + named + ") - a measured fault may not go quiet (C16)" + tail)
    # A RECORDED RED OUTRANKS UNATTRIBUTABILITY, and the order is the point: an unattributable scan that measured
    # a fault still MEASURED it, so reporting provenance first would soften a red into "unknown" - C16 inverted.
    why = attribution(payload)
    if why:
        return EXIT_OWED, ("the whole ladder `just " + recipe + "` recorded no fault, but the record may not be "
                           "read as a verdict about a commit: " + why + " - re-measure on a clean tree"
                           + tail)
    return EXIT_CLEAN, ("the whole ladder `just " + recipe + "` was MEASURED GREEN under exactly this "
                        + str(line_count) + " declaring line(s) " + f"{age:.1f}" + "h ago (fingerprint "
                        + fingerprint + ", head " + str(payload.get("head_at_end") or "?")
                        + head_moved_note(payload, current_head)
                        + uncommitted_note(payload) + ")")


def receipt_lines(*, strict: bool) -> tuple[int, list[str]]:
    """The recorded whole-set verdict, as (tri-state rc, the lines to print).

    strict=False is the BANNER reading: it stands BEFORE every rail, so it may not abort - an unresolvable
    record is REPORTED as UNKNOWN instead, because an abort there would hide the ladder it exists to declare
    (that is BUG-759's mechanism). strict=True is the recipe's LAST line, where a broken DECLARATION is a defect
    (1 FATAL) while an absent, changed or stale RECORD stays owner-owed (2): only a full scan can clear that.
    """
    try:
        block = receipt_declaration()
        recipe = str(block["recipe"])
        lines = body(recipe)
        text = ladder_text()
        budget = block["max_age_hours"]
        if isinstance(budget, bool) or not isinstance(budget, (int, float)):
            raise SystemExit("FAIL-CLOSED (C16): config/rail_registry.yaml#ladder_receipt.max_age_hours is not a "
                             "number (" + repr(budget) + ") - an age budget that cannot be read is not a budget "
                             "(D-2983)")
        max_age = float(budget)
        payload, absent = recorded_scan()
        remedy = remedy_for(recipe, text)
    except SystemExit as err:
        if strict:
            raise
        return EXIT_OWED, ["ladder receipt: UNKNOWN - " + str(err)]
    rc, message = receipt_verdict(payload, line_set_fingerprint(recipe, lines), len(lines), recipe=recipe,
                                  now=datetime.now(UTC), max_age_hours=max_age, absent=absent,
                                  remedy=remedy, current_head=head_sha())
    return rc, ["ladder receipt: " + message]


def narrowing(recipe: str) -> str:
    """The ONE sentence that reports how the shell census narrows a recipe - empty when nothing is excluded.

    BUG-1008: an exclusion that is not reported is a blind spot; this sentence is its receipt. It is emitted by
    BOTH modes (the banner and the scan) so the count a reader sees before the run is the count the run honoured.
    """
    excluded = uncollectable(recipe)
    if not excluded:
        return ""
    return (" | " + str(len(excluded)) + " line(s) carry just-TEMPLATE syntax, so the LADDER runs them and the "
            "shell census excludes them BY DECLARATION (BUG-1008)")


def banner(recipe: str, full: str) -> int:
    """Declare the ladder's own shape, in the ladder's own units, before any rail can abort the recipe.

    `full` is the recipe that measures the WHOLE set, so it is not decoration: without it the banner can only say
    "a red line hides the rest" and cannot say what to run instead. MEASURED 2026-10-25: `--banner health` with no
    `--full` raised `TypeError: can only concatenate str (not "NoneType") to str` AFTER printing the first line, so
    a hand-run of a declared mode produced a traceback - a crash reports nothing about the tree and reads as a
    broken rail (C16/D-3150). It now REFUSES with the exact argument that fixes it.
    """
    if not full:
        raise SystemExit("FAIL-CLOSED (ladder): --banner <recipe> also needs --full <whole-set recipe> - the banner"
                         " names the run that measures EVERY fault, and a banner that cannot name it is decoration."
                         " Try: python3 scripts/run_ladder.py --banner health --full health-full")
    lines = body(recipe)
    hard = [ln for ln in lines if "exit 1" in ln]
    print("ladder scan: `just " + recipe + "` reports a PREFIX - it stops at the FIRST non-zero line, and "
          + str(len(lines)) + " declaring line(s) stand in it (" + str(len(hard)) + " declared a HARD gate), so a "
          "red line HIDES every line after it (BUG-573)." + narrowing(recipe))
    print("ladder scan: for EVERY fault of this ladder in ONE run use `just " + full + "` (D-2680).")
    # D-2983: the record is printed HERE, before any rail can abort - and it may never abort the recipe itself.
    _recorded_rc, messages = receipt_lines(strict=False)
    for message in messages:
        print(message)
    return EXIT_CLEAN


def scan(recipe: str, tier: str = "all") -> int:
    """Collect every fault of one declared recipe and exit with the WORST code, never the first.

    T-447: `tier="fast"` runs the declared fast population and REPORTS every line it skipped, with the measured
    seconds it saved - a skip that is not reported is the blind spot the whole-set receipt exists to prevent.
    The COVERAGE FINGERPRINT stays over the WHOLE ladder on purpose: a fast scan is a reading of the same ladder,
    so its record must be comparable with a full one, and only the `tier` field may distinguish them.
    """
    lines = body(recipe)
    deep, always = tier_declaration() if tier == "fast" else ({}, {})
    run, skipped = tier_partition(lines, deep, always) if tier == "fast" else (lines, [])
    if tier == "fast":
        #: DEDUPE BY RAIL, MEASURED 2026-11-16: the declared `seconds` is the rail's cost across ALL of its
        #: declaring lines, so summing per LINE double-counts every rail that the ladder invokes twice - the first
        #: run printed "2069.2s skipped" for a scan that saved 1,075.2 s. A cost claim that overstates itself by 2x
        #: is the same defect as one that understates: it is wider than its measurement (D-3273).
        saved = sum(seconds for rail, seconds in {rail: sec for _line, rail, sec in skipped}.items())
        print("=== ladder FAST scan (" + recipe + ", " + str(len(run)) + " of " + str(len(lines))
              + " declaring line(s), " + f"{saved:.1f}" + "s of measured cost skipped by the DECLARED boundary in "
              "config/rail_registry.yaml#tiers - T-447) ===" + narrowing(recipe), flush=True)
    else:
        print("=== ladder scan (" + recipe + ", " + str(len(lines)) + " declaring line(s)): every line runs, "
              "nothing is hidden (D-2680) ===" + narrowing(recipe), flush=True)
    # BUG-1010: the opening is read and RECORDED before the first rail, so the verdict can name the bytes it ran
    # and a killed scan leaves a record that says so. Recorded, not merely remembered: a detached scan that dies
    # leaves this row and nothing else.
    opening = snapshot()
    record_open(recipe, lines, opening, tier=tier)
    print("ladder scan: opened at head " + (str(opening.get("head")) or "?") + " with "
          + str(len((opening.get("worktree") or {}).get("modified") or [])) + " tracked change(s) and "
          + str(len((opening.get("worktree") or {}).get("untracked") or [])) + " untracked file(s); the receipt "
          "records BOTH ends (BUG-1010)", flush=True)
    t0 = time.monotonic()
    awake, awake_line = power_assertion()
    print(awake_line, flush=True)
    try:
        worst, faults, timings = run_lines(run)
    finally:
        release_power_assertion(awake)
    elapsed = time.monotonic() - t0
    if tier == "fast":
        budget = fast_budget(yaml.safe_load(CFG.read_text(encoding="utf-8")) or {})
        verdict = "INSIDE" if elapsed <= budget else "OVER"
        print("ladder tier budget: " + f"{elapsed:.1f}" + "s against the DECLARED " + f"{budget:.0f}" + "s wall-clock "
              "budget (config/rail_registry.yaml#tiers.fast_budget_seconds) - " + verdict
              + ("" if verdict == "INSIDE" else ": the deep boundary needs re-drawing, which is an ARGUMENT over "
                 "the measured numbers rather than a tolerance to widen (T-447)"), flush=True)
    recorded = record_scan(recipe, lines, worst, faults, elapsed, opening=opening, timings=timings, tier=tier,
                           skipped=[rail for _line, rail, _s in skipped])
    print("ladder receipt: RECORDED " + str(len(lines)) + " declaring line(s) at tier " + tier + ", worst rc="
          + str(worst) + " -> " + str(recorded.relative_to(REPO)) + " (coverage "
          + line_set_fingerprint(recipe, lines) + ")")
    if skipped:
        #: ONE LINE PER DECLARED RAIL, not per declaring line, and TRUNCATED at the first '#' (a declaring line is a
        #: command plus a comment that is often 300 chars of history). The full text is in the receipt; a report
        #: nobody can read is not a report, and 52 untruncated lines buried the fault list the reader came for.
        for rail, seconds in sorted({rail: sec for _line, rail, sec in skipped}.items(),
                                    key=lambda pair: -pair[1]):
            hits = sum(1 for _line, named, _s in skipped if named == rail)
            print("  ---- " + f"{seconds:6.1f}" + "s SKIPPED (" + rail + ", " + str(hits) + " line(s)) - declared "
                  "deep in config/rail_registry.yaml#tiers, so it still runs in `just health` and `just health-full`",
                  flush=True)
        print("  ---- a FAST scan is a READING of the ladder, never the whole-set verdict: the receipt records "
              "tier=fast, so --receipt-check will NOT read it as the full-scan claim (T-447/D-2983)")
    if not faults:
        print("ok ladder scan: " + str(len(run)) + " line(s) RUN at tier " + tier + ", 0 fault(s), "
              + f"{elapsed:.1f}" + "s")
        return EXIT_CLEAN
    print("FAIL ladder scan: " + str(len(faults)) + " fault(s) in ONE pass (a prefix report would have shown only "
          "the FIRST):")
    for line, rc, dt in faults:
        print("  rc=" + str(rc) + " " + f"{dt:6.1f}" + "s " + line)
    print("FAIL ladder scan: worst rc=" + str(worst) + " over " + str(len(run)) + " line(s) run (tier " + tier
          + ") in " + f"{elapsed:.1f}" + "s")
    return worst


# ------------------------------------------------------------------ controls
def selftest() -> int:
    """Known-answer controls over SYNTHETIC ladders: the collector's own rule must be SEEN to fire (BUG-492)."""
    # DEFERRED IMPORT, ON PURPOSE (T-111/T-221, the same move): the controls import THIS module at module scope
    # (they drive its rules with known answers), so importing them back here at module scope would be a cycle.
    # At call time this module is fully loaded, the order is one-way, and the CLI is unchanged.
    from run_ladder_controls import selftest as _controls
    return _controls()


def main(argv: list[str]) -> int:
    """Dispatch the three modes; every refusal inside them is a VERDICT (a SystemExit message), not a traceback."""
    ap = argparse.ArgumentParser(description="D-2680: run the declared ladder for EVERY fault, not the first.")
    ap.add_argument("--banner", metavar="RECIPE", help="declare the prefix property of this recipe")
    ap.add_argument("--full", metavar="RECIPE", help="the recipe that reports the whole fault set (named here)")
    ap.add_argument("--collect", metavar="RECIPE", help="run every line of this recipe, reporting every fault")
    ap.add_argument("--tier", choices=(WHOLE_SET_TIER, "fast"), default=WHOLE_SET_TIER,
                    help="T-447: `fast` runs the declared fast population and REPORTS every skipped rail; its "
                         "receipt records tier=fast, so it can never satisfy the whole-set obligation")
    ap.add_argument("--receipt-check", action="store_true",
                    help="report the RECORDED whole-set verdict as a tri-state exit code (D-2983/BUG-759)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.banner:
        return banner(a.banner, a.full)
    if a.collect:
        return scan(a.collect, a.tier)
    if a.receipt_check:
        recorded_rc, messages = receipt_lines(strict=True)
        for message in messages:
            print(message)
        return recorded_rc
    ap.error("one of --banner, --collect, --receipt-check or --selftest is required")
    return EXIT_FATAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
