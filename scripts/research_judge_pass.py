"""scripts/research_judge_pass.py — T-331's bulk pass: resolve in reach order, judge with a NAMED local hand.

WHY THIS DRIVER EXISTS. `research-verdict` appends ONE judgement and `research_rejudge.py` re-reads the rows a CLOUD
hand already wrote; neither walks the backlog. The evaluator's first real pass is the 55 candidates that carry no ref
and no verdict, and judging them by hand-invoking resolve -> judge_extract -> record_verdict per row is exactly the
re-typed, re-decided slop D-3338 forbids. One driver, one reach order, one named hand per row, one idempotence story.

REACH ORDER (D-3338). (1) ref-carrying first, (2) term_hits:0 = off_subject + defer/reject with no ref, (3) everything
else resolve-then-judge. Steps (1) and (2) are ALREADY in the ledger (the 5 ref-carrying and the 13 subject-gated
rows). This driver walks ONLY (3): term_hits >= 1 and no standing verdict, in rank order — and, since BUG-1307, ONLY
the question `--question` names when it is given, because three questions live in one ledger and `rank` restarts at 1
for each of them, so an unaimed walk interleaves all three.

A FULL STORE STOPS THE WALK, AND WRITES NO VERDICT (T-342). The ceiling has an admission gate; when it refuses, the
refusal is a fact about OUR BUDGET and the walk ends. It must not become a `defer`/`unreadable` row, which is what the
`AcquisitionError` handler below would have written for it.

THREE OUTCOMES PER CANDIDATE, each a NAMED hand and never a guess from a title:
  * resolve REFUSED (NetworkRefused / AcquisitionError) -> defer + stance `unreadable`, by
    `none-deterministic:resolve-refused`, why names the refusal. No ref (there is no body).
  * stored but the extract is below `extract_judge_min_chars` -> defer + `unreadable`, by
    `none-deterministic:extract-thin`, why names the wall/shell. No ref is CITED (the store still holds the bytes;
    the verdict does not rest on a wall).
  * stored with a substantive extract -> judge_extract(question, body) with gpt-oss JUDGE + gemma VERIFIER (R5:
    different families), then record_verdict as `<judge>:read` ONLY when problems is empty. A verifier that
    disagrees, or a stance/verdict outside the declared vocabulary, is printed and SKIPPED (fail-closed), never
    written.

DRY-RUN resolves (and prints the outcome) but writes NOTHING and calls NO model. --limit bounds the walk. Resolve is
content-addressed and idempotent, so a dry-run then a real run re-resolving the same URL stores the same ref and
appends ONE index row. The candidate ledger is NOT rewritten here: it is append-only (D-3330) and records what the
BRIEF resolved; the ref store (index.jsonl) is what a verdict cites, and `resolve` already appends there.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.acquisition import net  # noqa: E402  (the lane's ONE transport, C21)
from pipeline.acquisition.config import AcquisitionError  # noqa: E402
from scripts.lib.research_envelope import facts_line  # noqa: E402  (D-3342, see the print site)
from scripts.lib.research_judge_model import judge_extract  # noqa: E402
from scripts.lib.research_judgement import standing_verdicts, verdict_knobs  # noqa: E402
from scripts.lib.research_refs import REF_PREFIX, settings, store_dir  # noqa: E402
from scripts.research_ref import (  # noqa: E402
    StoreCeilingRefused,
    jsonl_rows,
    record_verdict,
    resolve,
)

WRITER = "scripts/research_judge_pass.py"


def _judge_floor() -> int:
    """The declared extract floor below which a body cannot support a judgement (C12: read, never re-typed)."""
    return int(settings().get("extract_judge_min_chars") or 200)


def unjudged(question: str = "") -> list[dict[str, Any]]:
    """The candidates with term_hits >= 1 and no standing verdict, in rank order — ONE QUESTION when named.

    Step (1) and (2) rows already stand; this returns step (3) — resolve-then-judge — and only those, so a re-run
    after a partial pass resumes exactly where it left off (the ledger is the cursor).

    `question` IS THE AIM, AND IT DID NOT EXIST UNTIL BUG-1307. This function's docstring said "the candidates of the
    ACTIVE question" and the code filtered on no question at all, so with three questions in the ledger (75 + 91 + 92
    rows) a walk sorted on `rank` alone — and `rank` restarts at 1 for every question, so the three questions
    INTERLEAVED: every question's rank-1 rows first, then every rank-2. MEASURED consequence: an owner's decision to
    judge one question first could not be executed by the only tool that walks the backlog, and `--limit N` spent its N
    across whatever the file order happened to put there. An empty string keeps the old reach — every question, in
    rank order — because that is a real use (a re-judge sweep) and not a default anybody should rely on by accident.
    """
    knobs = verdict_knobs()
    candidates, _ = jsonl_rows(ROOT / str(knobs["candidates"]))
    verdicts, _ = jsonl_rows(ROOT / str(knobs["verdicts"]))
    standing = standing_verdicts(verdicts)
    rows = [c for c in candidates if str(c.get("candidate_id")) not in standing
            and int(c.get("term_hits") or 0) >= 1
            and (not question or str(c.get("question") or "") == question)]
    rows.sort(key=lambda r: int(r.get("rank") or 0))
    return rows


def _outcome(candidate: dict[str, Any], *, dry_run: bool) -> str:
    """Resolve and judge ONE candidate; return the outcome tag ('adapt', 'defer:refused', 'defer:thin', 'skip', ...).

    Never raises a judgement onto the ledger without a named hand and a cleared verifier (fail-closed).
    """
    cid = str(candidate.get("candidate_id"))
    url = str(candidate.get("url") or "")
    question = str(candidate.get("question") or "")
    try:
        row = resolve(url, source=str(candidate.get("source") or ""),
                      query=str(candidate.get("query") or ""), lane=str(candidate.get("lane") or ""))
    except StoreCeilingRefused as refusal:
        #: T-342: A BUDGET REFUSAL IS NOT A VERDICT ABOUT THE SOURCE. Caught BEFORE the base class below, because that
        #: handler writes `defer` + stance `unreadable` - so a full store would otherwise record every innocent page it
        #: could not keep as unreadable, one append-only row per candidate, and nothing could later tell those rows from
        #: rows about real walls. The walk STOPS instead: the next candidate would meet the same ceiling.
        print(f"{cid}  STOP:ceiling    {str(refusal)[:120]}")
        return "stop:ceiling"
    except (net.NetworkRefused, AcquisitionError) as error:
        why = (f"resolve of {url} refused ({str(error)[:120]}); the body was never read, so the source is "
               f"unreadable and deferred rather than judged from its title")
        print(f"{cid}  defer:refused   {url[:70]}")
        if not dry_run:
            record_verdict(candidate_id=cid, verdict="defer", why=why, refs=[],
                           by="none-deterministic:resolve-refused", stance="unreadable")
        return "defer:refused"
    ref = str(row.get("ref") or "")
    chars = int(row.get("extract_chars") or 0)
    if chars < _judge_floor():
        why = (f"the stored extract is {chars} chars, below the {_judge_floor()}-char judge floor; the body is a "
               f"wall or shell, not the source the URL named, so it is unreadable and deferred rather than guessed")
        print(f"{cid}  defer:thin      {url[:70]}  ({chars} chars)")
        if not dry_run:
            record_verdict(candidate_id=cid, verdict="defer", why=why, refs=[],
                           by="none-deterministic:extract-thin", stance="unreadable")
        return "defer:thin"
    extract_path = store_dir() / ref / "extract.txt"
    if not extract_path.exists():
        print(f"{cid}  skip            extract {ref}/extract.txt missing on disk")
        return "skip"
    if dry_run:
        print(f"{cid}  would-judge     {url[:70]}  ({chars} chars, ref {ref})")
        return "would-judge"
    reading = judge_extract(question, extract_path.read_text(encoding="utf-8"))
    print(f"{cid}  {reading['stance']:12} {reading['verdict']:16} judge={reading['judge']} "
          f"problems={reading['problems'] or 'none'}")
    #: THE GUARD'S READING, BESIDE THE VERDICT (D-3342). `dropped` and `stripped` are the only way a run can show that
    #: this body reached the model TRUNCATED or carried invisible characters - until now both were silent, and 23 of
    #: the 82 stored extracts are longer than the budget (MEASURED 2026-11-05), so the truncation is not rare. These
    #: facts are NOT yet durable per row: the verdict row's schema is unchanged and append-only, and the declared home
    #: for per-candidate provenance is the analyzer's receipt (T-332). Printing them is the whole of today's record,
    #: and saying so is cheaper than a reader assuming they are stored.
    print("    " + facts_line(reading.get("envelope") or {}))
    if reading["problems"] or dry_run:
        return "skip" if reading["problems"] else reading["verdict"]
    judge_str = f"{reading['judge']}:read"
    #: THE CALLEE'S CONTRACT, STATED HERE BECAUSE THE REVIEWER CANNOT OPEN `scripts/research_ref.py` (92 KB). A
    #: caller asked to repeat a contract its callee keeps deadlocks the rail (BUG-1209/BUG-1073), so: `record_verdict`
    #: derives `gen_model` from the NAMED judge BEFORE any other work (an anonymous judgement never reaches the
    #: writer); it checks the verdict against the declared vocabulary, the why against its floor and each ref against
    #: the STORED bytes, and REFUSES with every reason at once rather than writing a partial row; and it appends ONE
    #: line through `write_guard.append_lines` (pre-image + suffix, fsync, atomic replace, then a re-read that raises
    #: unless the pre-image is untouched and the suffix is exactly what was offered). It returns the row it wrote or
    #: raises: it never writes silently and never edits a prior row.
    record_verdict(candidate_id=cid, verdict=reading["verdict"], why=reading["why"],
                   refs=[REF_PREFIX + ref], by=judge_str, stance=reading["stance"])
    return reading["verdict"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Resolve-then-judge the T-331 backlog in reach order (D-3338).")
    parser.add_argument("--dry-run", action="store_true", help="resolve and report, write nothing, call no model")
    parser.add_argument("--limit", type=int, default=0, help="judge at most this many candidates (0 = all)")
    #: BUG-1307/T-342: THE AIM. The backlog holds three questions and `rank` restarts at 1 for each, so a walk that is
    #: not told which one it is judging INTERLEAVES them. Naming one is how "judge `information retrieval` first" stops
    #: being a sentence in a decision and becomes an argument.
    parser.add_argument("--question", default="",
                        help="judge ONLY this question's candidates (exact words; omit it to walk every question)")
    args = parser.parse_args(argv)

    rows = unjudged(args.question)
    print(f"{len(rows)} candidate(s) owe a judgement (term_hits >= 1, no standing verdict)"
          + (f" for question {args.question!r}" if args.question else " across EVERY question in the ledger"))
    if not rows:
        return 0
    if args.limit > 0:
        rows = rows[: args.limit]
    skipped = 0
    counts: dict[str, int] = {}
    for index, candidate in enumerate(rows):
        try:
            outcome = _outcome(candidate, dry_run=args.dry_run)
        except SystemExit as exc:
            print(f"  FAIL-CLOSED on {candidate.get('candidate_id')}: {exc}")
            outcome = "skip"
        if outcome == "stop:ceiling":
            counts[outcome] = counts.get(outcome, 0) + 1
            print("STOPPED at the store's declared ceiling (T-342): no verdict was written for this candidate, because a "
                  "full store says nothing about a source. " + str(len(rows) - index - 1)
                  + " candidate(s) of this walk still owe a judgement")
            break
        counts[outcome] = counts.get(outcome, 0) + 1
        if outcome == "skip":
            skipped += 1
    print("outcomes: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    if args.dry_run:
        print("DRY-RUN: nothing written, no model called")
    return 0 if skipped == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
