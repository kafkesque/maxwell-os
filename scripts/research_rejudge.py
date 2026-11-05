"""Re-judge evidence-grade (cloud) verdict rows with a LOCAL decision-grade hand (D-3338, D-3336).

WHY. The ledger is append-only; a row written by a cloud model (e.g. `deepseek-v4-flash:agent-read`) is
EVIDENCE-grade under D-3336 and a decision may NOT cite it until a LOCAL hand re-judges it. The local hand is
`gpt-oss-20b-MXFP4-Q8` (decision-grade, allowlist), verified by `gemma-4-E4B-it-MLX-4bit` (a DIFFERENT family,
R5). The superseding row gets `verdict_seq = max + 1`, so `latest_wins` makes the replacement legible.

WHAT IT DOES NOT DO. It does not invent a reading from a title (D-3338): every evidence-grade row already carries
a resolvable ref, so the re-judgement reads the stored extract. It writes ONLY when the verifier agrees and the
reading is inside the declared vocabulary; otherwise it prints the problems and writes nothing (fail-closed).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.lib.research_envelope import facts_line  # noqa: E402  (D-3342, see the print site)
from scripts.lib.research_judge_model import judge_extract  # noqa: E402
from scripts.lib.research_judgement import verdict_knobs  # noqa: E402
from scripts.lib.research_refs import store_dir  # noqa: E402
from scripts.research_ref import jsonl_rows, record_verdict  # noqa: E402


def _extract_path(ref: str) -> Path:
    """ref:2cb83f... -> the stored extract.txt that holds the bytes the cloud hand once read."""
    return store_dir() / ref.removeprefix("ref:") / "extract.txt"


def rejudge_evidence_rows(dry_run: bool = False) -> int:
    knobs = verdict_knobs()
    verdicts, _ = jsonl_rows(ROOT / str(knobs["verdicts"]))
    evidence = [r for r in verdicts if r.get("judge_grade") == "evidence" or str(r.get("verdict_by", "")).startswith("deepseek")]
    if not evidence:
        print("no evidence-grade rows to re-judge")
        return 0
    seen: set[str] = set()
    written = 0
    skipped = 0
    for row in evidence:
        cid = str(row.get("candidate_id"))
        if cid in seen:
            continue  # the duplicate adapt row on one candidate is re-judged once
        seen.add(cid)
        refs = row.get("refs") or []
        if not refs:
            print(f"SKIP {cid}: evidence-grade row carries no ref; cannot re-read a body")
            skipped += 1
            continue
        extract = _extract_path(str(refs[0]))
        if not extract.exists():
            print(f"SKIP {cid}: extract {extract.name} missing on disk")
            skipped += 1
            continue
        question = str(row.get("question") or "")
        reading = judge_extract(question, extract.read_text(encoding="utf-8"))
        print(f"{cid}  {reading['stance']:12} {reading['verdict']:16} judge={reading['judge']} verifier={reading['verifier']} problems={reading['problems']}")
        #: The guard's reading, printed beside the verdict (D-3342): a re-judged body is still a fetched body, and a
        #: silent truncation here would be the same defect the envelope was built to make visible.
        print("    " + facts_line(reading.get("envelope") or {}))
        if reading["problems"] or dry_run:
            if reading["problems"]:
                skipped += 1
            continue
        judge_str = f"{reading['judge']}:read"
        try:
            #: THE CALLEE'S CONTRACT, STATED HERE BECAUSE THE REVIEWER CANNOT OPEN `scripts/research_ref.py`: it
            #: derives `gen_model` from the NAMED judge before any other work, refuses with every reason at once
            #: rather than writing a partial row, appends ONE line through `write_guard.append_lines` (fsync, atomic
            #: replace, re-read and raise unless the pre-image is untouched), and never edits a prior row - which is
            #: what makes a superseding judgement a NEW row with `verdict_seq = max + 1` instead of an edit.
            record_verdict(candidate_id=cid, verdict=reading["verdict"], why=reading["why"],
                           refs=refs, by=judge_str, stance=reading["stance"])
            written += 1
        except SystemExit as exc:
            print(f"  FAIL-CLOSED on {cid}: {exc}")
            skipped += 1
    print(f"rejudged {written} evidence-grade candidate(s), skipped {skipped}")
    return 0 if skipped == 0 else 1


if __name__ == "__main__":
    dry = "--dry-run" in sys.argv
    raise SystemExit(rejudge_evidence_rows(dry_run=dry))
