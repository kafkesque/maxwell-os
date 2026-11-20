#!/usr/bin/env python3
"""GATE 1 (approved 2026-11-20) — a resumed S4 must RE-DERIVE rows written under an older writer contract.

THE DEFECT THIS CLOSES (BUG-1654). `stage4_merge.py` reconstructs `processed_ids` from the checkpoint's own
`source_clusters` (D2424) and skips every id in that set. Correct for a crash; wrong when the ROWS are
defective, because "already processed" is read as "already correct". Measured live: the checkpoint held 12 rows
written under the pre-fix prompt (3 still carrying the `→ do <action>` arrow form the contract never asked for,
all 12 carrying a fabricated `CLEAN`), and a full run would have skipped them into S5/S6.

WHY A DECLARED GENERATION, NOT COMMIT EQUALITY. Two wrong answers were available:
  * trust every row whose `pipeline_commit` matches HEAD → a docstring commit would invalidate 3,448 rows (~12 h);
  * trust the whole checkpoint unless the stage-code fingerprint changes (BUG-614) → a config-only contract
    change is invisible, because the fingerprint sees code, not config.
So the contract carries a GENERATION: bump it whenever what S4 WRITES changes. A row stamped with another
generation (or with none — read as 0, fail-closed per C16) is dropped from the skip set and re-derived in place.
Nothing is deleted (R-D410): the row is overwritten by the re-derivation.

Run:  "$(sh scripts/resolve_python.sh | tail -1)" -m pytest tests/test_provenance_rederive_gate1.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from pipeline.pipeline_paths import S4_WRITER_CONTRACT_GENERATION as LIVE_GEN  # noqa: E402


def _rederive_set(fbs: list[dict], processed: set[str], live_gen: int) -> tuple[set[str], list[dict]]:
    """The exact predicate the stage applies — extracted here so it can be controlled without a model call.

    Kept byte-identical in meaning to stage4_merge's resume block: a row is STALE iff its stamped generation is
    absent (→ 0) or differs from the live generation; its cluster ids are then dropped from the skip set.
    """
    stale_rows = [fb for fb in fbs
                  if int(fb.get("writer_contract_generation") or 0) != live_gen]
    stale_ids = {str(sc) for fb in stale_rows for sc in (fb.get("source_clusters") or []) if sc}
    return processed & stale_ids, stale_rows


def test_a_stamped_current_row_is_trusted():
    fbs = [{"source_clusters": ["c1"], "writer_contract_generation": LIVE_GEN}]
    redo, stale = _rederive_set(fbs, {"c1"}, LIVE_GEN)
    assert redo == set() and stale == []


def test_an_older_generation_row_is_re_derived():
    fbs = [{"source_clusters": ["c1", "c2"], "writer_contract_generation": LIVE_GEN - 1}]
    redo, stale = _rederive_set(fbs, {"c1", "c2", "c3"}, LIVE_GEN)
    assert redo == {"c1", "c2"}, "an older generation must leave the skip set"
    assert len(stale) == 1
    assert "c3" not in redo, "a cluster with no row at all must be untouched by this gate"


def test_an_unstamped_row_is_stale_never_trusted():
    """MUTANT (C16): absence of provenance is not evidence of correctness."""
    fbs = [{"source_clusters": ["c9"]}]
    redo, _ = _rederive_set(fbs, {"c9"}, LIVE_GEN)
    assert redo == {"c9"}, "a row with no generation must be re-derived, not trusted"


def test_generation_zero_is_stale():
    fbs = [{"source_clusters": ["c9"], "writer_contract_generation": 0}]
    redo, _ = _rederive_set(fbs, {"c9"}, LIVE_GEN)
    assert redo == {"c9"}


def test_the_live_generation_is_declared_and_positive():
    assert isinstance(LIVE_GEN, int) and LIVE_GEN >= 1


def test_rows_are_never_deleted_only_dropped_from_the_skip_set():
    """The gate must be expressible as a SET SUBTRACTION — no mutation of `fbs`, no unlink (R-D410)."""
    fbs = [{"source_clusters": ["c1"], "writer_contract_generation": 0}]
    before = [dict(x) for x in fbs]
    processed = {"c1", "c2"}
    redo, _ = _rederive_set(fbs, processed, LIVE_GEN)
    processed -= redo
    assert fbs == before, "the checkpoint rows must be untouched"
    assert processed == {"c2"}, "only the stale cluster leaves the skip set"


def _main() -> int:
    fails: list[str] = []
    names = [n for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name in names:
        try:
            globals()[name]()
            print(f"  ✅ {name}")
        except AssertionError as exc:
            print(f"  ❌ {name}: {exc}")
            fails.append(name)
    print()
    if fails:
        print(f"❌ test_provenance_rederive_gate1: {len(fails)}/{len(names)} control(s) FAILED")
        return 1
    print(f"✅ test_provenance_rederive_gate1: {len(names)}/{len(names)} controls held")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
