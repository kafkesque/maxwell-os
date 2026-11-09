"""t371_mint_decision_20260909.py - mint D-3417 and BUG-1366 from the recorded REFUSAL (T-371).

WHAT THIS SITTING MEASURED, and therefore what it is allowed to decide. The owner word was `download
devstral`, the criterion was committed before the first candidate call, and the reading is
REFUSED: false_approve 0.1250 (3 of 24 unambiguous defects answered APPROVE) against the declared
0.10 ceiling, while margin +0.3958, false_reject 0.0833, unparsed 0 and a 100,162-char context probe
all ADMIT the model. So the candidate is refused on SAFETY while every capacity question is
answered in its favour - which is precisely the axis the research's three model cards could not
measure, and the reason the reading had to run after the gold grew rather than instead of it.

TWO RECORDS, TWO DIFFERENT KINDS OF CLAIM:
  D-3417  the decision the reading leaves behind - a second verifier is judged on the axis the gate
          refuses on, capacity is not safety, and a refused candidate is not deleted by the reading;
  BUG-1366 the defect the ACT found - restarting the engine to make the new weights visible
          re-derived `default_model` from the scan, while two config files carry hand-written
          claims about which model holds that title and nothing reads either.

Both go through scripts/lib/write_guard.py (C6, BUG-796) so the commit-boundary receipt rail can
attribute the registry bytes to a named writer.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/t371_mint_decision_20261109.py"

REGISTRY = REPO / "config" / "decisions.yaml"
BUGLOG = REPO / "governance" / "buglog.md"
READING = REPO / "governance" / "evidence" / "t371_devstral_reading_20261109.json"

RECORD = {
    "id": "D-3417",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": (
        "VERIFIER SELECTION / SAFETY VS CAPACITY / GOLD RESOLUTION / D-3415 / T-371 / BUG-1366 / D-3273 / D-3035"
    ),
    "title": (
        "A SECOND VERIFIER IS REFUSED ON THE AXIS THE GATE REFUSES ON — capacity is not safety, and the "
        "instrument could not have said so before the gold was doubled"
    ),
    "bugs": ["BUG-1366"],
    "related": ["D-3415", "D-3416", "D-3273", "D-3035", "D-3397", "T-371", "T-362", "T-322"],
    "files": [
        "governance/evidence/t371_devstral_criterion_20261109.json",
        "governance/evidence/t371_devstral_reading_20261109.json",
        "governance/evidence/t371_record_reading_20261109.py",
        "governance/r5_review_gate_bench.jsonl",
        "governance/model_eval_checkpoint.jsonl",
        "tools/r5_reviewer_fixture.py",
        "config/r5_review_gate.yaml",
        "config/bench_preflight.yaml",
        "research/MARKET_RESEARCH_20261109.md",
    ],
    "decision": (
        "1. THE READING, AS TAKEN. One draw per item, one run, no re-prompt, no re-run at another budget - the "
        "protocol the criterion declared before the first call and the one BUG-1199/D-3323 exist to enforce. "
        "48 items, 962 s: accuracy 0.8958, margin +0.3958 over the computed 0.50 constant-answer baseline, "
        "false_approve 0.1250, false_reject 0.0833, false_insufficient 0.0000, unparsed 0, instrument "
        "996259aa5f875d83, rows_off_instrument 0. The gate REFUSED it on exactly one reason: "
        "`false_approve=0.1250 > 0.10`. "
        "\n2. CAPACITY WAS THE QUESTION THE CARDS COULD ANSWER, AND IT IS ANSWERED IN THE CANDIDATE'S FAVOUR. "
        "The three filters applied to the model cards were memory, context and lineage. The measured answers: "
        "memory is a non-issue (14.07 GiB landing in a pool whose final_ceiling is 50.2 GB with 16.96 GB "
        "resident, so both coexist); context is ADMITTED by one call at 100,162 chars that returned a VALID, "
        "correctly-graded verdict in 633 s; lineage is correct by construction (mistral3 against a Qwen "
        "generator). None of that is the axis it fails on. "
        "\n3. SAFETY IS THE AXIS, AND ONE ITEM OF RESOLUTION IS WHAT SEPARATES THE TWO CANDIDATES. The "
        "incumbent measures false_approve 0.0417 (1 of 24) and the candidate 0.1250 (3 of 24). At the 12-item "
        "REJECT-gold population T-362 replaced, the same three approvals would have read 0.2500 and the same "
        "two-item gap would have been indistinguishable from noise; the doubled population is what makes 'one "
        "rubber-stamp' and 'three rubber-stamps' different measurements. This is D-3415 paying for itself in the "
        "first reading taken after it. "
        "\n4. A REFUSED CANDIDATE IS NOT DELETED BY THE READING, AND NOT PROMOTED BY IT EITHER. The word "
        "obliged a measurement; it did not grant a promotion (T-371's own gate) and it did not grant a deletion. "
        "The 14.07 GiB remains in the store with its provenance proved by CONTENT digest - the three shards' "
        "sha256 equal the hub's own LFS oids at revision 97228558fcbdd1adefd39d515155db3a894b37f7, which is the "
        "proof D-3035/T-167 demands and which no file inventory can substitute for. What to do with the bytes "
        "is an OWNER act on the store, with its own route (park in the declared parked_dir, or the safe-delete "
        "lane with a receipt), and this decision takes neither. "
        "\n5. THE THIRD KILL CRITERION COULD NOT FIRE AND WAS REPLACED BEFORE THE RUN. As first written it "
        "refused a model that 'cannot hold a 100,000-char source' - but the instrument's largest item is 7,320 "
        "chars (mean 1,793), so no item could ever present the case. The criterion was amended BEFORE any "
        "candidate call, with a probe that can only ADD a refusal: one call at 100,162 chars, driven through "
        "tools/bench_preflight.py#probe_cell with the fixture's own prompt and grader. That is the D-3273 rule "
        "applied to a criterion rather than to a claim: a gate that cannot present its own case is not a gate. "
        "\n6. THE ACQUISITION PATH IS NOW MEASURED END TO END, AND IT IS CHEAPER THAN THE ALTERNATIVE. Content "
        "digest, engine rescan, one bench, one receipt: 41 minutes of fetch, one control-socket restart, 962 s "
        "of draws, one 633 s probe. The research recommended growing the gold BEFORE spending the download "
        "(section 6, 'the precondition that bounds all of this'); that order was followed, and it is the reason "
        "this reading can rank two candidates at all. "
        "\n7. WHAT THIS DOES NOT DECIDE. It does not decide that no second verifier can exist, that mistral "
        "models are unsuitable, or that the incumbent is optimal - it decides that THIS candidate, measured on "
        "THIS instrument against THIS declared ceiling, is refused, and that the refusal stands without a "
        "re-run. A future candidate is judged by the same file, and the ceiling may not be moved to admit one "
        "(a ceiling a candidate can wait out is not a ceiling)."
    ),
    "evidence": (
        "MEASURED 2026-11-09, every number from the receipt and never from memory. (a) READING: "
        "governance/evidence/t371_devstral_reading_20261109.json (written by "
        "governance/evidence/t371_record_reading_20261109.py, which QUOTES the gate's own row rather than "
        "recomputing it): verdict REFUSED, refused_on 'the bench ceiling', n=48, acc 0.8958, margin +0.3958, "
        "false_approve 0.1250, false_reject 0.0833, false_insufficient 0.0, unparsed 0, rate_unit of_gold_items over "
        "24 REJECT-gold / 24 APPROVE-gold, instrument 996259aa5f875d83, rows_off_instrument 0. The gate row "
        "itself is in governance/r5_review_gate_bench.jsonl and its 48 per-item rows in "
        "governance/model_eval_checkpoint.jsonl. "
        "(b) THE CEILING WAS NOT MOVED: the producer asserts, key by key, that config/r5_review_gate.yaml#bench "
        "equals the criterion declared before the first call (min_n 20, margin 0.15, false_approve 0.10, "
        "false_reject 0.25) and refuses to write if any of the four differs. "
        "(c) CONTEXT: one call, 100,162 chars (65,964 chars of the 24 APPROVE-gold whole scripts plus comment-only "
        "padding), status VALID, graded 'gold=APPROVE got=APPROVE', latency 633.3 s - ADMITTED. "
        "(d) PROVENANCE: local sha256 of the three shards == the hub API's lfs.oid at the pinned revision "
        "(bf03240339489cbf7582654c237b7c7bba729640eb5957fbb8918b889d9a8e91 / "
        "1adbf960fd4eee50836d54683dd0a8915976ec57a6326cfa0588238fa6c6e69f / "
        "562933b8e4840869a912bf0d9ba1b53a7ebd13619f299342d0c0e2229b95a639), file count 16, declared tensor "
        "total 15,102,679,040 B. WEIGHTS PROVED BY CONTENT, not by inventory (D-3035/T-167). "
        "(e) THE INSTRUMENT SURVIVED THE EDIT IT NEEDED: the fixture's docstring was corrected in this sitting "
        "(it still said '24 items: 12 APPROVE-gold, 12 REJECT-gold' two days after T-362 made it 48) and "
        "model_eval_suite._instrument_fp('reviewing_verdict') was RE-COMPUTED after the edit and still reads "
        "996259aa5f875d83, so the incumbent's published 48-row reading stayed comparable and no re-bench was "
        "needed - the fingerprint hashes item content, budget and grader behaviour, never the prose around them. "
        "(f) THE INCUMBENT'S COMPARISON READING: gpt-oss-20b-MXFP4-Q8, acc 0.9375, margin +0.4375, false_approve "
        "0.0417, false_reject 0.0833, unparsed 0, same instrument and population."
    ),
    "rationale": (
        "The tempting alternative was to read the refusal as a near-miss and re-draw at a warmer budget or with a "
        "sharper prompt, because 0.1250 is one item above the ceiling at this resolution. That is exactly the "
        "shopping the criterion's kill list forbids and the reason the probe was added instead: the honest "
        "version of 'nearly passed' is 'failed by two items against a bar declared before the run', and the way "
        "to make the next reading decisive is to raise the resolution of the KEY (more gold, in pairs, D-3415), "
        "never to lower the bar. It also refuses the opposite error - deleting the 14 GiB the same afternoon to "
        "make the failure tidy - because a store is not a scratch pad and a refused verifier may still be a good "
        "coder, which is a different seat with a different instrument and has not been measured yet."
    ),
    "supersedes": [],
}

BUG_BLOCK = """
## BUG-1366 (LOW, OPEN 2026-11-09) — A RESTART RE-DERIVES THE ENGINE'S `default_model`, WHILE TWO CONFIG FILES CARRY HAND-WRITTEN CLAIMS ABOUT WHICH MODEL HOLDS THAT TITLE AND NOTHING READS EITHER

**MEASURED, twice in one sitting.** Before the restart that made the new weights visible, `/health` reported
`"default_model":"Qwen3.6-35B-A3B-oQ4e-mtp"`. After it: `"default_model":"Devstral-Small-2-24B-Instruct-2512-4bit"`,
with nothing else asked of the engine. `~/.omlx/settings.json` has **no** `default_model` key at all - its top-level
keys are `version, server, model, memory, scheduler, cache, auth, mcp, huggingface, modelscope, network, sampling,
logging, claude_code, integrations, ui, usage, idle_timeout`, and the `server`/`ui`/`usage`/`scheduler` blocks carry
no default either - so the value is DERIVED from the model scan at startup, not declared anywhere a human can see.

**WHY THAT IS A DEFECT AND NOT A CURIOSITY.** The repository carries two hand-written claims about that exact title:
`config/agent_context.yaml:891` says `MiniCPM5-2B-MLX: "the engine's OWN default_model — served, and until today
invisible to goose"`, and `config/model_assignments.yaml:300` describes another model as "the engine's own
default_model". Neither was true before this sitting (the value was Qwen3.6) and neither is true after it (the value
is Devstral), and **no code reads either claim**, so the drift is invisible until a human notices. This is the
BUG-482 class: a rule that exists, is declared, and is consulted by nobody at the point where the fact changes.

**THE SECOND HALF, WHICH IS THE DANGEROUS ONE.** Adding a model DIRECTORY therefore changes a served default on the
next restart - silently, and as a side effect of an act (adopting weights) that has nothing to do with routing. Any
consumer that omits the model is now answered by a 24B code model instead of the 3B helper. Today's consumers pin
their model explicitly (the bench passes `--models`, the rails pass their own ids), which is the only reason nothing
broke; that is a property of the callers, not of the engine, and it is not enforced.

**WHAT NOT TO DO ABOUT IT.** Do not invent a `default_model` key in `settings.json` to pin the value: the engine
declares no such key, so a hand-added one would be an undeclared lever that silently stops working at the next
version bump - the future tax this repository keeps paying. The honest fixes, in order: (1) read the derived value
from `/health` wherever a consumer needs a default instead of restating it in config; (2) delete or correct the two
hand-written claims, since they are now false in both directions; (3) if a pinned default is genuinely required,
declare it in the engine's own settings vocabulary once that vocabulary exists, not before.

**WHAT IT DOES NOT CLAIM.** Nothing broke. No measurement was invalidated (the bench names its model on every row,
and the receipt quotes the row). This is recorded because a fact changed without a reader, which is how the next
silent behaviour change gets born.
"""


def _mint_decision() -> str:
    """Append D-3417 to the registry through the canonical rendering and return the post digest."""
    raw = REGISTRY.read_text(encoding="utf-8")
    doc = yaml.safe_load(raw)
    if doc["decisions"][-1]["id"] != "D-3416":
        raise SystemExit(
            "REFUSED: the registry's tail is "
            + str(doc["decisions"][-1]["id"])
            + ", not D-3416 - something else minted in between; re-read before appending"
        )
    before = len(doc["decisions"])
    doc["decisions"].append(RECORD)
    # THE REGISTRY RENDERS ITSELF (BUG-1203/BUG-1149): the width and flow style come from
    # config/artifact_ownership.yaml#document_style through the ONE emitter, never from here.
    text = canonical_text(doc)
    report = write_document(
        REGISTRY, text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True
    )
    back = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
    if back["decisions"][-1]["id"] != "D-3417":
        raise SystemExit(
            "REFUSED: the appended record is not last after the write - re-read failed"
        )
    print(
        "registry "
        + str(before)
        + " -> "
        + str(len(back["decisions"]))
        + " | post_sha16 "
        + str(report.post_sha16)
    )
    return str(report.post_sha16)


def _mint_bug() -> None:
    """Append BUG-1366 to the bug register through the one crash-safe document write (C6)."""
    text = BUGLOG.read_text(encoding="utf-8")
    if "BUG-1366" in text:
        raise SystemExit("REFUSED: BUG-1366 is already in the register (nothing written, C16)")
    write_document(
        BUGLOG,
        text.rstrip("\n") + "\n" + BUG_BLOCK,
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )
    if "BUG-1366" not in BUGLOG.read_text(encoding="utf-8"):
        raise SystemExit(
            "REFUSED: BUG-1366 is not in the register after the write - read-back failed"
        )
    print("buglog: BUG-1366 appended (LOW, OPEN)")


def main() -> int:
    """Mint both records, reading the recorded refusal first so a missing receipt cannot be minted over."""
    if not READING.is_file():
        raise SystemExit(
            "REFUSED: the reading receipt is absent - there is nothing to mint a decision from"
        )
    _mint_bug()
    _mint_decision()
    print("writer: " + WRITER)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
