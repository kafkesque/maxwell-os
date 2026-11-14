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
