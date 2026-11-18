#!/usr/bin/env python3
"""scripts/check_review_class.py - is every over-cap DEEP-tier file NAMED by a declaration that says so?

WHY THIS EXISTS (the silent class change). A deep-tier file whose size crosses
`config/r5_review_gate.yaml#tiers.deep.max_source_chars` changes its REVIEW CLASS: it can no longer be judged
whole, so it is judged by its diff instead. Nobody announces that. The number moves with the file's bytes, and the
class moves with the number - so a commit that merely GREW a module can retire a whole-file judgement without
anybody deciding to, which is a review capability lost in a merge conflict. MEASURED 2026-11-16: three tracked
deep-tier files are already over the 100,000-char cap and four more sit within 4 KB of it. This census is the
instrument that turns that silent change into a NAMED fault: an over-cap file that no declaration names is rc 1.

WHAT IT READS - two declaration homes, ONE fact (this file is over the cap):
  `diff_scope.whole_file_infeasible` - entries carrying `cause: cap`. An entry with no `cause`, or with a
      different one, states a DIFFERENT fact (the reviewer abstained at every tested digest) and does NOT count.
  `writer_census.debt` - the pre-existing shrink-only writer list: the same fact addressed to a different audience,
      so it satisfies the census too. The census RECONCILES the two homes instead of demanding a duplicate.
The census DERIVES its population: the tier comes from scripts/r5_review_gate.py#tier_for (the one home of the
tier rule), the size from `git cat-file`, the cap from the config. Nothing is listed here, so nothing here drifts.

USAGE
  python3 scripts/check_review_class.py             # the live census over the tracked set
  python3 scripts/check_review_class.py --selftest  # six controls, no git, no LLM, no network

EXIT 0 every over-cap deep-tier file is declared | 1 at least one is not | 2 the config or git state is unreadable
     (2 is raised as `SystemExit("FAIL-CLOSED: ...")`, and a FAILED enumeration is never an empty clean population).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# The tier rule has ONE home; this census asks it rather than restating the mapping.
from scripts.r5_review_gate import tier_for  # noqa: E402

REPO: Path = Path(__file__).resolve().parent.parent
CONFIG: Path = REPO / "config" / "r5_review_gate.yaml"
#: The only `cause` value that declares the CAP fact. Anything else in that list states another fact.
CAUSE_CAP: str = "cap"


def fail_closed(why: str) -> None:
    """Raise the one refusal shape this rail uses, so 'we could not measure' never reads as 'we measured clean'."""
    raise SystemExit(f"FAIL-CLOSED: {why}")


def load_config(path: Path = CONFIG) -> dict:
    """The gate config as a mapping, or FAIL-CLOSED when it is unreadable or is not a mapping."""
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        fail_closed(f"{path} is unreadable ({type(exc).__name__}: {exc})")
    if not isinstance(cfg, dict):
        fail_closed(f"{path} is not a mapping (got {type(cfg).__name__})")
    return cfg


def cap_from(cfg: dict) -> int:
    """`tiers.deep.max_source_chars` as an int, or FAIL-CLOSED - every threshold here comes from the config."""
    tiers: object = cfg.get("tiers")
    deep: object = tiers.get("deep") if isinstance(tiers, dict) else None
    cap: object = deep.get("max_source_chars") if isinstance(deep, dict) else None
    if not isinstance(cap, int) or isinstance(cap, bool):
        fail_closed("tiers.deep.max_source_chars is absent or is not an int")
    return cap


def declared_sets(cfg: dict) -> tuple[set[str], set[str]]:
    """(cap_declared, debt) - the TWO homes that name the same fact, read from the config alone.

    A missing `diff_scope` block is fatal: a census with no declaration to read has no population to reconcile.
    """
    diff_scope: object = cfg.get("diff_scope")
    if not isinstance(diff_scope, dict):
        fail_closed("config declares no diff_scope block - a census with no declaration to read has no question")
    entries: object = diff_scope.get("whole_file_infeasible") or []
    cap_declared: set[str] = {
        str(entry["path"])
        for entry in entries
        if isinstance(entry, dict) and entry.get("path") and entry.get("cause") == CAUSE_CAP
    }
    census: object = cfg.get("writer_census") or {}
    debt_raw: object = census.get("debt") if isinstance(census, dict) else None
    debt: set[str] = {str(path) for path in (debt_raw or [])}
    return cap_declared, debt


def tracked_sizes(repo: Path = REPO) -> dict[str, int]:
    """{tracked path: blob size} from ONE `ls-files -s -z` and ONE `cat-file --batch-check` (never one git per file)."""
    ls = subprocess.run(["git", "-C", str(repo), "ls-files", "-s", "-z"], capture_output=True, text=True)
    if ls.returncode != 0:
        fail_closed(f"git ls-files -s -z exited {ls.returncode} ({ls.stderr.strip()})")
    pairs: list[tuple[str, str]] = []
    for entry in ls.stdout.split("\0"):
        if not entry:
            continue
        parts = entry.split("\t", maxsplit=1)
        if len(parts) != 2:
            continue
        meta = parts[0].split()
        if len(meta) < 2:
            continue
        pairs.append((parts[1], meta[1]))
    if not pairs:
        fail_closed("git ls-files -s -z named no tracked path - an empty enumeration is a broken census")
    shas: list[str] = sorted({sha for _, sha in pairs})
    cat = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-check=%(objectname) %(objectsize)"],
        input="\n".join(shas) + "\n",
        capture_output=True,
        text=True,
    )
    if cat.returncode != 0:
        fail_closed(f"git cat-file --batch-check exited {cat.returncode} ({cat.stderr.strip()})")
    size_by_sha: dict[str, int] = {}
    for line in cat.stdout.splitlines():
        tokens = line.split()
        if len(tokens) == 2 and tokens[1].isdigit():
            size_by_sha[tokens[0]] = int(tokens[1])
    return {path: size_by_sha[sha] for path, sha in pairs if sha in size_by_sha}


def class_verdict(over: set[str], cap_declared: set[str], debt: set[str]) -> tuple[int, list[str], list[str], list[str]]:
    """(rc, undeclared, stale_cap, stale_debt) - over-cap deep files vs the declarations that name them.

    PURE, and driven directly by the selftest. `undeclared` is the fault. The two stale lists are NOTES: a
    `cause: cap` entry whose file came back under the cap still FORCES a diff reading on a file that could be read
    whole (so it must be retired), and a debt entry no longer over the cap may be tightened (the pin is shrink-only).
    """
    undeclared: list[str] = sorted(over - cap_declared - debt)
    stale_cap: list[str] = sorted(cap_declared - over)
    stale_debt: list[str] = sorted(debt - over)
    return (1 if undeclared else 0), undeclared, stale_cap, stale_debt


def live() -> int:
    """Run the census over the tracked set and print one line per finding, each number carrying its unit."""
    cfg: dict = load_config()
    cap: int = cap_from(cfg)
    cap_declared, debt = declared_sets(cfg)
    sizes: dict[str, int] = tracked_sizes()
    try:
        deep: dict[str, int] = {path: size for path, size in sizes.items() if tier_for(path, cfg) == "deep"}
    except (KeyError, SystemExit) as exc:
        fail_closed(f"the tier rule cannot be applied to the tracked set ({exc})")
    #: BUG-1596 (2026-11-18): AN EMPTY SUBSET IS A FACT; AN EMPTY POPULATION IS A BROKEN CENSUS. This guard used to
    #: fire on the SUBSET, so it refused the FIRST commit of a fresh repository - one tracked file, none of it deep-tier
    #: - which is the BUG-574 class exactly: a rule that cannot fire on the legitimate case is not a rule about that
    #: case. MEASURED: `check_boundary_rehearsal` reported `fresh.first_commit: rc=1, declared 0` with this as the
    #: cause, so a gate whose whole job is to prove the commit boundary accepts a legitimate first commit was itself
    #: the thing refusing it.
    #: THE DISCRIMINATOR IS THE SUBJECT, NOT THE COUNT (the repair BUG-1596 named before it was made). The census's
    #: SUBJECT is the tracked set, read from git; `deep` is a SUBSET of it. A populated subject with an empty subset
    #: says "no tracked file is deep-tier", which is a READING of the tree. A subject with NOTHING IN IT says the
    #: census measured nothing, and that is the state this file must never report green - the same distinction
    #: tracker_sizes() cannot fake, because git is the one thing that knows what the tree contains.
    if not sizes:
        fail_closed("the census read ZERO tracked file(s) - a tree with no tracked file is a broken census, not a "
                    "green one (BUG-1509), and it is also how a fresh repository looks before its first commit")
    if not deep:
        print(f"note review class: 0 of {len(sizes)} tracked file(s) is deep-tier, so this census has NO SUBJECT - a "
              "fact about the tree and not a green reading. DISCLOSED: a tier rule whose declarations matched nothing "
              "would read here as the same note; the guard against that is that a real tree always holds deep-tier "
              "files, so the next run that HAS one is the run that detects a rule which stopped matching (BUG-1596)")
        return 0
    over: set[str] = {path for path, size in deep.items() if size > cap}
    rc, undeclared, stale_cap, stale_debt = class_verdict(over, cap_declared, debt)
    cfg_rel: Path = CONFIG.relative_to(REPO)
    if rc == 0:
        print(
            f"ok review class: {len(over)} of {len(deep)} deep-tier tracked file(s) are over the {cap}-char "
            "whole-file cap, and every one is declared (diff scope, or the writer census debt)"
        )
    else:
        print(
            f"FAIL review class: {len(undeclared)} deep-tier tracked file(s) are over the cap and NO declaration "
            "names them - their review class changed from whole-file to diff without anybody declaring it:"
        )
        for path in undeclared:
            print(
                f"  - {path}  {deep[path]} bytes > {cap}  -> declare it under "
                f"{cfg_rel}#diff_scope.whole_file_infeasible with cause: cap (one owner act, the why is printed on "
                "the receipt), or split it under the cap (T-221)"
            )
    for path in stale_cap:
        print(
            f"  NOTE review class: {path} is BACK UNDER the cap, so its cause: cap declaration is STALE - retire "
            "that entry or it keeps forcing a diff reading on a file that could be read whole"
        )
    for path in stale_debt:
        print(f"  NOTE writer census: the declared debt SHRANK (shrink-only pin may be tightened): {path}")
    return rc


def _reading(verdict: tuple[int, list[str], list[str], list[str]]) -> str:
    """The comparable one-string form of a class_verdict result, so a control's label and value cannot drift."""
    rc, undeclared, stale_cap, stale_debt = verdict
    return f"rc={rc} undeclared={undeclared} stale_cap={stale_cap} stale_debt={stale_debt}"


def selftest() -> int:
    """Six known-answer controls driven straight at class_verdict: no git, no LLM, no network."""
    p: str = "pipeline/heavy.py"
    over: set[str] = {p}
    clean: str = "rc=0 undeclared=[] stale_cap=[] stale_debt=[]"
    cases: list[tuple[str, str, tuple[int, list[str], list[str], list[str]]]] = [
        ("an over-cap deep file declared NOWHERE -> rc 1, and it is named in undeclared",
         f"rc=1 undeclared=['{p}'] stale_cap=[] stale_debt=[]", class_verdict(over, set(), set())),
        ("the same path in cap_declared -> rc 0, undeclared []", clean, class_verdict(over, {p}, set())),
        ("the same path in debt ONLY -> rc 0 (one fact, two homes)", clean, class_verdict(over, set(), {p})),
        ("a cause: cap entry whose file is BACK UNDER the cap -> rc 0, stale_cap names it",
         f"rc=0 undeclared=[] stale_cap=['{p}'] stale_debt=[]", class_verdict(set(), {p}, set())),
        ("debt that shrank -> rc 0, stale_debt names it",
         f"rc=0 undeclared=[] stale_cap=[] stale_debt=['{p}']", class_verdict(set(), set(), {p})),
        ("an EMPTY population -> rc 0 with every list empty (the rail must not go red on nothing)",
         clean, class_verdict(set(), set(), set())),
    ]
    held: int = 0
    for label, want, verdict in cases:
        got: str = _reading(verdict)
        held += int(got == want)
        print(f"  {'PASS' if got == want else 'FAIL'}  {label}  ({got})")
    print(f"  controls {held}/{len(cases)} held")
    return 0 if held == len(cases) else 1


def main(argv: list[str] | None = None) -> int:
    """--selftest runs the controls; no flag runs the live census. Nothing else is a flag."""
    parser = argparse.ArgumentParser(description="Census: is every over-cap deep-tier file declared as such?")
    parser.add_argument("--selftest", action="store_true", help="run the six known-answer controls (no git)")
    args = parser.parse_args(argv)
    return selftest() if args.selftest else live()


if __name__ == "__main__":
    sys.exit(main())
