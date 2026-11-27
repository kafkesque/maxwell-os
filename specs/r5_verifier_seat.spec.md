# r5_verifier_seat.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — a SPEC PLAN, NOT yet paired with a `tests/test_r5_verifier_seat_spec.py`
contract. Per `specs/README.md` rule 1, the contract is minted in the SAME change that wires the
first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask IV-GOVERNANCE 2.3 "R5 Generator ≠ Verifier" (2026-11-27) +
subagent 20261127_17 verifier-model market research. Consolidated in
`governance/evidence/RESEARCH_DECISIONS_20261127.md` §1.

**Grounded in:** `config/model_roles.yaml` (review seat `model: null` / `source: UNCALIBRATED`;
`analyze` REFUSED gpt-oss-20b because `served_ctx 32768 < 131072`, BUG-1573),
`config/eval_integrity.yaml` (floors + provenance tiers), CONSTITUTION.md R5 (generator ≠ verifier,
different model family), C2/C4 (no vendor lock-in).

---

## 1. THE PROBLEM (verified, not recalled)

The R5 review seat is **vacant**: `config/model_roles.yaml` shows `review: {model: null,
source: UNCALIBRATED}`. The model that was being tried for it, **gpt-oss-20b**, is disqualifying for
TWO independent reasons:

1. **It is not a verifier at all.** Its official model card reports **no RewardBench / JudgeBench /
   fact-checking scores**, and shows **SimpleQA accuracy 6.7% / hallucination rate 91.4%**, PersonQA
   15.5% / halluc 53.2%. It is absent from the official RewardBench v1 leaderboard CSV.
2. **Its context window is too small** for the role as declared (BUG-1573): `served_ctx 32768` vs the
   `131072` the `analyze` role declares.

So BUG-1573 ("context too small") was only the *surface* symptom; the deeper defect is that the seat
was pointed at a model with **no verifier evidence**. R5 (generator ≠ verifier, different family) is
the anti-drift/slop rail that keeps Maxwell OS scaffolding centred — an unverified verifier is a
silently-disabled rail.

## 2. THE DECISION

**Review seat = `Skywork/Skywork-Critic-Llama-3.1-70B`**, paired with
**`Bespoke-MiniCheck-7B`** (or `MiniCheck-Flan-T5-L` 770M) as the factual-entailment pre-pass.

| Role | Model | Family | Evidence (primary source) | Local 64GB |
|---|---|---|---|---|
| Review (R5 seat) | Skywork-Critic-Llama-3.1-70B | Llama-3.1 (≠ Qwen ✓) | RewardBench v1 **93.3%** (Chat 96.6 / Chat-Hard 87.9 / Safety 93.1 / Reasoning 95.5); beats GPT-4o 86.7, Claude-3.5 84.2; generative verdict+critique | ~40GB @4-bit ✓ |
| Fact-check pre-pass | Bespoke-MiniCheck-7B / MiniCheck-Flan-T5-L | (checker; base family unpublished — flag) | **#1 LLM-AggreFact ~77.4**; MiniCheck-Flan-T5-L 75.0 ≈ GPT-4 at 400× lower cost | trivially ✓ |
| Fallback (scalar) | Skywork-Reward-V2-Llama-3.1-8B | Llama-3.1 (≠ Qwen ✓) | RB1 96.4 / RB2 84.1 / JudgeBench 80.0 | 8B ✓ (custom reward-head) |

**Rejected:** CompassJudger (Qwen-based → same family as generator, violates R5);
DeepSeek-R1-Distill-Qwen (same); Llama-3.3-70B (LLM-AggreFact 67.4, mediocre judge);
JudgeLM (superseded 2023); gpt-oss-20b (no evidence).

## 3. INVARIANTS (falsifiable; each states the failure it prevents)

### INV-V1 — the R5 seat is a DIFFERENT model family from the generator
The review model's base family must be provably ≠ the generator family (Qwen). *Failure prevented:*
the verifier silently agreeing with the generator because they share weights/biases (the
self-preference collapse arXiv 2410.21819 / 2603.17111 measures).

### INV-V2 — family ≠ is NECESSARY-NOT-SUFFICIENT
A different family alone does not make the seat reliable. The seat must ALSO carry (a) **planted-error
capability receipts** — the verifier must demonstrably catch a deliberately-planted false fact at a
measured rate — and (b) the **generator↔verifier disagreement-rate** as the live drift signal.
*Failure prevented:* a seat that is a different family but still blind to the specific drift mode.

### INV-V3 — base families are VERIFIED before seating (not assumed)
Both Skywork-Critic AND Bespoke-MiniCheck base families must be confirmed non-Qwen before the seat is
armed. Bespoke-MiniCheck-7B's base family is **unpublished** and must be checked. *Failure prevented:*
R5 silently collapsing to same-family if both turn out Qwen-backed (flagged in §5).

### INV-V4 — license is checked against C2/C4 before adoption
Skywork models use the **Skywork Community License** (NOT Apache/MIT). The license must be read and
resolved against C2 (no vendor lock-in) / C4 (open formats, multiple model families) before wiring.
*Failure prevented:* introducing a license-encumbered dependency that breaks sovereignty.

### INV-V5 — pre-built artifact absence is declared, not papered over
No pre-built GGUF/MLX is confirmed for Skywork-Critic; the plan is to convert HF safetensors. The
conversion step must be explicit and produce a measured receipt (decode_tps, served_ctx) into
`config/model_roles.yaml` via `scripts/hardware_calibrate.py --record`. *Failure prevented:* a seat
declared "armed" without a MEASURED receipt (the same UNCALIBRATED state the role is in today).

## 4. ACCEPTANCE GATE (draft — mirrors the existing hardware_calibrate receipt pattern)

`python3 scripts/hardware_calibrate.py --record skywork-critic-70b-MLX-4bit 3` produces a receipt, and
the review role flips from `UNCALIBRATED` to a measured state ONLY when all of:
1. base family ≠ Qwen (recorded in the receipt),
2. license disposition recorded (ACCEPTED / REJECTED with fallback named),
3. planted-error capability receipt ≥ declared floor in `config/eval_integrity.yaml`,
4. disagreement-rate signal wired and non-constant.

## 5. RE-EXAMINE / FLAGGED (do not wire silently)

1. **Skywork Community License vs C2/C4** — if it conflicts, fallback is Prometheus-2 (Mistral, more
   permissive, weaker RewardBench ~84 secondary-source only).
2. **Bespoke-MiniCheck base family unpublished** — if Qwen-based, R5 family rule applies to it too.
3. **"gpt-oss-120b ≈ 92.3% RewardBench"** — UNVERIFIED, not in official CSV; do not rely on it.
4. **Prometheus-2 RewardBench ≈ 84** — secondary aggregator only; treat as unverified.
5. **Skywork-Reward-V2 custom reward head** — not drop-in; needs custom MLX/GGUF code.

**MTR reference:** this spec backs the open task to arm the R5 seat (step 4 of the consequential
order in `governance/evidence/RESEARCH_DECISIONS_20261127.md` §7).
