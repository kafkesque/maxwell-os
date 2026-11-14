# RULING 2026-11-14 (owner word) — HOSTED FALLBACK WHEN A LOCAL HOST IS BUSY: BOUNDED, SCOPED, AND SUNSET

**The owner's words, this sitting:** *"I temporarily approve your recommendation and as rule if local llm is busy using
an other local llm is out of the question automatically switch to temporarily solution so we can uninterruptedly build
and go forward with our workflow."*

This note exists because a temporary authorisation without a written scope and a written sunset becomes a permanent one
by inertia — which is a future tax, and this repository has 1,500 decisions telling itself not to pay those. It is a
**ruling under the owner's word**, dated, not a new decision id; if it is still needed after its sunset it must be minted
properly.

---

## 1. THE TRIGGER, stated as a condition and not a mood

The fallback may be used when **a local host is busy or unavailable**, concretely:
- the oMLX engine is held by a live lane (S2 today), so no deep-tier reviewer may be loaded — **BUG-1181**; or
- the declared local reviewer/model is absent, erroring, or refusing (the gate's own HTTP-400 / oversized class, BUG-746).

It may **never** be triggered by preference, by a desire for a stronger model, or by impatience with a local rung.

## 2. WHAT IS AUTHORISED

| Use | Authorised | Condition |
|---|---|---|
| Authoring code, patches, config blocks, rail drafts, audit scripts | **YES** | artifact is text about *this repo*, never corpus content |
| Adversarial **audit** of conductor-authored work (a second, independent opinion) | **YES** | the auditor must be a **different host AND different family from the author** — DeepSeek authoring ⇒ non-DeepSeek auditor (T-386 exclusion b) |
| Vetting a candidate for a *second* R5 seat against the 24-item fixture | **YES** | fixture items are source code; rows must carry the candidate's own reviewer name (T-386) |
| Long-context reading of a single oversized module to *advise* on it | **YES** | advisory only — see §3, it may not certify |

## 3. WHAT IS NOT AUTHORISED, unchanged by this ruling

1. **NO CORPUS TEXT LEAVES THE BOX.** Not a passage, not a cluster, not a prompt containing source, not an "anonymised"
   excerpt. C3 outranks C1 and outranks convenience. This is why the **gold-set annotation sitting stays local** and why
   no extraction stage may ever be hosted.
2. **NO HOSTED MODEL MAY HOLD THE R5 LANDING SEAT.** A verdict the rail cannot match is not a verdict
   (`scripts/check_r5_verdicts.py` matches on one declared reviewer name; see **T-386**).
3. **NO HOSTED MODEL MAY PRODUCE PIPELINE OUTPUT.** R14 stamps, `temp=0.0`, generator≠verifier and $0 marginal cost (C1)
   all assume the generator is the declared local model. An FB record from a hosted model is a provenance defect.
4. **NO SECOND LOCAL MODEL WHILE A LANE RUNS.** "Another local LLM" is explicitly out of the question — that is the
   measured shape of BUG-1181 (Phi-4 loaded at 00:49:51Z under the live lane, 8 minutes before the lane stopped).
5. **NO SKIPPING A RAIL** because a hosted model was used. Fast tier still needs its rails; deep tier still needs a local
   verdict at the window.

## 4. THE FALLBACK ORDER (so the choice is never improvised)

`local engine (free)` → *if busy* → `hosted, for authoring/audit ONLY` → *never* `a second local model` → *never* `hosted
for pipeline output`.

## 5. THE ONE CONTROL THIS RULING ADDS

**Every artifact authored with the fallback is named in its commit message with the model and the date** (e.g.
"authored with Gemini 2.5 Pro, 2026-11-14, hosted fallback ruling §1"). Authorship provenance is not in `pipeline_commit`
and will not appear in any R14 stamp, so the commit message is the only honest home. An unattributed hosted artifact is
indistinguishable from a conductor-authored one, and that is the slop door.

## 6. SUNSET

Expires at **whichever comes first**: the close of the first boundary window after lane 1 ends, or **2026-11-21**. Extension
requires a new owner word. On expiry, no artefact may be authored under it, and any still-needed capacity must be minted
as a decision with a named seat (T-386).

## 7. WHAT THIS RULING MAY NOT CLAIM

- It does not change C1: hosted use is bounded to non-pipeline authoring, and no FB is ever generated off-box.
- It does not weaken R5: the landing seat is exactly as independent as it was before, and possibly more (a non-DeepSeek
  auditor is now available for conductor-authored work, which the local seat never provided).
- It does not license source-code egress as a *settled* position — that exposure is still undecided and named in T-386;
  this ruling only records that the conductor already uses a hosted host by D-3370, so the question is open and live.

## 8. THE QUESTION THE OWNER ASKED ON 2026-11-14 15:34 — "CAN WE OUTSOURCE THE ANNOTATION SITTING?"

**NO. The annotation sitting is the one task in this tree that CANNOT be delegated to a hosted model, and the reason is
not policy, it is the object of the work.**

- **WHAT THE SITTING IS.** T-383's gold set asks a person to read 40 bundles of passages and write down the principles
  they teach, BLIND to S2's output, so that precision and recall can be computed against it.
- **WHAT THE INPUT IS.** Verbatim pages of the books in the corpus. `governance/evidence/T383_GOLD_LABELS_20261114.md`
  is 304,682 bytes of book text.
- **WHY THAT SETTLES IT.** §3 prohibition (1) of this ruling is *NO CORPUS TEXT LEAVES THE BOX*, and C3 outranks C1.
  Sending those 40 bundles to Claude, ChatGPT, Kimi or hosted Qwen does not strain that rule, it deletes it: the whole
  purpose of the gold set is to measure THIS pipeline on THIS corpus, and the corpus is the thing the sovereign constraint
  protects. A hosted annotation would also put the answer key inside a vendor's logs, where it would remain a copy of the
  measurement standard for the most commercially sensitive content Maxwell holds.
- **AND IT WOULD NOT EVEN BE MORE RELIABLE.** Two independent reasons, both structural:
  1. **Agreement is not truth.** A model annotator measures whether two models say the same thing. It does not measure
     whether the principle is in the passage. That is the entire value of an external standard (R5's logic, one level up).
  2. **Family confound.** Any Qwen annotator is the generator's family (R5 forbids it); any non-Qwen hosted annotator
     cannot be shown the passages at all. There is no lawful, independent, hosted annotator for this task — the two
     requirements are contradictory by construction, not by preference.
- **WHAT IS STILL LAWFUL AND USEFUL, under §2 of this ruling** (authoring and adversarial audit, none of it corpus text):
  designing the worksheet format, auditing the scorer's logic and its statistics, reviewing the decision rule for lane 3,
  and reviewing the governance text you are reading. A hosted model may help BUILD the instrument. It may not be the
  instrument.
- **THE LOCAL ALTERNATIVE IS ALSO CLOSED TODAY, AND FOR A DIFFERENT REASON.** A local different-family annotator
  (gpt-oss-20b, Seed-OSS) would satisfy R5's family rule, but no model may be loaded while the lane runs (BUG-1181), and
  after the lane it would still be *agreement, not truth*. It is admissible only as a PRE-DRAFT the human adjudicates,
  and only if the blindness that gives the gold set its value is preserved for the rows that matter — which in practice
  means the pre-draft cannot be used on the band-2 rows at all.
- **SO THE REAL ANSWER TO "IT TAKES TOO LONG" IS TO SHRINK THE READ, NOT TO MOVE THE READER.** The instrument is
  incremental: every annotated row is independently usable, so 20 minutes produces a real number with a wide interval,
  and the interval narrows as rows are added. What must never be shrunk is the blindness or the independence, because
  those are the only two properties that make the number mean anything.
