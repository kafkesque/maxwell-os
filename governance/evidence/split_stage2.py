#!/usr/bin/env python3
"""split_stage2.py - perform T-221's split of pipeline/stage2_extract.py (BUG-1344). ONE act, one commit.

WHY A SCRIPT AND NOT AN LLM. The move must be BYTE-PRESERVING: every function body is copied verbatim, never
retyped. A model asked to "split this file" silently reflows comments, drops a docstring line and renames a
local - and the only witness that would catch it is a test that happens to cover that branch. Retyping 3,305
lines is the highest-risk, lowest-value way to earn a refactor.

WHAT IT DOES.
  1. reads the partition from bug1344_deps.py#partition (preserved in governance/evidence/) (ONE home: the audit that proved the resulting
     module graph ACYCLIC and the act that performs the move cannot drift apart);
  2. cuts each top-level unit VERBATIM, extending the cut upward over the comment lines that document it, so a
     moved function takes its own commentary instead of stranding it in the driver;
  3. gives every module the ORIGINAL import block, which `ruff check --select F401 --fix` then prunes to the
     names that module actually uses - so provenance comments on kept imports survive and no unused import is
     hand-deleted by guesswork (the repo's own lint gate is the arbiter, R5 layer 'lint');
  4. replaces the moved units in the driver with one import block per module and declares `__all__`, so the
     seven external importers (pipeline/probe_run.py, tools/*, tests/*) keep the surface they unpack;
  5. THE ONE EDIT THAT IS NOT MECHANICAL: `_EXTRACTION_TYPE_DEFAULTED_COUNT` is module STATE incremented from
     worker threads. `from module import COUNTER` binds an int COPY, so a reader in another module would watch a
     frozen value and report zero defaults forever - silently. Every cross-module read is therefore rewritten
     to an ATTRIBUTE read on the owning module, and this script asserts the rewrite happened (a split that
     leaves one `from ... import _EXTRACTION_TYPE_DEFAULTED_COUNT` is REFUSED, not warned about).

VERIFY AFTER (all four must pass, and the last two are behavioural):
  python3 -c "import pipeline.stage2_extract as s2; print(len(dir(s2)))"
  python3 -m ruff check pipeline/stage2_schema.py pipeline/stage2_prompts.py pipeline/stage2_dedup.py \\
      pipeline/stage2_engine.py pipeline/stage2_singletons.py pipeline/stage2_extract.py
  python3 scripts/check_prompt_injection.py            # 5/5, and the two TRIPWIRES must still pass
  python3 temp/bug159_structural_proof.py              # 0 missing

Usage: python3 temp/split_stage2.py [--dry-run]
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

def _repo_root() -> Path:
    """The repository root, found by CONTENT: the nearest ancestor holding both `justfile` and `pipeline/`.

    MEASURED: these scripts were first written in temp/ (one level below the root) and then preserved in
    governance/evidence/ (two levels below), so `parents[1]` silently became governance/ and every path they
    handled pointed at a directory that does not exist. A root derived from the file's DEPTH is a fact about
    where the file happens to sit; a root derived from the tree's own shape survives being moved.
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "justfile").exists() and (parent / "pipeline").is_dir():
            return parent
    raise SystemExit("cannot locate the repository root from " + str(Path(__file__).resolve()))


ROOT = _repo_root()
sys.path.insert(0, str(Path(__file__).resolve().parent))  # the partition module sits BESIDE this file

from bug1344_deps import partition, unit_name  # noqa: E402

TARGET = ROOT / "pipeline" / "stage2_extract.py"

#: layer -> (module path, one-line act, module docstring reason). LAYER ORDER IS THE IMPORT ORDER: a module may
#: import only from a module ABOVE it in this tuple, which is why the DAG check in bug1344_deps.py is run first.
LAYERS: tuple[tuple[str, str, str], ...] = (
    ("schema", "pipeline/stage2_schema.py",
     "What a valid Foundation Block IS, and the repair that makes one valid."),
    ("prompts", "pipeline/stage2_prompts.py",
     "How a passage, a cluster or a probe is PRESENTED to a model - every prompt string in stage 2."),
    ("dedup", "pipeline/stage2_dedup.py",
     "Cluster splitting, near-duplicate identity and the embedding-model cache."),
    ("engine", "pipeline/stage2_engine.py",
     "The boundary with the outside world: read inputs, write checkpoints, call the generator."),
    ("singletons", "pipeline/stage2_singletons.py",
     "The singleton pass - one passage at a time, with the batch path that feeds it."),
)

#: The mutable module state that crosses a module boundary. A `from ... import NAME` on any of these binds a COPY.
MUTABLE_STATE = ("_EXTRACTION_TYPE_DEFAULTED_COUNT",)


def node_start(node: ast.stmt) -> int:
    """First line of a unit INCLUDING decorators (ast.lineno points at `def`, below any decorator)."""
    start = node.lineno
    for dec in getattr(node, "decorator_list", ()) or ():
        start = min(start, dec.lineno)
    return start


def is_import_node(node: ast.stmt) -> bool:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return True
    return isinstance(node, ast.Try) and bool(node.body) and all(
        isinstance(b, (ast.Import, ast.ImportFrom)) for b in node.body
    )


def bindings(node: ast.stmt) -> set[str]:
    """Every NAME an import-bearing node binds in the module namespace."""
    out: set[str] = set()
    stack = [node]
    while stack:
        cur = stack.pop()
        if isinstance(cur, ast.Import):
            for a in cur.names:
                out.add(a.asname or a.name.split(".")[0])
        elif isinstance(cur, ast.ImportFrom):
            for a in cur.names:
                if a.name != "*":
                    out.add(a.asname or a.name)
        else:
            for child in ast.iter_child_nodes(cur):
                if isinstance(child, (ast.Import, ast.ImportFrom, ast.Try)):
                    stack.append(child)
    return out


def docstring_end(text: str) -> int | None:
    """Offset just past the module docstring (or None): the one anchor every generated module has."""
    tree = ast.parse(text)
    if tree.body and isinstance(tree.body[0], ast.Expr) and isinstance(tree.body[0].value, ast.Constant) \
            and isinstance(tree.body[0].value.value, str):
        return tree.body[0].end_lineno  # line numbers index the same list we split on
    return None


def text_of(lines: list[str], start: int, end: int) -> str:
    return "".join(lines[start - 1 : end])


def extend_start(lines: list[str], start: int, floor: int) -> int:
    """Walk up over contiguous `#` comment lines (and not past `floor`) so a unit keeps its own commentary."""
    i = start
    while i - 1 > floor and lines[i - 2].lstrip().startswith("#"):
        i -= 1
    return i


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="report the plan and write nothing")
    ap.add_argument("--preview", action="store_true",
                    help="write the six files under temp/split_preview/ instead of the tree, so the move can be "
                         "read and linted BEFORE it is performed (a split reviewed after it lands is a split nobody read)")
    args = ap.parse_args()

    src = TARGET.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    tree = ast.parse(src)

    doc_node = None
    import_nodes: list[ast.stmt] = []
    unit_nodes: list[ast.stmt] = []
    bootstrap: ast.stmt | None = None
    for idx, node in enumerate(tree.body):
        if idx == 0 and isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            doc_node = node
            continue
        if is_import_node(node):
            import_nodes.append(node)
            continue
        if isinstance(node, ast.Expr) and "sys.path.insert" in text_of(lines, node.lineno, node.end_lineno):
            bootstrap = node
            continue
        unit_nodes.append(node)

    owner: dict[str, str] = {}
    for node in unit_nodes:
        for part in unit_name(node).split(","):
            owner[part] = unit_name(node)
    assign = partition(owner)

    groups: dict[str, list[ast.stmt]] = {name: [] for name, _p, _d in LAYERS}
    groups["driver"] = []
    for node in unit_nodes:
        groups[assign[unit_name(node)]].append(node)

    # ---- needed external names per group (AST-measured: what ruff will keep is decided by ruff, this is only
    # used to decide whether a guarded `try: import` block is carried, which ruff does NOT prune)
    defined_in = {n: unit_name(nd) for nd in unit_nodes for n in unit_name(nd).split(",")}

    def names_used(nodes: list[ast.stmt]) -> set[str]:
        local = {n for nd in nodes for n in unit_name(nd).split(",")}
        out: set[str] = set()
        for nd in nodes:
            for sub in ast.walk(nd):
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id not in local:
                    out.add(sub.id)
        return out

    print(f"source {TARGET.relative_to(ROOT)}: {len(src.encode())} B, {len(lines)} lines")
    for name, path, _d in LAYERS:
        used = names_used(groups[name])
        print(f"  {name:<11} -> {path:<32} {len(groups[name]):>3} unit(s)")
    print(f"  {'driver':<11} -> pipeline/stage2_extract.py        {len(groups['driver']):>3} unit(s)")
    if args.dry_run:
        print("DRY RUN: nothing written")
        return 0

    floor_lines: dict[int, int] = {}
    for node in unit_nodes:
        floor_lines[id(node)] = node_start(node)

    # ---- the driver's remaining units
    driver_nodes = groups["driver"]
    keep_ranges: list[tuple[int, int]] = []
    for node in driver_nodes:
        s = extend_start(lines, node_start(node), 1)
        keep_ranges.append((s, node.end_lineno))
    # the preamble the driver always keeps: docstring, bootstrap, every import node
    preamble_end = max([n.end_lineno for n in import_nodes] + [doc_node.end_lineno if doc_node else 1, bootstrap.end_lineno if bootstrap else 1])

    driver_out: list[str] = []
    for i, line in enumerate(lines, start=1):
        if i <= preamble_end:
            driver_out.append(line)
            continue
        inside = any(a <= i <= b for a, b in keep_ranges)
        if inside:
            driver_out.append(line)

    # ---- build the new modules
    for li, (name, path, act) in enumerate(LAYERS):
        allowed_modules = [LAYERS[j][0] for j in range(li)]
        used = names_used(groups[name])
        # any name this group reads that belongs to ANOTHER group must be imported from that group's module
        needed_from: dict[str, set[str]] = {}
        for nd in groups[name]:
            for sub in ast.walk(nd):
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                    g = assign.get(defined_in.get(sub.id, ""), "")
                    if g and g != name:
                        needed_from.setdefault(g, set()).add(sub.id)
        bad = sorted(set(needed_from) - set(allowed_modules))
        if bad:
            print(f"REFUSED: {name} would import from {bad}, which is BELOW it - the DAG says that is a cycle")
            return 1

        header = [
            "#!/usr/bin/env python3\n",
            f'"""{Path(path).name} - {act}\n',
            "\n",
            "SPLIT OUT OF pipeline/stage2_extract.py (BUG-1344 / T-221, 2026-11-07). Not a rewrite: every function\n",
            "here is BYTE-IDENTICAL to the code that stood in the driver, moved because a 168,512-byte module\n",
            "cannot carry a whole-file review against the declared 100,000-byte cap (`config/r5_review_gate.yaml#\n",
            "tiers.deep.max_source_chars`), so NOTHING in it could be committed at all - the remedy T-221 names is\n",
            "SPLIT, never a cap raise. The partition is declared once, in bug1344_deps.py#partition (preserved in governance/evidence/), and the\n",
            "module graph it forms was proved ACYCLIC before this move ran; this module may import only from the\n",
            "layers ABOVE it in temp/split_stage2.py#LAYERS.\n",
            "\n",
            "The driver (pipeline/stage2_extract.py) re-exports this module's public names, so every external\n",
            "importer keeps the surface it unpacks and there is ONE definition of each name.\n",
            '"""\n',
            "from __future__ import annotations\n",
            "\n",
        ]
        # THE PREAMBLE IS ORDER-SENSITIVE: the bootstrap calls sys.path.insert and Path(__file__), so it must
        # follow the imports that bind `sys` and `Path` and precede the pipeline imports it exists to enable.
        # MEASURED in the first generated engine module: emitting it first produced a module that raised
        # NameError: name 'sys' is not defined on import - a split artifact, not a defect in the moved code.
        before = [n for n in import_nodes if bootstrap is None or n.lineno < bootstrap.lineno]
        after = [n for n in import_nodes if bootstrap is not None and n.lineno > bootstrap.lineno]
        for node in before:
            if isinstance(node, ast.Try) and not (bindings(node) & used):
                continue
            header.append(text_of(lines, node.lineno, node.end_lineno).rstrip("\n") + "\n")
        if bootstrap is not None:
            header.append("\n" + text_of(lines, bootstrap.lineno, bootstrap.end_lineno).rstrip("\n") + "\n\n")
        # carry the guarded try/except import blocks ONLY where they bind something this module reads
        for node in after:
            if isinstance(node, ast.Try) and not (bindings(node) & used):
                continue
            header.append(text_of(lines, node.lineno, node.end_lineno).rstrip("\n") + "\n")
        for g in [x for x, _p, _d in LAYERS if x in needed_from]:
            mod = dict((n, p) for n, p, _d in LAYERS)[g]
            mod_name = Path(mod).stem
            names = sorted(set(needed_from[g]) - set(MUTABLE_STATE))
            if names:
                header.append(f"from pipeline.{mod_name} import (\n")
                for nm in names:
                    header.append(f"    {nm},\n")
                header.append(")\n")

        body: list[str] = []
        for node in groups[name]:
            s = extend_start(lines, node_start(node), 1)
            body.append("\n" + text_of(lines, s, node.end_lineno).rstrip("\n") + "\n")
        out = "".join(header) + "".join(body)
        dest = (ROOT / "temp" / "split_preview" / path) if args.preview else (ROOT / path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(out, encoding="utf-8")
        print(f"wrote {path}: {len(out.encode())} B")

    # ---- driver: append the import block that replaces the moved units, in LAYER order
    blocks: list[str] = ["\n"]
    for name, path, _act in LAYERS:
        if not groups[name]:
            continue
        mod_name = Path(path).stem
        names = sorted(set(n for nd in groups[name] for n in unit_name(nd).split(",")) - set(MUTABLE_STATE))
        blocks.append(f"# --- moved to {mod_name} (BUG-1344/T-221): re-exported so the surface is unchanged ---\n")
        blocks.append(f"from pipeline.{mod_name} import (  # re-exported: named in __all__ below\n")
        for nm in names:
            blocks.append(f"    {nm},\n")
        blocks.append(")\n")
    driver_src = "".join(driver_out).rstrip("\n") + "\n" + "".join(blocks)

    surface: set[str] = set()
    for n in set(defined_in):
        surface.update(x for x in n.split(",") if x.isidentifier())
    for node in import_nodes:
        surface |= {b for b in bindings(node) if b.isidentifier()}
    # MUTABLE_STATE is deliberately NOT on the surface: an alias would be a frozen int, and the whole point of the
    # rewrite above is that a foreign reader sees the LIVE counter through its owning module. The one name that
    # therefore stops being an attribute of the driver is named in temp/bug1344_surface.py's declared differences.
    surface -= set(MUTABLE_STATE)
    public = sorted(surface)
    driver_src += "\n#: THE MODULE SURFACE, measured from the pre-split file and DECLARED rather than left to\n"
    driver_src += "#: ruff's pruning: an import this file no longer USES is still an import its callers may make.\n"
    driver_src += "__all__ = [\n" + "".join(f'    "{n}",\n' for n in public) + "]\n"
    ddest = (ROOT / "temp" / "split_preview" / "pipeline" / "stage2_extract.py") if args.preview else TARGET
    ddest.parent.mkdir(parents=True, exist_ok=True)
    ddest.write_text(driver_src, encoding="utf-8")
    print(f"wrote {ddest.relative_to(ROOT)}: {len(driver_src.encode())} B")

    # ---- THE NON-MECHANICAL EDIT: mutable module state must be read as an attribute, never imported by value.
    # `from module import COUNTER` binds the int it held at import time; the increment in another thread then
    # happens somewhere this reader cannot see, so it reports a frozen 0 forever. Silent, and it would look
    # exactly like "no defaults happened" - BUG-226's instrument quietly lying.
    import re

    base = (ROOT / "temp" / "split_preview") if args.preview else ROOT
    paths = {name: base / path for name, path, _a in LAYERS}
    paths["driver"] = base / "pipeline" / "stage2_extract.py"
    for mod_name, mod_path in paths.items():
        txt = mod_path.read_text(encoding="utf-8")
        changed = False
        for state in MUTABLE_STATE:
            owner_group = assign.get(defined_in.get(state, ""), "")
            if owner_group == mod_name:
                continue                      # the owner DEFINES and MUTATES it: the bare name is correct here
            hits = len(re.findall(r"(?<![\w.])" + state + r"\b", txt))
            if not hits:
                continue
            owner_mod = Path(dict((n, p) for n, p, _d in LAYERS)[owner_group]).stem
            txt = re.sub(r"(?<![\w.])" + state + r"\b", f"{owner_mod}.{state}", txt)
            if f"from pipeline import {owner_mod}" not in txt:
                # ANCHOR MUST BE FAIL-CLOSED. MEASURED: the driver has NO `from __future__` line (the pre-split
                # file never had one), so an insertion keyed on it silently did nothing and the module was left
                # reading `stage2_schema.X` with stage2_schema undefined - F821, caught by the lint below. The
                # anchor is now the DOCSTRING, which every module here is guaranteed to have, and the absence of
                # the docstring is a refusal rather than a shrug.
                dl = txt.splitlines(keepends=True)
                end = docstring_end(txt)
                if end is None:
                    print(f"REFUSED: {mod_path.name} has no module docstring to anchor the owner import after")
                    return 1
                # the import must land AFTER `from __future__ import annotations`, never before it (F404), so the
                # anchor is the LAST of the two prologue lines: docstring end, then any __future__ line after it.
                probe = end
                while probe < len(dl) and (not dl[probe].strip() or dl[probe].startswith("#")):
                    probe += 1
                if probe < len(dl) and dl[probe].startswith("from __future__"):
                    end = probe + 1
                dl.insert(end, f"\nfrom pipeline import {owner_mod}\n")
                txt = "".join(dl)
            changed = True
            print(f"  {mod_path.name}: {hits} read(s) of {state} rewritten to an ATTRIBUTE read on {owner_mod}")
        if changed:
            mod_path.write_text(txt, encoding="utf-8")

    for mod_name, mod_path in paths.items():
        txt = mod_path.read_text(encoding="utf-8")
        for state in MUTABLE_STATE:
            if assign.get(defined_in.get(state, "")) == mod_name:
                continue
            if f"    {state},\n" in txt:
                print(f"REFUSED: {mod_path.name} still imports {state} by value - an int COPY that never updates")
                return 1
    print("ok no module imports mutable state by value; every foreign read is an attribute read")

    # SELF-VERIFICATION. The rewrite above can introduce exactly one defect class - an UNDEFINED NAME - and a
    # tool that performs a write and does not check its own work is the defect this repo refuses (R5's task
    # clause, stated in config/r5_review_gate.yaml). F821 is the machine's own reading of that class.
    import subprocess

    files = [str(pth) for pth in paths.values()]
    proc = subprocess.run([sys.executable, "-m", "ruff", "check", "--select", "F821", *files],
                          capture_output=True, text=True)
    if "F821" in proc.stdout:
        print("REFUSED: the split would leave an UNDEFINED NAME (F821) - the move did not carry a binding:")
        print(proc.stdout[:2000])
        return 1
    print("ok F821 clean: every name the moved code reads is bound in the module that now holds it")
    print("\nNEXT: ruff --select F401 --fix on the six files, then the behavioural witnesses (canary, structural proof)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
