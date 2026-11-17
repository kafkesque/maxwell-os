#!/usr/bin/env python3
"""check_column_resolver.py - T-408: a human-sheet reader that does not resolve through scripts/lib/columns.py is RED.

WHY THIS RAIL EXISTS (T-408 / D-3497 / BUG-1480)
-------------------------------------------------
`scripts/lib/columns.py` exists because a reader asked a fully-answered annotator sheet for
`row.get("YOUR_VERDICT")` while the column was named `YOUR_VERDICT (which principles are really in the text?)`.
`dict.get` cannot fail, so a missing column and a blank cell share one representation and the reader reported
"the column is empty on all 11 rows" about a human's completed work. That invented emptiness became a decision, a bug
entry and a report to the owner.

The resolver fixed the TWO readers that existed on 2026-11-15. Nothing fixed the NEXT one - and this rail is the
difference between a rule and a comment (BUG-492). MEASURED 2026-11-17 by a read-only survey of the three roots: 42 CSV
readers exist and only TWO resolve their columns; five files touch the annotator directory at all, of which one DEFINES
the resolver, two BUILD or EXPORT the sheet, one resolves, and one still reads cells with raw keys.

THE THREE LIMBS, each with the failure it prevents
--------------------------------------------------
1. THE RESOLVER'S OWN SELFTEST RUNS FIRST. A rail never seen to refuse is a comment, and a rail that depends on an
   instrument nobody exercises inherits that instrument's silence. If `scripts/lib/columns.py` cannot reproduce
   BUG-1480 in both directions, nothing downstream of it means anything.
2. EVERY IN-SCOPE FILE IS CLASSIFIED, and an in-scope file is one that NAMES the annotator directory. The call shape is
   deliberately NOT the signal: the survey measured nine sheets opened through six different expressions, most of them
   through a local helper with the path coming from config. The one unambiguous anchor is the directory's own name.
   A file either RESOLVES (references the resolver's public names), is DECLARED with one of two mechanically verified
   reasons, or is counted DEBT. Anything else is a fault that names the file.
3. THE RAIL IS REGISTERED IN THE SAME CHANGE. A rail that nothing runs is class (i) in config/rail_registry.yaml - the
   exact defect the registry was built for - so this rail reads its own registration and refuses if it is absent.

EXIT CODES (the ladder's declared-debt convention)
    0  no fault and no debt
    1  at least one FAULT - a reader that bypasses the resolver, an unverifiable declaration, a stale declaration
    2  no fault, but declared DEBT remains (run as `python3 scripts/check_column_resolver.py || [ $? -eq 2 ]`)

Run:  python3 scripts/check_column_resolver.py
      python3 scripts/check_column_resolver.py --selftest
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CFG = REPO / "config" / "column_resolver_rail.yaml"
REGISTRY = REPO / "config" / "rail_registry.yaml"
SELF = Path(__file__).resolve()
SELF_REL = str(SELF.relative_to(REPO))

EXIT_GREEN = 0
EXIT_FAULT = 1
EXIT_DEBT = 2


class RailConfig:
    """The declarations this rail reads, kept in one object so no function re-reads the file (C12: one home)."""

    def __init__(
        self,
        roots: Iterable[str],
        marker: str,
        resolver_path: str,
        resolve_markers: Iterable[str],
        reader_markers: Iterable[str],
        reasons: Iterable[str],
        declared: Iterable[dict],
        debt_max: int,
        debt_items: Iterable[dict],
    ) -> None:
        self.roots = tuple(roots)
        self.marker = marker
        self.resolver_path = resolver_path
        self.resolve_markers = tuple(resolve_markers)
        self.reader_markers = tuple(reader_markers)
        self.reasons = tuple(reasons)
        self.declared = {str(d.get("path")): d for d in declared}
        self.debt_max = debt_max
        self.debt_items = {str(d.get("path")): d for d in debt_items}


def load_config(path: Path = CFG) -> tuple[RailConfig | None, str]:
    """Read the ONE home; a missing key is a REFUSAL that names it, never a default (a defaulted scope is no scope)."""
    import yaml

    if not path.is_file():
        return None, f"{path.relative_to(REPO)} is missing - a rail with no declarations has no population"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        scope = doc["scope"]
        resolver = doc["resolver"]
        debt = doc.get("debt") or {}
        cfg = RailConfig(
            roots=scope["roots"],
            marker=scope["marker"],
            resolver_path=resolver["path"],
            resolve_markers=resolver["resolve_markers"],
            reader_markers=resolver["reader_markers"],
            reasons=doc["reasons"],
            declared=doc.get("declared") or [],
            debt_max=int(debt.get("max", 0)),
            debt_items=debt.get("items") or [],
        )
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return None, f"{path.relative_to(REPO)} does not resolve ({exc}) - not inventing a scope"
    return cfg, ""


def classify(
    sources: dict[str, str], cfg: RailConfig
) -> tuple[list[str], list[str], list[str]]:
    """(faults, debt, notes) over the IN-SCOPE files - PURE, so the controls can drive every arm without a tree.

    Args:
        sources: relpath -> the file's text, already filtered to files that exist in the declared roots.
        cfg: the declarations. Nothing is read from disk here and nothing is invented.

    Returns:
        faults that make the rail red, debt lines that only raise exit 2, and notes for slack a reader should shrink.
    """
    faults: list[str] = []
    debt: list[str] = []
    notes: list[str] = []

    reasons_known = set(cfg.reasons)
    for rel, declaration in sorted(cfg.declared.items()):
        reason = str(declaration.get("reason") or "")
        if reason not in reasons_known:
            faults.append(
                f"{rel}: declared reason {reason!r} is not in the vocabulary {sorted(reasons_known)} - an excuse "
                "outside the vocabulary is the fault this file exists to name"
            )
            continue
        if rel not in sources:
            #: A DECLARATION ABOUT A FILE THAT IS NOT THERE is a lie that costs nothing to tell and hides the day the
            #: real file appears: this repo has paid for a stale declaration twice (T-376, and the must-axis ceiling).
            faults.append(f"{rel}: declared {reason} but no such file exists in the declared roots - a stale declaration")
            continue
        text = sources[rel]
        if reason == "defines_the_resolver" and rel != cfg.resolver_path:
            faults.append(
                f"{rel}: declares defines_the_resolver, but THE resolver is {cfg.resolver_path} - that reason has "
                "exactly one true subject, and this is not it"
            )
        if reason == "writes_or_exports_the_directory":
            reads = [marker for marker in cfg.reader_markers if marker in text]
            if reads:
                faults.append(
                    f"{rel}: declares writes_or_exports_the_directory but it OPENS ROWS ({', '.join(reads)}) - a "
                    "builder that starts reading is a reader, and its exemption dies here rather than in review"
                )

    for rel, text in sorted(sources.items()):
        if rel == cfg.resolver_path or rel in cfg.declared or rel in cfg.debt_items:
            continue
        if any(marker in text for marker in cfg.resolve_markers):
            continue
        faults.append(
            f"{rel}: names the annotator directory and does NOT resolve its columns through {cfg.resolver_path} - "
            "`dict.get` cannot fail, so a drifted header and a blank cell are the same value here (BUG-1480): "
            f"resolve the header with columns.resolve/require, or declare one of {sorted(reasons_known)} with its why"
        )

    for rel, item in sorted(cfg.debt_items.items()):
        if rel not in sources:
            faults.append(f"{rel}: declared as DEBT but no such file exists - the debt was paid or the path moved; "
                          "a debt that outlives its file is a ceiling nobody re-reads")
            continue
        debt.append(f"{rel}: {str(item.get('why') or '').strip()}")
    if len(cfg.debt_items) > cfg.debt_max:
        faults.append(
            f"declared debt is {len(cfg.debt_items)} but debt.max is {cfg.debt_max} - a new entry costs a cap raise a "
            "human reads in the diff, which is the only thing that keeps a debt list from becoming a policy"
        )
    elif len(cfg.debt_items) < cfg.debt_max:
        notes.append(f"debt.max is {cfg.debt_max} but {len(cfg.debt_items)} entry(ies) remain - slack to shrink")
    return faults, debt, notes


def in_scope(rel: str, text: str, cfg: RailConfig) -> bool:
    """THE scope predicate, in one home: a file is in scope iff it NAMES the annotator directory (T-408).

    The call shape is deliberately NOT the signal. MEASURED 2026-11-17: nine annotator sheets are opened through six
    different expressions (`open()`, `path.open()`, `read_bytes()+StringIO`, `read_text().splitlines()`,
    `io.StringIO(read_text())`, `artifact_encoding.open_artifact()`), most of them through a local helper with the path
    arriving from config. A rail keyed on `csv.DictReader` would see the call and miss the reader; the directory's own
    name is the one anchor that does not move.

    THE RAIL ITSELF IS NOT IN ITS OWN POPULATION, and this is a MEASURED correction rather than tidiness: on the first
    live run this file appeared among the six in-scope files and PASSED the resolve check by quoting `columns.resolve`
    in its own docstring - a false green inside the rail built to catch false greens, and the precise defect the
    resolve-marker arm exists for (prose is not a call). The marker is a SEARCH STRING here, not a sheet path.

    THE BLIND SPOT IS STATED, NOT HIDDEN: a file that reaches a sheet WITHOUT naming the directory - through a config
    value, a helper in another module, or an artifact handle - is outside this rail's reach, and stays outside until a
    future rail anchors on the file's HEADER instead. Naming the gap here is what keeps it from reading as coverage.
    """
    return rel != SELF_REL and cfg.marker in text


def in_scope_sources(cfg: RailConfig) -> tuple[dict[str, str], list[str]]:
    """The files that NAME the annotator directory, read once. An unreadable file is a fault, not a silence (C16)."""
    sources: dict[str, str] = {}
    unreadable: list[str] = []
    for root in cfg.roots:
        base = REPO / root
        if not base.is_dir():
            unreadable.append(f"{root}: declared root does not exist - a scope that silently shrinks is a blind spot")
            continue
        for path in sorted(base.rglob("*.py")):
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                unreadable.append(f"{path.relative_to(REPO)}: unreadable - an unread file is not a clean file")
                continue
            if in_scope(str(path.relative_to(REPO)), text, cfg):
                sources[str(path.relative_to(REPO))] = text
    return sources, unreadable


def resolver_selftest(cfg: RailConfig) -> str:
    """Limb 1: the instrument this rail depends on must reproduce BUG-1480 in both directions, HERE and now."""
    target = REPO / cfg.resolver_path
    if not target.is_file():
        return f"{cfg.resolver_path} does not exist - the rail's own instrument is absent, so every verdict here is a claim"
    proc = subprocess.run(  # noqa: S603 - a declared path in this repo, never user input
        [sys.executable, str(target)], capture_output=True, text=True, check=False, cwd=str(REPO)
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["(no output)"]
        return f"{cfg.resolver_path} selftest FAILED (rc={proc.returncode}): {tail[0]} - a resolver nobody can see refuse is a comment"
    return ""


def declares(doc: object, rel: str) -> bool:
    """True when this YAML document DECLARES `rel` - by shape-independent walk, exact scalar equality only.

    The first version of this reader iterated top-level sections and accepted only those shaped as a LIST, which was
    MEASURED wrong on 2026-11-17 by running it: config/rail_registry.yaml declares its families as a MAPPING of lists
    (`families: {F7: [...]}`), so a correctly registered rail was reported as "not declared in config/rail_registry.yaml
    - a rail nothing runs is a comment" while check_rail_registry.py read the very same file and returned rc=0. Two
    readers of one declaration disagreeing is the fault this rail exists to name, committed by the rail itself.

    The walk is deliberately indifferent to SHAPE, because a shape has already changed once: a rail is declared if its
    path appears as a whole YAML scalar anywhere - a list item, a mapping VALUE (a `tiers.deep` entry's `rail:`), or a
    mapping KEY (a `dormant` entry). EXACT equality is what keeps prose out: no `why:` sentence equals a bare path, so
    a rail mentioned in an argument is not a rail that is declared.
    """
    if isinstance(doc, str):
        return doc == rel
    if isinstance(doc, list):
        return any(declares(item, rel) for item in doc)
    if isinstance(doc, dict):
        return any(declares(key, rel) or declares(value, rel) for key, value in doc.items())
    return False


def registration_faults() -> list[str]:
    """Limb 3: a rail nothing runs is the registry's class (i). This rail asks the registry about ITSELF."""
    import yaml

    rel = SELF_REL
    if not REGISTRY.is_file():
        return [f"{REGISTRY.relative_to(REPO)} is missing - registration cannot be checked, so it is not claimed"]
    try:
        doc = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    except (OSError, ValueError) as exc:
        return [f"{REGISTRY.relative_to(REPO)} is unreadable ({exc}) - registration is unproven, not assumed"]
    if declares(doc, rel):
        return []
    return [
        f"{rel} is not declared in {REGISTRY.relative_to(REPO)} - a rail nothing runs is a comment (registry class i): "
        "declare it under its family, and invoke it from a declared recipe, in the same change that adds it"
    ]


def selftest() -> int:
    """Known-answer controls over the PURE part: every arm in BOTH directions, no disk, no subprocess (BUG-492).

    EVERY FIXTURE IS COMPLETE, and that is a rule these controls taught the hard way. The first pass omitted the
    DECLARED files from the fixture tree, so four arms read as a broken rail when the rail was right and the fixture was
    wrong: a declared path that is ABSENT is a stale declaration, which is a real fault, so the staleness MASKED the arm
    under test. A control whose fixture cannot reach the arm it names proves nothing - the same shape as a mutation
    whose find-text has drifted from the bytes it claims to mutate (D-3541): the declaration is intact and empty.

    The VOCABULARY is not spelled here: `resolve_markers`, `reader_markers`, `reasons` and `resolver_path` are read from
    the LIVE config, so the controls cannot drift from the doctrine they test (C12 - one home). Only the FIXTURES are
    local, and a missing or unreadable config is a fail-closed refusal rather than a second, quieter set of defaults.
    """
    live, why = load_config()
    if live is None:
        print(f"FAIL-CLOSED (C16): {why}", file=sys.stderr)
        return EXIT_FAULT
    resolver_path = live.resolver_path
    resolver_src = "annotator_csv\ndef resolve(header, spec): ...  # THE resolver, the one true defines_the_resolver\n"
    builder = "OUT = 'annotator_csv/SHEET.csv'\nw = csv.writer(f)\n"
    reader = "import csv\nd = csv.DictReader(f)\nv = r.get('HUMAN_VERDICT', '')\n"
    resolving = "from scripts.lib import columns\ncol = columns.resolve(header, 'HUMAN_VERDICT*')\n"
    #: LIMB 5 OF T-408's OWN GATE: "it is argued from a real offender - the rail is demonstrated on the pre-refactor
    #: text of score_owner_verdicts.py". So the fixture below is a RECONSTRUCTION of that file, keeping its `ANN`, its
    #: `load()` and its `csv.DictReader`, and carrying the exact line D-3497 clause (4) quotes as the live BUG-1480
    #: code path: `r.get(VERDICT_COL) or ''`. A rail argued from an invented offender proves only that its author can
    #: write code; this one is argued from the line that cost a decision, a bug entry and a report to the owner.
    PRE_REFACTOR = (
        "ANN = 'annotator_csv'\n"
        "VERDICT_COL = 'YOUR_VERDICT'  # the TRUNCATED literal - the real header carries a suffixed question\n"
        "def load(name):\n"
        "    with (ANN / name).open(encoding='utf-8-sig') as fh:\n"
        "        reader = csv.DictReader(fh)\n"
        "        return list(reader)\n"
        "for r in load('BUNDLE_REVIEW.csv'):\n"
        "    verdict = (r.get(VERDICT_COL) or '').strip()\n"
    )
    DECLARED = (
        {"path": resolver_path, "reason": "defines_the_resolver"},
        {"path": "scripts/builder.py", "reason": "writes_or_exports_the_directory"},
    )
    BASE = {resolver_path: resolver_src, "scripts/builder.py": builder}

    def cfg_with(
        declared: Iterable[dict] = DECLARED,
        debt_items: Iterable[dict] = (),
        debt_max: int = 1,
    ) -> RailConfig:
        """The live declarations with ONE arm replaceable, so each control changes exactly the thing it names."""
        return RailConfig(
            roots=live.roots,
            marker=live.marker,
            resolver_path=resolver_path,
            resolve_markers=live.resolve_markers,
            reader_markers=live.reader_markers,
            reasons=live.reasons,
            declared=list(declared),
            debt_max=int(debt_max),
            debt_items=list(debt_items),
        )

    def parts_of(
        files: dict[str, str] | None = None,
        *,
        drop: Iterable[str] = (),
        declared: Iterable[dict] = DECLARED,
        debt_items: Iterable[dict] = (),
        debt_max: int = 1,
    ) -> tuple[list[str], list[str], list[str]]:
        """(faults, debt, notes) for a COMPLETE fixture tree: BASE minus `drop`, then overlaid with `files`."""
        merged = {rel: text for rel, text in BASE.items() if rel not in drop}
        merged.update(files or {})
        return classify(merged, cfg_with(declared, debt_items, debt_max))

    def faults_of(
        files: dict[str, str] | None = None,
        *,
        drop: Iterable[str] = (),
        declared: Iterable[dict] = DECLARED,
        debt_items: Iterable[dict] = (),
        debt_max: int = 1,
    ) -> list[str]:
        return parts_of(files, drop=drop, declared=declared, debt_items=debt_items, debt_max=debt_max)[0]

    controls: tuple[tuple[str, bool], ...] = (
        (
            "a reader that RESOLVES through the resolver makes no fault",
            faults_of({"scripts/a.py": "annotator_csv\n" + resolving}) == [],
        ),
        (
            "a reader with RAW literal keys and no declaration is a FAULT, and the fault NAMES the file",
            any("scripts/bad.py" in f for f in faults_of({"scripts/bad.py": "annotator_csv\n" + reader})),
        ),
        (
            "IMPORTING the resolver and still asking for literal keys is a FAULT - an import is not a resolution",
            any(
                "scripts/word.py" in f
                for f in faults_of({"scripts/word.py": "annotator_csv\nfrom lib import columns\n" + reader})
            ),
        ),
        (
            "a DECLARED builder is excused - the exemption is READ from the config, not promised by the reader",
            faults_of() == [],
        ),
        (
            "the SAME builder becomes a FAULT the day it opens rows - the exemption dies by itself",
            any("OPENS ROWS" in f for f in faults_of({"scripts/builder.py": builder + reader})),
        ),
        (
            "defines_the_resolver on any path but THE resolver is a fault",
            any(
                "not it" in f
                for f in faults_of(
                    {"scripts/fake.py": "annotator_csv\n"},
                    declared=DECLARED + ({"path": "scripts/fake.py", "reason": "defines_the_resolver"},),
                )
            ),
        ),
        (
            "a reason OUTSIDE the vocabulary is a fault, not an excuse",
            any(
                "not in the vocabulary" in f
                for f in faults_of(
                    {"scripts/x.py": "annotator_csv\n"},
                    declared=DECLARED + ({"path": "scripts/x.py", "reason": "it_is_fine"},),
                )
            ),
        ),
        (
            "a STALE declaration (the declared file is gone) is a fault - a debt that outlives its file is nobody's",
            any(
                "stale declaration" in f
                for f in faults_of(
                    declared=DECLARED + ({"path": "scripts/gone.py", "reason": "writes_or_exports_the_directory"},)
                )
            ),
        ),
        (
            "declared debt is REPORTED as debt, not as a fault",
            parts_of(
                {"scripts/old_reader.py": reader},
                debt_items=({"path": "scripts/old_reader.py", "why": "raw keys"},),
            )[:2]
            == ([], ["scripts/old_reader.py: raw keys"]),
        ),
        (
            "a debt list LONGER than its cap is a fault - a cap that can be exceeded is not a cap",
            any(
                "debt.max" in f
                for f in faults_of(
                    {"scripts/a.py": reader, "scripts/b.py": reader},
                    debt_items=({"path": "scripts/a.py", "why": "w"}, {"path": "scripts/b.py", "why": "w"}),
                    debt_max=1,
                )
            ),
        ),
        (
            "a file that never names the directory is OUT of scope - the rail cannot fault what it cannot see",
            in_scope("scripts/other.py", "annotator_csv/BUNDLE_REVIEW.csv\n", cfg_with())
            and not in_scope("scripts/other.py", "import csv\nv = r.get('X')\n", cfg_with()),
        ),
        (
            "the rail that DECLARES the marker is not policed by its own prose - a false green inside the guard",
            not in_scope(SELF_REL, "annotator_csv ... resolve the header with columns.resolve\n", cfg_with()),
        ),
        (
            "LIMB 5: the PRE-REFACTOR score_owner_verdicts.py is FAULTED - the rule is argued from the real offender",
            any(
                "scripts/pre_refactor_owner_verdicts.py" in fault
                for fault in faults_of({"scripts/pre_refactor_owner_verdicts.py": PRE_REFACTOR})
            ),
        ),
        (
            "a cell read through the resolver with a LITERAL column is a FAULT - cell() is not a resolution",
            any(
                "scripts/lit.py" in fault
                for fault in faults_of(
                    {"scripts/lit.py": "annotator_csv\nv = columns.cell(r, 'YOUR_VERDICT').strip()\n"}
                )
            ),
        ),
        (
            "LIMB 3: a rail declared under a MAPPING of lists is DECLARED - the registry's real shape",
            declares({"families": {"F7": ["pipeline/x.py", SELF_REL]}}, SELF_REL),
        ),
        (
            "LIMB 3: the same path mentioned only in PROSE is NOT a declaration - a mention is not a registration",
            not declares({"families": {"F7": ["pipeline/x.py"]}, "why": SELF_REL + " is a fine rail"}, SELF_REL),
        ),
    )
    failed = 0
    for name, good in controls:
        failed += 0 if good else 1
        #: THE NAME COMES BEFORE THE COUNT on purpose. A mutation marker must be verbatim AND stable, and a marker
        #: carrying "15/16" breaks the day a control is added - the declaration would then prove nothing about the
        #: property it names, which is the drift the mutation gate is built to refuse (D-3541).
        print(("PASS " if good else "FAIL ") + name + f"  ({len(controls) - failed}/{len(controls)})")
    return EXIT_GREEN if not failed else EXIT_FAULT


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    cfg, why = load_config()
    if cfg is None:
        print(f"FAIL-CLOSED (C16): {why}", file=sys.stderr)
        return EXIT_FAULT

    faults: list[str] = []
    limb1 = resolver_selftest(cfg)
    if limb1:
        faults.append(limb1)
    faults.extend(registration_faults())

    sources, unreadable = in_scope_sources(cfg)
    faults.extend(unreadable)
    file_faults, debt, notes = classify(sources, cfg)
    faults.extend(file_faults)

    declared_here = sum(1 for rel in cfg.declared if rel in sources)
    resolving = len(sources) - declared_here - len(debt)
    print(
        f"column-resolver rail: {len(sources)} file(s) name the annotator directory across {len(cfg.roots)} "
        f"declared root(s) - {resolving} resolve, {declared_here} declared, {len(debt)} declared DEBT of "
        f"{cfg.debt_max}"
    )
    for line in notes:
        print("  note  " + line)
    for line in debt:
        print("  debt  " + line)
    for fault in faults:
        print("  FAULT " + fault)
    if faults:
        print(f"FAIL column-resolver: {len(faults)} fault(s) - a human-sheet reader that bypasses the resolver can "
              "report a blank cell where a human answered (BUG-1480)", file=sys.stderr)
        return EXIT_FAULT
    if debt:
        print(f"ok column-resolver: no fault, {len(debt)} declared debt item(s) remain - remedy them one at a time")
        return EXIT_DEBT
    print("ok column-resolver: every in-scope file resolves its columns, and no debt remains")
    return EXIT_GREEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
