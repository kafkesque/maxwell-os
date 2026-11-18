"""Executable contract for specs/retrieval_serving.spec.md.

The machine runner (pytest) is the grader. Do NOT edit a test to make it pass unless the
SPEC changes (R5: generator != verifier; R7: temp=0 on the runner). A local LLM may draft
a spec/test; the runner is the grade.
"""
from pathlib import Path

import pytest

import pipeline.retrieve as retrieve
from pipeline.pipeline_paths import CANONICAL_RUN

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = PROJECT_ROOT / "config" / "golden" / "retrieval_queries.yaml"


def _load_goldens():
    import yaml

    return yaml.safe_load(GOLDEN_PATH.read_text())["queries"]


def test_golden_set_pinned_to_canonical_run():
    """INV-1 (BUG-710): goldens must live in the served run, never a superseded one."""
    queries = _load_goldens()
    assert queries, "golden set is empty"
    for q in queries:
        assert q["verified_run"] == CANONICAL_RUN, (
            f"golden {q['query']!r} pinned to {q['verified_run']!r}, expected {CANONICAL_RUN!r}"
        )


def test_golden_anchors_are_names():
    """INV-1 (D-2939): the anchor is a NAME; the id is resolved per run."""
    for q in _load_goldens():
        assert q.get("expected_names"), f"golden {q['query']!r} has no expected_names"


def test_every_pool_leg_pins_to_canonical_run():
    """INV-2 (D-2881): each pool leg filters pipeline_run_id and binds CANONICAL_RUN."""
    import inspect

    for name in ("search_keyword", "search_fts", "search_vector"):
        src = inspect.getsource(getattr(retrieve, name))
        assert "pipeline_run_id" in src, f"{name} does not filter pipeline_run_id"
        assert "CANONICAL_RUN" in src, f"{name} does not bind CANONICAL_RUN"


def test_ranking_signal_is_not_a_dead_constant():
    """INV-3 (D-2537): the ranking ORDER BY must use a non-degenerate signal.

    The dead fallback is `ORDER BY borp_score DESC` — borp_score is retired debt (constant
    0.0, nothing writes it). Correct: _rank_sql() references confidence_score (D-2537), and
    that signal must VARY across served PASS rows. Red before the config flip; green after.
    """
    # Code-level: the rank clause must not be the dead borp_score fallback.
    rank_sql = retrieve._rank_sql()
    assert "borp_score" not in rank_sql, f"ranking still falls back to dead borp_score: {rank_sql!r}"
    assert "confidence_score" in rank_sql, f"ranking does not use confidence_score: {rank_sql!r}"

    # Data-level: the effective signal must vary across served PASS rows.
    conn = retrieve.get_conn()
    try:
        row = conn.execute(
            "SELECT COUNT(*), COUNT(DISTINCT confidence_score) FROM fbs "
            "WHERE pipeline_run_id = ? AND status = 'PASS'",
            (CANONICAL_RUN,),
        ).fetchone()
    finally:
        conn.close()
    n, distinct_vals = row[0], row[1]
    assert distinct_vals > 1, (
        f"effective ranking signal (confidence_score) is constant: {distinct_vals} distinct "
        f"across {n} served PASS rows"
    )



# ── INV-5 (D-2980): ONE production entry point - every serving surface is DECLARED ─────
import ast  # noqa: E402
import glob  # noqa: E402
import inspect  # noqa: E402

MATRIX_PATH = PROJECT_ROOT / "config" / "serving_call_sites.yaml"


def _matrix() -> dict:
    """The declared serving call-site matrix (this file is its declared reader - D-2669)."""
    import yaml

    return yaml.safe_load(MATRIX_PATH.read_text(encoding="utf-8"))


def _retrieve_calls(path) -> dict:
    """{enclosing function: {names called that are BOUND from pipeline.retrieve}}."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bound: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("pipeline.retrieve"):
            bound |= {a.asname or a.name for a in node.names}
    if path.name == "retrieve.py":  # the definition home: its own module-level defs are bound
        bound |= {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    out: dict = {}
    stack = ["<module>"]

    class _V(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node):
            f = node.func
            nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
            if nm in bound:
                out.setdefault(stack[-1], set()).add(nm)
            self.generic_visit(node)

    _V().visit(tree)
    return out


def _scope_files() -> list:
    return [Path(p) for pat in _matrix()["scope_globs"] for p in sorted(glob.glob(str(PROJECT_ROOT / pat)))]


def test_production_call_sites_route_through_the_dispatcher():
    """INV-5 (D-2980): a surface that SERVES must call the dispatcher, never a leg (D-2724)."""
    m = _matrix()
    disp = m["dispatcher"]
    missing = []
    for site in m["production_call_sites"]:
        calls = _retrieve_calls(PROJECT_ROOT / site["file"]).get(site["function"], set())
        if disp not in calls:
            missing.append(f"{site['file']}::{site['function']} (calls: {sorted(calls)})")
    assert not missing, (
        f"production serving call site(s) do NOT call the dispatcher {disp}() - the adopted "
        f"retrieval method (D-2724) is bypassed: {missing}"
    )


def test_leg_caller_inventory_is_declared_both_directions():
    """INV-5 (D-2980): every leg call is declared AND every declaration is live."""
    m = _matrix()
    legs = set(m["leg_functions"])
    measured: dict = {}
    for p in _scope_files():
        rel = str(p.relative_to(PROJECT_ROOT))
        for fn, calls in _retrieve_calls(p).items():
            hit = calls & legs
            if hit:
                measured[(rel, fn)] = hit
    declared = {(e["file"], e["function"]): set(e["legs"]) for e in m["leg_callers"]}
    undeclared = {f"{k[0]}::{k[1]}": sorted(v) for k, v in measured.items()
                  if k not in declared or not (v <= declared[k])}
    assert not undeclared, f"undeclared direct leg caller(s) - a silent bypass of the dispatcher: {undeclared}"
    stale = {f"{k[0]}::{k[1]}": sorted(v) for k, v in declared.items() if k not in measured}
    assert not stale, f"declared leg caller(s) that no longer exist (a declaration outliving its subject): {stale}"


def test_benchmark_measures_the_production_path():
    """INV-6 (D-2980): the harness must bench what serving DOES, not only A/B controls."""
    import pipeline.retrieval_benchmark as bench

    assert "production" in bench.DEFAULT_METHODS, f"no production leg in {bench.DEFAULT_METHODS}"
    assert "search(conn" in inspect.getsource(bench._leg_results), (
        "the harness has no leg that calls the dispatcher - the served path is unbechable (BUG-710)"
    )
    # 2026-11-07: the dispatcher call moved ONE HOP (into `_leg_results`, the single vocabulary shared with the
    # pool sheet), so this assertion follows the indirection instead of being weakened: BOTH halves must hold, or
    # the served path silently stops being benched and the harness measures A/B controls forever.
    assert "_leg_results(conn, name" in inspect.getsource(bench._run_method), (
        "the A/B legs no longer reach the dispatcher helper - the hop this assertion follows is broken"
    )
    import yaml

    cfg = yaml.safe_load((PROJECT_ROOT / "config" / "pipeline_config.yaml").read_text())
    legs = cfg["retrieval_benchmark"]["self_retrieval"]["legs"]
    assert "production" in legs, f"the label-free regression rail does not measure the served path: {legs}"


def test_candidate_pool_policy_has_one_home():
    """INV-7 (D-2980, corrected by D-3386/BUG-1335): the served pool is a CONSTANT width.

    The old pin asserted the defect — `_rerank_pool_size(10)` had to EQUAL
    `clamp(10*mult, floor, cap)`, i.e. the pool had to be a function of the caller's `limit`.
    That is what made top(10) differ from top(20)[:10] on 22 of 29 goldens. The pin now
    asserts the property callers actually rely on.
    """
    import pipeline.pipeline_paths as pp

    # (a) A CONSTANT: every k, including one at the declared width, returns the same pool.
    pools = {retrieve._rerank_pool_size(k) for k in (1, 5, 10, 20, 50, pp.RERANK_POOL_WIDTH)}
    assert pools == {pp.RERANK_POOL_WIDTH}, f"the served pool still varies with `limit`: {sorted(pools)}"

    # (b) An over-ask is REFUSED, never clamped. The silent clamp at the old cap is what hid
    #     the defect: a caller told 200 rows exist when the pool holds 100 read a lie.
    for over in (pp.RERANK_POOL_WIDTH + 1, pp.RERANK_POOL_WIDTH * 2):
        with pytest.raises(ValueError):
            retrieve._rerank_pool_size(over)

    # (c) The RRF CONTROL leg keeps its D2176 limit-dependent shape (D-2980). If this ever goes
    #     constant "for consistency", the A/B compares two instruments and the control is gone.
    assert retrieve._rrf_leg_pool_size(10) == min(10 * pp.RRF_LEG_POOL_MULTIPLIER, pp.RRF_LEG_POOL_CAP)
    assert retrieve._rrf_leg_pool_size(10) != retrieve._rrf_leg_pool_size(20), (
        "the raw-RRF control leg became limit-INVARIANT — D-2980 preserved its shape on purpose"
    )

    src = inspect.getsource(retrieve)
    for literal in ("min(max(limit * 5, 20), 100)", "min(limit * 5, 100)"):
        assert literal not in src, f"hardcoded pool literal is back in pipeline/retrieve.py: {literal!r}"


# ── INV-8 (D-3557): every serving surface DECLARES WHAT IT RECORDS, and the declaration is LIVE ──
#
# MEASURED 2026-11-18, the defect this invariant was cut for: four production call sites were
# declared and ONE recorded anything. `pipeline.feedback.mark_fb_retrieved` - the only writer of
# `fbs.usage_count`/`last_retrieved_at` - had exactly one caller, the human CLI. The MCP door, the
# surface agents actually use, opened the store `mode=ro` (correctly) and therefore could not count
# itself at all, so "the store has served 90 retrievals" and "the store has served everything it
# was ever asked for" are the same reading of the same 90 rows. D-2980's INVENTORY rule, applied to
# a fact nobody had declared: WHETHER A SURFACE COUNTS ITS OWN DEPLOYMENTS.

DISPOSITIONS = ("journal", "cli_counter", "none")
TELEMETRY_MIN_WHY = 20


def _calls_bound(path, module_suffix: str, names: set | None = None) -> dict:
    """{(file, enclosing function): {names BOUND from <module_suffix> that it calls}}.

    `names` NARROWS the binding to the declared writer(s). Without it the measurement answers "did
    this function touch that module at all", which is a different question: `pipeline.feedback`
    exports five names and only ONE of them writes the store counter, so an unfiltered reading
    indicted every module that merely READ a feedback wire (BOTH directions means the exact name).
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bound: set = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith(module_suffix):
            bound |= {a.asname or a.name for a in node.names}
    if names is not None:
        bound &= names
    if not bound:
        return {}
    out: dict = {}
    stack = ["<module>"]

    class _V(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Call(self, node):
            f = node.func
            nm = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else None)
            if nm in bound:
                key = (str(path.relative_to(PROJECT_ROOT)), stack[-1])
                out.setdefault(key, set()).add(nm)
            self.generic_visit(node)

    _V().visit(tree)
    return out


def _measured_calls(module_suffix: str, names: set | None = None) -> dict:
    """Every call to a name bound from <module_suffix>, across the declared serving scope."""
    measured: dict = {}
    for p in _scope_files():
        measured.update(_calls_bound(p, module_suffix, names))
    return measured


def _telemetry_faults(matrix: dict, journal_calls: set, counter_calls: set) -> list:
    """PURE: every way the deployment-telemetry declaration can disagree with the code.

    Both directions, because one direction alone passes on a declaration that has outlived its
    subject (BUG-488/BUG-542) or on a call nobody declared (a silent bypass).
    """
    faults: list = []
    telemetry = (matrix or {}).get("telemetry") or {}
    declared: dict = {}
    for entry in telemetry.get("surfaces") or []:
        key = (entry.get("file"), entry.get("function"))
        if key in declared:
            faults.append(f"DUPLICATE-SURFACE: {key[0]}::{key[1]} is declared twice")
        declared[key] = entry
        records = entry.get("records")
        if not str(entry.get("surface") or "").strip():
            faults.append(f"NO-LEDGER-KEY: {key[0]}::{key[1]} declares no `surface` name, so its rows cannot be grouped")
        if records not in DISPOSITIONS:
            faults.append(f"UNDECLARED-DISPOSITION: {key[0]}::{key[1]} records={records!r}, not one of {DISPOSITIONS}")
            continue
        if records == "none" and len(str(entry.get("why") or "").strip()) < TELEMETRY_MIN_WHY:
            faults.append(f"UNEXPLAINED-SILENCE: {key[0]}::{key[1]} records nothing and does not say why")
    for site in (matrix or {}).get("production_call_sites") or []:
        key = (site.get("file"), site.get("function"))
        if key not in declared:
            faults.append(f"UNMEASURED-SURFACE: {key[0]}::{key[1]} SERVES and declares no telemetry disposition")
    journal = {k for k, e in declared.items() if e.get("records") == "journal"}
    for key in sorted(journal):
        if key not in journal_calls:
            faults.append(f"DECLARED-BUT-SILENT: {key[0]}::{key[1]} declares records=journal and never calls the writer")
    for key in sorted(journal_calls):
        if declared.get(key, {}).get("records") != "journal":
            faults.append(f"UNDECLARED-WRITER: {key[0]}::{key[1]} records deployments no declaration accounts for")
    counted = {k for k, e in declared.items() if e.get("records") == "cli_counter"}
    for key in sorted(counted):
        if key not in counter_calls:
            faults.append(f"DECLARED-COUNTER-BUT-SILENT: {key[0]}::{key[1]} declares a live counter and never calls the writer")
    for key in sorted(counter_calls):
        if declared.get(key, {}).get("records") != "cli_counter":
            faults.append(f"UNDECLARED-COUNTER: {key[0]}::{key[1]} writes the store counter no declaration accounts for")
    return faults


def test_every_serving_surface_declares_what_it_records():
    """INV-8 (D-3557): the live declaration agrees with the code, in BOTH directions."""
    faults = _telemetry_faults(
        _matrix(),
        set(_measured_calls("pipeline.serving_events")),
        set(_measured_calls("pipeline.feedback", {"mark_fb_retrieved"})),
    )
    assert not faults, (
        "the deployment-telemetry declaration and the serving code disagree (D-3557):\n  "
        + "\n  ".join(faults)
    )


def test_the_telemetry_ledger_is_not_the_store():
    """INV-8 (D-3557): the door must not gain a write path to the thing it measures.

    The ledger exists because the MCP door opens the store `mode=ro` on purpose. If a later change
    taught the door to raise `usage_count` itself, that property would be gone and the ledger would
    be a second, weaker copy of a counter - so the module that owns the ledger is pinned to touching
    no database at all (C12: one home per fact).

    The pin is taken over the AST, not the text: this module's own docstring NAMES the columns it
    exists because of, and a text scan would red on the explanation rather than on the code (the
    BUG-726 shape one level up - the ruler measuring prose).
    """
    import ast as _ast

    tree = _ast.parse((PROJECT_ROOT / "pipeline" / "serving_events.py").read_text(encoding="utf-8"))
    imported: set = set()
    touched: set = set()
    for node in _ast.walk(tree):
        if isinstance(node, _ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, _ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
        elif isinstance(node, _ast.Name):
            touched.add(node.id)
        elif isinstance(node, _ast.Attribute):
            touched.add(node.attr)
    assert "sqlite3" not in imported, (
        "pipeline/serving_events.py imports sqlite3 - the deployment ledger must never hold a write "
        "path to the store it is measuring (D-3557)"
    )
    for forbidden in ("usage_count", "last_retrieved_at"):
        assert forbidden not in touched, (
            f"pipeline/serving_events.py references {forbidden!r} in CODE - the ledger records what was "
            "served; projecting the store's counters here would be a second home for the same fact (C12)"
        )


# ── INV-8 known-answer controls: the rule is shown to FAIL, not merely to pass ──────────────────
_CONTROL_MATRIX: dict = {
    "production_call_sites": [{"file": "a.py", "function": "serves"}],
    "telemetry": {
        "surfaces": [
            {"file": "a.py", "function": "serves", "surface": "a.serves", "records": "journal", "why": "the door"},
            {"file": "a.py", "function": "inner", "surface": "a.inner", "records": "none",
             "why": "an inner leg reached only from a caller that records"},
        ]
    },
}
_CONTROL_JOURNAL = {("a.py", "serves")}
_CONTROL_COUNTER: set = set()


def _control_faults(**overrides) -> list:
    matrix = overrides.get("matrix", _CONTROL_MATRIX)
    return _telemetry_faults(matrix, overrides.get("journal", _CONTROL_JOURNAL),
                             overrides.get("counter", _CONTROL_COUNTER))


def test_control_the_declared_shape_passes():
    """CONTROL: the reference declaration is clean, so every red below is the fault and not the rule."""
    assert _control_faults() == []


def test_control_a_serving_surface_that_declares_nothing_is_a_fault():
    """CONTROL (the measured defect): a production call site absent from the inventory is UNMEASURED."""
    broken = {"production_call_sites": _CONTROL_MATRIX["production_call_sites"] + [{"file": "b.py", "function": "door"}],
              "telemetry": _CONTROL_MATRIX["telemetry"]}
    faults = _control_faults(matrix=broken)
    assert any(f.startswith("UNMEASURED-SURFACE: b.py::door") for f in faults), faults


def test_control_a_journal_declaration_with_no_call_is_a_fault():
    """CONTROL: `records: journal` with no call to the writer is a promise the code does not keep."""
    faults = _control_faults(journal=set())
    assert any(f.startswith("DECLARED-BUT-SILENT: a.py::serves") for f in faults), faults


def test_control_a_writer_call_nobody_declared_is_a_fault():
    """CONTROL: a surface that starts recording without a declaration is a silent bypass."""
    faults = _control_faults(journal=_CONTROL_JOURNAL | {("c.py", "quiet")})
    assert any(f.startswith("UNDECLARED-WRITER: c.py::quiet") for f in faults), faults


def test_control_silence_must_be_explained_and_a_counter_must_be_called():
    """CONTROL: `records: none` without a reason, and `cli_counter` without the call, are both faults."""
    unexplained = {"production_call_sites": _CONTROL_MATRIX["production_call_sites"],
                   "telemetry": {"surfaces": [{"file": "a.py", "function": "serves", "surface": "a.serves",
                                               "records": "none", "why": "no"}]}}
    assert any(f.startswith("UNEXPLAINED-SILENCE: a.py::serves") for f in _control_faults(matrix=unexplained))
    counter = {"production_call_sites": _CONTROL_MATRIX["production_call_sites"],
               "telemetry": {"surfaces": [{"file": "a.py", "function": "serves", "surface": "a.serves",
                                           "records": "cli_counter", "why": "the human CLI"}]}}
    faults = _control_faults(matrix=counter, journal=set())
    assert any(f.startswith("DECLARED-COUNTER-BUT-SILENT: a.py::serves") for f in faults), faults
