#!/usr/bin/env python3
"""check_task_decidability.py — IS THIS ROW CLOSABLE BY A MACHINE, OR ONLY BY A RE-READING? (T-359)

MEASURED 2026-11-09, and it is the reason this file exists: of 77 live task rows, 8 name an EXISTING script path
and 4 an EXISTING just recipe in their `gate`; 65 name nothing at all. An undecidable gate is not a documentation
gap - it makes "is this done?" cost a re-reading of the repository, and it makes work that IS done look like work
that is not. Two MUST rows were found open this week while their own instruments already read GREEN (T-197:
59/59 concepts and 433/433 expectations, CLEAN; T-143: 71/71 fanout controls proving the shape its gate named).
Both were closable only because a reader recognised a command inside prose.

WHAT THIS RAIL ANSWERS, PER LIVE ROW, WITH ONE DECLARED CODE:
  decidable.command        the gate names a script path that EXISTS in the tree
  decidable.just_recipe    the gate names a just recipe declared in the justfile
  declared.<reason>        the row names no command but declares one of the three reasons (config/decidability.yaml)
  undecidable.no_command   neither - the row cannot be read closed by any instrument, only re-derived
An out-of-vocabulary reason is a FAULT, never an exemption: an excuse wearing a declared code's clothes is the
defect this rail exists to remove.

TWO INSTRUMENTS, TWO QUESTIONS (D-3273/D-3410). The BIRTH rule lives in `scripts/lib/decidability.py` and is
PURE (syntax only) because `gov_sync.task_faults_coded` is declared pure and an existence test there would make it
impure AND false-fault every fixture. The EXISTENCE question is asked HERE, against the tree, and this file is not
a pure oracle - it is a rail, and it is allowed to look.

SHRINK-ONLY, ENFORCED BY A READER. The ceiling is `config/decidability.yaml#ceiling.undecidable_max` (65 on the day
of writing) and `ceiling_fault` is IMPORTED from `scripts/check_gate_oracle.py` rather than re-implemented: one
implementation of "a ceiling may only decrease" in the tree, so the two rails cannot drift apart on the rule that
keeps both honest. Each run records its observation atomically (C6) in temp/.

SCOPE. It does NOT repair the 65 rows (D-3401 clause 2 forbids inventing a close condition nobody authored) and it
does not read prose for hints of completion (a keyword scan is a worklist, never a state reading).

Run:  python3 scripts/check_task_decidability.py            # the reading (exit 1 when RED)
      python3 scripts/check_task_decidability.py --receipt  # also writes governance/evidence/task_decidability_<date>.json
      python3 scripts/check_task_decidability.py --selftest # known-answer controls, pure
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "config" / "task_register.yaml"
CFG = ROOT / "config" / "decidability.yaml"
JUSTFILE = ROOT / "justfile"
LIVE_STATES = frozenset({"open", "blocked", "doing"})
SKIP_DIRS = frozenset(
    {"archive", "books", "temp", "node_modules", "__pycache__", ".git", ".venv", "frozen"}
)

#: I001 is a false positive HERE and the reason is structural: the path bootstrap must run BEFORE the
#: first-party imports it enables, so isort cannot group them at the top of the file. Declared, not muted.
# ruff: noqa: I001
sys.path.insert(0, str(ROOT / "scripts"))
from check_gate_oracle import ceiling_fault  # noqa: E402 - the ONE implementation of the shrink-only rule
from lib.write_guard import temp_beside  # noqa: E402 - BUG-1240: the ONE place a temp name is chosen (C6)
from lib.decidability import REASONS, command_targets  # noqa: E402 - the ONE home of the vocabulary


def rel_files(root: Path = ROOT) -> set[str]:
    """Every repo-relative file outside SKIP_DIRS: the only existence evidence this rail may use."""
    out: set[str] = set()
    for path in root.rglob("*"):
        if path.is_file():
            rel = path.relative_to(root)
            if not SKIP_DIRS & set(rel.parts[:-1]):
                out.add(str(rel))
    return out


def just_recipes(path: Path = JUSTFILE) -> set[str]:
    """Recipe names declared in the justfile, so `just <name>` is a claim the file can confirm."""
    if not path.is_file():
        return set()
    return {
        line.split(":", 1)[0].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith((" ", "\t", "#", "@")) and ":" in line
    }


def classify(
    row: dict, files: set[str], recipes: set[str], reasons: tuple[str, ...]
) -> tuple[str, str]:
    """The ONE verdict for a row: (category, declared code). Never a guess, never prose."""
    reason = str(row.get("no_command_reason") or "")
    scripts, justs = command_targets(row.get("gate"))
    for target in scripts:
        if target in files:
            return "decidable", "decidable.command"
    for recipe in justs:
        if recipe in recipes:
            return "decidable", "decidable.just_recipe"
    if reason:
        if reason in reasons:
            return "declared", f"declared.{reason}"
        return "fault", "fault.reason_off_vocabulary"
    return "undecidable", "undecidable.no_command"


def selftest() -> int:
    """Known-answer controls: one per category, one off-vocabulary reason, and the shrink-only rule."""
    files = {"scripts/check_repo_integrity.py"}
    recipes = {"health"}
    cases: tuple[tuple[str, dict, str, str], ...] = (
        (
            "a gate naming an EXISTING script is decidable",
            {"gate": "run `python3 scripts/check_repo_integrity.py`"},
            "decidable",
            "decidable.command",
        ),
        (
            "a gate naming an EXISTING just recipe is decidable",
            {"gate": "just health prints it"},
            "decidable",
            "decidable.just_recipe",
        ),
        (
            "a gate naming a DEAD path is NOT decidable - existence is the rail's question",
            {"gate": "run `python3 scripts/does_not_exist.py`"},
            "undecidable",
            "undecidable.no_command",
        ),
        (
            "a row declaring one of the three reasons is DECLARED, not undecidable",
            {"gate": "none", "no_command_reason": "word_owed"},
            "declared",
            "declared.word_owed",
        ),
        (
            "an OUT-OF-VOCABULARY reason is a FAULT, never an exemption",
            {"gate": "none", "no_command_reason": "because"},
            "fault",
            "fault.reason_off_vocabulary",
        ),
        (
            "a row with no gate and no reason is undecidable",
            {"gate": ""},
            "undecidable",
            "undecidable.no_command",
        ),
    )
    ok = 0
    for name, row, want_cat, want_code in cases:
        cat, code = classify(row, files, recipes, REASONS)
        good = (cat, code) == (want_cat, want_code)
        ok += good
        print(f"{'PASS' if good else 'FAIL'} {ok}/{len(cases)}  {name} -> {cat} ({code})")
    shrink = (
        ceiling_fault(65, 65, 65) == ""
        and ceiling_fault(65, 66, 65) != ""
        and ceiling_fault(66, 65, 65) != ""
    )
    print(
        f"{'PASS' if shrink else 'FAIL'} +1  shrink-only: a ceiling may fall, be met, or be exceeded - never raised"
    )
    vocab = set(REASONS) == {"word_owed", "third_party_owed", "instrument_missing"}
    print(
        f"{'PASS' if vocab else 'FAIL'} +1  the vocabulary is CLOSED at three reasons (no fourth)"
    )
    return 0 if ok == len(cases) and shrink and vocab else 1


def declared_ceiling(path: Path = CFG) -> tuple[int | None, str, tuple[str, ...]]:
    """Read the ceiling and vocabulary from their ONE home; a failure names the cause and never invents a value."""
    import yaml

    if not path.is_file():
        return (
            None,
            f"ceiling UNRESOLVED: {path.relative_to(ROOT)} is missing - not inventing one",
            REASONS,
        )
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        value = doc["ceiling"]["undecidable_max"]
        reasons = tuple(doc.get("reasons") or REASONS)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            return None, f"ceiling UNRESOLVED: undecidable_max={value!r} is not a count", REASONS
        return value, "", reasons
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return (
            None,
            f"ceiling UNRESOLVED: ceiling.undecidable_max ({exc}) - not inventing one",
            REASONS,
        )


def main(argv: list[str] | None = None) -> int:
    """Report the reading, or write the receipt. The count is compared to a declared, shrink-only ceiling."""
    ap = argparse.ArgumentParser(description="is this task row closable by a machine? (T-359)")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--receipt", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    import yaml

    ceiling, why, reasons = declared_ceiling()
    if ceiling is None:
        print(f"FAIL-CLOSED (C16): {why}", file=sys.stderr)
        return 1
    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    state = ROOT / str((cfg.get("rail") or {}).get("state_path") or "temp/decidability_last.json")

    rows = [
        r
        for r in (yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}).get("tasks") or []
        if str(r.get("state", "")) in LIVE_STATES
    ]
    files, recipes = rel_files(), just_recipes()
    verdicts = [
        {"id": str(r["id"]), "category": c, "code": d}
        for r in rows
        for c, d in [classify(r, files, recipes, reasons)]
    ]
    counts: dict[str, int] = {}
    for v in verdicts:
        counts[v["category"]] = counts.get(v["category"], 0) + 1
    undecidable = counts.get("undecidable", 0)
    if sum(counts.values()) != len(rows):
        print("FAIL: the verdicts do not sum to the live population", file=sys.stderr)
        return 1

    previous: int | None = None
    if state.is_file():
        try:
            previous = int(json.loads(state.read_text(encoding="utf-8"))["undecidable"])
        except (OSError, ValueError, KeyError, TypeError):
            previous = None
    verdict = ceiling_fault(ceiling, undecidable, previous)

    print(
        f"task decidability: {len(rows)} live row(s) - decidable {counts.get('decidable', 0)}, "
        f"declared {counts.get('declared', 0)}, undecidable {undecidable}, fault {counts.get('fault', 0)}"
    )
    print(
        f"  ceiling {ceiling} (shrink-only, config/decidability.yaml#ceiling.undecidable_max), "
        f"{len(reasons)} declared reason(s): {', '.join(reasons)}"
    )
    for v in verdicts:
        if v["category"] in ("undecidable", "fault"):
            print(f"  {v['category']:<11} {v['code']:<28} {v['id']}")
    if verdict:
        print(f"REFUSED: {verdict}", file=sys.stderr)
        return 1

    state.parent.mkdir(parents=True, exist_ok=True)
    tmp = temp_beside(state)  #: BUG-1240: unique per process, never a name two runs share
    payload = json.dumps({"undecidable": undecidable, "ceiling": ceiling}) + "\n"
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(state)  #: C6 - atomic replace, never a torn count
    #: THE WRITE IS READ BACK (R5 deep review, 2026-11-10): the state file is the artifact a later reader compares a
    #: ceiling against, so the bytes on disk must be PROVED to be the bytes intended rather than assumed from a
    #: successful rename. A write nobody read back is a claim, not a write (C16).
    if state.read_text(encoding="utf-8") != payload:
        print("FAIL: " + str(state.relative_to(ROOT)) + " does not read back the bytes that were written - the "
              "count a later reader compares its ceiling against is unproved (C16)", file=sys.stderr)
        return 1

    if args.receipt:
        from lib.write_guard import OWNED_ANY, write_document

        path = ROOT / "governance" / "evidence" / f"task_decidability_{date.today():%Y%m%d}.json"
        write_document(
            path,
            json.dumps(
                {
                    "schema_version": "1",
                    "authority": ["T-359", "D-3401", "D-3410", "D-3413"],
                    "measured": date.today().isoformat(),
                    "population": {"source": "config/task_register.yaml", "live_rows": len(rows)},
                    "ceiling": {
                        "undecidable_max": ceiling,
                        "shrink_only": True,
                        "observed": undecidable,
                    },
                    "reasons": list(reasons),
                    "counts": counts,
                    "rows": verdicts,
                },
                indent=1,
            )
            + "\n",
            writer="scripts/check_task_decidability.py",
            owned_keys={OWNED_ANY},
        )
        print(f"\nreceipt: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
