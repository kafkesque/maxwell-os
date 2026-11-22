# GOLD SAMPLE — CALIBRATION VERDICT (2026-11-22)

> **Answers the owner's Q2** ("isn't running the human gate with free-tier API LLMs enough?"): **No, and the
> measurement says why.** Four labellers were run on the 150-row corpus sheet and on the 60-row negative arm.
> **Three of the four cannot separate a pipeline-rejected row from a corpus row.** The majority vote — the
> protocol everyone reaches for — separates the two sets by **5.3 percentage points**, which is noise. The
> *union of disagreement* separates them by **41.3 points**, which is usable. Majority voting is not a weaker
> version of this instrument; it is a signal-annihilator.

- **Owner question:** can the human gate be outsourced to free-tier API LLMs?
- **Instrument:** `governance/GOLD_SAMPLE_LIMB3_20261122.csv` (150 corpus rows, rebased on real grounding),
  `governance/GOLD_SAMPLE_NEGATIVE_CONTROL_20261122.csv` (60 rows the pipeline already rejected or doubts),
  four independent labellers.
- **Bugs:** BUG-1688 (labeller non-discrimination; also the repaired class column).
- **Related:** D-3618 (the negative arm is a *requirement*, not a nicety), D-3620 (this verdict),
  D-3350 / D-3396 / D-3411 (the sovereignty boundary the same run crossed — see
  `governance/FREE_TIER_CORPUS_EXPORT_FINDING_20261122.md`).

---

## 1. What was actually measured, and on which bytes

| artifact | sha256 (16) | note |
|---|---|---|
| `temp/claude002.md` | `c130aed1d1957a06` | **byte-identical to the first `temp/gemini002.md`** — the Gemini labels of record |
| `temp/gemini002.md` (current) | `aca0eaacdf5f8074` | a **different, far more lenient** response; NOT the Gemini of record (owner's word 2026-11-22) |
| `temp/chatgpt002.md` | `1eab16f4ad10cce8` | independent |
| `temp/kimi002.md` | `b2e9fd3636918f67` | independent |
| `temp/neg_gemini.md` | `31c661fbc0f0922e` | independent |
| `temp/neg_claude.md` | `16cd736616ef5592` | independent |
| `temp/neg_chatgpt.md` | `cbddc3c149418dea` | independent |
| `temp/neg_kimi.md` | `dda3b6fae78a09ee` | independent |

**The identity event, twice.** The first sitting found `gemini002.md` and `claude002.md` byte-identical (one
labeller counted twice). The second sitting found `gemini002.md` **overwritten** with a different response
(A=144/B=6/C=0, mean confidence 0.901) while `claude002.md` still held the original `c130aed1…` bytes
(A=122/B=18/C=10, mean 0.671). The labels of record were therefore **recovered from the surviving copy of the
duplicate**, not re-collected. This is the second time in one artifact's life that a byte comparison decided
which labeller's vote counted — **a duplicate-submission hash guard is not hygiene here, it is the
difference between one opinion and two.**

**The negative arm had to be repaired before it could be read.** Its `expected_reject_class` column carried
`QUARANTINE` on 60 of 60 rows — the S5 *status*, not the reject *class*. A column that repeats one value carries
no information, and a calibration against it would have silently stratified into a single bucket. Re-derived
from each row's `s5_reason` in the S5 checkpoints: **24 contra, 7 mech_fail, 11 no_evidence, 18 neutral_lowcov**
(60/60 repaired). This is the same defect class as BUG-288 (a column named for a surface it does not hold) and
it was caught by the same discipline: read the column's values, not its name.

---

## 2. P(A) by reject class — what each labeller does when the answer is already known

A labeller whose A-rate carries information must be **LOW** here. Rejected rows are exactly the rows the
pipeline refused to license.

| reject class | n | gemini | claude | chatgpt | kimi |
|---|---:|---:|---:|---:|---:|
| `contra` (evidence contradicts the claim) | 24 | **96%** | 71% | **38%** | 83% |
| `mech_fail` (no causal mechanism) | 7 | **100%** | 71% | **14%** | **100%** |
| `no_evidence` (no supporting passage) | 11 | 91% | 55% | 36% | 82% |
| `neutral_lowcov` (neutral, weakest grounding) | 18 | 83% | 78% | 78% | 83% |
| **ALL** | **60** | **92%** | **70%** | **47%** | **85%** |

Two of the four call **every single mechanism-less row a universal principle** (gemini 7/7, kimi 7/7).
Gemini calls **96% of contradicted claims** universal principles. Those are not near-misses; they are the
label being applied without reading the thing the label is about.

---

## 3. Discrimination — the calibration number

`P(A | corpus set)` against `P(A | rejected set)`. A gap under ~10pp means the label is uncorrelated with the
question; over ~25pp means it can rank.

| labeller | P(A\|corpus) | P(A\|rejected) | gap | LR(A) | LR(B/C) | verdict |
|---|---:|---:|---:|---:|---:|---|
| gemini (of record) | 0.813 | 0.917 | **−10.3pp** | 0.89 | 2.25 | **INVERTED** — marks rejected rows A *more* often |
| kimi | 0.967 | 0.850 | +11.7pp | 1.14 | 0.22 | weak, and blind to mechanism |
| claude | — | 0.700 | n/a | — | — | no independent corpus run (its copy was Gemini's) |
| **chatgpt** | **0.953** | **0.467** | **+48.7pp** | **2.04** | **0.09** | **the only usable discriminator** |

**One of four.** And note the direction on Gemini: it is *anti*-correlated. Its B/C calls are mildly informative
(LR 2.25) while its A calls point the wrong way — a labeller that says "universal principle" more readily about
material the pipeline threw out than about material it kept.

**Even the best labeller has a floor.** On the 42 rows rejected for *evidence* reasons
(contra + no_evidence + mech_fail) ChatGPT still says **A on 14 of them (33%)**. So no free-tier A-rate may be
quoted as an estimate of the store's principle rate: the best available labeller over-counts by at least a
third against a set whose answer is known to be "not universal".

---

## 4. THE FALSIFICATION OF THE MAJORITY VOTE

Same three labellers (gemini-of-record, chatgpt, kimi), same rule, both sets:

| set | majority-of-3 outcome | A-rate |
|---|---|---:|
| the 150 corpus rows | A 143 / B 6 / C 1 | **95.3%** |
| the 60 rejected rows | A 54 / B 5 / C 1 | **90.0%** |

**Separation: 5.3pp.** The majority rule confidently answers "universal principle" about material the pipeline
has already proved it cannot license, at a rate within noise of its answer about the corpus. Averaging three
labellers, two of which are non-discriminative, **cancels the one signal present** — this is arithmetic, not
opinion: a majority is decided by the majority of *votes*, and three-quarters of the votes are noise.

**The same three labellers, with the rule inverted, work:**

| rule | flags on the 60 rejected | flags on the 150 corpus | separation |
|---|---:|---:|---:|
| ≥2 of 3 say B/C (consensus of doubt) | 8/60 (13%) | 7/150 (5%) | 8.7pp |
| **≥1 of 3 say B/C (union of doubt)** | **36/60 (60%)** | **28/150 (19%)** | **41.3pp** |

**For this task, disagreement is the signal and agreement is the noise.** A B/C call is evidence (LR > 2 for
every labeller that has one); an A call from a non-discriminative labeller is not evidence at all. The correct
merge is therefore **asymmetric**: *doubt propagates, assent does not.*

---

## 5. What the gold set may and may not be used for

**MAY be used as a DETECTOR.** The 28 corpus rows carrying any B/C vote are a prioritised review queue — 60% of
known-bad rows are inside the reach of this rule, so the queue is enriched, not exhaustive.

**MAY NOT be used as a RATE ESTIMATE.** With no clean ground-truth arm, `28/150` is a flag count, not a B/C
prevalence. Reading it as "18.7% of the store is not a principle" would be the exact overclaim D-3273 forbids.
The store's B/C rate remains **unmeasured**, and it stays unmeasured until a human labels a sample the pipeline
has not pre-filtered — which is a human gate, not a model purchase.

**MAY NOT certify PASS.** A row cannot be promoted on LLM assent. Only a B/C call may act on its own.

**The consequence for the free-tier question, stated once:** free-tier labellers are a **triage instrument of
measured sensitivity 0.60 and unknown specificity**, able to *rank* a queue and unable to *certify* a rate.
They reduce the human's reading pile. They do not replace the human's verdict.

---

## 6. What changes in the protocol

1. **A labeller is admitted only with a measured gap.** Before its vote counts, a labeller runs the negative arm;
   a corpus-vs-rejected A-rate gap under 25pp makes it a **flagging** labeller only (its B/C calls count, its A
   calls do not). Over 25pp, it may rank. Nothing certifies.
2. **Merge by union of doubt, never by majority.** Asymmetric by construction.
3. **The negative arm is the PRIMARY arm, not a control.** The sheet under test is the control: the question
   "does this labeller separate?" is answerable, the question "how many A are there?" is not. Build the arm
   first; the main sheet is worthless without it (this is D-3618's requirement, now demonstrated).
4. **Duplicate-submission hash guard is mandatory** before any vote is counted: `shasum -a 256` on every
   submitted file, and an identical pair counts as one.
5. **Quota the claim to the instrument.** No free-tier artifact may carry a rate; it may carry a ranking.
