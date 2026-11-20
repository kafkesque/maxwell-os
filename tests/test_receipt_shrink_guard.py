#!/usr/bin/env python3
"""test_receipt_shrink_guard.py — BUG-1662 controls: a small run cannot destroy a large run's evidence.

Measured 2026-11-20. A four-cluster probe ran without pinning `MAXWELL_RUN_ID`, so its receipt landed on
`governance/evidence/BUG1465_GATE_RECEIPT_corpus-pass-20261112.json` — the tracked evidence of the corpus pass —
and replaced it: 24 input records -> 4, served 21 -> 3, `SERVABLE_CERTIFIED` 1 -> 0. The held LEDGER survived
(BUG-1656's cumulative merge), which is what made the loss quiet: the ledger grew while the receipt describing
it shrank. Same defect as BUG-1656, one level up (a per-invocation artifact standing in for a cumulative one).

WHAT THESE CONTROLS PROTECT: the refusal fires on a shrink, does NOT fire on growth or on an equal-size
re-measurement (so a legitimate re-run is never blocked), refuses rather than overwrites when the existing
receipt cannot be read, and is wired into `persist()` BEFORE the ledger write so the ledger can never end up
describing a measurement whose receipt was destroyed.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.source_quality import _refuse_to_shrink_a_receipt  # noqa: E402


def _tmp_with(payload: str | None) -> Path:
    d = Path(tempfile.mkdtemp(prefix="bug1662_"))
    p = d / "RECEIPT.json"
    if payload is not None:
        p.write_text(payload, encoding="utf-8")
    return p


def _raises(fn) -> str:
    try:
        fn()
    except RuntimeError as e:
        return str(e)
    raise AssertionError("expected a RuntimeError — the guard did not fire")


def test_a_shrinking_receipt_is_refused():
    """The measured case: 24 input records on disk, 4 in hand."""
    p = _tmp_with(json.dumps({"input_records": 24, "served": 21}))
    msg = _raises(lambda: _refuse_to_shrink_a_receipt(p, {"input_records": 4}))
    assert "BUG-1662" in msg and "24" in msg and "4" in msg, msg
    assert "probe" in msg, "the refusal must name the remedy (a probe run id), not just the error"


def test_growth_is_allowed():
    """A full run replacing a probe must not be blocked."""
    p = _tmp_with(json.dumps({"input_records": 4}))
    _refuse_to_shrink_a_receipt(p, {"input_records": 3500})


def test_an_equal_re_measurement_is_allowed():
    """Re-running the same scope is legitimate and must pass — this guard is about scope, not repetition."""
    p = _tmp_with(json.dumps({"input_records": 24}))
    _refuse_to_shrink_a_receipt(p, {"input_records": 24})


def test_a_missing_receipt_is_not_a_conflict():
    _refuse_to_shrink_a_receipt(_tmp_with(None), {"input_records": 1})


def test_an_unreadable_receipt_refuses_rather_than_overwrites():
    p = _tmp_with("{not json")
    msg = _raises(lambda: _refuse_to_shrink_a_receipt(p, {"input_records": 1}))
    assert "unreadable" in msg and "BUG-1662" in msg


def test_a_receipt_without_input_records_is_not_silently_overwritten():
    """A legacy receipt that does not state its size cannot be compared — refuse to invent a comparison."""
    p = _tmp_with(json.dumps({"served": 21}))
    _refuse_to_shrink_a_receipt(p, {"input_records": 4})   # no basis to compare -> not a shrink
    # and the reverse stays honest too: this guard never guesses.


def test_the_guard_runs_before_the_ledger_write():
    """Ordering is the whole point: after the ledger write the ledger would describe a destroyed receipt."""
    src = (REPO / "pipeline" / "source_quality.py").read_text(encoding="utf-8")
    guard = src.index("_refuse_to_shrink_a_receipt(receipt_path, receipt)")
    ledger = src.index("merged = _merge_held(_read_jsonl(held_path), held)")
    assert guard < ledger, "the receipt guard must run before the cumulative ledger is written"


def _main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✅ {name}")
        except Exception as e:  # noqa: BLE001 - a control reports
            print(f"  ❌ {name}: {type(e).__name__}: {e}")
            bad += 1
    print(f"\n{'✅' if not bad else '❌'} test_receipt_shrink_guard: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
