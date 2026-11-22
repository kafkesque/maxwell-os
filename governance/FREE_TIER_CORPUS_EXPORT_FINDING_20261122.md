# FINDING — EIGHT CORPUS-DERIVED LABELLING EXPORTS LEFT THE MACHINE UNDER NO DECLARED KIND AND NO RECEIPT (2026-11-22)

> **The question this record answers is not technical.** This sitting sent the gold sample to four free-tier
> providers, eight times, and **not one of those exports is admissible under the rules this tree already
> carries.** The material was *published-book-derived* (the least damaging class) and no confidential artefact
> moved — but the boundary was crossed, the crossing was invisible to every rail, and the reason it was
> invisible is structural: **a rule that is only read by an automated route is not a boundary against a human
> with a browser.** That hole does not close by intent.

- **Bugs:** BUG-1687 (this finding).
- **Decision:** D-3620 (mints the forward rule beside the calibration verdict).
- **Records this does NOT replace and does NOT weaken:** D-3350 (free-tier exception + expiry), D-3396 (the
  boundary decides the allocation), D-3411 (the fast-track agreement), D-3312 (the derived-brief channel),
  D-3403 (the door refuses on jurisdiction). All five remain in force. This record adds the one case they did
  not cover: **a human pasting into a vendor's web UI.**

---

## 1. What left, precisely

| export | rows | carrier | receipt | declared kind |
|---|---:|---|---|---|
| `temp/gemini002.md` (first) | 150 | Gemini free web UI | none | none |
| `temp/claude002.md` | 150 | Claude free web UI | none | none |
| `temp/chatgpt002.md` | 150 | ChatGPT free web UI | none | none |
| `temp/kimi002.md` | 150 | Kimi free web UI | none | none |
| `temp/gemini002.md` (overwrite) | 150 | Gemini free web UI, re-run | none | none |
| `temp/neg_gemini.md` | 60 | Gemini free web UI | none | none |
| `temp/neg_claude.md` | 60 | Claude free web UI | none | none |
| `temp/neg_chatgpt.md` | 60 | ChatGPT free web UI | none | none |
| `temp/neg_kimi.md` | 60 | Kimi free web UI | none | none |

Content per row: `name`, `definition`, `mechanism` — LLM syntheses of published book passages, selected and
composed by this pipeline — plus, on the negative arm, an `evidence_snippet` field carrying **verbatim corpus
text**. Four free tiers are assumed, under this tree's own `sovereignty_rule`, to **retain their inputs and to
may-train on them**.

## 2. Every rule that reads this case, and how each one lands

- **`free_cloud_ladder.sovereignty_rule`** (`config/escalation_policy.yaml`): a free tier "may carry ONLY
  non-proprietary material and forbids repo content outright". The names and definitions are derivative works
  of this tree, not material captured outside it.
- **`free_delegate_gate.brief.kinds`** — the enumeration is **five**: `public_documentation`,
  `market_research`, `technique_comparison`, `generic_second_opinion`, `hand_authored`. **A corpus labelling
  sheet is none of the five.** There is no kind that admits it, so the honest reading is not "it was the wrong
  kind" but **"the enumeration contains no kind for this class, and the class was run anyway."**
- **`free_delegate_gate.require_receipt: true`** — "a brief with no receipt is refused ... without a receipt
  nobody can say afterwards which bytes left." **Eight exports, zero receipts.** The ledger that exists for
  exactly this (`governance/free_delegate_brief.jsonl` / `governance/free_delegate_fanout.jsonl`) has no row
  for any of them.
- **D-3396 §2**, verbatim: *"The work that does NOT qualify is every repo-derived artefact, **including the
  re-anchor goldens** and every bug or task record."* The 150-row gold sheet **is** a re-anchor golden.
- **D-3411 §5**, verbatim: the class whose disclosure costs most is *"the registers, the judgements, **the
  corpus**"*.
- **D-3350 §2(b)/(c)**: no cloud generator may author a governance write, and no cloud-authored diff is
  admitted. Both held — every artifact was authored locally and the cloud output was an *input*, not a record.
  **This limb is clean and should not be inflated into a breach.**

## 3. Why no rail caught it — the structural point

`scripts/check_free_tier_delegate.py` decides ALLOW/REFUSE **per route**, on a context canary, for a child the
harness *spawns*. A human opening a browser and pasting is:

- not a route the script can see;
- not a child, so no scrubbed `HOME` and no request receipt;
- not a call that appears in any fanout ledger;
- and its output returns as a **file in `temp/`**, which is where every legitimate local artifact also lives.

So the boundary this tree has spent many sittings building is enforced **only on the automated path**. The
manual path is not a weaker channel; it is an **unmonitored** one. And it is the path a human naturally reaches
for when the request is "just paste this into Gemini". *The most convenient route around a sovereignty rail is
the one with no rail on it, and it is opened by the person the rail is protecting.*

**This is D-3411 §2's class, one level up:** a rule that exists somewhere nothing reads it. The answer cannot be
a better rail — no script reads a browser tab. The answer is a **declaration** that names the class, plus an
owner warrant that admits or refuses it, so the next sitting does not re-litigate from memory.

## 4. Severity, honestly

**What was NOT lost.** No register, no decision, no bug record, no source code, no key, no `.env`. The material
is derivative of **published books** — the least sensitive class the corpus contains. No vendor gained an
architectural fact about Maxwell OS, because the sheet never names the project.

**What was lost.** Control, and the record of it. Eight disclosures cannot be un-made, and no receipt says which
bytes went. A sovereignty rule whose violations leave no trace is indistinguishable from a sovereignty rule that
is not being followed — which is the state this finding exists to end.

**What this does NOT justify.** It does not justify refusing the free tier for research (D-3396 keeps that lane
open, and it works). It does not justify re-running the labellers "properly" to launder the result — the
measurement in `GOLD_SAMPLE_CALIBRATION_VERDICT_20261122.md` stands on its own bytes. And it does not justify
logging this as a near-miss: the exports happened, and the register's usefulness depends on it saying so.

## 5. The forward rule (minted as D-3620)

1. **The enumeration gains exactly one kind: `corpus_derived_labelling`**, and it is **assertion-only and
   owner-gated** — it may be used only under an owner warrant naming the run, and it is stamped
   `assertion=true` on every receipt so a reader can count how much of the channel rests on a warrant rather
   than a source. Adding the kind is a `config/escalation_policy.yaml` change with its own R5 review; this
   record only declares why it must exist.
2. **A manual export is an export.** Any artifact handed to a third-party model by any route — UI, API, CLI,
   notebook — is declared in the same ledger, with its sha256, or it is not used. The pass criterion is a row
   in the ledger, not a promise in a paragraph.
3. **Corpus rows leave only in the shape the warrant names.** A warrant for "labels on derived names and
   definitions" does not cover verbatim `evidence_passages`; that is a separate, higher class.
4. **The default is LOCAL.** The local engine can label without a disclosure. The free tier's measured value
   here was one usable discriminator out of four (see the calibration verdict) — the weakest possible argument
   for moving corpus text off the machine.

## 6. What only the owner can decide

Whether `corpus_derived_labelling` is **admitted retroactively** for the eight exports already made (the
material is published-book-derived and names no project), or **refused prospectively** with no further corpus
rows leaving by any route. Both are coherent. What is not coherent is continuing without the word, because
then the ninth export happens the same way the first eight did.
