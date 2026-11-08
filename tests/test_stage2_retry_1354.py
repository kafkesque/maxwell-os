"""BUG-1354 controls — the attempt loop is a READING, not a count of tries.

The defect: `pipeline/stage2_extract.py` retried a failed generation without keeping the reason. The
terminal line read `LLM failed` whatever had happened, so an operator could not tell an attempt that
had a chance from one that was paid for nothing — and at temp=0.0 an identical request returns
identical bytes, which is the case a retry cannot fix.

Three facts made the reason invisible, and each has a control below:
  1. `call_llm` catches its own transport exceptions and returns None, so an outer `except Exception`
     almost never fires — the reason died one layer BELOW the loop (control 1 and 7).
  2. a None return and a raised exception are the SAME event, but inline only the raise slept and only
     the raise was skipped on the terminal attempt (controls 2 and 5).
  3. the loop discarded what it had spent: attempts failing identically were indistinguishable from
     attempts failing differently (controls 3 and 4).

These are pure controls: no store, no model, no network — `invoke` is a stub, and `sleep`/`emit` are
injected so the reading is asserted rather than the wall clock. `CircuitOpenError` is exercised through
the REAL `call_llm` to prove the breaker still terminates instead of being retried (D2211).
"""

from __future__ import annotations

from typing import Any

import pytest

from pipeline.omlx_call import CircuitOpenError
from pipeline.stage2_engine import call_llm
from pipeline.pipeline_paths import S2_RETRY_BACKOFF_SECONDS
from pipeline.stage2_extract import (
    LLM_FAILED,
    NO_RESULT_REASON,
    call_llm_retrying,
    llm_failure_of,
)

ATTEMPTS: int = 3


class _Recorder:
    """Records what the loop emitted and how long it waited — no wall clock in a control."""

    def __init__(self) -> None:
        self.lines: list[str] = []
        self.slept: list[float] = []

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)


# ── control 1: a raised exception survives as the terminal reason ────────────────────────────────────
def test_a_raised_exception_is_kept_as_the_terminal_reason() -> None:
    """Pre-fix the raise was bound by `except Exception:` — nothing kept, `[]` returned."""
    rec = _Recorder()

    def boom(_report: Any) -> dict | list | None:
        raise RuntimeError("socket closed")

    result, failure = call_llm_retrying(boom, cid="c1", attempts=ATTEMPTS,
                                       sleep=rec.sleep, emit=rec.emit)

    assert result is None
    assert failure is not None
    assert failure[LLM_FAILED] is True
    assert failure["_last_error"] == "RuntimeError: socket closed"
    assert failure["_attempts_failed"] == ATTEMPTS == failure["_attempts_total"]
    assert len(rec.slept) == ATTEMPTS - 1, "one backoff BETWEEN attempts, none after the last"


# ── control 2: a None return is a failed attempt too ────────────────────────────────────────────────
def test_a_none_return_is_a_failed_attempt_and_says_so() -> None:
    """`call_llm` reports failure by RETURNING None. Inline that attempt was never logged or slept."""
    rec = _Recorder()

    def nothing(_report: Any) -> dict | list | None:
        return None

    result, failure = call_llm_retrying(nothing, cid="c2", attempts=ATTEMPTS,
                                       sleep=rec.sleep, emit=rec.emit)

    assert result is None
    assert failure is not None
    assert failure["_last_error"] == NO_RESULT_REASON
    assert failure["_attempts_failed"] == ATTEMPTS
    assert len(rec.lines) == ATTEMPTS, "every attempt is named, including the terminal one"
    assert "NO further attempt" in rec.lines[-1]
    assert "NO further attempt" not in " ".join(rec.lines[:-1])


# ── control 3: the reason the CALL reported is the reason kept ──────────────────────────────────────
def test_the_reason_the_call_reported_itself_is_the_reason_kept() -> None:
    """THE control for the layer fix: `call_llm` catches, reports through the sink, returns None.

    Without the sink this reason is unreachable — the loop sees only `None` and would report
    NO_RESULT_REASON, i.e. "no reason", which is precisely the state the bug describes.
    """
    rec = _Recorder()

    def reports_then_fails(report: Any) -> dict | list | None:
        report(ValueError("cold reload: content missing"))
        return None

    result, failure = call_llm_retrying(reports_then_fails, cid="c3", attempts=ATTEMPTS,
                                        sleep=rec.sleep, emit=rec.emit)

    assert result is None
    assert failure is not None
    assert failure["_last_error"] == "ValueError: cold reload: content missing"
    assert NO_RESULT_REASON not in str(failure["_last_error"])


# ── control 4: identical vs different failures are DISTINGUISHABLE ──────────────────────────────────
def test_distinct_reasons_separate_a_repeat_from_a_new_failure() -> None:
    """The quantity the loop silently ignored: 3 attempts / 1 distinct reason is one failure paid 3x."""
    rec = _Recorder()

    def same(_report: Any) -> dict | list | None:
        raise TimeoutError("read timeout")

    _, repeated = call_llm_retrying(same, cid="c4a", attempts=ATTEMPTS, sleep=rec.sleep, emit=rec.emit)
    assert repeated is not None
    assert repeated["_distinct_reasons"] == 1, "an identical request failed identically three times"

    messages: list[str] = ["first", "second", "third"]

    def different(_report: Any) -> dict | list | None:
        raise TimeoutError(messages.pop(0))

    _, varied = call_llm_retrying(different, cid="c4b", attempts=ATTEMPTS,
                                  sleep=rec.sleep, emit=rec.emit)
    assert varied is not None
    assert varied["_distinct_reasons"] == ATTEMPTS
    assert varied["_last_error"] == "TimeoutError: third", "the LAST reason, not the first"


# ── control 5: success stops the loop, and only between attempts is there a wait ────────────────────
def test_success_on_a_later_attempt_returns_the_result_and_stops() -> None:
    rec = _Recorder()
    calls: list[int] = []

    def succeeds_second(report: Any) -> dict | list | None:
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("warmup")
        return {"route": "FB", "name": "x"}

    result, failure = call_llm_retrying(succeeds_second, cid="c5", attempts=ATTEMPTS,
                                        sleep=rec.sleep, emit=rec.emit)

    assert failure is None, "a result is never accompanied by a failure marker"
    assert result == {"route": "FB", "name": "x"}
    assert len(calls) == 2, "no attempt is spent after success"
    assert rec.slept == [S2_RETRY_BACKOFF_SECONDS]


# ── control 6: the breaker's own verdict is never retried ───────────────────────────────────────────
def test_circuit_open_propagates_without_a_second_attempt() -> None:
    """D2211: the breaker has already judged. Retrying it here would spend attempts on an open circuit."""
    rec = _Recorder()
    calls: list[int] = []

    def open_circuit(_report: Any) -> dict | list | None:
        calls.append(1)
        raise CircuitOpenError("breaker open")

    with pytest.raises(CircuitOpenError):
        call_llm_retrying(open_circuit, cid="c6", attempts=ATTEMPTS, sleep=rec.sleep, emit=rec.emit)

    assert len(calls) == 1
    assert rec.slept == []
    assert rec.lines == []


# ── control 7: the REAL call_llm hands its caught exception to the sink ─────────────────────────────
def test_call_llm_reports_the_exception_it_catches(monkeypatch: pytest.MonkeyPatch) -> None:
    """The layer that actually swallowed the reason. `call_omlx_json` is imported inside the function,
    so patching it at its own module is the same object call_llm resolves."""
    seen: list[BaseException] = []

    def boom(**_: Any) -> Any:
        raise OSError("omlx unreachable")

    monkeypatch.setattr("pipeline.omlx_call.call_omlx_json", boom)

    result = call_llm("p", "s", "m", "omlx", on_error=seen.append)

    assert result is None, "the None-return contract is unchanged for every existing caller"
    assert len(seen) == 1
    assert isinstance(seen[0], OSError)
    assert str(seen[0]) == "omlx unreachable"


def test_call_llm_without_a_sink_keeps_the_old_signature_and_returns_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No sink, no behaviour change: the default must not be a required argument."""
    def boom(**_: Any) -> Any:
        raise OSError("omlx unreachable")

    monkeypatch.setattr("pipeline.omlx_call.call_omlx_json", boom)

    assert call_llm("p", "s", "m", "omlx") is None


# ── control 8: a transport failure is not a schema failure and not a NULL ───────────────────────────
def test_a_transport_failure_gets_its_own_marker() -> None:
    """Three facts, three representations (the BUG-1343 lesson applied to the failure side)."""
    rec = _Recorder()

    def boom(_report: Any) -> dict | list | None:
        raise RuntimeError("nope")

    _, failure = call_llm_retrying(boom, cid="c8", attempts=1, sleep=rec.sleep, emit=rec.emit)

    assert failure is not None
    assert failure[LLM_FAILED] is True
    assert "_failed" not in failure, "a failed call is not a schema failure"
    assert "_null" not in failure, "a failed call is not a judgement about the passage"
    assert failure["cluster_id"] == "c8", "the row names its cluster, so it can be acted on"
    assert LLM_FAILED == "_llm_failed", "the marker's NAME is the declaration (a control on the string)"


# ── control 9: the caller can find the marker among mixed rows, and a clean list is clean ───────────
def test_llm_failure_of_finds_the_marker_and_leaves_a_clean_list_alone() -> None:
    marker = {LLM_FAILED: True, "cluster_id": "c9"}

    assert llm_failure_of([{"_null": True}, marker]) is marker
    assert llm_failure_of([{"_null": True}, {"name": "fb"}]) is None
    assert llm_failure_of([]) is None
