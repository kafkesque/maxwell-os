# MARKET RESEARCH 2026-11-09 — the premise change: from one rule per defect to one invariant set with a non-vacuity control

Owner ask (2026-11-09): make the codebase more effective, lightweight, simple, reliable, drift/slop-proof,
futureproof and durable — **with changing the underlying premise** — using peer-reviewed literature, techniques,
tools and repos, including `github.com/topics/refactoring` and `github.com/topics/optimizer`.

This document is a SAMPLE, not a census, and it is ranked. Section 3 exists because a research document that
only says "adopt" is a slop channel: the refusals are the load-bearing half (the same rule the two new feed
entries carry).

---

## 0. WHY THE PREMISE AND NOT THE TOOLING

The current method is **inductive**: a failure is found, a record is minted, a rail is added, and the method
repeats. Measured on this tree today:

| quantity | value | where |
|---|---|---|
| decisions | 1,497 | `config/decisions.yaml` |
| bugs | 1,201 (299 open) | `governance/bug_status.json` |
| task rows | 176 (74 open) | `config/task_register.yaml` |
| open rows whose close condition names a RUNNABLE command | 8 of 73 | D-3401, measured |
| corrections issued one sitting after the record they correct | 1 in 2 (D-3397 → D-3395) | `config/decisions.yaml` |

The marginal product of the method is high (each record is real) and its **first derivative is the problem**: the
surface grows faster than the assurance, and the newest failures are not new classes — they are the same class
wearing a different file. Measured instance, this sitting: `tools/model_eval_suite.py` could not run the
preflight it exists to run (BUG-1359), and that is the **third** member of one class in five days —
BUG-1128 ("a measurement's identity depended on the launch shape" — a swallowed `pipeline` import),
BUG-1349 ("the split put a package import above the sys.path bootstrap"), BUG-1359 (ROOT appended inside one
reader). All three imports **RESOLVE**, so C11 — "every import ∈ requirements ∪ stdlib ∪ local" — is green
through all three. The rail asks "does this import resolve?"; the defect is "did it resolve to the right root,
in the right layer?".

**THE PREMISE CHANGE, ONE LINE.** Stop asking *"does this artefact follow rule N?"* and start asking
*"which DECLARED INVARIANT is violated, and can I prove the checker can fail?"* Two moving parts:

1. **Invariants as fitness functions over the artefact graph** (imports, config keys, receipts, object fields)
   rather than as prose decisions read by a human once.
2. **Every checker carries a negative control that proves it is non-vacuous** — the difference between a gate and
   a `print` (the class BUG-1359/limb b, BUG-945's stale-register sync and D-3145's unreachable interpreter
   check all belong to).

What this does **not** change: C1–C28, R5, the mission, the sovereign/local rule. It proposes **no new iron rule
and no new rail that duplicates a face**. Everything below either replaces a hand-maintained list with a
declaration, or is refused.

---

## 1. ADOPT — RANKED BY LEVERAGE ÷ COST

### A1. Fitness functions over the import graph — but encode the invariant the bugs ACTUALLY violated
**Source.** Ford, Parsons, Kua, *Building Evolutionary Architectures* (2nd ed., 2022) — architectural fitness
functions; `import-linter` (Python layered/forbidden contracts); ArchUnit in Java.
**Replaces.** Nothing that exists: no forbidden-import or layering contract is declared anywhere in the tree
(`grep -rln "forbidden_import\|layer_contract"` → empty), and C11 answers a different question — *does this
import resolve?* — so it is green through every member of the class (BUG-1128, BUG-1349, BUG-1359: imports that
resolve against the wrong root or before the bootstrap that makes them importable).
**MEASURED BEFORE PROPOSING (2026-11-09, AST walk over 742 files, zero model calls), because the shape of the
contract decides whether it is worth anything:**

| candidate rule | live violations | verdict |
|---|---|---|
| no first-party import above *any* `sys.path` mutation | 52 | **WRONG RULE** — 47 are function-level mutations, not the bootstrap. An instrument that lies in the strict direction still lies (D-3273). |
| no first-party import above a **module-level** bootstrap | **5** in 4 files | the class that fired three times in five days |
| `pipeline/` may not import a `scripts/` rail (may import `scripts.lib`) | **1** | real, and cheap: `pipeline/delegation_economy.py → scripts.cloud_balance` |
| `scripts/` may not import `tools/`; `tools/` may not import `scripts/` | 0 | already true — worth declaring only because a fact with no declaration can stop being true in silence |

**So the first rule to write is the bootstrap one, not the layer one.** That corrects an earlier draft of this
document, which claimed a layer contract would have stopped tonight's BUG-1359 — it would not: BUG-1359 put `ROOT`
on `sys.path` *inside one function*, which is a placement defect, not a layer defect. The honest statement is that
the layer contract closes one live violation and the bootstrap contract closes a class.
**Smallest experiment (≈1 h).** One config block (both rules + two shrink-only debt ceilings), one ~80-line AST
checker with known-answer controls on synthetic sources, registered in `config/rail_registry.yaml` (D-2665) and
invoked from `just preflight`; **red loop first** (D-3036): the checker must be SEEN to fire on a synthetic module
before it is trusted. Cost: zero model calls. Registered as **T-360**.
**Do not adopt `import-linter` itself.** Eighty lines buy the same contract, and a dependency's contract syntax
would be a second home for a rule the repo can state in config (C12).

### A2. Metamorphic testing for the LLM gates (T-322's order-invariance is a metamorphic relation)
**Source.** Chen, Cheung, Yiu — *Metamorphic Testing* (the oracle problem); the review of challenges and
opportunities (Chen et al., 2018). A metamorphic relation is a necessary property across **transformed** inputs
when the expected output is unknown — exactly the shape of "the verdict must not depend on option order".
**Replaces.** T-322's prose ("the gate every commit passes has no position control") with a named, cheap
instrument: permute the options/hunks of the existing `reviewing_verdict` fixture and require verdict invariance.
**Cost.** 24 extra draws at the fast tier; the ledger already stores per-item verdicts, so the check is arithmetic.
**Note.** This is the literature's answer to the exact question the repo asked in prose, and it generalises: the
same relation form covers "same digest, different path", "same file, reordered functions", "same question,
reordered evidence" — the last of which is the retrieval door's own ordering contract (BUG-1352).

### A3. Selective prediction / risk–coverage instead of a refused floor
**Source.** El-Yaniv & Wiener, *On the Foundations of Noise-free Selective Classification* (JMLR 2010);
Geifman & El-Yaniv, *SelectiveNet* (2019); the classical "reject option" literature.
**Replaces.** BUG-1348's relevance FLOOR, which was measured and refused (`the door cannot say "the corpus has no
answer"`). A single threshold is the wrong object: the honest object is a **risk–coverage curve** — "at coverage
c, the answered set's error rate is e(c)" — and the owner picks the coverage, not the threshold. It also converts
the abstention ceiling (0.10 over 12 gold items, resolution 8.3%) into a curve that does not need to be fitted.
**Cost.** Needs labelled (query, answerable-in-corpus?) pairs. That is *the same object as gate A*, which is why
the recommendation is to build ONE gold set and spend it on both.
**Caution.** This does not make the corpus answer questions it cannot answer; it makes "cannot answer" a published
number instead of a behaviour.

### A4. Judge calibration against the owner, not against a constant baseline
**Source.** Zheng et al., *Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena* (2306.05685) — position, verbosity
and self-enhancement biases; Panickssery et al., *LLM Evaluators Recognize and Favor Their Own Generations*
(2404.13076, NeurIPS 2024) — the **empirical justification for R5**: self-preference is measurable and correlates
with self-recognition; *Judge's Verdict* (2510.09738) — accuracy alone under-describes a judge, agreement statistics
do not.
**Replaces.** Nothing; it **confirms** R5 and supplies the missing statistic. The bench currently reports accuracy
against a 0.50 constant-answer baseline. It should also report **agreement with the owner's own rulings** (Cohen's
κ) on the rows he has signed — the golden reanchor sheet is already owner-signed, so the labels exist.
**Cost.** Arithmetic over an existing ledger; zero model calls.

### A5. Prover–verifier games — as JUSTIFICATION, never as an implementation
**Source.** Kirchner et al., *Prover-Verifier Games improve legibility of LLM outputs* (2407.13692).
**Use.** The theory for why a **weaker** verifier can soundly gate a stronger generator when the prover must be
*checkable* rather than merely correct — which is the structural reason gpt-oss-20b can hold the seat against a
30B generator, and the reason "make the verifier bigger" is not the fix for a verifier that cannot discriminate.
**Refuse the implementation** (a training loop over locally generated proofs) — that is over-engineering at this
scale and needs a corpus of graded proofs the repo does not have.

### A6. Shape discipline from SHACL — the discipline, not the stack
**Source.** W3C SHACL (shapes, closed-world constraints over a graph); the open-world/closed-world distinction
that makes SHACL and OWL answer different questions.
**Replaces.** The hand-maintained "closed menu" + per-schema validators: one **shape per object type** (required
properties, cardinality, datatype, allowed values, and — the closed-world half — *nothing else permitted*). That is
the ontologically accurate classification the owner keeps asking for, expressed as data.
**Recommendation.** Adopt the *shape*, implement it with the pydantic v2 already in `requirements.txt` plus a JSON
Schema emitter, **not** with RDF/OWL. A triple store would be a second representation of objects that already have
one, i.e. a second home (C12) with a query language attached.

### A7. Conformance checking's METRIC PAIR for pipeline health
**Source.** van der Aalst — conformance checking (fitness **and** precision); *Evaluating Conformance Measures in
Process Mining* (1909.02393).
**Replaces.** The pipeline's "did it run" question. The 8 stages already emit per-stage receipts — that is an event
log — so the frame applies without new instrumentation: **fitness** (does the observed run conform to the declared
process?) and **precision** (does the declared process forbid what never happens?). The second number is the one
this repo has never had, and it is what makes a declaration falsifiable.
**Refuse the tooling** (Celonis/pm4py pipelines): the metric pair is the value; the software is not.

---

## 2. THE TWO NEW FEED TOPICS — MEASURED BEFORE ADDED

Sized before being added, per `feed.opml`'s own 2026-11-08 convention, via
`api.github.com/search/repositories?q=topic:<t>&sort=stars`:

| topic | repos | verdict | top three by stars |
|---|---|---|---|
| `refactoring` | 2,729 | **COHERENT** — one universe, one meaning | ast-grep 16,510 · pre-commit 15,688 · repowise 8,092 |
| `optimizer` | 1,415 | **POLYSEMOUS** — needs a scope predicate | pytorch-image-models 37,267 · czkawka 34,994 · optimizerDuck 11,249 |

Both entries point at the **ranked query**, not a snapshot, and carry the measured total in the title, because the
rank is the only thing that makes a sample honest (D-3161). `optimizer` additionally carries a scope predicate
**applied by the reader**: keep a row only if `optimizer` means compiler / query-plan / SQL / ML-objective
optimisation. Without it the topic is a channel for image-model zoos, duplicate-file finders and Windows tweakers —
slop arriving on a schedule.

**What the `refactoring` topic is actually good for here.** Its top entry (`ast-grep`) is the one tool in this
research that fits an existing, measured need: structural (AST) search and rewrite is the safe way to perform the
mechanical parts of a refactor across 135 config files and ~200 modules — dead-code removal, import normalisation,
a rename that must not touch a string — with a reviewable diff instead of a rewrite. `pre-commit` is already the
shape of the rail surface. `repowise` is a code-health scorer of the same family as CodeScene/Tornhill hotspots.

---

## 3. REFUSE — WITH THE MEASURED REASON

| candidate | why refused |
|---|---|
| **CUE** (or Dhall/Jsonnet) wholesale | The right idea (typed config, one home) at the wrong price: 135 config YAMLs and 15 declared homes would have to move at once, and the repo's actual config defect is not "the type is wrong" but "the key has no reader or two homes" (BUG-1315, BUG-1176) — which a census already catches for free. Adopt the *rule* (every key has a declared type and a reader census), not the language. |
| **RDF/OWL/SHACL triple store** | A second representation of objects that already have one, plus a query language, plus a migration: C12 violation with a runtime cost. Adopt A6's shape discipline instead. |
| **GraphRAG / LightRAG / HippoRAG** | A solution to a **scale** problem this repo does not have (8,217 stage-2 rows, 7,649 vectors) and to a **multi-hop** problem the door has not demonstrated. Measured counter-evidence already on file: BUG-1352 — the graph leg that justifies the path surfaced no rows at all. Revisit when the door's own recall shows a multi-hop failure it cannot answer. |
| **Mutation testing** (`mutmut`, `cosmic-ray`) | The control it buys already exists: the bench's 12 REJECT-gold items ARE a mutation arm, and the reviewer kills 11 of 12 (false_approve 0.0833). Adding a mutation score would buy a number with no reader — D-3034 in reverse. |
| **Process-mining tooling** | Keep A7's metric pair, refuse the software. |
| **DORA / metric frameworks / dashboards** | The repo's problem is not missing numbers; it is numbers without a declared unit (BUG-1198), a reader (D-3034) or a resolution (BUG-1194). A dashboard would multiply the third failure mode. |
| **AI code-review SaaS** | C3/C1 (sovereign, $0 marginal). R5's seat is already measured; a vendor judge is an unmeasured replacement with a bill. |
| **"Rewrite the core leaner"** | The measured leanness defects are three: 65 undecidable open rows (D-3401), gates that print instead of failing (BUG-1359 class), and corrections issued one sitting after the record they correct. All three are *declaration* defects. A rewrite would carry every one of them across at 10x the price. |

---

## 4. THE THREE SMALLEST EXPERIMENTS, IN CONSEQUENTIAL ORDER

| # | experiment | cost | red loop that must be written FIRST |
|---|---|---|---|
| E1 | A1/T-360 — the bootstrap-order + layer contract, one config, wired into `just preflight` | ~1 h, 0 calls | add a forbidden import to a copy under `temp/` and require RED before the contract is trusted |
| E2 | A2 — order invariance for the R5 reviewer (T-322) | 24 fast-tier draws | permute the fixture's option order and require the SAME verdicts, or name the flip |
| E3 | A3/A4 — one owner-signed gold set spent twice: risk–coverage for the door, κ for the judge | owner act + arithmetic | publish the curve BEFORE choosing any coverage number |

E1 is first because it is the only one that converts a recurring bug class (3 in 5 days) into a declaration at
zero runtime cost — and because it is measured rather than proposed: 5 boot-order imports and 1 layer violation
is the whole of the debt, so the contract lands shrink-only instead of red. E2 is second because the gate every commit passes has no position control and the instrument to
add one already exists. E3 is third because it needs the owner and because it is the object gate A already owes.

---

## 5. PROVENANCE

Transports: Brave Search API (public queries only, no repository content), `api.github.com` (topic sizing), local
measurement (`governance/r5_review_gate_bench.jsonl`, `config/decisions.yaml`, `governance/buglog.md`). Semantic
Scholar and Crossref returned HTTP 429 at the time of writing, so every claim above that cites a paper cites it by
**arXiv id / venue as returned by the search index**, not by a fetched abstract — a claim that exceeds its
instrument would be the D-3273 class this document is arguing against.

---

## 6. THE SECOND R5 VERIFIER — WHAT IS ACTUALLY WORTH DOWNLOADING (measured model cards, 2026-11-09)

The census (§ above, `governance/evidence/r5_candidate_census_20261109.json`) showed that **no cross-family model on
this disk passes**. So the question is a PURCHASE question, and it has three hard filters before any benchmark
matters. All three are measured from the model cards (`huggingface.co/api/models` + each `config.json`), not from
blog posts:

| filter | value on this host | why it is hard |
|---|---|---|
| **memory** | engine `final_ceiling` 55.16 GB (51.4 GiB), 18.4 GB in use by 3 residents | a reviewer must COEXIST with the generator, not evict it |
| **context** | `max_source_chars: 100000` ⇒ ~25–30k tokens of source plus the question | a 16k model cannot review `pipeline/stage6_commit.py` at all |
| **lineage** | generator is Qwen3-Coder (family `qwen`) | R5 is generator ≠ verifier, family included |

### What the cards say (parameters, licence, context, MLX build on the shelf)

| model | params | licence | context | MLX 4-bit ready | verdict |
|---|---|---|---|---|---|
| **Devstral-Small-2-24B-Instruct-2512** | 23.6 B | Apache-2.0 | **393,216** | yes | **PRIMARY CANDIDATE** |
| **Seed-OSS-36B-Instruct** | 36.2 B | Apache-2.0 | **524,288** | yes | **SECOND CANDIDATE** (independent family, bigger) |
| Mistral-Small-3.2-24B-Instruct-2506 | 24.0 B | Apache-2.0 | 131,072 | yes | third — same family as the primary, so it answers "family or tuning?" |
| gemma-3-27b-it | 27.4 B | gemma (gated) | 128k | yes | fourth — two gemmas are already REFUSED; the burden is on it |
| granite-4.0-h-small | 32.2 B MoE | Apache-2.0 | 131,072 | **no** | refused: no MLX build ⇒ a conversion project before a measurement |
| phi-4 | 14.7 B | MIT | **16,384** | n/a | **DISQUALIFIED BY THE CONTEXT FILTER** — cannot hold a deep-tier source |
| GLM-4.5-Air | 110.5 B | MIT | 131,072 | yes | **DISQUALIFIED BY MEMORY** — ~60 GB at 4-bit against a 51 GiB ceiling |
| Llama-3.3-70B-Instruct | 70.6 B | llama3.3 (gated) | 128k | yes | ~40 GB: fits, leaves nothing, slowest; last resort |
| gpt-oss-120b | 116.8 B | Apache-2.0 | 131,072 | yes | **DISQUALIFIED BY MEMORY** — the "bigger sibling" move is measured unavailable |
| OpenReasoning-Nemotron-32B | 32.8 B | CC-BY-4.0 | — | — | **INADMISSIBLE**: arch is `Qwen2ForCausalLM` — an NVIDIA name on the generator's own family. The lineage rule is not a brand rule. |

### The recommendation

**Download ONE: `mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit`.** Reasons, in the order they bind: it is the
only candidate **purpose-trained on software engineering** at this size; it is a **new family** on this disk (so R5
is satisfied on first principles, not by a lineage argument); **Apache-2.0** removes the licence question entirely;
and an **MLX 4-bit build already exists**, so there is no conversion risk between the decision and the measurement.
Estimated resident cost ~14 GB at 4-bit plus KV — it coexists with the generator inside the measured ceiling.

**If it fails, download `Seed-OSS-36B-Instruct-4bit` next, not a Mistral sibling.** A second failure in an
INDEPENDENT family is evidence about the BENCH; a second failure in the same family is evidence about the family.
Choose the experiment whose failure is informative.

### The precondition that bounds all of this — and it is the real finding

The bench's `false_approve` is measured over **12 REJECT-gold items**, so its resolution is 1/12 = **8.3%** and the
ceiling is 0.10: exactly ONE false approve is tolerated and TWO refuse. Two candidates that differ by one item
cannot be ranked, and a model with a true 8% false-approve rate passes anyway. **A new model's marginal value is
capped by the fixture's resolution, not by the model.** So the correct order is: **grow the REJECT-gold population
toward ~24 before spending the download** — the same gold act as gate A, which is why gate A is the highest-leverage
owner act outstanding.

### Protocol (fixed before the run, so the reading cannot be fitted afterwards)

1. `python3 tools/model_eval_suite.py --models <new> --suites reviewing_verdict` — 24 items, temp 0.0, the declared
   deep-tier budget (4000) and the same instrument sha. Cost: 24 local calls, ~10 min.
2. Pass = margin ≥ 0.15 over the 0.50 baseline AND false_approve ≤ 0.10 on REJECT-gold AND false_reject ≤ 0.25.
3. **Kill criterion, declared first:** if the candidate fails, it is NOT re-prompted and NOT re-run at another
   budget to find a passing configuration — that is the "re-draw until green" door (BUG-1199/BUG-1264/D-3323).
4. Promotion is an **owner act** (BUG-1199); the bench produces the reading and never the seat.

## 7. GEMMA 4 26B-A4B — TESTED AGAINST THE THREE FILTERS, AND THE FOURTH FILTER IT EXPOSED (2026-11-09)

Asked and measured rather than reasoned about: `google/gemma-4-26B-A4B-it` exists, is a **26B-total / 4B-active
mixture of 128 experts** over 30 layers, and `mlx-community/gemma-4-26b-a4b-it-4bit` is **15.37 GB** across three
shards (last modified 2026-07-05). Reading taken from the Hub API and the model's own `config.json`, not from a
leaderboard.

| declared filter | the reading | verdict |
|---|---|---|
| **MEMORY** — must coexist in 55.16 GB with 18.4 GB already held | 15.37 GB in the 4-bit MLX build | **PASSES** (Devstral ~14 GB is comparable) |
| **CONTEXT** — `max_source_chars` 100,000 ⇒ ~25–30k tokens | `max_position_embeddings` **262,144**, sliding window 1,024 | **PASSES** |
| **LINEAGE** — generator is Qwen3-Coder; a verifier must not share its family | Gemma — an independent family | **PASSES**, and this is its strongest property |

**It still does not take the seat**, for two measured reasons and one structural one:

1. **The costly error is false-APPROVE, and 4B ACTIVE is the throughput axis, not the judgement axis.** A
   26B-total/4B-active mixture does its per-token compute like a small model. That is a genuinely good trade for a
   chat surface; for a verifier whose failure mode is waving a rule-violating write through, the axis that matters is
   per-token deliberation, which is what a *dense* 24B (Devstral) buys.
2. **The difference would be unmeasurable anyway.** At 8.3% resolution a latency win can be **declared** but must not
   be **narrated as accuracy** — that is D-3400's rule (`a verifier's sensitivity is a property of the QUESTION`)
   applied one level down, to the choice of instrument rather than to its score.
3. **NEW FILTER — ENGINE ARCHITECTURE SUPPORT.** `Gemma4ForConditionalGeneration` is a *conditional-generation*
   (vision) architecture: vision present, audio absent, image/boa/eoi token ids in the config. So **an mlx-community
   build existing does not imply the text rail's oMLX server can LOAD it** — the 4-bit conversion ships a VLM
   graph. `granite-4.0-h-small` was disqualified for "no MLX build", which was the right answer to the wrong
   question. The rule is: *the serving engine can load this architecture*, and for a VLM conversion that is a
   **probe** (a one-token generation through the actual server, recorded as a receipt), never an inference.
   Compare the sibling failure this repo already paid for: a model that passed every declared filter and then
   returned HTTP 400 on a 152,853-char source.

**Verdict: ADMISSIBLE, NOT PRIMARY.** Keep it as the throughput/coexistence candidate and as the second choice if
the independent-family experiment is ever run at a fixture that can resolve it. Exact artifact if it is ever used:
`mlx-community/gemma-4-26b-a4b-it-4bit`. **`mlx-community/gemma-4-26B-A4B-it-heretic-4bit` is DISQUALIFIED** — an
ablated refusal boundary is not a quantised copy of the reviewed model but a *different* model, and a verifier's
identity is the thing being tested.

Unchanged by this: the incumbent `gpt-oss-20b-MXFP4-Q8`, the primary candidate
`mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit`, the independent-family second
`Seed-OSS-36B-Instruct-4bit`, and the order of operations — **grow the REJECT-gold population (T-362) before
spending a download (T-363, answered `hold` on 2026-11-09)**.
