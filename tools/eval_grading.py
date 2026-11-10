#!/usr/bin/env python3
"""eval_grading.py - the GRADER layer: turn a model's text into a verdict (split out of model_eval_suite).

WHY THIS MODULE EXISTS (T-221/BUG-746). `tools/model_eval_suite.py` stood at 110,830 bytes against the
declared deep-tier review cap of 100,000 (`config/r5_review_gate.yaml#deep.max_source_chars`, anchored on
a MEASURED reviewer context: 98,664 chars reviewed, 152,853 crashed the server). An oversized file can
never carry a whole-file R5 APPROVE, so every change to it was unlandable - including the BUG-1128/1129/
1130/1131 measurement-identity repairs. The file was SPLIT along a measured seam, never trimmed.

THE LAYERING, one direction only (no cycle):
    eval_grading (this module: constants + graders)  <-  eval_suites  <-  model_eval_suite

THE CONSTANTS HAVE ONE HOME AND IT IS HERE: `ROOT`, `EVALSETS`, `CKPT`, `CODE_TIMEOUT_S`. The suites and
the harness import them from this module, so no second copy of a path exists (C12).

WHAT A GRADER IS, AND IS NOT. A grader is the INSTRUMENT, not a model: it must be deterministic and must
never call the engine (D-2298 - a second model may never judge). Its identity is folded into the
measurement identity as `ifp` (BUG-1123/D-3265), which is why `config/eval_integrity.yaml` declares the
two role-gate graders NOT regradable: a grader that changes silently would invalidate every stored row
that was measured with it.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
# THE SHARED PROMPT CONSTANTS AND THE SEED, MOVED HERE 2026-11-10 (T-111 split). They were in
# tools/eval_suites.py; that file had to shed the three seat fixtures it could no longer be R5-reviewed
# with, and a constant that BOTH siblings need cannot live in one of them without an import cycle. This
# module is already declared the dependency-free "constants + graders" layer, so here is its home. The
# VALUES did not move: an instrument digest covers the items a constant produces, and every one of them
# is asserted byte-identical after the split rather than assumed to be.
NO_COT = "Be precise and concise. Do not narrate your reasoning."
COT = "Think step by step, then give the final answer clearly marked."
SEED = 20260915
EVALSETS = ROOT / "governance" / "evalsets"
CKPT = ROOT / "governance" / "model_eval_checkpoint.jsonl"
CODE_TIMEOUT_S = 12

def _normalise_message(msg: dict) -> str:
    """Return gradable text from an assistant message, INCLUDING native tool calls (BUG-265).

    WHY: this harness read only message['content']. A model that answers with native tool calling
    puts the answer in message['tool_calls'] and leaves content EMPTY, so the harness recorded a
    failure. Measured: gemma-4-E4B returned finish_reason='tool_calls', content='', and one
    well-formed call — search_files {query: log, path: /var/log} — for a request it was then
    scored 0.55 on. The tool call is rendered into the same {"tool":..., "args":{...}} form the
    suite grader already expects, so every model is graded on one rule. Only the first call is
    rendered: every toolcalling item expects exactly one tool.

    Order matters: content, then tool_calls, then reasoning_content. The reasoning fallback is
    LAST because a reasoning model that never reaches its answer (finish_reason='length') returns
    its thinking, which is not an answer.

    Args:
        msg: the assistant message object from the chat completion response.

    Returns:
        Gradable text, or '' when the model produced no answer.
    """
    text = (msg.get("content") or "").strip()
    if text:
        return text
    calls = msg.get("tool_calls") or []
    if calls:
        call0 = calls[0] or {}
        fn = call0.get("function") or {}
        name = fn.get("name") or call0.get("name") or ""
        raw_args: Any = fn.get("arguments")
        if isinstance(raw_args, str):
            try:
                raw_args = json.loads(raw_args)
            except Exception:
                raw_args = {}
        return json.dumps({"tool": name, "args": raw_args if isinstance(raw_args, dict) else {}},
                          ensure_ascii=False)
    return (msg.get("reasoning_content") or "").strip()


NUM_RE = re.compile(r"-?\d[\d,]*\.?\d*")


def _last_number(text: str) -> str | None:
    """Return the last number appearing in text, normalised (commas stripped)."""
    hits = NUM_RE.findall(text)
    if not hits:
        return None
    return hits[-1].replace(",", "").rstrip(".")


def grade_numeric(pred: str, gold: str) -> tuple[bool, str]:
    """Grade by comparing the last number in pred against gold."""
    p = _last_number(pred)
    g = _last_number(gold) or gold
    if p is None:
        return False, "no number in output"
    try:
        ok = abs(float(p) - float(g)) < 1e-6
    except ValueError:
        ok = p == g
    return ok, "pred=" + str(p) + " gold=" + str(g)


def grade_letter(pred: str, gold: str) -> tuple[bool, str]:
    """Grade a multiple-choice answer by extracting the leading option letter."""
    m = re.search(r"\b([A-J])\b", pred.upper())
    got = m.group(1) if m else "?"
    return got == gold.upper(), "pred=" + got + " gold=" + gold.upper()


def grade_contains(pred: str, gold: str) -> tuple[bool, str]:
    """Grade by case-insensitive containment of gold in pred."""
    ok = gold.strip().lower() in pred.strip().lower()
    return ok, "gold=" + gold[:40]


def run_code_tests(source: str, tests: list[str]) -> tuple[bool, str]:
    """Execute generated code against tests in a sandboxed subprocess."""
    body = source + chr(10) + chr(10) + chr(10).join(tests) + chr(10) + "print('__OK__')" + chr(10)
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as f:
        f.write(body)
        path = f.name
    try:
        p = subprocess.run([sys.executable, path], capture_output=True, text=True, timeout=CODE_TIMEOUT_S)
        if "__OK__" in p.stdout and p.returncode == 0:
            return True, "pass"
        err = (p.stderr or p.stdout).strip().splitlines()
        return False, (err[-1][:120] if err else "fail")
    except subprocess.TimeoutExpired:
        return False, "timeout"
    except Exception as exc:
        return False, type(exc).__name__
    finally:
        Path(path).unlink(missing_ok=True)


def extract_code(text: str) -> str:
    """Pull the first fenced code block out of a model response."""
    m = re.search(r"(?:```|~~~)(?:python)?\s*(.*?)(?:```|~~~)", text, re.S)
    return (m.group(1) if m else text).strip()


def grade_code(pred: str, tests: list[str]) -> tuple[bool, str]:
    """Extract code from pred and run the tests."""
    src = extract_code(pred)
    if not src:
        return False, "no code"
    return run_code_tests(src, tests)


#: The characters an end-of-text checker strips before comparing. DEFINED ABOVE ITS ONLY READER because the R5
#: reviewer read the previous order as a forward reference (a real, if latent, defect: a module-level name
#: resolved at CALL time is fine right up until something calls the function during import). Corrected in the
#: sitting that touched this file, not deferred.
char_quote = "\"'"


def grade_ifeval(pred: str, instruction_ids: list[str], kwargs: list[Any]) -> tuple[bool, str]:
    """Grade instruction-following with rule-based checks (IFEval-style)."""
    fails: list[str] = []
    for iid, kw in zip(instruction_ids, kwargs):
        name = str(iid)
        k = kw if isinstance(kw, dict) else {}
        if "length_constraints:number_words" in name:
            lo = k.get("num_words")
            rel = k.get("relation", "at least")
            if isinstance(lo, int):
                n = len(pred.split())
                if rel == "at least" and n < lo:
                    fails.append("words<" + str(lo))
                if rel == "less than" and n >= lo:
                    fails.append("words>=" + str(lo))
        elif "length_constraints:number_sentences" in name:
            lo = k.get("num_sentences")
            if isinstance(lo, int):
                n = len([s for s in re.split(r"[.!?]+", pred) if s.strip()])
                if n > lo:
                    fails.append("sentences>" + str(lo))
        elif "change_case:english_lowercase" in name:
            if pred != pred.lower():
                fails.append("not lowercase")
        elif "change_case:english_capital" in name:
            if pred != pred.upper():
                fails.append("not uppercase")
        elif "startend:end_checker" in name:
            end = k.get("end_phrase", "")
            if end and not pred.strip().rstrip(char_quote).endswith(end):
                fails.append("missing end phrase")
        elif "punctuation:no_comma" in name:
            if "," in pred:
                fails.append("has comma")
        elif "keywords:existence" in name:
            for word in (k.get("keywords") or []):
                if word.lower() not in pred.lower():
                    fails.append("missing " + word)
        elif "detectable_format:number_bullet_lists" in name:
            want = k.get("num_bullets")
            got = len(re.findall(r"^\s*[*-]\s", pred, re.M))
            if isinstance(want, int) and got != want:
                fails.append("bullets " + str(got) + "!=" + str(want))
    return (not fails), ("ok" if not fails else ";".join(fails[:3]))


# -- Stability (self-agreement) suite: the same 10 discipline-classification items x 3 reps. --
# BUG-1122 (2026-10-30): the first version graded an EXACT SUBSTRING of ONE gold string, and two measured
# consequences of that were the INSTRUMENT, not the model:
#   1. the gold `behavioural economics` is BRITISH-spelled, so every model that answered `Behavioral
#      Economics` was scored wrong for its idiolect. MEASURED: all three brain candidates lost this item
#      on spelling alone, and so did every other measured model.
#   2. `systems thinking` refused `systems theory` / `systems dynamics` - the same body of work under its
#      other canonical names. MEASURED: 3 of 3 candidates answered a sibling name and were scored wrong.
# The repair is a per-item ACCEPTED SET plus deterministic spelling normalisation applied to BOTH sides.
# What may join a set is an ONTOLOGICAL decision, not charity:
#   * a SIBLING name for the same literature is accepted (systems theory/dynamics; sociology for the
#     ritual item, whose canonical authors are read in both departments);
#   * a HYPERNYM of the gold is REFUSED, because accepting the parent stops the item testing anything.
#     MEASURED refusals that therefore stay MISSES: `Computer Science` for `computer architecture`,
#     `Psychology` for `cognitive psychology`. They are declared negatives, not grader faults.
# A declared-ambiguous item (stab-8) is kept, but it cannot discriminate between adjacent social sciences -
# that is recorded in D-3266 so a later reader cannot mistake its 10/10 for a discrimination result.
SPELLING_EQUIVALENTS = {
    "behavioural": "behavioral", "behaviour": "behavior",
    "modelling": "modeling", "organisation": "organization",
    "analyse": "analyze", "colour": "color", "labour": "labor",
    "centre": "center", "judgement": "judgment", "programme": "program",
}


def _norm_answer(text: str) -> str:
    """Normalise an answer FOR COMPARISON ONLY: spelling, case, punctuation, hyphenation.

    Deterministic and LLM-free (D-2298: a second model may never judge). British and American spellings map
    to ONE form, so a model cannot be scored on its idiolect. It deliberately does NOT stem, lemmatise or
    fuzzy-match: `sociology` must never become `anthropology`, because a grader that scores intent is the
    drift this suite exists to detect.
    """
    low = str(text or "").lower()
    for british, american in SPELLING_EQUIVALENTS.items():
        low = low.replace(british, american)
    low = re.sub(r"[-_/]+", " ", low)
    low = re.sub(r"[^a-z0-9 ]+", "", low)
    return re.sub(r"\s+", " ", low).strip()


def _make_discipline_grader(gold: str, accept: tuple[str, ...]) -> Callable[[str], tuple[bool, str]]:
    """Grade one discipline-classification item against its ACCEPTED ANSWER SET (BUG-1122)."""
    wanted = tuple(_norm_answer(a) for a in accept)

    def g(pred: str) -> tuple[bool, str]:
        seen = _norm_answer(pred)
        hit = any(word and word in seen for word in wanted)
        return (hit, "gold=" + gold + (" accept=" + str(len(wanted)) if len(wanted) > 1 else ""))

    return g




def _load_jsonl(name: str) -> list[dict]:
    """Load a frozen eval-set JSONL."""
    p = EVALSETS / (name + ".jsonl")
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append_jsonl(path: Path, record: dict) -> None:
    """Append one JSON record to a JSONL journal through the ONE guarded appender (C6/R5, BUG-1238).

    WHAT THIS FUNCTION USED TO BE, QUOTED (D-3038): "This reads the existing rows, appends the new one, and rewrites
    through ``pipeline.io_guard.safe_write_jsonl`` ... The read-back skips blank/malformed lines exactly as
    ``_done_keys`` and the run reader already do." That is a READ-MODIFY-REPLACE with no cross-process exclusion,
    which is BUG-1234 measured: two writers in one second each composed from their own pre-image, the second
    os.replace dropped the first's rows, and BOTH writers' own byte/record checks passed because each verified only
    the bytes it had composed (38/100 rows survived the unlocked shape). It also DROPPED every torn or malformed
    line it met, since re-emitting only the rows it could parse is a rewrite wearing an append's clothes — silent
    row loss in a journal whose whole contract is append-only (C16).

    WHAT REPLACES IT. write_guard.append_lines states the only property an appender needs — the bytes that were
    there are STILL there, and everything after them is exactly what this writer declared — inside a cross-process
    lock that spans the read, the compose, the replace and the re-read (one lock shape for every ledger, BUG-1234).
    It refuses LOUDLY and writes NOTHING when the existing tail is not line-terminated, so a torn tail is now
    REPAIRED by a person rather than silently discarded by a reader: the old behaviour turned one corrupt byte into
    the permanent loss of every row after it. The record is one line by construction (json.dumps never emits a
    literal newline), which is the entire input this appender takes.
    """
    from scripts.lib.write_guard import (
        append_lines,  # fail-loud: the guarded appender is not optional
    )

    line = json.dumps(record)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A zero-byte pre-image is what the suffix-only invariant is stated over, and creating the ledger is the
    # CALLER's act: append_lines refuses a bad append, it does not conjure a journal (the free-fan-out door's own
    # ledger does the same, for the same reason — BUG-1174).
    path.touch(exist_ok=True)
    append_lines(path, [line], writer="tools/eval_grading.py:_append_jsonl")


def _usable_numeric_gold(answer: object) -> bool:
    """True when a frozen dataset row yields a parseable numeric gold (BUG-256).

    A row whose reference answer carries no number can never be graded correctly —
    it failed every model automatically and silently inflated the error rate.
    Drop such rows at load time (fail-closed on the DATASET, not on the model).
    """
    return _last_number(str(answer or "")) is not None


def _usable_letter_gold(answer: object, keys: str = "ABCDEFGHIJ") -> bool:
    """True when a frozen dataset row yields a single multiple-choice letter (BUG-256)."""
    a = str(answer or "").strip().upper()
    return len(a) == 1 and a in keys


