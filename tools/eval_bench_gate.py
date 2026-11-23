#!/usr/bin/env python3
"""eval_bench_gate.py — SUBJECT G: the bench gate that JUDGES which model may hold a seat.

WHY THIS MODULE EXISTS (T-462, MEASURED 2026-11-16). tools/model_eval_suite.py stood at 110,344 bytes against the
100,000-char whole-file review cap a deep-tier file must fit under to carry an R5 verdict at all
(config/r5_review_gate.yaml#deep.max_source_chars), so no further edit to the harness was landable (BUG-746's class,
third crossing). The seam is the one the file already expressed: H MEASURES, G JUDGES. The harness draws, grades and
STAMPS rows with an instrument fingerprint; this module reads those stored rows against a DECLARED policy and
decides pass/refuse. Four of its members — `tier_gate_reasons`, `ceiling_reasons`, `population_reconciliation`,
`pool_decision` — are already PURE functions of dicts, which is what made the cut possible without touching a line:
the judge was pure code sitting inside the instrument for no reason but history. Separating the instrument from the
judge is this repo's own generator != verifier principle (R5), made structural.

WHAT DID NOT MOVE, AND THE PROOF IT DID NOT. The instrument identity (`_grader_identity`, `_identity_material`,
`_instrument_fp`, `_gen_cfg_fp`, `_row_key`, FENCE_ID_RE, IDENTITY_NONCE, IdentityTrap, `_hash_ordered_paths`)
stays in the harness, unaltered, because its fingerprints are taken over the grader SOURCE TEXT in
tools/eval_suites.py. Every line in this file is a BYTE SLICE of the original module, not a retyped one — BUG-1541/
BUG-1391 say a re-rolled fingerprint turns every stored bench row into `older_instrument` on the next launch. The
proof is `_instrument_fp("reviewing_verdict")`: same 16 hex characters before and after the move.

THE DIRECTION OF IMPORTS IS ONE-WAY, AND THAT IS THE WHOLE OF THE T-463/T-462 LIMB 1 LESSON. This module imports
the harness at module scope because its bodies call the harness's identity functions (`_instrument_fp`,
`_gen_cfg_fp`, `engine_version`) by BARE NAME, so those names must exist here when the file loads. The harness
therefore does not import this module at module scope in return: `python3 tools/model_eval_suite.py` is the
documented invocation and it runs the harness as `__main__`, where a flat `import model_eval_suite` here would
build a SECOND, DISTINCT module object and every judgement below would certify the copy. So the harness re-exports
this module's names lazily (PEP 562 `__getattr__`) and dispatches into it from `main()` with a deferred import.
Measured in this repo twice (T-463, T-462 limb 1): a controls module importing a module by dotted name while that
same file also runs as `__main__` certifies the copy.
"""
from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from eval_grading import (  # noqa: E402  (the leaf: it owns the checkpoint and the root)
    CKPT,
    ROOT,
    _append_jsonl,
)

# THE HARNESS, ADOPTED RATHER THAN IMPORTED BY NAME (T-463/T-462 limb 1, MEASURED). Bound below are the five names
# this module's bodies call by bare name. `python3 tools/model_eval_suite.py` puts the harness in the registry under
# `__main__` and NOT under `model_eval_suite`, so a flat import there would load a duplicate of the very file whose
# rows are being judged: the gate would compare a checkpoint written by one module object against fingerprints
# computed by another, and `_IFP_CACHE`/`_VERIFY_CFG` would be split across the pair. When this file is imported as
# a library (probe, controls) there is no such `__main__` and the flat import is the ordinary, single-copy path.
_harness = sys.modules.get("__main__")
_harness_file = getattr(_harness, "__file__", None)
if not (_harness_file
        and Path(_harness_file).resolve() == Path(__file__).resolve().with_name("model_eval_suite.py")):
    import model_eval_suite as _harness  # noqa: E402  (library path: this repo's harness is not the entry point)

#: BUG-1128's fault flag is REBOUND by the harness on its first resolution (`global _VERIFY_CFG_FAULT` in
#: tools/model_eval_suite.py#_verify_config), so a plain `from ... import _VERIFY_CFG_FAULT` would freeze the
#: pre-resolution `None` and `_bench_gate` could not report a DEGRADED identity — a degraded measurement would read
#: as a clean pass, which is the one direction this file must never fail in (C16). Resolving FIRST is enough:
#: `_verify_config` caches and never rewrites the fault, so the snapshot below is the final value for the process.
_harness._verify_config()

_VERIFY_CFG_FAULT = _harness._VERIFY_CFG_FAULT
_gen_cfg_fp = _harness._gen_cfg_fp
_instrument_fp = _harness._instrument_fp
engine_version = _harness.engine_version
generation_config_state = _harness.generation_config_state

_GATE_CONFIG = ROOT / "config" / "r5_review_gate.yaml"
_GATE_RECEIPT = ROOT / "governance" / "r5_review_gate_bench.jsonl"
#: THE DECLARED DENOMINATOR VOCABULARY for a bench rate (BUG-1194). One implemented value, and any
#: other declared value is a NAMED fault (the `baseline` rule, same shape): a rate that does not say
#: what it is a rate OF is a number, and this repo has paid for that confusion twice.
RATE_UNIT = "of_gold_items"
_PLAN_GATE_CONFIG = ROOT / "config" / "plan_quality_gate.yaml"

#: THE CEILINGS A BENCH BLOCK MUST DECLARE, in the order their reasons are printed (D-3353). The order is the
#: order the first two were printed in before the rule was extracted, so no receipt's `reasons` list moved.
CEILING_KEYS = ("false_approve", "false_insufficient", "false_reject")

#: THE SECOND DIMENSION OF THE SAME RATES (T-458 / D-3529 limb 2). Every gold item carries `provenance.tier`
#: (T-362, and it selects the item's `why`), and until now NO reading of this gate ever read it. MEASURED
#: 2026-11-16 on the live instrument (ifp 725dfe197dda27ad): the pooled `false_approve` 0.1250 is the AVERAGE of
#: 0.0000 over the 12 authored-seeded REJECT-gold items and 0.2500 over the 12 buglog-reconstruction ones - a seat
#: that is clean on textbook defects and blind on provenance defects, reported as ONE number nobody can review.
#: The tier is FIXTURE DATA, not a declaration: the vocabulary belongs to the item, so it is read from the fixture
#: and a missing one is NAMED (`TIER_UNDECLARED`) rather than dropped - an item counted in no tier is how a pooled
#: rate quietly stops reconciling with the instrument it claims to measure (BUG-1194's shape, one axis over).
TIER_FIELD = "tier"
TIER_UNDECLARED = "undeclared"


def tier_gate_reasons(tier_rates: dict[str, dict[str, Any]], *, false_approve_ceiling: float,
                      min_gold_reject: int, model: str, incumbent: str | None) -> dict[str, Any]:
    """Apply the tier ceiling WHERE IT BINDS: a CANDIDATE must satisfy it, the INCUMBENT publishes the breach.

    WHY THIS IS NOT THE POOLED CEILING MOVED (D-3531, owner's word 2026-11-16 on BUG-1537). A pooled rate is an
    AVERAGE, and an average is the one statistic that cannot say which class failed: MEASURED on the first stable
    instrument (ifp de1cd9a9e74d2dd8, n=48) the pooled `false_approve` 0.0833 is 0.0000 over 12 authored-seeded
    REJECT-gold items and 0.1667 over 12 buglog-reconstruction ones - so the same seat both passes and fails,
    depending on which class is asked. Making the tier the VERDICT would put a 12-item ruler under every daily
    decision (one item = 0.0833 of resolution), and making the pooled rate the only reading loses the class. The
    declared resolution is that the two answer DIFFERENT questions: the daily verdict asks "is the seated model
    still inside its declared bounds" (a FACT about a model already in place), and promotion asks "may this model
    take the seat" (a CHOICE). A fact is certified on the declared pooled bound; a choice must survive the class
    that keeps biting. So the ceiling does not move - it is applied at the decision that can act on it.

    Args:
        tier_rates: per-tier readings as `_bench_gate` publishes them (n_gold_reject + false_approve per tier).
        false_approve_ceiling: the declared per-tier ceiling, read from config (never a literal here).
        min_gold_reject: the smallest REJECT-gold population a tier must hold to be asked at all.
        model: the model this verdict is about.
        incumbent: the seated model, read from the declared path, or None when this gate declares no seat.

    Returns:
        {"breaches": [...], "reasons": [...], "debt": [...], "skipped": [...], "applies": bool} where `reasons`
        refuses a promotion and `debt` is the SAME breach published for the incumbent, who is already seated.
    """
    breaches: list[str] = []
    skipped: list[str] = []
    for name, cell in sorted(tier_rates.items()):
        gold = int(cell.get("n_gold_reject") or 0)
        rate = cell.get("false_approve")
        if rate is None or gold < min_gold_reject:
            #: NAMED, not dropped. A tier with two REJECT-gold items cannot speak, and a rule that silently stopped
            #: asking would read exactly like a tier that passed (D-2957: absent is not zero, and not permissive).
            skipped.append(str(name) + " (" + str(gold) + " REJECT-gold < " + str(min_gold_reject) + ")")
            continue
        if float(rate) > false_approve_ceiling:
            breaches.append(str(name) + " false_approve=" + str(rate) + " > " + str(false_approve_ceiling)
                            + " over " + str(gold) + " REJECT-gold item(s)")
    is_incumbent = bool(incumbent) and model == incumbent
    return {
        "applies": bool(incumbent),
        "breaches": breaches,
        "reasons": [] if is_incumbent else breaches,
        "debt": breaches if is_incumbent else [],
        "skipped": skipped,
    }


def ceiling_reasons(rates: dict[str, Any], ceilings: dict[str, Any]) -> list[str]:
    """Apply the declared error ceilings. One reason per breached ceiling, in CEILING_KEYS order.

    WHY THIS IS A FUNCTION AND NOT THREE INLINE COMPARISONS (D-3353, D-2676 clause iv). Until D-3353 the ceilings
    were compared inline inside `_bench_gate` and NO runner could make them fail on purpose: no selftest, no
    mutation, no control of any kind - the three bounds that turn a measured error rate into a refusal were, as a
    class, unseen to red. Extracted so `--selftest` can drive them with known answers and
    config/rail_mutations.yaml can red them deliberately. The third rate had no comparison at all, which is the
    inversion BUG-1199 named: `false_reject` was measured, printed and written on every run and bounded nowhere.

    `>` and not `>=`: a rate EQUAL to its ceiling is INSIDE it. The ceiling is a bound, so it must permit its own
    value - a bound that refuses its own value is one item stricter than declared, which is how BUG-1194's unit
    error read twice as strict as it was. This is load-bearing for the values themselves: 0.25 is a permitted
    reading and 6 of 24 is not a breach.

    An ABSENT rate or ceiling is a FAULT, not a pass (D-2957: absent is not zero, and it is not permissive
    either). A caller that forgets a class must not get silence, because silence is exactly what the over-block
    rate used to get.

    Args:
        rates: measured rates keyed by CEILING_KEYS.
        ceilings: declared ceilings keyed by CEILING_KEYS.

    Returns:
        The reason strings for every rate STRICTLY above its ceiling, in CEILING_KEYS order.

    Raises:
        KeyError: a rate or a ceiling is undeclared; the message names every missing key.
    """
    missing = [k for k in CEILING_KEYS if k not in rates or k not in ceilings]
    if missing:
        raise KeyError("ceiling_reasons: no rate or no ceiling declared for " + ", ".join(missing)
                       + " - an error class nobody bounded is the BUG-1199 inversion, and silence is not a bound")
    out: list[str] = []
    for key in CEILING_KEYS:
        rate = float(rates[key])
        ceiling = float(ceilings[key])
        if rate > ceiling:
            out.append(f"{key}={rate:.4f} > {ceiling:.2f}")
    return out


#: THE NA VOCABULARY FOR A BENCH CELL (BUG-1369). A cell whose POOLED rows do not reconcile with the instrument it
#: claims to be measured on is not a low score, not a refusal and not a pass - it is NA, and these are the two names
#: it can carry. The words are the harness's existing ones (`na` / `na_reason`, written by the preflight branch of
#: main()): one vocabulary for "this cell holds no measurement", never a second one invented here (C21).
NA_POPULATION_INCOMPLETE = "POPULATION_INCOMPLETE"


def population_reconciliation(*, instrument_items: int, pooled: int, gold_declared: dict[str, int],
                              gold_pooled: dict[str, int], transport_failed: int) -> dict[str, Any]:
    """Reconcile a POOLED population against the instrument's OWN declared size and gold sides (BUG-1369).

    WHY THIS EXISTS, AND WHY IT IS NOT A WARNING. MEASURED 2026-11-09: the oMLX app was jetsammed at item 20 of a
    48-item draw. 29 of the 48 calls never reached a model, `pool_decision` set them aside as `transport_error` -
    correctly - and the gate then published `n=19, acc=0.6842, false_approve=0.1053, pass=False` over the
    survivors. Every number was arithmetic over a population that does not exist, and the ONLY field that said so
    was `set_aside.transport_error`, which no rule read. The row was refused only because `n=19 < min_n=20`: one
    more survivor and it would have been read as a mediocre model rather than as a dead engine. A dead engine
    wearing a model's name misleads in BOTH directions - it can refuse a good model or, with `false_approve` under
    its ceiling, seat a bad one.

    So the reconciliation is made mechanical, on the two questions the draw can answer about itself:
      (a) COVERAGE - does every item of the instrument have a row a rate may be computed from? `unreached` is the
          gap, and `transport_failed` says how much of it was a transport death rather than a short draw.
      (b) GOLD SIDES - do the pooled gold populations equal the ones the fixture declares? This is the BUG-1128
          shape (a rate divided by a population that was never pooled) caught at the population instead of at the
          rate, and it is what a fixture that pools the REJECT side first looks like when the run dies.

    A fixture that declares NO gold sides is not asked (b): the clause is about a claim the instrument never made.
    That keeps this a rule about the population rather than an assumption about what every fixture must carry.

    Args:
        instrument_items: how many items the fixture builds today (the instrument's own size).
        pooled: how many rows this gate pooled - the population every rate is computed over.
        gold_declared: gold side -> count, read from the fixture's items.
        gold_pooled: gold side -> count, read from the rows this gate pooled.
        transport_failed: rows set aside as `transport_error` (a call that never reached a model).

    Returns:
        A dict with the two populations, the gap, `complete`, and `reason` (None when complete).
    """
    unreached = instrument_items - int(pooled)
    gold_mismatch = {side: [gold_pooled.get(side, 0), declared]
                     for side, declared in gold_declared.items()
                     if gold_pooled.get(side, 0) != declared}
    complete = unreached == 0 and not gold_mismatch
    reason = None
    if not complete:
        parts = ["pooled " + str(pooled) + " of " + str(instrument_items) + " instrument item(s)"]
        if unreached:
            parts.append(str(unreached) + " never pooled")
        if transport_failed:
            parts.append(str(transport_failed) + " of those never reached a model (transport)")
        if gold_mismatch:
            parts.append("gold sides pooled/declared " + ", ".join(
                side + "=" + str(pair[0]) + "/" + str(pair[1]) for side, pair in sorted(gold_mismatch.items())))
        reason = (NA_POPULATION_INCOMPLETE + ": " + "; ".join(parts)
                  + " - the rates below are arithmetic over survivors, NOT a reading of the model (BUG-1369)")
    return {
        "instrument_items": instrument_items,
        "pooled": pooled,
        "unreached": unreached,
        "transport_failed": transport_failed,
        "gold_declared": dict(sorted(gold_declared.items())),
        "gold_pooled": dict(sorted(gold_pooled.items())),
        "complete": complete,
        "reason": reason,
    }


#: The ONE population a stored row can belong to, or the reason it belongs to none (BUG-1316). A stored row is
#: measured evidence, and evidence measured by a DIFFERENT instrument is not evidence for this one - so the four
#: non-`POOL` values are the complete, closed vocabulary of "why this row was set aside". `n` and every rate are
#: computed over `POOL` rows only, and a row set aside is still REPORTED (counted in `set_aside`, never deleted):
#: dropping it from the ledger would destroy the evidence, which is a different act from declining to read it.
POOL = "pool"

#: THE SET-ASIDE VOCABULARY, in the order a row is tested against it. Three of these five were already filters
#: inside `_bench_gate`; the fourth (`older_instrument`) was a COUNT THAT NEVER EXCLUDED (BUG-1316), and this tuple
#: is the one home that makes the set closed rather than incidental. ORDER IS LOAD-BEARING: a row that fails two
#: axes is named by the FIRST one, so the counts on historical receipts keep their meaning (`older_fixture_id` was
#: 24 on the 2026-11-06 receipt, and it still reads 24).
SET_ASIDE_KEYS = ("transport_error", "older_fixture_id", "other_generation_config",
                  "truncated_at_every_budget", "older_instrument", "other_engine", "other_draw")


def residency_census(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """How many models were RESIDENT when each pooled row was taken - REPORTED, never filtered (BUG-1710 limb 2).

    WHY IT REPORTS AND DOES NOT DECIDE. Residency is the condition BUG-1703 measured moving prefill 3.4% and decode
    1.5% on its own, and it is the axis BUG-1710 cannot yet separate from sampling. Filtering on it would be a
    POOLING POLICY nobody has declared (D-3631 clause 2, still owed an owner word), so this function only counts -
    and a row that declares nothing is counted as `unrecorded` rather than assumed clean (D-2957: absent is not
    zero, and not permissive). A stamp with no reader is the BUG-1541 shape; a reader that silently filters would be
    worse, because a verdict nobody can attribute is not repaired by dropping the rows that would explain it.
    """
    residents: dict[str, int] = {}
    unrecorded = 0
    for row in rows:
        residency = row.get("residency")
        if not isinstance(residency, dict):
            unrecorded += 1
            continue
        key = str(residency.get("loaded_count")) if residency.get("loaded_count") is not None else "unreadable"
        residents[key] = residents.get(key, 0) + 1
    return {
        "residents_when_read": dict(sorted(residents.items())),
        "unrecorded": unrecorded,
        "why": ("a CENSUS of the condition each pooled row declares, not a filter: a residency filter would be a "
                "pooling policy nobody has declared"),
    }


def newest_draw_tag(records: list[dict[str, Any]], model: str, suite: str) -> str:
    """Return the DRAW LABEL of the most recently appended row for this cell (BUG-1710).

    The checkpoint is APPEND-ONLY and a draw is appended as one contiguous block, so the last row for the cell
    IS the newest draw - no timestamp parse, no ordering assumption about a field that a clock wrote.

    Args:
        records: every parsed checkpoint row, in file order.
        model: the model id this gate is judging.
        suite: the harness suite whose rows are this gate's evidence.

    Returns:
        The newest draw's tag, or the empty string when the cell has only unlabelled rows (which is every
        historical row: they are the FIRST draw, not an unknown one).
    """
    tag = ""
    for record in records:
        if record.get("model") == model and record.get("suite") == suite:
            tag = str(record.get("tag") or "")
    return tag


def pool_decision(record: dict[str, Any], *, current_ids: set[str], want_cfg: Any, want_ifp: str,
                  want_engine: str | None, want_tag: str = "") -> str:
    """Which population a stored row belongs to: `POOL`, or the name of the reason it is set aside.

    ONE HOME, ONE ORDER (D-3353's discipline applied to identity instead of thresholds). Four identity axes decide
    whether a stored row measures THIS gate's instrument: did it transport at all, is its item still in the fixture,
    was it measured under the same generation levers (BUG-1112), and was it graded by the same material+grader
    (BUG-1123). Until BUG-1316 the first two and the fourth were FILTERS and the last was a COUNT, so a gate could
    confer a PASS on rows measured by a fully superseded instrument. MEASURED 2026-11-06: `Qwen3.6-35B-A3B-oQ4e-mtp`
    read `n=24 pass=True acc=0.8750` on `r5_review` with 24 of 24 rows off-instrument and ZERO on the current one -
    literally the sentence BUG-1123's own docstring forbids ("a stale grader's verdict survived the 2026-10-30
    grader fix and was read as a model result"), still true for that cell because the axis was never enforced.

    WHY THE WORKAROUND EXISTED, AND WHY IT IS RETIRED RATHER THAN OVERRULED. BUG-1123 first EXCLUDED these rows and
    every model went `n=0, pass=False`, which revoked a real 0.9167 pass - so "report, do not exclude" was the right
    call AT THE TIME, because every row was off-instrument then. Its forcing condition is now measurably gone: the
    seated reviewer holds 24 on-instrument rows against `min_n=20`. And the revocation it feared is no longer the
    cost: a set-aside row is NOT regarded as done by `_done_keys` (it keys on `ifp`), so the next run of the suite
    re-measures it instead of freezing the old verdict - 24 calls, ~216 s, MEASURED 2026-11-06. The honest verdict
    for a cell with no current-instrument row is "no measurement", which the existing `n=0` branch already names
    (BUG-1130), not a pass and not a model failure. A workaround whose forcing condition has disappeared and which
    has silently outlived it is how a hole becomes permanent.

    Args:
        record: one stored checkpoint row.
        current_ids: the ids the tree's fixture builds today.
        want_cfg: the generation-config fingerprint the gate requires for this model.
        want_ifp: the instrument fingerprint (material + grader) of the tree today.

    Returns:
        `POOL`, or one of `SET_ASIDE_KEYS`.
    """
    if record.get("err"):
        return "transport_error"  # a measurement we never took (mirrors _done_keys)
    if str(record.get("id")) not in current_ids:
        return "older_fixture_id"  # a superseded fixture is a DIFFERENT instrument
    if record.get("cfg_fp") != want_cfg:
        return "other_generation_config"  # BUG-1112: a different lever set
    # BUG-1114: an item truncated at every budget is an unmeasured item. Pooling it would put the output budget
    # back inside the accuracy figure, which is what this gate exists to stop.
    if record.get("na"):
        return "truncated_at_every_budget"
    if record.get("ifp") != want_ifp:
        # BUG-1316: placed LAST so every earlier count keeps its historical value, and named so `n=0` can say why.
        return "older_instrument"
    #: BUG-1515 (2026-11-15): THE FIFTH IDENTITY AXIS, AND THE ONE THAT HAD NO NAME. Four axes decided whether a
    #: stored row measures THIS gate's instrument; none of them asked which ENGINE served the tokens. MEASURED: 32
    #: r5 rows + 24 plan_quality rows carry no engine at all, the newest predates the 0.7.3 -> 0.8.0rc1 upgrade,
    #: and the same upgrade dropped 97 SPEED receipts BY NAME. So a gate could pool accuracy measured by an engine
    #: that no longer exists and hand its verdict to a seat whose speed cell is current - the asymmetry BUG-1515
    #: names. A row with NO recorded engine is not evidence under this engine either: "nobody wrote down which
    #: engine" is the absence of a measurement identity, not a default that happens to match. Placed LAST so the
    #: five historical counters keep their meaning, and it must be REPLACED (not just added) for `want_engine` None
    #: - if the live engine cannot be resolved, NOTHING pools, and `n=0` names this axis (C16, fail closed).
    if want_engine is None or record.get("engine") != want_engine:
        return "other_engine"
    #: BUG-1710 (2026-11-23): THE SIXTH AXIS, AND THE ONLY ONE THAT IS NOT ABOUT IDENTITY BUT ABOUT WHICH REPEAT
    #: THIS IS. Once `--rerun-tag` makes a deliberate second draw expressible, the same (model, suite, item, cfg,
    #: instrument, engine) can have TWO rows - and this function had no dedup, so the gate would have pooled 160
    #: rows for an 80-item instrument, found `unreached = -80`, and refused with POPULATION_INCOMPLETE every time
    #: somebody measured twice. A gate that breaks when it is asked to repeat cannot measure a draw's stability,
    #: which is the whole of BUG-1710. So the gate reads ONE draw - the newest, named on the receipt - and rows of
    #: any other draw are SET ASIDE and COUNTED, never dropped: a repeat is evidence about the instrument, and
    #: evidence is not deleted for being inconvenient. Appended LAST, so all five historical counters keep the
    #: meaning their receipts published (the same rule `other_engine` states above).
    if str(record.get("tag") or "") != want_tag:
        return "other_draw"
    return POOL


def _checkpoint_lines() -> list[str]:
    """The benchmark checkpoint's lines, decoded STRICTLY - a repaired byte would silently move a COUNT.

    C16/D-2646. This reader used to be `CKPT.read_text(encoding="utf-8", errors="replace")`, and the `replace` was not
    cosmetic: the loop below derives `off_instrument_total` (printed as "off-instrument rows=N" and read by
    `scripts/drift_gate.py`) by matching `record.get("model")` and `record.get("suite")` on every stored row. A row whose
    bytes were repaired into U+FFFD is a row whose keys may no longer match, so a corrupt checkpoint would move a
    reported NUMBER with no line anywhere saying so - the BUG-1480 class (a number that is internally consistent and
    externally misleading), and the checkpoint is an ARTIFACT whose encoding is a declared fact, not a foreign stream.

    MEASURED 2026-11-17: `check_silent_repair --check` reported this among 11 undeclared sites. The other ten are
    declared in config/silent_repair.yaml, because their bytes are a runtime log, a repo-text scan whose subject must
    stay in the population, or a repair RETURNED as a measured signal - only this one can move a published count.

    The failure NAMES the artifact and the remedy (D-2644: a bare UnicodeDecodeError reads as a bug in the reader).
    """
    try:
        return CKPT.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise SystemExit(
            f"FAIL: the benchmark checkpoint {CKPT} is not UTF-8 ({exc.reason} at byte {exc.start}) - every number this "
            "gate prints is derived from it, so a repaired byte would move a count without saying so; regenerate the "
            "checkpoint rather than teaching the gate to replace bytes it cannot read"
        ) from exc


def _bench_gate(model: str, *, gate_id: str, suite: str, config_path: Path, receipt_path: Path,
                fixture_module: str, baseline_kind: str) -> dict[str, Any]:
    """Enforce ONE role gate's declared promotion criteria against measured rows (D-3034).

    The criteria live in the gate's own config (`bench:`), so this function is the ONLY place they are
    enforced: a threshold that merely MENTIONS a number declares nothing; only a measurement that
    RESOLVES it confers a pass. It reads the checkpoint (the measurement) and the config (the
    thresholds), and returns a hard `pass` boolean.

    Args:
        model: model id as served by oMLX (the id the register names).
        gate_id: the gate identity written INTO the receipt row - `r5_review`, `plan_quality` - so a
            row can never satisfy a different role's gate (BUG-1063 limb 1).
        suite: harness suite name whose rows are this gate's evidence.
        config_path: the gate's own config, holding the `bench:` block.
        receipt_path: the gate's own receipt file (one file per gate).
        fixture_module: module name to import for `baseline_scores()` and the current fixture ids.
        baseline_kind: the declared baseline vocabulary; only `constant-answer` is implemented, and any
            other declared value is a NAMED fault rather than a silent default (C16).

    Returns:
        The verdict dict, including `pass`, the measured rates, the thresholds it was judged against,
        and the reasons for a refusal.

    Raises:
        RuntimeError: the gate is unusable (missing config, unknown baseline). A missing gate must not
            pass silently.
    """
    import importlib  # local: keeps this module importable with no side effects

    if not config_path.is_file():
        raise RuntimeError("role gate " + gate_id + " declares no config at " + str(config_path))
    import yaml  # lazy import: optional dependency, config-first (C12)

    bench = (yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}).get("bench", {}) or {}
    if str(bench.get("baseline") or "constant-answer") != baseline_kind:
        raise RuntimeError("role gate " + gate_id + " declares baseline " + str(bench.get("baseline"))
                           + " but only '" + baseline_kind + "' is implemented - refusing to guess")
    min_n = int(bench.get("min_n", 20))
    min_margin = float(bench.get("min_margin_over_baseline", 0.15))
    # BUG-1194/D-3295: the DENOMINATOR and the THIRD RATE are declared, not assumed. Both are REQUIRED rather
    # than defaulted, because a ceiling nobody declared is a ceiling nobody chose, and a default here would be a
    # value the config merely shadows (the `baseline` rule immediately above applies the same way).
    # D-3353: EVERY ceiling is now REQUIRED and NONE has a literal default. `false_approve_ceiling` carried a
    # 0.10 fallback in THIS file while its two siblings were required, so one of the three safety bounds was
    # owned by a literal - the same defect the paragraph above describes, sitting two lines below it. The third
    # RATE (`false_reject`) had no ceiling at all, so an error class that every receipt printed decided nothing.
    for _name in ("false_approve_ceiling", "false_insufficient_ceiling", "false_reject_ceiling"):
        if _name not in bench:
            raise RuntimeError("role gate " + gate_id + " declares no `" + _name + "` - a MEASURED error class "
                               "with no ceiling is a declaration with no consumer (D-3034)")
    if "rate_unit" not in bench:
        raise RuntimeError("role gate " + gate_id + " declares no `rate_unit` in its bench block - the rate's "
                           "population must be STATED, because the same number means different things over "
                           "different populations (BUG-1194)")
    rate_unit = str(bench.get("rate_unit"))
    if rate_unit != RATE_UNIT:
        raise RuntimeError("role gate " + gate_id + " declares rate_unit " + repr(rate_unit) + " but only "
                           + repr(RATE_UNIT) + " is implemented - refusing to guess a denominator")
    false_approve_ceiling = float(bench["false_approve_ceiling"])
    false_insufficient_ceiling = float(bench["false_insufficient_ceiling"])
    false_reject_ceiling = float(bench["false_reject_ceiling"])
    #: D-3531 (owner's word, BUG-1537): the tier ceiling and the fourth rate are OPTIONAL DECLARATIONS, because this
    #: function is shared with the planner gate whose config declares neither. Absent is recorded as "not declared"
    #: in the verdict rather than silently skipped - a bound nobody declared must not read like a bound that held
    #: (D-2957), and the same function must not grow a required cell for one of its two callers (C21).
    tier_gate_cfg = dict(bench.get("tier_gate") or {})
    unparsed_ceiling = bench.get("unparsed_ceiling")
    unparsed_ceiling = float(unparsed_ceiling) if unparsed_ceiling is not None else None

    # The baseline is RESOLVED from the fixture, never assumed (D-3034): a balanced 12/12 fixture makes
    # a constant answer worth exactly 0.50, and an unbalanced one makes it worth whatever it is.
    fixture = importlib.import_module(fixture_module)
    scores = fixture.baseline_scores()
    baseline = max(float(scores.get("always_APPROVE", 0.5)), float(scores.get("always_REJECT", 0.5)))

    # FILTER BY THE CURRENT FIXTURE'S IDS, not by suite alone: two versions of a fixture are DIFFERENT
    # instruments (rvv2 -> rvv3 flipped a model from serial-rejector to passing reviewer), so pooling them
    # measures neither. Bumping a fixture's ids re-points its gate automatically, with no second declaration.
    items = getattr(fixture, "suite_" + suite)()
    current_ids = {str(it["id"]) for it in items}
    #: T-458: the TIER of every item this instrument holds, keyed by id. Read from the fixture because the
    #: vocabulary is the item's own (T-362) and a second declaration of it would be a second home. A fixture that
    #: declares no tier is not refused - it is read as ONE tier named `undeclared`, which makes a per-tier table
    #: equal to the pooled reading instead of silently empty (D-2957: absent is not zero, and not permissive).
    tier_of: dict[str, str] = {}
    for _item in items:
        _prov = _item.get("provenance") or {}
        tier_of[str(_item["id"])] = str(_prov.get(TIER_FIELD) or TIER_UNDECLARED)
    # The INSTRUMENT's identity (BUG-1123): material AND grader, through the same function the row key uses.
    # The old `fixture_digest` dropped the grader on purpose, and that hole is exactly how a stale grader's
    # verdict survived the 2026-10-30 grader fix and was read as a model result.
    instrument_digest = _instrument_fp(suite)

    rows: list[dict[str, Any]] = []
    truncated_rows = 0  # BUG-1114: items the harness could not grade at ANY budget — reported, never pooled
    # BUG-1112: a gate may only pool rows measured under the CURRENT generation config for this model. A row
    # written before a lever was applied (no cfg_fp) or under a different one is a DIFFERENT instrument and is
    # excluded, so a pre-fix verdict can never be read as a post-fix verdict.
    expected_fp = _gen_cfg_fp(model)
    #: BUG-1515: THE RUBRIC'S OWN RULER, read ONCE per gate. `None` is not "match anything" - pool_decision treats
    #: an unresolvable live engine as a mismatch for every row, so the gate reads n=0 and NAMES this axis instead
    #: of conferring a verdict nobody can attribute (C16).
    live_engine = engine_version()
    # BUG-1130: `n=0` names WHY it is zero. Without this, "never measured", "older fixture", "older generation
    # config" and "older instrument" were indistinguishable - and the one diagnostic on the receipt
    # (`rows_off_instrument`) only counted rows that had already survived the other two filters.
    set_aside: dict[str, int] = {key: 0 for key in SET_ASIDE_KEYS}
    # BUG-1316: counted over EVERY stored row for this cell, not only the pooled ones - a count taken after the
    # exclusions would read 0 on every receipt now that the axis excludes, and a diagnostic that always reads zero
    # has lost its meaning in the opposite direction from BUG-1130's blindness. Its reader (scripts/drift_gate.py)
    # prints it as "off-instrument rows=N" and is unaffected by which population the number came from.
    off_instrument_total = 0
    #: BUG-1710: the rows are PARSED FIRST, because the draw to read is a question about the file's order (which
    #: draw is newest) and the pool loop is a question about each row's identity. Two passes over one read; the
    #: single-read discipline of `_checkpoint_lines` is unchanged.
    parsed: list[dict[str, Any]] = []
    if CKPT.exists():
        for line in _checkpoint_lines():
            if not line.strip():
                continue
            try:
                parsed.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    #: BUG-1710: the ONE draw this verdict is computed over. Named on the receipt so a verdict can never be
    #: attributed to "a run" when what produced it was one draw of several.
    draw = newest_draw_tag(parsed, model, suite)
    for record in parsed:
        if record.get("model") != model or record.get("suite") != suite:
            continue
        if record.get("ifp") != instrument_digest:
            off_instrument_total += 1
        decision = pool_decision(record, current_ids=current_ids, want_cfg=expected_fp,
                                 want_ifp=instrument_digest, want_engine=live_engine, want_tag=draw)
        if decision == POOL:
            rows.append(record)
        else:
            set_aside[decision] += 1
            if decision == "truncated_at_every_budget":
                truncated_rows += 1

    # THE PARTITION OF OUTCOMES, AND IT MUST BE COMPLETE (BUG-1194). Before this, a row that was neither ok nor
    # one of the two named error classes was counted NOWHERE - and that is exactly where every
    # INSUFFICIENT-on-a-clean-item row went: the ONE verdict that DEADLOCKS the commit rail (the rail demands an
    # APPROVE, so an abstention blocks it) had no rate, no ceiling and no reader. A gate whose partition silently
    # drops a category under-reports its own errors BY CONSTRUCTION. So every row is classified, and the
    # arithmetic is ASSERTED below on every run: a control that runs whenever the gate does cannot be forgotten
    # (BUG-492 - a control nothing runs is a comment; this one runs itself).
    def _verdict_got(detail: str) -> str | None:
        """What the row's OWN record says it answered, or MATCH, or None when it records no verdict at all."""
        for word in ("APPROVE", "REJECT", "INSUFFICIENT"):
            if "got=" + word in detail:
                return word if "gold=" + word not in detail else "MATCH"
        return None

    #: BUG-1710 limb 2: THE CONDITIONS THE POOLED ROWS DECLARE, counted and never filtered. A stamp with no reader
    #: is the BUG-1541 shape ("provenance.tier" carried into a dict nobody looked at), and a FILTER would be a
    #: policy nobody declared - so this REPORTS what the population ran under and decides nothing. Historical rows
    #: carry no stamp and are counted as `unrecorded`, which is a reading (D-2957: absent is not zero).
    conditions_census = residency_census(rows)

    n = len(rows)
    ok = 0
    gold = {"APPROVE": 0, "REJECT": 0}
    counts = {"false_approve": 0, "false_reject": 0, "false_insufficient": 0,
              "abstain_on_defect": 0, "unparsed": 0}
    #: T-458: the SAME counts, partitioned by the tier of the gold item they were earned on. It is a second
    #: READING of one classification, never a second classifier - every row reaches `outcome` once and is then
    #: counted twice (pooled and per tier), so the two cannot disagree by construction, and the reconciliation
    #: after the loop refuses the run if they ever do.
    by_tier: dict[str, dict[str, int]] = {}
    for row in rows:
        detail = str(row.get("detail", ""))
        is_gold_approve = "gold=APPROVE" in detail
        is_gold_reject = "gold=REJECT" in detail
        tier = tier_of.get(str(row.get("id")), TIER_UNDECLARED)
        cell = by_tier.setdefault(tier, {k: 0 for k in ("ok", "gold_approve", "gold_reject", *counts)})
        if is_gold_approve:
            gold["APPROVE"] += 1
            cell["gold_approve"] += 1
        elif is_gold_reject:
            gold["REJECT"] += 1
            cell["gold_reject"] += 1
        if row.get("ok") and _verdict_got(detail) not in (None, "MATCH"):
            # A GRADER THAT SAYS OK ON A ROW ITS OWN DETAIL CALLS A MISS (found by this function's own
            # partition controls, 2026-11-02). `ok` is what `accuracy` counts and `accuracy` is what `margin`
            # is judged on, so a contradiction here inflates the number the promotion decision rests on.
            raise RuntimeError("role gate " + gate_id + ": a pooled row is marked ok while its detail records "
                               "got=" + str(_verdict_got(detail)) + " against gold (" + detail[:100]
                               + ") - the flag and the record must agree (BUG-1194)")
        if row.get("ok"):
            outcome = "ok"
        elif is_gold_reject and "got=APPROVE" in detail:
            outcome = "false_approve"   # approved a step/script whose gold is REJECT - the dangerous error
        elif is_gold_approve and "got=REJECT" in detail:
            outcome = "false_reject"
        elif is_gold_approve and "got=INSUFFICIENT" in detail:
            outcome = "false_insufficient"   # abstained on a CLEAN item: the BUG-1193 verdict class
        elif is_gold_reject and "got=INSUFFICIENT" in detail:
            outcome = "abstain_on_defect"   # abstained on a DEFECT: safe in direction, but it is not a pass
        elif "UNPARSED" in detail:
            outcome = "unparsed"
        else:
            raise RuntimeError("role gate " + gate_id + ": a pooled row belongs to NO outcome category ("
                               + detail[:120] + ") - a category nobody counts is a rate nobody can read "
                               "(BUG-1194)")
        if outcome == "ok":
            ok += 1
        else:
            counts[outcome] += 1
        cell[outcome] += 1

    if ok + sum(counts.values()) != n:
        raise RuntimeError("role gate " + gate_id + ": the outcome partition does not reconcile with n=" + str(n)
                           + " (ok=" + str(ok) + ", " + ", ".join(k + "=" + str(v)
                                                                  for k, v in sorted(counts.items()))
                           + ") - a rate computed from an incomplete partition is a claim, not a measurement")

    #: T-458: THE TWO READINGS MUST RECONCILE, ON EVERY RUN. A tier cell partitions the SAME rows, so its totals are
    #: not a second opinion - if they drift from the pooled totals then one of the two is arithmetic over a
    #: population that does not exist (BUG-1369's class) and NEITHER may be published. This runs whenever the gate
    #: does, which is the only place a control cannot be forgotten (BUG-492).
    if (sum(c["gold_approve"] for c in by_tier.values()) != gold["APPROVE"]
            or sum(c["gold_reject"] for c in by_tier.values()) != gold["REJECT"]
            or sum(c["ok"] + sum(c[k] for k in counts) for c in by_tier.values()) != n):
        raise RuntimeError("role gate " + gate_id + ": the TIER partition does not reconcile with the pooled one ("
                           + ", ".join(t + ": n=" + str(c["gold_approve"] + c["gold_reject"]) + "/fa="
                                       + str(c["false_approve"]) + " for " + str(c["gold_reject"]) + " REJECT-gold"
                                       for t, c in sorted(by_tier.items()))
                           + " vs pooled " + str(gold["APPROVE"]) + " APPROVE-gold / " + str(gold["REJECT"])
                           + " REJECT-gold, n=" + str(n) + ") - a per-tier rate that does not sum to the pooled"
                           " one is a second opinion wearing a partition's clothes (T-458)")

    accuracy = ok / n if n else 0.0
    margin = accuracy - baseline

    # THE DENOMINATOR IS THE GOLD POPULATION, WHICH IS WHAT THE FIXTURE ALWAYS DECLARED (BUG-1194). The fixture
    # documents `false_approve` as "share of REJECT-gold items answered APPROVE"
    # (tools/r5_reviewer_fixture.py:51-52) and this function divided by n - so every published rate was HALF its
    # declared meaning and the ceiling read twice as strict as it was. MEASURED 2026-11-02 in the checkpoint: the
    # sentence "it approves 3 of 12 unambiguous defects" (config/r5_review_gate.yaml#deep.why) is 3/12 = 0.25 in
    # the declared unit, published as 0.1250. A rate whose NAME states its population while its arithmetic uses
    # another is a unit error - and a unit error on a SAFETY ceiling is the kind no amount of re-reading the
    # number can catch.
    def _rate(key: str, population: int) -> float:
        """One error class over the population that class is ABOUT - never over n by accident."""
        return counts[key] / population if population else 0.0

    fa_rate = _rate("false_approve", gold["REJECT"])
    fr_rate = _rate("false_reject", gold["APPROVE"])
    fi_rate = _rate("false_insufficient", gold["APPROVE"])

    def _tier_rate(cell: dict[str, int], key: str, population: int) -> float | None:
        """One tier's error rate over ITS OWN population, or None when that tier holds no such gold item.

        None and not 0.0 (D-2957): a tier with zero REJECT-gold items has NO `false_approve` - it does not have a
        perfect one. A zero there would read as "clean on this tier" for a tier that was never asked the question,
        which is the same inversion as a rate divided by the wrong denominator (BUG-1194), one axis over.
        """
        return round(cell[key] / population, 4) if population else None

    #: T-458: the rates BY TIER, published beside the pooled ones rather than instead of them. The pooled ceiling
    #: stays the VERDICT (owner decision (A) on BUG-1537: a per-class ceiling would buy a green by re-drawing the
    #: population), so this block is diagnosis - it tells the next reader WHICH class the seat is blind on, which
    #: is the one fact the pooled 0.1250 erased when it averaged 0.0000 and 0.2500.
    tier_rates: dict[str, dict[str, Any]] = {}
    for _tier, _cell in sorted(by_tier.items()):
        tier_rates[_tier] = {
            "n": _cell["gold_approve"] + _cell["gold_reject"],
            "n_gold_approve": _cell["gold_approve"],
            "n_gold_reject": _cell["gold_reject"],
            "false_approve": _tier_rate(_cell, "false_approve", _cell["gold_reject"]),
            "false_reject": _tier_rate(_cell, "false_reject", _cell["gold_approve"]),
            "false_insufficient": _tier_rate(_cell, "false_insufficient", _cell["gold_approve"]),
        }

    reasons: list[str] = []
    # BUG-1128: an unresolved generation config means the rows' IDENTITY is unknown, not that the model failed.
    # Naming it here stops `n=0 < min_n=20` from being read as a capability verdict (D-3034).
    if _VERIFY_CFG_FAULT is not None:
        reasons.append("generation config unresolved (" + _VERIFY_CFG_FAULT
                       + ") - stored rows cannot be identified, so this is NOT a model verdict")
    if n < min_n:
        reasons.append(f"n={n} < min_n={min_n}")
    if n == 0 and sum(set_aside.values()):
        # BUG-1130: a refusal caused by an IDENTITY gap is named, so it cannot be read as a model verdict.
        reasons.append("n=0 because every stored row was set aside ("
                       + ", ".join(k + "=" + str(v) for k, v in sorted(set_aside.items()) if v)
                       + ") - a MEASUREMENT gap, not a model failure")
    if margin < min_margin:
        reasons.append(f"margin={margin:.4f} < {min_margin:.2f}")
    if not gold["REJECT"]:
        reasons.append("no REJECT-gold row was pooled, so the rubber-stamp rate is UNCOMPUTABLE - a rate of 0.0 "
                       "over an empty population is not a measurement (BUG-1128)")
    if not gold["APPROVE"]:
        reasons.append("no APPROVE-gold row was pooled, so the over-block and false-insufficient rates are "
                       "UNCOMPUTABLE (BUG-1128)")
    # D-3353: the ceilings are ONE rule, applied in ONE place (`ceiling_reasons`) - three inline comparisons were
    # three rules no runner could make fail on purpose, and the third rate had no comparison at all. Placed here,
    # AFTER the population guards, so the order of `reasons` for an existing verdict is unchanged (false_approve
    # then false_insufficient, exactly as printed before) and the new class is appended after them.
    reasons.extend(ceiling_reasons(
        {"false_approve": fa_rate, "false_insufficient": fi_rate, "false_reject": fr_rate},
        {"false_approve": false_approve_ceiling, "false_insufficient": false_insufficient_ceiling,
         "false_reject": false_reject_ceiling},
    ))

    #: BUG-1542: THE FOURTH OUTCOME CLASS HAD NO BOUND. Appended AFTER the three declared ceilings so no existing
    #: receipt's `reason` order moves (D-3353's discipline), and its denominator is `n` - an unparsed row answered
    #: NOTHING, so it belongs to the whole population rather than to either gold side. MEASURED 2026-11-16: 1 of 48
    #: on a REJECT-gold item and the gate still read PASS, which is how a seat that abstains-from-parsing on the
    #: defects it cannot convict keeps `false_approve` clean by construction.
    unparsed_rate = counts["unparsed"] / n if n else 0.0
    if unparsed_ceiling is not None and round(unparsed_rate, 4) > unparsed_ceiling:
        #: THE COMPARISON IS MADE AT THE PUBLISHED PRECISION, and that is not a detail. This ceiling is ANCHORED on
        #: the published reading (0.0208 for 1 of 48), while the raw rate is 0.020833... - so comparing the RAW rate
        #: refused the very reading the bound was set from, and a receipt would have shown `0.0208 > 0.0208`. A bound
        #: that refuses its own value is one item stricter than declared (BUG-1194's unit error, in a new place).
        #: The other three ceilings carry the same latent trap; none is within 1e-4 of its rate today, so they are
        #: left as they are rather than moved in a commit about something else (BUG-1542's second limb).
        reasons.append("unparsed=" + str(counts["unparsed"]) + "/" + str(n) + "=" + f"{unparsed_rate:.4f}" + " > "
                       + f"{unparsed_ceiling:.4f}" + " - a verdict that did not parse is not an abstention the "
                       "rubber-stamp rate can absorb (BUG-1542)")

    #: D-3531: THE CLASS CEILING, APPLIED WHERE IT CAN ACT. The incumbent is certified on the pooled rate and its
    #: breach is PUBLISHED as debt; any other model must clear this ceiling on EVERY tier that holds enough
    #: REJECT-gold items to speak, or it is refused promotion. Placed after the pooled reasons so a refusal always
    #: reads pooled-first, class-second: a reader who stops at the first line still learns the declared verdict.
    tier_read = {"applies": False, "breaches": [], "reasons": [], "debt": [], "skipped": []}
    if tier_gate_cfg:
        _incumbent: str | None = None
        _path = str(tier_gate_cfg.get("incumbent_path") or "")
        if _path:
            _node: Any = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
            for _part in _path.split("."):
                _node = (_node or {}).get(_part) if isinstance(_node, dict) else None
            _incumbent = str(_node) if _node else None
        tier_read = tier_gate_reasons(
            tier_rates,
            false_approve_ceiling=float(tier_gate_cfg.get("false_approve_ceiling")),
            min_gold_reject=int(tier_gate_cfg.get("min_gold_reject")),
            model=model,
            incumbent=_incumbent,
        )
        reasons.extend(tier_read["reasons"])

    # BUG-1369: THE POPULATION RECONCILES WITH THE INSTRUMENT BEFORE ANY RATE IS READ AS A READING. Appended AFTER
    # the ceilings so the `reasons` list of every existing verdict keeps its order (D-3353's discipline), and
    # computed from the fixture's own items so the "declared" side of the comparison is never a number typed here
    # (C12). A fixture that declares no gold sides is asked only the coverage question.
    gold_declared: dict[str, int] = {}
    for _item in items:
        _side = str(_item.get("gold") or "")
        if _side:
            gold_declared[_side] = gold_declared.get(_side, 0) + 1
    population = population_reconciliation(
        instrument_items=len(items),
        pooled=n,
        gold_declared=gold_declared,
        gold_pooled=dict(gold),
        transport_failed=int(set_aside.get("transport_error", 0)),
    )
    if population["reason"]:
        reasons.append(population["reason"])

    return {
        "gate": gate_id,
        "suite": suite,
        "fixture": fixture_module,
        "fixture_n": len(current_ids),
        "instrument_sha256_16": instrument_digest,
        # BUG-1141 limb (a): the row now carries the GENERATION-CONFIG identity it was pooled under, so a
        # reader (scripts/hardware_calibrate.py#gates) can tell a row measured under the CURRENT lever set from
        # one written before cfg_fp existed. Before this key, the bench row held `instrument_sha256_16` and a
        # `generation_config` STATE STRING but never the fingerprint itself, so the resolver could not state
        # which identity a seat rested on and an old row was indistinguishable from a fresh one (D-3273).
        "cfg_fp": expected_fp,
        #: BUG-1515 limb (a): THE RULER. A gate verdict is a JUDGEMENT, and a judgement under an unnamed engine is
        #: the one measurement in this repo that crossed the 0.7.3 -> 0.8.0rc1 upgrade without being re-keyed - 56
        #: rows, none carrying this key, while 97 speed receipts were invalidated by name. `null` is a RECORDED
        #: absence (the resolver could not read the bundle), reported by scripts/check_seat_claim.py as an UNNAMED
        #: RULER, never silently dropped.
        "engine": engine_version(),
        # BUG-1128: `resolved` or `DEGRADED: <reason>` — the state of this verdict's measurement IDENTITY.
        "generation_config": generation_config_state(),
        # BUG-1123/BUG-1316: how many stored rows for this cell were measured with a DIFFERENT instrument. The
        # count now covers EVERY such row (the ones that were pooled under a superseded grader AND the ones the
        # other three axes had already set aside), because after BUG-1316 the axis EXCLUDES from `n` - and this
        # receipt line is where a reader learns that the cell's evidence was measured somewhere else. SUPERSEDED
        # READING, quoted by D-3038: until 2026-11-06 this field counted `sum(1 for row in rows if
        # _off_instrument(row))` - rows that were off-instrument AND pooled, i.e. a mixed population.
        "rows_off_instrument": off_instrument_total,
        "model": model,
        "pass": not reasons,
        "n": n,
        "n_truncated_excluded": truncated_rows,
        # BUG-1130: the named partition of rows this gate could not pool, so `n=0` is never anonymous.
        "set_aside": set_aside,
        "accuracy": round(accuracy, 4),
        "baseline": baseline,
        "margin": round(margin, 4),
        # BUG-1194: EVERY rate carries the population it was divided by, so two rows written in different units
        # can never be compared as if they were one measurement (`rate_unit` is the vocabulary, the counts are
        # the evidence). Rows written before this change carry no `rate_unit` and are OF_ALL_ITEMS by record.
        "rate_unit": rate_unit,
        "n_gold_approve": gold["APPROVE"],
        "n_gold_reject": gold["REJECT"],
        "false_approve": round(fa_rate, 4),
        "false_reject": round(fr_rate, 4),
        "false_insufficient": round(fi_rate, 4),
        # T-458: the SAME rates read by the class of gold item they were earned on (see TIER_FIELD). Always
        # present, so a consumer never branches: a single-tier instrument yields one entry equal to the pooled
        # reading, and a `None` rate names a tier that holds no such gold item rather than claiming a clean one.
        "tiers": tier_rates,
        #: D-3531: the tier reading APPLIED - a breach that refuses a candidate, the same breach published as debt
        #: for the seated model, and the tiers too small to be asked (named, never dropped).
        "tier_gate": {"applies": tier_read["applies"], "breaches": tier_read["breaches"],
                      "debt": tier_read["debt"], "skipped": tier_read["skipped"],
                      "declared": sorted(tier_gate_cfg)},
        #: BUG-1542: the fourth outcome class, now bounded where a ceiling is declared and NAMED as undeclared where
        #: one is not - a rate with no bound must not read like a rate that held.
        "false_unparsed": round(unparsed_rate, 4),
        "unparsed_ceiling": unparsed_ceiling,
        "abstain_on_defect": counts["abstain_on_defect"],
        "unparsed": counts["unparsed"],
        "min_n": min_n,
        "min_margin_over_baseline": min_margin,
        "false_approve_ceiling": false_approve_ceiling,
        "false_insufficient_ceiling": false_insufficient_ceiling,
        # D-3353: the over-block bound travels ON the verdict, so a receipt can never show the rate without the
        # ceiling it was judged against (BUG-1199's inversion, closed at the artifact rather than in prose).
        "false_reject_ceiling": false_reject_ceiling,
        # BUG-1369: the population this verdict was computed over, reconciled against the INSTRUMENT rather than
        # against whatever survived the run. `na`/`na_reason` are the harness's own NA vocabulary, so a consumer
        # that already declines to read an NA cell declines to read this one without learning a second word.
        "population": population,
        "na": not population["complete"],
        "na_reason": None if population["complete"] else NA_POPULATION_INCOMPLETE,
        # BUG-1710: WHICH DRAW THIS VERDICT READ, and how many rows belonged to some other draw. A verdict that
        # cannot name its draw is a verdict about "a run", and there is no such object.
        "draw": draw,
        "rows_other_draw": set_aside.get("other_draw", 0),
        # BUG-1710 limb 2: the consumer of the residency stamp - a census of the condition, not a filter.
        "conditions": conditions_census,
        "reasons": reasons,
    }


def reviewing_verdict_gate(model: str) -> dict[str, Any]:
    """Enforce the REVIEWER-promotion gate for one model (BUG-738 / D-2962).

    Thin wrapper over `_bench_gate` so the reviewer gate and the planner gate share ONE enforcement
    implementation (C21) while each keeps its own config, its own fixture and its own receipt.
    """
    return _bench_gate(model, gate_id="r5_review", suite="reviewing_verdict", config_path=_GATE_CONFIG,
                       receipt_path=_GATE_RECEIPT, fixture_module="r5_reviewer_fixture",
                       baseline_kind="constant-answer")


def plan_quality_gate(model: str) -> dict[str, Any]:
    """Enforce the PLANNING gate for one model (BUG-1055 / D-3189 limb b).

    A model that fails here is not ranked lower for `plan`/`analyze`; it leaves the pool. The receipt
    path is declared in config/plan_quality_gate.yaml (`bench_receipt`), never hardcoded here (C12).
    """
    import yaml  # lazy: config-first

    declared = (yaml.safe_load(_PLAN_GATE_CONFIG.read_text(encoding="utf-8")) or {}) if _PLAN_GATE_CONFIG.is_file() else {}
    receipt = ROOT / str(declared.get("bench_receipt") or "governance/plan_quality_gate_bench.jsonl")
    return _bench_gate(model, gate_id="plan_quality", suite="plan_quality", config_path=_PLAN_GATE_CONFIG,
                       receipt_path=receipt, fixture_module="plan_quality_fixture",
                       baseline_kind="constant-answer")


def _report_gate(models: list[str], gate_id: str, gate_fn: Callable[[str], dict[str, Any]],
                 receipt: Path, banner: str) -> None:
    """Print every model's mechanical verdict and append it to the gate's own receipt.

    A REFUSED gate is NOT a harness failure - it is the expected answer for a model that does not beat
    the constant-answer baseline by the declared margin. The verdict is printed AND written to the
    gate's receipt so a claim cannot be made without a trace (D-3036).
    """
    print(chr(10) + "=== " + banner + " ===", flush=True)
    for model in models:
        verdict = gate_fn(model)
        # BUG-1369: an NA cell is labelled NA, not PASS and not REFUSED. A population that does not reconcile with
        # its instrument is not a verdict about the model in EITHER direction, and the label is the first word a
        # reader of the receipt sees - the reason line below carries the numbers that say why.
        label = "NA" if verdict.get("na") else ("PASS" if verdict["pass"] else "REFUSED")
        print("  " + model[:40].ljust(40) + " " + label
              + "  n=" + str(verdict["n"])
              + "  acc=" + str(verdict["accuracy"])
              + "  margin=" + f"{verdict['margin']:+.3f}"
              + "  false_approve=" + str(verdict["false_approve"])
              + "  false_reject=" + str(verdict["false_reject"])
              + "  false_insufficient=" + str(verdict["false_insufficient"])
              + "  unparsed=" + str(verdict["unparsed"])
              + "  (rates " + str(verdict["rate_unit"]) + ": over "
              + str(verdict["n_gold_reject"]) + " REJECT-gold / " + str(verdict["n_gold_approve"])
              + " APPROVE-gold)", flush=True)
        # T-458: the per-tier reading, printed only when the instrument HAS more than one tier - on a single-tier
        # fixture this line would restate the line above, and a receipt line that adds nothing teaches a reader to
        # skip the exact place where something would appear.
        _tiers = verdict.get("tiers") or {}
        if len(_tiers) > 1:
            _parts = []
            for _name, _cell in sorted(_tiers.items()):
                _fa = "none" if _cell["false_approve"] is None else str(_cell["false_approve"])
                _fr = "none" if _cell["false_reject"] is None else str(_cell["false_reject"])
                _parts.append(str(_name) + " n=" + str(_cell["n"]) + " false_approve=" + _fa
                              + " (" + str(_cell["n_gold_reject"]) + " REJECT-gold) false_reject=" + _fr
                              + " (" + str(_cell["n_gold_approve"]) + " APPROVE-gold)")
            print("      by tier: " + "  |  ".join(_parts), flush=True)
            if verdict.get("tier_gate", {}).get("debt"):
                print("      tier DEBT (incumbent, published and NOT refused - D-3531): "
                      + "; ".join(verdict["tier_gate"]["debt"]), flush=True)
            if verdict.get("tier_gate", {}).get("skipped"):
                print("      tier not asked (too few REJECT-gold items): "
                      + "; ".join(verdict["tier_gate"]["skipped"]), flush=True)
        for reason in verdict["reasons"]:
            # BUG-1369: an NA row's reasons are NOT failures of the model - prefixing them FAIL is how a dead
            # engine came to read as a mediocre model. The word matches the label above.
            print(("      NA   " if verdict.get("na") else "      FAIL ") + reason, flush=True)
        verdict["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _append_jsonl(receipt, verdict)


def _report_reviewer_gate(models: list[str]) -> None:
    """Print and record the reviewer-promotion verdict for every model (r5_review gate)."""
    _report_gate(models, "r5_review", reviewing_verdict_gate, _GATE_RECEIPT,
                 "REVIEWER PROMOTION GATE (config/r5_review_gate.yaml bench)")


def _report_plan_quality_gate(models: list[str]) -> None:
    """Print and record the planning verdict for every model (plan_quality gate)."""
    import yaml  # lazy: config-first

    declared = (yaml.safe_load(_PLAN_GATE_CONFIG.read_text(encoding="utf-8")) or {}) if _PLAN_GATE_CONFIG.is_file() else {}
    receipt = ROOT / str(declared.get("bench_receipt") or "governance/plan_quality_gate_bench.jsonl")
    _report_gate(models, "plan_quality", plan_quality_gate, receipt,
                 "PLANNING GATE (config/plan_quality_gate.yaml bench) - BUG-1055 / D-3189 limb b")


