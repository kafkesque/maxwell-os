#!/usr/bin/env python3
"""research_analyzer.py - THE THIRD ROLE: a question becomes an EVIDENCE TABLE and ONE CITED READING (D-3343/T-332).

WHY THIS EXISTS, AND WHY IT IS MOSTLY ARITHMETIC. The lane has three roles. The researcher enumerates and resolves
(`research-brief`), the evaluator judges one body against one question (`research-verdict`), and nothing joined a
question to a READING - so every consumer re-assembled the same judgement set by hand and no reading was ever
reproducible. The join is not a prompt: the candidate ledger already carries how many engines offered a page and how
many of the question's terms it names, the verdict ledger already carries both axes (stance, verdict) with the
standing judgement per candidate, and the store holds the bodies. What was missing was the RULE that turns those rows
into one ranked table.

SO THE WORK IS SPLIT, AND THE SPLIT IS THE DESIGN.
  * THE EVIDENCE SCORE IS A DECLARED RULE, never a model's opinion: a weighted mean over three MEASURED components
    (semantic cosine against the question using the pipeline's own declared embedder, lexical term hits, and engine
    consensus), normalised over the components a row actually HAS, with a junk/uncitable marking driven by the
    evaluator's stance. Every number in it is recomputable from stored rows by a reader who trusts nothing here.
  * THE MODEL'S ONLY JOB IS THE SENTENCE. It is shown the TABLE and nothing else - no page bodies, no `why` prose -
    and it writes a reading that must cite `cand:<id>` and `ref:<hex>` tokens which the table carries. That is
    enforced mechanically, not requested politely: unknown ids, URLs, too few citations and an over-long reading are
    all REFUSALS, and a second model family must agree the reading follows from the table before a row is written.

WHY THE TABLE IS FENCED. Titles travel from the open web into the table, so the table is untrusted text and reaches a
model through the same envelope as a body (`research_envelope`, D-3342) - one boundary for every untrusted prompt in
the lane rather than a second bespoke one here.

WHAT THIS DOES NOT DO. It does not judge (the evaluator does), does not fetch or resolve (the researcher does), and
does not summarise the open web: a reading cites candidate rows, and a citation is a claim about a stored row. It also
does not decide what matters - a reading is evidence for a decision, never one itself.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.ollama_embed import batch_embed  # noqa: E402  (the declared embedder transport, C21)
from pipeline.pipeline_paths import EMBED_MODEL  # noqa: E402  (C12: the embedder's one home)
from scripts.lib import research_envelope, write_guard  # noqa: E402
from scripts.lib.research_judge_model import (  # noqa: E402
    JUDGE_MODEL,
    VERIFIER_MODEL,
    ask_meta,
    parse_json,
)
from scripts.lib.research_judgement import (  # noqa: E402
    body_ref,
    brief_knobs,
    brief_time_gap,
    judge_parts,
    standing_verdicts,
    verdict_knobs,
)
from scripts.lib.research_refs import held_bytes, index_by_url, settings, store_dir  # noqa: E402
from scripts.research_ref import get_git_commit, jsonl_rows  # noqa: E402

WRITER = "scripts/research_analyzer.py"

#: The declared block, key by key. A missing key is REFUSED rather than defaulted: a score whose weights are a code
#: default is a rule nobody can find, and a reading computed under one is not reproducible by anyone else (C12).
REQUIRED_KEYS: tuple[str, ...] = ("receipt", "rows_max", "score", "reading")
REQUIRED_SCORE_KEYS: tuple[str, ...] = ("weights", "lexical_full_hits", "consensus_full_doors", "semantic_floor",
                                        "junk_stances", "uncitable_stances")
REQUIRED_READING_KEYS: tuple[str, ...] = ("budget_chars", "min_citations", "max_reading_chars",
                                        "analyst_max_tokens", "verifier_max_tokens")

#: The citation grammar, and it is the ONLY thing a reading may point at. `cand:` is a candidate ledger row and
#: `ref:` is a stored body; both are checkable. A URL in a reading is REFUSED, because a link is what a summary looks
#: like when it wants to pass for a citation.
CAND_RE = re.compile(r"cand:([0-9a-f]{16})")
REF_RE = re.compile(r"ref:([0-9a-f]{16})")
URL_RE = re.compile(r"https?://\S", re.IGNORECASE)

ANALYST_SYSTEM = (
    "You are the ANALYZER of a market-research lane. You are given a QUESTION and an EVIDENCE TABLE of candidate rows "
    "that a deterministic scorer has already ranked. Each row carries: cand:<id> (its identity), ref:<hex> (the stored "
    "body, or empty), lane, source, doors (how many engines offered it), terms (how many of the question's terms it "
    "names), sem (semantic similarity to the question, or 'absent'), score, stance/verdict (a judge's standing "
    "judgement, or 'unjudged'), junk (true when the stance is off-subject or unreadable), and a TITLE.\n"
    "Write the READING the table supports, as JSON ONLY, no prose and no markdown fence:\n"
    '  {"reading": "<the reading, plain text>", "counts": {"cite": <n>, "junk": <n>, "unjudged": <n>}}\n'
    "RULES, and they are checked mechanically after you answer:\n"
    "  * EVERY claim must cite its row inline as cand:<id>. Your reading must carry at least the declared minimum of "
    "DISTINCT cand: ids. Never invent an id and never write a URL.\n"
    "  * A row marked junk=true may NOT be cited as support, and a row whose stance is 'unreadable' may not be cited "
    "at all: nothing was read of it. You may MENTION how many such rows there were via the counts.\n"
    "  * A row marked unjudged=yes has NOT been judged; you may cite it, but you must say it is unjudged.\n"
    "  * Say what the table supports and what it does NOT support. A reading that claims more than the rows carry is "
    "the defect this whole lane exists to prevent.\n"
    "  * NEVER restate a COUNT in the reading - not how many rows are junk, unjudged or cited. A count has ONE home, "
    "the receipt's `counts_measured`, computed from the table; a number written into the prose is a second home that "
    "nothing recomputes, and the two can only drift (BUG-588's class in a reading's clothing).\n"
    "  * Be short. Aim for a paragraph, at most the declared character ceiling.\n"
    + research_envelope.system_law()
)

VERIFIER_SYSTEM = (
    "You are the VERIFIER of an analyzer's READING. You are given the QUESTION, the EVIDENCE TABLE, and the reading "
    "the analyzer wrote from it. Decide whether the reading is SUPPORTED BY THE TABLE and follows its rules. Answer "
    'JSON ONLY, no prose: {"agree": true|false, "reason": "<short reason>"}. Disagree when the reading cites a row the '
    "table does not carry, draws a conclusion the rows do not support, cites a junk or unreadable row as support, or "
    "claims more than the table measures. Do NOT disagree merely because you would have written it differently.\n"
    + research_envelope.system_law()
)


def declared() -> dict[str, Any]:
    """The analyzer's declared rule, refused when a key is absent (C12/C16)."""
    block = settings().get("analysis")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.analysis is not declared "
                         "- a score whose weights are a code default is a rule nobody can find (C12)")
    for key in REQUIRED_KEYS:
        if key not in block:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): research_ref.analysis." + key + " is absent")
    for key in REQUIRED_SCORE_KEYS:
        if key not in block["score"]:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): research_ref.analysis.score." + key + " is absent")
    for key in REQUIRED_READING_KEYS:
        if key not in block["reading"]:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): research_ref.analysis.reading." + key + " is absent")
    return dict(block)


def _ledger(relative: str) -> tuple[list[dict[str, Any]], int]:
    """Read one JSONL ledger; an absent ledger is an EMPTY one here, and the caller counts it (a deleted evidence base
    and a fully analysed lane must never read the same - the verdict_state lesson)."""
    path = ROOT / relative
    if not path.exists():
        return [], 0
    return jsonl_rows(path)


def cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity, and ZERO-LENGTH IS REFUSED rather than answered: a failed embedding comes back as a zero
    vector, and scoring it 0.0 would report our own failure as the row's irrelevance (the D-2196 quarantine rule).
    """
    if len(a) != len(b) or not a:
        raise ValueError("vectors differ in length or are empty: " + str(len(a)) + " vs " + str(len(b)))
    if not any(a) or not any(b):
        raise ValueError("a zero vector is a FAILED embedding, never an unrelated document")
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb)


def score_of(parts: dict[str, float | None], weights: dict[str, float]) -> tuple[float | None, list[str], float]:
    """The evidence score, its measured components, and its COVERAGE.

    AN ABSENT COMPONENT IS NOT ZERO, AND IT IS NOT FREE EITHER (D-2957 + the defect this rule was corrected for).
    The first version of this function RENORMALISED over the components a row had, and the first real table showed
    why that is wrong: a candidate nobody had read scored 0.697 on its title alone while a candidate with a stored
    body scored 0.655, because an unmeasured semantic component simply left the mean to the two cheap ones. A row we
    have NOT read is weaker evidence for a reading than one we have, so an absent component contributes nothing to
    the numerator and KEEPS its weight in the denominator - absence of evidence counts as absence of evidence, never
    as quality zero and never as quality one. `coverage` is returned beside the score and printed in the table, so a
    reader can always tell a weak row from an UNREAD one.

    With nothing measured the score is None - not 0.0, which would rank a total failure of measurement beside a
    genuinely irrelevant page.
    """
    total = sum(weights.values())
    if total <= 0:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the declared weights sum to zero")
    measured = [name for name, value in parts.items() if value is not None]
    if not measured:
        return None, [], 0.0
    score = sum(float(parts[name]) * weights[name] for name in measured) / total
    return score, measured, sum(weights[name] for name in measured) / total


def _title(text: Any) -> str:
    """A title on ONE line: the table's whole value is that one row is one row, and a title carrying a newline (or a
    fence) would let a page write table rows of its own."""
    return re.sub(r"\s+", " ", str(text or "")).strip()[:160]


def _grade(row: dict[str, Any], knobs: dict[str, Any]) -> tuple[str, str]:
    """The judge's kind and grade, DERIVED when the stored field is absent (T-332's own evidence: 13 pre-D-3336 rows
    carry neither, and the values are derivable from the judge's name by the rule that already governs new rows)."""
    by = str(row.get("verdict_by") or "")
    if row.get("judge_kind") and row.get("judge_grade"):
        return str(row["judge_kind"]), str(row["judge_grade"])
    try:
        kind, grade, _ = judge_parts(by, knobs)
        return kind, grade
    except SystemExit:
        return "unknown", "unknown"


def body_text(path: Path) -> str:
    """One extracted body as text, decoded STRICTLY (BUG-1328).

    A body is SCORED here (lexical full hits, consensus doors, citation stance), so a repaired byte would move a
    RATE without changing a line anyone reads: `errors="replace"` turns an undecodable byte into U+FFFD and the
    scoring proceeds over text that no longer exists. An artifact that cannot be decoded cannot support a
    measurement, so it REFUSES BY NAME (C16; the artifact-encoding rule, D-2644). MEASURED 2026-11-07: all 117
    bodies in this repository's store decode as UTF-8, so the refusal is inert on today's corpus and protects the
    next one - which is the only shape a new refusal is allowed to take here.

    Args:
        path: the artifact the store index resolved to.

    Returns:
        The body text, exactly as stored.
    """
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(
            "REFUSED (BUG-1328): " + str(path) + " carries bytes that are not UTF-8 at offset " + str(exc.start)
            + " - a body is SCORED here, so a repaired byte would move a rate silently; re-extract the artifact or"
            " declare its encoding in config/reconciliation.yaml") from exc


def _semantic(question: str, texts: list[str]) -> list[float | None]:
    """Cosine of each extract against the question, using the pipeline's DECLARED embedder.

    Absent (`None`) is returned for a row with no text, for a failed embedding (a zero vector), and for anything whose
    similarity falls below the declared floor - the floor is the declared null, because bge-m3 places unrelated prose
    well above zero and an unanchored scale would let noise score.
    """
    if not texts:
        return []
    vectors = batch_embed([question] + texts)
    if len(vectors) != len(texts) + 1:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the embedder returned " + str(len(vectors)) + " vector(s) for "
                         + str(len(texts) + 1) + " input(s) - a misaligned batch would score every row against its "
                           "neighbour's meaning")
    floor = float(declared()["score"]["semantic_floor"])
    out: list[float | None] = []
    for vector in vectors[1:]:
        try:
            value = cosine(vectors[0], vector) if any(vector) else None
        except ValueError:
            value = None
        out.append(value if value is not None and value >= floor else None)
    return out


def evidence_rows(question: str, *, semantic: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The EVIDENCE TABLE for one question: deterministic ranking over stored rows, zero model calls for the join.

    Rows are NEVER dropped: a junk or unreadable candidate stays in the table, flagged, because dropping it is how a
    lane reports a clean corpus it did not have (BUG-1275's other direction). What the ranking does is decide the
    ORDER, and `rows_max` decides how many a reading may be shown.
    """
    block = declared()
    score_cfg = block["score"]
    knobs = verdict_knobs()
    candidates, cand_bad = _ledger(str(knobs["candidates"]))
    verdicts, verd_bad = _ledger(str(knobs["verdicts"]))
    mine = [row for row in candidates if str(row.get("question") or "") == question]
    if not mine:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): no candidate row carries the question " + repr(question)
                         + " - an empty table is a finding about the BRIEF, never a reading about the world")
    standing = standing_verdicts(verdicts)
    store = store_dir()
    #: THE BODY'S HOME IS NOT THE CANDIDATE ROW, AND THIS MODULE DOES NOT OWN THE RULE ANY MORE (D-3344/T-333). The
    #: three legs live in `research_judgement.body_ref` - the candidate row's brief-time `ref`, the standing verdict's
    #: `refs[0]`, and the store index matched on the canonical url - because the same question is asked by the retention
    #: reader and by any future pruner. MEASURED 2026-11-05 over 167 rows: leg 1 answers 7, leg 2 answers 50, leg 3
    #: answers 54, and 4 rows are answered ONLY by leg 3. A private fallback here (what this line used to be) is a rule
    #: with one reader, which is how a fallback becomes the design.
    by_url = index_by_url()
    resolved: list[str] = []
    bodies: list[str] = []
    for row in mine:
        ref = body_ref(row, standing.get(str(row.get("candidate_id") or "")), by_url,
                       exists=lambda digest: (store / digest / "extract.txt").exists())
        digest = ref.removeprefix("ref:")
        extract = store / digest / "extract.txt"
        resolved.append(ref if digest else "")
        bodies.append(body_text(extract) if digest else "")
    sem = _semantic(question, [body for body in bodies if body]) if semantic else []
    sem_iter = iter(sem)
    lexical_full = int(score_cfg["lexical_full_hits"])
    consensus_full = int(score_cfg["consensus_full_doors"])
    weights = {name: float(value) for name, value in score_cfg["weights"].items()}
    junk_stances = {str(word) for word in score_cfg["junk_stances"]}
    uncitable = {str(word) for word in score_cfg["uncitable_stances"]}
    rows: list[dict[str, Any]] = []
    for row, body, ref in zip(mine, bodies, resolved, strict=True):
        verdict = standing.get(str(row.get("candidate_id") or ""))
        stance = str(verdict.get("stance") or "") if verdict else ""
        grade = _grade(verdict, knobs) if verdict else ("", "")
        parts: dict[str, float | None] = {
            "lexical": min(1.0, float(row.get("term_hits") or 0) / lexical_full) if lexical_full else None,
            "engine_consensus": (min(1.0, float(row.get("offered_by_doors") or 0) / consensus_full)
                                 if consensus_full else None),
            "semantic": next(sem_iter) if body and semantic else None,
        }
        score, measured, coverage = score_of(parts, weights)
        rows.append({
            "candidate_id": str(row.get("candidate_id") or ""),
            "ref": ref,
            "lane": str(row.get("lane") or ""),
            "source": str(row.get("source") or ""),
            "title": _title(row.get("title")),
            "doors": int(row.get("offered_by_doors") or 0),
            "terms": int(row.get("term_hits") or 0),
            "semantic": parts["semantic"],
            "score": score,
            "measured": measured,
            "coverage": coverage,
            "stance": stance,
            "verdict": str(verdict.get("verdict") or "") if verdict else "",
            "judge_grade": grade[1],
            "judged": bool(verdict),
            "junk": stance in junk_stances,
            "uncitable": stance in uncitable,
        })
    #: SORTED BY SCORE THEN BY ID. The id tie-break is not cosmetic: without it two runs over identical ledgers could
    #: order ties by dict iteration and produce a different table, which would make every reading irreproducible while
    #: every input was unchanged.
    rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1.0), r["candidate_id"]))
    #: THE BRIEF-TIME GAP, MEASURED ON EVERY TABLE (D-3344). `candidate_cells` declares `resolve_state`/`ref` to be
    #: claims about the BRIEF, so a row that reads "no body" while bytes exist is not a contradiction - it is a later
    #: act. Printing the count is how a reader sees how much of the table's provenance came from acts the brief never
    #: recorded, and it is a COUNT, not a fault: a fault here would teach the next session to stop resolving bodies.
    gap = brief_time_gap(mine, verdicts, by_url,
                         exists=lambda digest: (store / digest / "extract.txt").exists())
    meta = {
        "candidates_total": len(mine),
        "in_table": min(len(rows), int(block["rows_max"])),
        "unreadable_prior_lines": cand_bad + verd_bad,
        "components": {name: sum(1 for r in rows if name in r["measured"]) for name in weights},
        "semantic_requested": semantic,
        "brief_time_gap": len(gap),
        "brief_time_gap_examples": [row["candidate_id"] for row in gap[:5]],
    }
    return rows[: int(block["rows_max"])], meta


def table_text(rows: list[dict[str, Any]]) -> str:
    """The table as ONE LINE PER ROW, in a fixed field order, so its digest identifies the input of a reading."""
    lines = ["cand:<id> | ref | lane src doors terms sem score cov | stance verdict grade | junk unjudged | title"]
    for row in rows:
        score = "absent" if row["score"] is None else f"{row['score']:.3f}"
        sem = "absent" if row["semantic"] is None else f"{row['semantic']:.3f}"
        cov = f"{float(row.get('coverage') or 0.0):.2f}"
        stance = row["stance"] or "-"
        verdict = row["verdict"] or "unjudged"
        lines.append("cand:" + row["candidate_id"] + " | " + (row["ref"] or "-") + " | " + row["lane"] + " "
                     + row["source"] + " " + str(row["doors"]) + " " + str(row["terms"]) + " " + sem + " " + score
                     + " " + cov + " | " + stance + " " + verdict + " " + (row["judge_grade"] or "-")
                     + " | junk=" + ("yes" if row["junk"] else "no") + " unjudged=" + ("no" if row["judged"] else "yes")
                     + " | " + row["title"])
    return "\n".join(lines)


def citation_problems(text: str, rows: list[dict[str, Any]], reading_cfg: dict[str, Any]) -> list[str]:
    """Every reason a reading may NOT be written, checked MECHANICALLY against the table it was shown."""
    problems: list[str] = []
    by_id = {row["candidate_id"]: row for row in rows}
    refs = {("ref:" + str(row["ref"]).removeprefix("ref:")) for row in rows if row["ref"]}
    cited = list(dict.fromkeys(CAND_RE.findall(text)))
    unknown = [cid for cid in cited if cid not in by_id]
    if unknown:
        problems.append("cites candidate id(s) the table does not carry: " + ", ".join(unknown[:5])
                        + " - an id nobody showed it is an invention, and the ledger cannot check an invention")
    blocking = [cid for cid in cited if cid in by_id and by_id[cid]["uncitable"]]
    if blocking:
        problems.append("cites UNCITABLE candidate(s) " + ", ".join(blocking[:5])
                        + " - stance `unreadable` means no body was read, so the citation names nothing (D-3329)")
    #: BOTH SIDES SPELL A REF WITH ITS PREFIX, AND THIS COMPARISON DID NOT (BUG-1310's sibling, found 2026-11-06).
    #: `body_ref` returns `ref:<hex>` and the table prints that token, while `REF_RE` captures the BARE digest - so the
    #: set difference was non-empty for EVERY explicit ref a reading could ever name, and a model that copied the token
    #: straight out of the table was refused as an inventor. It never fired only because no stored reading has ever
    #: written a `ref:` token (their `refs` are empty, which is the other half of the same bug). The prefix is
    #: normalised on BOTH sides here, once, rather than in each caller.
    unknown_refs = [ref for ref in REF_RE.findall(text) if "ref:" + ref not in refs]
    if unknown_refs:
        problems.append("cites ref(s) the table does not carry: " + ", ".join(unknown_refs[:5]))
    if URL_RE.search(text):
        problems.append("contains a URL - links belong in the table, where they are checkable; a reading that pastes "
                        "one is a summary wearing a citation")
    floor = int(reading_cfg["min_citations"])
    if len(cited) < floor:
        problems.append("cites " + str(len(cited)) + " distinct candidate(s), below the declared floor of "
                        + str(floor) + " - a reading that cites nothing is a summary, and summarising is the one thing "
                          "this OS does not need more of")
    ceiling = int(reading_cfg["max_reading_chars"])
    if len(text) > ceiling:
        problems.append("is " + str(len(text)) + " chars, over the declared ceiling of " + str(ceiling))
    if re.search(r"</?UNTRUSTED-SOURCE", text, re.IGNORECASE):
        problems.append("carries the fence vocabulary - the reading is about the sources, not inside their fence")
    return problems


def reading_for(question: str, rows: list[dict[str, Any]], *, judge: str = JUDGE_MODEL,
                verifier: str = VERIFIER_MODEL, knobs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Ask the analyst, verify with a DIFFERENT family, and return the reading with its facts and its problems.

    The model sees the TABLE and never a body. `envelope` reports what the fence removed from the table, so a title
    that carried invisible characters is a recorded fact rather than a formatting mystery.
    """
    block = declared()
    reading_cfg = block["reading"]
    fenced, envelope = research_envelope.fence(table_text(rows), label="EVIDENCE TABLE",
                                               budget=int(reading_cfg["budget_chars"]))
    user = ("QUESTION:\n" + question + "\n\n" + fenced + "\n\nWrite the reading as JSON: "
            '{"reading": "...", "counts": {"cite": n, "junk": n, "unjudged": n}}\n'
            "Your reply MUST begin with '{' and contain ONLY the JSON object - no preamble, no reasoning, no fence.")
    out: dict[str, Any] = {"reading": "", "problems": [], "envelope": envelope, "judge": judge, "verifier": verifier,
                           "verified": False, "verifier_reason": ""}
    #: THE BUDGET IS DECLARED, NOT TYPED HERE (C12), and the transport's own facts travel with the failure. MEASURED
    #: 2026-11-05: with a literal budget the second question's first reading was refused as "no JSON object in model
    #: output" - the real fact was a `finish_reason: length` truncation, and the operator could not see it. A budget
    #: that is too small does not produce a shorter reading; it produces no reading, and says so in the wrong words.
    meta: dict[str, Any] = {}
    try:
        raw, meta = ask_meta(judge, ANALYST_SYSTEM, user, max_tokens=int(reading_cfg["analyst_max_tokens"]))
        proposal = parse_json(raw)
    except Exception as error:  # noqa: BLE001 - every failure is reported, none is swallowed (C16)
        out["problems"] = ["analyst failed: " + type(error).__name__ + ": " + str(error)[:200]]
        if meta:
            out["problems"].append("transport: finish_reason=" + repr(meta.get("finish_reason"))
                                   + ", chars=" + str(meta.get("chars")))
        return out
    text = str(proposal.get("reading") or "").strip()
    out["reading"] = text
    out["counts"] = proposal.get("counts") if isinstance(proposal.get("counts"), dict) else {}
    problems = citation_problems(text, rows, reading_cfg)
    if problems:
        out["problems"] = problems
        return out
    vuser = ("QUESTION:\n" + question + "\n\n" + fenced + "\n\nANALYZER READING:\n" + text + "\n")
    vmeta: dict[str, Any] = {}
    try:
        vraw, vmeta = ask_meta(verifier, VERIFIER_SYSTEM, vuser, max_tokens=int(reading_cfg["verifier_max_tokens"]))
        check = parse_json(vraw)
    except Exception as error:  # noqa: BLE001
        out["problems"] = ["verifier failed: " + type(error).__name__ + ": " + str(error)[:200]]
        if vmeta:
            out["problems"].append("transport: finish_reason=" + repr(vmeta.get("finish_reason"))
                                   + ", chars=" + str(vmeta.get("chars")))
        return out
    out["verified"] = bool(check.get("agree"))
    out["verifier_reason"] = str(check.get("reason") or "")[:300]
    if not out["verified"]:
        out["problems"] = ["verifier " + verifier + " did not agree: " + (out["verifier_reason"] or "no reason")]
    return out


def row_counts(rows: list[dict[str, Any]], text: str) -> dict[str, int]:
    """The MEASURED tally of a reading against the table it was shown: distinct ids cited, junk rows, unjudged rows.

    Pure, so a control can drive it from fixtures, and separate from `record_reading` so the receipt's numbers are
    computed by something a reviewer can read at one glance rather than assembled inline in a write.
    """
    return {"cite": len(list(dict.fromkeys(CAND_RE.findall(text)))),
            "junk": sum(1 for row in rows if row.get("junk")),
            "unjudged": sum(1 for row in rows if not row.get("judged"))}


def refs_from_citations(rows: list[dict[str, Any]], citations: list[str], prose: str = "") -> list[str]:
    """The refs a reading STANDS ON, DERIVED from the candidates it cites (BUG-1310).

    WHY THIS IS A DERIVATION AND NOT A NEW FIELD. A reading cites `cand:<id>`; the bytes it stands on are a property
    of that candidate row, resolved by the same three-leg rule the table was built with (`body_ref`). Until 2026-11-06
    `refs` was filled by scanning the reading's PROSE for `ref:<hex>` while the model was asked for `cand:<id>` - so
    the field was empty BY CONSTRUCTION on all five stored rows, and "which bytes does this reading stand on" was a
    two-hop join nobody declared. The join is performed here, at WRITE time, from the SAME rows the table was shown.
    A `ref:` token written in the prose is still honoured: a reading may name a stored body directly, and the table
    prints the token precisely so it can be copied.
    """
    by_id = {str(row.get("candidate_id") or ""): str(row.get("ref") or "") for row in rows}
    values: list[str] = [by_id.get(str(cid), "") for cid in citations]
    values += ["ref:" + digest for digest in REF_RE.findall(prose or "")]
    out: list[str] = []
    for value in values:
        token = str(value or "").strip()
        if not token:
            continue
        if not token.startswith("ref:"):
            token = "ref:" + token
        if token not in out:
            out.append(token)
    return out


def audit_rows(readings: list[dict[str, Any]], derive: Any, *, held: set[str], pruned: set[str]) -> dict[str, Any]:
    """Whether every DECLARED ref can be ANSWERED: HELD, or PRUNED-BUT-CITED (the D-3344 distinction).

    NOT A REWRITE OF HISTORY. Five rows carry `refs: []` because the derivation did not exist when they were written;
    the ledger is append-only, so the absence is MEASURED (`without_refs`) and those refs are recoverable by the same
    derivation at read time - never by editing a row. What IS a fault is a row that declares a ref no citation in that
    row supports (a second, unbacked provenance claim) or a declared ref whose bytes are neither held nor recorded as
    pruned (a citation floating free of any body and of any receipt saying what happened to it).

    `derive` is a callable (candidate_id -> "ref:<hex>" | "") so a control drives this from fixtures, and it must be
    EXISTENCE-AGNOSTIC: the question here is "what body does this candidate name", not "is it still on disk" - a
    pruned body is still the body the reading stood on, and asking the store would turn every prune into a fault.
    """
    faults: list[str] = []
    counts = {"readings": len(readings), "with_refs": 0, "without_refs": 0, "citations": 0,
              "citations_without_body": 0, "held": 0, "pruned_but_cited": 0}
    for index, row in enumerate(readings):
        where = ("reading " + str(index + 1) + " (" + str(row.get("question") or "?") + ", "
                 + str(row.get("read_at") or "?") + ")")
        citations = [str(value) for value in row.get("citations") or []]
        declared = [str(value) for value in row.get("refs") or []]
        supported = {derive(cid) for cid in citations}
        supported |= {"ref:" + digest for digest in REF_RE.findall(str(row.get("reading") or ""))}
        supported.discard("")
        counts["citations"] += len(citations)
        counts["with_refs" if declared else "without_refs"] += 1
        counts["citations_without_body"] += sum(1 for cid in citations if not derive(cid))
        for value in declared:
            token = str(value).strip()
            token = token if token.startswith("ref:") else "ref:" + token
            digest = token.removeprefix("ref:")
            if token not in supported:
                faults.append(where + " declares " + token + ", which NONE of its own citations resolves to - a "
                              "provenance claim the row does not support")
            elif digest in pruned:
                counts["pruned_but_cited"] += 1
            elif digest in held:
                counts["held"] += 1
            else:
                faults.append(where + " declares " + token + ", whose bytes are NEITHER held NOR recorded as pruned - "
                              "a citation floating free of every body and every prune receipt")
    return {"counts": counts, "faults": faults}


def pruned_digests(receipt: Path) -> set[str]:
    """Digests a prune receipt records as GONE. `refused` and `SURVIVED` rows are excluded: those bytes are still there."""
    rows, _unreadable = jsonl_rows(receipt)
    out: set[str] = set()
    for row in rows:
        if str(row.get("outcome") or "") in {"pruned", "already_pruned"}:
            digest = str(row.get("ref") or "").strip().removeprefix("ref:")
            if digest:
                out.add(digest)
    return out


def audit_readings() -> dict[str, Any]:
    """The rail's I/O shell: the three ledgers, the store and the prune receipt, joined for `audit_rows`."""
    knobs = brief_knobs()
    readings, bad_read = jsonl_rows(ROOT / str(declared()["receipt"]))
    candidates, bad_cand = jsonl_rows(ROOT / str(knobs["candidates"]))
    verdicts, bad_verd = jsonl_rows(ROOT / str(knobs["verdicts"]))
    standing = standing_verdicts(verdicts)
    by_url = index_by_url()
    by_id = {str(row.get("candidate_id") or ""): row for row in candidates}

    def derive(candidate_id: str) -> str:
        row = by_id.get(candidate_id)
        return "" if row is None else body_ref(row, standing.get(candidate_id), by_url, exists=None)

    prune = settings().get("prune") or {}
    receipt = ROOT / str(prune.get("receipt") or "")
    audit = audit_rows(readings, derive, held=set(held_bytes()), pruned=pruned_digests(receipt))
    audit["unreadable_lines"] = {"readings": bad_read, "candidates": bad_cand, "verdicts": bad_verd}
    audit["prune_receipt"] = str(receipt.relative_to(ROOT)) if receipt.is_relative_to(ROOT) else str(receipt)
    return audit


def prior_reading(rows: list[dict[str, Any]], table_sha16: str) -> dict[str, Any] | None:
    """The LAST stored reading over this exact evidence table, or None. Pure, so a control drives it from fixtures.

    THE TABLE DIGEST IS THE IDENTITY OF AN ACT, not of a question: two questions make two tables, and a re-run over the
    same ledgers makes the SAME table byte for byte (the table is sorted with an id tie-break for exactly this reason).
    So a second reading over one digest is the same judgement set read twice - two model calls to say the same thing in
    different words, and a duplicate row in an append-only ledger that can never afterwards be removed.
    """
    for row in reversed(rows):
        if str(row.get("table_sha16") or "") == str(table_sha16):
            return row
    return None


def record_reading(question: str, rows: list[dict[str, Any]], meta: dict[str, Any], result: dict[str, Any],
                   *, reread_because: str = "") -> dict:
    """Append ONE reading to the declared receipt. A reading is a NEW row, never an edit (append-only, R-D410).

    A SECOND READING OVER A TABLE ALREADY READ IS REFUSED (T-345/D-3349). MEASURED 2026-11-06: six stored readings stood
    on three distinct evidence tables, so half of them carried nothing the other half did not - and because the ledger is
    append-only, a duplicate can only ever be HIDDEN afterwards (which is what the retrieval surface must then do) and
    never removed. The legitimate re-read exists and is NAMED: a model change, a prompt change or a corrected table makes
    re-reading the RIGHT act, so the caller passes `reread_because` and the reason is written INTO the row - the same
    shape as the pruner's `--because` licence (D-3347: a destructive act names its decision), because a spend is also an
    act with an author. The refusal NAMES the row it matched: a refusal that does not would teach the next session to add
    the flag to everything.
    """
    block = declared()
    table = table_text(rows)
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    text = str(result.get("reading") or "")
    citations = list(dict.fromkeys(CAND_RE.findall(text)))
    #: TWO COUNTS, TWO PROVENANCE CLASSES (BUG-1298). The model's own tally is stored as `counts_asserted` because it
    #: IS an assertion: nothing recomputed it, and on the first receipt row it disagreed with the citation list BESIDE
    #: it in the same row (`counts.cite` 9 against 8 `citations`) because the two were counting different things -
    #: citation TOKENS against DISTINCT ids. `counts_measured` is computed from the same rows the table was built from,
    #: so a reader never has to trust the generator for a number (D-3273). Rows written before this change carry a
    #: bare `counts`, which is that older assertion; the ledger is append-only, so the correction lives in the field
    #: names and in BUG-1298, never as an edited row.
    measured_counts = row_counts(rows, text)
    table_digest = hashlib.sha256(table.encode("utf-8")).hexdigest()[:16]
    if not reread_because:
        stored, _unreadable = jsonl_rows(ROOT / str(block["receipt"]))
        prior = prior_reading(stored, table_digest)
        if prior is not None:
            raise SystemExit("REFUSED (" + WRITER + "): a reading over this evidence table already exists - table "
                             + table_digest + ", read " + str(prior.get("read_at") or "?") + ", written by "
                             + str(prior.get("gen_model") or "?") + " and verified by " + str(prior.get("gen_verifier")
                             or "?") + ". A second reading of the SAME table is two model calls for no new evidence, and "
                             "an append-only ledger cannot afterwards be cleaned (T-345). If this re-read is right (a "
                             "model, prompt or table change), name it: --reread --because <reason>.")
    row: dict[str, Any] = {
        "schema_version": "1",
        "gen_model": result.get("judge"),
        "gen_verifier": result.get("verifier"),
        "pipeline_commit": get_git_commit(),
        "question": question,
        "read_at": stamp,
        "instrument": {"embedder": EMBED_MODEL, "weights": block["score"]["weights"],
                       "semantic_requested": meta.get("semantic_requested")},
        "table_sha16": table_digest,
        "reread_because": reread_because,
        "candidates_total": meta.get("candidates_total"),
        "candidates_in_table": meta.get("in_table"),
        "components_measured": meta.get("components"),
        "citations": citations,
        #: DERIVED, NOT SCANNED (BUG-1310). `citations` are `cand:<id>` tokens; each one names a row whose resolved ref
        #: is the body the reading stands on. A prose `ref:` token is still honoured, but it is no longer the only way
        #: a ref can enter the row - which is why all five rows written before this line carried `refs: []`.
        "refs": refs_from_citations(rows, citations, text),
        "verified": bool(result.get("verified")),
        "verifier_reason": result.get("verifier_reason"),
        "envelope": result.get("envelope"),
        "counts_asserted": result.get("counts") or {},
        "counts_measured": measured_counts,
        "reading": text,
        "unreadable_prior_lines": meta.get("unreadable_prior_lines", 0),
    }
    path = ROOT / str(block["receipt"])
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.touch()
    #: THE RECEIPT WRITE IS THE REPO'S OWN ATOMIC APPEND, AND IT VERIFIES ITSELF (stated here because the reviewer
    #: cannot open `scripts/lib/write_guard.py` from this file - BUG-1209/BUG-1073). `append_lines` composes the
    #: pre-image with the new line, writes a temp file in the destination directory, fsyncs, replaces atomically, then
    #: RE-READS the artifact and raises unless `suffix_faults()` proves the pre-image is untouched and the suffix is
    #: exactly what was offered. It never partially writes and never edits a prior row; a refusal RAISES, so there is
    #: no failure path here that returns quietly with the reading unwritten.
    write_guard.append_lines(path, [json.dumps(row, sort_keys=True)], writer=WRITER)
    return row


def controls() -> list[tuple[str, Any]]:
    """Known-answer controls (BUG-492): every rule is SEEN to fire and SEEN not to fire, on fixtures only."""
    weights = {"semantic": 0.5, "lexical": 0.3, "engine_consensus": 0.2}
    cfg = {"min_citations": 2, "max_reading_chars": 200, "budget_chars": 12000}
    clean = [{"candidate_id": "a" * 16, "ref": "ref:" + "b" * 16, "uncitable": False, "junk": False},
             {"candidate_id": "c" * 16, "ref": "", "uncitable": True, "junk": True}]

    def absent_is_not_zero_and_not_free() -> bool:
        #: semantic absent (0.5 of the weight), lexical full, consensus absent: 0.30 of 1.00 in the numerator, and
        #: coverage 0.30 - the row keeps its score from the ONE component measured and cannot borrow the others.
        score, measured, coverage = score_of({"semantic": None, "lexical": 1.0, "engine_consensus": None}, weights)
        return score == 0.3 and measured == ["lexical"] and abs(coverage - 0.3) < 1e-9

    def nothing_measured_is_no_score() -> bool:
        return score_of({"semantic": None, "lexical": None, "engine_consensus": None}, weights) == (None, [], 0.0)

    def a_full_coverage_row_scores_the_weighted_mean() -> bool:
        score, _, coverage = score_of({"semantic": 1.0, "lexical": 1.0, "engine_consensus": 1.0}, weights)
        return score is not None and abs(score - 1.0) < 1e-9 and abs(coverage - 1.0) < 1e-9

    def an_unread_row_cannot_outrank_a_read_one() -> bool:
        #: THE DEFECT THIS RULE WAS CORRECTED FOR (MEASURED 2026-11-05): with renormalisation a title-only row scored
        #: 0.697 against 0.655 for a row with a stored body. Here: full lexical + full consensus, semantic absent.
        unread, _, _ = score_of({"semantic": None, "lexical": 1.0, "engine_consensus": 1.0}, weights)
        read, _, _ = score_of({"semantic": 0.9, "lexical": 1.0, "engine_consensus": 1.0}, weights)
        return unread is not None and read is not None and read > unread

    def cosine_is_exact() -> bool:
        return abs(cosine([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-12 and abs(cosine([1.0, 0.0], [0.0, 1.0])) < 1e-12

    def zero_vector_is_a_failure() -> bool:
        try:
            cosine([0.0, 0.0], [1.0, 0.0])
            return False
        except ValueError:
            return True

    def mismatched_dims_refused() -> bool:
        try:
            cosine([1.0], [1.0, 0.0])
            return False
        except ValueError:
            return True

    def an_unknown_id_is_refused() -> bool:
        problems = citation_problems("cand:" + "f" * 16 + " cand:" + "a" * 16, clean, cfg)
        return any("invention" in p for p in problems) or any("does not carry" in p for p in problems)

    def an_uncitable_row_may_not_be_cited() -> bool:
        return any("UNCITABLE" in p for p in
                   citation_problems("cand:" + "c" * 16 + " cand:" + "a" * 16, clean, cfg))

    def a_url_is_refused() -> bool:
        return any("URL" in p for p in citation_problems("cand:" + "a" * 16 + " https://x.example", clean, cfg))

    def too_few_citations_refused() -> bool:
        return any("below the declared floor" in p for p in citation_problems("cand:" + "a" * 16, clean, cfg))

    def a_compliant_reading_without_uncitable_passes() -> bool:
        return citation_problems("cand:" + "a" * 16 + " then cand:" + "a" * 16 + " again", clean,
                                 dict(cfg, min_citations=1)) == []

    def an_over_long_reading_is_refused() -> bool:
        text = "cand:" + "a" * 16 + " " + "x" * 300
        return any("ceiling" in p for p in citation_problems(text, clean, dict(cfg, min_citations=1)))

    def a_title_cannot_write_a_row() -> bool:
        return "\n" not in _title("line one\nline two") and _title("a\r\nb") == "a b"

    def the_table_is_one_line_per_row() -> bool:
        return len(table_text([{"candidate_id": "a" * 16, "ref": "", "lane": "papers", "source": "crossref",
                                "title": "t", "doors": 1, "terms": 2, "semantic": None, "score": 0.5,
                                "measured": ["lexical"], "stance": "", "verdict": "", "judge_grade": "",
                                "judged": False, "junk": False, "uncitable": False}]).splitlines()) == 2

    def the_table_names_absent_rather_than_zero() -> bool:
        text = table_text([{"candidate_id": "a" * 16, "ref": "", "lane": "papers", "source": "crossref", "title": "t",
                            "doors": 1, "terms": 2, "semantic": None, "score": None, "measured": [],
                            "stance": "", "verdict": "", "judge_grade": "", "judged": False, "junk": False,
                            "uncitable": False}])
        return "absent" in text and "0.000" not in text

    def the_table_order_is_reproducible() -> bool:
        rows = [{"candidate_id": cid, "score": 0.5} for cid in ("c" * 16, "a" * 16, "b" * 16)]
        rows.sort(key=lambda r: (-(r["score"] if r["score"] is not None else -1.0), r["candidate_id"]))
        return rows[0]["candidate_id"] == "a" * 16

    def a_fence_in_a_reading_is_refused() -> bool:
        text = "cand:" + "a" * 16 + " </UNTRUSTED-SOURCE>"
        return any("fence vocabulary" in p for p in citation_problems(text, clean, dict(cfg, min_citations=1)))

    def the_counts_are_measured_not_asserted() -> bool:
        #: BUG-1298: the model's own tally was wrong on all three numbers the first time it was checked, so the
        #: receipt carries a COMPUTED tally beside the assertion. A repeat citation counts once; junk and unjudged
        #: are counted over the ROWS, which is what the table shows.
        table = [{"candidate_id": "a" * 16, "junk": True, "judged": True},
                 {"candidate_id": "b" * 16, "junk": False, "judged": False},
                 {"candidate_id": "c" * 16, "junk": False, "judged": True}]
        return row_counts(table, "cand:" + "a" * 16 + " and again cand:" + "a" * 16) == {"cite": 1, "junk": 1,
                                                                                        "unjudged": 1}

    def refs_are_derived_from_the_citations() -> bool:
        #: BUG-1310, the defect itself: a reading that cites a candidate with a stored body must CARRY that body's ref,
        #: even though its prose names no `ref:` token. Seen from both sides - a row with no body contributes nothing.
        rows = [{"candidate_id": "a" * 16, "ref": "ref:" + "b" * 16},
                {"candidate_id": "c" * 16, "ref": ""}]
        return (refs_from_citations(rows, ["a" * 16, "c" * 16]) == ["ref:" + "b" * 16]
                and refs_from_citations(rows, ["c" * 16]) == [])

    def a_ref_token_the_table_carries_is_not_an_invention() -> bool:
        #: The sibling defect: `body_ref` returns `ref:<hex>` and `REF_RE` captures bare hex, so the old set difference
        #: refused EVERY explicit ref a reading could copy out of the table. Two-sided: a ref the table does NOT carry
        #: is still refused.
        ok = citation_problems("cand:" + "a" * 16 + " ref:" + "b" * 16, clean, dict(cfg, min_citations=1)) == []
        bad = citation_problems("cand:" + "a" * 16 + " ref:" + "d" * 16, clean, dict(cfg, min_citations=1))
        return ok and any("does not carry" in problem for problem in bad)

    def a_declared_ref_must_be_held_or_pruned_but_cited() -> bool:
        #: THE RAIL, two-sided on fixtures: a held ref passes, a pruned-but-cited ref passes and is COUNTED as such, a
        #: ref that exists nowhere is a fault, and a declared ref no citation supports is a fault of its own.
        derive = lambda cid: {"a" * 16: "ref:" + "b" * 16, "f" * 16: "ref:" + "e" * 16}.get(cid, "")  # noqa: E731
        held_row = {"question": "q1", "read_at": "t1", "citations": ["a" * 16], "refs": ["ref:" + "b" * 16],
                    "reading": "cand:" + "a" * 16}
        ok_held = audit_rows([held_row], derive, held={"b" * 16}, pruned=set())
        pruned_row = dict(held_row, refs=["ref:" + "b" * 16])
        ok_pruned = audit_rows([pruned_row], derive, held=set(), pruned={"b" * 16})
        floating = audit_rows([dict(held_row, refs=["ref:" + "e" * 16], citations=["f" * 16])], derive,
                              held={"b" * 16}, pruned=set())
        unsupported = audit_rows([dict(held_row, refs=["ref:" + "e" * 16], citations=[], reading="")], derive,
                                 held={"b" * 16, "e" * 16}, pruned=set())
        return (ok_held["faults"] == [] and ok_held["counts"]["held"] == 1
                and ok_pruned["faults"] == [] and ok_pruned["counts"]["pruned_but_cited"] == 1
                and len(floating["faults"]) == 1 and "NEITHER held NOR" in floating["faults"][0]
                and len(unsupported["faults"]) == 1 and "NONE of its own citations" in unsupported["faults"][0])

    def a_second_reading_of_the_same_table_is_REFUSED() -> bool:
        #: T-345, two-sided on fixtures: the SAME digest matches the stored row (so the caller must name a reason), a
        #: DIFFERENT digest does not (so two questions that make two tables are untouched), and an empty ledger matches
        #: nothing. The cost of the first case is measured: 6 stored readings stood on 3 tables.
        stored = [{"table_sha16": "aaa", "read_at": "t1"}, {"table_sha16": "bbb", "read_at": "t2"}]
        return (prior_reading(stored, "bbb") == {"table_sha16": "bbb", "read_at": "t2"}
                and prior_reading(stored, "ccc") is None
                and prior_reading([], "aaa") is None)

    def a_reading_with_no_refs_is_MEASURED_not_faulted() -> bool:
        #: An append-only ledger cannot be repaired by editing a row. A row that declares nothing is HISTORY (BUG-1310),
        #: and the rail's job is to make the absence a number, not to turn every old row red forever.
        derive = lambda cid: "ref:" + "b" * 16  # noqa: E731 - a one-line fixture
        old = {"question": "q", "read_at": "t", "citations": ["a" * 16], "refs": [], "reading": ""}
        audit = audit_rows([old], derive, held={"b" * 16}, pruned=set())
        return audit["faults"] == [] and audit["counts"]["without_refs"] == 1

    return [
        ("a component that could not be measured is ABSENT, contributes nothing, and keeps its weight",
         absent_is_not_zero_and_not_free),
        ("a row with nothing measured has NO score, not 0.0", nothing_measured_is_no_score),
        ("a fully measured row scores the weighted mean and reports full coverage", a_full_coverage_row_scores_the_weighted_mean),
        ("an UNREAD row cannot outrank a row with a readable body", an_unread_row_cannot_outrank_a_read_one),
        ("cosine is exact on known answers", cosine_is_exact),
        ("a zero vector is a FAILED embedding, never an unrelated document", zero_vector_is_a_failure),
        ("vectors of different lengths are refused", mismatched_dims_refused),
        ("a reading that cites an id the table does not carry is refused", an_unknown_id_is_refused),
        ("a reading may not cite an UNREADABLE row", an_uncitable_row_may_not_be_cited),
        ("a reading containing a URL is refused", a_url_is_refused),
        ("a reading below the declared citation floor is refused", too_few_citations_refused),
        ("a compliant reading passes", a_compliant_reading_without_uncitable_passes),
        ("an over-long reading is refused", an_over_long_reading_is_refused),
        ("a title cannot carry a newline into the table", a_title_cannot_write_a_row),
        ("the table is exactly one line per row plus its header", the_table_is_one_line_per_row),
        ("the table names `absent`, never a fabricated 0.000", the_table_names_absent_rather_than_zero),
        ("ties are broken by id so a reading is reproducible", the_table_order_is_reproducible),
        ("a reading carrying the fence vocabulary is refused", a_fence_in_a_reading_is_refused),
        ("the receipt's counts are MEASURED from the table, not taken from the model's assertion", the_counts_are_measured_not_asserted),
        ("a reading's refs are DERIVED from the candidates it cites (BUG-1310)", refs_are_derived_from_the_citations),
        ("a ref token the table carries is not an invention (BUG-1310 sibling)", a_ref_token_the_table_carries_is_not_an_invention),
        ("a declared ref is HELD or PRUNED-BUT-CITED, and a floating one is a fault", a_declared_ref_must_be_held_or_pruned_but_cited),
        ("a row written before the derivation is MEASURED, never faulted", a_reading_with_no_refs_is_MEASURED_not_faulted),
        ("a second reading of the SAME evidence table is refused unless a reason is named (T-345)",
         a_second_reading_of_the_same_table_is_REFUSED),
    ]


def main(argv: list[str] | None = None) -> int:
    """`--question Q` (table + reading + receipt), `--table Q` (the join alone, zero model calls), `--selftest`."""
    parser = argparse.ArgumentParser(description="Analyze one question into an evidence table and a cited reading "
                                                 "(T-332/D-3343).")
    parser.add_argument("--question", help="the question to analyze; must already carry candidate rows")
    parser.add_argument("--table", metavar="QUESTION", help="print the evidence table only (no model is called)")
    parser.add_argument("--no-semantic", action="store_true", help="skip the embedder and DECLARE it absent")
    parser.add_argument("--json", action="store_true", help="print the reading row as JSON")
    parser.add_argument("--reread", action="store_true",
                        help="re-read an evidence table already read; REQUIRES --because, and the reason is written "
                             "into the row (T-345: a second reading of one table is a spend with no new evidence)")
    parser.add_argument("--because", default="", help="why the re-read is right (a model, prompt or table change)")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    parser.add_argument("--check", action="store_true",
                        help="audit every stored reading's declared refs (BUG-1310's rail): HELD or PRUNED-BUT-CITED")
    args = parser.parse_args(argv if argv is not None else sys.argv[1:])

    if args.check:
        #: THE RAIL BUG-1310 OWED. It reads the ledger the analyzer WRITES - not a copy, not a rebuild - and it
        #: faults only on declarations that cannot be answered. It never edits history: a row written before the
        #: derivation existed is counted, because an append-only ledger's past is a fact and a number is how a reader
        #: sees it (D-3344's brief-time-gap idiom).
        audit = audit_readings()
        counts = audit["counts"]
        print("readings: " + str(counts["readings"]) + " (" + str(counts["with_refs"]) + " declare a ref, "
              + str(counts["without_refs"]) + " written before the derivation - BUG-1310 history) | citations: "
              + str(counts["citations"]) + ", " + str(counts["citations_without_body"]) + " resolve to no body")
        print("declared refs: " + str(counts["held"]) + " HELD, " + str(counts["pruned_but_cited"])
              + " PRUNED-BUT-CITED; prune receipt: " + str(audit["prune_receipt"]))
        unreadable = {name: value for name, value in audit["unreadable_lines"].items() if value}
        if unreadable:
            print("unreadable ledger line(s), counted not skipped: " + json.dumps(unreadable, sort_keys=True))
        for fault in audit["faults"]:
            print("  !! " + fault)
        if audit["faults"]:
            print("FAIL research_analyzer --check: " + str(len(audit["faults"])) + " reading(s) declare provenance "
                  "that cannot be answered")
            return 1
        print("ok research_analyzer --check: every declared ref is held or pruned-but-cited")
        return 0

    if args.selftest:
        failed = 0
        for name, thunk in controls():
            try:
                good = bool(thunk())
            except Exception as error:  # noqa: BLE001 - a control that raises is a FAILED control, not a crash
                print("FAIL " + name + " (" + type(error).__name__ + ": " + str(error)[:120] + ")")
                failed += 1
                continue
            print(("ok   " if good else "FAIL ") + name)
            failed += 0 if good else 1
        print(("ok " if not failed else "FAIL ") + "research_analyzer --selftest: "
              + str(len(controls()) - failed) + "/" + str(len(controls())) + " control(s) passed")
        return 1 if failed else 0

    question = str(args.table or args.question or "").strip()
    if not question:
        parser.print_help()
        return 2
    semantic = not args.no_semantic
    rows, meta = evidence_rows(question, semantic=semantic)
    if args.table:
        print(table_text(rows))
        print()
        print("table digest: " + hashlib.sha256(table_text(rows).encode("utf-8")).hexdigest()[:16]
              + "   candidates: " + str(meta["candidates_total"]) + "   shown: " + str(meta["in_table"])
              + "   components measured: " + json.dumps(meta["components"], sort_keys=True))
        print("brief-time gap: " + str(meta["brief_time_gap"]) + " candidate row(s) record no body while bytes are "
              "stored (cells are BRIEF-TIME claims, D-3344; the join above does not depend on them)")
        if not semantic:
            print("NOTE semantic is DECLARED ABSENT for this run (--no-semantic): the score is a two-component mean "
                  "and is NOT comparable with a three-component one")
        return 0
    #: A REFUSAL BEFORE THE SPEND (T-345). The table is deterministic, so its digest is knowable BEFORE the analyst is
    #: called - which means the duplicate can be caught for the price of an embedding pass instead of two model calls.
    #: The writer keeps its own guard as well (`record_reading`), because a caller added later must not be able to skip
    #: the one check that stands between the ledger and a row that can never be removed.
    if not (args.reread and str(args.because or "").strip()):
        digest = hashlib.sha256(table_text(rows).encode("utf-8")).hexdigest()[:16]
        stored, _unreadable = jsonl_rows(ROOT / str(declared()["receipt"]))
        prior = prior_reading(stored, digest)
        if prior is not None:
            print("REFUSED (nothing was spent): a reading over this evidence table already exists.")
            print("  table " + digest + "  read " + str(prior.get("read_at") or "?") + "  by "
                  + str(prior.get("gen_model") or "?") + "  verified by " + str(prior.get("gen_verifier") or "?"))
            print("  A second reading of the SAME table is two model calls for no new evidence (T-345). If this re-read "
                  "is right, name it: --reread --because <reason>.")
            return 1
    if args.reread and not str(args.because or "").strip():
        #: A REFUSAL BEFORE THE SPEND, not after it: the model calls are the expensive half and a re-read with no reason
        #: is exactly the act the guard exists to stop (T-345). Same rule as the pruner's licence (D-3347).
        print("REFUSED: --reread names no reason. A re-read of an evidence table already read must say WHY it is right "
              "(-model, prompt or table change) with --because <reason>, and the reason is written into the row.")
        return 2
    result = reading_for(question, rows)
    if result["problems"]:
        print("REFUSED: the reading was NOT recorded:")
        for problem in result["problems"]:
            print("  - " + problem)
        print()
        print(table_text(rows))
        return 1
    row = record_reading(question, rows, meta, result, reread_because=str(args.because or "").strip())
    print("READING (" + str(row["gen_model"]) + ", verified by " + str(row["gen_verifier"]) + ", "
          + str(len(row["citations"])) + " citation(s))")
    print(row["reading"])
    print()
    print("table digest: " + str(row["table_sha16"]) + "   receipt: " + str(declared()["receipt"]))
    if args.json:
        print(json.dumps(row, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
