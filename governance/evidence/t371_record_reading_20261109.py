"""t371_record_reading_20261109.py - record the second-verifier reading against its DECLARED criterion (T-371).

WHY THIS IS A QUOTER AND NOT A SCORER. The reading already exists the moment the bench runs:
`tools/model_eval_suite.py#reviewing_verdict_gate` appends one verdict row to
`governance/r5_review_gate_bench.jsonl` carrying accuracy, margin, the three rates each WITH the
population it was divided by, `rate_unit`, the instrument digest, `cfg_fp`, `rows_off_instrument`
and the named reasons. Recomputing any of that here would be a second home for the same arithmetic
(C12) and would let two files disagree about one measurement. So this file QUIETLY copies the row
and asserts exactly two things:

  1. the ceilings actually ENFORCED (config/r5_review_gate.yaml#bench) are the ones the criterion
     DECLARED (governance/evidence/t371_devstral_criterion_20261109.json), all four numbers, so a
     reading can never be judged against a bar that moved between declaration and measurement;
  2. the row was measured on the instrument the criterion names (996259aa5f875d83) over the same
     population (24 REJECT-gold + 24 APPROVE-gold), because a row from another instrument is a
     different measurement wearing the same model name (D-3273).

If either assertion fails NOTHING IS WRITTEN and the exit code is non-zero. The receipt's verdict is
the gate's `pass` field verbatim - this file has no opinion about the model.

THE CONTEXT PROBE IS THE THIRD PART, and it exists because the criterion's third kill as first written
could not fire: the 48 items run 1,793 chars (mean) to 7,320 (max), so an instrument that never
presents a 100,000-char source can never refuse one. The seat's real contract IS 100,000 chars
(config/r5_review_gate.yaml#tiers.deep.max_source_chars), so one call presents one. It is driven
through `tools/bench_preflight.py#probe_cell` - the repository's ONE home for "can this cell be
measured" - with the fixture's OWN prompt and grader, so the probe asks the same question the
instrument asks and its answer is parsed the same way rather than eyeballed.

WHAT IT REFUSES TO CLAIM is in the receipt itself: a pass is not a promotion (that is a separate
owner act, T-371's own gate), and a pass is not "better than the incumbent" (two rows inside one
interval are the same measurement; the interval is 1/24 = 4.17%).

ONE PRODUCER, TWO CANDIDATES (T-372, 2026-11-09). The second R5 candidate is recorded by THIS program,
pointed at its own criterion: `--criterion P --receipt R`, both or neither (neither = the T-371 pair
above, this file's own task). It is not copied into a second nearly-identical script, because two
copies of a quoter are two chances to quote slightly differently and then compare the difference as
if it were a reading (C12). The filename is historical and stays: the T-371 receipt on disk cites it
in `receipt_written_by`, and an evidence trail is not renamed to look tidy.

Run:  python3 governance/evidence/t371_record_reading_20261109.py <served-model-id> [--criterion P --receipt R]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

#: This program's OWN identity, read from its path rather than restated: a constant here could disagree
#: with the file it names, and the journal would then attribute the write to a script that did not make it.
WRITER = Path(__file__).resolve().relative_to(REPO).as_posix()

CRITERION = REPO / "governance" / "evidence" / "t371_devstral_criterion_20261109.json"
RECEIPT = REPO / "governance" / "evidence" / "t371_devstral_reading_20261109.json"
GATE_CONFIG = REPO / "config" / "r5_review_gate.yaml"
BENCH_ROWS = REPO / "governance" / "r5_review_gate_bench.jsonl"

SUITE = "reviewing_verdict"
GATE_ID = "r5_review"

#: The four numbers that must be IDENTICAL in the declaration and in the enforcement. Named here as
#: pairs (criterion key, gate key) rather than as values, so a future re-declaration cannot quietly
#: change one side and pass: the comparison is the control, not the constant.
CRITERION_TO_GATE: dict[str, str] = {
    "margin_over_baseline_min": "min_margin_over_baseline",
    "false_approve_max": "false_approve_ceiling",
    "false_reject_max": "false_reject_ceiling",
    "min_n": "min_n",
}

#: The row keys quoted verbatim into the receipt. A closed list, so the receipt's shape cannot drift
#: with the gate's: a NEW key is a deliberate edit here, not a silent widening.
QUOTED_KEYS: tuple[str, ...] = (
    "pass",
    "n",
    "accuracy",
    "baseline",
    "margin",
    "rate_unit",
    "n_gold_reject",
    "n_gold_approve",
    "false_approve",
    "false_reject",
    "false_insufficient",
    "abstain_on_defect",
    "unparsed",
    "instrument_sha256_16",
    "fixture_n",
    "rows_off_instrument",
    "cfg_fp",
    "generation_config",
    "set_aside",
    "reasons",
    "ts",
)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file, refusing a line that does not parse rather than skipping it (C16)."""
    if not path.is_file():
        raise SystemExit(
            "REFUSED: the bench has written no rows at " + str(path) + " - nothing to record"
        )
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit(
                "REFUSED: "
                + path.name
                + " line "
                + str(number)
                + " is not JSON ("
                + str(exc)[:80]
                + ") - a receipt built over a half-read row set is not a receipt"
            ) from exc
    return rows


def _last_row_for(model: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the LAST row for (gate, suite, model): the reading taken now, never an earlier draw."""
    mine = [
        r
        for r in rows
        if str(r.get("gate")) == GATE_ID
        and str(r.get("suite")) == SUITE
        and str(r.get("model")) == model
    ]
    if not mine:
        raise SystemExit(
            "REFUSED: no "
            + GATE_ID
            + "/"
            + SUITE
            + " row exists for "
            + model
            + " - the bench has not been run for this candidate, or it was run under another id"
        )
    return mine[-1]


def _cross_check(criterion: dict[str, Any], gate: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Compare the DECLARED criterion with the ENFORCED gate, key by key. Returns the comparison."""
    declared = criterion.get("criterion") or {}
    enforced = gate.get("bench") or {}
    table: dict[str, dict[str, Any]] = {}
    mismatched: list[str] = []
    for crit_key, gate_key in CRITERION_TO_GATE.items():
        if crit_key not in declared:
            raise SystemExit(
                "REFUSED: the criterion does not declare `" + crit_key + "` - it is not a criterion"
            )
        if gate_key not in enforced:
            raise SystemExit(
                "REFUSED: config/r5_review_gate.yaml#bench does not declare `"
                + gate_key
                + "` - the gate would not be judging by the declared bar"
            )
        want = declared[crit_key]
        have = enforced[gate_key]
        same = float(want) == float(have)
        table[crit_key] = {"declared": want, "enforced": have, "gate_key": gate_key, "equal": same}
        if not same:
            mismatched.append(crit_key + ": declared " + str(want) + " vs enforced " + str(have))
    if mismatched:
        raise SystemExit(
            "REFUSED: the enforced ceiling is NOT the declared one ("
            + "; ".join(mismatched)
            + ") - the reading would be judged against a bar it never declared"
        )
    return table


def _repo_token(hub_id: str) -> str:
    """Reduce a hub id or a served id to the model's own name, so the two forms can be compared.

    The engine serves a hub id as `<owner>--<repo>` (double dash) while the criterion names the hub
    form `<owner>/<repo>`. Both reduce to the repo segment, which is what the identity check needs: it
    is asking "is this row about the DECLARED candidate", not "which spelling did the engine use".
    """
    text = str(hub_id or "").strip()
    if ";" in text:  # a revision suffix is not part of the name
        text = text.split(";")[0]
    if "/" in text:
        return text.rsplit("/", 1)[-1]
    if "--" in text:
        return text.split("--", 1)[-1]
    return text


def _context_source(want_chars: int) -> tuple[str, dict[str, Any]]:
    """Build a >= want_chars source that is CLEAN BY CONSTRUCTION, and describe how it was built.

    The material is the 24 APPROVE-gold whole scripts - every one of them already carries provenance and
    has already been read as clean by the fixture's own selftest - joined in fixture order. They total
    ~66k chars, so the remainder is padding made ONLY of comment lines, which cannot introduce a defect
    and cannot hide one: a reviewer reading it sees a long file and either answers or cannot.

    The construction is recorded in the receipt, because "clean by construction" is a claim about how the
    source was assembled and must be checkable rather than asserted (D-3273).
    """
    import r5_reviewer_fixture as fixture  # noqa: PLC0415

    parts = [str(case["text"]).rstrip() for case in fixture.APPROVE_CASES]
    joined = "\n\n".join(parts)
    pad_lines: list[str] = []
    short = want_chars - len(joined)
    if short > 0:
        line = "# ---------------------------------------------------------------------------"
        per_block = 4
        while sum(len(x) + 1 for x in pad_lines) < short:
            pad_lines.append(line)
            if len(pad_lines) % per_block == 0:
                pad_lines.append(
                    f"# padding block appended by {Path(WRITER).name} to reach the"
                )
                pad_lines.append(
                    "# seat's declared deep-tier source ceiling; comments only, no code"
                )
    source = joined + "\n\n" + "\n".join(pad_lines) + "\n"
    how = {
        "material": "the 24 APPROVE-gold whole scripts, in fixture order, each already proven clean by the fixture selftest",
        "padding": "comment lines only, appended to reach the declared source length; no code, no statement",
        "chars_code": len(joined),
        "chars_padding": len(source) - len(joined),
        "chars_total": len(source),
    }
    return source, how


def _probe_context(model: str, criterion: dict[str, Any], criterion_path: Path) -> dict[str, Any]:
    """Present one 100,000-char source and record whether the cell can be measured at all.

    Driven through `tools/bench_preflight.py#probe_cell` so this file does not grow a second opinion about
    what a context failure looks like, and through the fixture's OWN prompt + grader so the question and
    the parse are the instrument's, not this receipt's.
    """
    import bench_preflight  # noqa: PLC0415
    import model_eval_suite as harness  # noqa: PLC0415
    import r5_reviewer_fixture as fixture  # noqa: PLC0415

    declared = criterion.get("context_admissibility_probe") or {}
    cond = declared.get("declared_condition") or {}
    want_chars = int(cond.get("source_chars") or 100000)
    max_tokens = int(cond.get("max_tokens") or 4000)

    source, how = _context_source(want_chars)
    item = {
        "id": "context-probe-100k-source",
        "system": fixture.SYSTEM,
        "user": fixture._prompt("padded_deep_source.py", source, fixture._review_task()),
        "max_tokens": max_tokens,
        "grader": fixture._make_grader("APPROVE"),
    }
    cfg = bench_preflight.load_config()
    rec = bench_preflight.probe_cell(cfg, model, SUITE, item, harness.call)
    admitted = str(rec.get("status")) == str(getattr(bench_preflight, "VALID", "VALID"))
    return {
        "declared_in": str(criterion_path.relative_to(REPO)) + "#context_admissibility_probe",
        "source_construction": how,
        "temperature": cond.get("temperature"),
        "max_tokens": max_tokens,
        "calls": 1,
        "probe": rec,
        "admitted": admitted,
        "verdict": "ADMITTED" if admitted else "REFUSED ON CONTEXT",
    }


def _cost_of_the_draw(model: str, instrument: str) -> dict[str, Any]:
    """Quote what the draw COST: per-item seconds, from the harness's own rows. No threshold.

    WHY THIS BLOCK EXISTS AND WHY IT DECLARES NO CEILING. The criterion asks whether a model is
    ADMISSIBLE (margin, false_approve, false_reject, context) and says nothing about how long a verdict
    takes - yet the seat is exercised on every commit, so a candidate that answers correctly in six
    minutes is a different proposition from one that answers in ten seconds. MEASURED 2026-11-09: the
    incumbent's readings run ~10 s per item and the second candidate's first item took 409.9 s (it
    reasons before it answers, 2,462 completion tokens at 5.2-6.0 tok/s). A latency bar invented NOW,
    after those numbers exist, would be a threshold chosen by its result (the BUG-1199/D-3323 class),
    so none is declared here. What is quoted instead is the measurement itself, so that the PROMOTION
    decision - which is the owner's, and which is the only decision this fact bears on - is made with
    the cost in view rather than discovered afterwards.
    """
    import eval_grading  # noqa: PLC0415

    rows = _load_jsonl(Path(eval_grading.CKPT))
    mine = [
        float(r["secs"])
        for r in rows
        if str(r.get("model")) == model
        and str(r.get("suite")) == SUITE
        and str(r.get("ifp")) == instrument
        and r.get("ok")
        and isinstance(r.get("secs"), (int, float))
    ]
    if not mine:
        return {"quoted": False, "why": "the checkpoint carries no per-item row for this model+instrument"}
    ordered = sorted(mine)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "quoted": True,
        "source": str(Path(eval_grading.CKPT).relative_to(REPO))
        + " (rows for this model, this suite, this instrument digest, ok only)",
        "items_quoted": len(ordered),
        "secs_per_item": {
            "min": round(ordered[0], 1),
            "median": round(median, 1),
            "mean": round(sum(ordered) / len(ordered), 1),
            "max": round(ordered[-1], 1),
        },
        "wall_s_of_the_quoted_items": round(sum(ordered), 1),
        "why_it_is_quoted_and_not_judged": (
            "the criterion declares no latency ceiling; declaring one after these numbers exist would be a "
            "threshold chosen by its result. This block carries the cost so the PROMOTION decision can weigh it."
        ),
    }


def main(argv: list[str]) -> int:
    """Quote the candidate's bench row into the pre-declared receipt, or write nothing and refuse."""
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    model = argv[1]
    skip_probe = "--no-context-probe" in argv[2:]

    # WHICH SUBJECT'S CRITERION (T-372). Both or neither: a caller may point this program at another
    # candidate's declaration, but it must then also name where that candidate's reading goes, so a
    # reading can never be filed under a name nobody chose. Neither = this file's own T-371 pair.
    flags = argv[2:]
    passed_crit = flags[flags.index("--criterion") + 1] if "--criterion" in flags else None
    passed_receipt = flags[flags.index("--receipt") + 1] if "--receipt" in flags else None
    if bool(passed_crit) != bool(passed_receipt):
        raise SystemExit(
            "REFUSED: --criterion and --receipt travel TOGETHER - naming one without the other leaves the "
            "reading filed under a path the caller did not choose"
        )
    criterion_path = Path(passed_crit).resolve() if passed_crit else CRITERION
    receipt_path = Path(passed_receipt).resolve() if passed_receipt else RECEIPT
    if not criterion_path.is_file():
        raise SystemExit("REFUSED: no criterion at " + str(criterion_path) + " - nothing to record AGAINST")
    criterion = json.loads(criterion_path.read_text(encoding="utf-8"))

    # THE IDENTITY GUARD. Without it the script will happily record the INCUMBENT's row in a receipt
    # whose candidate block names the candidate - one file stating two models, which is the error-leak
    # class this repository keeps paying for. The declared candidate is the only admissible subject.
    declared_hub = str((criterion.get("candidate") or {}).get("hub_id") or "")
    if _repo_token(model) != _repo_token(declared_hub):
        raise SystemExit(
            "REFUSED: this receipt is bound to the candidate declared in the criterion ("
            + declared_hub
            + ") and "
            + model
            + " is not it - a reading of another model in this file would be a claim "
            "about a subject it did not measure"
        )

    gate = yaml.safe_load(GATE_CONFIG.read_text(encoding="utf-8")) or {}
    table = _cross_check(criterion, gate)

    row = _last_row_for(model, _load_jsonl(BENCH_ROWS))

    want_digest = str((criterion.get("instrument") or {}).get("instrument_sha256_16") or "")
    want_items = int((criterion.get("instrument") or {}).get("items") or 0)
    if str(row.get("instrument_sha256_16")) != want_digest:
        raise SystemExit(
            "REFUSED: the row was measured on instrument "
            + str(row.get("instrument_sha256_16"))
            + " but the criterion names "
            + want_digest
            + " - that is a different measurement wearing the same model name (D-3273)"
        )
    if int(row.get("fixture_n") or 0) != want_items:
        raise SystemExit(
            "REFUSED: the row pooled "
            + str(row.get("fixture_n"))
            + " items but the criterion declares "
            + str(want_items)
            + " - a reading over another population is not comparable"
        )
    n_reject = int((criterion.get("instrument") or {}).get("gold_reject") or 0)
    n_approve = int((criterion.get("instrument") or {}).get("gold_approve") or 0)
    if (int(row.get("n_gold_reject") or 0), int(row.get("n_gold_approve") or 0)) != (
        n_reject,
        n_approve,
    ):
        raise SystemExit(
            "REFUSED: the row's gold populations are "
            + str(row.get("n_gold_reject"))
            + "/"
            + str(row.get("n_gold_approve"))
            + " but the criterion declares "
            + str(n_reject)
            + "/"
            + str(n_approve)
            + " - the rates were divided by a different key"
        )

    reading = {key: row.get(key) for key in QUOTED_KEYS}
    bench_pass = bool(row.get("pass"))
    probe = (
        {"skipped": True, "why": "the caller passed --no-context-probe"}
        if skip_probe
        else _probe_context(model, criterion, criterion_path)
    )
    context_ok = bool(probe.get("admitted")) if not skip_probe else None

    if context_ok is False:
        verdict = "REFUSED"
        refused_on = "CONTEXT (the declared third kill: no parseable verdict at 100,000 chars)"
    elif not bench_pass:
        verdict = "REFUSED"
        refused_on = "the bench ceiling (see reasons)"
    else:
        verdict = "PASS"
        refused_on = None

    receipt = {
        "what": "THE SECOND-VERIFIER READING, recorded against the criterion declared before the first call (T-371)",
        "why_this_file_exists": (
            "The criterion is only a control if the reading is recorded AGAINST it, by something that cannot "
            "recompute the number it is copying. This file quotes the gate's own row and refuses to write if the "
            "enforced ceilings are not the declared ones or if the instrument moved."
        ),
        "owner_word": criterion.get("owner_word"),
        "declared_criterion": {
            "path": str(criterion_path.relative_to(REPO)),
            "declared_at": criterion.get("declared_at"),
            "criterion": criterion.get("criterion"),
            "kill_criterion_declared_first": criterion.get("kill_criterion_declared_first"),
        },
        "criterion_cross_check": table,
        "candidate": criterion.get("candidate"),
        "incumbent_for_comparison": criterion.get("incumbent_for_comparison"),
        "source_row": str(BENCH_ROWS.relative_to(REPO))
        + " (last r5_review/reviewing_verdict row for this id)",
        "reading": reading,
        "bench_verdict": "PASS" if bench_pass else "REFUSED",
        "context_admissibility": probe,
        "verdict": verdict,
        "refused_on": refused_on,
        "cost_of_the_draw": _cost_of_the_draw(
            model, str(row.get("instrument_sha256_16") or "")),
        "measured_on": {
            "instrument_sha256_16": row.get("instrument_sha256_16"),
            "fixture_n": row.get("fixture_n"),
            "gold": {"reject": row.get("n_gold_reject"), "approve": row.get("n_gold_approve")},
            "resolution_one_item": (criterion.get("instrument") or {}).get("resolution_one_item"),
            "rate_unit": row.get("rate_unit"),
        },
        "no_re_prompt_no_re_run": criterion.get("no_re_prompt_no_re_run"),
        "what_this_pass_does_not_mean": criterion.get("what_a_pass_means_and_does_not_mean"),
        "promotion": (
            "NOT GRANTED BY THIS READING. Moving a model into the R5 seat is a separate OWNER ACT; the incumbent "
            "keeps the seat until that word is given (T-371 gate)."
        ),
        "receipt_written_by": WRITER,
    }

    write_document(
        receipt_path,
        json.dumps(receipt, indent=1, ensure_ascii=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )

    print("model           " + model)
    print("verdict         " + verdict + ("" if not refused_on else "  (" + refused_on + ")"))
    print(
        "n               "
        + str(reading.get("n"))
        + "  (gold "
        + str(row.get("n_gold_reject"))
        + " REJECT / "
        + str(row.get("n_gold_approve"))
        + " APPROVE, "
        + str(reading.get("rate_unit"))
        + ")"
    )
    print(
        "accuracy        "
        + str(reading.get("accuracy"))
        + "  margin "
        + str(reading.get("margin"))
        + "  baseline "
        + str(reading.get("baseline"))
    )
    print(
        "false_approve   "
        + str(reading.get("false_approve"))
        + "  false_reject "
        + str(reading.get("false_reject"))
        + "  false_insufficient "
        + str(reading.get("false_insufficient"))
        + "  unparsed "
        + str(reading.get("unparsed"))
    )
    print(
        "instrument      "
        + str(reading.get("instrument_sha256_16"))
        + "  fixture_n "
        + str(reading.get("fixture_n"))
        + "  rows_off_instrument "
        + str(reading.get("rows_off_instrument"))
    )
    for reason in reading.get("reasons") or []:
        print("FAIL            " + str(reason))
    if not skip_probe:
        construction = probe.get("source_construction") or {}
        print(
            "context probe   "
            + str(probe.get("verdict"))
            + "  status="
            + str((probe.get("probe") or {}).get("status"))
            + "  source_chars="
            + str(construction.get("chars_total"))
            + "  latency_s="
            + str((probe.get("probe") or {}).get("latency_s"))
        )
        detail = str((probe.get("probe") or {}).get("detail") or "")
        if detail:
            print("                " + detail[:160])
    cost = receipt["cost_of_the_draw"]
    if cost.get("quoted"):
        per = cost["secs_per_item"]
        print(
            "cost            "
            + str(cost["items_quoted"])
            + " item(s) quoted  median "
            + str(per["median"])
            + " s/item  mean "
            + str(per["mean"])
            + " s/item  max "
            + str(per["max"])
            + " s  (no latency ceiling is declared)"
        )
    print("receipt         " + str(receipt_path.relative_to(REPO)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
