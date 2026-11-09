"""t372_unmeasured_reading_20261109.py - record that a draw produced NO reading, without inventing one (T-372).

WHY THIS IS NOT THE BENCH'S OWN ROW. `tools/model_eval_suite.py` wrote a gate row for this draw, and that row is
wrong in a way that looks ordinary: it pools 19 of 48 draws, reports `acc 0.6842 / false_approve 0.1053`, and is
labelled `pass: false`. MEASURED cause: the oMLX app was jetsammed at item 20 (no crash report, the Metal compiler
service died the same minute), after which items 21-48 each failed in 0.0 s with `ConnectionError ... Max retries
exceeded`, and the harness recorded all 29 as ordinary failed rows and then computed its row over the survivors.
A reader who trusts that row concludes the model is mediocre. What actually happened is that the ENGINE died, and
the model answered 19 items before it did.

WHAT THIS FILE REFUSES TO DO. It computes NO rate. Not one. `accuracy`, `margin`, `false_approve` and the rest are
arithmetic over a population, and the population was destroyed by a transport failure rather than by the model, so
any rate here would be a claim exceeding its instrument (D-3273) - the exact class this repository keeps paying for.
What it does instead is COUNT, because the harness already classified every row itself: each per-item row carries
`gold=… got=…` in `detail`, or a transport error in `err`. Counting the instrument's own classifications is quoting;
dividing them is scoring. The receipt therefore carries integers, never ratios, and says so.

WHY THE VERDICT IS STILL UNMEASURED RATHER THAN "NO DATA". The criterion declared BEFORE the draw carries its own
kill: "INSUFFICIENT or UNPARSED on more than 2 of 48 items -> the cell is UNMEASURED, never scored as a low number
(a failed cell is NA) ... and the candidate is not ranked." MEASURED: 4 of the 19 answered rows carry no parseable
verdict - `finish_reason: stop` after 2,444-3,634 tokens of reasoning and no verdict object. Four is already
greater than two, so the count cannot be lowered by drawing the missing 29 items and NO RE-RUN IS TAKEN: the
verdict is fixed, and a re-run could only move a RATE, which is precisely the shopping this criterion forbids.

THE GUARD THAT STOPS THIS FILE BEING A LAUNDERING TOOL. If the counted non-verdicts are 2 or fewer, this producer
REFUSES to write: an UNMEASURED record may only be written when the criterion's own kill is met on the rows that
exist, so nobody can convert a good draw into a NA by pointing a script at it.

Run:  python3 governance/evidence/t372_unmeasured_reading_20261109.py
"""

from __future__ import annotations

import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

WRITER = Path(__file__).resolve().relative_to(REPO).as_posix()

CRITERION = REPO / "governance" / "evidence" / "t372_seed_criterion_20261109.json"
RECEIPT = REPO / "governance" / "evidence" / "t372_unmeasured_reading_20261109.json"
GATE_CONFIG = REPO / "config" / "r5_review_gate.yaml"
BENCH_ROWS = REPO / "governance" / "r5_review_gate_bench.jsonl"
CKPT = REPO / "governance" / "model_eval_checkpoint.jsonl"
PRODUCER_T371 = REPO / "governance" / "evidence" / "t371_record_reading_20261109.py"

SUITE = "reviewing_verdict"
GATE_ID = "r5_review"


def _t371() -> Any:
    """Load the T-371 producer as a module, so the quoting rules have ONE home (C12) and no near-copy.

    The filename starts with a digit, so it cannot be imported by name; a spec loader is the honest way to reach
    the functions instead of retyping `_load_jsonl`, `_cross_check` and `_repo_token` in a second place where they
    could drift from the ones that wrote the first candidate's receipt.
    """
    spec = importlib.util.spec_from_file_location("t371_record_reading", PRODUCER_T371)
    if spec is None or spec.loader is None:  # C16: fail closed, never fall back to a re-implementation
        raise SystemExit("REFUSED: cannot load the T-371 producer at " + str(PRODUCER_T371))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _draw_rows(model: str, instrument: str) -> list[dict[str, Any]]:
    """Every per-item row for this model, in DRAW ORDER, restricted to the declared instrument."""
    t371 = _t371()
    rows = t371._load_jsonl(CKPT)
    return [
        r
        for r in rows
        if str(r.get("model")) == model
        and str(r.get("suite")) == SUITE
        and str(r.get("ifp")) == instrument
    ]


def _classify(row: dict[str, Any]) -> str:
    """Return the harness's OWN classification of one row: its verdict, or TRANSPORT if it never arrived."""
    detail = str(row.get("detail") or "")
    if "got=" in detail:
        return detail.split("got=")[1].split()[0]
    err = str(row.get("err") or "")
    if "Connection" in err or "Chunked" in err or "Timeout" in err:
        return "TRANSPORT_FAILED"
    return "NO_CLASS"


def main(argv: list[str]) -> int:
    """Count what the instrument recorded, apply the declared kill, and write an UNMEASURED receipt."""
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    model = argv[1]
    t371 = _t371()
    criterion = json.loads(CRITERION.read_text(encoding="utf-8"))

    declared_hub = str((criterion.get("candidate") or {}).get("hub_id") or "")
    if t371._repo_token(model) != t371._repo_token(declared_hub):
        raise SystemExit(
            "REFUSED: this record is bound to the candidate declared in the criterion ("
            + declared_hub + ") and " + model + " is not it"
        )

    gate = yaml.safe_load(GATE_CONFIG.read_text(encoding="utf-8")) or {}
    table = t371._cross_check(criterion, gate)

    instrument = str((criterion.get("instrument") or {}).get("instrument_sha256_16") or "")
    rows = _draw_rows(model, instrument)

    verdicts = Counter(_classify(r) for r in rows)
    golds = Counter(
        (str(r.get("detail") or "").split("gold=")[1].split()[0] if "gold=" in str(r.get("detail")) else "NONE")
        for r in rows
    )
    answered = sum(1 for r in rows if "got=" in str(r.get("detail") or ""))
    transport = verdicts.get("TRANSPORT_FAILED", 0)
    non_verdict = verdicts.get("UNPARSED", 0) + verdicts.get("INSUFFICIENT", 0) + verdicts.get("NO_CLASS", 0)

    # THE GUARD: never let this file turn a good draw into a NA.
    kill_ceiling = 2
    if non_verdict <= kill_ceiling:
        raise SystemExit(
            "REFUSED: only " + str(non_verdict) + " non-verdict row(s), at or below the declared ceiling of "
            + str(kill_ceiling) + " - the criterion's kill has NOT fired, so an UNMEASURED record would be a "
            "laundering of a draw that must be read on its numbers"
        )

    gate_row = None
    for line in BENCH_ROWS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        candidate = json.loads(line)
        if str(candidate.get("model")) == model and str(candidate.get("suite")) == SUITE:
            gate_row = candidate

    ledger = [
        {
            "draw": index,
            "id": r.get("id"),
            "gold": (str(r.get("detail") or "").split("gold=")[1].split()[0]
                     if "gold=" in str(r.get("detail")) else None),
            "got": _classify(r),
            "secs": r.get("secs"),
            "finish_reason": r.get("finish_reason"),
            "completion_tokens": r.get("completion_tokens"),
            "err": (str(r.get("err"))[:120] if r.get("err") else None),
        }
        for index, r in enumerate(rows, start=1)
    ]
    first_transport = next(
        (e["draw"] for e in ledger if e["got"] == "TRANSPORT_FAILED"), None)

    receipt = {
        "what": "THE SECOND CANDIDATE'S DRAW PRODUCED NO READING - recorded as UNMEASURED, with no rate computed (T-372)",
        "why_this_file_exists": (
            "The harness wrote a gate row for this draw and that row is unusable: it pools 19 of 48 draws because the "
            "engine app was jetsammed at item 20, and it presents the survivors as a mediocre model. A reading that "
            "cannot be taken must be recorded as a failure to measure, not as a low number (the criterion's own rule, "
            "and tools/bench_preflight.py's NA rule), or the next reader inherits a verdict nobody measured."
        ),
        "declared_criterion": {
            "path": str(CRITERION.relative_to(REPO)),
            "declared_at": criterion.get("declared_at"),
            "criterion": criterion.get("criterion"),
            "kill_criterion_declared_first": criterion.get("kill_criterion_declared_first"),
        },
        "criterion_cross_check": table,
        "candidate": criterion.get("candidate"),
        "verdict": "UNMEASURED",
        "not_ranked": True,
        "kill_applied": {
            "which": "kill criterion 1, declared before the first call",
            "text": (criterion.get("kill_criterion_declared_first") or [None])[0],
            "measured_non_verdict_rows": non_verdict,
            "declared_ceiling_rows": kill_ceiling,
            "fires": True,
            "why_no_re_run": (
                "the count is already greater than the ceiling, and counts only grow: drawing the missing items cannot "
                "lower it. A re-run could change only a RATE, which is the shopping this criterion forbids by name."
            ),
        },
        "counts_not_rates": {
            "what_this_is": (
                "INTEGERS ONLY. Every number below is a COUNT of a classification the harness itself recorded in "
                "governance/model_eval_checkpoint.jsonl (detail `gold=… got=…`) or in its own `err` field. No ratio is "
                "computed, because the population was destroyed by a transport failure and a ratio over it would be a "
                "claim exceeding its instrument (D-3273)."
            ),
            "rows_for_this_model_and_instrument": len(rows),
            "rows_answered": answered,
            "rows_that_never_reached_a_model": transport,
            "verdict_counts": dict(verdicts),
            "gold_side_counts": dict(golds),
        },
        "the_transport_failure": {
            "first_failed_draw": first_transport,
            "shape": "one ChunkedEncodingError after 320 s, then every later draw fails in 0.0 s with ConnectionError",
            "cause_measured": (
                "the oMLX GUI app died; the control socket at ~/Library/Application Support/oMLX/control.sock was gone "
                "and no omlx-server process existed. The last server.log line is 21:07:53; a Metal compiler service "
                "failure is logged in the same minute the draw died. Restored by relaunching the app, after which "
                "/health answered healthy again."
            ),
            "why_the_gate_row_is_still_quoted_below": (
                "so that a later reader can see exactly what the harness published, and why it is not a reading"
            ),
        },
        "gate_row_as_published_NOT_A_READING": gate_row,
        "what_this_does_not_establish": [
            "It does NOT establish the candidate's accuracy, margin or false_approve: no rate is computable from 19 "
            "REJECT-gold rows of a 48-item balanced instrument, and the criterion's minimum n is 20.",
            "It does NOT establish that the incumbent is better: a failed cell has no rank.",
            "It does NOT support the criterion's bench-evidence branch. That branch fires when an independent family "
            "FAILS ON false_approve, which would be evidence about the KEY. This draw failed on OUTPUT CONTRACT (no "
            "parseable verdict at the declared 4000-token budget) and on TRANSPORT (a dead engine). Neither is evidence "
            "about the instrument's resolution, and reading it as such would be the over-inference the branch exists "
            "to prevent.",
            "It does NOT license a third download. What it licenses is the named next act below.",
        ],
        "what_the_model_did_do": {
            "fact": (
                "on 4 of the 19 items that were actually answered, the model emitted 2,444-3,634 tokens of reasoning, "
                "reached finish_reason `stop`, and returned no parseable verdict object; on the other 15 it answered "
                "correctly except 2 APPROVE verdicts on REJECT-gold scripts."
            ),
            "why_it_matters": (
                "the seat's contract is a verdict at a declared budget, not a discussion. A model whose template "
                "defaults to UNBOUNDED thinking (chat_template.jinja: `if not thinking_budget is defined -> -1`) spends "
                "the budget reasoning and never answers, so it is inadmissible on CONTRACT independently of capability "
                "- and that fact is invisible in the gate row, which just reads as a low score."
            ),
        },
        "named_next_acts": [
            "T-116 and the instrument's resolution - NOT a third download (the criterion's own pre-commitment).",
            "If a thinking-capable model is ever a verifier candidate again, the OUTPUT CONTRACT must be part of the "
            "declared condition BEFORE the draw (budget AND whether reasoning counts against it), because otherwise the "
            "instrument measures a dial the criterion never named.",
            "BUG-1369: a mid-run transport death must mark the cell NA. A dead engine currently produces a plausible "
            "gate row over the survivors.",
        ],
        "owner_word": criterion.get("owner_instruction"),
        "promotion": "NOT GRANTED and not at issue: an UNMEASURED cell cannot promote or unseat anything.",
        "receipt_written_by": WRITER,
    }

    write_document(
        RECEIPT,
        json.dumps(receipt, indent=1, ensure_ascii=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )

    print("model           " + model)
    print("verdict         UNMEASURED (kill criterion 1 fired; the candidate is not ranked)")
    print("drawn           " + str(len(rows)) + " of 48 | answered " + str(answered)
          + " | never reached a model " + str(transport))
    print("verdict counts  " + json.dumps(dict(verdicts)))
    print("gold sides      " + json.dumps(dict(golds)))
    print("first failure   draw " + str(first_transport))
    print("rates           NONE COMPUTED - the population was destroyed by a transport failure, not by the model")
    print("receipt         " + str(RECEIPT.relative_to(REPO)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
