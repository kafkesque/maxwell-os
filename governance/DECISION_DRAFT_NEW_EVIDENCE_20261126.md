# DRAFT (awaiting a D-number) — WHEN A NEW BOOK BRINGS A NEW ASPECT, A NEW APPROACH, OR A CONTRADICTION TO A PRINCIPLE THE STORE ALREADY HOLDS: UPDATE OR APPEND?

**Written:** 2026-11-26 · **Author:** agent (session), for the owner's word
**Status:** DRAFT. It amends nothing on its own. It names a defect (BUG-1750) that must be fixed BEFORE
S6 is ever run on `corpus-pass-20261124`, and it answers the owner's question set from the code, from
measurement on live artefacts, and from primary literature — in that order.

**Companion:** `governance/DECISION_DRAFT_THREE_TIERS_20261126.md` (the tiers, the singleton tier, the
next-batch story). This file answers the ONE question that draft did not: **what happens to a principle
that already exists when new evidence arrives.**

---

## 0. THE ANSWER IN ONE PARAGRAPH (so the rest can be read as proof)

**Today: neither updated nor appended — the new evidence is DROPPED, and the drop is recorded as a
COUNT, not as an error.** When a new book joins an existing concept's cluster, S1.5 re-clusters, S2
re-extracts the cluster WHOLE (so the new aspect is inside a brand-new body with a brand-new `fb_id`),
and then the S6 concept gate refuses to write that body because the concept already exists under a
different `fb_id`. The refusal is one of three dispositions — `concept_skip`, `concept_hold`,
`concept_supersede_review` — and **none of them writes anything**. The incumbent keeps the OLD body and
the OLD witness set. The new book's corroboration is never added to the incumbent, because the one
module that would add it (`pipeline/evidence_accumulator.py`, D-3117) is called by **no stage**. So the
corpus pass produces a body nobody keeps, and a receipt line nobody reads.

**What the architecture SHOULD do (and what governance already declares it should do):** APPEND the
witness, VERSION the body, RECORD the contradiction, and re-derive the tier at serving. Those are four
separate mechanisms, and the system has declared homes for three of them (`T-120`, `BUG-773`,
`evidence_accumulator.py`) — it is the WIRING that is missing, not the design.

**Does it need a re-engineer? No. Does it need a full corpus re-run? No.** S2 output is immutable, and
every one of the four mechanisms is a deterministic JOIN over rows that already exist. Nothing in
`stage2_*` has to change, so the 19-hour convergent checkpoint stays valid.

**But there is one HARD BLOCKER found today, and it is not academic:** if S6 is run on this run as the
code stands, **1,243 of 4,251 rows (29.2%) would be silently refused** — 406 of them (9.6%) because a
row the serving gate already **QUARANTINED** gets to veto a fresh extraction. See §3.

---

## 1. THE THREE SHAPES OF "A NEW BOOK ARRIVES", IN THE CODE'S OWN TERMS

The owner named three cases. They are not one case, and the pipeline handles them at three different
places. The important part is what each one leaves on disk.

| what the new book brings | what S1.5/S2 do | what the store ends up holding | lost? |
|---|---|---|---|
| **a second witness to a claim already extracted** | the cluster grows from 1 work to 2 → it becomes CONVERGENT → the cluster is re-extracted WHOLE (new input list → new body → new `fb_id`) | **the incumbent** (old body, old witnesses) — the new body is refused by the concept gate | **the new witness is lost.** `is_convergent` on the incumbent does not move. |
| **a genuinely new concept** | a new cluster (or a new singleton) | a new row. Appended. | nothing |
| **a NEW ASPECT of a concept already stored** | if the aspect is strong enough to shift the cluster, same as row 1; if it lands under a different name, it is treated as a **new concept** and appended as a SIBLING row | either the incumbent (aspect lost in a refused body) or a sibling row **with no link to the parent concept** | **either the aspect, or the parentage** |
| **a CONTRADICTION of an already-stored principle** | same as row 1 (if the name survives) or row 2 (if it does not) | if the name survives: the contradiction is classified as `unchanged`/`weakened`/`strengthened` by three EPISTEMIC axes that contain no body text — see §2.2 — and refused. If the name does not survive: two rows that contradict each other, **both able to be PASS and both served** | **the disagreement itself is never recorded anywhere** |

### 1.1 Why a reworded body is even in play

`fb_id = sha256(name | definition)` (D-2949). It is **generation-sensitive**: re-extract the same
cluster and you get a different body, therefore a different `fb_id`. Measured on the identical-input
rerun (D-3621): **body survival 0%**, name survival **72%**. So "the same principle, extracted again"
arrives as a **stranger** to a `fb_id`-keyed writer. That is the whole reason `concept_key` exists
(D-3118 Phase A: sha256 of the sorted, stopword-filtered name tokens — generation-invariant), and the
whole reason the S6 gate was added (BUG-1689: without it, a rerun re-inserts **41.5%** of its own
principles).

### 1.2 The gate, exactly

`pipeline/stage6_concept_gate.py:88 decide()` is called at `pipeline/stage6_commit.py:1590`. It never
writes; it returns a disposition, and the caller `continue`s (skips the insert) for all three.

```
disposition == concept_skip            -> commit_status = CONCEPT_SKIPPED
disposition == concept_hold            -> commit_status = CONCEPT_HELD
else (concept_supersede_review)        -> commit_status = CONCEPT_SUPERSEDE_REVIEW
```

The mapping is `pipeline/edition_merge.py:59 classify_reworded()`:

| the incoming reworded body is… | disposition | owner word / decision |
|---|---|---|
| **weaker** on any axis | `concept_hold` | owner, 2026-11-19: "weakened: always hold" |
| **unchanged** | `concept_skip` | decode noise; the incumbent already says this |
| **stronger**, not weaker | `concept_supersede_review` | D-2933 rule V: a commit may not carry out a supersession |
| **provenance moved** | `concept_supersede_review` | same class, D-3605 |

And `classify()` (`edition_merge.py:147`) decides strength from **three axes only** —
`(label_rank, rating_rank, factual_pass)` — plus a **provenance SET** comparison. **The body text is not
an axis.** So the gate can tell "the rerun graded this claim lower/higher" and it cannot tell "the rerun
knows more about the same claim".

### 2.2 THE HOLE IN THE CLASSIFIER, AND IT IS WIDER THAN IT LOOKS

The commit scope is `verification_scoped` (`config/pipeline_config.yaml:1485`), and the writer's
`provenance_cells` is the intersection of `("source_ids","source_books","domains")` with
`s5_owned_columns`. That list (`:1518`) holds **none of the three**. So at the wired configuration
`provenance_cells == ()`, and `classify()`'s provenance question cannot even be asked (by design —
D-3605: "a witness can only be said to have MOVED in a write that carries the witness").

**Therefore, today, on the path that is actually ON:**

> a re-extraction that adds a book, keeps the same label, keeps the same rating and keeps its factual
> check → `classify` returns **UNCHANGED** → `classify_reworded` returns **`concept_skip`** → the row is
> not written, and the new book's corroboration never reaches the incumbent.

That is not a bug in `classify` — it is an **honest** answer given a writer that cannot carry a witness.
It is a bug in the SYSTEM, because the composition means **new evidence can never change anything at
commit time**, and the only mechanism that could (accumulation) is not called. The refusal is correct;
the missing follow-up is the defect.

---

## 3. THE MEASUREMENT THAT CHANGES THE ANSWER — BUG-1750 (HIGH)

`concept_incumbent()` (`stage6_concept_gate.py:58`) is:

```sql
SELECT * FROM fbs WHERE concept_key = ? AND fb_id != ? ORDER BY rowid LIMIT 1
```

No `pipeline_run_id`. No `status`. No `duplicate_of IS NULL`.

The **OFF** tier beside it (`_vec0_nearest`, `:169`) *does* filter:
`pipeline_run_id = CANONICAL_RUN AND status = PASS AND duplicate_of IS NULL AND (content_type = '' OR content_type = ?)` —
and its own module comment says *"A non-PASS (QUARANTINE) row, a duplicate tombstone, a non-canonical
run's row, or a different content_type must never be named as 'the same concept'."*

**The tier that is ON is less guarded than the tier that was OFF.** Measured on the live store and the
live checkpoint (2026-11-26T10:41Z, snapshot `/tmp/ckpt_snap.jsonl`, 4,251 rows):

| incumbent that `concept_incumbent` names (first by rowid) | rows refused | share |
|---|---|---|
| `corpus-pass-20261112`, PASS, live | 695 | 16.3% |
| `corpus-pass-20261112`, **QUARANTINE**, live | **307** | 7.2% |
| `rechunk-v4-20260929`, PASS, live | 142 | 3.3% |
| `rechunk-v4-20260929`, **QUARANTINE**, live | **99** | 2.3% |
| **total refused before any insert** | **1,243** | **29.2%** |
| of which vetoed by a **QUARANTINED** row | **406** | **9.6%** |
| if the incumbent were scoped like the OFF tier (canonical + PASS + not a duplicate) | 142 | 3.4% |

Store census at the same moment: **11,050 rows** (rechunk-v4 7,649 · corpus-pass-20261112 3,401),
**6,729 PASS / 4,321 QUARANTINE**, **10,910 distinct `concept_key`** — i.e. 1,229 of this run's 4,231
distinct concepts already have a `concept_key` twin somewhere in the table.

**Three consequences, in order of severity.**

1. **A rejected row can veto a fresh extraction, forever.** 406 rows of this run are refused because a
   row the serving gate already threw out says "this concept exists". That is not deduplication; it is a
   tombstone with a vote.
2. **The new run cannot become self-sufficient.** The store deliberately holds *several runs*, and
   `D-3621` explicitly rejects reading those runs as a rerun (six declared inputs differ). If a new run's
   concepts are refused because an OLD run holds them, then a pointer flip to the new run
   (`store_bridge.canonical_run`, still deliberately on `rechunk-v4-20260929`) **drops those concepts
   from serving** — the exact cascade the owner asked me to hunt for.
3. **It is silent.** The refusal appears only as a number in `concept_gate_receipt.json`, which — checked
   — **no module reads** (see BUG-1751). A missing principle and a deduplicated principle are
   indistinguishable to every consumer in the repo.

**Fix design (three parts, none of them in a fingerprinted `stage2_*` file):**

- **(a) never name a non-served row.** `concept_incumbent` takes a `run_id` and filters
  `status = PASS AND duplicate_of IS NULL`, exactly like `_vec0_nearest`. (Removes the 406.)
- **(b) scope the incumbent to the row's own run at the deterministic tier.** BUG-1689's protection is a
  *same-run* rerun protection — measured on `idem_a`/`idem_b`, one run. Scoping keeps it whole and stops
  a different run from vetoing. (Removes the other 837 from the commit path.)
- **(c) cross-run repeats are the ACCUMULATION pass's business, not the commit gate's.** At batch close,
  `pipeline/evidence_accumulator.py` unions `source_ids`, re-derives `source_diversity`/`is_convergent`,
  and field-wise merges the richer body — with `scripts/check_corroboration_bit.py` as the parity rail.
  That is where "the new book's witness" is supposed to land (T-120), and it is a $0 deterministic join.

`stage6_concept_gate.py` **is** in `stage6.fingerprint_files` (not `stage2.fingerprint_files`), and no
S6/S5 checkpoint exists for `corpus-pass-20261124` (`stage5_verify/corpus-pass-20261124/` is empty), so
editing it orphans nothing. It is a DEEP-tier file (`pipeline/*`), so it owes a whole-file R5 draw — and
**R5 needs the engine, which the lane holds until the singleton/single-source legs finish** (BUG-1181).
Therefore: fix (a)+(b) is the **FIRST act after the lane frees the engine**, and **S6 must not run on
this run before it**. It is now a recorded PRE-S6 BLOCKER in `governance/COMMITTED_PLAN.yaml`.

---

## 4. WHAT THE LITERATURE ACTUALLY SAYS (verified, not remembered)

The question "update or append?" is the oldest problem in belief representation. Four mechanisms recur,
and they are **complementary, not alternatives** — the mistake is picking one.

**(1) Never revise in place; expand, and revise only with MINIMAL change and a record.**
AGM belief revision (Alchourrón–Gärdenfors–Makinson; surveyed in arXiv 1405.0795, and the classical
entrenchment treatments cs/0003031, cs/0212053) formalises exactly our case: a new sentence arrives that
may contradict the corpus. The output is not "the old sentence is replaced" — it is a *contraction* and
*expansion* pair, with **minimal** disturbance of the remaining corpus and the *entrenchment* order
deciding what gives way. The transferable rule: **a body is never overwritten; a supersession is a new
object and the ordering that chose it is declared, not improvised.**

**(2) Evidence is a MONOTONE SET attached to a claim, and confidence is DERIVED, not stored as a truth.**
Truth-discovery (arXiv 1902.03889) models the world as a bipartite source–claim graph: a claim's
confidence is a function of *which sources assert it* and *how reliable those sources are*, iterated to a
fixed point. Two things follow that we have not built: our corroboration is counted in **works** (good —
see 2609.30813) but every work weighs the same, and there is **no source-reliability term at all**.

**(3) Correlated evidence must not be mistaken for independent evidence.**
arXiv 2609.30813 (epistemic admission in shared agent memory; the correlated-promotion benchmark) names
our exact fear: repeated claims from agents that learned from each other read as agreement. We are
**structurally ahead** here — `is_convergent` counts distinct **works** (`canonical author|title`,
D2176/D2376), proven exact on 7,640/7,640 rows (D-2993/D-3123) — but only *within one run*, because the
bit is written by S1.5 from that run's segment set. Cross-run corroboration therefore needs the same
"works, not rows" discipline or it decays into the same fallacy.

**(4) Consolidation is a BOUNDARY operation, and contradiction is a first-class object.**
Ontology-evolution work (arXiv 2507.21438, Evo-DKD) and memory-consolidation work (arXiv 0901.4963,
RecMem; and the graph-RAG consolidation lines 2608.01269 / 2503.06474) all put merge/promote/supersede at
a **batch boundary over immutable per-batch artefacts**, with a version trail — not inside the per-item
write. And cross-document coreference work (arXiv 2210.12654, 1005.4298) is blunt about *our* naming
key: surface form is a **floor** on identity, not a definition of it.

**What no paper says:** *"do not admit a claim until it is corroborated."* Every source separates
**admission** (is this a defensible claim from this evidence?) from **promotion** (how much of the library
stands behind it?). Deferring admission is not a conservative choice in the literature; it is an unnamed
one.

---

## 5. IS IT APPLIED ALREADY? — A FOUR-ROW TABLE, NO ADJECTIVES

| mechanism the literature names | our declared home | wired into a stage? | verdict |
|---|---|---|---|
| **append the witness** (monotone evidence set, re-derived corroboration) | `pipeline/evidence_accumulator.py` (D-3117: source-id union, `source_diversity = len`, `is_convergent` re-derived, field-wise richer merge, idempotent/monotonic, **report mode default**) | **NO.** Called by nothing but its own tests and `scripts/check_cross_batch_updates.py` / `check_defect_classes.py`. | **built, unplugged** |
| **version the body** (a richer reading replaces a body without destroying it) | `BUG-773` (append-only revision trail + the `content_basis` writer) + `T-120` (the ABSORPTION path) | **NO.** BUG-773 is OPEN; T-120 is MUST/open, and its gate text says the remaining half is "a richer reading must REPLACE a body without destroying it". | **declared, unbuilt** |
| **record the contradiction** | — | **NO HOME.** `concept_supersede_review` is a **counter + a receipt line**; there is no disagreement object, no queue, no resolver, and no module reads `concept_gate_receipt.json` (BUG-1751). | **absent** |
| **re-derive the tier at serving** (`evidence_tier`: convergent / single-source / singleton) | — | **NO.** `is_convergent` exists but is written once by S1.5 from one run; the "HOLD AT SERVING, NOT AT EXTRACTION" recommendation of the companion draft is not implemented. | **absent** |

Two of the four are **already designed and tested**, one is **declared**, one is **missing**. That is a
much better position than "re-engineer" — and a much worse one than "already applied".

---

## 6. DO WE RE-ENGINEER? DO WE RE-RUN THE CORPUS?

**No re-engineer, no re-run.** Four reasons, in the order they bind:

1. **S2's output is immutable and has no dependency on the store.** The 19-hour convergent checkpoint
   (3,757 rows) plus the live single-source rows are artefacts. Nothing above touches them.
2. **Every mechanism is a JOIN over existing rows**, keyed by `concept_key` — a hash of the name tokens
   (LLM-free, D-343). A join is O(rows) and costs $0 marginal (C1).
3. **The one thing a re-run would buy is already known and already bad:** body survival **0%** (D-3621).
   Re-extracting does not reproduce the incumbent's body, it produces a *different* one. Re-extraction is
   the **least** reproducible step in the system; leaning on it to fix consistency is backwards.
4. **The gate is the only thing that has to change**, and it is a 40-line scope argument in a file that is
   not in `stage2.fingerprint_files`.

**The one thing that IS re-engineered:** nothing structural — the *commit boundary* stops being the place
where identity is decided across runs, and a **batch-close accumulation pass** becomes a declared stage
(it already exists as a module and as a report-mode script). That is a wiring act, not an architecture
change.

---

## 7. HOW IT AFFECTS S4 AND S5

**S4 — unaffected in its own logic, implicated in one silent loss.**
S4 merges each cluster to one FB and classifies it. It also runs a **definition-cosine dedup**
(`stage4_merge.py:855`, threshold `config/pipeline_config.yaml:1098 dedup_cosine_threshold: 0.92`) whose
rule is *"keeps the FB with higher source diversity"* — i.e. **it DROPS the loser and its witnesses**.
It does not union evidence. So inside one batch, a new aspect whose body lands at cos ≥ 0.92 against
another FB is **discarded with its book**. That is BUG-1752 (MED). The correct rule is the same one the
literature names for everything else: **union the witnesses, keep the richer body, and record that a
merge happened.** No model, no re-extraction.

**S5 — structurally cannot see a contradiction, and that is not a defect, it is its scope.**
S5's `stage5_verify.py` runs DeBERTa-v3-large NLI **fail-closed** on each row: *does this row's claim
follow from THIS row's evidence?* That is a **within-row** entailment check. A contradiction is a
**between-row** relation. No amount of S5 tuning will ever surface it, and asking S5 to is how a verifier
starts lying. So:

- S5 **should not** change.
- The contradiction channel belongs **beside** S5 as a separate, cheap, deterministic probe: two PASS rows
  sharing a `concept_key` (or, past the paraphrase tier, a definition cosine above the calibrated cut)
  whose bodies **diverge**, should produce a queryable `disagreement` record — not an NLI score, not a
  silent skip. Cost: zero models. Population: measurable today.

**S6 — affected, and it is where the blocker lives.** See §3. `commit_scope: verification_scoped`
protects the ontology (good) and, as a side effect, makes a witness move unobservable (see §2.2). So the
accumulation pass must be the writer of `source_ids`, and the gate's incumbent must be a **served,
same-run** row.

---

## 8. THE NOOB-PROOF VERSION (the same thing, with no jargon)

Imagine a library where every book's insight is written on a **card**. A card has a title, a body, and a
list at the bottom: *"seen in: book 3, book 17"*.

A new book arrives. Three things can happen.

- **Case 1 — the new book agrees.** The correct outcome is **one card with a longer list**: *"seen in:
  book 3, book 17, book 41."* The body may get richer, but you do **not** keep the old card face-down and
  pretend the new book never arrived.
- **Case 2 — the new book says something the cards never covered.** The correct outcome is **a new card**,
  filed next to the old one with a note that they belong to the same shelf.
- **Case 3 — the new book disagrees.** The correct outcome is **both cards stay, with a red thread
  between them and a note saying "these two disagree; someone decide."** Throwing one away is how a
  library becomes a rumour.

**What our pipeline does today:** the new book is *read*, a new card is *written* (a genuinely good card),
and then the librarian **refuses to file it** because "a card with that title already exists" — and the
old card's list at the bottom is **not extended**. The new card goes in the bin, and the bin has a counter
on it. Case 2 becomes a separate card with no note about the shelf. Case 3 has **no red thread and no
note**; both cards can sit on the shelf side by side, contradicting each other, with nothing on either
saying so.

**Why it happens:** the card's identity for filing purposes is `sha256(title + body)`. Write the same
insight again — even better — and it is a *different* string, so it *looks* like a new card. Somebody
added a second, better key (`sha256(title words only)`) precisely so the librarian could say "this is the
same shelf". She now says it correctly — and then does nothing about it.

**And the bug found today:** before deciding, the librarian looks up "a card with that title" across the
**whole library, including the bin**, and sometimes across **last year's catalogue that we no longer
serve**. So a card that was *rejected* last year, or a card from a catalogue we retired, can say "we
already have this" — and the fresh card is refused. 406 of the 4,251 cards in the current batch are
refused by a card that lives in the **bin**.

---

## 9. THE RECOMMENDATION (senior system / RAG / knowledge-architecture view)

**One sentence:** *append evidence, version bodies, record disagreement, and re-derive tiers at
serving — and never let identity at the commit boundary see a row that serving would not serve.*

Ordered, because the order is the whole argument:

1. **BUG-1750 before S6.** Scope the incumbent to a SERVED row of the row's own run. Until this is done,
   S6 on this run silently loses ~29%, including 9.6% vetoed by quarantine. **PRE-S6 BLOCKER.**
2. **BUG-1751 — give the owner call a door.** `concept_supersede_review` is a number and a receipt file
   nobody reads. A supersession that cannot be reviewed is a silent data loss with good manners. Minimum:
   a resolver script that lists the receipt's rows with incumbent-vs-incoming and an `--apply` that
   writes the supersession as a **new version** (keeping the old one), plus a rail that fails when the
   receipt is non-empty and unaddressed.
3. **Wire accumulation at batch close** (`evidence_accumulator.py` in report mode → apply, with
   `check_corroboration_bit.py` as the parity rail). This is T-120's first half and it is deterministic
   and $0. It is also what makes "wait for convergence" permanently unnecessary.
4. **BUG-1752 — S4 dedup unions instead of dropping.** Keep the richer body, union `source_ids`, stamp
   `merged_from`.
5. **The contradiction channel** (§7) — a `disagreement` record beside S5, no model.
6. **`evidence_tier` as a re-derived serving field** — the companion draft's "HOLD AT SERVING, NOT AT
   EXTRACTION", and the thing that lets the singleton/single-source tail be served *honestly* (labelled)
   instead of *not at all*.
7. **Then, and only then, BUG-773's revision trail** — the append-only version object, which is the last
   piece because it needs the version vocabulary the four above define.

**Why this order and not "build the revision trail first":** 1 and 2 stop live losses on a corpus that is
running **today**; 3 and 4 stop losses that the *next* run would bake in; 5 and 6 are what make the
knowledge base answerable rather than merely large; 7 is the only one that is purely additive. Building
7 first would give a beautiful trail of a corpus that has been quietly losing evidence at three other
places.

---

## 10. WHY "DECLARED SLICE" IS STILL THE RECOMMENDATION FOR THE HUMAN GATE

The gate is: how much of the singleton tier (35,172 eligible segments, est. 60–90 h) do we spend the
engine on **before** the four mechanisms above exist?

**Because the slice is not about the singletons — it is about proving the PROMOTION path works end to
end before paying for the population that will use it most.**

- The singleton tier is **the tier whose whole value depends on promotion** (a singleton principle is
  correct-by-design at `single-source`, and becomes `convergent` only when a later batch brings a second
  work). If promotion does not work, the singleton tier produces a large set of rows that can never rise —
  expensive and permanently second class.
- A **declared slice** (say 2,000 → 3,000 records, ~4–6 h) buys: a measured yield (the honest band is
  **4,000–27,000, unmeasured**), a measured throughput, and — crucially — **a population on which the
  accumulation join and the tier re-derivation can be proved against a real, labelled tail**. That is
  evidence a probe cannot give and a full 90-hour commitment cannot afford to discover late.
- The **all-35,172** option spends 2.5–4 days of the only engine we have, on a path whose promotion
  mechanism is not yet wired, and whose commit gate currently refuses ~29% of what it sees. **Paying full
  price for a path that is not finished is the definition of future tax.**
- **Defer** remains wrong for the reasons already recorded: deferral makes recall a function of library
  redundancy, has no stopping rule, contradicts the store's own composition (**66%** of committed FBs are
  already non-convergent), and — new fact, relevant here — the remaining three content types
  (`process_template`, `process_instance`, `tool_instruction`, `growth_edge`) live **only** on legs 2–3,
  so deferring the tail also defers four of the five content types the ontology declares.

**Slice, then measure, then decide the rest with a receipt — and only after 1–4 above.**

---

## 11. HIDDEN CONFLICTS ON THE PROPOSED PATH (future tax, named now)

1. **The commit gate's cross-run veto (BUG-1750)** — the one already firing. Cascade: pointer flip drops
   concepts; a "missing principle" is indistinguishable from a "deduplicated principle".
2. **`concept_gate_receipt.json` has no reader (BUG-1751).** A receipt nothing reads is a log, and a log
   is not a control. It also flatters the protection story: the gate looks like governance and behaves
   like a bucket.
3. **`provenance_cells == ()` at `verification_scoped`** (§2.2) means "witness moved" is structurally
   unreportable at commit. If accumulation is not wired, the *only* place corroboration can change is a
   full re-run — the most expensive and least reproducible path we own. This is the mechanism that makes
   "wait for convergence" *look* necessary; it is an artefact of the write scope, not of the design.
4. **S4's dedup drops witnesses at cos ≥ 0.92** (BUG-1752). Two mechanisms currently delete evidence
   silently: the commit gate (as a refusal count) and S4 (as a "near-duplicate removed" print). Both are
   the same defect class, and both are the accumulator's job.
5. **Two identity keys with different scopes** (`fb_id` global, `concept_key` run-blind) and a *third*
   scoping rule in the OFF tier. Three answers to "which row is this?" — one gate will eventually name
   the wrong one. The fix in §3 collapses them to one declared scope per surface.
6. **The paraphrase tier is ON** (`config:1583 embedding_recall.enabled: true`, owner-enabled 2026-11-22)
   and it is **review-only**. Its hits are also non-writes, and — like the deterministic tier — its
   reviews land in a receipt nobody reads (same door problem, BUG-1751). Its measured FNR is **10.42%**.
   I had described this tier as default-OFF in earlier turns of this session; the config says otherwise
   and the config wins. Corrected here.
7. **`is_convergent` is run-scoped** while the store is multi-run. Cross-run corroboration is therefore
   invisible by construction (T-120's own diagnosis). Any tier label read by a serving surface is
   "convergent *within the run that produced it*", and nothing in the schema says so.

---

## 12. WHY PROGRESS FEELS SLOW, AND WHAT CAN ACTUALLY BE FAST-TRACKED

**The honest diagnosis** — three causes, in descending order of cost:

1. **The work is one engine wide.** `stage2.max_workers: 1` and label paths at width 1 are *declared*
   rulings (D-3458/D-3459), not accidents: batching gave 1.21× throughput with byte-identity 0/6 and a
   drifting ontology. So ~10.2 s per unit is the *chosen* rate. Nothing about this run is "stuck"; it is
   single-file by design.
2. **Every gate that has fired this session was correct, and each one cost a round trip.** The residency
   preflight refused twice (correctly — a resident model's TTL would have aborted the run mid-flight),
   the commit rail refused a file outside the plan (correctly), R5 refused a `--scope diff` draw that
   would have been unusable (correctly). Governance is not overhead here; it is the thing that has
   prevented four separate corpus-destroying mistakes this week alone.
3. **The real tax is re-discovery, not compute.** This session found a 12-day-old config contradiction
   (BUG-1747), a "finished run" with no terminal state (BUG-1745), a guard that could only launch one of
   three legs (BUG-1745's larger half), and today a 29% silent refusal (BUG-1750). Each one was a *silent*
   failure in a rail that was believed to be working. That is the cost centre — not the 36 hours.

**What can be fast-tracked reliably (and what cannot):**

- **CAN:** everything in §9 items 1–6 is deterministic, model-free, and parallel to the lane **except**
  the two files that owe an R5 draw. Both are one-hour jobs once the engine frees.
- **CAN:** S4/S5/S6 for the *convergent* leg can run on the S5 checkpoint as soon as the lane pause is
  used as a window — but **only after BUG-1750**, or the commit bakes in a 29% loss.
- **CANNOT:** the singleton tier's 60–90 h. That is engine-bound, and the only honest accelerator is
  **not paying for it twice** — which is exactly what the slice buys, and what an unwired promotion path
  would waste.
- **A genuinely free 2× is not available.** The one legal route to `max_workers: 2` is a double swap
  (generator and judge), refused on risk (D-3459). Restating that hope in every plan is a cost of its own.

---

## 13. CONSTRUCTIVE OBSERVATIONS (the unflattering ones)

1. **The system is better at refusing than at keeping.** Three separate layers can delete evidence —
   the commit gate, S4's dedup, and the accumulator that nobody calls — and all three are silent. A
   refusal that is counted but never read is indistinguishable from a bug.
2. **We built the reader and forgot the writer.** `concept_key` was added in Phase A; the reader came in
   Phase B; the *accumulator* that makes the key useful has been sitting tested-and-unplugged since
   D-3117. The pattern to avoid next time: **land the reader, the writer, and the pass that uses them as
   one change, or the middle one becomes folklore.**
3. **`provenance_cells == ()` is a rule doing its job and producing a blind spot.** D-3605's principle
   ("a witness can only be said to have moved in a write that carries the witness") is right, and its
   consequence — corroboration can *never* move at commit — should be stated where a reader meets it,
   not derived by whoever next reads three files.
4. **Two of the four mechanisms are already written.** The distance between "we have no idea how to do
   this" and "done" is one wiring commit plus one scope argument. The distance between "done" and
   "trusted" is the receipt rail (BUG-1751). Do not confuse the two distances.
5. **A small thing with real value:** `concept_key` is computed at **commit**, not at extraction —
   verified: it is empty on 4,251/4,251 S2 checkpoint rows and minted at `stage6_commit.py:1589`. That is
   correct (one home), and it also means the accumulation pass can be run **entirely against the store**
   without touching S2. Worth knowing before anyone proposes an S2 change "to carry the key".

---

## 14. WHAT IS NOT CLAIMED

- Not that a new aspect is *always* lost. If the aspect arrives under a **different name**, it is stored —
  as an unlinked sibling. The loss is the **parentage**, not the row.
- Not that the concept gate is wrong. It closes BUG-1689's measured 41.5% re-insertion. It is
  **mis-scoped**, and its dispositions have **no consumer**.
- Not that 29.2% of *principles* would be lost — 29.2% of the rows in the checkpoint at 10:41Z, on a leg
  that is still running.
- Not that the literature endorses our design. It endorses **four mechanisms**; we have built two,
  declared one, and named none of the fourth.
- Not that S5 is deficient. S5 answers a within-row question correctly and fail-closed. Asking it a
  between-row question would be the defect.

---

## 15. THE OWNER'S WORD NEEDED

1. **A D-number for this draft** — it is cited nowhere until it has one.
2. **Confirm the fix direction in §3** (served-and-same-run incumbent; cross-run repeats handled by
   accumulation, not by the commit gate). This is the one decision that changes what the corpus pass
   *means*, and it must be taken before S6 runs.
3. **The singleton slice** (companion draft §8, option b) — unchanged recommendation, now with a second
   reason: the promotion path must exist before the population that depends on it is paid for.

## 16. THE FIX THAT IS ALREADY OWED, AND WHERE IT LIVES

`BUG-1750` (HIGH, filed today) — `pipeline/stage6_concept_gate.py`, DEEP tier, whole-file R5, **first act
after the lane frees the engine**, and a **PRE-S6 BLOCKER** in `governance/COMMITTED_PLAN.yaml`.
`BUG-1751` (MED) — the supersede-review door. `BUG-1752` (MED) — S4's dedup must union, not drop.
None of the three touches `stage2.fingerprint_files`; none needs a re-extraction; none needs a re-run.

---

## 17. "SHOULDN'T THE FOUR MECHANISMS HAVE BEEN DONE BEFORE S0-S2?" — THE HONEST ORDERING ANSWER

**Yes for two of them, no for two — and the distinction is not a defence, it is a design rule.**

The test is not "is it important?" (all four are). The test is: **does the mechanism change what S2
WRITES, or only what the store DOES with what S2 wrote?**

- **It changes what S2 writes → it IS a prerequisite.** Nothing here changes a body, a prompt, a
  schema, a resume ledger or an evidence gate — and that is exactly why the 19-hour checkpoint is
  still valid. If even one of the four had been hidden inside `stage2_*`, the fingerprint rail would
  have refused to resume the run and the pass would have been wasted. That rail is what makes the
  ordering question answerable at all.
- **It changes what the store does → it is POST-extraction by construction, and doing it first would
  have been speculative.** The accumulator's inputs are the rows. Building it before a run exists
  means tuning a join against a table with nothing in it.

**Where the ordering was genuinely WRONG, and I will not dress it up:**

1. **The commit gate's scope (BUG-1750) should have been right before ANY run was committed.** It is
   not a "future mechanism" — it is a defect in a reader that already exists, and its consequence is
   *silent refusal of 29% of a corpus*. It had not been run yet only because S6 has not run yet.
   **This is the one real ordering error, and it is why it is now a PRE-S6 blocker rather than a
   backlog item.**
2. **The accumulation pass (D-3117) was built, tested, and never called.** Building it was right;
   leaving it unplugged while a corpus pass began was wrong — because it is the only writer that can
   turn "a new book agrees" into evidence. Plugging in a module is a one-line change; discovering
   afterwards that a run's corroboration cannot be added without re-extraction is not.

**Where the ordering was right:**

3. **The contradiction record** needs a *decided policy* before it needs code (what is a
   disagreement — same `concept_key`? same definition cosine? both?). Writing it before the pass
   would have fixed the policy by accident.
4. **The revision trail (BUG-773)** needs the version vocabulary that the other three define. It is
   the one mechanism that is purely additive, and it is last on purpose.

**The generalisable rule (worth a D-number):** *before an expensive pass begins, audit every reader
that will decide its OUTPUT's fate — not only the code that produces it.* The fingerprint rail
protects the producer; nothing protected the consumer, and the consumer is where the 29% was hiding.

## 18. THE DECISION AID ITSELF (2026-11-26)

`governance/visual/atlas.yaml` → `governance/visual/render_excalidraw.py` → four generated
`.excalidraw` files (`pipeline`, `evolution`, `governance`, `map`). The **content** lives in the YAML
and the **geometry** lives in the renderer, so a diagram is updated by editing text and re-rendering —
never re-drawn. `--check` turns "the drawing is out of date" into a check with an exit code.

**Why this belongs in a governance draft and not only in a chat:** an illustration that cannot be
diffed is an opinion. These can be diffed, and the diff names the claim that changed.

---

## 17. "SHOULDN'T THE FOUR MECHANISMS HAVE BEEN DONE BEFORE S0-S2?" — THE HONEST ORDERING ANSWER

**Yes for two of them, no for two — and the distinction is not a defence, it is a design rule.**

The test is not "is it important?" (all four are). The test is: **does the mechanism change what S2
WRITES, or only what the store DOES with what S2 wrote?**

- **It changes what S2 writes → it IS a prerequisite.** Nothing here changes a body, a prompt, a
  schema, a resume ledger or an evidence gate — and that is exactly why the 19-hour checkpoint is
  still valid. If even one of the four had been hidden inside `stage2_*`, the fingerprint rail would
  have refused to resume the run and the pass would have been wasted. That rail is what makes the
  ordering question answerable at all.
- **It changes what the store does → it is POST-extraction by construction, and doing it first would
  have been speculative.** The accumulator's inputs are the rows. Building it before a run exists
  means tuning a join against a table with nothing in it.

**Where the ordering was genuinely WRONG, and I will not dress it up:**

1. **The commit gate's scope (BUG-1750) should have been right before ANY run was committed.** It is
   not a "future mechanism" — it is a defect in a reader that already exists, and its consequence is
   *silent refusal of 29% of a corpus*. It had not been run yet only because S6 has not run yet.
   **This is the one real ordering error, and it is why it is now a PRE-S6 blocker rather than a
   backlog item.**
2. **The accumulation pass (D-3117) was built, tested, and never called.** Building it was right;
   leaving it unplugged while a corpus pass began was wrong — because it is the only writer that can
   turn "a new book agrees" into evidence. Plugging in a module is a one-line change; discovering
   afterwards that a run's corroboration cannot be added without re-extraction is not.

**Where the ordering was right:**

3. **The contradiction record** needs a *decided policy* before it needs code (what is a
   disagreement — same `concept_key`? same definition cosine? both?). Writing it before the pass
   would have fixed the policy by accident.
4. **The revision trail (BUG-773)** needs the version vocabulary that the other three define. It is
   the one mechanism that is purely additive, and it is last on purpose.

**The generalisable rule (worth a D-number):** *before an expensive pass begins, audit every reader
that will decide its OUTPUT's fate — not only the code that produces it.* The fingerprint rail
protects the producer; nothing protected the consumer, and the consumer is where the 29% was hiding.

## 18. THE DECISION AID ITSELF (2026-11-26)

`governance/visual/atlas.yaml` → `governance/visual/render_excalidraw.py` → four generated
`.excalidraw` files (`pipeline`, `evolution`, `governance`, `map`). The **content** lives in the YAML
and the **geometry** lives in the renderer, so a diagram is updated by editing text and re-rendering —
never re-drawn. `--check` turns "the drawing is out of date" into a check with an exit code.

**Why this belongs in a governance draft and not only in a chat:** an illustration that cannot be
diffed is an opinion. These can be diffed, and the diff names the claim that changed.
