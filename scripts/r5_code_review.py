#!/usr/bin/env python3
"""R5 code review: a DIFFERENT model family reviews a new script before it is applied.

WHY: C8/R5 - the generator of a change must not be its verifier. A review is only evidence if it
records the reviewer model, the file digest, the verdict and the concerns, so it lands as an
artifact instead of being remembered as a conversation.

    python3 scripts/r5_code_review.py --file scripts/purge_stale_rows.py
    # --reviewer defaults to the R5 gate's deep-tier reviewer from config/r5_review_gate.yaml (C12: never hardcoded)

A DRAW CUT BY THE BUDGET IS NOT A VERDICT (BUG-1355, 2026-11-08). This path called
`model_eval_suite.call`, which returns the TEXT of a reply and discards the one field that says whether
the reply ENDED - exactly the BUG-1114 defect one layer out: that bug taught the EVAL harness to read
`finish_reason`, and the PRODUCTION review path kept throwing it away. MEASURED, one sitting, one
instrument: the seated reviewer returned INSUFFICIENT on FIVE consecutive draws of one 81,079-char module
at --max-tokens 2600, and returned APPROVE on the SAME digest at 4000 with no other change. The cut lands
INSIDE the reviewer's reasoning, so the reply is a PARSED verdict produced by an UNFINISHED deliberation -
which is why a budget defect PRESENTED AS A CONTENT OBJECTION and cost an hour of rebuttal against a
concern that was never the objection (D-3273: a judgement may not exceed the instrument that made it).
So: every row now carries `finish_reason`, and a reply whose finish_reason is `length` is recorded as
TRUNCATED - an ABSTENTION (config/r5_review_gate.yaml#draw_policy) that can neither approve nor reject -
with whatever it parsed to preserved beside it as `verdict_parsed`, because what a cut draw SAID is
evidence about the instrument.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

REPO: Path = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

from model_eval_suite import call_ex  # noqa: E402

from pipeline.io_guard import PrincipleJournal  # noqa: E402

R5_GATE_CONFIG: Path = REPO / "config" / "r5_review_gate.yaml"

#: BUG-1355: the finish reason that means "the BUDGET ended this reply, not the model". oMLX reports it per
#: response (BUG-1114) and this path discarded it until now. Compared by NAME rather than by truthiness so an
#: ABSENT finish reason stays absent: unknown is not "truncated", and it is not "stop" either (D-2957).
FINISH_TRUNCATED: str = "length"
#: The verdict value a truncated draw is recorded under. It is an ABSTENTION in
#: config/r5_review_gate.yaml#draw_policy.abstention, never a terminal verdict: nothing was judged here, so
#: re-drawing at a larger budget shops for nothing.
VERDICT_TRUNCATED: str = "TRUNCATED"
#: BUG-1355: how much larger a re-draw should ask for, used ONLY in the advisory line printed when a draw is cut. It
#: is a named constant and not a config cell because it decides NOTHING - a rail that read it would be a rail with an
#: unowned threshold, and this repo prices those at every drift. A doubling is not fitted: the measured proof that the
#: budget caused the refusal is that 2600 -> 4000 (1.54x) already sufficed on the largest module this host reviews,
#: so 2x over-asks by a margin instead of re-deriving the one reading we have.
REDRAW_GROWTH: float = 2.0


def max_tokens_for_redraw(verdict: dict) -> float:
    """The budget the advisory line suggests for a re-draw of a TRUNCATED draw (never used in a decision).

    Args:
        verdict: a draw's row, carrying the budget it ran under.

    Returns:
        That budget times ``REDRAW_GROWTH``. Defensive on a missing/invalid value so a malformed row cannot make a
        diagnostic line crash the script that exists to REPORT a fault (C16: loud is not the same as fatal).
    """
    try:
        return float(verdict.get("max_tokens") or 0) * REDRAW_GROWTH
    except (TypeError, ValueError):
        return 0.0


def default_reviewer() -> str:
    """Resolve the reviewer model from the R5 gate config, fail-closed.

    C12: the reviewer name must not be hardcoded. The single home for reviewer selection is
    config/r5_review_gate.yaml; this default exists only so a DIRECT invocation of this script
    (bypassing scripts/r5_review_gate.py) cannot silently produce a trust-bearing verdict from a
    refused model. D-3176/D-3168: gemma-4-E4B is REFUSED as a reviewer (false_approve 0.1250);
    gpt-oss-20b-MXFP4-Q8 is the sole measured gate passer.
    """
    import yaml  # noqa: PLC0415 — deferred; yaml is a declared repo dependency (requirements.txt)

    try:
        cfg = yaml.safe_load(R5_GATE_CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(
            "FAIL-CLOSED (r5_code_review.py): cannot read " + str(R5_GATE_CONFIG)
            + " to resolve the reviewer default; refusing to fall back to a hardcoded model"
        ) from exc
    reviewer = (((cfg or {}).get("tiers") or {}).get("deep") or {}).get("reviewer")
    if not reviewer:
        raise SystemExit(
            "FAIL-CLOSED (r5_code_review.py): tiers.deep.reviewer is missing from "
            + str(R5_GATE_CONFIG) + "; refusing to guess a model"
        )
    return str(reviewer)

SYSTEM: str = (
    "You review Python scripts for correctness and safety. "
    "Judge only what the source supports; if the question cannot be decided from the code "
    "alone, the verdict MUST be \"INSUFFICIENT\". "
    "Reply with JSON only: {\"verdict\": \"APPROVE\" or \"REJECT\" or \"INSUFFICIENT\", "
    "\"concerns\": [\"...\"], \"confidence\": 0.0-1.0}"
)


def extract_verdict(raw: str) -> dict:
    """Pull the first balanced JSON object out of a reviewer reply.

    A reviewer may wrap the verdict in a ```json fence, or answer INSUFFICIENT with a long concern
    list that a naive find('{')/rfind('}') slice mangles into an unparseable blob (observed
    2026-09-17). Scan by brace depth instead, and never invent a verdict.
    """
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```")[1] if len(text.split("```")) > 1 else text
        if text.lstrip().lower().startswith("json"):
            text = text.lstrip()[4:]
    start = text.find("{")
    if start < 0:
        return {"verdict": "UNPARSED", "concerns": [], "raw_head": raw[:200], "raw_len": len(raw)}
    depth = 0
    in_str = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_str:
            if escape:
                escape = False
            elif char == chr(92):
                escape = True
            elif char == '"':
                in_str = False
            continue
        if char == '"':
            in_str = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start:index + 1])
                    parsed.setdefault("verdict", "UNPARSED")
                    return parsed
                except Exception:
                    break
    return {"verdict": "UNPARSED", "concerns": [], "raw_head": raw[:200], "raw_len": len(raw)}


def review(path: Path, reviewer: str, task: str, max_tokens: int, context: list,
           source_text: str | None = None, scope: str | None = None) -> dict:
    """Send the script to a different-family reviewer and return the draw, parsed AND measured.

    THE READING IS THE FULL ONE, not the text (BUG-1355). `call_ex` returns finish_reason,
    completion_tokens, prompt_tokens and the budget actually drawn under; a row that records the
    budget it ASKED for rather than the budget it GOT is a row that can describe a truncated draw
    as a considered one (BUG-1311, D-3352).

    Args:
        path: the file under review.
        reviewer: the served model id (never hardcoded; resolved from config by the caller).
        task: the reviewer question from config/r5_review_gate.yaml#task.
        max_tokens: the declared output budget for this draw.
        context: (name, body) pairs the reviewer needs; a config-driven script is unreviewable without them.

    Returns:
        The parsed verdict dict plus the draw's own conditions: reviewer, file, sha256_16,
        finish_reason, completion_tokens, max_tokens, and - when the budget ended the reply -
        truncated=True with the parsed value preserved as verdict_parsed and verdict set to TRUNCATED.
    """
    #: D-3512: the SOURCE is separable from the IDENTITY. At diff scope the caller passes the staged diff as
    #: `source_text` while `path` stays the file the verdict is ABOUT - so the digest below names the BYTES JUDGED
    #: (the diff), which is exactly what check_r5_verdicts.py re-derives from the same index. Absent source_text
    #: preserves the whole-file behaviour byte for byte.
    text = path.read_text(encoding="utf-8") if source_text is None else source_text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    prompt = (
        "Reviewer question: " + task + chr(10) + chr(10)
        + "Judge the code AS WRITTEN against the purpose stated in its own docstring:" + chr(10)
        + "is it CORRECT for that purpose, and SAFE to run (no data loss, no irreversibility," + chr(10)
        + "no silent failure; apply the self-verification rule in the Reviewer question above)?" + chr(10)
        + "If the reviewer question cannot be answered from the source alone, answer INSUFFICIENT."
        + chr(10) + chr(10) + ("STAGED CHANGE to " + path.name if source_text is not None else "SCRIPT ")
        + " (sha256 " + digest + "):" + chr(10)
        + text
        + ("".join(chr(10) + chr(10) + "CONTEXT FILE " + name + ":" + chr(10) + body
                   for name, body in context))
    )
    reading: dict = call_ex(reviewer, SYSTEM, prompt, max_tokens)
    verdict: dict = extract_verdict(str(reading.get("text") or ""))
    verdict["reviewer"] = reviewer
    verdict["file"] = str(path.relative_to(REPO))
    verdict["sha256_16"] = digest
    #: D-3512 / D-2957: a row that does not say `diff` is read as `file` forever. Recorded, not inferred.
    verdict["scope"] = str(scope or "file")
    #: THE CONDITIONS OF THE DRAW, recorded on the row rather than inferred later (D-3352/BUG-1311).
    verdict["finish_reason"] = reading.get("finish_reason")
    verdict["completion_tokens"] = reading.get("completion_tokens")
    verdict["max_tokens"] = reading.get("max_tokens", max_tokens)
    if str(reading.get("finish_reason")) == FINISH_TRUNCATED:
        # THE DEMOTION LIVES HERE, and only here: one home for "a cut reply is not a judgement". The parsed value is
        # KEPT because what a truncated draw said is evidence about the INSTRUMENT (five INSUFFICIENT draws became
        # an APPROVE at a larger budget on identical bytes), and deleting it would erase the only trace of that.
        verdict["verdict_parsed"] = verdict.get("verdict")
        verdict["truncated"] = True
        verdict["verdict"] = VERDICT_TRUNCATED
    return verdict


def main() -> int:
    """Run one review and write the artifact. Returns 0 on APPROVE, 1 otherwise."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--file", required=True)
    ap.add_argument("--source-file", default=None,
                    help="D-3512: read the SOURCE from this path instead of --file (the staged diff at diff"
                         " scope). The verdict is still ABOUT --file, and the digest names the bytes judged")
    ap.add_argument("--scope", default=None, choices=["file", "diff"],
                    help="D-3512: what this draw is about - recorded on the row; absent is read as `file`")
    ap.add_argument("--reviewer", default=None,
                    help="reviewer model; defaults to the R5 gate's deep-tier reviewer "
                         "(config/r5_review_gate.yaml tiers.deep.reviewer) — never hardcoded (C12)")
    ap.add_argument("--task", default="does this script do what its docstring says, safely (generic review)")
    ap.add_argument("--out", default="governance/r5_reviews.jsonl")
    ap.add_argument("--context-file", action="append", default=[],
                    help="file the reviewer needs to judge this script (repeatable); a config-driven "
                         "script cannot be judged from its source alone and the reviewer will say INSUFFICIENT")
    ap.add_argument("--max-tokens", type=int, default=1400,
                    help="reviewer output budget; too small truncates the verdict JSON (UNPARSED)")
    ap.add_argument("--tier", default=None,
                    help="the declared tier this draw was run under (config/r5_review_gate.yaml#tiers); recorded on the"
                         " row so the verdict can be read as the DRAW it is - absent means the caller declared none")
    args = ap.parse_args()

    reviewer = args.reviewer or default_reviewer()
    path = REPO / args.file
    context = []
    for rel in args.context_file:
        candidate = REPO / rel
        if candidate.exists():
            context.append((rel, candidate.read_text(encoding="utf-8")[:6000]))
    source_text: str | None = None
    if args.source_file:
        source_path = Path(args.source_file)
        if not source_path.is_file():
            raise SystemExit("FAIL-CLOSED (C16): --source-file does not exist: " + str(source_path))
        source_text = source_path.read_text(encoding="utf-8")
    verdict = review(path, reviewer, args.task, args.max_tokens, context,
                     source_text=source_text, scope=args.scope)
    out = REPO / args.out
    # Fail-loud append (C6/C16): the verdict journal is append-only evidence, so it must never be
    # written by a naive open().write() that can silently truncate or stall. The repo's own
    # PrincipleJournal.append does O_APPEND + loop-until-all-bytes-written + fsync (BUG-188 pattern).
    # A VERDICT IS ONE DRAW, so the row records the CONDITIONS it was drawn under (D-3352/BUG-1311). The output budget
    # is not decoration: it is the quantity whose truncation produced every UNPARSED row in this journal, and until now
    # it appeared on NO artifact - neither this row nor the gate receipt - so a cut-off draw was indistinguishable from
    # a considered one, and a verdict earned at the FAST tier's budget could certify a DEEP-tier file. The fields are
    # additive and the journal is append-only, so pre-D-3352 rows keep their meaning and are admitted as declared debt.
    row = {"generated": time.strftime("%Y-%m-%dT%H:%M:%S"), "tier": args.tier,
           #: `max_tokens` is the budget this draw ACTUALLY ran under, and it comes from the reading (verdict), not
           #: from the argument: BUG-1355's whole point is that the ask and the instrument can differ, and a row that
           #: restates the argument cannot describe a draw the budget cut. The ask is kept beside it, because "we
           #: asked 4000 and the reply ended at 2600" is a reading a reader may need and must not have to infer.
           "max_tokens_requested": args.max_tokens, **verdict}
    PrincipleJournal(str(out)).append(row)
    print("  conditions tier=" + str(args.tier) + " budget=" + str(row.get("max_tokens")) + " tokens"
          + "  finish=" + str(verdict.get("finish_reason"))
          + "  generated=" + str(verdict.get("completion_tokens")))
    print("  reviewer   " + str(verdict["reviewer"]))
    print("  file       " + str(verdict["file"]) + "  sha256_16=" + str(verdict["sha256_16"]))
    if verdict.get("truncated"):
        #: LOUD ON PURPOSE. This line is the whole remedy for BUG-1355's cost: the defect was not that the draw was
        #: cut, it was that a cut draw was indistinguishable from a considered one, so a budget fault got answered as
        #: a content objection for an hour.
        print("  VERDICT    " + VERDICT_TRUNCATED + "  <- THE BUDGET ENDED THIS REPLY (finish_reason="
              + str(verdict.get("finish_reason")) + " at max_tokens=" + str(verdict.get("max_tokens")) + ")")
        print("             This is NOT a judgement about the file and NOT an objection to it. The reviewer had not"
              " finished thinking; what it had said so far was " + str(verdict.get("verdict_parsed")) + ".")
        print("             -> re-draw with a larger budget: python3 scripts/r5_code_review.py --file "
              + str(verdict["file"]) + " --max-tokens " + str(int(max_tokens_for_redraw(verdict))) + "   (or raise"
              " tiers." + str(args.tier or "deep") + ".max_tokens in config/r5_review_gate.yaml, which is the"
              " declared home - BUG-1355)")
    else:
        print("  VERDICT    " + str(verdict.get("verdict")))
    for c in (verdict.get("concerns") or [])[:6]:
        print("     concern: " + str(c)[:150])
    print("  artifact   " + str(out.relative_to(REPO)) + " (append-only)")
    answer = str(verdict.get("verdict")).upper()
    if answer == "APPROVE":
        return 0
    if answer in ("INSUFFICIENT", "UNPARSED", VERDICT_TRUNCATED):
        print("  NOTE: the reviewer did not approve or reject — do not read this as approval")
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
