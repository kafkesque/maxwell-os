# FT-1 — APPROVED WITH ITS GATE, and the two measurements that decision owed (2026-11-24)

> **Owner word 2026-11-24:** *"Ok approve your recommendation for FT-1"* — i.e. the **ordering**, not an immediate
> launch. FT-1 is the production pass (S0.5 → S6) under `corpus-pass-20261124`. Its gate is declared here so the
> approval cannot drift into "run it later" folklore.

## 1. What FT-1 is, sized from the tree (not from memory)

| cell | value | how |
|---|---|---|
| S0 checkpoint | **2,138 rows**, 2,136 `.md` present on disk | `wc -l` + `Path.exists()` over every `output_path` |
| S1 input | **875.0 MB** of markdown ≈ **219 M tokens** | `sum(st_size)` over the 2,136 present artefacts |
| last full pass, S1.5 | **22.5 h** embedding | `governance/CONTEXT_INDEX.md` §0b (dated 2026-11-14) |
| last full pass, S2 | **4,432 clusters @ 18.4 s/record ≈ 22.6 h** | same, `--only-convergent` lane |
| **FT-1 total** | **≈ 45–55 h of engine wall clock**, single-model (BUG-1181) | the two lanes + S4/S5/S6 |

**Buys:** ~24 genuinely new works, 605 newly recorded artefacts, and S6's **first declared input face** (D-3633).
**Does not buy:** any change to what is served — D-3615 keeps `canonical_run: rechunk-v4-20260929` under its dated lag.

## 2. THE GATE (declared, in order)

1. **BUG-1464 limb 1** — `max_cluster_size` enforced after the k-means split (`stage1_5_embed_cluster.py:591`):
   **284 clusters breach the declared 500** (max 1,111) and they hold **51.1 %** of the convergent population, which
   S2 reads **5 segments per cluster**. A pass started today re-derives clusters that must then be discarded.
   It is a **run-id-boundary** change (D-3463), which is exactly what FT-1 is — so it must land *before* FT-1, not after.
2. **BUG-1700** — S0 must ask whether a conversion PRODUCED A BOOK (46 artefacts under 200 prose words, one with
   zero). The cheapest defence against a 50 h pass over empty renditions.
3. **BUG-1701** — the WORK boundary is unfounded by content *and* by title; every merge in S4 inherits that.

## 3. "11.5 MB — measure it": MEASURED, and it was not a size problem

`Robert Anton Wilson - MIT Encyclopedia of the Cognitive Scie.pdf` — 11.5 MiB, born-digital, docling with the
pipeline's own flags (`--no-ocr --no-tables --no-enrich-formula`):

    ELAPSED_SECONDS=318  RC=0   → 6,799,443 bytes of markdown

**318 s against a flat 300 s ceiling = 6 % over.** And the same work had already *succeeded* in one run inside the
same window (checkpoint row `created_at 2026-11-23T23:21:39Z`, `quality_status: passed`) after failing in two others.
**The ceiling sat inside the noise band of the work it refused** — a red that flips run to run, which is worse than
a ceiling that is merely too small.

The config's OWN formula (`floor 300 + 40 s/MiB`, capped at the 1500 s OCR ceiling) allows **760 s** for this work —
2.4× the measured need. The born-digital path was throwing that away with `min(budget, docling_fast_ceiling_s)`, a
flat 300 s derived 2026-10-18 from **one 1.3 MB book**. **Retired, not raised** (BUG-1725, commit `85eda5f3`): a
raised flat number is the same defect with a friendlier value; removing OCR is a constant-factor saving, not a
size-independent one.

**PROOF AFTER THE FIX** — `MAXWELL_RUN_ID=corpus-pass-20261124 python3 pipeline/stage0_convert.py`:

    ✅ Converted: 0 | ⏭️ Skipped: 1542 | ⏸️ Deferred: 616 | ❌ Failed: 0

**The stage's first green pass under a new run id**, with no failure to explain away.

## 4. BUG-1464's accounting, verified rather than quoted

Read of `stage1_5_embed_cluster/corpus-pass-20261112`: **17,905 checkpoint rows = 4,537 convergent + 13,368
single-source**; singletons live in `singletons.jsonl` (**41,889**) — so **59,794 clusters** in total. Cluster sizes
sum to **400,950**, and 400,950 + 41,889 = **442,839** against **442,840** S1 segments: **every segment is accounted
for except one**, and the 284 breaches over 500 are confirmed. **So the cap is the defect — there is no silent
segment loss from the k-means sub-split today.**

**Latent path named, not patched:** `stage1_5_embed_cluster.py` adds a sub-cluster only `if len(member_idxs) >=
min_size`, so a k-means split that produces a small sub-cluster **drops** its members rather than routing them to
`single`. Measured loss in the live run: **0** (the arithmetic above closes to within one segment). It is a latent
silent-loss path in exactly the stage FT-1 would run — the same shape as BUG-920 (a claim with no bytes behind it).

## 5. BUG-1708 — the recommendation (senior, verified, future-proof)

**State, measured tonight:** the pin has moved (`qualification.adopted = 0.8.1/3845 == live`), and the rail that
watches the pin passes. `check_dependency_drift.py --check` still FAILS on **one** dependency:

    DRIFT omlx: recorded '0.8.0rc1' -> live '0.8.1'
      - config/model_roles.yaml   via scripts/check_seat_claim.py   (re-derive: hardware_calibrate --record for every
                                    declared candidate, re-draw every gated role, --write, then check_seat_claim)
      - config/agent_context.yaml via scripts/check_agent_surface.py

**Option A (`--adopt`/`--record 0.8.1`) is REFUSED — it is the D-3547 mute.** Re-baselining asserts that the
dependent artifacts were re-cut *after* the engine changed. They were not: the rail's own re-derive list for
`model_roles` cannot run to a PASS, because **no reviewer holds a PASS under 0.8.1** (gpt-oss FAIL false_approve
0.1667 = 4/24 against a 0.10 bar; gemma-4-E4B FAIL, and under 0.8.0rc1; Qwen3.6-35B-6bit lineage-barred by D-3176;
Phi-4-mini, Devstral, Seed-OSS, Ornith carry **no engine field at all**, BUG-1520). Recording the version would move
the number while the state stays put — one legal act that satisfies a ceiling without paying it.

**Option B (hold the red) is CORRECT TODAY and is not a park.** The red is a *reading*: "two artifacts derived from
this engine have not been re-derived since it moved." That is true, it is dated, and it is cheap — the drift rail is
not in the commit boundary (12/12 rails green tonight), only in the health ladder.

**Option C — THE FIX THAT REMOVES THE CHOICE (recommended, ~1 act).** Turn the baseline from a **version pair** into
**dated receipts**: `--record` should REFUSE unless each named dependent artifact carries a re-derivation receipt
newer than the engine's install time. Then "may I re-baseline?" stops being a judgement and becomes a join — and the
same mechanism as FT-2 MOVE 3's freshness budget, so the system gains **one idea in two homes, not two ideas**.
Until C lands, the ordering is fixed: **re-derive the dependent artifacts, then record; never the reverse** — which
is what the rail's own message already demands.

**The immediate unblock is a decision, not a re-baseline:** choose who reviews under 0.8.1 (T-362 grow the
REJECT-gold population, T-363/T-371 the word on a new download, or accept a PROVISIONAL reviewer with a declared
bound). Measured detail for that choice: gpt-oss is **2 false-approvals away** from passing (4/24 → 2/24 clears the
0.10 bar), which is why T-362 is the cheapest lane and a new download is not obviously better.

## 6. Re-take lines

    python3 scripts/check_dependency_drift.py --check                    # DRIFT omlx 0.8.0rc1 -> 0.8.1
    python3 scripts/check_dependency_drift.py --plan --dependency omlx   # 2 DONE / 3 TODO under 0.8.1
    # ^ CORRECTED 2026-11-24 (D-3635): this line said `hardware_calibrate.py --plan --dependency omlx`, and argparse
    #   refuses both flags on that script (measured: "unrecognized arguments: --plan --dependency omlx"). The plan verb
    #   lives in the drift reader, which is where the runbook is declared — BUG-1726's class, in an evidence file.
    python3 - <<'PY'                                                     # BUG-1464 limbs, re-measured 2026-11-24
    import json; p='knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/checkpoint.jsonl'
    r=[json.loads(l) for l in open(p) if l.strip()]
    print(len(r), sum(1 for x in r if int(x['size'])>500), max(int(x['size']) for x in r), sum(int(x['size']) for x in r))
    PY
    cat "knowledge pipeline/stage1_5_embed_cluster/corpus-pass-20261112/singletons.jsonl" | wc -l   # 41,889
    MAXWELL_RUN_ID=corpus-pass-20261124 python3 pipeline/stage0_convert.py   # green: Failed: 0

## 7. §5's recommendation is now LANDED (2026-11-24) — Option C, as D-3635

This file's §5 recommended C and refused A. The owner approved C ("ok Approve 1708 recommendation") and it is built;
the full reasoning, the measured state and the five audit findings that were fixed before commit live in **D-3635**,
**BUG-1708's FIXED event** and **BUG-1726** — not repeated here.

What changed in one paragraph, so this file stays readable on its own: `--record` now runs one declared `verify:`
probe per consumer artifact and REFUSES (rc 2) that dependency's baseline move unless all exit 0; `--attest "<why>"`
is the one dated, row-carried, `--check`-reported exception; and `--adopt` deliberately no longer calls `record()`,
because adopting the ruler CREATES the drift debt and paying it is a separate act. MEASURED: `--record` is RED today
(omlx: `check_seat_claim.py --check` rc 2 and `agent_context_probe.py` rc 2; pi UNGATED, no agent_loop smoke exists),
and that red is a true reading rather than a deferred one.

Δ on this file's own §2 gate, unchanged in ORDER: BUG-1464 limb 1 -> BUG-1700 -> BUG-1701. Nothing in D-3635 moves
FT-1; it only stops the drift rail from claiming that an unmeasured ruler was measured.

## 4. CORRECTION 2026-11-24 — two of this file's cells are superseded, and §2 item 3 does not block FT-1

**WHY THIS SECTION EXISTS.** The sections above are history and stay as written. Two of their cells have since been
superseded by measurement, and one of them was a GATE DOOR THAT GUARDS AN ACT THIS PASS DOES NOT PERFORM. Leaving
either standing is how a 22.5 h line survived for days.

**(a) §2 item 3 (BUG-1701) does not block FT-1 — VERIFIED, not argued.** BUG-1701's own remedy is a WORK-level merge
rule ("gate every merge on declared facts at WORK level"). MEASURED 2026-11-24:
`grep -rln "build_works|work_id|work_identity" pipeline/stage4*.py pipeline/stage5*.py pipeline/stage6*.py` returns
**no file**. Work identity is produced by `pipeline/build_works.py`, a standalone PROPOSAL table whose output carries
`NOT_APPLIED` as a required field; no pipeline stage reads it, so **FT-1 performs no work-level merge** and inherits
nothing from that boundary. BUG-1701 remains OPEN and remains the gate for the merge ACT itself (which is still
owner-gated and still needs the ≥40 labelled pairs its remedy (d) demands, a set that does not exist yet). The gate
is therefore **BUG-1464 limb 1 -> BUG-1700**, two doors, both closed.

**(b) §1's cost cells are superseded by measurement.** Nothing in §1 was ever measured; it was read from
`CONTEXT_INDEX.md`. Re-measured 2026-11-24 with instruments (`tools/measure_s15_recluster_cost.py`,
`tools/measure_s2_targets.py`, `pipeline/s2_delta.py`):

| cell | §1 said | MEASURED 2026-11-24 |
|---|---|---|
| S1.5 embedding | 22.5 h | **5.2 s** — 442,839/442,839 from the content-addressed store, 0 engine calls (D-3638) |
| S1.5 clustering | not stated | **3.96 min** — 18,190 clusters + 41,889 singletons, widest 500/500 |
| convergent population | 4,432 | **4,823** in the BUG-1464-conformant output (4,537 before it) |
| S2 extraction | 22.6 h | **6.73 h** — 1,316 targets after a content-proven delta against 3,507 already done |
| **FT-1 total** | **45-55 h** | **≈7-8 h of engine wall clock** |

**THE 45-55 h FIGURE MAY NO LONGER BE QUOTED.** Nor may the 4,432.

**(c) One thing this correction does NOT claim.** FT-1 still merges its delta into a corpus that already serves
**226 FBs extracted from the 284 over-cap clusters** — FBs read at 0.45-1.0% coverage, whose clusters the BUG-1464
re-cut dissolves. Merging without retiring them adds 226 near-duplicates of their own replacements (BUG-1730 §4).
That retirement is part of FT-1's delta and routes through the declared withdrawal path.

## §5 THE 226, EXAMINED — the premise is VERIFIED, and the disposition is supersession AFTER the delta, not retirement BEFORE it

Dated 2026-11-24, added after §4(c). §4(c) said the retirement "is part of FT-1's delta". It is — but the ORDER in
that sentence was not earned, so this section measures it. Read-only instruments; no engine, no writes.

### 5.1 The premise the retirement rested on, now measured rather than assumed

The prior recommendation assumed every dissolved over-cap cluster leaves at least one **CONVERGENT** part behind. If
that were false anywhere, the FB of that cluster would be the only record of the cross-book agreement it certifies,
and retiring it would destroy knowledge while recording the act as hygiene.

| question | MEASURED |
|---|---|
| over-cap convergent clusters | **284** |
| clusters that dissolved into parts | **284** |
| clusters with at least one CONVERGENT part | **284** |
| clusters with NO convergent part | **0** |
| segments in those 284 clusters | **183,548** |
| of those, in a convergent part | **183,288** (99.86%) |
| of those, in ANY emitted part | **183,548** (100% — none fell to the singleton floor) |
| convergent replacement parts produced | **568**, widest 476, **0 over the 500 cap** |
| FBs produced from those clusters | 232 |
| FBs COMMITTED AND SERVED | **226** (6 were produced and never committed) |
| served FBs with a CONVERGENT replacement | **226** |
| served FBs with NO replacement | **0** |

**The premise holds for all 226.** §4(c)'s retirement is therefore not destructive.

### 5.2 Three facts that change the ORDER, each measured

1. **NO replacement exists today.** All 568 replacement parts are **DELTA_TARGETS**: not one is reusable, because none
   matches an already-extracted cluster (they are 568 of the delta's 613 brand-new convergent clusters — 93% of that
   bucket exists solely to replace the over-cap ones). Retiring before FT-1's S2 commits therefore opens a window in
   which 226 knowledge records are gone and **nothing replaces them** — 7-8 h at best, permanently if the pass stalls.
2. **The replacement is not deeper evidence.** Parts are 250-476 wide and sampling is flat at 5, so the replacement is
   read at **5/317 = 1.58%** against the old **5/630 = 0.79%**. A factor of two is not the "better-covered sub-cluster"
   §4(c) implies. **The cap was fixed; the coverage was not** — that remains BUG-1464 limb 1 part (2) / T-381.
   Any justification for the retirement must be the pipeline's own unit of extraction, NOT an evidence gain.
3. **`source_segments` is the WHOLE member list, not the sample.** Measured median 630 (min 501) against a
   `cluster_size` median of 630 — identical. So an FB's actual evidence is its 3-5 `evidence_passages_shown`. A
   membership-coverage check therefore CANNOT establish that a specific claim survives the re-cut; only re-extraction
   can. This is why 5.1 verifies the premise at cluster level and 5.2 keeps the decision out of the pre-pass.

### 5.3 The disposition, and the act it needs (BUG-1731)

**RETIRE — by SUPERSESSION, in the same pass that commits the replacement, never as a pre-pass deletion.**
`config/supersede_merge.yaml#supersede` already declares the states; `superseded` ("a later generation of the SAME book
carries this concept") is the right one when the replacement reproduces it, and `stale_source` the right one when it
does not. Both are a STATE, never a deletion, and `stage6_commit.py:833` already refuses to re-write a row out of a
retired state — so the retirement is STICKY once made.

**The blocker is measured, not assumed:** nothing in the tree writes either state (BUG-1731). The vocabulary, the
config home, the live columns, the rail and the refusal all exist; the ACT does not. So the 226 disposition is one
small applier away, and it must be built BEFORE the pass that needs it — not during it.

**Also recorded:** the merge that follows FT-1 must be **delta-scoped, not book-anchored** (BUG-1732), or a run that
skips 3,507 clusters on purpose will report the 2,085+ rows it never re-read as `stale_source` and `conservation()`
will call that arithmetic.

### 5.4 What may NOT be said any more

* "Retire the 226 first, then run FT-1." The order is inverted: the replacement does not exist until FT-1's S2 commits.
* "The re-cut gives the 226 better-covered replacements." It gives 2× the reading rate, still ~1.6%.
* "The 226 have no route, so they must be left alone." There IS a declared route (state, not deletion); it has no
  writer yet (BUG-1731). Those are different statements with different remedies.
