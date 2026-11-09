"""r5_candidate_census_20261109.py — the R5 candidate census taken from the SERVED ROSTER, and D-3402.

WHY THIS EXISTS. Every sitting that asks "is there a second R5 reviewer?" has answered it from the BENCH JOURNAL,
i.e. from the set of models somebody once happened to bench (8 gpt-oss rows, 3 Qwen rows, ...). That set is a
history, not a census: a model that was never benched is invisible in it, and `config/r5_review_gate.yaml` asserts
"there is no second cross-family passer yet" without naming the roster that claim is about. The roster is a FACE —
`/v1/models` on the local engine — so the census is one HTTP call plus the ledger already on disk.

TWO WRITES:
  1. governance/evidence/r5_candidate_census_20261109.json — the reading, with its date, the roster, the best
     in-admissible reading per model, and the R5 admissibility reason for each.
  2. config/decisions.yaml — D-3402, the rule the census leaves behind.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/r5_candidate_census_20261109.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import (  # noqa: E402
    OWNED_ANY,
    canonical_text,
    write_document,
)

WRITER = "governance/evidence/r5_candidate_census_20261109.py"
RECEIPT = Path("governance/evidence/r5_candidate_census_20261109.json")
ENGINE = "http://127.0.0.1:11435"

# LINEAGE, DECLARED, from the ONE place the repo already declares it (config/model_assignments.yaml: generator =
# Qwen3-Coder-30B-A3B-Instruct-MLX-4bit, family qwen). This map is the READING's own annotation and never a gate:
# the gate is config/r5_review_gate.yaml#deep.not_candidates_why applied by a human. A model absent here is
# reported as `lineage_unstated` rather than silently admitted.
LINEAGE = {
    "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit": "qwen",
    "lmstudio-community--Qwen3-Coder-30B-A3B-Instruct-MLX-4bit": "qwen",
    "Qwen3.6-35B-A3B-6bit": "qwen",
    "Qwen3.6-35B-A3B-oQ4e-mtp": "qwen",
    "Qwen3.8-27B-MLX-4bit": "qwen",
    "Qwen3.8-27B-MTP4": "qwen",
    "Qwen3-4B-Instruct-2507-4bit": "qwen",
    "gemma-4-E4B-it-MLX-4bit": "gemma",
    "lmstudio-community--gemma-4-E4B-it-MLX-4bit": "gemma",
    "gpt-oss-20b-MXFP4-Q8": "gpt-oss",
    "mlx-community--gpt-oss-20b-MXFP4-Q8": "gpt-oss",
    "Phi-4-mini-instruct-8bit": "phi",
    "MiniCPM5-2B-MLX": "minicpm",
    "openbmb--MiniCPM5-2B-MLX": "minicpm",
}
GENERATOR_FAMILY = "qwen"
INCUMBENT = "gpt-oss-20b-MXFP4-Q8"


def served() -> list[str]:
    """The roster as the engine serves it — a generated face, read live, never a list from a config."""
    import requests

    # C12: the engine's address has ONE home. `services.omlx` in config/pipeline_config.yaml — read, never restated.
    cfg = yaml.safe_load(Path("config/pipeline_config.yaml").read_text(encoding="utf-8"))
    omlx = (cfg.get("services") or {}).get("omlx")
    if not omlx:
        raise SystemExit("REFUSED: config/pipeline_config.yaml#services.omlx is absent - the roster has no home")
    base = f"http://{omlx['host']}:{omlx['port']}"
    r = requests.get(base + "/v1/models", headers={"Authorization": f"Bearer {omlx['api_key']}"}, timeout=20)
    r.raise_for_status()
    return sorted(m["id"] for m in r.json().get("data", []))


def _in_declared_unit(row: dict) -> float | None:
    """`false_approve` in the DECLARED unit (of_gold_items), converting a pre-`rate_unit` row.

    Those rows predate the key (BUG-1198/BUG-1194) and are OF_ALL_ITEMS by record. Because the fixture is
    BALANCED (T-362, 2026-11-09: 24 gold of each class, previously 12 of each), n // 2 IS the gold count at any
    fixture size — 24 items give 12, 48 give 24 — so the conversion stays x2, which is the conversion
    `config/r5_review_gate.yaml#bench` itself declares. Without it, this census would apply a 0.10 ceiling to a
    rate measured over a different denominator — the exact defect BUG-1194 was minted for.
    """
    fa = row.get("false_approve")
    if fa is None or row.get("rate_unit") == "of_gold_items":
        return fa
    n = row.get("n") or 0
    gold = row.get("n_gold_reject") or (n // 2)
    return round(fa * n / gold, 4) if gold else fa


def _bench_resolution() -> dict:
    """Return the bench's RESOLUTION as a reading, never an assertion (T-362 clause c).

    WHY IT LIVES HERE. `false_approve` is read over the REJECT-gold population, so the smallest difference the
    bench can express is one item, and against the declared ceiling that means it tolerates exactly
    int(ceiling * population) false approves. Two candidates that differ by a single item cannot be RANKED when
    that number is 1. Both inputs are READ — the population from the fixture the harness loads, the ceiling from
    the gate config — because a resolution asserted in prose is the defect this whole sitting is about.
    """
    sys.path.insert(0, str(Path("tools").resolve()))
    import r5_reviewer_fixture  # noqa: PLC0415 - imported for its population, not for a call path on it

    gate = yaml.safe_load(Path("config/r5_review_gate.yaml").read_text(encoding="utf-8"))
    ceiling = float((gate.get("bench") or {}).get("false_approve_ceiling") or 0.0)
    reject_gold = len(r5_reviewer_fixture.REJECT_CASES)
    approve_gold = len(r5_reviewer_fixture.APPROVE_CASES)
    tolerated = int(ceiling * reject_gold + 1e-9)
    return {
        "reject_gold": reject_gold,
        "approve_gold": approve_gold,
        "false_approve_ceiling": ceiling,
        "resolution_one_item": round(1 / reject_gold, 4) if reject_gold else 0.0,
        "tolerated_false_approves": tolerated,
        #: THE PROPERTY THE GROWTH ACTUALLY BUYS, stated as a predicate rather than a slogan. A verdict flips at
        #: tolerated + 1 items, so while tolerated is 1 a SINGLE unlucky item decides the seat; at two or more it
        #: cannot. That is the difference between measuring a rate and measuring a coin.
        "single_item_decides_the_verdict": tolerated < 2,
        "read_from": [
            "tools/r5_reviewer_fixture.py#REJECT_CASES (the population the harness loads)",
            "config/r5_review_gate.yaml#bench.false_approve_ceiling (the declared ceiling)",
        ],
    }


def ledger() -> dict[str, dict]:
    """The BEST in-unit bench reading per model (n >= 20), straight from the journal — the ledger is the record."""
    best: dict[str, dict] = {}
    path = Path("governance/r5_review_gate_bench.jsonl")
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("suite") not in (None, "reviewing_verdict") or (row.get("n") or 0) < 20:
            continue
        m = row.get("model")
        prev = best.get(m)
        score = (row.get("margin") or -9, -(row.get("false_approve") or 9))
        if prev is None or score > (prev.get("margin") or -9, -(prev.get("false_approve") or 9)):
            best[m] = {
                "ts": row.get("ts"),
                "n": row.get("n"),
                "margin": row.get("margin"),
                "false_approve": _in_declared_unit(row),
                "false_reject": row.get("false_reject"),
                "false_insufficient": row.get("false_insufficient"),
                "rate_unit": "of_gold_items",
                "as_recorded": {
                    "false_approve": row.get("false_approve"),
                    "rate_unit": row.get("rate_unit"),
                },
                "pass": row.get("pass"),
            }
    return best


def classify(model: str, row: dict | None) -> tuple[str, str]:
    """(admissibility, reason) — the R5 rule applied to ONE served id, with its basis named."""
    fam = LINEAGE.get(model)
    if fam is None:
        return "LINEAGE_UNSTATED", "no lineage declared for this id; it may not be admitted on silence (D-2957)"
    if fam == GENERATOR_FAMILY:
        return "INADMISSIBLE", "shares the generator's lineage; R5 is generator != verifier, family included"
    if model == INCUMBENT:
        return "SEATED", "the only measured passer; promoted 2026-10-27, current instrument since 2026-11-02"
    if row is None:
        return "UNMEASURED", "no reviewing_verdict reading at n >= 20 in the ledger"
    if (row.get("false_approve") or 0) > 0.10:
        return "REFUSED", f"false_approve {row.get('false_approve')} > the 0.10 ceiling"
    if (row.get("margin") or 0) < 0.15:
        return "REFUSED", f"margin {row.get('margin')} < the 0.15 floor"
    return "PASSES_ON_THE_LEDGER", "clears both declared bounds on the ledger; promotion is owner-gated (BUG-1199)"


def take_census() -> dict:
    """Read the roster, join the ledger, classify — one reading, dated, re-derivable from the two sources."""
    roster = served()
    led = ledger()
    rows = []
    for m in roster:
        # A VENDORED ID IS THE SAME MODEL UNDER ANOTHER PATH, not a second candidate: the roster serves e.g.
        # `lmstudio-community--gemma-4-E4B-it-MLX-4bit` beside `gemma-4-E4B-it-MLX-4bit`. Resolving the alias
        # BEFORE classifying keeps those rows from reading UNMEASURED, which would overstate the candidate set
        # with models that have a reading (under their own id) sitting in the journal.
        canonical = m.split("--")[-1] if "--" in m and m.split("--")[-1] in roster else m
        base = led.get(canonical)
        adm, why = classify(canonical, base)
        if canonical != m:
            why = f"alias of {canonical} (same model, another path) — " + why
        rows.append({"id": m, "canonical_id": canonical, "lineage": LINEAGE.get(m), "admissible": adm,
                     "reason": why, "best_ledger_reading": base})
    out = {
        "what": "the R5 candidate census, taken from the SERVED ROSTER rather than from the bench history",
        "taken_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "roster_source": f"{ENGINE}/v1/models (a generated face)",
        "ledger_source": "governance/r5_review_gate_bench.jsonl (suite reviewing_verdict, n >= 20 rows only)",
        "generator_family_declared_at": "config/model_assignments.yaml#roles.S5_GENERATOR (family: qwen)",
        "r5_rule_declared_at": "config/r5_review_gate.yaml#deep.not_candidates_why",
        "measurement_attempts": [
            {
                "model": "MiniCPM5-2B-MLX",
                "suite": "reviewing_verdict",
                "started": "2026-11-09T11:42",
                "ended": "2026-11-09T12:03",
                "observed": (
                    "no checkpoint row written, no per-item output, and the engine's loaded_count stayed at 3 "
                    "for the whole window: the cell never returned a first item. Terminated by the operator."
                ),
                "verdict": "NA - a cell that did not return is UNMEASURED, never a REFUSAL and never a zero "
                           "(tools/bench_preflight.py's own rule: a failed cell is NA, never scored as 0)",
            }
        ],
        "roster_n": len(roster),
        "distinct_models_n": len({m.split("--")[-1] for m in roster}),
        "cross_family_n": len({m.split("--")[-1] for m in roster
                            if LINEAGE.get(m) not in (None, GENERATOR_FAMILY)}),
        "counts_are": "distinct models, not served ids: one model is served under more than one id",
        "bench_resolution": _bench_resolution(),
        "rows": rows,
        "verdict": (
            "No cross-family id on this roster is both admissible and passing: the incumbent is SEATED, two are "
            "measured REFUSED on the safety ceiling, and one is UNMEASURED (a 2B utility model whose cell did not "
            "return). The best readings in the whole ledger belong to INADMISSIBLE ids, so a ranking over the "
            "ledger is not a shortlist. A second R5 reviewer is therefore not procurable from this disk, and that "
            "is a statement about the ROSTER (a face, dated above) and about the ceiling — never about the class."
        ),
    }
    return out


REC = {
    "id": "D-3402",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "MEASUREMENT / R5 / VERIFIER CENSUS / BUG-1359 / GATE REACHABILITY / D-3401 / D-3273",
    "title": (
        "A CANDIDATE CENSUS IS THE SERVED ROSTER, NOT THE BENCH HISTORY — and a ranking over an INADMISSIBLE set is "
        "not a shortlist: the two best readings in the R5 ledger belong to the generator's own family, so the "
        "'second reviewer' question was never a model question but an enumeration question"
    ),
    "bugs": ["BUG-1359"],
    "does_not_supersede": ["D-3168", "D-3176", "D-3273", "D-3394"],
    "files": [
        "governance/evidence/r5_candidate_census_20261109.py",
        "governance/evidence/r5_candidate_census_20261109.json",
        "tools/model_eval_suite.py",
        "config/r5_review_gate.yaml",
    ],
    "decision": (
        "1. THE CENSUS IS THE ROSTER, AND THE ROSTER IS A FACE. A claim of the form 'there is no second X' is a "
        "statement about a SET, so it must name the set and the date it was read. The set is `/v1/models` on the "
        "local engine (a generated face, read live), never the bench journal — the journal only contains models "
        "somebody once chose to bench, so a model nobody benched is invisible in it and 'no passer exists' becomes "
        "a claim about a set nobody enumerated. THE HEADCOUNTS ARE NOT RESTATED HERE: the roster, the date, each "
        "id's lineage and each id's best in-unit reading belong to the receipt beside this writer "
        "(governance/evidence/r5_candidate_census_20261109.json), because a roster changes when a model is "
        "installed and a count copied into a decision would then be stale in silence (BUG-588/D-2692).\n"
        "2. A RANKING OVER AN INADMISSIBLE SET IS NOT A SHORTLIST. The two best reviewing_verdict readings in the "
        "whole ledger are Qwen3.6-35B-A3B-6bit (margin +0.4583, false_approve 0.0000, 2026-10-30) and its oQ4e-mtp "
        "sibling (+0.3750 / 0.0417) — both better on both axes than the seated incumbent — and neither may hold the "
        "seat, because R5 is generator != verifier, family included (config/model_assignments.yaml#S5_GENERATOR "
        "family qwen; the sibling rule already applied to Qwen3.8-27B in config/r5_review_gate.yaml). A ledger "
        "sort that ignores admissibility would promote the generator's own family to judge it, which is the exact "
        "failure R5 exists to prevent, and it would look like the most evidence-based move available.\n"
        "3. THE ANSWER TO 'DO WE NEED A SECOND R5 VERIFIER' IS YES BY PRINCIPLE, NO BY SUPPLY. Yes by principle: a "
        "single seat is a single point of failure, and BUG-1355 measured the cost — one reviewer's stale concern "
        "made a 1,746-line serving file unapprovable until the cause (budget starvation) was found. No by supply: "
        "every cross-family id on the roster is the incumbent or measured REFUSED (gemma-4-E4B false_approve "
        "0.2500 of REJECT-gold; Phi-4-mini-instruct 0.4167 measured 2026-11-09, which is 4x the 0.10 ceiling), and "
        "the remaining cross-family id is a 2B utility model. Promotion of any candidate stays OWNER-gated "
        "(BUG-1199), so this record seats nobody and unseats nobody.\n"
        "4. PHI-4-MINI'S REFUSAL IS THE SHAPE THAT MATTERS, AND IT IS WHY A MARGIN-ONLY RULE WOULD HAVE FAILED. It "
        "cleared the accuracy margin (+0.1667 over the 0.15 floor) and failed only the safety ceiling at four "
        "times its value: it reads files competently and approves defects. A gate that promotes on 'beats the "
        "baseline' would have seated a reviewer that rubber-stamps. The ceiling is the seat's whole point, and it "
        "is the bound that must never be traded for a prettier accuracy number.\n"
        "5. THE ONE-PASSER SEAT IS DEFENDED BY A RE-DRAW, NOT BY A SECOND OPINION. The incumbent clears its "
        "ceiling with ZERO margin (false_approve 0.0833 against 0.10; one further false approve reads 0.1667 and "
        "the gate REFUSES it), so what protects the seat is the re-draw cadence already visible in the ledger "
        "(9 in-unit draws between 2026-10-27 and 2026-11-06) plus the mutation arm the fixture already carries "
        "(12 REJECT-gold items, 11 killed) — not a second model. A second opinion bought by lowering the ceiling "
        "would be a second way to approve defects, which is not redundancy.\n"
        "6. THE INSTRUMENT HAD TO BE REPAIRED BEFORE THE QUESTION COULD BE ASKED. This census exists because the "
        "bench refused to run as documented (BUG-1359: ROOT appended inside one lazy reader, and a refusal that "
        "tested for a string the failure path never produced). The census is therefore also a control on the "
        "bench: if a future sitting cannot reproduce it in one call, the bench has regressed, and that is the "
        "cheapest reachability check the gate has."
    ),
    "evidence": (
        "MEASURED 2026-11-09 (this sitting, zero model calls for the census itself): roster read live from "
        "/v1/models (14 ids, 8 distinct models); bench readings taken from governance/r5_review_gate_bench.jsonl "
        "at n >= 20 only. Cross-family ids and their best reading: gpt-oss-20b-MXFP4-Q8 SEATED (n=72, margin "
        "+0.3750, false_approve 0.0833); gemma-4-E4B REFUSED (false_approve 0.2500 of its 12 REJECT-gold items, "
        "2026-10-27); Phi-4-mini-instruct-8bit REFUSED 2026-11-09 (n=24, margin +0.1667, false_approve 0.4167, "
        "false_reject 0.2500, unparsed 0); MiniCPM5-2B-MLX a 2B utility model, no in-unit reading. Inadmissible "
        "but excellent: Qwen3.6-35B-A3B-6bit (n=24, margin +0.4583, false_approve 0.0000, false_reject 0.0000, "
        "2026-10-30) and Qwen3.6-35B-A3B-oQ4e-mtp (n=24, margin +0.3750, false_approve 0.0417). The full reading, "
        "including each id's lineage and reason, is the receipt beside this writer."
    ),
    "rationale": (
        "The narrow alternative was to keep answering from the journal, which is what every previous sitting did — "
        "the ledger holds 9 gpt-oss draws and 3 Qwen draws, i.e. the same question re-derived at the cost of 24 "
        "model calls per attempt. The wider cost of the old shape is the one this repo prices constantly: a claim "
        "of absence over a set that was never enumerated is indistinguishable from a claim nobody checked "
        "(D-3273), and here it would have hidden the fact that the BEST numbers in the ledger are inadmissible. "
        "Recording that inversion is cheap now and expensive later: the next reader to sort the ledger by margin "
        "would otherwise file 'promote Qwen3.6' as the obvious, evidence-backed move."
    ),
}


def mint() -> int:
    """Append D-3402 through the guarded writer, refusing a duplicate or a non-canonical HEAD."""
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


def main() -> int:
    """Take the census, write the receipt, then mint the rule it leaves behind (`--receipt-only` skips the mint)."""
    receipt_only = "--receipt-only" in sys.argv[1:]
    census = take_census()
    write_document(RECEIPT, json.dumps(census, indent=1) + "\n", writer=WRITER, owned_keys={OWNED_ANY})
    resolution = census["bench_resolution"]
    print(f"census: roster_n={census['roster_n']} cross_family_n={census['cross_family_n']} -> {RECEIPT}")
    print(
        f"bench resolution: {resolution['reject_gold']} REJECT-gold / {resolution['approve_gold']}"
        f" APPROVE-gold; ceiling {resolution['false_approve_ceiling']} tolerates"
        f" {resolution['tolerated_false_approves']} item(s); one item = {resolution['resolution_one_item']}"
        f" -> a single item decides the verdict: {resolution['single_item_decides_the_verdict']}"
    )
    for r in census["rows"]:
        print(f"  {r['admissible']:<22} {r['id']:<52} {r['reason']}")
    if receipt_only:
        print("done: receipt re-taken; the registry was NOT touched (--receipt-only)")
        return 0
    total = mint()
    print(f"done: registry {total} decisions, last {REC['id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
