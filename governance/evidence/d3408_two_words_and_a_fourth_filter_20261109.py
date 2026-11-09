"""d3408_two_words_and_a_fourth_filter_20261109.py — mint D-3408.

ONE WRITE: config/decisions.yaml gains D-3408.

The owner's two words (`keep three`, `hold`), the act that discharged the first one, the conflict with the Output
Deletion Law that had to be resolved by declaration rather than by convenience, and the filter that the Gemma 4
candidate exposed: an MLX BUILD IS NOT AN ENGINE CAPABILITY.

Run: python3 governance/evidence/d3408_two_words_and_a_fourth_filter_20261109.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/d3408_two_words_and_a_fourth_filter_20261109.py"

REC = {
    "id": "D-3408",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "RETENTION EXECUTION / OWNER WORD / OUTPUT DELETION LAW / STATE TRAJECTORY / R5 CANDIDATE FILTERS / T-363 / T-364 / D-3406 / D-3407 / D-3013 / D-3403 / D-2713",
    "title": (
        "TWO WORDS EXECUTED — `keep three` freed 25.14 GiB and kept the HISTORY of the states it retired; `hold` "
        "keeps the verifier seat empty on purpose; and Gemma 4 exposed a fourth filter: an MLX build is not an "
        "engine capability"
    ),
    "bugs": ["BUG-1362", "BUG-1363", "BUG-276"],
    "related": ["D-3406", "D-3407", "D-3013", "D-2713", "D-2714", "D-3403", "D-3405", "R-D410"],
    "files": [
        "governance/evidence/owner_word_t364_keep_three_20261109.py",
        "governance/evidence/retention_plan_t364_20261109T122155Z.json",
        "governance/evidence/retention_outcome_t364_20261109T122155Z.json",
        "governance/evidence/db_preimage_census_20261109.py",
        "config/retention.yaml",
        "research/MARKET_RESEARCH_20261109.md",
    ],
    "decision": (
        "1. THE FIRST WORD, EXECUTED AND MEASURED. T-364 answered `keep three` on 2026-11-09 and the act ran the "
        "same sitting: 156 of the 186 database pre-images removed, 25.14 GiB freed (volume free 103 -> 129 GiB, "
        "capacity 89% -> 86%), 156/156 applied, 0 failures, 0 orphan WAL sidecars, and the live store verified "
        "afterwards (quick_check ok, 7,649 fbs). 30 distinct states remain: the 26 names a register cites (kept "
        "whatever the rule says) plus the newest 3. `db_preimage_census_20261109.json` now reads the POST-act "
        "population (30 pre-images / 30 states / 0 duplicates) and that is honest, but the PRE-act population "
        "lives in the receipt named in clause 2 and nowhere else — a reader who wants the 186/130/30.86 GiB "
        "reading must read `retention_plan_t364_...`.\n"
        "2. THE FUTUREPROOFING WAS TAKEN BEFORE THE BYTES LEFT, AND IT IS A TABLE NOT A HASH. All 102 departing "
        "distinct states were opened read-only (`immutable=1`) and measured for what they SAID: fbs row count and "
        "content_type mix. 102 of 102 readable. The trajectory runs 398 rows (2026-08-16) to 676 (2026-08-16) to "
        "7,649 (2026-10-24), with the mix settling at principle 6,592 / process_template 777 / process_instance "
        "157 / tool_instruction 98 / growth_edge 25. A hash proves identity and says nothing about content, so "
        "without this pass `keep three` would have retired the corpus's growth curve in exchange for 102 digests. "
        "The curve now survives as data: `retention_plan_t364_20261109T122155Z.json`. 11 of the 156 had a "
        "surviving byte-identical twin (the census twin map names it); 145 were the sole copy of their state and "
        "left DELIBERATELY, which is what the word means and is recorded per file rather than averaged away.\n"
        "3. THE CONFLICT WITH THE OUTPUT DELETION LAW, NAMED AND RESOLVED BY DECLARATION. `pipeline/safe_delete.py` "
        "is the sanctioned path for `knowledge pipeline/` and it copies the target into `backup/deletions/` before "
        "deleting. For this class the copy is the opposite of protection: vaulting 25.14 GiB of pre-images whose "
        "twins survive (or whose trajectory is now recorded) would double them on disk and leave the vault as the "
        "new problem — the reclaim would net to zero, which is not a reclaim. D-3013 already ruled the shape for "
        "model weights (not pipeline output, so vaulting is wrong for them); a database pre-image is the same "
        "shape. So the Law's recoverability duty is discharged by PROOF rather than by COPY: a sha256 per object, "
        "a twin map naming the kept file for every duplicate, and a trajectory per state. What is NOT waived is "
        "the gate: the four-axis check is imported from `pipeline.safe_delete` and asked per target, so a new "
        "deletion path cannot lose the model-bytes refusal by forgetting to ask it. The residual obligation is "
        "named in clause 3 and not hidden: this is a SECOND deletion path, declared by a decision with a receipt, "
        "and a reader who disagrees with the proof-over-copy reasoning has the receipt to argue with.\n"
        "4. THE KEEP RULE IS NOW A DECLARATION WITH A READER. BUG-276 ordered 'rotate, do not accumulate' on "
        "2026-09-19 and the rotation was never built; seven weeks later 186 copies stood where the order said "
        "three. `config/retention.yaml#keep.db_snapshot` now carries `keep_newest_distinct_states: 3` and "
        "`keep_cited: true`, counted in DISTINCT STATES and not in files or homes — a rule counted in files would "
        "let 186 files stand for 130 states, which is the defect D-3407 clause 1 measured. Its reader is the "
        "census: move the number and the ladder it prints moves with it (C12), so the policy cannot decay back "
        "into a comment. The word is therefore reusable — the next rotation runs without another decision.\n"
        "5. THE SECOND WORD: `hold`, AND WHY AN EMPTY SEAT IS THE CORRECT ANSWER. The R5 bench reads "
        "false_approve over 12 REJECT-gold items against a 0.10 ceiling, so its resolution is 1/12 = 8.3% and "
        "exactly ONE false approve is tolerated. A new reviewer's marginal value is therefore capped by the "
        "FIXTURE, not by the model: a candidate with a true 8% rate passes, a candidate with a true 20% rate is "
        "indistinguishable from it, and two candidates one item apart cannot be ranked at all. Buying a reviewer "
        "to be measured by an instrument that cannot measure it is how a seat gets filled with a guess. The word "
        "re-opens on T-362's GREEN, and at that moment a NEW row births with its precondition already satisfied "
        "(D-3405 corollary: park a row only when the owner can act).\n"
        "6. THE FOURTH FILTER, FOUND BY TESTING GEMMA 4 AGAINST THE OTHER THREE. Three filters governed the "
        "candidate set: MEMORY (engine final_ceiling 55.16 GB, 18.4 GB held by three residents, so a reviewer "
        "must COEXIST), CONTEXT (max_source_chars 100,000 => ~25-30k tokens, so a 16k model is out), LINEAGE (the "
        "generator is Qwen3-Coder, so an NVIDIA name over `Qwen2ForCausalLM` is not a new family). "
        "`google/gemma-4-26B-A4B-it` passes all three: 15.37 GB in the 4-bit MLX build, 262,144 context, and an "
        "independent family — which is exactly the property that makes a second failure evidential about the "
        "BENCH rather than the MODEL. It still does not take the seat, for two measured reasons and one structural "
        "one: (a) its costly error is false-APPROVE, and 4B ACTIVE parameters is the throughput axis, not the "
        "judgement axis — a 26B-total/4B-active mixture does its per-token compute like a small model; (b) the "
        "difference it would buy is unmeasurable at 8.3% resolution, so choosing it would be choosing an "
        "unmeasurable accuracy claim in exchange for a measurable latency win, and a latency win may be declared "
        "but may not be narrated as accuracy; (c) NEW FILTER — ENGINE ARCHITECTURE SUPPORT. "
        "`Gemma4ForConditionalGeneration` is a conditional-generation (vision) architecture, so an mlx-community "
        "4-bit build EXISTING does not imply the text rail's oMLX server can LOAD it: granite-4.0-h-small was "
        "disqualified for 'no MLX build', which was the right answer to the wrong question — the rule is 'the "
        "serving engine can load this ARCHITECTURE', and for a VLM conversion that is a probe, never an "
        "inference. A candidate therefore carries a fourth declared check: a one-token generation through the "
        "actual server, recorded as a receipt. Verdict: ADMISSIBLE, NOT PRIMARY. If ever used, the exact artifact "
        "is `mlx-community/gemma-4-26b-a4b-it-4bit` (15.37 GB, 3 shards, last modified 2026-07-05); the "
        "`...-it-heretic-4bit` ablation is DISQUALIFIED, because an ablated refusal boundary is not a quantised "
        "copy of the reviewed model but a different model, and a verifier's identity is the thing being tested.\n"
        "7. WHAT THIS RECORD DOES NOT DO. It does not touch the 5.00 GiB of archived classifier states (a separate "
        "word, and the only irreplaceable class), the 4.98 GiB of stale session checkpoints, the 0.20 GiB the "
        "deletion vault keeps under its own rule, or the 1.07 GiB of git-duplex surplus (which still needs the "
        "one `git cat-file` sweep before it is a measurement rather than a probability). It does not claim the "
        "tree is now tidy: it claims the tree can now say how many of a thing there should be, which is the "
        "difference between an undeclared folder and a policy."
    ),
    "evidence": (
        "ACT 2026-11-09, owner word T-364 `keep three`: 186 pre-images / 30.86 GiB / 130 distinct states read "
        "before the act; 156 removed (25.14 GiB), 30 kept (5.72 GiB / 30 states / 26 cited + newest 3), "
        "156/156 applied, 0 failures, 0 orphan sidecars, volume free 103 -> 129 GiB, live store quick_check ok "
        "with 7,649 fbs. Trajectory: 102/102 departing states readable, fbs 398 -> 7,649 across 2026-08-16 -> "
        "2026-10-24, content_type mix recorded per state. Post-act census: 30 pre-images / 30 states / 0 "
        "duplicates / 5.72 GiB, declared depth K=3 printed by the instrument from retention.yaml. SECOND WORD "
        "T-363 `hold`: no download. GEMMA 4 MEASURED from the Hub API 2026-11-09: google/gemma-4-26B-A4B-it "
        "config = Gemma4ForConditionalGeneration, 30 layers, 128 experts, hidden 2,816, moe_intermediate 704, "
        "max_position_embeddings 262,144, sliding_window 1,024, vocab 262,144, vision present, audio absent; "
        "mlx-community/gemma-4-26b-a4b-it-4bit = 15.37 GB across three shards, last modified 2026-07-05. "
        "Incumbent set unchanged: gpt-oss-20b-MXFP4-Q8 reviews; Devstral-Small-2-24B-Instruct-2512-4bit primary "
        "candidate; Seed-OSS-36B-Instruct-4bit independent-family second."
    ),
    "rationale": (
        "The narrow alternative was to delete and report a number. That would have been defensible arithmetic and "
        "a real loss: the population being retired encoded the corpus's entire growth curve, and no instrument had "
        "ever asked what those states SAID — only what they weighed. The rule that survives this sitting is the "
        "one D-3273 already gave: a claim may not exceed its instrument, and the corollary is that the right "
        "instrument must be chosen BEFORE the irreversible step. A listing was enough to price the act; only a "
        "row count per state was enough to make the act survivable. The same shape appeared twice more in one "
        "sitting — an MLX build is not an engine capability, and a bench that resolves one item cannot rank two "
        "models — and in both cases the fix was the same: name the instrument, take its reading, and let the "
        "reading decide."
    ),
}


def mint() -> int:
    """Append D-3408 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit(
            "FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting"
        )
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(
            f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity"
        )
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    print(
        f"registry: {before} -> {len(doc['decisions'])} {rep.mode} pre={rep.pre_sha16} post={rep.post_sha16}"
    )
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if landed[-1]["id"] != REC["id"]:
        raise SystemExit(f"REFUSED: the registry did not read back with {REC['id']} last")
    return len(landed)


if __name__ == "__main__":
    print(f"done: registry {mint()} decisions, last {REC['id']}")
