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
