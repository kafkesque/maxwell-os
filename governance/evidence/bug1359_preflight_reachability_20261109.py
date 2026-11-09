"""bug1359_preflight_reachability_20261109.py — record BUG-1359 (the bench could not run its own preflight).

ONE WRITE. `tools/model_eval_suite.py`'s INTERPRETER preflight (D-3145/BUG-1131) was UNREACHABLE under the
invocation the module itself documents, and where it was reachable the refusal was a substring test the failure
path could not satisfy. Both limbs were found while trying to answer "is there a second R5 verifier", i.e. by
using the bench for its declared purpose — not by auditing it.

APPEND-ONLY: the block above the splice is preserved byte-for-byte and `append_lines` proves it.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1359_preflight_reachability_20261109.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "governance/evidence/bug1359_preflight_reachability_20261109.py"

BLOCK = """
## BUG-1359 (MED, FIXED 2026-11-09) — THE BENCH COULD NOT RUN ITS OWN PREFLIGHT: `ROOT` WAS APPENDED INSIDE ONE READER, SO THE INTERPRETER INVARIANT WAS UNREACHABLE, AND THE REFUSAL TESTED FOR A STRING THE FAILURE PATH NEVER PRODUCES

**HOW IT WAS FOUND.** Not by audit. By asking the bench the question it exists for — "is any other local model a
viable R5 reviewer?" — and being told `PREFLIGHT INTERPRETER: could not read the interpreter declaration:
ModuleNotFoundError No module named 'pipeline'` followed by the suite RUNNING ANYWAY. A preflight that reports a
fault and then proceeds is not a gate; it is a log line.

**LIMB A — THE INVARIANT WAS UNREACHABLE UNDER THE DOCUMENTED INVOCATION.** `tools/model_eval_suite.py` inserts
`_HERE` (`tools/`) at `sys.path[0]` (BUG-875's flat-sibling rule, correct and untouched), and appended `ROOT` only
LAZILY — inside `_verify_cfg()` (BUG-1128), which runs when a model row is graded. The INTERPRETER preflight runs
EARLIER, from `main()`, and imports `pipeline.pipeline_paths` ITSELF. Under the module's own documented usage
(`python3 tools/model_eval_suite.py ...`, its docstring, and `config/r5_review_gate.yaml#bench.harness`) `sys.path[0]`
is `tools/`, so that import raised `ModuleNotFoundError` and the preflight reported a DECLARATION it had never read.
BUG-1128's fix was right and landed INSIDE ONE READER: `_verify_cfg` got its ROOT, and every earlier reader kept
launch-shape dependence. One home, placed below the first consumer, is a second home for the same number (C12).

**LIMB B — AND THE REFUSAL WAS A SUBSTRING TEST THE FAILURE PATH COULD NOT SATISFY.** The preflight's only fatal
rule was `if any("cannot import" in f for f in _env_faults)`. The string `"cannot import"` is emitted by exactly one
producer: `pipeline_paths.python_env_faults()` (line 116), i.e. the path where the declaration was READ and found
wanting. The `except` path — the declaration could not be read at all, which is the MORE broken case — built the
message `"could not read the interpreter declaration: ..."`, which does not contain it. So the one failure this
preflight exists to name ("this interpreter cannot reach the declared modules") was the one it let through, and
the refusal it prints on the honest path was unreachable whenever the import itself was the problem. MEASURED
2026-11-09, A/B, both versions loaded from disk and driven with the same argv with `python_env_faults` forced to
raise (`temp/t_bug1359_ab.py`): on HEAD the interpreter refusal did NOT fire
(`interpreter_refusal_fired=False`) — that run was stopped only by the NEXT gate, and only because a concurrent
benchmark happened to be live; the env gate itself loaded and evaluated normally (its `check_environment` returned
a finding rather than raising), so on an IDLE tree the same HEAD invocation would have gone on to send requests
having never read the declaration. The fixed file prints the same PREFLIGHT line and then
`refusing to run: this interpreter cannot import the declared modules (BUG-1131)`
(`interpreter_refusal_fired=True`).

**THE REPAIR, TWO LIMBS, NO NEW CONFIG.**
  a. `if str(ROOT) not in sys.path: sys.path.append(str(ROOT))` at IMPORT TIME, above the sibling imports, with the
     comment naming this bug. Same value, same lowest-priority `append` (so a launcher under `temp/` still cannot
     shadow the repo's own `pipeline`), moved to where every reader inherits it.
  b. `_env_unreadable = True` in the `except` path, and the refusal reads `_env_unreadable or any("cannot import"
     in f ...)`. The except path is FAIL-CLOSED by construction instead of by string luck.

**WHAT IT DID NOT BREAK, MEASURED.** `--selftest` unchanged: `pool_decision controls: 7/7`. A live run now reaches
the ENV gate and is refused for the reason it should be (`requested_models_served: not in registry`). `ruff check
tools/model_eval_suite.py` reports the SAME 7 errors as HEAD, all pre-existing (1 B905, 1 E741, 2 I001, 3 unsafe-fix
candidates) — repaired deliberately NOT here, because repairing three unrelated lint families inside a sys.path fix
is the unmeasured-edit class this repo prices at every commit.

**WHAT IT COSTS AND WHAT IT DOES NOT.** No published bench number is invalidated: every `governance/r5_review_gate_bench.jsonl`
row was produced by a run that reached `_verify_cfg()` and therefore had ROOT anyway, so the rows are real readings
of real models. What was lost is the INVARIANT — the bench could not tell "this environment is undeclared" from
"this environment is fine", and the only reason it never mattered is that the launcher happened to be in the repo
root. That is luck holding, not a control working, and it is the same class as BUG-945 (a sync cut from a stale
register is a false green) and BUG-1315 (a floor read by a name nobody declares).
"""


def main() -> int:
    """Append the BUG-1359 record and prove the pre-image survives."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print("buglog:", rep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
