#!/usr/bin/env python3
"""golden_reanchor_panel_20261108.py - ORDER THE OWNER'S ATTENTION, DO NOT MINT HIS LABELS.

WHY THIS EXISTS (owner word, 2026-11-08)
----------------------------------------
"Do the judgement on those and only provide me the csv where there are misalignments so I only have to
review those manually." The 232-cell sheet is not 232 equal judgments: 113 rows replay a name the owner
already signed (measured by governance/evidence/golden_reanchor_gap_20261108.py) and 119 rows ask a
question he has never answered. This instrument runs that question past a local panel and reports ONLY
the rows where the panel does not agree, so the owner spends his attention where his attention changes
the answer.

WHAT IT MAY AND MAY NOT WRITE (D-2898 / D-2939)
-----------------------------------------------
It writes panel_verdict and panel_agreement. It NEVER writes decision and NEVER writes owner_signature.
A row the panel agrees on is a row that is CHEAP for the owner to judge, not a row that has been
judged. The product is an ordering plus a measured reading of the panel's own accuracy.

WHY THE PANEL CAN BE TRUSTED AT ALL - THE CONTROL ARM
----------------------------------------------------
The 2026-10-13 signed sheet is a control for THIS exact question: all 150 of its rows carry a candidate
name DIFFERENT from that query's old anchor, so its 120 anchor rows are real positives ("a
different-named block IS a legitimate answer") and its 19 ambiguous rows are real negatives. The panel
is scored on those before its votes are allowed to order anything. A family below the declared floor is
recorded but its vote does not order the owner's attention.

WHY TWO FULL FAMILIES AND A THIRD ONLY ON SPLITS
------------------------------------------------
A third opinion is most informative where the first two disagree and least informative where they agree,
so paying for it everywhere buys nothing. The family list is ordered in config: full pass first,
tie-break after.

USAGE
    python3 governance/evidence/golden_reanchor_panel_20261108.py --run     # resumable; cache is a JSONL
    python3 governance/evidence/golden_reanchor_panel_20261108.py --emit    # projections + receipt, no calls
    python3 governance/evidence/golden_reanchor_panel_20261108.py --all
    python3 governance/evidence/golden_reanchor_panel_20261108.py --selftest

CONSTRAINTS HONOURED
    C12  families, snippets, verdicts, floors, seeds and paths come from config; nothing here is a default.
    C16  a model that answers outside the declared vocabulary is a FAULT, not a stored string.
    C23  a family that is down cannot fail the run: it is recorded as absent and the panel reports its width.
    R5   the families are different model FAMILIES, not one family with three accents.
    R7   temperature 0.0 on every call.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import OMLX_API_KEY  # noqa: E402

CFG_PATH = ROOT / "config" / "pipeline_config.yaml"
ENGINE_PATH = ROOT / "config" / "engine.yaml"
SIGNED_SHEET = ROOT / "governance" / "golden_reanchor_candidates_20261011.reviewed.csv"
PREFILLED = ROOT / "governance" / "golden_reanchor_prefilled_20261108.csv"
CACHE = ROOT / "governance" / "evidence" / "golden_reanchor_panel_20261108.calls.jsonl"
RECEIPT = ROOT / "governance" / "evidence" / "golden_reanchor_panel_20261108.json"
SHEET_OUT = ROOT / "governance" / "golden_reanchor_sheet_20261108_panel.csv"
#: NOT "..._review.csv". MEASURED 2026-11-08: the panel failed its declared floor under BOTH questions, so what this
#: file holds is the rows the families SPLIT on - a disagreement inventory, not a work queue. Naming it a review
#: file would tell the owner that the rows absent from it need no attention, which is the one claim the control
#: forbids (D-3273: a claim may not exceed its instrument).
DISAGREE_OUT = ROOT / "governance" / "golden_reanchor_panel_disagreements_20261108.csv"

_CFG = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) or {}
_REANCHOR = ((_CFG.get("retrieval_benchmark") or {}).get("reanchor") or {})
PANEL = _REANCHOR.get("panel") or {}


def _req(key: str, kind=object):
    """Fail closed on a missing declaration (C16): a guessed instrument setting is a silent redefinition."""
    if key not in PANEL:
        raise SystemExit("FAIL-CLOSED (C16): config/pipeline_config.yaml declares no "
                         "retrieval_benchmark.reanchor.panel." + key)
    return kind(PANEL[key])


FAMILIES: list = _req("families", list)
VERDICTS: list = _req("verdicts", list)
ABSTENTION: str = _req("abstention", str)
SNIPPET_CHARS: int = int(_REANCHOR["snippet_chars"])
MAX_TOKENS: int = _req("max_tokens", int)
TEMPERATURE: float = _req("temperature", float)
ENABLE_THINKING: bool = _req("enable_thinking", bool)
TIMEOUT: int = _req("call_timeout_seconds", int)
CONTROL_POS: int = _req("control_positives", int)
CONTROL_NEG_DECISION: str = _req("control_negative_decision", str)
CONTROL_POS_DECISION: str = _req("control_positive_decision", str)
CONTROL_SEED: int = _req("control_seed", int)
CONTROL_SEED_HELDOUT: int = _req("control_seed_heldout", int)
#: Set by --heldout before any control row is built (a module flag rather than a parameter keeps _control_rows()
#: callable from the selftest, which has no business knowing about CLI flags).
_HELDOUT: list = [False]
MIN_SENS: float = _req("min_control_sensitivity", float)
MIN_SPEC: float = _req("min_control_specificity", float)

_ENGINE = yaml.safe_load(ENGINE_PATH.read_text(encoding="utf-8")) or {}
_ENG = _ENGINE.get("engine") or {}
BASE_URL = "http://%s:%s/v1/chat/completions" % (_ENG["host"], _ENG["port"])

#: The QUESTION is declared in config beside the roster, because pass 1 proved the question is part of the
#: instrument rather than a constant: asking "is this the SAME principle" measured 0.12-0.33 sensitivity against
#: the owner's own anchors, while the owner's standard accepts a narrower INSTANCE as an answer. A prompt hardcoded
#: here would put two incompatible readings of one benchmark in one file with no way to tell which one ran.
PROMPTS: dict = _req("prompts", dict)
ACTIVE_PROMPT: str = _req("active_prompt", str)
if ACTIVE_PROMPT not in PROMPTS:
    raise SystemExit(
        "FAIL-CLOSED (C16): active_prompt is %r but retrieval_benchmark.reanchor.panel.prompts declares %s - the "
        "instrument will not run a question nobody declared (D-2987)." % (ACTIVE_PROMPT, sorted(PROMPTS))
    )
PROMPT: str = str(PROMPTS[ACTIVE_PROMPT])


def _call(model: str, query: str, name: str, definition: str) -> dict:
    """One panel call. Returns a record; never raises for a model-side failure (C23)."""
    body = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT.format(
            query=query, name=name, definition=definition[:SNIPPET_CHARS])}],
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
        "chat_template_kwargs": {"enable_thinking": ENABLE_THINKING},
    }
    req = urllib.request.Request(
        BASE_URL, data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + OMLX_API_KEY, "Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            payload = json.load(resp)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return {"prompt": ACTIVE_PROMPT, "family": model, "query": query, "name": name, "verdict": None,
                "why": "", "seconds": round(time.time() - t0, 2),
                "error": ("%s: %s" % (type(exc).__name__, exc))[:200]}
    choice = (payload.get("choices") or [{}])[0]
    text = ((choice.get("message") or {}).get("content") or "").strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        text = text.split(fence)[1]
        text = text[4:] if text.lower().startswith("json") else text
    verdict, why = None, ""
    try:
        obj = json.loads(text.strip())
        if isinstance(obj, dict):
            verdict = str(obj.get("verdict", "")).strip().lower()
            why = str(obj.get("why", ""))[:80]
    except (json.JSONDecodeError, ValueError):
        pass
    return {"prompt": ACTIVE_PROMPT, "family": model, "query": query, "name": name,
            "verdict": verdict if verdict in VERDICTS else None,
            "why": why, "seconds": round(time.time() - t0, 2),
            "finish_reason": choice.get("finish_reason"),
            "raw": None if verdict in VERDICTS else text[:160],
            "error": None if verdict in VERDICTS else "answer outside the declared vocabulary"}


def _key(rec: dict) -> tuple:
    """The cache is keyed by the QUESTION as well as the answer.

    MEASURED 2026-11-08: without this, pass 2 would have read pass 1's verdicts out of the cache and reported the
    failed prompt's calibration as the fixed prompt's result - the instrument would have measured itself. A record
    written before this key existed carries no prompt and is therefore never a cache hit.
    """
    return (rec.get("prompt") or "", rec["family"], rec["query"], rec["name"])


def _load_cache() -> dict:
    """A call is paid for once. Rerunning --run continues where the last run stopped."""
    out = {}
    if CACHE.exists():
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                out[_key(rec)] = rec
    return out


def _append_cache(rec: dict) -> None:
    with CACHE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def _rows(path: Path) -> list:
    with path.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _control_rows() -> list:
    """The panel's known answers, drawn from the owner's own signed review (the only honest calibrator)."""
    rows = _rows(SIGNED_SHEET)
    negatives = [r for r in rows if (r.get("decision") or "").strip() == CONTROL_NEG_DECISION]
    positives = [r for r in rows if (r.get("decision") or "").strip() == CONTROL_POS_DECISION]
    #: --heldout draws a DISJOINT positive sample, so a re-asked question is scored on rows the first asking never
    #: saw. A prompt validated on the rows that motivated it has no control left.
    rng = random.Random(CONTROL_SEED_HELDOUT if _HELDOUT[0] else CONTROL_SEED)
    sample = rng.sample(positives, min(CONTROL_POS, len(positives)))
    out = []
    for r in negatives + sample:
        out.append({"query": r["query"], "name": r["cand_name"],
                    "definition": r.get("cand_definition") or "",
                    "truth": "same" if r["decision"].strip() == CONTROL_POS_DECISION else "different",
                    "origin": "control:" + r["decision"].strip()})
    return out


def _target_rows() -> list:
    """The rows the owner has not judged yet."""
    out = []
    for r in _rows(PREFILLED):
        if (r.get("decision") or "").strip():
            continue
        out.append({"query": r["query"], "name": r["cand_name"],
                    "definition": r.get("cand_definition") or "",
                    "truth": None, "origin": "unjudged"})
    return out


def _vote_cell(votes: dict) -> str:
    """F1/F2/F3 rather than the model id: an id with a hyphen cannot be shortened by splitting on it
    (MEASURED: 'Qwen3.6-35B-A3B-6bit' truncates to 'Qwen3.6', so two Qwen models became one label)."""
    return " | ".join("F%d=%s" % (i, v) for i, (_k, v) in enumerate(votes.items(), 1))


def _dedupe(rows: list) -> list:
    seen, out = set(), []
    for r in rows:
        k = (r["query"], r["name"])
        if k in seen:
            continue
        seen.add(k)
        out.append(r)
    return out


def _vote(recs: list) -> tuple:
    """STRICT majority over non-abstaining families. Returns (verdict, agreement token).

    A 1-1 split returns NO verdict on purpose. MEASURED in --selftest: the first version of this
    function used Counter.most_common(1), which on a tie returns whichever verdict was counted first -
    so a panel that had failed to decide would have reported a decision, and the owner's attention would
    have been ordered by dictionary order. A tie is an ABSENCE of a reading, not a reading.
    """
    live = [r for r in recs if r.get("verdict") and r["verdict"] != ABSTENTION]
    if not live:
        return None, "no-vote"
    counts = Counter(r["verdict"] for r in live)
    top, n = counts.most_common(1)[0]
    if len(counts) == 1:
        return top, "unanimous-%dof%d" % (n, len(live))
    if n * 2 > len(live):
        return top, "majority-%dof%d" % (n, len(live))
    return None, "split-%dof%d" % (n, len(live))


def run(pairs: list, families: list) -> None:
    cache = _load_cache()
    #: A FAILED CALL IS NOT A PAYMENT. MEASURED 2026-11-08: gpt-oss-20b-MXFP4-Q8 emits reasoning tokens even with
    #: enable_thinking false, so at max_tokens=120 it returned finish_reason=length with EMPTY content on 37 of 153
    #: rows. Those records are cached with verdict None for the audit trail and must be RETRIED, not skipped: a cache
    #: that remembers a failure as if it were an answer turns a truncated budget into a permanently missing family.
    todo = [(f, r) for f in families for r in pairs
            if not (cache.get((ACTIVE_PROMPT, f, r["query"], r["name"])) or {}).get("verdict")]
    total = len(todo)
    print("panel: %d row(s) x %d family(ies); %d call(s) to make (%d cached)"
          % (len(pairs), len(families), total, len(cache)))
    for i, (fam, row) in enumerate(todo, 1):
        rec = _call(fam, row["query"], row["name"], row["definition"])
        _append_cache(rec)
        flag = "ok " if rec.get("verdict") else "ERR"
        print("  [%3d/%3d] %s %-22s %5.2fs %-9s %s"
              % (i, total, flag, fam[:22], rec["seconds"], str(rec.get("verdict")), row["name"][:44]))
        sys.stdout.flush()


def _scored(cache: dict, family: str, control: list) -> dict:
    """A family's control reading: sensitivity on the owner's anchors, specificity on his abstentions."""
    tp = fn = tn = fp = abst = missing = 0
    for row in control:
        rec = cache.get((ACTIVE_PROMPT, family, row["query"], row["name"]))
        if not rec or rec.get("verdict") is None:
            missing += 1
            continue
        v = rec["verdict"]
        if v == ABSTENTION:
            abst += 1
            continue
        if row["truth"] == "same":
            tp += v == "same"
            fn += v != "same"
        else:
            tn += v == "different"
            fp += v != "different"
    sens = tp / (tp + fn) if (tp + fn) else None
    spec = tn / (tn + fp) if (tn + fp) else None
    return {"family": family, "tp": tp, "fn": fn, "tn": tn, "fp": fp, "abstained": abst,
            "missing": missing, "sensitivity": sens, "specificity": spec,
            "passes_floor": bool(sens is not None and spec is not None
                                 and sens >= MIN_SENS and spec >= MIN_SPEC)}


def emit() -> int:
    cache = _load_cache()
    control = _control_rows()
    targets = _target_rows()
    scored = [_scored(cache, f, control) for f in FAMILIES]
    passes = [s["family"] for s in scored if s["passes_floor"]]
    #: THE STANDING RULE, and it is the whole point of having floors. MEASURED 2026-11-08: NO family cleared them
    #: under EITHER declared question, so the panel has no standing to order anything. It still writes its readings
    #: (they are evidence), but every row is marked as unordered rather than ranked - a chart nobody should read must
    #: not look like a chart.
    standing = "PANEL" if passes else "NONE"

    judged = {}
    for row in control + targets:
        recs = [cache.get((ACTIVE_PROMPT, f, row["query"], row["name"])) for f in FAMILIES]
        recs = [r for r in recs if r and r.get("verdict")]
        verdict, agreement = _vote(recs)
        judged[(row["query"], row["name"])] = {
            "panel_verdict": verdict, "panel_agreement": agreement,
            "votes": {r["family"]: r.get("verdict") for r in recs},
            "truth": row["truth"], "origin": row["origin"], "definition": row["definition"]}

    review = []
    for (q, n), v in judged.items():
        if v["origin"] != "unjudged":
            continue
        if v["panel_agreement"].startswith("unanimous"):
            continue
        review.append({"query": q, "cand_name": n, "panel_verdict": v["panel_verdict"] or "",
                       "panel_agreement": v["panel_agreement"],
                       "votes": _vote_cell(v["votes"]),
                       "cand_definition": (v["definition"] or "")[:SNIPPET_CHARS]})
    with DISAGREE_OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["query", "cand_name", "panel_verdict",
                                           "panel_agreement", "votes", "cand_definition"])
        w.writeheader()
        w.writerows(sorted(review, key=lambda r: (r["query"], r["panel_agreement"])))

    sheet = _rows(PREFILLED)
    extra = ["panel_verdict", "panel_agreement", "panel_votes", "review_priority"]
    with SHEET_OUT.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(sheet[0].keys()) + extra)
        w.writeheader()
        for r in sheet:
            v = judged.get((r["query"], r["cand_name"]))
            row = dict(r)
            if v:
                row["panel_verdict"] = v["panel_verdict"] or ""
                row["panel_agreement"] = v["panel_agreement"]
                row["panel_votes"] = _vote_cell(v["votes"])
                if standing == "NONE":
                    row["review_priority"] = "0-NO-STANDING"
                else:
                    row["review_priority"] = "1-SPLIT" if v["panel_agreement"].startswith(
                        ("split", "no-vote")) else "2-agreed"
            else:
                row["panel_verdict"] = ""
                row["panel_agreement"] = ""
                row["panel_votes"] = ""
                row["review_priority"] = "0-replay"
            w.writerow(row)

    target_verdicts = Counter(v["panel_verdict"] for k, v in judged.items()
                              if v["origin"] == "unjudged")
    receipt = {
        "instrument": "governance/evidence/golden_reanchor_panel_20261108.py",
        "stamp": datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"),
        "declared_in": "config/pipeline_config.yaml#retrieval_benchmark.reanchor.panel",
        "prompt": ACTIVE_PROMPT,
        "families": FAMILIES,
        "control_seed": CONTROL_SEED_HELDOUT if _HELDOUT[0] else CONTROL_SEED,
        "control_heldout": bool(_HELDOUT[0]),
        "families_passing_floor": passes,
        "standing": standing,
        "standing_note": ("NO family cleared both declared floors on this control arm, so no reading in the "
                          "disagreement file or the sheet orders the owner's attention. A low sensitivity against "
                          "the owner's own anchors means the family says 'different' to rows he accepted; a low "
                          "specificity means it says 'same' to rows he declined. Either way the votes are recorded "
                          "as evidence and NOT as a ranking (D-3273)." if standing == "NONE" else
                          "at least one family cleared both floors; rows are ordered where it voted."),
        "control": {"rows": len(control),
                    "positives": sum(1 for r in control if r["truth"] == "same"),
                    "negatives": sum(1 for r in control if r["truth"] == "different"),
                    "source": str(SIGNED_SHEET.relative_to(ROOT)),
                    "floors": {"min_control_sensitivity": MIN_SENS,
                               "min_control_specificity": MIN_SPEC}},
        "scores": scored,
        "unjudged_rows": len(targets),
        "unjudged_verdicts": dict(target_verdicts),
        "rows_in_review_file": len(review),
        "writes_decision": False,
        "writes_owner_signature": False,
        "note": ("panel_verdict is an ORDERING signal, never a label: decision and owner_signature are "
                 "the owner's columns and this instrument writes neither (D-2898/D-2939)."),
    }
    RECEIPT.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")

    print("\n--- control readings (the owner's own 2026-10-13 labels) ---")
    for s in scored:
        print("  %-32s sens=%s spec=%s abst=%d miss=%d floor=%s"
              % (s["family"][:32],
                 "n/a" if s["sensitivity"] is None else "%.2f" % s["sensitivity"],
                 "n/a" if s["specificity"] is None else "%.2f" % s["specificity"],
                 s["abstained"], s["missing"], "PASS" if s["passes_floor"] else "BELOW"))
    print("\n--- unjudged rows: panel reading ---")
    for v, n in target_verdicts.most_common():
        print("  %-10s %3d" % (str(v), n))
    if standing == "NONE":
        print("\n*** PANEL STANDING: NONE - no family cleared both floors, so nothing here is a ranking. ***")
    print("\ndisagreements: %s (%d row(s))" % (DISAGREE_OUT.relative_to(ROOT), len(review)))
    print("full sheet  : %s" % SHEET_OUT.relative_to(ROOT))
    print("receipt     : %s" % RECEIPT.relative_to(ROOT))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="order the owner's attention on the re-anchor sheet")
    ap.add_argument("--run", action="store_true", help="make the calls (resumable)")
    ap.add_argument("--emit", action="store_true", help="write projections + receipt (no calls)")
    ap.add_argument("--all", action="store_true", help="--run then --emit")
    ap.add_argument("--heldout", action="store_true",
                    help="score the control on the HELD-OUT positive sample (control_seed_heldout)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    _HELDOUT[0] = bool(args.heldout)
    print("prompt: %s | control seed: %d" % (ACTIVE_PROMPT, CONTROL_SEED_HELDOUT if _HELDOUT[0] else CONTROL_SEED))
    if args.selftest:
        return selftest()
    if not (args.run or args.emit or args.all):
        ap.print_help()
        return 1
    control, targets = _control_rows(), _target_rows()
    print("control: %d row(s) from the owner's 2026-10-13 signature (%d same / %d different)"
          % (len(control), sum(1 for r in control if r["truth"] == "same"),
             sum(1 for r in control if r["truth"] == "different")))
    print("targets: %d unjudged row(s)" % len(targets))
    if args.run or args.all:
        pairs = _dedupe(control + targets)
        run(pairs, FAMILIES[:2])
        cache = _load_cache()
        needs = []
        for row in pairs:
            recs = [cache.get((ACTIVE_PROMPT, f, row["query"], row["name"])) for f in FAMILIES[:2]]
            _v, agreement = _vote([r for r in recs if r])
            if agreement.startswith(("split", "no-vote")):
                needs.append(row)
        if len(FAMILIES) > 2 and needs:
            print("tie-break pass: %d split row(s) -> %s" % (len(needs), FAMILIES[2:]))
            run(needs, FAMILIES[2:])
    if args.emit or args.all:
        return emit()
    return 0


def selftest() -> int:
    """The voting rule and the control arithmetic must fail when they should (BUG-492)."""
    same, diff = {"verdict": "same"}, {"verdict": "different"}
    abst = {"verdict": ABSTENTION}
    checks = [
        ("two agree", _vote([same, same]), "same", "unanimous-2of2"),
        ("two split has NO verdict", _vote([same, diff]), None, "split-1of2"),
        ("one of three is not a majority", _vote([same, diff, abst]), None, "split-1of2"),
        ("two of three is", _vote([same, diff, same]), "same", "majority-2of3"),
        ("abstention is not a vote", _vote([same, abst]), "same", "unanimous-1of1"),
        ("all abstain", _vote([abst, abst]), None, "no-vote"),
        ("garbage verdict excluded", _vote([{"verdict": None}, diff]), "different", "unanimous-1of1"),
    ]
    bad = 0
    for label, got, want_v, want_a in checks:
        ok = (got[0] == want_v and got[1] == want_a)
        bad += not ok
        print("  %s %s: %s/%s" % ("ok " if ok else "FAIL", label, got[0], got[1]))
    control = ([{"query": "q", "name": "n", "truth": "same"}] * 3
               + [{"query": "q2", "name": "n2", "truth": "different"}] * 2)
    fake = {(ACTIVE_PROMPT, "F", "q", "n"): {"verdict": "same"},
            (ACTIVE_PROMPT, "F", "q2", "n2"): {"verdict": "same"}}
    s = _scored(fake, "F", control)
    red = (s["sensitivity"] == 1.0 and s["specificity"] == 0.0 and not s["passes_floor"])
    bad += not red
    print("  %s yes-man family REDS: sens=%s spec=%s passes_floor=%s"
          % ("ok " if red else "FAIL", s["sensitivity"], s["specificity"], s["passes_floor"]))
    print("selftest:", "PASS" if not bad else "FAIL (%d)" % bad)
    return 0 if not bad else 2


if __name__ == "__main__":
    raise SystemExit(main())
