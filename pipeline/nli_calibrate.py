#!/usr/bin/env python3
"""
nli_calibrate.py — NLI Threshold Calibration for Stage 5 Verification.
======================================================================
D2181: T1.4 — Calibrates entailment/neutral/contradiction thresholds
for ModernBERT NLI pre-filter in stage5_verify.py.

Problem: Current thresholds (0.6 entailment, 0.8 pass, 0.5 marginal)
are guesses. Uncalibrated thresholds cause false positives (weak
evidence passes as "verified") or false negatives (good FBs quarantined).

Approach:
  1. Load FBs from Stage 4 output (or a labeled calibration file)
  2. For each FB, run NLI on definition vs each evidence passage
  3. Compute precision/recall at threshold candidates [0.5, 0.55, ..., 0.95]
  4. Report optimal thresholds that balance precision and recall

Two modes:
  --auto: Use FB evidence passages as "should-entail" positives and
          random unrelated pairs as "should-not-entail" negatives.
  --labeled PATH: Use a hand-labeled JSONL file with explicit labels.

Usage:
  python3 pipeline/nli_calibrate.py --auto        # Auto-calibrate from FBs
  python3 pipeline/nli_calibrate.py --labeled evals/nli_golden.jsonl
  python3 pipeline/nli_calibrate.py --auto --dry-run  # Test without loading model
"""
import argparse
import hashlib
import json
import random
import sys
import tempfile
import time
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np

from pipeline.io_guard import safe_write  # D2496: C6 crash-safe writes
from pipeline.pipeline_paths import (
    DATA_DIR,
    S4_DIR,
    S5_NLI_ENTAILMENT_THRESHOLD,
    S5_NLI_CALIB_HEAD_CHARS as HEAD_CHARS,
    S5_NLI_MARGINAL_THRESHOLD,
    S5_NLI_MODEL,
    S5_NLI_PASS_THRESHOLD,
    STAGE4_CHECKPOINT,
    checkpoint_for,
)
from pipeline.stage5_verify import NLI_PRECISION_FLOOR, _load_dual_encoders, _nli_pair_scores

# C20 (BUG-670): named constants, not magic numbers.
_MARGINAL_BELOW_ENTAILMENT = 0.10  # the marginal band sits this far below the entailment bar
_DRIFT_TOLERANCE = 0.10            # warn when the recommended entailment bar drifts this far from config
_CALIBRATION_HISTORY_DIR = "calibration_history"  # BUG-1630: where a superseded reading is retained, never lost
#: BUG-651: how many times the negative draw may redraw before it gives up and scans for a foreign passage. A cap,
#: not a probability: an uncapped redraw on a corpus with one FB would loop for ever, and a cap that silently emitted
#: a SAME-FB pair would relabel the defect as a measurement.
_NEG_DRAW_ATTEMPTS = 20
#: How much of a passage is kept as a human-readable HEAD (config#stage5.nli_calibration.head_chars, BUG-1674),
#: and how much of its digest is kept as IDENTITY (BUG-651; sha256_16 is the declared FORMAT_SPEC).
DIGEST_HEX_CHARS = 16


class Pair(NamedTuple):
    """One calibration pair, WITH the identity the sweep needs to say WHAT MOVED (BUG-651).

    WHY IDENTITY IS PART OF THE RECORD. Before this, a pair was `(definition, evidence, label)` and the sweep stored
    `definition[:100]` / `evidence[:100]`. Two consequences, both measured 2026-11-19 by reading the file:
      * the result could never be JOINED back to a claim, so a threshold could be recommended but never explained -
        "the bar moved" with no answer to "because of which claim";
      * two different passages that share 100 characters were INDISTINGUISHABLE in the output, so a pair could be
        counted twice and a reader could not tell.
    The head stays for a human reading the report; the digest is the identity, and `evidence_fb_id` is what makes a
    NEGATIVE pair's label TRUE rather than assumed.
    """

    definition: str
    evidence: str
    label: str
    fb_id: str = ""                     # the claim the DEFINITION belongs to
    evidence_fb_id: str = ""            # the claim the EVIDENCE belongs to
    pair_kind: str = ""                 # POSITIVE | NEGATIVE (the drawn kind, kept apart from the label)
    evidence_index: int = -1            # which passage of `evidence_fb_id`


class DrawStats(NamedTuple):
    """What the draw actually DID, returned rather than printed (BUG-651, second-order).

    WHY THIS IS A RETURN VALUE AND NOT A PRINT. The refusal count is the only evidence that the guard was REACHED,
    and a measurement that exists solely inside a `print` cannot be controlled: the first version of this repair
    shipped a control that asserted the function had a docstring and called that "the exclusion was exercised". A
    number a control cannot read is a number nobody checks, so the counts travel with the pairs.

    rejected: draws refused because the passage belonged to the anchor's own claim.
    unlabelable: anchors for which NO foreign passage existed at all (a one-claim corpus).
    """

    positives: int
    negatives: int
    rejected: int
    unlabelable: int


def digest(text: str) -> str:
    """The IDENTITY of a passage: a digest of the WHOLE text, not of the first 100 characters (BUG-651)."""
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:DIGEST_HEX_CHARS]


def load_fbs_from_stage4(run_id: str | None = None) -> list[dict]:
    """Load FBs from a Stage 4 checkpoint.

    MEASURED 2026-11-19, before the $0 calibration run: this function read `STAGE4_CHECKPOINT`, which derives from
    `run.default_id` (corpus-pass-20261112) — a run whose S4 checkpoint DOES NOT EXIST, while the run that produced the
    live store (rechunk-v4-20260929) has one with 6,581 rows. The documented invocation therefore died on a missing
    file, and the population a stamp measured was never named. `run_id` makes the population explicit and is written
    into the calibration JSON; the default stays this process's run so no caller changes behaviour silently.
    """
    from pipeline.pipeline_paths import S4_DIR, checkpoint_for, get_run_id
    ckpt = checkpoint_for(S4_DIR, run_id) if run_id else STAGE4_CHECKPOINT
    if not ckpt.exists():
        print(f"❌ Stage 4 checkpoint not found: {ckpt}")
        print(f"   run_id = {run_id or get_run_id()} — pass --run-id <run> to calibrate against another run's S4 "
              f"artifact (the DEFAULT run id is not necessarily the run that produced the store; D-2881).")
        sys.exit(1)
    fbs = []
    with open(ckpt, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                fbs.append(json.loads(line))
    print(f"📂 Loaded {len(fbs)} FBs from Stage 4 checkpoint (run_id={run_id or get_run_id()})")
    return fbs


def build_auto_pairs(fbs: list[dict]) -> tuple[list[Pair], list[str], DrawStats]:
    """Build calibration pairs automatically from FB evidence, with identity and an HONEST negative.

    Positives: a claim's definition against ITS OWN evidence passages (should ENTAIL or be NEUTRAL).
    Negatives: a claim's definition against a passage that provably belongs to a DIFFERENT claim.

    THE DEFECT THIS REPAIRS (BUG-651, measured by reading the file 2026-11-19). The negative draw was
    `fb = random.choice(fbs); ev = random.choice(all_evidence)` where `all_evidence` was the concatenation of EVERY
    claim's passages - the anchor's own included, with no exclusion and no redraw. Some pairs labelled NEGATIVE were
    therefore SAME-FB POSITIVES. The bias is one-directional: a true positive scored as a negative makes the sweep
    believe the model over-entails, which pushes the recommended threshold UP - and an inflated entailment bar
    quarantines supported claims, which is the exact defect BUG-651 exists to stop. A label that is not guaranteed by
    construction is a hypothesis, so the draw now EXCLUDES the anchor's own passages and refuses to emit a pair it
    cannot label.

    Returns:
        (pairs, all_evidence, stats) where every pair carries `fb_id`, `evidence_fb_id`, `pair_kind` and
        `evidence_index`, `all_evidence` is the flat passage list (kept for callers that want the corpus of passages
        itself), and `stats` reports the refusal counts so a control can assert the guard was REACHED.
    """
    random.seed(42)

    pairs: list[Pair] = []

    for fb in fbs:
        definition = fb.get("definition", "")
        if not definition:
            continue
        evidence = fb.get("evidence_passages", [])
        if isinstance(evidence, list):
            for idx, ev in enumerate(evidence[:3]):  # Max 3 per FB
                ev_text = ev if isinstance(ev, str) else str(ev)
                if len(ev_text) > 50 and len(definition) > 50:
                    pairs.append(Pair(definition, ev_text, "POSITIVE", str(fb.get("fb_id") or ""),
                                      str(fb.get("fb_id") or ""), "POSITIVE", idx))

    #: Every passage WITH the claim it came from, so "different FB" is answerable rather than hoped for.
    entries: list[tuple[str, int, str]] = []
    all_evidence: list[str] = []
    for fb in fbs:
        evidence = fb.get("evidence_passages", [])
        if isinstance(evidence, list):
            for idx, ev in enumerate(evidence):
                ev_text = ev if isinstance(ev, str) else str(ev)
                if len(ev_text) > 50:
                    entries.append((str(fb.get("fb_id") or ""), idx, ev_text))
                    all_evidence.append(ev_text)

    neg_count = min(len(pairs), len(all_evidence) * 2)
    rejected = 0        # draws refused because the passage belonged to the anchor claim
    unlabelable = 0     # anchors for which NO foreign passage existed (a one-claim corpus)
    for _ in range(neg_count):
        anchor = random.choice(fbs)
        anchor_id = str(anchor.get("fb_id") or "")
        definition = anchor.get("definition", "")
        if not definition:
            continue
        chosen: tuple[str, int, str] | None = None
        for _attempt in range(_NEG_DRAW_ATTEMPTS):
            cand = random.choice(entries)
            if cand[0] != anchor_id:
                chosen = cand
                break
            rejected += 1
        if chosen is None:
            chosen = next((e for e in entries if e[0] != anchor_id), None)
        if chosen is None:
            unlabelable += 1
            continue
        pairs.append(Pair(definition, chosen[2], "NEGATIVE", anchor_id, chosen[0], "NEGATIVE", chosen[1]))

    positives = sum(1 for p in pairs if p.label == "POSITIVE")
    negatives = sum(1 for p in pairs if p.label == "NEGATIVE")
    same = sum(1 for p in pairs if p.label == "NEGATIVE" and p.fb_id == p.evidence_fb_id)
    stats = DrawStats(positives, negatives, rejected, unlabelable)
    print(f"🧪 Auto-calibration: {stats.positives} positive, {stats.negatives} negative pairs "
          f"({stats.rejected} same-claim draw(s) refused, {stats.unlabelable} claim(s) with no foreign passage)")
    if same:
        raise SystemExit(f"BUG-651: {same} pair(s) labelled NEGATIVE carry the anchor's OWN passage - the label is "
                         f"false and the sweep would be biased upward. Refusing to calibrate (C16).")
    return pairs, all_evidence, stats


def load_labeled_pairs(path: str) -> list[tuple[str, str, str]]:
    """Load hand-labeled NLI calibration pairs from JSONL.

    Expected format per line:
    {"definition": "...", "evidence": "...", "label": "ENTAILMENT|NEUTRAL|CONTRADICTION"}
    """
    pairs = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            rec = json.loads(line)
            pairs.append(Pair(
                rec["definition"],
                rec["evidence"],
                rec.get("label", "NEUTRAL"),
            ))
    print(f"📂 Loaded {len(pairs)} hand-labeled pairs from {path}")
    return pairs


def calibrate(pairs: list[Pair] | list[tuple[str, str, str]], dry_run: bool = False) -> dict:
    """Run NLI on all pairs and compute threshold recommendations.

    Args:
        pairs: `Pair` records, or bare (definition, evidence, expected_label) triples from an older caller - which are
            normalised here, with EMPTY identity, so a hand-written pair list still works and its provenance is
            honestly absent rather than invented.
        dry_run: If True, skip model loading (syntax check only).

    Returns:
        Dict with threshold_candidates, best_thresholds, and raw scores.
    """
    pairs = [p if isinstance(p, Pair) else Pair(*p) for p in pairs]
    if dry_run:
        print("🔍 DRY RUN — skipping NLI model load")
        return {"dry_run": True, "pair_count": len(pairs)}

    # Load NLI pipeline (lazy, cached)
    print(f"🧠 Loading NLI model: {S5_NLI_MODEL}...")
    _ = _load_dual_encoders()  # Pre-load (D2298: DeBERTa-v3-large sole verifier)
    print(f"   Running {len(pairs)} NLI inferences...")

    scores: list[dict] = []
    start = time.time()
    for i, pair in enumerate(pairs):
        definition, evidence, label = pair.definition, pair.evidence, pair.label
        if i % 50 == 0 and i > 0:
            elapsed = time.time() - start
            rate = i / elapsed
            eta = (len(pairs) - i) / rate
            print(f"   [{i}/{len(pairs)}] {rate:.1f}/s, ETA {eta:.0f}s")

        # D2322: use the raw-score primitive directly so the threshold sweep sees
        # honest continuous entailment/neutral/contradiction probabilities (the
        # old deberta_check returned 0.0 entailment on every non-pass verdict,
        # which made the sweep collapse to a binary pass/fail — BUG-092 family).
        _ent, _neu, _con = _nli_pair_scores(premise=evidence, hypothesis=definition)
        _passed = _ent >= 0.10
        # BUG-651: the HEAD is for a human reading the report; the DIGEST is the identity a later reader can JOIN on,
        # and the two claim ids are what make a NEGATIVE's label checkable after the fact instead of assumed.
        scores.append({
            "definition_head": definition[:HEAD_CHARS],
            "evidence_head": evidence[:HEAD_CHARS],
            "definition_sha16": digest(definition),
            "evidence_sha16": digest(evidence),
            "fb_id": pair.fb_id,
            "evidence_fb_id": pair.evidence_fb_id,
            "pair_kind": pair.pair_kind or label,
            "evidence_index": pair.evidence_index,
            "same_fb": bool(pair.fb_id) and pair.fb_id == pair.evidence_fb_id,
            "expected_label": label,
            "nli_label": "ENTAILMENT" if _passed else "NEUTRAL",
            "nli_score": _ent,
            "entailment_score": _ent,
            "neutral_score": _neu,
            "contradiction_score": _con,
        })

    elapsed = time.time() - start
    print(f"   ✅ {len(pairs)} pairs in {elapsed:.0f}s ({len(pairs)/elapsed:.1f}/s)")

    # Analyze threshold candidates. D2322: start at 0.05 (DeBERTa entailment scores
    # on paraphrase evidence cluster LOW — the old 0.50-0.95 range was a stale
    # ModernBERT-era guess that never covered the D2298 operating threshold 0.10).
    thresholds = np.arange(0.05, 0.96, 0.05)
    results = []

    for t in thresholds:
        # Binary classification: entailment_score >= t → POSITIVE prediction
        tp = fp = tn = fn = 0
        for s in scores:
            pred_positive = s["entailment_score"] >= t
            actual_positive = s["expected_label"] == "POSITIVE"

            if pred_positive and actual_positive:
                tp += 1
            elif pred_positive and not actual_positive:
                fp += 1
            elif not pred_positive and not actual_positive:
                tn += 1
            else:
                fn += 1

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

        results.append({
            "threshold": round(float(t), 2),
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "precision": round(precision, 3),
            "recall": round(recall, 3),
            "f1": round(f1, 3),
        })

    # Find best threshold by F1 (balanced) and by precision (fail-closed)
    best_f1 = max(results, key=lambda r: r["f1"])
    best_precision, _floor_met = select_pass_threshold(results, NLI_PRECISION_FLOOR)

    return {
        "pair_count": len(pairs),
        "threshold_candidates": results,
        "best_f1_threshold": best_f1,
        "best_precision_threshold": best_precision,
        "precision_floor": NLI_PRECISION_FLOOR,
        "precision_floor_met": _floor_met,
        "raw_scores": scores,
    }


def select_pass_threshold(results: list[dict], floor: float) -> tuple[dict, bool]:
    """Pick the PASS bar: highest-RECALL candidate whose precision still meets `floor`.

    Returns ``(row, floor_met)``. The rule is deliberately "lowest threshold that clears the
    floor", not "highest precision": precision is monotone in the threshold, so argmax-precision
    always walks to the grid edge and converts a calibration into a recall sacrifice.

    BUG-1627 (C16): when NO candidate reaches the floor this returns the precision CEILING with
    ``floor_met=False`` and the report says the floor is unreachable on this population. The
    previous version fell back to ``results[len(results)//2]`` — the MEDIAN threshold, usually
    whatever was already configured — and the report then labelled that row
    "best precision (fail-closed)". A fail-closed selector that silently fails OPEN is worse
    than no selector, because the label is what a human reads.
    """
    meeting = [r for r in results if r["precision"] >= floor]
    if meeting:
        return max(meeting, key=lambda r: r["recall"]), True
    return max(results, key=lambda r: (r["precision"], -r["threshold"])), False


def print_report(calibration: dict) -> None:
    """Print calibration report with threshold recommendations."""
    if calibration.get("dry_run"):
        print(f"\n🔍 DRY RUN — {calibration['pair_count']} pairs would be processed")
        return

    print("\n" + "=" * 70)
    print("NLI THRESHOLD CALIBRATION REPORT")
    print("=" * 70)

    candidates = calibration["threshold_candidates"]
    print(f"\n{'Threshold':>10} {'Prec':>7} {'Recall':>7} {'F1':>7} {'TP':>5} {'FP':>5} {'TN':>5} {'FN':>5}")
    print("-" * 60)
    for r in candidates:
        marker = ""
        if r == calibration["best_f1_threshold"]:
            marker = " ← best F1"
        elif r == calibration["best_precision_threshold"]:
            _met = calibration.get("precision_floor_met", True)
            marker = (" ← PASS bar (meets precision floor)" if _met
                      else " ← CEILING ONLY — NO THRESHOLD MEETS THE FLOOR")
        print(f"{r['threshold']:>10.2f} {r['precision']:>7.3f} {r['recall']:>7.3f} "
              f"{r['f1']:>7.3f} {r['tp']:>5} {r['fp']:>5} {r['tn']:>5} {r['fn']:>5}{marker}")

    print("\n📊 RECOMMENDED THRESHOLDS:")
    best_f1 = calibration["best_f1_threshold"]
    best_prec = calibration["best_precision_threshold"]
    # BUG-670 / D2185: the marginal band must sit STRICTLY BELOW the entailment bar
    # (invariant 0 <= marginal < entailment < pass). The old max(0.40, ...) floor returned
    # 0.40 when best_f1 = 0.05, i.e. 0.40 > 0.05, which would FATAL
    # pipeline_paths._validate_nli_thresholds() if blindly applied.
    marginal = max(0.0, best_f1["threshold"] - _MARGINAL_BELOW_ENTAILMENT)
    # R5 (BUG-670): the F1-optimal and precision-optimal bars are independent measurements;
    # the marginal leg of the invariant is safe by construction above, but the
    # entailment < pass leg is NOT if best_f1 >= best_prec. Surface it rather than emit a
    # self-contradictory trio (report is a footgun — do not let a human paste it in blind).
    if best_f1["threshold"] >= best_prec["threshold"]:
        print("\n⚠️  DEGENERATE CALIBRATION: best_f1 threshold "
              f"({best_f1['threshold']:.2f}) >= best_precision threshold "
              f"({best_prec['threshold']:.2f}); the D2185 invariant "
              "(entailment < pass) would be violated. Do NOT apply these two "
              "thresholds together — re-run calibration or pin a manual split.")
    print(f"   NLI_ENTAILMENT_THRESHOLD = {best_f1['threshold']:.2f}  (F1={best_f1['f1']:.3f})")
    print(f"   NLI_PASS_THRESHOLD      = {best_prec['threshold']:.2f}  (precision={best_prec['precision']:.3f})")
    print(f"   NLI_MARGINAL_THRESHOLD  = {marginal:.2f}  (invariant-safe lower bound)")

    # BUG-1627 (C16): an unreachable floor is a RESULT, not something to paper over with a median.
    if not calibration.get("precision_floor_met", True):
        print(f"\n\u274c PRECISION FLOOR UNREACHABLE: no threshold in this sweep reaches precision >= "
              f"{calibration.get('precision_floor')}. The row marked above is the precision CEILING, "
              "NOT a recommendation — do not re-mint a PASS bar from it (C16).")

    # Compare with the CURRENT config (C20/BUG-670: read, do not hardcode — the defaults
    # drifted 0.10 -> 0.05/0.5/0.0 under D-2863).
    print("\n📋 CURRENT CONFIG (pipeline_config.yaml):")
    print(f"   NLI_ENTAILMENT_THRESHOLD = {S5_NLI_ENTAILMENT_THRESHOLD:.2f}")
    print(f"   NLI_PASS_THRESHOLD      = {S5_NLI_PASS_THRESHOLD:.2f}")
    print(f"   NLI_MARGINAL_THRESHOLD  = {S5_NLI_MARGINAL_THRESHOLD:.2f}")

    drift = abs(best_f1["threshold"] - S5_NLI_ENTAILMENT_THRESHOLD)
    if drift > _DRIFT_TOLERANCE:
        print(f"\n⚠️  THRESHOLD DRIFT: recommended NLI_ENTAILMENT_THRESHOLD "
              f"differs from config by {drift:.2f}. Update pipeline_config.yaml.")

    # Save raw scores for analysis
    out_path = DATA_DIR / "metrics" / "nli_calibration.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    retain_previous_reading(out_path)  # BUG-1630: atomicity is not retention
    safe_write(out_path, json.dumps(calibration, indent=2, default=str))  # D2496: C6
    print(f"\n💾 Full results saved to {out_path}")


def retain_previous_reading(out_path: Path) -> Path | None:
    """Copy the reading this run is about to REPLACE into a history file, named by its own sha.

    BUG-1630 (D-329/D-331): `safe_write` is atomic and crash-safe, but atomicity is not RETENTION. Before this,
    every re-run overwrote the single artifact, so a re-mint could never be audited against the reading it
    superseded and any claim about the old reading became unfalsifiable. (Measured cost: a whole sitting could not
    settle whether the 2026-10-07 sweep reached 0.55, because the evidence behind it had already been replaced.)

    The fixed path keeps its exact meaning — this only ADDS a copy beside it, so no consumer changes and no second
    home for the current reading is created (C21). The name carries the CONTENT sha and the UTC stamp so a reader
    can tell two readings apart without opening them; an identical copy is not re-written (idempotent).

    Returns the history path (or None when there was nothing to retain).
    """
    if not out_path.exists():
        return None
    previous = out_path.read_bytes()
    if not previous.strip():
        return None
    history = out_path.parent / _CALIBRATION_HISTORY_DIR
    history.mkdir(parents=True, exist_ok=True)
    sha16 = hashlib.sha256(previous).hexdigest()[:DIGEST_HEX_CHARS]
    # Dedupe by CONTENT, never by filename. The filename carries a clock, so a name-existence test is
    # idempotent only within one second — two runs a minute apart would archive the SAME reading twice and
    # the next reader would count two readings. Keying on the sha makes "one reading, one file" true by
    # construction (self-caught: the first version of this guard was timestamp-dependent and the control
    # that should have caught it passed a mutant, because both calls landed in the same second).
    for existing in sorted(history.glob(f"{out_path.stem}__{sha16}__*.json")):
        return existing
    dest = history / f"{out_path.stem}__{sha16}__{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.json"
    safe_write(dest, previous)  # bytes in, bytes out: the old reading is copied VERBATIM, never re-serialised
    print(f"\n🗄  retained the previous calibration reading -> {history.name}/{dest.name}")
    return dest


def _fixture(n_claims: int = 40, passages: int = 3) -> list[dict]:
    """A synthetic FB set whose every passage is UNIQUE and attributable, so a mislabelled pair is detectable."""
    out = []
    for i in range(n_claims):
        out.append({
            "fb_id": f"claim{i:03d}",
            "definition": f"Claim {i} states that mechanism number {i} produces consequence {i} under boundary {i}.",
            "evidence_passages": [f"Passage {i}-{j}: a distinct sentence about mechanism {i} and effect {j}." * 2
                                  for j in range(passages)],
        })
    return out


def selftest() -> int:
    """Known-answer controls for the BUG-651 repair, and for the defect they are aimed at.

    Every control is PAIRED, because a repair that merely stops producing one class of row passes a one-sided test:
    the negatives must be provably foreign AND still be produced, the positives must still be own-passage, the digest
    must separate two passages that a 100-character head cannot, and the digest must not be an accident of one text.

    Returns:
        0 when every control held, 1 when any failed (fail-closed, never an approval).
    """
    failures: list[str] = []
    checks = 0          # DERIVED, never declared: a hand-maintained control count is a magic number that drifts (C20)

    def check(label: str, got: object, want: object) -> None:
        nonlocal checks
        checks += 1
        if got != want:
            failures.append(f"{label}: got {got!r}, want {want!r}")

    fbs = _fixture()
    pairs, evidence, stats = build_auto_pairs(fbs)

    # (1)/(2) THE LABEL IS TRUE BY CONSTRUCTION, IN BOTH DIRECTIONS.
    negatives = [p for p in pairs if p.label == "NEGATIVE"]
    positives = [p for p in pairs if p.label == "POSITIVE"]
    check("(1) no NEGATIVE pair carries the anchor's own passage",
          sum(1 for p in negatives if p.fb_id == p.evidence_fb_id), 0)
    check("(1b) negatives are still PRODUCED (a vacuous pass is not a pass)", len(negatives) > 0, True)
    check("(2) every POSITIVE pair points at the anchor's own passage",
          all(p.fb_id == p.evidence_fb_id for p in positives), True)
    check("(2b) positives are still PRODUCED", len(positives) > 0, True)

    # (2c) THE GUARD ACTUALLY FIRED. With 40 claims x 3 passages, an unfiltered draw lands on the anchor ~2.5% of the
    #      time, so a repair that is present but never reached would report zero refusals here. This control reads the
    #      returned count - the first version asserted that the function had a docstring, which proves nothing.
    check("(2c) the exclusion was EXERCISED, not merely present", stats.rejected > 0, True)
    check("(2c-ii) the fixture's negatives were not manufactured by refusing everything",
          stats.negatives > 0 and stats.rejected < stats.negatives * _NEG_DRAW_ATTEMPTS, True)

    # (3) EVERY PAIR IS JOINABLE: a threshold that cannot name the claim that moved it is a number, not evidence.
    check("(3) every pair carries a non-empty fb_id", all(p.fb_id for p in pairs), True)
    check("(3b) every pair carries the drawn kind", all(p.pair_kind in ("POSITIVE", "NEGATIVE") for p in pairs), True)

    # (4) THE DEFECT ITSELF: two passages that share their first 100 characters must NOT share an identity.
    head = "x" * HEAD_CHARS
    a, b = head + " first ending", head + " second ending"
    check("(4) a 100-char head cannot distinguish two passages (the defect)", a[:HEAD_CHARS] == b[:HEAD_CHARS], True)
    check("(4b) the digest CAN distinguish them", digest(a) == digest(b), False)
    check("(4c) the digest is stable for one text", digest(a), digest(a))

    # (5) A CORPUS THAT CANNOT SUPPLY A NEGATIVE MUST NOT INVENT ONE: one claim, so no foreign passage exists.
    lone = [{"fb_id": "only", "definition": "A single claim with a definition long enough to be usable by the sweep.",
             "evidence_passages": ["The only passage this corpus holds, long enough to pass the length filter."]}]
    lone_pairs, _, lone_stats = build_auto_pairs(lone)
    check("(5) a one-claim corpus yields POSITIVES only", [p.label for p in lone_pairs], ["POSITIVE"])
    check("(5b) the one-claim corpus reports the anchor as UNLABELABLE", lone_stats.unlabelable, 1)
    # (5c) THE CAP BINDS: every attempt is refused, then the scan finds nothing. A cap that did not bind would either
    #      loop for ever or (worse) emit the same-FB pair as a negative; the count proves which branch ran.
    check("(5c) the redraw cap binds at exactly _NEG_DRAW_ATTEMPTS", lone_stats.rejected, _NEG_DRAW_ATTEMPTS)
    check("(5d) no NEGATIVE was invented to fill the hole", lone_stats.negatives, 0)

    # (6) A BARE TRIPLE STILL WORKS (an older caller) and is normalised with EMPTY identity - absent, not invented.
    from pipeline.nli_calibrate import Pair as _Pair
    normalised = [_Pair(*p) if not isinstance(p, _Pair) else p for p in [("d" * 60, "e" * 60, "POSITIVE")]]
    check("(6) a bare triple normalises with empty identity", normalised[0].fb_id, "")

    # (7) THE POPULATION HELPER IS THE DERIVATION THE CONSTANTS USE. A --run-id that re-derived the path itself would
    #     be a second home for the layout (C12) and could name a run it did not read; this control proves one derivation.
    #     (7b) runs against a THROWAWAY root, because `_ckpt` mints its parent directory - a control must not leave an
    #     empty run directory inside the pipeline tree that a later census would read as "this run happened".
    check("(7) checkpoint_for(S4_DIR) IS STAGE4_CHECKPOINT", checkpoint_for(S4_DIR), STAGE4_CHECKPOINT)
    with tempfile.TemporaryDirectory() as _tmp:
        named = checkpoint_for(Path(_tmp), "some-other-run")
        check("(7b) a named run resolves to that run's own directory", (named.parent.name, named.name),
              ("some-other-run", STAGE4_CHECKPOINT.name))

    # (8) THE PASS-BAR SELECTOR IS RULE-DRIVEN, NOT GRID-EDGE-DRIVEN. Precision is monotone in the
    #     threshold, so argmax-precision always walks to the grid edge and silently trades recall away.
    #     The rule is "the lowest bar that clears the floor" — every point of recall the floor permits.
    _grid = [
        {"threshold": 0.50, "precision": 0.843, "recall": 0.414},
        {"threshold": 0.55, "precision": 0.859, "recall": 0.401},
        {"threshold": 0.60, "precision": 0.874, "recall": 0.389},
    ]
    _row, _met = select_pass_threshold(_grid, 0.85)
    check("(8) the selector takes the LOWEST bar that clears the floor (max recall, not max precision)",
          _row["threshold"], 0.55)
    check("(8b) and reports the floor as MET", _met, True)
    # (8c)/(8d) THE DEFECT ITSELF (BUG-1627): an unreachable floor must be an UNAMBIGUOUS RESULT.
    #     The old code returned results[len//2] == 0.55 on this fixture and print_report labelled that
    #     same row "best precision (fail-closed)" — a fail-closed selector failing OPEN with a safe label.
    _low = [
        {"threshold": 0.50, "precision": 0.700, "recall": 0.500},
        {"threshold": 0.55, "precision": 0.710, "recall": 0.480},
        {"threshold": 0.60, "precision": 0.760, "recall": 0.450},
    ]
    _row2, _met2 = select_pass_threshold(_low, 0.85)
    check("(8c) an unreachable floor is reported UNMET, never silently satisfied", _met2, False)
    check("(8d) and the row returned is the CEILING, not the median", _row2["threshold"], 0.60)

    # (9) BUG-1630: ATOMICITY IS NOT RETENTION. A superseded reading must survive the write that replaces it, and it
    #     must survive BYTE-IDENTICAL — a re-serialised copy would silently launder a schema change — while the fixed
    #     path keeps its exact meaning. (9b) makes retention idempotent: without it a re-run would fill the history with
    #     duplicates of ONE reading, which looks like two readings to the next reader.
    with tempfile.TemporaryDirectory() as _tmp:
        _p = Path(_tmp) / "nli_calibration.json"
        _p.write_text('{"reading": "old"}', encoding="utf-8")
        _h1 = retain_previous_reading(_p)
        check("(9) the superseded reading is retained beside the artifact",
              _h1 is not None and _h1.exists(), True)
        check("(9a) and retained BYTE-IDENTICAL, not re-serialised",
              _h1.read_text(encoding="utf-8") if _h1 else None, '{"reading": "old"}')
        # (9b)/(9d) IDEMPOTENCE MUST BE BY CONTENT, NOT BY FILENAME. The archive name carries a clock, so two
        #     calls in the SAME second collide on the name and even a broken guard yields one file — which is how
        #     the first version of this control passed a mutant. The control therefore forces two DIFFERENT clocks
        #     and counts files: only a content-keyed guard can still return one.
        _real_strftime = time.strftime
        _stamps = iter(["20260101T000000Z", "20260101T000001Z"])
        time.strftime = lambda fmt, *a: (next(_stamps) if fmt == "%Y%m%dT%H%M%SZ" else _real_strftime(fmt, *a))
        try:
            _h2 = retain_previous_reading(_p)
            _h3 = retain_previous_reading(_p)
        finally:
            time.strftime = _real_strftime
        check("(9b) retention is IDEMPOTENT across two CLOCKS - one reading is never archived twice", _h2, _h1)
        check("(9b-ii) and the second call at a later clock also returns the first file", _h3, _h1)
        # (9d) THE COUNT IS THE CONTROL A READER WOULD RUN, and it cannot be satisfied by clock luck.
        _hist_files = sorted((Path(_tmp) / _CALIBRATION_HISTORY_DIR).glob("*.json"))
        check("(9d) the history holds exactly ONE file after three retains", len(_hist_files), 1)
        check("(9c) the fixed path is NOT touched by retention",
              _p.read_text(encoding="utf-8"), '{"reading": "old"}')

    print(f"nli_calibrate (BUG-651) selftest: {checks} control(s)")
    if failures:
        for f in failures:
            print(f"   \u274c {f}")
        print(f"   {len(failures)} FAILED - the calibration instrument is NOT trustworthy (fail-closed)")
        return 1
    print("   \u2705 all controls held - negatives are provably foreign AND produced, positives are still own-passage, "
          "pairs are joinable, a 100-char head cannot masquerade as identity, and a corpus with no foreign passage "
          "invents none")
    return 0


def main():
    parser = argparse.ArgumentParser(description="NLI Threshold Calibration")
    parser.add_argument("--auto", action="store_true",
                        help="Auto-calibrate from Stage 4 FB evidence passages")
    parser.add_argument("--labeled", type=str,
                        help="Path to hand-labeled JSONL calibration file")
    parser.add_argument("--dry-run", action="store_true",
                        help="Validate inputs without loading NLI model")
    parser.add_argument("--output", type=str, default=str(DATA_DIR / "metrics" / "nli_calibration.json"),
                        help="Output path for calibration results")
    parser.add_argument("--selftest", action="store_true",
                        help="Run the BUG-651 known-answer controls (no model, no corpus, no files written)")
    parser.add_argument("--run-id", type=str, default=None,
                        help="Stage 4 run to calibrate against (default: this process's run). Recorded in the output "
                             "so the stamp names the population it measured (D-3273).")

    args = parser.parse_args()

    if args.selftest:
        sys.exit(selftest())

    population: dict[str, object] = {}
    if args.auto:
        fbs = load_fbs_from_stage4(args.run_id)
        if len(fbs) < 3:
            print("❌ Need ≥3 FBs for auto-calibration. Run S2+S4 first.")
            sys.exit(1)
        pairs, _, draw = build_auto_pairs(fbs)
        from pipeline.pipeline_paths import get_run_id
        population = {"source": "stage4_checkpoint", "run_id": args.run_id or get_run_id(),
                      "claims": len(fbs), "positives": draw.positives, "negatives": draw.negatives,
                      "same_claim_draws_refused": draw.rejected, "claims_with_no_foreign_passage": draw.unlabelable}
    elif args.labeled:
        pairs = load_labeled_pairs(args.labeled)
    else:
        print("❌ Specify --auto or --labeled PATH")
        sys.exit(1)

    if len(pairs) < 10:
        print(f"❌ Need ≥10 calibration pairs, got {len(pairs)}")
        sys.exit(1)

    calibration = calibrate(pairs, dry_run=args.dry_run)
    calibration["population"] = population
    print_report(calibration)


if __name__ == "__main__":
    main()
