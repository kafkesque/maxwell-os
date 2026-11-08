#!/usr/bin/env python3
"""governance/evidence/bug1354_retry_demo.py — BUG-1354's acceptance demonstration.

Drives the REAL code paths, not a paraphrase of them:

  PART 1 — the pre-fix body is REPRODUCED VERBATIM IN-PROCESS (`_pre_fix`) and driven with the same
  stubs as the post-fix helper. It returns `[]`, so the caller's terminal line was `LLM failed` with no
  cause; and because `call_llm` reports failure by RETURNING None (not by raising), the pre-fix
  `except Exception:` branch never fired at all — the retry for the commonest failure was silent AND
  slept nothing.

  PART 2 — the REAL `pipeline.stage2_engine.call_llm` is driven twice through a patched
  `call_omlx_json` that raises. Without a sink the caller receives `None` and NOTHING else: the reason
  existed only as a printed line. With a sink it receives the exception, which is what makes a terminal
  line able to name the cause.

  PART 3 — the POST-FIX helper on the same stub: a marker naming 3/3 attempts, 1 distinct reason and the
  reason verbatim.

Exit 0 when the post-fix readings hold and the pre-fix readings are the defect.

Run:  /Users/barn/miniforge3/bin/python3 governance/evidence/bug1354_retry_demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

REPO: Path = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from pipeline.omlx_call import CircuitOpenError  # noqa: E402
from pipeline.stage2_engine import call_llm  # noqa: E402
from pipeline.stage2_extract import LLM_FAILED, call_llm_retrying  # noqa: E402

ATTEMPTS: int = 3


def _pre_fix(invoke: Any, attempts: int) -> tuple[Any, list[str]]:
    """The body that stood at pipeline/stage2_extract.py:722-742 before this remedy (verbatim shape).

    Only the model call is replaced by `invoke()`; the control flow, the unbound `except Exception:`,
    the literal sleep and the empty return are the pre-fix code. `sleep` is a no-op here so the demo does
    not spend the real backoff — the repair's behaviour on that axis is asserted by the pytest controls.
    """
    printed: list[str] = []
    result: Any = None
    for attempt in range(attempts):
        try:
            result = invoke()
            if result is not None:
                break
        except CircuitOpenError:
            raise
        except Exception:
            if attempt < attempts - 1:
                continue
    if result is None:
        printed.append("   (the loop returns []; no reason, no attempt count, no terminal detail)")
        return [], printed
    return result, printed


def _raises_every_time(_report: Any = None) -> Any:
    raise RuntimeError("socket closed")


def main() -> int:
    faults: list[str] = []

    # ── PART 1: the pre-fix body, same stub ────────────────────────────────────────────────────────
    pre_result, pre_lines = _pre_fix(_raises_every_time, ATTEMPTS)
    print("PART 1 — PRE-FIX body, a call that raises every attempt")
    print(f"  returned: {pre_result!r}")
    for line in pre_lines:
        print(line)
    if pre_result != []:
        faults.append(f"the pre-fix body no longer returns [] (got {pre_result!r})")

    # The layer that actually swallowed the reason: `call_llm` returns None, so the pre-fix
    # `except Exception:` never fires for the DOMINANT failure shape.
    def _returns_none_reporting_nothing() -> Any:
        return None

    pre_none, _ = _pre_fix(_returns_none_reporting_nothing, ATTEMPTS)
    print(f"  a call that returns None (call_llm's own failure shape) also returns: {pre_none!r}")
    if pre_none != []:
        faults.append("a None-returning call must reach the same empty return")

    # ── PART 2: the REAL call_llm, with and without the sink ──────────────────────────────────────
    print("\nPART 2 — the REAL call_llm through a raising client")

    def _boom(**_: Any) -> Any:
        raise OSError("omlx unreachable (demo)")

    import pipeline.omlx_call as _oc

    original = _oc.call_omlx_json
    _oc.call_omlx_json = _boom
    try:
        collected: list[BaseException] = []
        without_sink = call_llm("p", "s", "m", "omlx")
        with_sink = call_llm("p", "s", "m", "omlx", on_error=collected.append)
    finally:
        _oc.call_omlx_json = original

    print(f"  without on_error: returns {without_sink!r} — the reason exists only on stdout")
    print(f"  with    on_error: returns {with_sink!r}, reason carried = "
          f"{[f'{type(e).__name__}: {e}' for e in collected]}")
    if without_sink is not None or with_sink is not None:
        faults.append("the None-return contract changed for an existing caller")
    if len(collected) != 1:
        faults.append(f"the sink must receive exactly one exception, got {len(collected)}")

    # ── PART 3: the POST-FIX helper, same stub as PART 1 ──────────────────────────────────────────
    print("\nPART 3 — POST-FIX helper on the SAME raising stub")
    emitted: list[str] = []
    result, failure = call_llm_retrying(_raises_every_time, cid="demo-cluster", attempts=ATTEMPTS,
                                       sleep=lambda _s: None, emit=emitted.append)
    print(f"  returned: {result!r}")
    for line in emitted:
        print(line)
    print(f"  marker: {failure}")
    if result is not None or failure is None:
        faults.append("the post-fix helper must return (None, marker) on a total failure")
    elif not failure.get(LLM_FAILED):
        faults.append(f"the marker must be a {LLM_FAILED} row, got keys {sorted(failure)}")
    else:
        if failure.get("_last_error") != "RuntimeError: socket closed":
            faults.append(f"the last reason is not carried verbatim: {failure.get('_last_error')!r}")
        if failure.get("_attempts_failed") != ATTEMPTS or failure.get("_attempts_total") != ATTEMPTS:
            faults.append(f"attempt counts wrong: {failure}")
        if failure.get("_distinct_reasons") != 1:
            faults.append("3 identical failures must read as ONE distinct reason")

    print()
    if faults:
        for fault in faults:
            print(f"FAULT: {fault}")
        return 1
    print("OK — pre-fix: no reason, no count, `[]`. post-fix: attempts, distinct reasons, last reason.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
