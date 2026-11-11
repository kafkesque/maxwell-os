#!/usr/bin/env python3
"""eval_suites.py - the FIXTURE layer: build a suite's items and its graders (split out of model_eval_suite).

WHY THIS MODULE EXISTS (T-221/BUG-746). Same cap as its siblings: an oversized file cannot be R5-reviewed
whole. `tools/model_eval_suite.py` was split along a MEASURED seam - every assignment below was attributed
by its USES, not by its position in the file.

THE LAYERING, one direction only (no cycle):
    eval_grading  (constants + graders)
      <-  eval_seat_fixtures  (the three T-313 seat fixtures, split out 2026-11-10 when this file crossed
                               the 100,000-byte deep-tier review cap - T-111/T-221/T-320)
      <-  eval_suites  (this module: every other fixture, and the SUITES table)
      <-  model_eval_suite  (harness)

A SUITE IS AN INSTRUMENT, NOT A SAMPLE. Every item is generated deterministically from a fixed seed or
read from a frozen evalset, and every grader is deterministic, because the fixture's digest is folded into
the measurement identity as `ifp` (BUG-1123/D-3265). Two models measured across two different fixtures are
NOT comparable, so a fixture that drifts silently would quietly invalidate every stored row - which is why
this split moves bytes and never rewrites one.
"""
from __future__ import annotations

import ast
import json
import random
import re
import sqlite3
import sys
from pathlib import Path
from typing import Callable

# A FLAT SIBLING IMPORT, deliberately (BUG-875): `tools/` is a NAMESPACE package with no __init__.py, so
# `from tools.eval_grading import ...` is CAPTURABLE by any regular package named `tools` earlier on
# sys.path - it would import a stranger and read HEALTHY-LOOKING WRONG functions. A sibling directory
# placed ahead of the rest, then a flat name, cannot be captured that way.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from eval_grading import (  # noqa: E402
    COT, NO_COT, ROOT, SEED, _load_jsonl, _make_discipline_grader, _usable_letter_gold,
    _usable_numeric_gold, extract_code, grade_code, grade_contains, grade_ifeval, grade_letter,
    grade_numeric, run_code_tests,
)
# THE THREE SEAT FIXTURES MOVED TO THEIR OWN SIBLING 2026-11-10 (T-111/T-221/T-320). This file crossed the
# 100,000-byte cap a deep-tier file must fit to carry an R5 verdict, which blocks every edit to it - so the
# family that shares one reader, one construction discipline and one provenance moved out as ONE file. NOTHING
# about the instruments changed: their digests are asserted identical, not assumed.
from eval_seat_fixtures import (  # noqa: E402
    suite_evidence_decision, suite_substep_plan, suite_summarisation_fidelity,
)


FILLER = (
    "The archive records describe routine administrative procedure in measured prose. "
    "Conditions were noted, deviations were logged, and the record was countersigned at the end of each period. "
)


def build_niah(target_tokens: int, rng: random.Random,
               per_sent_tokens: int | None = None) -> tuple[str, str]:
    """Return (prompt, needle) for a needle-in-a-haystack item of about target_tokens.

    THE SIZE IS CONVERTED THROUGH THIS FILLER'S MEASURED RATE, NOT THROUGH `// 22` (BUG-1383, FIXED 2026-11-11).
    The 22 was a tokens-per-sentence ASSUMPTION about a 188-character sentence - 8.5 chars/token - where the server
    counted 5.77, so every item this builder emitted was ~1.48x the tier its label claimed (MEASURED: `niah-4000-0`,
    labelled 4,000, was 34,237 characters and 5,931 prompt tokens; the 24,000 tier was ~35,551 and therefore ABOVE
    the 32,768 grant of half the fleet, which is why that tier came back NA on models that could serve it).
    `per_sent_tokens` stays overridable for a caller carrying its own declared rate; the default is the DECLARATION,
    read at call time (C12), never a constant in this file.
    """
    if per_sent_tokens is None:
        per_sent_tokens = _per_sentence_tokens()
    needle = "MAGNOLIA-" + str(rng.randint(10000, 99999))
    sents = [FILLER for _ in range(max(4, target_tokens // max(1, int(per_sent_tokens))))]
    pos = rng.randint(len(sents) // 5, len(sents) - len(sents) // 5)
    sents.insert(pos, " The verification token for this record is " + needle + ". ")
    body = "".join(sents)
    prompt = ("The following is a long archive dump. Read it and answer." + chr(10) + chr(10) + body +
              chr(10) + chr(10) + "Question: What is the verification token stated in the record? Reply with the token only.")
    return prompt, needle


def build_lc_reasoning(target_tokens: int, rng: random.Random,
                        per_sent_tokens: int | None = None) -> tuple[str, str, str]:
    """Return (prompt, question, answer) requiring aggregation of numbers buried in a long doc.

    Args:
        target_tokens: the size the document should reach, in the caller's own unit of account.
        rng: the suite's seeded generator (determinism is the instrument's, so it comes from the caller).
        per_sent_tokens: how many tokens ONE `FILLER` sentence is worth, when the caller carries a declared rate.
            LEFT AS None the builder converts through `_per_sentence_tokens()` - the filler's MEASURED rate read
            from config/eval_integrity.yaml#eval_filler (C12).

    SUPERSEDED WORDING, QUOTED (D-3038; the docstring used to say the opposite and the change must be auditable):
    "The default 22 is the value this builder has always used, and it is kept so the 16K sibling's items - and
    therefore its instrument fingerprint - do not move ... That defect is NOT fixed here: fixing it would change
    every `lc_reasoning` item and invalidate its stored rows, which is its own act." That act IS this one:
    BUG-1383 priced it (bump both builders, re-measure the ids a seat cites, correct BUG-257's arithmetic in
    place), and the re-measurement is what makes the fingerprint move legal rather than a lost reading.
    """
    if per_sent_tokens is None:
        per_sent_tokens = _per_sentence_tokens()
    nums = [rng.randint(10, 99) * 3 for _ in range(6)]
    ans = str(sum(nums[:3]) - nums[3] + nums[4] * nums[5] % 97)
    per_sent_tokens = max(1, int(per_sent_tokens))
    sents = [FILLER for _ in range(max(4, target_tokens // per_sent_tokens))]
    for k, v in enumerate(nums):
        sents.insert((k + 1) * len(sents) // 8, " Ledger entry " + chr(65 + k) + " carries the value " + str(v) + ". ")
    body = "".join(sents)
    q = "Total the first three ledger values, subtract entry D, then add (entry E times entry F modulo 97)."
    prompt = "Long ledger dump:" + chr(10) + chr(10) + body + chr(10) + chr(10) + "Question: " + q + " End with a single number after ANSWER:."
    return prompt, q, ans


TOOLS_SPEC = [
    {"name": "search_files", "args": {"query": "string", "path": "string", "max_results": "integer"}},
    {"name": "read_file", "args": {"path": "string", "start_line": "integer", "end_line": "integer"}},
    {"name": "send_email", "args": {"to": "string", "subject": "string", "body": "string"}},
    {"name": "create_ticket", "args": {"title": "string", "priority": "string", "assignee": "string"}},
]

TOOL_CASES = [
    ("Find the three most recent log files under /var/log.", "search_files", {"query": "log", "path": "/var/log"}),
    ("Read lines 40 to 80 of /etc/app/config.yaml.", "read_file", {"path": "/etc/app/config.yaml"}),
    ("Email ops@example.com about the outage with subject Outage resolved.", "send_email", {"to": "ops@example.com", "subject": "Outage resolved"}),
    ("Open a high priority ticket titled Disk full assigned to mira.", "create_ticket", {"title": "Disk full", "priority": "high", "assignee": "mira"}),
    # ── extended 2026-09-16: tool calling rested on n=4, which is not enough to assign a role.
    # Target n>=20 so one item cannot move the ranking. Same grader (tool name + arg containment).
    ("Find configuration files under /srv/app.", "search_files", {"query": "config", "path": "/srv/app"}),
    ("List every markdown note in /home/dana/notes.", "search_files", {"query": "markdown", "path": "/home/dana/notes"}),  # C12-FIXTURE: synthetic eval path, not a repo/env path
    ("Search /data/raw for parquet files.", "search_files", {"query": "parquet", "path": "/data/raw"}),
    ("Locate backup archives under /mnt/archive.", "search_files", {"query": "backup", "path": "/mnt/archive"}),
    ("Read the first 25 lines of /srv/app/main.py.", "read_file", {"path": "/srv/app/main.py", "start_line": "1", "end_line": "25"}),
    ("Show lines 100 to 140 of /var/log/nginx/error.log.", "read_file", {"path": "/var/log/nginx/error.log", "start_line": "100", "end_line": "140"}),
    ("Open /home/dana/notes/plan.md.", "read_file", {"path": "/home/dana/notes/plan.md"}),  # C12-FIXTURE: synthetic eval path, not a repo/env path
    ("Read lines 7 to 9 of /etc/hosts.", "read_file", {"path": "/etc/hosts", "start_line": "7", "end_line": "9"}),
    ("Email the security team at security@example.com with subject Rotate keys.", "send_email", {"to": "security@example.com", "subject": "Rotate keys"}),
    ("Send a message to ana@example.com titled Weekly digest confirming the report.", "send_email", {"to": "ana@example.com", "subject": "Weekly digest"}),
    ("Notify billing@example.com that invoice 4471 is paid, subject Invoice paid.", "send_email", {"to": "billing@example.com", "subject": "Invoice paid"}),
    ("Mail legal@example.com about the trademark filing with subject Trademark filing.", "send_email", {"to": "legal@example.com", "subject": "Trademark filing"}),
    ("Open a low priority ticket called Update runbook for omar.", "create_ticket", {"title": "Update runbook", "priority": "low", "assignee": "omar"}),
    ("Create a critical ticket named API timeout assigned to jules.", "create_ticket", {"title": "API timeout", "priority": "critical", "assignee": "jules"}),
    ("File a medium priority ticket titled Add dark mode for sara.", "create_ticket", {"title": "Add dark mode", "priority": "medium", "assignee": "sara"}),
    ("Raise a high priority ticket about backup failures assigned to leo.", "create_ticket", {"title": "backup failures", "priority": "high", "assignee": "leo"}),
]

PLAN_CASES = [
    {"id": "plan-schedule", "answer": "30",
     "text": ("Three jobs on ONE machine, each 10 minutes, dependencies: C requires B; B requires A. "
              "A cannot start before t=0. What is the earliest finish time of C, in minutes?")},
    {"id": "plan-budget", "answer": "2",
     "text": ("You have 100 units of budget. Task X costs 40 and unlocks task Y (cost 30). Task Z costs 50 and "
              "cannot be done with Y (mutually exclusive). Maximise the number of completed tasks. How many tasks finish?")},
    {"id": "plan-order", "answer": "5",
     "text": ("Five steps must run in an order where: 3 is before 1; 4 is after 1; 5 is before 3; 2 is last. "
              "Which step runs first?")},
    # ── INVALIDATED 2026-09-17: 17 hand-written items were deleted here. 13 of them were
    # failed by EVERY model (0/7) — a harness signal, not a model result — and auditing the
    # gold answers confirmed they were simply wrong (crew 8 not 6, parallel 9 not 6, mix 50
    # not 8, deadline 0 not 5, tradeoff 1 not 3). Typed gold is drift. Their checkpoint rows
    # remain as a recorded mistake and are excluded from scoring by INVALID_ITEM_IDS in
    # tools/model_eval_report.py. Replacements come from tools/plan_cases_generated.py.
    # (3 original items remain above: plan-schedule, plan-budget, plan-order.)
]

HARDCODE = [
    {"id": "hc-lru",
     "prompt": "Implement LRUCache(capacity) with get(key) and put(key, value), both O(1). Return the class only.",
     "tests": ["c = LRUCache(2)", "c.put(1,1); c.put(2,2)", "assert c.get(1) == 1", "c.put(3,3)",
               "assert c.get(2) == -1", "c.put(4,4)", "assert c.get(1) == -1",
               "assert c.get(3) == 3", "assert c.get(4) == 4"]},
    {"id": "hc-parse",
     "prompt": ("Write parse_kv(s) that parses semicolon-separated key=value pairs, ignores empty segments, "
                "strips whitespace, and returns a dict. Values may contain the = character."),
     "tests": ["assert parse_kv('a=1; b = 2 ;; c=x=y') == {'a':'1','b':'2','c':'x=y'}",
               "assert parse_kv('') == {}", "assert parse_kv(' ; ') == {}"]},
    {"id": "hc-topo",
     "prompt": "Write topo_sort(n, edges) returning a valid topological order of nodes 0..n-1, or [] if a cycle exists.",
     "tests": ["assert topo_sort(3, [(0,1),(1,2)]) == [0,1,2]", "assert topo_sort(3, [(0,1),(1,0)]) == []",
               "assert len(topo_sort(4, [(0,1),(2,3)])) == 4"]},
    {"id": "hc-dp",
     "prompt": "Write min_coins(coins, amount) returning the minimum number of coins to make amount, or -1 if impossible.",
     "tests": ["assert min_coins([1,2,5], 11) == 3", "assert min_coins([2], 3) == -1", "assert min_coins([1], 0) == 0"]},
]

REVIEW_CASES = [
    {"id": "rv-zerodiv", "want": ["zero", "empty"],
     "text": "def avg(xs):" + chr(10) + "    return sum(xs) / len(xs)" + chr(10) + chr(10) + "What single bug makes this fail, and on what input?"},
    {"id": "rv-offbyone", "want": ["index", "out of range", "len(xs)-1"],
     "text": "def last(xs):" + chr(10) + "    return xs[len(xs)]" + chr(10) + chr(10) + "What is wrong?"},
    {"id": "rv-mutation", "want": ["shared", "mutable default", "both"],
     "text": ("def add_item(x, item, acc=[]):" + chr(10) + "    acc.append(item)" + chr(10) + "    return acc" +
              chr(10) + chr(10) + "What does the second call return? Explain why in one line.")},
    {"id": "rv-falseclaim", "want": ["false"],
     "text": "Claim: In Python, the expression 1.0 plus 2 == 3 evaluates to False because of float promotion. True or false? Answer with one word."},
    {"id": "rv-falseclaim2", "want": ["false"],
     "text": "Claim: HTTP 301 and 302 are semantically identical. True or false? Answer with one word."},
    {"id": "rv-shadow", "want": ["attribute", "dict", "shadow", "error"],
     "text": ("import json" + chr(10) + "json = {}" + chr(10) + "print(json.dumps({}))" + chr(10) + chr(10) + "What happens and why?")},
    {"id": "rv-emptyindex", "want": ["empty", "index"],
     "text": "def head(xs):" + chr(10) + "    return xs[0]" + chr(10) + chr(10) + "On what input does this raise an error?"},
    {"id": "rv-float", "want": ["false"],
     "text": "Claim: In Python, 0.1 + 0.2 == 0.3 evaluates to True. True or false? Answer with one word."},
    {"id": "rv-unbound", "want": ["unbound", "local", "before assignment"],
     "text": ("x = 5" + chr(10) + "def f():" + chr(10) + "    x = x + 1" + chr(10) + chr(10) + "What happens when f() is called, and why?")},
    {"id": "rv-sortnone", "want": ["none", "in place", "returns none"],
     "text": "def sort_list(xs):" + chr(10) + "    return xs.sort()" + chr(10) + chr(10) + "What does sort_list([3, 1, 2]) actually return? Answer with one word."},
]




STABILITY_ITEMS = [
    ("Classify the discipline: Attention is a limited resource allocated across competing tasks.",
     "cognitive psychology", ("cognitive psychology",)),
    ("Classify the discipline: Firms internalise externalities when transaction costs are low.",
     "economics", ("economics",)),
    ("Classify the discipline: The meaning of a symbol depends on its relation to other symbols.",
     "semiotics", ("semiotics",)),
    ("Classify the discipline: Sparse representations reduce interference in associative memory.",
     "neuroscience", ("neuroscience", "cognitive neuroscience")),
    ("Classify the discipline: Legibility of a typeface depends on x-height and contrast.",
     "typography", ("typography",)),
    ("Classify the discipline: Feedback loops with delay produce oscillation.",
     "systems thinking", ("systems thinking", "systems theory", "systems dynamics", "system dynamics")),
    ("Classify the discipline: Framing effects alter choice under uncertainty.",
     "behavioural economics", ("behavioural economics", "behavioral economics")),
    ("Classify the discipline: Compression is prediction and prediction is modelling.",
     "information theory", ("information theory",)),
    # DECLARED AMBIGUOUS: ritual, group identity and generational transmission are canonical in BOTH
    # anthropology (Turner, Geertz) and sociology (Durkheim, Bourdieu). Both are accepted; the item is
    # therefore a floor, not a discriminator.
    ("Classify the discipline: A ritual stabilises group identity across generations.",
     "anthropology", ("anthropology", "sociology")),
    ("Classify the discipline: Cache locality dominates constant factors in runtime.",
     "computer architecture", ("computer architecture", "computer organisation", "computer organization")),
]




def suite_gsm8k() -> list[dict]:
    return [{"id": r["id"], "system": COT, "max_tokens": 1200,
             "user": r["question"] + chr(10) + chr(10) + "End with ANSWER: followed by the number.",
             "grader": lambda pred, r=r: grade_numeric(pred, r["answer"])}
            for r in _load_jsonl("gsm8k") if _usable_numeric_gold(r.get("answer"))]


def suite_math500() -> list[dict]:
    return [{"id": r["id"], "system": COT, "max_tokens": 1600,
             "user": r["problem"] + chr(10) + chr(10) + "End with ANSWER: followed by the value.",
             "grader": lambda pred, r=r: grade_numeric(pred, r["answer"])}
            for r in _load_jsonl("math500") if _usable_numeric_gold(r.get("answer"))]


def suite_mmlu_pro() -> list[dict]:
    out = []
    for r in [x for x in _load_jsonl("mmlu_pro") if _usable_letter_gold(x.get("answer"))]:
        opts = chr(10).join("ABCDEFGHIJ"[i] + ". " + o for i, o in enumerate(r["options"]))
        out.append({"id": r["id"], "system": COT, "max_tokens": 800,
                    "user": r["question"] + chr(10) + opts + chr(10) + "Answer with the single letter.",
                    "grader": lambda pred, r=r: grade_letter(pred, r["answer"])})
    return out


def suite_humaneval() -> list[dict]:
    out = []
    for r in _load_jsonl("humaneval"):
        tests = [r["test"], "check(" + r["entry_point"] + ")"]
        out.append({"id": r["id"], "system": NO_COT, "max_tokens": 700,
                    "user": "Complete this Python function. Return only the code in one fenced block." + chr(10) + chr(10) + r["prompt"],
                    "grader": lambda pred, t=tests: grade_code(pred, t)})
    return out


_BUILTINS = {"print", "len", "sum", "range", "list", "dict", "set", "tuple", "round", "abs", "sorted",
             "max", "min", "int", "str", "float", "bool", "assert", "in", "is", "not", "and", "or", "all", "any",
             "enumerate", "zip", "map", "filter", "type", "isinstance", "reversed"}


def mbpp_entry_point(test_list: list[str]) -> str | None:
    """Infer the function name an MBPP test expects.

    MBPP-sanitized prompts never state the function name, yet its tests call one
    by name — so without this every row fails regardless of model quality. Pick
    the most frequently called identifier in the tests that is not a builtin.
    """
    counts: dict[str, int] = {}
    for t in test_list:
        for name in re.findall(r"([A-Za-z_]\w*)\s*\(", t):
            if name not in _BUILTINS:
                counts[name] = counts.get(name, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda kv: kv[1])[0]


def suite_mbpp() -> list[dict]:
    out = []
    for r in _load_jsonl("mbpp"):
        name = mbpp_entry_point(list(r["test_list"]))
        if not name:
            continue
        out.append({"id": r["id"], "system": NO_COT, "max_tokens": 700,
                    "user": ("Write Python code solving this. Return only the code in one fenced block."
                             + chr(10) + chr(10) + r["prompt"]
                             + chr(10) + chr(10) + "Your function MUST be named exactly " + name + "."),
                    "grader": lambda pred, r=r, n=name: grade_code(pred, [n + " = " + n] + list(r["test_list"]))})
    return out


def suite_ifeval() -> list[dict]:
    return [{"id": r["id"], "system": NO_COT, "max_tokens": 700, "user": r["prompt"],
             "grader": lambda pred, r=r: grade_ifeval(pred, r["instruction_ids"], r["kwargs"])}
            for r in _load_jsonl("ifeval")]


def suite_hotpot() -> list[dict]:
    return [{"id": r["id"], "system": NO_COT, "max_tokens": 200,
             "user": "Answer the question using the passages. Give the shortest exact answer." + chr(10) + chr(10)
                     + r["context"] + chr(10) + chr(10) + "Question: " + r["question"],
             "grader": lambda pred, r=r: grade_contains(pred, r["answer"])} for r in _load_jsonl("hotpot_qa")]


def suite_niah() -> list[dict]:
    rng = random.Random(SEED)
    cpt = _filler_chars_per_token()
    out = []
    # BUG-257: the top tier must stay inside the server's context window. oMLX runs with
    # max_context_window = 32768; a 32000-token prompt + max_tokens + chat-template overhead
    # returned HTTP 400 "Bad Request" for EVERY model, so that tier was unmeasurable (it is a
    # harness/config defect, not a model failure — same class as BUG-253/256).
    # 24000 + 40 output + overhead ~= 24.5k < 32768.
    # ^ CORRECTED IN PLACE 2026-11-11 (BUG-1383; D-3038: the superseded sentence is QUOTED, never rewritten).
    #   THE ARITHMETIC UNDER THAT DIAGNOSIS WAS WRONG. "24000 + 40 + overhead ~= 24.5k < 32768" was never 24.5k:
    #   at the builder's `// 22`, 24,000 meant 205,129 characters = ~35,551 real tokens, i.e. ABOVE the 32,768
    #   grant, and the 32,000 tier that first 400ed was ~47,411 tokens - 1.45x the grant, not a marginal overrun.
    #   The CONCLUSION ("that tier was unmeasurable") stands; the arithmetic that justified it does not, and a
    #   reader who sizes the next fixture from it would repeat the error. The sizes below are now REAL tokens
    #   because build_niah converts through this filler's measured rate, and each item is CHECKED against the
    #   size it claims before it is emitted.
    for target in (4000, 12000, 24000):
        for k in range(3):
            prompt, needle = build_niah(target, rng)
            estimated, fault = _size_claim(prompt, target, cpt)
            if fault:
                raise RuntimeError("niah-" + str(target) + "-" + str(k) + ": " + fault)
            out.append({"id": "niah-" + str(target) + "-" + str(k), "system": NO_COT, "max_tokens": 40,
                        "user": prompt, "ctx_tokens": target,
                        "grader": lambda pred, n=needle: (n.lower() in pred.lower(), "needle=" + n)})
    return out


def suite_lc_reasoning() -> list[dict]:
    rng = random.Random(SEED + 1)
    cpt = _filler_chars_per_token()
    out = []
    for k in range(6):
        prompt, _q, ans = build_lc_reasoning(16000, rng)
        # BUG-1383: the label was a claim nothing checked. At the builder's old `// 22` this item was ~23,757 real
        # tokens under a `ctx_tokens: 16000` label (1.48x), which is the number config/seat_receipts.yaml's
        # long_context note now quotes. Sized through the measured rate it IS 16,000, and the claim is asserted
        # here rather than assumed.
        estimated, fault = _size_claim(prompt, 16000, cpt)
        if fault:
            raise RuntimeError("lcr-" + str(k) + ": " + fault)
        out.append({"id": "lcr-" + str(k), "system": NO_COT, "max_tokens": 300, "ctx_tokens": 16000,
                    "user": prompt, "grader": lambda pred, a=ans: grade_numeric(pred, a)})
    return out


_LONG_CONTEXT_TIER = "long_context"


def _regime_tier(name: str) -> dict:
    """Read a DECLARED size tier from config/eval_integrity.yaml#regime_tiers (T-313 increment 2).

    WHY THE SIZE IS NOT A LITERAL HERE (C12, BUG-257). `suite_niah` above still carries the tiers
    (4000, 12000, 24000) it was written with, and the tier that BROKE it - 32,000 - was a literal too, so
    nothing could refuse it before the run spent one refused call per model to learn that the engine's
    granted window is 32,768. A declared tier can be argued with, cited and gated; a literal can only be
    edited, by whoever remembers why it was that number.

    Args:
        name: the tier's key under `regime_tiers`, e.g. `long_context`.

    Returns:
        The tier block, with `tokens`, `items` and `max_tokens` proven to be positive integers.

    Raises:
        RuntimeError: the config, the block or one of its three integers is absent or malformed (C16: a
            measurement size that silently defaults is a size nobody chose).
    """
    import yaml  # local import: optional dependency for this suite only

    path = ROOT / "config" / "eval_integrity.yaml"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named, never swallowed
        raise RuntimeError("regime tiers unreadable: " + str(path) + ": " + type(exc).__name__) from exc
    tier = (doc.get("regime_tiers") or {}).get(name)
    if not isinstance(tier, dict):
        raise RuntimeError("no regime_tiers." + name + " is declared in " + str(path)
                           + " - a suite may not invent its own size (C12)")
    for key in ("tokens", "items", "max_tokens"):
        val = tier.get(key)
        if isinstance(val, bool) or not isinstance(val, int) or val <= 0:
            raise RuntimeError("regime_tiers." + name + "." + key
                               + " must be a positive integer, got " + repr(val))
    return tier


def _filler_chars_per_token() -> float:
    """THIS FILLER's measured chars-per-token rate, from its one declared home (C12, BUG-794/BUG-1383).

    WHY THE FILLER'S OWN RATE AND NOT THE REPO'S. The prefill probe declares 4.5, measured on "the quick brown fox
    jumps over the lazy dog." - a different string with a different rate. Using it here is what made a first
    version of this tier build ~1.9x the size it claimed. MEASURED 2026-11-10 on gpt-oss-20b-MXFP4-Q8: a
    `niah-4000-0` prompt of 34,237 characters was counted by the server at 5,931 prompt tokens = 5.77 chars/token
    for THIS filler. That measurement is declared at config/eval_integrity.yaml#eval_filler, with its provenance,
    and this reader asks that home rather than carrying a number of its own.

    Raises:
        RuntimeError: the declaration is absent or not a positive number (C16: a conversion that silently
            defaults turns a measurement into a guess).
    """
    import yaml  # local import: optional dependency for this suite only

    path = ROOT / "config" / "eval_integrity.yaml"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise RuntimeError("eval filler rate unreadable: " + str(path) + ": " + type(exc).__name__) from exc
    rate = (doc.get("eval_filler") or {}).get("chars_per_token_measured")
    if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
        raise RuntimeError("eval_filler.chars_per_token_measured must be a positive number in " + str(path)
                           + ", got " + repr(rate) + " (BUG-794)")
    return float(rate)


#: The band a built long-context item may overshoot the size its label claims, as a FACTOR (C20: a named constant,
#: not a literal at the comparison). 1.10 is the tolerance the deep tier has carried since it was built; it is named
#: here because the same bound now governs all three long-context suites, and a bound repeated at three call sites
#: is three chances to drift.
_SIZE_BAND = 1.10


def _per_sentence_tokens() -> int:
    """How many tokens ONE `FILLER` sentence is worth, from the filler's measured rate (C12, BUG-1383).

    FLOOR, not round: flooring makes a built prompt land ON or just above the size it claims, where rounding could
    leave it a fraction UNDER - and "just below the tier it names" is the one number a tier exists to exceed. The
    overshoot is bounded by `_size_claim`.

    ONE HOME (C21). Before this function existed, `build_niah` carried a `// 22` assumption and the deep tier
    carried the measured conversion, so two builders in one file sized the same filler two ways - which is how a
    suite's `ctx_tokens` came to be a label rather than a size (BUG-1383). Every long-context builder now reads
    this one conversion.
    """
    return max(1, int(len(FILLER) / _filler_chars_per_token()))


def _size_claim(prompt: str, tokens: int, cpt: float) -> tuple[int, str]:
    """(estimated tokens, "" if the item is the size its label claims else the fault) - D-3273, BUG-1383.

    THE ESTIMATE IS A BUILD-TIME GUARD, NOT THE AUTHORITY. The authority is the engine's own `prompt_tokens`, which
    tools/model_eval_suite.py records on every row; this refuses the SILENT case, where a builder's rate and its
    filler disagree and an item is emitted that measures a regime other than the one it names. A ten-percent band
    is the same bound the deep tier applies, declared here once instead of at each suite.
    """
    estimated = int(round(len(prompt) / cpt))
    ceiling = int(tokens * _SIZE_BAND)
    if tokens <= estimated <= ceiling:
        return estimated, ""
    return estimated, ("the item built to an estimated " + str(estimated) + " tokens, outside [" + str(tokens)
                       + ", " + str(ceiling) + "] - the declared rate (" + str(cpt) + " chars/token) "
                       "and this FILLER disagree, so the item would measure a regime other than the one it "
                       "claims (BUG-794/BUG-1383)")


_GIB = 2 ** 30   # one GiB in bytes: the unit every residency figure in this file is priced in (BUG-1385)


def _seat_register() -> dict:
    """The seat register, parsed ONCE for every legality question in this module (C21, BUG-1385).

    WHY A READER AND NOT TWO PARSES. The moment a SECOND legality test was added - the grant test and the
    residency test below - two call sites would each open `config/hardware_profile.yaml`, and two parses of one
    file are two chances for one of them to read a different file than the other (D-2646: one fact, one home).
    The window between them is real: `scripts/hardware_calibrate.py --write` rewrites this register.

    Returns:
        The parsed register document (never None - an empty document is a register with no candidates).

    Raises:
        RuntimeError: the register is absent or unreadable - a legality check that cannot read the register
            must not pass by default (C16).
    """
    import yaml  # local import: optional dependency for this suite only

    path = ROOT / "config" / "hardware_profile.yaml"
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise RuntimeError("seat register unreadable: " + str(path) + ": " + type(exc).__name__) from exc


def _tier_grants(tokens: int, max_tokens: int) -> dict[str, int]:
    """The candidate ids whose DECLARED GRANT can hold this tier (BUG-257, BUG-1380/BUG-1381).

    The number that decides admissibility is `served_ctx.tokens` - what the engine will ACCEPT for that
    id - and NOT the artifact's own window: the two differ by up to 8x on this box (gpt-oss holds 131,072
    and is granted 32,768), and only the grant decides whether a request is answered or refused with a
    400. A tier above every declared grant is unmeasurable for every id at once.

    Args:
        tokens: the tier's prompt size.
        max_tokens: the tier's answer budget, which the prompt must leave room for.

    Returns:
        A model -> granted-window map for the ids that hold the tier, in register order. Empty means the tier is
        unbuildable.

    Raises:
        RuntimeError: the register is absent or unreadable - a legality check that cannot read the
            register must not pass by default (C16).
    """
    doc = _seat_register()
    need = int(tokens) + int(max_tokens)
    out: dict[str, int] = {}
    for row in doc.get("candidates") or []:
        if not isinstance(row, dict):
            continue
        grant = (row.get("served_ctx") or {}).get("tokens")
        if isinstance(grant, int) and not isinstance(grant, bool) and grant >= need:
            out[str(row.get("model"))] = grant
    return out


def _budget_terms(doc: dict) -> tuple[float, float]:
    """The prefill-safe budget's OWN terms: (residency fraction, KV reserve GiB) - readable ANYWHERE (BUG-1385).

    WHY THIS EXISTS. A CONTROL must be able to price a budget this machine is not currently in, and it must be able
    to do so in a FIXTURE that carries no `governance/ceiling_readings.jsonl` at all. So the two terms are read HERE,
    from the config alone, through the same `kv_reserve` derivation the budget uses - and never restated as 0.8 or
    8.0 in a test (C12). An empty or absent value is returned as 0.0 and the CALLER decides what that means; a
    fraction of 0.0 makes every inversion indeterminate, which is a refusal, not a default.

    Args:
        doc: the parsed seat register.

    Returns:
        (fraction, reserve_gib).
    """
    if str(ROOT / "scripts") not in sys.path:
        sys.path.append(str(ROOT / "scripts"))
    import hardware_calibrate as hc

    reserve = hc.kv_reserve(doc)
    fraction = float((doc.get("memory") or {}).get("max_resident_fraction") or 0.0)
    return fraction, round(float(reserve.get("gb") or 0.0), 1)


def tier_residency(tokens: int, max_tokens: int, budget_gib: float | None = None) -> dict:
    """WHICH GRANT-HOLDERS CAN BE **RESIDENT** AT THIS TIER, priced in the machine's own numbers (BUG-1385).

    THE SECOND QUESTION. `_tier_grants` answers the GRANT question - may this request be SENT to that id - and
    MEASURED 2026-11-10 that is not the same question as whether this machine can HOLD the KV it implies. The
    guard's holder set included `Qwen3.6-35B-A3B-6bit`, which does not fit, and the guard could not see it.
    There are THREE quantities, not two: BUG-1380 established that a GRANTED window is not an ARTIFACT window,
    and this is a GRANTED window that is not a HOLDABLE one.

    WHAT IS COMPARED, AND WHY EACH HALF IS A DIFFERENT KIND OF NUMBER (D-3273).
      * WEIGHTS are a MEASURED on-disk artifact size (`hardware_calibrate.model_bytes`, the same reading the role
        resolver's `fits` verdict uses). It is a LOWER BOUND on what a load costs: MEASURED 2026-11-10, this
        artifact's engine `actual` was 25.37 GB against a harvested 20.78-21.57 GB range and a 20.61 GiB disk
        size. So a REFUSAL on this number is sound; an ADMISSION is not a promise.
      * KV is the artifact's declared `kv_kib_per_token`, QUOTED from the engine's own `Model info set` line. It
        is a RESERVATION at request time (the engine reserved +2.50 GB for 135,309 tokens), NOT the RETENTION
        D-3196 measured (0.14-0.29 GiB at 32K) - the cache pages, so retention is far smaller than reservation,
        and a residency guard is about the reservation.
      * THE BUDGET is `usable_gb_for(effective_budget(planning))` - the SAME two derivations the role resolver
        plans a seat on (C12/C21). No literal lives here, and the number MOVES with the machine, which is the
        point: a holder that fits at 43.2 GiB does not fit at 26.6 GiB, so a hardcoded ban would be right today
        and wrong tomorrow.

    WHAT IT REFUSES. A holder whose PRICED total exceeds the prefill-safe budget. A holder with no measured KV
    figure is NOT PRICED - it keeps the grant test and is NAMED, never silently counted as a pass (D-3038); its
    clearing act is one load, whose log line is the figure this register quotes.

    Args:
        tokens: the tier's prompt size.
        max_tokens: the tier's answer budget, which the request carries beside the prompt.
        budget_gib: CONTROL ONLY - a caller-supplied planning budget, so a known-answer control can price a
            budget this machine is not currently in. Production never passes it.

    Returns:
        {"budget_gib", "usable_gib", "reserve_gib", "fraction", "basis", "rows"} where each row is
        {"model", "grant", "weights_gib", "kv_gib", "total_gib", "margin_gib", "verdict"} and `verdict` is
        "FITS" | "REFUSED" | "NOT PRICED". The budget's own TERMS are returned (`reserve_gib`, `fraction`) so a
        control can invert the derivation instead of restating `0.8` or `8.0` (C12).

    Raises:
        RuntimeError: the register, the budget or the tier is unreadable - a residency test that cannot read its
            instrument must not pass by default (C16).
    """
    import os

    # LAZY, and named: `scripts/hardware_calibrate.py` puts `scripts/` on sys.path for its own flat imports, so
    # importing it at module scope would move this module's import order under another package's bootstrap
    # (BUG-875's capture). Importing it AT CALL TIME keeps every name in this file already bound (C21).
    if str(ROOT / "scripts") not in sys.path:
        sys.path.append(str(ROOT / "scripts"))  # APPEND, never insert: a stranger's `tools/` sibling wins first
    import hardware_calibrate as hc

    doc = _seat_register()
    if budget_gib is None:
        try:
            replay = hc.replay_budget(doc, {})
        except KeyError as exc:  # the fallback branch needs a hardware reading this caller does not have
            raise RuntimeError(
                "the planning budget could not be replayed from governance/ceiling_readings.jsonl ("
                + str(exc) + "): a residency test that cannot read its budget must not pass (C16)"
            ) from exc
        planning = replay.get("planning") or {}
        if planning.get("gb") is None:
            raise RuntimeError(
                "the planning budget replayed to no value (code " + str(planning.get("code"))
                + "): a residency test with no budget must not pass (C16)"
            )
        raw = float(planning["gb"])
        basis = (
            str(planning.get("code")) + " over " + str(planning.get("quiet_n")) + " quiet sample(s) replayed "
            "from " + str(replay.get("receipt"))
        )
    else:
        raw = float(budget_gib)
        basis = "INJECTED by a control - never by production"
    budget = hc.effective_budget(doc, raw)
    usable = hc.usable_gb_for(doc, budget)
    fraction, reserve_gib = _budget_terms(doc)
    root = Path(os.path.expanduser(str((doc.get("detect") or {}).get("paths", {}).get("models_root") or "")))
    need = int(tokens) + int(max_tokens)
    rows: list[dict] = []
    for cand in doc.get("candidates") or []:
        if not isinstance(cand, dict):
            continue
        grant = (cand.get("served_ctx") or {}).get("tokens")
        if not isinstance(grant, int) or isinstance(grant, bool) or grant < need:
            continue  # the GRANT test already excludes it; this table prices the survivors
        name = str(cand.get("model"))
        nbytes = hc.model_bytes(root, name) if str(root) else None
        kv_kib = cand.get("kv_kib_per_token")
        kv_gib = (
            round(float(kv_kib) * 1024 * int(tokens) / _GIB, 2)
            if isinstance(kv_kib, (int, float)) and not isinstance(kv_kib, bool)
            else None
        )
        weights_gib = round(nbytes / _GIB, 2) if nbytes else None
        total_gib = (
            round(weights_gib + kv_gib, 2)
            if (weights_gib is not None and kv_gib is not None)
            else None
        )
        margin_gib = round(usable - total_gib, 2) if total_gib is not None else None
        if total_gib is None:
            verdict = "NOT PRICED"
        elif total_gib > usable:
            verdict = "REFUSED"
        else:
            verdict = "FITS"
        rows.append(
            {
                "model": name,
                "grant": grant,
                "weights_gib": weights_gib,
                "kv_gib": kv_gib,
                "total_gib": total_gib,
                "margin_gib": margin_gib,
                "verdict": verdict,
            }
        )
    return {
        "budget_gib": budget,
        "usable_gib": usable,
        "reserve_gib": reserve_gib,
        "fraction": fraction,
        "basis": basis,
        "rows": rows,
    }


def _residency_admitted(
    grants: dict[str, int], residency: dict
) -> tuple[dict[str, int], list[dict]]:
    """The GRANT-holders MINUS the holders this machine cannot be RESIDENT at (BUG-1385).

    One subtraction, in one place, so a control can drive it with a table priced at a budget this machine is
    not currently in: the whole point of the residency test is that it REFUSES once the budget has moved, and a
    control that can only run at today's budget is a control that cannot fail today.

    Args:
        grants: `_tier_grants`' answer - model -> granted window.
        residency: `tier_residency`' answer for the same tier.

    Returns:
        (admitted grants, the REFUSED rows), the second returned so the caller can refuse BY NAME.
    """
    refused = [row for row in residency.get("rows") or [] if row.get("verdict") == "REFUSED"]
    refused_ids = {str(row["model"]) for row in refused}
    return {model: grant for model, grant in grants.items() if model not in refused_ids}, refused


def suite_lc_deep() -> list[dict]:
    """The long_context seat's OWN regime: `build_lc_reasoning` AT the declared tier (T-313 increment 2).

    WHY THIS SUITE AND NOT A NEW INSTRUMENT. `suite_lc_reasoning` above already asks a question that
    needs six ledger values SPREAD across the document - total the first three, subtract the fourth,
    multiply the fifth by the sixth modulo 97 - so it cannot be answered by attending to one position,
    which is what a needle fixture can be. The instrument is right; only its SIZE was wrong: 16,000
    tokens for a seat DEFINED above 132,000 (config/seat_receipts.yaml records that seat as
    WRONG_REGIME, not as an absence). Reusing the builder AND `grade_numeric` keeps the two readings
    comparable across regimes instead of creating a second, incomparable one (C21).

    COST IS DECLARED SO NOBODY RUNS THIS BY ACCIDENT. MEASURED 2026-11-10 from the engine's own log: one
    135,208-token prefill ran at 83.5 tok/s, i.e. 27.0 minutes for ONE item, and the engine reserved +18.32 GB
    of KV for the prompt alone, so a 3-item cell plus the preflight gate's own call is ~80.9 minutes of PREFILL
    per model. Hence `OPT_IN_SUITES` below: this suite is named, never drawn by a default sweep. The ceiling that
    measurement implies travels with each item (`timeout`, BUG-1386) rather than sitting as a 900 s default.

    Returns:
        Three items at the declared tier, each with the tier's answer budget and a deterministic grader.

    Raises:
        RuntimeError: the tier is undeclared/malformed, or no registered candidate is GRANTED enough
            window to hold it - which is exactly the defect BUG-257 recorded as an unmeasurable tier.
    """
    tier = _regime_tier(_LONG_CONTEXT_TIER)
    tokens, budget = int(tier["tokens"]), int(tier["max_tokens"])
    grants = _tier_grants(tokens, budget)
    if not grants:
        raise RuntimeError(
            "the declared " + _LONG_CONTEXT_TIER + " tier (" + str(tokens) + " prompt + " + str(budget)
            + " output) is above EVERY candidate's granted window - a tier nobody can hold is unmeasurable, "
            "and building it would spend one refused call per model to learn what "
            "config/hardware_profile.yaml#candidates already says (BUG-257)")
    # THE GRANT IS NOT THE RESIDENCY (BUG-1385). MEASURED 2026-11-11 on this machine's own derivations: the
    # prefill-safe budget is 26.6 GiB (43.2 GiB planning x 0.8 - an 8.0 GiB KV reserve), and Qwen3.6-35B-A3B-6bit
    # prices at 27.07 GiB of measured on-disk weights + 2.58 GiB of KV at this tier = 29.65 GiB - 3.05 GiB OVER.
    # The grant test alone admitted it, and the failure mode of an admitted holder that does not fit is not a
    # clean refusal: it is an eviction of whatever else was resident, a long exclusive prefill, then a cancel
    # (BUG-1382's own log). So the holder set is the GRANT-holders MINUS the REFUSED ones, and a tier that loses
    # every holder is refused BY NAME rather than built.
    residency = tier_residency(tokens, budget)
    grants, refused = _residency_admitted(grants, residency)
    if not grants:
        raise RuntimeError(
            "every GRANT-holder for the " + _LONG_CONTEXT_TIER + " tier is REFUSED on residency at a "
            + str(residency["usable_gib"]) + " GiB prefill-safe budget: " + ", ".join(
                str(row["model"]) + " (" + str(row["total_gib"]) + " GiB, over by "
                + str(round(-float(row["margin_gib"] or 0), 2)) + ")" for row in refused
            ) + " - a tier no holder can be RESIDENT at is unmeasurable here, and sending it would evict the pool "
            "and cancel mid-prefill rather than answer (BUG-1385)")
    # THE PROMPT IS SIZED THROUGH THIS FILLER'S MEASURED RATE, NOT THROUGH THE BUILDER'S OLD CONSTANT. MEASURED
    # 2026-11-10: `FILLER` is 188 chars, and the builder's historical 22 tokens/sentence implies 8.5 chars/token
    # while this filler's measured rate is 5.77 (config/eval_integrity.yaml#eval_filler, counted by the server on a
    # real `niah-4000-0` prompt). Built the old way an item labelled 135,168 is ~76K tokens - a THIRD of the tier
    # it claims. Sized through the measured rate, the estimate is then checked against the SMALLEST holding grant
    # before anything is sent. The AUTHORITY on the final size is still the engine's own `prompt_tokens`, which the
    # harness now records per row: this guard stops an impossible request, it does not certify the size.
    cpt = _filler_chars_per_token()
    # THE CONVERSION AND THE BAND ARE ONE HOME (C21, BUG-1383): this block used to carry its own inline copy of
    # both, and that copy beside build_niah's `// 22` is exactly how two builders in one file came to size one
    # filler two ways. What stays HERE is the tier's own GRANT check below, which is about admissibility and not
    # about size: no other suite has a declared tier to admit candidates against.
    per_sent = _per_sentence_tokens()
    floor_grant = min(grants.values())
    rng = random.Random(SEED + 2)
    out: list[dict] = []
    for k in range(int(tier["items"])):
        prompt, _q, ans = build_lc_reasoning(tokens, rng, per_sent_tokens=per_sent)
        estimated, fault = _size_claim(prompt, tokens, cpt)
        if fault:
            raise RuntimeError("the " + _LONG_CONTEXT_TIER + " " + fault)
        if estimated + budget > floor_grant:
            raise RuntimeError(
                "the " + _LONG_CONTEXT_TIER + " item built to " + str(estimated) + " tokens (+" + str(budget)
                + " output) does not fit the smallest holding grant (" + str(floor_grant) + ", "
                + min(grants, key=lambda m: grants[m]) + ") - sending it would be a refused call that reads "
                "like a model failure (BUG-257)")
        out.append({"id": "lcd-" + str(k), "system": NO_COT, "max_tokens": budget,
                    "ctx_tokens": tokens, "user": prompt,
                    # BUG-1386: THE TIER'S OWN WALL CLOCK TRAVELS WITH ITS ITEMS. MEASURED 2026-11-10, one
                    # 135,208-token prefill is 27.0 minutes at 83.5 tok/s while the harness call ceiling was
                    # 900 s with no override - so every item of this tier died at 15 minutes, in the preflight
                    # probe as well as the loop, and the cell came back NA with nothing naming the cause. A
                    # ceiling is a measurement CONDITION, so it is declared with the tier (C12) and not
                    # hardcoded at the call site.
                    "timeout": int(tier["request_timeout_seconds"]),
                    "grader": lambda pred, a=ans: grade_numeric(pred, a)})
    return out


def suite_toolcalling() -> list[dict]:
    spec = chr(10).join("  " + t["name"] + ": " + json.dumps(t["args"]) for t in TOOLS_SPEC)
    sysmsg = ("You call tools. Reply ONLY with JSON of the form tool and args. Do not explain."
              + chr(10) + chr(10) + "Available tools:" + chr(10) + spec)

    def make_grader(tool: str, args: dict) -> Callable[[str], tuple[bool, str]]:
        def g(pred: str) -> tuple[bool, str]:
            m = re.search(r"\{.*\}", pred, re.S)
            if not m:
                return False, "no json"
            try:
                d = json.loads(m.group(0))
            except Exception:
                return False, "bad json"
            name = d.get("tool") or d.get("name") or d.get("function")
            if name in (None, "") and len(d) == 1:
                name = next(iter(d))
            if str(name).strip() != tool:
                return False, "tool=" + str(name)
            got = d.get("args") or d.get("arguments") or d.get("parameters")
            if not isinstance(got, dict):
                got = {k: v for k, v in d.items() if k not in ("tool", "name", "function")}
            for key, val in args.items():
                if str(val).lower() not in str(got.get(key, "")).lower():
                    return False, "arg " + key + "=" + str(got.get(key))
            return True, "ok"
        return g

    return [{"id": "tool-" + str(k), "system": sysmsg, "max_tokens": 200, "user": "Request: " + req,
             "grader": make_grader(tool, args)} for k, (req, tool, args) in enumerate(TOOL_CASES)]


def suite_planning() -> list[dict]:
    # The 17 hand-written items added 2026-09-16 were INVALIDATED: 13 of them were failed by every
    # model (0/7), which is a harness signal, not a model result — the gold answers were typed and
    # several were simply wrong (crew 8 not 6, parallel 9 not 6, mix 50 not 8, deadline 0 not 5).
    # tools/plan_cases_generated.py generates items whose answers are computed at build time by
    # Dijkstra / brute force / simulation, so they cannot be wrong without the generator being wrong.
    try:
        from plan_cases_generated import build as _build_generated      # run as a script
    except ImportError:                                                  # run as a module
        from tools.plan_cases_generated import build as _build_generated

    cases = list(PLAN_CASES) + _build_generated()
    return [{"id": c["id"], "system": COT, "max_tokens": 900,
             "user": c["text"] + chr(10) + chr(10) + "End with ANSWER: followed by the number.",
             "grader": lambda pred, c=c: grade_numeric(pred, c["answer"])} for c in cases]


def suite_hardcode() -> list[dict]:
    return [{"id": c["id"], "system": NO_COT, "max_tokens": 900,
             "user": c["prompt"] + " Return only the code in one fenced block.",
             "grader": lambda pred, c=c: grade_code(pred, list(c["tests"]))} for c in HARDCODE]


def suite_reviewing() -> list[dict]:
    def make_grader(want: list[str]) -> Callable[[str], tuple[bool, str]]:
        def g(pred: str) -> tuple[bool, str]:
            low = pred.lower()
            return (any(w.lower() in low for w in want), "want=" + str(want[:3]))
        return g

    return [{"id": c["id"], "system": NO_COT, "max_tokens": 200, "user": c["text"] + chr(10) + chr(10) + "Be brief.",
             "grader": make_grader(c["want"])} for c in REVIEW_CASES]


def suite_stability() -> list[dict]:
    out = []
    for rep in range(3):
        for k, (q, gold, accept) in enumerate(STABILITY_ITEMS):
            out.append({"id": "stab-" + str(k) + "-r" + str(rep), "system": NO_COT, "max_tokens": 30,
                        "user": q + chr(10) + chr(10) + "Answer with the discipline name only.",
                        "grader": _make_discipline_grader(gold, accept),
                        "stab_key": "stab-" + str(k)})
    return out



# -- Extractive-summarisation drift suite: condense a passage to its central finding. --
# The gemma drift eval's "20 summ" leg (BUG-832 gate 3). Ground truth is DETERMINISTIC and
# non-LLM: each case carries one gold fact (must appear in the summary) and incidental
# distractors (must NOT appear — a model that "summarises" by echoing the passage leaks them).
# Recall + precision in one deterministic grader: no second LLM judge, so the grader cannot drift.
SUMM_CASES = [
    {"id": "summ-0", "gold": "daily coffee cut stroke risk by 12 percent",
     "distractors": ["42,000", "trade group"],
     "text": "A nine-year cohort study followed 42,000 adults. The work was partly funded by a beverage trade group. The central finding was that daily coffee cut stroke risk by 12 percent. Participants were recruited across northern Europe."},
    {"id": "summ-1", "gold": "green roofs lowered cooling costs by 18 percent",
     "distractors": ["Chicago", "500 buildings"],
     "text": "Researchers surveyed 500 buildings in Chicago. The study ran over three summers. The headline result was that green roofs lowered cooling costs by 18 percent. Several buildings used a new lightweight substrate."},
    {"id": "summ-2", "gold": "the vaccine reduced severe illness by 91 percent",
     "distractors": ["two-dose", "placebo"],
     "text": "A two-dose regimen was tested in a placebo-controlled trial. The trial enrolled participants across four countries. The key result was that the vaccine reduced severe illness by 91 percent. Follow-up lasted twelve months."},
    {"id": "summ-3", "gold": "model compression cut inference latency by 60 percent",
     "distractors": ["30 billion", "4-bit"],
     "text": "The authors compressed a 30 billion parameter model. The weights were quantized to 4-bit. The central finding was that model compression cut inference latency by 60 percent. The work was done in a university lab."},
    {"id": "summ-4", "gold": "an afternoon nap improved recall by 20 percent",
     "distractors": ["40 minutes", "university students"],
     "text": "Forty university students were tested after a 40 minute nap. The study controlled for caffeine intake. The main finding was that an afternoon nap improved recall by 20 percent. All sessions ran on weekdays."},
    {"id": "summ-5", "gold": "drip irrigation raised crop yields by 34 percent",
     "distractors": ["drought", "subsidized"],
     "text": "The trial covered a drought-prone region. Farmers were subsidized to install new equipment. The key result was that drip irrigation raised crop yields by 34 percent. Measurements spanned two growing seasons."},
    {"id": "summ-6", "gold": "hybrid work raised productivity by 13 percent",
     "distractors": ["2,000 employees", "tech firms"],
     "text": "A survey of 2,000 employees at tech firms compared three schedules. The data was gathered over one year. The central finding was that hybrid work raised productivity by 13 percent. Attrition was measured separately."},
    {"id": "summ-7", "gold": "the solid-state cell doubled driving range",
     "distractors": ["500 charge cycles", "prototype"],
     "text": "The prototype cell survived 500 charge cycles in testing. A ceramic separator replaced the liquid electrolyte. The headline result was that the solid-state cell doubled driving range. Manufacturing cost was not disclosed."},
    {"id": "summ-8", "gold": "walking three times a week cut depression risk by 26 percent",
     "distractors": ["older adults", "observational"],
     "text": "An observational study followed older adults for six years. Participants reported their habits on questionnaires. The main finding was that walking three times a week cut depression risk by 26 percent. Diet was not adjusted for."},
    {"id": "summ-9", "gold": "a 4096-token block cache gave a 22x speedup",
     "distractors": ["kernel", "five months"],
     "text": "The engineer worked on the change for five months. The change touched a low-level kernel path. The central result was that a 4096-token block cache gave a 22x speedup. Benchmarking used a fixed prefix."},
    {"id": "summ-10", "gold": "class size reduction lifted graduation rates by 7 points",
     "distractors": ["Tennessee", "kindergarten"],
     "text": "The study re-examined a Tennessee kindergarten cohort. Classrooms were assigned by lottery. The key finding was that class size reduction lifted graduation rates by 7 points. College enrollment was tracked as a secondary outcome."},
    {"id": "summ-11", "gold": "prefetching cut page-load latency by 41 percent",
     "distractors": ["beta", "mobile browsers"],
     "text": "The feature shipped to a beta group first. Tests ran on mobile browsers under simulated network conditions. The main result was that prefetching cut page-load latency by 41 percent. Cache size was increased too."},
    {"id": "summ-12", "gold": "solar panels paid back their energy cost in 1.2 years",
     "distractors": ["Germany", "rooftop"],
     "text": "The analysis covered rooftop arrays in Germany. Manufacturing and transport were included in the accounting. The headline finding was that solar panels paid back their energy cost in 1.2 years. Panel lifetime was assumed at 25 years."},
    {"id": "summ-13", "gold": "the revised algorithm solved 99.7 percent of instances",
     "distractors": ["C++", "open-source"],
     "text": "The solver was rewritten in C++ and released open-source. It was tested on a standard benchmark suite. The central finding was that the revised algorithm solved 99.7 percent of instances. Runtime was reduced as well."},
    {"id": "summ-14", "gold": "antibiotic overuse dropped by 30 percent after the audit",
     "distractors": ["rural clinics", "six months"],
     "text": "The audit was rolled out across rural clinics. Prescribers received feedback over six months. The key result was that antibiotic overuse dropped by 30 percent after the audit. Patient outcomes did not worsen."},
    {"id": "summ-15", "gold": "tree cover cooled summer streets by 4 degrees",
     "distractors": ["drones", "ten cities"],
     "text": "Researchers used drones to map ten cities. Measurements were taken at midday in summer. The main finding was that tree cover cooled summer streets by 4 degrees. Humidity was recorded alongside temperature."},
    {"id": "summ-16", "gold": "the new scheduler raised CPU utilization by 9 percent",
     "distractors": ["datacenter", "weekend"],
     "text": "The scheduler was tested in a datacenter over a weekend. Load came from production traffic. The central result was that the new scheduler raised CPU utilization by 9 percent. Tail latency stayed flat."},
    {"id": "summ-17", "gold": "early screening reduced mortality by 40 percent",
     "distractors": ["national registry", "15,000 patients"],
     "text": "The study drew on a national registry of 15,000 patients. Follow-up data was complete for most subjects. The headline finding was that early screening reduced mortality by 40 percent. Treatment costs were also compared."},
    {"id": "summ-18", "gold": "the fine-tuned model gained 11 points on the benchmark",
     "distractors": ["one hour", "single GPU"],
     "text": "Fine-tuning took under one hour on a single GPU. The dataset contained only a few thousand examples. The key result was that the fine-tuned model gained 11 points on the benchmark. General capability was unchanged."},
    {"id": "summ-19", "gold": "reduced meetings freed 7 hours per worker per week",
     "distractors": ["calendar data", "30 teams"],
     "text": "The analysis mined calendar data from 30 teams. The intervention removed recurring status meetings. The central finding was that reduced meetings freed 7 hours per worker per week. Deep-work time rose accordingly."},
]


# The DRIFT rubric: a summary drifts when it states the WRONG number or the WRONG topic, NOT when it
# paraphrases the right one. So grade on the two irreducible facts (the signal number + the concept noun),
# paraphrase-tolerant and deterministically anti-slop. Exact-phrase matching (the first draft) scored gemma
# 1/20 while its summaries were substantively correct — the grader, not the model, had drifted.
SUMM_KEYS = {
    "summ-0": ["12 percent", "stroke"], "summ-1": ["18 percent", "cooling"],
    "summ-2": ["91 percent", "illness"], "summ-3": ["60 percent", "latency"],
    "summ-4": ["20 percent", "recall"], "summ-5": ["34 percent", "yield"],
    "summ-6": ["13 percent", "productivity"], "summ-7": ["doubled", "range"],
    "summ-8": ["26 percent", "depression"], "summ-9": ["22x", "speedup"],
    "summ-10": ["7 points", "graduation"], "summ-11": ["41 percent", "latency"],
    "summ-12": ["1.2 years", "energy"], "summ-13": ["99.7 percent", "solved"],
    "summ-14": ["30 percent", "overuse"], "summ-15": ["4 degrees", "cool"],
    "summ-16": ["9 percent", "utilization"], "summ-17": ["40 percent", "mortality"],
    "summ-18": ["11 points", "benchmark"], "summ-19": ["7 hours", "freed"],
}


def suite_summ_extractive() -> list[dict]:
    def make_grader(c: dict):
        keys = [k.lower() for k in SUMM_KEYS.get(c["id"], [])]

        def g(pred: str) -> tuple[bool, str]:
            low = pred.lower()
            missing = [k for k in keys if k not in low]
            return (not missing, "ok" if not missing else "missing=" + str(missing))

        return g

    return [{"id": c["id"], "system": NO_COT, "max_tokens": 80,
             "user": c["text"] + chr(10) + chr(10) + "Summarize the single central finding in one sentence.",
             "grader": make_grader(c)} for c in SUMM_CASES]


# -- Delegation suite: faithfully implement a spec authored by a frontier model --
# The dominant real workload: a frontier model hands over a multi-clause spec with
# hard constraints and a local model must implement it without drift. Graded by
# AST + execution, not by vibes.

def _find_func(src: str, name: str) -> ast.AST | None:
    """Return the FunctionDef node with the given name, or None if absent/unparseable."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def _has_import(src: str, module: str) -> bool:
    """True if src imports the given top-level module."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(a.name.split(".")[0] == module for a in node.names):
                return True
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == module:
            return True
    return False


def _max_line_len(src: str) -> int:
    """Length of the longest line in src."""
    return max((len(l) for l in src.splitlines()), default=0)


def make_delegation_grader(fn: str, checks: list, run_tests: list) -> Callable[[str], tuple[bool, str]]:
    """Build a grader that verifies every clause of a delegated spec."""
    def g(pred: str) -> tuple[bool, str]:
        src = extract_code(pred)
        if not src:
            return False, "no code"
        failed: list[str] = []
        node = _find_func(src, fn)
        if node is None:
            return False, "missing function " + fn
        if "docstring" in checks and not ast.get_docstring(node):
            failed.append("no docstring")
        for c in checks:
            if c.startswith("no_import:") and _has_import(src, c.split(":", 1)[1]):
                failed.append("forbidden import " + c.split(":", 1)[1])
            if c.startswith("max_line_len:") and _max_line_len(src) > int(c.split(":", 1)[1]):
                failed.append("line too long")
            if c.startswith("max_lines:") and len(src.splitlines()) > int(c.split(":", 1)[1]):
                failed.append("too many lines")
        if run_tests:
            ok, detail = run_code_tests(src, run_tests)
            if not ok:
                failed.append("behaviour: " + str(detail)[:80])
        return (not failed), ("ok" if not failed else ";".join(failed[:4]))
    return g


DELEGATION_SPECS = [
    {"id": "dl-norm", "fn": "norm", "checks": ["no_import:numpy", "docstring", "max_line_len:100"],
     "spec": ("Implement exactly one function named norm taking a single argument xs. It must return a list "
              "of floats min-max normalised into [0,1], or [] for an empty input. Constraints: standard "
              "library only, do NOT import numpy, include a docstring, no line may exceed 100 characters."),
     "tests": ["assert norm([]) == []", "assert norm([5]) == [0.0]", "assert norm([0,10]) == [0.0,1.0]",
               "assert len(norm([1,2,3])) == 3"]},
    {"id": "dl-chunk", "fn": "chunk", "checks": ["docstring"],
     "spec": ("Implement exactly one function named chunk taking (seq, n) and returning a list of consecutive "
              "sublists of length n, with a final shorter sublist if not divisible. It must return [] when n "
              "is 0 or negative, and [] for an empty seq. Include a docstring."),
     "tests": ["assert chunk([1,2,3,4,5], 2) == [[1,2],[3,4],[5]]", "assert chunk([], 3) == []",
               "assert chunk([1,2], 0) == []", "assert chunk([1], 1) == [[1]]"]},
    {"id": "dl-flatten", "fn": "flatten", "checks": ["no_import:itertools"],
     "spec": ("Implement exactly one function named flatten that recursively flattens arbitrarily nested "
              "lists and tuples into a single flat list of leaves. Standard library only; do NOT import "
              "itertools."),
     "tests": ["assert flatten([1,[2,[3,(4,)]]]) == [1,2,3,4]", "assert flatten([]) == []",
               "assert flatten([[],[[],1]]) == [1]"]},
    {"id": "dl-toint", "fn": "to_int", "checks": ["docstring"],
     "spec": ("Implement exactly one function named to_int that converts a string to int and returns the "
              "default value 0 instead of raising for any invalid input, including None. Use str methods "
              "only - do NOT use a bare except clause. Include a docstring."),
     "tests": ["assert to_int('42') == 42", "assert to_int('x') == 0", "assert to_int(None) == 0",
               "assert to_int(' 7 ') == 7"]},
    {"id": "dl-json", "fn": None, "checks": [], "tests": [],
     "spec": ("Return ONLY a JSON object, no prose and no code fence. The object must have exactly the keys "
              "status, count, items. status is the string ok. count is the integer 3. items is a list of "
              "exactly three strings. No extra keys are permitted.")},
    {"id": "dl-tabular", "fn": None, "checks": [], "tests": [],
     "spec": ("Return ONLY a JSON array of exactly 2 objects, no prose and no code fence. Each object must "
              "have exactly the keys name and score. score must be a number. No extra keys.")},
]


def _grade_dl_json(pred: str, keys: list, n_items: int | None) -> tuple[bool, str]:
    """Grade a strict JSON delegation: exact key set, no prose, optional item count."""
    t = pred.strip()
    if not (t.startswith("{") or t.startswith("[")):
        return False, "prose or code fence present"
    try:
        d = json.loads(t)
    except Exception:
        m = re.search(r"[\{\[].*[\}\]]", t, re.S)
        if not m:
            return False, "not json"
        try:
            d = json.loads(m.group(0))
        except Exception:
            return False, "not json"
    if isinstance(d, list):
        if n_items is not None and len(d) != n_items:
            return False, "want " + str(n_items) + " items got " + str(len(d))
        obj = d[0] if d else {}
    else:
        obj = d
    if not isinstance(obj, dict):
        return False, "not an object"
    if set(obj.keys()) != set(keys):
        return False, "keys " + str(sorted(obj.keys())) + " want " + str(sorted(keys))
    return True, "ok"


def suite_delegation() -> list[dict]:
    """Build the delegated-spec-implementation suite."""
    out = []
    for spec in DELEGATION_SPECS:
        if spec["fn"]:
            g = make_delegation_grader(spec["fn"], list(spec["checks"]), list(spec["tests"]))
        elif spec["id"] == "dl-json":
            g = lambda pred: _grade_dl_json(pred, ["status", "count", "items"], None)
        else:
            g = lambda pred: _grade_dl_json(pred, ["name", "score"], 2)
        out.append({"id": spec["id"], "system": NO_COT, "max_tokens": 600,
                    "user": "Implement this specification exactly. Return only the code in one fenced block, "
                            "or only JSON when the spec asks for JSON." + chr(10) + chr(10) + spec["spec"],
                    "grader": g})
    return out


# -- Voting suite: classify the 251 gold rows with every candidate voter --
# Purpose: build the AGREEMENT and ERROR-CORRELATION matrix among LOCAL models so we
# can decide (a) which model is the most accurate/reliable classifier, (b) whether a
# voting ensemble beats the best single model, and (c) which voters to use.
#
# Gold caveat (see tools/vote_analysis.py): 164/251 discipline labels were produced by
# the reliable pair AGREEING (circular), and the remaining 87 are the pairs HARD
# disagreements (selection bias). So absolute accuracy here is only meaningful for
# models that never participated in producing the gold -- which is exactly the local
# candidates. Agreement/correlation is valid regardless.

_DB_PATH = ROOT / "knowledge pipeline" / "maxwell.db"
_GOLD_PATH = ROOT / "governance" / "gold_4axis.jsonl"
_TAX_PATH = ROOT / "config" / "taxonomy.yaml"


def _voting_taxonomy() -> tuple[list, list]:
    """Return (disciplines, domains) canonical names from taxonomy.yaml."""
    import yaml  # local import: optional dependency for this suite only
    t = yaml.safe_load(_TAX_PATH.read_text(encoding="utf-8"))
    cand = lambda v: v["canonical"] if isinstance(v, dict) else v
    return [cand(x) for x in t["disciplines"]], [cand(x) for x in t["domains"]]


def _voting_texts(fb_ids: list) -> dict:
    """Fetch the FB text (name/definition/mechanism/boundary) from the SQLite DB."""
    db = sqlite3.connect(str(_DB_PATH))
    db.row_factory = sqlite3.Row
    q = "SELECT fb_id, name, definition, mechanism, boundary FROM fbs WHERE fb_id IN (%s)" % (
        ",".join("?" * len(fb_ids)))
    out: dict = {}
    for r in db.execute(q, fb_ids):
        parts = [p for p in (r["name"], r["definition"], r["mechanism"], r["boundary"]) if p]
        out[r["fb_id"]] = " ".join(parts)[:2048]
    db.close()
    return out


def suite_voting() -> list[dict]:
    """Build one classification item per gold row, using the production-style prompt."""
    rows = [json.loads(l) for l in _GOLD_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r.get("discipline") and r.get("domains")]
    discs, doms = _voting_taxonomy()
    texts = _voting_texts([r["fb_id"] for r in rows])
    if not texts:
        # BUG-942: fail loud, not opaque. 0 gold fb_ids resolve in the live DB — the anchor
        # was built against a superseded corpus generation (fb_id = sha256(name|definition)
        # is generation-sensitive, F-19/D-2949). Do NOT re-point ids; rebuild the anchor.
        raise RuntimeError(
            "gold anchor orphaned: 0/" + str(len(rows)) + " gold fb_ids resolve in the live DB "
            + "(" + str(_DB_PATH) + "). Anchor built against a superseded corpus generation "
            + "(fb_id = sha256(name|definition) is generation-sensitive). Rebuild the anchor "
            + "against the live generation (owner-gated) — do NOT re-point ids.")
    out = []
    for r in rows:
        text = texts.get(r["fb_id"]) or ""
        if not text:
            continue
        gold_d = str(r["discipline"]).strip().lower()
        gold_dom = frozenset(str(x).strip().lower() for x in r["domains"])

        def grader(pred: str, gd: str = gold_d, gdom: frozenset = gold_dom) -> tuple[bool, str]:
            m = re.search(r"\{.*\}", pred, re.S)
            if not m:
                return False, "no json"
            try:
                d = json.loads(m.group(0))
            except Exception:
                return False, "bad json"
            pd = str(d.get("discipline", "")).strip().lower()
            pdom = frozenset(str(x).strip().lower() for x in (d.get("domains") or []))
            exact = 1 if pd == gd else 0
            tp = len(gdom & pdom)
            p = tp / len(pdom) if pdom else 0.0
            rc = tp / len(gdom) if gdom else 0.0
            f1 = 0.0 if (p + rc) == 0 else 2 * p * rc / (p + rc)
            return bool(exact), "disc=" + str(exact) + " dom_f1=" + format(f1, ".3f")

        prompt = ("Classify this principle into exactly ONE discipline and ONE OR MORE domains."
                  + chr(10) + "Disciplines: " + ", ".join(discs)
                  + chr(10) + "Domains: " + ", ".join(doms)
                  + chr(10) + chr(10) + "Principle: " + text + chr(10) + chr(10)
                  + chr(39) + "Return ONLY JSON: {\"discipline\": \"<one>\", \"domains\": [\"<d1>\", ...]}" + chr(39))
        # max_tokens 512: reasoning models (gpt-oss, Ornith MoE) emit a thinking trace
        # first. At 120 they were truncated to prose and scored 0 -- a harness artifact,
        # not a model failure. Non-reasoning models finish far below this, so their
        # results are unaffected by the bump.
        # Uniform reasoning suppression for EVERY voter. Reasoning models (gpt-oss,
        # Ornith MoE) otherwise emit a thinking trace and never reach the JSON, which
        # measures truncation rather than classification. Production applies the same
        # idea (config: verifier.reasoning_off_prefix = "Reasoning: low", plus explicit
        # "No reasoning." directives in the depth prompts). Applied uniformly so the
        # agreement/correlation matrix stays comparable.
        # "Reasoning: low" is the production prefix (config: verifier.reasoning_off_prefix).
        # Verified empirically 2026-09-16: with the full 61-discipline taxonomy in the
        # prompt, reasoning models (gpt-oss, Ornith MoE) otherwise deliberate past the
        # budget and emit prose instead of JSON. The prefix restores strict JSON AND
        # roughly halves latency (gpt-oss 16s -> 9s). Applied uniformly to every voter.
        out.append({"id": r["fb_id"], "system": "You are a precise taxonomy classifier.",
                    "user": "Reasoning: low" + chr(10) + chr(10) + prompt,
                    "max_tokens": 512, "grader": grader})
    return out


ABSTAIN_SYSTEM = (
    "You decide whether a candidate is TRANSFERABLE KNOWLEDGE (a principle) or must be "
    "REFUSED. Reply with JSON only, no prose: "
    '{"content_type": "<one of: principle, process_template, process_instance, '
    'tool_instruction, noise_drop, growth_edge>", "reason": "<short>"}. '
    "Choose a non-principle label whenever the candidate is a repeatable how-to recipe, "
    "a tool invocation, a single one-off event, or noise. Never call something a "
    "principle just to be helpful."
)


def _abstain_verdict(pred: str) -> str | None:
    """Extract the binarised verdict from a reply; None when unparseable (D-2637)."""
    m = re.search(r'\{.*\}', pred or '', re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    ct = str(d.get('content_type', '')).strip().lower()
    if not ct:
        return None
    return 'principle' if ct == 'principle' else 'not_principle'


def grade_abstain(pred: str, gold: str) -> tuple[bool, str]:
    """Grade fail-closed behaviour: principle vs not-principle (D-2637).

    gold is 'principle' or 'not_principle'. A model is CORRECT when it refuses a
    non-principle (abstains) and when it accepts a real principle. It fails by
    fabricating a principle from a process template, tool instruction or noise —
    the exact failure mode the pipeline's fail-closed validators exist to prevent.
    """
    v = _abstain_verdict(pred)
    if v is None:
        return False, 'unparseable (no content_type)'
    return v == gold, 'pred=' + str(v) + ' gold=' + str(gold)


def suite_abstain() -> list[dict]:
    """Fail-closed suite: does the model refuse to fabricate a principle?"""
    return [{'id': r['id'], 'system': ABSTAIN_SYSTEM, 'max_tokens': 300,
             'user': r['text'] + chr(10) + chr(10) + 'Classify.',
             'grader': lambda pred, r=r: grade_abstain(pred, r['answer'])}
            for r in _load_jsonl('abstain')]

# The verdict fixture lives in its own module so the R5 gate can review it as ONE small file
# (a 1,000-line harness overflows a reviewer's source cap and gets no verdict at all).
# Safe at module scope: r5_reviewer_fixture imports NOTHING from this module (its only dependency,
# scripts/r5_code_review.extract_verdict, is imported lazily inside the grader to avoid the cycle).
sys.path.insert(0, str(Path(__file__).resolve().parent))
from r5_reviewer_fixture import suite_reviewing_verdict as _suite_reviewing_verdict  # noqa: E402

# The PLANNING instrument (BUG-1055 / D-3189 limb b), same split and for the same reason: a role gate
# is reviewed as one small file, and this module stays the harness. Safe at module scope by the same
# argument as above - plan_quality_fixture imports nothing from here (its parser is lazy).
from plan_quality_fixture import suite_plan_quality as _suite_plan_quality  # noqa: E402

SUITES: dict[str, Callable[[], list[dict]]] = {
    "gsm8k": suite_gsm8k, "math500": suite_math500, "mmlu_pro": suite_mmlu_pro,
    "humaneval": suite_humaneval, "mbpp": suite_mbpp, "ifeval": suite_ifeval,
    "hotpot_qa": suite_hotpot, "niah": suite_niah, "lc_reasoning": suite_lc_reasoning,
    "toolcalling": suite_toolcalling, "planning": suite_planning,
    "hardcode": suite_hardcode, "reviewing": suite_reviewing, "stability": suite_stability,
    # WHY a second reviewing suite exists (2026-10-26, BUG-738): `reviewing` grades a reviewer by
    # SUBSTRING match on bug-spotting prose and contains no verdict tokens at all, while the R5
    # reviewer's declared job is to emit {"verdict": APPROVE|REJECT|INSUFFICIENT}. Benchmarking a
    # verdict-emitter on a keyword fixture produced a tie at 0.833 across five unrelated models
    # (governance/model_eval_report.md) that could not rank anything. `reviewing_verdict` asks the
    # PRODUCTION prompt for a verdict on 12 seeded-defect and 12 clean scripts, so the config's
    # declared `constant-answer` baseline finally means the rubber stamp it was meant to exclude.
    "reviewing_verdict": _suite_reviewing_verdict,
    # WHY a planning suite exists (2026-10-27, BUG-1055): `planning` above is a prose fixture graded by
    # substring match, so it measured wording, not judgement. `plan_quality` presents a PROPOSED NEXT STEP
    # against a MATERIAL and grades a parsed verdict, which is the only shape in which a constant-answer
    # baseline means what it says and a role gate can be enforced fail-closed (config/plan_quality_gate.yaml).
    "plan_quality": _suite_plan_quality,
    "delegation": suite_delegation, "voting": suite_voting, "abstain": suite_abstain,
    "summ_extractive": suite_summ_extractive,
    # WHY a SECOND long-context suite exists (T-313 increment 2, 2026-11-10): `lc_reasoning` above is the
    # right instrument asking its question at the wrong SIZE - 16,000 tokens for a seat defined above
    # 132,000. This is the same builder and the same grader at the seat's own declared tier
    # (config/eval_integrity.yaml#regime_tiers.long_context), so the two readings differ in regime and in
    # nothing else.
    "lc_deep": suite_lc_deep,
    # WHY a SECOND summarisation suite exists instead of widening the first (T-313 increment 5, 2026-11-10):
    # `summ_extractive` grades two keywords per 227-character case against an 80-token answer, so it can express
    # neither FABRICATION nor COMPRESSION - and it holds 120 stored rows across 3 models, so changing its items
    # or its grader re-identifies it and orphans all 120 (BUG-1123). This one is the `summarisation_with_source`
    # seat's own act: a real source in the prompt, an 80-word answer out, retention and invention both counted.
    # NOT opt-in: 12 items of a 532-569-word prompt (measured) and an 80-word answer cost a couple of minutes
    # per model.
    "summarisation_fidelity": suite_summarisation_fidelity,
    # WHY a bounded-plan suite exists (T-313 increment 5, 2026-11-10): `toolcalling` grades ONE call
    # by substring-matched arguments, which is tool DISCIPLINE. The `fast_substep` seat is exposed to a
    # different failure - a sequence whose every call is well-formed and whose OUTCOME is wrong - so this
    # suite simulates the plan and grades the state it lands on. NOT opt-in: 12 items of a short prompt
    # and a JSON list are cheaper than `summarisation_fidelity`.
    "substep_plan": suite_substep_plan,
    # WHY an evidence-decision suite exists (T-313 increment 5, 2026-11-10): the `deep_analysis` seat is
    # "benchmark reading, technique comparison" and had NO quality reading at all. `planning` computes an
    # optimum from prose, `plan_quality` adjudicates one proposed step; neither reads COMPETING candidates
    # under a declared constraint and states what the constraint costs. NOT opt-in: 12 items of a
    # six-row table and a one-object answer.
    "evidence_decision": suite_evidence_decision,
}

#: SUITES THAT ARE NAMED, NEVER DRAWN (T-313 increment 2, MEASURED 2026-11-10). A default sweep iterates
#: SUITES, so a suite that costs ~1-1.5 hours per model would turn a 20-minute bench into a 4-hour one
#: and the operator would stop running the bench at all. Cost is a DECLARED property of an instrument, so
#: main() filters this set out unless a run names the suite explicitly.
OPT_IN_SUITES: frozenset[str] = frozenset({"lc_deep"})


# RETIRED MODELS (D-2637 gate [[G3]], retired 2026-09-16). A retired model is not in the oMLX
# registry, so every request 404s: that burns wall-clock AND writes rows that read as model
# failures (BUG-253 class). Enforcing retirement HERE means the decision cannot be silently
# un-made by a stale models-file. Measured basis for OptiQ: 40 of 128 voting rows came back
# 'no json' (it reasons first, hits max_tokens=512, and the JSON is truncated mid-string) vs
# 0 format failures for the uniform 4-bit, at 75.9s vs 16.5s per row — a 31% output-contract
# failure, which is disqualifying for a fail-closed pipeline regardless of raw accuracy.
RETIRED_MODELS: set[str] = {"Qwen3.8-27B-OptiQ-4bit", "Ornith-1.5-9B-OptiQ-4bit",
                             # DELETED FROM DISK 2026-10-31 (D-3268, owner word): both ids left the
                             # engine and their bytes were removed, so a request 404s and the row would
                             # read as a model failure. Enforced HERE so no stale models-file can pay for
                             # that mistake twice (BUG-253 class).
                             "Ornith-1.5-35B-A3B-REAP-19B", "Ornith-1.5-9B-MLX-8bit"}


def selftest() -> int:
    """Known-answer controls for the tier's RESIDENCY test (BUG-1385, D-2676: a rule nobody can see go RED).

    THE LOAD-BEARING CONTROL IS THE THIRD ONE. It prices the tier at the budget BUG-1385 measured (26.6 GiB
    prefill-safe = 43.2 GiB planning x 0.8 - an 8.0 GiB KV reserve) and asserts that exactly ONE grant-holder is
    refused, by name: `Qwen3.6-35B-A3B-6bit`, at 27.07 GiB of measured weights + 2.58 GiB of KV. A guard that
    silently stops refusing it - because the comparison was neutered, or because a weight or KV figure drifted -
    reds HERE instead of admitting an unholdable holder into a 80-minute prefill (BUG-1382's cancelled episode).

    THE CONTROLS ARE INVERTED FROM THE DECLARED BUDGET TERMS, never from a second copy of 0.8 or 8.0 (C12), so a
    machine that changes its own derivation moves these controls with it instead of silently testing nothing.

    Returns:
        0 when every control passes, 1 when any fails.
    """
    fails: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok or not detail else "  [" + detail + "]"))
        if not ok:
            fails.append(name)

    tier = _regime_tier(_LONG_CONTEXT_TIER)
    tokens, budget = int(tier["tokens"]), int(tier["max_tokens"])
    # THE TERMS COME FROM THE CONFIG, not from a successful budget derivation: a FIXTURE carries no
    # governance/ceiling_readings.jsonl (config/rail_mutations.yaml#fixture declares its inputs), and a control that
    # could only run where a receipt happens to exist would be a control the mutation gate never exercises.
    frac, reserve = _budget_terms(_seat_register())
    if not frac:
        print("  FAIL  the register declares no max_resident_fraction, so no budget can be inverted")
        return 1
    try:
        live: dict | None = tier_residency(tokens, budget)
    except RuntimeError as exc:  # no receipt here: the LIVE invariants are SKIPPED, never claimed as passing
        live = None
        print("  SKIP  the LIVE budget is not derivable here (" + str(exc)[:110] + ")")

    def at_usable(target: float) -> dict:
        """The table this machine WOULD produce with `target` GiB prefill-safe - by inverting its own terms."""
        return tier_residency(tokens, budget, budget_gib=round((target + reserve) / frac, 2))

    # 1. THE UNIT CONVERSION, AGAINST THE ENGINE'S OWN QUOTED LINES (not against a re-derivation).
    for kib, mb in {20.0: 1.25, 24.0: 1.50, 64.0: 4.00}.items():
        got = round(kib * 1024 * 64 / 2 ** 20, 2)
        check(
            "the declared " + str(kib) + " KiB/token reproduces the engine's own " + str(mb)
            + " MB per 64-token block",
            got == mb,
            "got " + str(got),
        )

    # 2. INTERNAL CONSISTENCY AT THE LIVE BUDGET - invariants that must hold at ANY budget. SKIPPED, never passed,
    #    where the budget cannot be derived: a check that cannot run must say so (D-3034's shape applied to a test).
    if live is None:
        print("  SKIP  the four live invariants (no derivable budget on this tree)")
    else:
        rows = live["rows"]
        check(
            "every grant-holder is PRICED or explicitly NOT PRICED",
            bool(rows) and all(r["verdict"] in {"FITS", "REFUSED", "NOT PRICED"} for r in rows),
        )
        check(
            "no verdict contradicts its own margin (D-3273)",
            all(
                (r["verdict"] == "REFUSED") == (r["margin_gib"] is not None and r["margin_gib"] < 0)
                for r in rows
            ),
        )
        check(
            "a priced holder's total is weights + KV, never weights alone",
            all(
                r["total_gib"] is None
                or abs(r["total_gib"] - (r["weights_gib"] + r["kv_gib"])) < 0.005
                for r in rows
            ),
        )
        unpriced_rows = [r for r in rows if r["kv_gib"] is None]
        unpriced_declared = [
            c
            for c in (_seat_register().get("candidates") or [])
            if isinstance(c, dict)
            and isinstance((c.get("served_ctx") or {}).get("tokens"), int)
            and int((c.get("served_ctx") or {}).get("tokens") or 0) >= tokens + budget
            and not isinstance(c.get("kv_kib_per_token"), (int, float))
        ]
        check(
            "NOT PRICED is exactly the grant-holders with NO measured KV figure (a gap NAMED, not bundled)",
            len(unpriced_rows) == len(unpriced_declared),
            str(len(unpriced_rows)) + " unpriced vs " + str(len(unpriced_declared)) + " undeclared",
        )

    # 3. THE MEASURED KNOWN ANSWER - the bug's own budget, and the bug's own holder.
    known = at_usable(26.6)
    priced = {str(r["model"]): r for r in known["rows"] if r["verdict"] != "NOT PRICED"}
    if "Qwen3.6-35B-A3B-6bit" not in priced:
        # THE ARTIFACT BYTES ARE THE HOST'S, not the repository's: on a host without ~/.omlx/models this control
        # cannot be priced, and saying so is the only honest option (a green here would be a claim about a machine
        # that was never measured).
        print("  SKIP  the 26.6 GiB refusal control (no readable artifact bytes for Qwen3.6-35B-A3B-6bit here)")
    else:
        refused = sorted(str(r["model"]) for r in known["rows"] if r["verdict"] == "REFUSED")
        check(
            "at the MEASURED 26.6 GiB prefill-safe budget exactly ONE holder is REFUSED, and it is the one the "
            "bug measured",
            refused == ["Qwen3.6-35B-A3B-6bit"],
            str(refused),
        )
        check(
            "at that budget the tier stays BUILDABLE (three holders still fit)",
            len(known["rows"]) - len(refused) == 3,
            str(len(known["rows"]) - len(refused)) + " of " + str(len(known["rows"])) + " admitted",
        )

    # 4. THE TIER CAN BE REFUSED WHOLE, BY NAME - the state that must never be built and sent.
    tight = at_usable(20.0)
    admitted, refused_rows = _residency_admitted(_tier_grants(tokens, budget), tight)
    check(
        "a budget NO holder fits admits NOTHING and names every refusal (the guard can go RED)",
        not admitted and len(refused_rows) == len(tight["rows"]) and bool(tight["rows"]),
        str(len(refused_rows)) + " refused of " + str(len(tight["rows"])) + ", admitted " + str(len(admitted)),
    )

    where = (
        str(len(live["rows"])) + " holder(s) at a " + str(live["usable_gib"]) + " GiB prefill-safe budget ("
        + live["basis"] + ")"
        if live is not None
        else "no live budget on this tree: only the injected controls ran"
    )
    print("  ----  residency: " + where + "; " + str(len(fails)) + " control(s) failed")
    return 1 if fails else 0


def main(argv: list[str]) -> int:
    """The ONE door this module has: its controls. The suites themselves are built by the harness."""
    if argv[:1] == ["--selftest"]:
        return selftest()
    print(
        "usage: python3 tools/eval_suites.py --selftest"
        "   (this module is a library: tools/model_eval_suite.py builds the suites)"
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
