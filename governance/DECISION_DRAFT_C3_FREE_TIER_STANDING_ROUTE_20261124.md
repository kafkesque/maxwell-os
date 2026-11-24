# DECISION DRAFT — C3 FREE-TIER STANDING ROUTE (2026-11-24, owner word)

**Status: PROPOSED by the owner's word this turn; needs its own D-number at the next decision mint.**

## Why this file exists rather than an Amendment 6

`governance/DECISION_DRAFT_C3_HOSTED_ANNOTATION_20261114.md` ends with an explicit prohibition: *"A recurring cadence
still requires a NEW standing-route decision with its own D-number, not an amendment."* The owner's word this turn is
exactly that — a recurring permission, not a single pass:

> *"I don't understand manual 2. C3 Amendment 5 authorises, if it's about use free tier api llms for future similar
> usecase I approve, if not clarify."*

Read back to the owner before acting, the question was: *"Amendment 5 authorises THIS run only — any further hosted
call needs a fresh word."* The owner's answer converts that into a **standing route for the class**, with the
boundaries below. Recording it as a new decision keeps D-3636's shape intact (one act, one authority) instead of
stacking a sixth amendment on a file that says amendments are for single acts.

## What is authorised (the class)

| field | value |
|---|---|
| **Seats** | the free-tier rungs DECLARED in `config/escalation_policy.yaml#free_cloud_ladder` — today F0 Groq, F1 NVIDIA NIM, F2 Z.AI GLM (F4 Cerebras is declared but its key is absent). Paid rungs are NOT included. |
| **Material** | review material that is ALREADY bundled for human or model annotation: the T-383 bundle set, and any future bundle-shaped review pack assembled from corpus excerpts under the same rules. **Never** an FB, never a store row, never pipeline output, never the raw corpus tree. |
| **Purpose** | annotation, screening, second-opinion and adjudication-assist on such material. |
| **Generation** | `temperature: 0.0` (R7); one bundle per request where a route is chunk-bound; raw reply stored before parsing; every hosted quote verified against the local corpus before any number derived from it is quoted. |

## What is NOT authorised (and why this is not a hole)

1. **The key does not become truth.** A hosted seat is a SCREEN. The measured fabrication rates on this class of task
   are 5.3 %–13.3 % (Gemini 5.3, ChatGPT 9.1, NVIDIA-550B 10.0, Groq 13.3, Kimi 1.0, Claude 0.0); nothing hosted is
   served, committed or stored as knowledge without a local check and, for the answer key, an owner verdict.
2. **No generation of FBs.** C1 stands: all *production* generation stays local on this hardware.
3. **No standing permission to widen the material.** Sending a new CLASS of material (a different corpus slice, a
   non-bundled export) is a fresh per-use act again — the class boundary is the bundle, not "anything in the corpus".
4. **Every run still leaves a receipt.** Seat, model, bundle ids, token counts, fabrication rate, and the route's
   limits, appended to the same evidence home as `governance/evidence/s2_annotations/README.md`.
5. **The local ensemble stays the preferred second lineage for anything that will be stored** (BUG-1181): free-tier
   routes may train on submitted data, which a paid opt-out seat and a local model do not.

## Why the boundary is drawn at "bundled review material"

MEASURED 2026-11-24: eight corpus-derived labelling exports left this machine under NO declared brief kind and NO
receipt (D-3620/BUG-1687). That defect was not the egress itself — it was that the egress was *unrecorded*. A standing
route with a declared material class and a mandatory receipt is the structural answer to that bug, and it is only
honest if the class is narrow enough to be checkable: a bundle is a file with a manifest, so "was this material in the
class?" is a question a script can answer.

## What the owner still decides, per use

* any material outside the bundle class;
* any seat outside the declared free ladder;
* whether a hosted seat's principles enter the ratified answer key (the `verdict` column, always).

## Provenance

* Owner word: 2026-11-24, verbatim above.
* Related: `DECISION_DRAFT_C3_HOSTED_ANNOTATION_20261114.md` (Amendments 3/4/5), D-3620/BUG-1687 (unrecorded egress),
  BUG-1181 (local ensemble), R7 (temperature 0.0), C1/C3, D-3273 (a claim is only as wide as its instrument).
* Instrument: `scripts/annotate_fanout.py`; evidence: `governance/evidence/s2_annotations/`.
