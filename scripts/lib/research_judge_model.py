"""The evaluator READS with a named local hand: a decision-grade model judges one body, a DIFFERENT
family verifies (R5), and the caller writes the returned row through `research-verdict`.

WHY THIS EXISTS AND NOT AN INLINE CURL. The verdict ledger is append-only; a row written by a cloud
agent is EVIDENCE-grade under D-3336 and a decision may not rest on it until a LOCAL hand re-judges.
The local hand has to be a model whose exact name sits in `verdict_judge_vocabulary.local_models`
(an allowlist of what actually runs on this hardware, C1/C3). Producing that reading by hand-crafting
a curl per candidate would drift: the prompt, the vocabulary, the JSON parse and the R5 split would
each be re-typed and re-decided, which is exactly the slop D-3338 forbids. One instrument, one selftest.

TWO MODELS, TWO FAMILIES (R5, generator != verifier). The JUDGE proposes; the VERIFIER is a DIFFERENT
family and only answers "does the judge's stance+verdict follow from the body?" A verifier that agrees
returns the reading; one that disagrees returns problems, and the caller does NOT write. The split is
mechanical here, not a promise.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import OMLX_API_KEY  # noqa: E402
from scripts.lib import research_envelope  # noqa: E402 - D-3342 (the untrusted-text fence)
from scripts.lib.research_judgement import verdict_knobs  # noqa: E402

CHAT_URL = "http://127.0.0.1:11435/v1/chat/completions"

#: The two hands. gpt-oss and gemma are different families; both are decision-grade (allowlist). MEASURED 2026-11-05:
#: this comment named Qwen while the verifier had been gemma since the pass that flipped it - a docstring that
#: describes an absent arrangement is the same defect class as a register citing a bug it does not carry (D-3034).
JUDGE_MODEL = "gpt-oss-20b-MXFP4-Q8"
VERIFIER_MODEL = "gemma-4-E4B-it-MLX-4bit"

STANCE_VOCAB = ["evidence", "capability", "technique", "discourse", "off_subject"]
VERDICT_VOCAB = ["adapt", "reference", "reverse_engineer", "reject", "defer"]

JUDGE_SYSTEM = (
    "You are the EVALUATOR of a market-research pipeline. You read ONE source body and classify it "
    "against ONE question. You answer with JSON ONLY, no prose, no markdown fence.\n"
    + research_envelope.system_law() + "\n"
    "STANCE is what the source IS, exactly one of:\n"
    "  evidence     - primary evidence/fact: a paper's results, measurements, numbers that prove something\n"
    "  capability   - a working tool/artifact that DOES something (a repo, an app, a service)\n"
    "  technique    - a method/approach/technique that is DESCRIBED (how something is done)\n"
    "  discourse    - discussion/opinion/commentary (a thread, a post, a take)\n"
    "  off_subject  - not about the question at all\n"
    "VERDICT is what to DO with it, exactly one of:\n"
    "  adapt           - incorporate/build on this work (it is directly useful)\n"
    "  reference       - cite as relevant background (it informs but is not adopted)\n"
    "  reverse_engineer- study and reimplement this (it shows the way but is not taken as-is)\n"
    "  reject          - actively wrong or harmful, exclude it\n"
    "  defer           - cannot judge from this body (too thin, paywalled, unrelated to act on)\n"
    "WHY must be a sentence naming what the source DOES (>=24 chars), not 'it is relevant'.\n"
    "Output shape: {\"stance\": \"...\", \"verdict\": \"...\", \"why\": \"...\"}"
)

VERIFIER_SYSTEM = (
    "You are the VERIFIER of an evaluator's classification. A judge read a source body against a "
    "question and proposed a stance + verdict + why. Check whether the proposal follows from the body. "
    "Answer JSON ONLY, no prose. Shape: {\"agree\": true|false, \"reason\": \"short reason\"}\n"
    + research_envelope.system_law()
)


def _call(model: str, system: str, user: str, *, max_tokens: int = 1200, retries: int = 3,
          meta: dict[str, Any] | None = None) -> str:
    """One chat completion; returns the assistant text. Raises on repeated failure (C16: no silent error).

    `meta`, when given, is FILLED IN with what the transport actually measured - `finish_reason` from the response and
    `chars` of the text returned - so a caller can report WHY an answer was unusable instead of guessing. MEASURED
    2026-11-05: an analyzer reading was refused as "no JSON object in model output" while the real fact was a
    `finish_reason: length` truncation, and an operator cannot fix a budget they cannot see. The out-parameter keeps
    ONE transport (C21): `ask` passes nothing and behaves exactly as before.
    """
    headers = {"Authorization": f"Bearer {OMLX_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    last_err: str = "unknown"
    for _ in range(retries):
        try:
            r = requests.post(CHAT_URL, json=payload, headers=headers, timeout=600)
            r.raise_for_status()
            choice = r.json()["choices"][0]
            msg = choice["message"]
            text = str(msg.get("content") or msg.get("reasoning_content") or "").strip()
            if text:
                if meta is not None:
                    meta["finish_reason"] = str(choice.get("finish_reason") or "")
                    meta["chars"] = len(text)
                return text
            last_err = "empty content"
        except Exception as exc:  # noqa: BLE001 - re-raised with context below
            last_err = f"{type(exc).__name__}: {exc}"
        time.sleep(2)
    raise RuntimeError(f"judge model {model} failed after {retries} tries: {last_err}")


def _parse_json(text: str) -> dict[str, Any]:
    """Extract the first JSON object from model text that may wrap it in prose or a fence."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1] if text.count("```") >= 2 else text
        text = text.split("\n", 1)[1] if "\n" in text else text
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError(f"no JSON object in model output: {text[:200]!r}")
    return json.loads(text[start : end + 1])


def ask_meta(model: str, system: str, user: str, *, max_tokens: int = 1200) -> tuple[str, dict[str, Any]]:
    """`ask` plus the transport's own facts (`finish_reason`, `chars`) - SAME call, same temperature, same retries.

    This is not a second transport (C21): it is the ONE call with its measurements handed back, for callers that must
    report why an answer was unusable rather than only that it was.
    """
    meta: dict[str, Any] = {}
    return _call(model, system, user, max_tokens=max_tokens, meta=meta), meta


def ask(model: str, system: str, user: str, *, max_tokens: int = 1200) -> str:
    """THE LANE'S ONE CHAT TRANSPORT, in public (D-3343). `judge_extract` and the analyzer both reach a model through
    THIS call: a second copy of the request shape would be a second transport with its own temperature, timeout and
    retry policy, which is the C21 defect the lane has already paid for once in the acquisition layer. `temperature`
    is 0.0 inside `_call` (R7), so no caller can warm it.
    """
    return _call(model, system, user, max_tokens=max_tokens)


def parse_json(text: str) -> dict[str, Any]:
    """The public name of `_parse_json` (D-3343): the analyzer must read a model's JSON through the SAME reader the
    judge uses, or two readers would disagree about what a valid reply is while both claiming the same grammar."""
    return _parse_json(text)


def judge_extract(question: str, body: str, *, judge: str = JUDGE_MODEL, verifier: str = VERIFIER_MODEL,
                  knobs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Judge one body, verify with a different family, and return {stance, verdict, why, judge, verifier, problems}.

    `problems` is non-empty when the reading is NOT decision-grade and must NOT be written: a stance or
    verdict outside the declared vocabulary, a why below the floor, or a verifier that disagrees.
    """
    knobs = knobs or verdict_knobs()
    problems: list[str] = []
    #: THE BODY IS FENCED ONCE AND THE SAME BYTES GO TO BOTH HANDS (D-3342). Two fences would be two readings of the
    #: same body - the verifier would be checking a truncation the judge never saw - and the facts would then be a
    #: claim about a call nobody made. `envelope` is returned so the caller can record what the guard removed.
    fenced, envelope = research_envelope.fence(body, label="SOURCE BODY")
    user = f"QUESTION:\n{question}\n\n{fenced}\n"
    try:
        proposal = _parse_json(_call(judge, JUDGE_SYSTEM, user))
    except Exception as exc:  # noqa: BLE001
        return {"stance": "", "verdict": "", "why": "", "judge": judge, "verifier": verifier,
                "problems": [f"judge failed: {exc}"], "envelope": envelope}
    stance = str(proposal.get("stance") or "").strip().lower()
    verdict = str(proposal.get("verdict") or "").strip().lower()
    why = str(proposal.get("why") or "").strip()
    if stance not in STANCE_VOCAB:
        problems.append(f"stance {stance!r} outside {STANCE_VOCAB}")
    if verdict not in VERDICT_VOCAB:
        problems.append(f"verdict {verdict!r} outside {VERDICT_VOCAB}")
    if len(why) < 24:
        problems.append(f"why {len(why)} chars below floor 24")
    if stance not in STANCE_VOCAB or verdict not in VERDICT_VOCAB or len(why) < 24:
        return {"stance": stance, "verdict": verdict, "why": why, "judge": judge, "verifier": verifier,
                "problems": problems, "envelope": envelope}
    vuser = (f"QUESTION:\n{question}\n\nJUDGE PROPOSAL: stance={stance}, verdict={verdict}, why={why!r}\n\n"
             f"{fenced}\n")
    try:
        check = _parse_json(_call(verifier, VERIFIER_SYSTEM, vuser, max_tokens=1200))
    except Exception as exc:  # noqa: BLE001
        problems.append(f"verifier failed: {exc}")
        check = {}
    if not bool(check.get("agree")):
        problems.append(f"verifier {verifier} disagreed: {check.get('reason', 'no reason')[:160]}")
    return {"stance": stance, "verdict": verdict, "why": why, "judge": judge, "verifier": verifier,
            "problems": problems, "envelope": envelope}


def _selftest() -> int:
    from scripts.lib.research_judgement import judge_parts
    knobs = verdict_knobs()
    jk, jg, _ = judge_parts(f"{JUDGE_MODEL}:read", knobs)
    vk, vg, _ = judge_parts(f"{VERIFIER_MODEL}:read", knobs)
    ok = True
    if jk != "model" or jg != "decision":
        print(f"FAIL: judge {JUDGE_MODEL} is {jk}/{jg}, expected model/decision")
        ok = False
    if vk != "model" or vg != "decision":
        print(f"FAIL: verifier {VERIFIER_MODEL} is {vk}/{vg}, expected model/decision")
        ok = False
    if JUDGE_MODEL.split("-")[0].lower() == VERIFIER_MODEL.split("-")[0].lower():
        print(f"FAIL: judge and verifier share family {JUDGE_MODEL} / {VERIFIER_MODEL}")
        ok = False
    if _parse_json('prose {"a":1} tail') != {"a": 1}:
        print("FAIL: _parse_json did not extract an embedded object")
        ok = False
    print(f"selftest {'ok' if ok else 'FAILED'} ({'all controls passed' if ok else 'see above'})")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        raise SystemExit(_selftest())
    if len(sys.argv) < 3:
        print("usage: research_judge_model.py --selftest | <question> <body_file> [judge] [verifier]")
        raise SystemExit(2)
    q = sys.argv[1]
    body = open(sys.argv[2], encoding="utf-8").read()
    j = sys.argv[3] if len(sys.argv) > 3 else JUDGE_MODEL
    v = sys.argv[4] if len(sys.argv) > 4 else VERIFIER_MODEL
    out = judge_extract(q, body, judge=j, verifier=v)
    print(json.dumps(out, indent=2))
