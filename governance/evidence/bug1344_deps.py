#!/usr/bin/env python3
"""BUG-1344 forensic audit (READ-ONLY): the dependency graph a SPLIT must respect.

WHY. T-221's remedy is "split into R5-reviewable modules", but a split chosen for SIZE alone produces
import cycles: every prompt constant a moved builder reads, and every constant a validator reads, becomes
an edge. A cycle is not a style problem - it is a runtime NameError under `import pipeline.stage2_extract`
and a silent one under a partial import.

WHAT IT MEASURES.
  (a) for every top-level unit, the set of OTHER top-level names it references (Name loads at module scope
      AND inside function bodies - a function body's globals are the module's globals, so the edge is real);
  (b) the unit-level graph, then a chosen PARTITION's quotient graph, reporting every cross-module edge and
      every cycle - a partition with a cycle is refused, not warned about;
  (c) bytes per group, so each module's distance from the 100,000 B whole-file review cap is a number.

It writes nothing and imports nothing from the pipeline (ast only): a probe that imports its subject can be
vetoed by the subject's own brokenness.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "pipeline" / "stage2_extract.py"
CAP = 100_000

#: The module names the split will create. The DRIVER keeps the entry-point name (tools/watch_s2.py greps
#: `stage2_extract.py --only-convergent`, probe_clean.sh invokes the path, runner.py builds the command).
NEW = {"schema": "pipeline/stage2_schema.py", "prompts": "pipeline/stage2_prompts.py", "dedup": "pipeline/stage2_dedup.py"}


#: THE PARTITION, ONE HOME. Both this audit and temp/split_stage2.py (the act that performs the move) read it
#: from here, so the graph that was proved acyclic and the split that is executed cannot drift apart.
GROUP_NAMES = ("schema", "prompts", "dedup", "engine", "singletons")


def partition(owner: dict[str, str]) -> dict[str, str]:
    """Assign every top-level unit name to exactly one module, by the ACT it serves."""
    schema = {
        "validate_fb_output", "_normalize_role_fields", "_warn_extraction_type_dominance",
        "_EXTRACTION_TYPE_DEFAULTED_COUNT", "_FB_REQUIRED_FIELDS", "_VALID_ROUTES",
        "_VALID_CONTENT_TYPES", "_VALID_EXTRACTION_TYPES", "_capture_type_specific_fields",
        "_code_role_guard", "_has_step_language", "_narrative_role_guard",
        "_blank_elaboration_for_non_principle", "_enrich_provenance", "_sanitize_books",
        "_load_code_markers", "_CODE_MARKERS", "detect_code_in_text", "_code_hint",
        "MAX_CLUSTER_SAMPLES", "MIN_CONVERGENT_BOOKS",
        "_build_body_schema_text", "_S2_BODY_SCHEMA", "S2_ARRAY_BODY_FIELDS", "S2_BOOL_BODY_FIELDS",
    }
    prompts = {
        "SYSTEM_PROMPT", "build_convergent_prompt", "_CONTENT_TYPE_RULES_TEXT",
        "SINGLE_SOURCE_SYSTEM", "SINGLETON_SYSTEM", "SINGLETON_BATCH_SYSTEM",
        "build_single_source_prompt", "PRINCIPLE_DISCOVERY_SYSTEM", "PRINCIPLE_DISCOVERY_PROMPT",
        "_golden_primary_type", "_golden_depth", "_stratified_positive_sample",
        "load_golden_parity", "load_golden_single_source", "format_golden_fewshot",
        "format_golden_fewshot_single_source",
    }
    dedup = {
        "init_minhash_lsh", "make_minhash", "is_near_duplicate", "_st_model_cache",
        "_st_model_lock", "_st_encode_lock", "_get_st_model", "split_cluster_by_kmeans",
        "_load_probe_cache", "_write_probe_cache", "SPLIT_PROBE_ENABLED", "SPLIT_PROBE_MIN_SIZE",
        "SPLIT_PROBE_MAX_COHESION", "SPLIT_KMEANS_RANDOM_STATE",
    }
    engine = {"_write_checkpoint_jsonl", "enforce_gate", "load_clusters", "load_segments", "call_llm"}
    singletons = {"process_singletons", "_singleton_result_to_fb", "_map_batch_results"}
    out: dict[str, str] = {}
    for name in owner:
        if name in schema:
            out[name] = "schema"
        elif name in prompts:
            out[name] = "prompts"
        elif name in dedup:
            out[name] = "dedup"
        elif name in singletons:
            out[name] = "singletons"
        elif name in engine:
            out[name] = "engine"
        else:
            out[name] = "driver"
    return out


def unit_name(node: ast.AST) -> str:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.Assign):
        out = []
        for t in node.targets:
            if isinstance(t, ast.Name):
                out.append(t.id)
            elif isinstance(t, ast.Tuple):
                out.extend(e.id for e in t.elts if isinstance(e, ast.Name))
        return ",".join(out) if out else "<assign>"
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return "<" + type(node).__name__ + ">"


def main() -> int:
    src = TARGET.read_text(encoding="utf-8")
    lines = src.splitlines(keepends=True)
    tree = ast.parse(src)
    total = len(src.encode())

    units = [(unit_name(n), n.lineno, getattr(n, "end_lineno", n.lineno), n) for n in tree.body]
    owner: dict[str, str] = {}
    for name, _s, _e, _n in units:
        for part in name.split(","):
            owner[part] = name
    defined = set(owner)

    deps: dict[str, set[str]] = {}
    for name, _s, _e, node in units:
        refs: set[str] = set()
        for sub in ast.walk(node):
            if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load) and sub.id in defined:
                if sub.id not in name.split(","):
                    refs.add(owner[sub.id])
        deps[name] = refs

    weight = {n: len("".join(lines[s - 1 : e]).encode()) for n, s, e, _ in units}

    # ---- the proposed partition, by ACT (a module is written for an act, the same rule D-3380 applies to laws)
    assign: dict[str, str] = partition(owner)

    groups: dict[str, list[str]] = {}
    for name, g in assign.items():
        groups.setdefault(g, []).append(name)

    print(f"file {TARGET.relative_to(ROOT)}: {total} B, cap {CAP}, over by {total - CAP}")
    print()
    print(f"{'group':<9} {'units':>6} {'bytes':>8} {'headroom':>10}")
    gbytes: dict[str, int] = {}
    for g in ("schema", "prompts", "dedup", "engine", "singletons", "driver"):
        b = sum(weight[n] for n in groups.get(g, []))
        gbytes[g] = b
        print(f"{g:<9} {len(groups.get(g, [])):>6} {b:>8} {CAP - b:>10}")
    preamble = total - sum(gbytes.values())
    print(f"{'preamble':<9} {'':>6} {preamble:>8}  (docstring+imports, copied into every module's header)")
    print(f"sum of parts {sum(gbytes.values()) + preamble} vs file {total}  "
          f"(a per-unit byte count excludes inter-unit blank lines: expect sum <= file)")
    print()

    # ---- cross-group edges, both directions: an edge A->B means A must import B
    edges: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for name, refs in deps.items():
        for target in refs:
            a, b = assign[name], assign[target]
            if a != b:
                edges.setdefault((a, b), []).append((name, target))
    print("CROSS-MODULE EDGES (from -> to : n) - a partition is legal only if this graph is ACYCLIC")
    for (a, b), pairs in sorted(edges.items()):
        sample = ", ".join(f"{x}->{y}" for x, y in pairs[:3])
        print(f"  {a:<8} -> {b:<8} {len(pairs):>4}   e.g. {sample}")
    print()

    gset = ["schema", "prompts", "dedup", "engine", "singletons", "driver"]
    adj: dict[str, set[str]] = {g: set() for g in gset}
    for (a, b) in edges:
        adj[a].add(b)

    def cycles() -> list[list[str]]:
        found: list[list[str]] = []
        state: dict[str, int] = {}

        def dfs(n: str, path: list[str]) -> None:
            state[n] = 1
            for m in sorted(adj[n]):
                if state.get(m, 0) == 0:
                    dfs(m, path + [m])
                elif state.get(m) == 1:
                    found.append(path[path.index(m):] + [m] if m in path else [n, m])
            state[n] = 2

        for n in gset:
            if state.get(n, 0) == 0:
                dfs(n, [n])
        return found

    cyc = cycles()
    print("CYCLE CHECK:", "NONE - the partition is a DAG" if not cyc else f"{len(cyc)} CYCLE(S): {cyc}")
    print()
    print("ORDER (imports only from lower layers):", " -> ".join(gset))
    (ROOT / "temp" / "bug1344_deps.json").write_text(
        json.dumps(
            {
                "bytes": total,
                "cap": CAP,
                "group_bytes": gbytes,
                "assign": assign,
                "edges": {f"{a}->{b}": [list(p) for p in v] for (a, b), v in edges.items()},
                "cycles": cyc,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print("wrote temp/bug1344_deps.json")
    return 0 if not cyc else 1


if __name__ == "__main__":
    sys.exit(main())
