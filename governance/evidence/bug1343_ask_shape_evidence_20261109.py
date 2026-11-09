"""bug1343_ask_shape_evidence_20261109.py — record BUG-1343 prerequisite 2 and mint D-3400.

TWO WRITES, ONE SITTING, ONE WRITER, because both are consequences of the same measurement:

  1. governance/buglog.md gains a BUG-1343 AMENDMENT carrying the ask-shape matrix, the interval arithmetic and
     the verdict (APPEND-ONLY: the block above it is preserved byte-for-byte), plus the new BUG-1358 for the
     `reasoning_off_prefix` that four modules apply and the S2 extraction path does not.

  2. config/decisions.yaml gains D-3400: the rule this measurement leaves behind, which is that a verifier's
     SENSITIVITY is a property of the QUESTION it was asked, so a denominator borrowed from a stricter ask prices
     nothing - and that a discrimination reading whose interval spans zero is not evidence of discrimination
     however large its point estimate.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/bug1343_ask_shape_evidence_20261109.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import (  # noqa: E402
    OWNED_ANY,
    append_lines,
    canonical_text,
    write_document,
)

WRITER = "governance/evidence/bug1343_ask_shape_evidence_20261109.py"

BLOCK = """
## BUG-1343 (HIGH, OPEN 2026-11-07) — PREREQUISITE 2 MEASURED 2026-11-09: THE 22.4% IS HALF ASK AND HALF FAMILY, AND THE NEGATIVE ARM IS WHAT BINDS — no local family's discrimination is distinguishable from chance

**THE QUESTION THIS ANSWERS.** Prerequisite 2 asked for "a second family with a measured sensitivity above the
generator's" before remedy 2 could be priced again. Before spending anything, the RECEIPT was read against the
REMEDY, and they did not say the same thing: remedy 2's own text has the second family ask ONE BINARY QUESTION
("does this passage hold an extractable object?"), while `governance/evidence/bug1343_null_sample.py#_re_read`
sends the SHIPPED FULL-EXTRACTION prompt and counts a pass only when the reply is a complete schema-valid
`route: FB`. Sensitivity measured under a stricter ask than the remedy names cannot price that remedy (D-3273).
So the probe `governance/evidence/bug1343_ask_shape_probe_20261109.py` put the SAME seeded 50 control clusters
through four families and two asks, 258 local calls, $0.

**THE MATRIX (mechanism = the control arm's pass rate; specificity = the 7 APPLICABLE gold negatives, the 8th
being a convergence negative and excluded BY SOURCE, not by guess).**

    family                        ask        sensitivity [95% CI]     specificity [95% CI]     Youden J [CI]
    gpt-oss-20b-MXFP4-Q8          EXTRACT    22.0%  [12.8, 35.2]        28.6% [ 8.2, 64.1]        -49.4 [-79.0, -0.7]
    gpt-oss-20b-MXFP4-Q8          BINARY     50.0%  [36.6, 63.4]        28.6% [ 8.2, 64.1]        -21.4 [-55.2, 27.5]
    Phi-4-mini-instruct-8bit      BINARY     28.0%  [17.5, 41.7]       100.0% [64.6, 100.0]        28.0 [-17.9, 41.7]
    gemma-4-E4B-it-MLX-4bit       BINARY     16.0%  [ 8.3, 28.5]       100.0% [64.6, 100.0]        16.0 [-27.1, 28.5]
    Qwen3.6-35B-A3B (CEILING)     BINARY     66.0%  [52.2, 77.6]        71.4% [35.9, 91.8]        37.4 [-11.9, 69.4]

**THREE FINDINGS, AND THE THIRD IS THE DECISION.**

1. THE PRICING FIGURE REPRODUCES EXACTLY. 11 of 50 controls today, 11 of 49 on 2026-11-08 — the SAME eleven
   clusters. temp 0.0 plus a seeded draw makes this instrument deterministic, so the 22.4% was never noise.

2. THE ASK IS WORTH 2.3x ON THE SAME FAMILY AND THE SAME CLUSTERS. gpt-oss reads 22.0% under the shipped
   extraction ask and 50.0% under the binary ask. The receipt's 22.4% therefore measured an instrument the
   remedy does not name, and the `implied_false_null_rate_pct: 8.9` it derived (2.0 / 0.224) divides by a
   denominator that belongs to a different question. It is WITHDRAWN as a coefficient — not because it is
   arithmetically wrong, but because the numerator and the denominator came from different instruments
   (D-3273). What survives is the sweep's own YIELD under the shipped ask: 1.9-2.0% of NULLs re-extracted to an
   FB, n=209, which is the number that prices a sweep and never needed a correction to mean something.

3. LOOSENING THE ASK BUYS SENSITIVITY BY SPENDING ALL THE DISCRIMINATION, AND NOTHING ON THIS DISK DISCRIMINATES
   BEYOND CHANCE. gpt-oss's binary ask reaches 50% sensitivity while flagging 5 of 7 gold blanks (J = -21.4,
   interval entirely or almost entirely below zero). The conservative families invert it: Phi-4-mini and gemma
   keep 7 of 7 blanks clean and find only 28.0% and 16.0% of the generator's own hits. The CEILING arm — a 35B
   MoE of the GENERATOR'S OWN family, which can never be the R5 cross-family verifier however well it reads —
   manages 66.0% / 71.4% and J = 37.4 with an interval of [-11.9, 69.4]. NO ARM's interval excludes zero, so
   no arm has shown that it discriminates AT ALL, and the binding constraint is not the family: it is the
   NEGATIVE ARM'S SIZE. Seven items cannot certify a specificity: 0 of 7 false positives is compatible with a
   false-positive rate near 35% (rule of three).

**WHAT THAT DOES TO THE PREREQUISITE.** Prerequisite 2 is UNMET and NOT MEETABLE with the instruments on this
machine. Its next step is a GOLD act, not a model purchase: the negative arm must hold on the order of 30
owner/gold-certified blanks before any family's discrimination can be stated at all, and the repository holds
seven (plus one convergence negative that answers a different question). Until then, remedy 2's price stays
UNMEASURED and the sweep stays unswept — and D-3034 is satisfied in the direction it names: the reason for not
sweeping was a measurement, that measurement has now MOVED (the ask alone moves sensitivity 22.0 -> 50.0), so
the block above may not be inherited as written.

**THE INSTRUMENT IS LANDED, NOT THROWN AWAY.** `bug1343_ask_shape_probe_20261109.py` runs any family on any of
three asks in ~60 s per arm and `--summarise` re-derives every reading with Wilson intervals at ZERO model cost,
so the day a 30-item negative arm exists the whole matrix is one command. Its frozen binary question is
recorded verbatim in each receipt with a sha16, because a rate whose question is not on the page is a rate
nobody can re-derive.

## BUG-1358 (LOW, OPEN 2026-11-09) — FOUR MODULES APPLY THE `reasoning_off_prefix` THE CONFIG DECLARES AND THE S2 EXTRACTION PATH APPLIES NONE OF IT

**SYMPTOM.** `config/pipeline_config.yaml#models.verifier` declares `reasoning_off_prefix: 'Reasoning: low'` and
`reasoning_off_models: [gpt-oss-20b-MXFP4-Q8]`. `pipeline/omlx_call.py` states in a comment that the prefix is
"applied by callers". Four callers do: `stage4_merged_call`, `stage4_5_enrich`, `reclassify_merged_axis` and
`stage2_relabel_extraction_type` (plus `stage4_merge` at its own site). `pipeline/stage2_engine.call_llm` — the
function the S2 extraction, the singleton pass and every S2 probe call — renders the system prompt verbatim and
applies NOTHING. So the same model is asked the same kind of question under two different Harmony settings
depending on which module asks it, and the setting is the one FACTORIES declare is correct.

**WHY LOW AND NOT HIGH.** MEASURED 2026-11-08 and reproduced 2026-11-09: of the 50 control clusters, 38 answered
a well-formed `{"route": "NULL"}` and exactly ONE failed in transport. A prompt truncation or a
reasoning-only reply would have shown up as a parse failure, and it did not — so the missing prefix is not
currently costing extractions. It is a divergence, not a fire: the configuration says one thing, one code path
ignores it, and the next sitting that measures gpt-oss will be measuring a setting the config does not describe.

**THE RULE IT LEAVES.** A knob applied by callers is a knob with as many homes as callers (C12). If the prefix
belongs to the model, it belongs where the model's other settings live — in the one transport — and the four
callers that apply it by hand are the evidence that the transport should own it. Not changed here: moving it
would change four modules' inputs in a sitting that has measured none of their outputs, which is exactly the
unmeasured edit this repository refuses.
"""


def amend_buglog() -> int:
    """Append the amendment to governance/buglog.md, preserving every byte above it."""
    rep = append_lines(Path("governance/buglog.md"), BLOCK.strip("\n").split("\n"), writer=WRITER, journal=True)
    print(f"buglog: rows={rep.rows} added={rep.added} post_sha16={rep.post_sha16}")
    return rep.added


REC = {
    "id": "D-3400",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "MEASUREMENT / VERIFIER / BUG-1343 / PREREQUISITE 2 / R5 / D-3273 / D-3295 / D-3034",
    "title": (
        "A VERIFIER'S SENSITIVITY IS A PROPERTY OF THE QUESTION, NOT OF THE FAMILY — the 22.4% that kept remedy 2 "
        "unswept is 50.0% on the same family and the same clusters once the ask matches the remedy's own text, and "
        "the looser ask spends ALL of the discrimination, so what binds is the negative arm's SIZE"
    ),
    "bugs": ["BUG-1343", "BUG-1358"],
    "does_not_supersede": ["D-3273", "D-3295"],
    "files": [
        "governance/evidence/bug1343_ask_shape_probe_20261109.py",
        "governance/evidence/bug1343_askshape_gptoss_20261109.json",
        "governance/evidence/bug1343_askshape_phi4mini_20261109.json",
        "governance/evidence/bug1343_askshape_gemma4e4b_20261109.json",
        "governance/evidence/bug1343_askshape_ceiling_qwen36_20261109.json",
        "governance/evidence/bug1343_askshape_summary_20261109.json",
        "governance/evidence/bug1343_null_sample.json",
    ],
    "description": (
        "BUG-1343's remedy 2 was priced on 2026-11-08 by re-reading 209 NULL clusters with gpt-oss-20b-MXFP4-Q8 "
        "and reporting a control-arm pass rate of 22.4%, which was then used as a SENSITIVITY denominator "
        "(2.0 / 0.224 = 8.9% 'lower bound'). Prerequisite 2 made a family with a higher measured sensitivity the "
        "gate on re-pricing it. Reading the receipt against the remedy before buying anything showed they were "
        "not the same instrument: the remedy's own text has the second family ask ONE BINARY QUESTION, while "
        "`bug1343_null_sample._re_read` sends the shipped full-extraction prompt and counts a pass only on a "
        "complete schema-valid `route: FB`. Five arms were then measured on the SAME seeded 50 controls: gpt-oss "
        "under the shipped ask (22.0%), gpt-oss under the binary ask (50.0%), Phi-4-mini binary (28.0%), "
        "gemma-4-E4B binary (16.0%) and a Qwen3.6-35B ceiling arm (66.0%), each paired with the seven APPLICABLE "
        "gold negatives as a specificity arm."
    ),
    "decision": (
        "1. A SENSITIVITY DENOMINATOR BELONGS TO ITS QUESTION. A verifier's pass rate is not a property of the "
        "model alone: on the same family and the same clusters it moves 22.0% -> 50.0% when the ask changes from "
        "'extract a complete record' to 'does this passage hold an object'. So a correction that divides an "
        "observed rate by a sensitivity measured under a DIFFERENT ask is not a lower bound on anything - the "
        "numerator and the denominator are readings of two instruments (D-3273). `bug1343_null_sample.json`'s "
        "`implied_false_null_rate_pct: 8.9` is therefore WITHDRAWN as a coefficient and may not be quoted. It is "
        "NOT deleted: the receipt is a record of a real measurement, and the withdrawal lives here, append-only, "
        "the way this repository corrects its own history. \n"
        "2. THE NUMBER THAT PRICES A SWEEP IS ITS OWN YIELD, NOT A CORRECTED RATE. A sweep of the 4,415 NULL rows "
        "under the shipped ask yields 1.9-2.0% FBs (4 of 209 answered, n=209). No coefficient is needed to price "
        "that: the instrument that would run the sweep already measured what it returns. The corrected-rate "
        "apparatus exists to state the generator's TRUE loss, which is a different question with a different "
        "owner, and the two must not be quoted interchangeably. \n"
        "3. A DISCRIMINATION READING IS ITS INTERVAL, NOT ITS POINT. Youden's J = sensitivity + specificity - 1 is "
        "required with BOTH Wilson ends wherever the arms are this small. Measured: gpt-oss extract J = -49.4 "
        "[-79.0, -0.7], gpt-oss binary -21.4 [-55.2, 27.5], Phi-4-mini 28.0 [-17.9, 41.7], gemma 16.0 "
        "[-27.1, 28.5], Qwen3.6-35B ceiling 37.4 [-11.9, 69.4]. NO interval excludes zero, so NO arm has shown "
        "discrimination, and a verdict quoting only 'J = 37.4' would be the D-3295 error in its most flattering "
        "form. \n"
        "4. PREREQUISITE 2 IS UNMET AND ITS BLOCKER IS THE NEGATIVE ARM, NOT THE MODEL PORTFOLIO. Seven gold "
        "blanks cannot certify a specificity: 0 of 7 false positives is compatible with a false-positive rate "
        "near 35% (rule of three). The next act is a GOLD/owner act - expand the certified-blank arm to roughly "
        "30 items - after which the same script's `--summarise` re-derives the whole matrix with ZERO model "
        "calls. Buying a larger model before that would be spending on the wrong constraint. \n"
        "5. THE CEILING ARM IS NAMED AND DISQUALIFIED IN THE SAME BREATH. Qwen3.6-35B-A3B reads best (66.0% / "
        "71.4%) and is the GENERATOR'S OWN FAMILY, so it can never serve as R5's cross-family second opinion; it "
        "is carried ONLY to bound what a much larger local model reaches on this instrument. A ceiling reading "
        "that is not usable as a verifier must still be recorded, because it is the evidence that a bigger "
        "cross-family fetch might not help either. \n"
        "6. REMEDY 2 STAYS UNSWEPT, AND D-3034 IS SATISFIED RATHER THAN CITED. The reason for not sweeping was a "
        "measurement; the measurement has moved; so this record prices nothing and forbids nothing new. What it "
        "changes is the QUEUE: the next step is gold negatives, not a model, and not a 14-hour sweep on a "
        "verifier whose discrimination is indistinguishable from chance. \n"
        "7. THE MODEL KNOB THE CONFIG DECLARES IS APPLIED BY FOUR MODULES AND BY THE S2 PATH NOT AT ALL "
        "(BUG-1358). Not changed here: measured, it currently costs no extractions (38 of 50 controls answered a "
        "well-formed NULL and one failed in transport), and moving it would change four modules' inputs in a "
        "sitting that measured none of their outputs. Recorded so the next measurement of gpt-oss knows which "
        "Harmony setting it actually used."
    ),
    "verification": (
        "MEASURED 2026-11-09, 258 local calls on ONE machine, $0, temp 0.0, through the shipped transport "
        "(`pipeline.stage2_extract.call_llm`) and the shipped renderers (`build_convergent_prompt` / "
        "`build_single_source_prompt` -> evidence_passages), so the ONLY variable between the two gpt-oss arms is "
        "the ask. The control draw is `bug1343_null_sample._draw_controls` IMPORTED, not re-implemented, so it is "
        "the same seeded 50 clusters as the 2026-11-08 receipt - and the extract arm reproduced it exactly: 11 of "
        "50 today against 11 of 49 then, the same eleven clusters. 50 of 50 questions answered in every control "
        "arm, so no rate here is a transport artefact. Specificity uses the 7 APPLICABLE gold negatives; the "
        "eighth is a CONVERGENCE negative whose passages may each hold a good object, so it is excluded BY "
        "SOURCE rather than by a text guess, and its exclusion is carried in the receipt. Intervals are Wilson at "
        "95% (`_wilson`), not the normal approximation, which crosses 0 and 1 at these n. The frozen binary "
        "question is stored verbatim with a sha16 in all four receipts. What is NOT verified: nothing here prices "
        "remedy 2, and nothing here says which family is better at EXTRACTION - the arms measure one question "
        "each (D-3273)."
    ),
    "rationale": (
        "The narrow alternative was to fetch a larger cross-family model and re-run the control arm, which is what "
        "prerequisite 2 reads as at first glance. Two measurements said no. First, the same family moved 2.3x on "
        "the ask alone, so a family comparison conducted on the wrong ask would have ranked families by an "
        "artefact. Second, the ceiling arm - a 35B MoE, sixteen times the parameters of the shipping verifier - "
        "reached only J = 37.4 with an interval spanning zero, so a bigger fetch is not obviously the lever; the "
        "lever is the arm that certifies what a detector must NOT fire on, and that arm is gold, not silicon. "
        "The wider cost of getting this wrong is the shape this repository has already paid for twice: a "
        "coefficient nobody can re-derive becomes a plan, and a plan becomes a 14-hour sweep whose yield nobody "
        "can defend. Withdrawing 8.9% is cheaper than acting on it."
    ),
}


def mint() -> int:
    """Append D-3400 to the registry through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit("FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting")
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity")
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(f"registry: {before} -> {len(doc['decisions'])} {rep.mode} pre={rep.pre_sha16} post={rep.post_sha16}")
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if landed[-1]["id"] != REC["id"]:
        raise SystemExit(f"REFUSED: the registry did not read back with {REC['id']} last")
    return len(landed)


if __name__ == "__main__":
    added = amend_buglog()
    total = mint()
    print(f"done: buglog +{added} line(s); registry {total} decisions, last {REC['id']}")
