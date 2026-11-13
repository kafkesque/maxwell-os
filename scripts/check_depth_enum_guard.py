#!/usr/bin/env python3
"""check_depth_enum_guard.py — D-3460a (BUG-1439): the depth enum has ONE home, a fold, a count and ONE retry.

WHY A RAIL AND NOT A COMMENT
----------------------------
Depth is a 4-value CLOSED set (universal | cross-domain | domain | specialized) that the
model emits as FREE TEXT inside the 79-column FB object — a grammar over that object is
refused (D-2556), so an out-of-enum token is a real, repeatable event. Measured behaviour
before this guard, in the producer itself:

  * "Cross Domain" / "cross_domain" / "domain." raised SparseClassificationError, so the
    caller quarantined the WHOLE FB — a spelling variant destroyed a 79-field record.
  * a token that was not a spelling variant had no counted, loud path at all: the stage
    kept a fallback label and the run summary read clean.

WHAT IS PINNED (all in the ONE reviewable producer, pipeline/stage4_merged_call.py)
  1. ONE declaration of the enum; no inline copy of the literal set anywhere in it.
  2. normalise_depth_token() is the reader of the raw label (fold, never invent).
  3. a true miss is COUNTED (_DEPTH_ENUM_STATS["misses"]) and LOUD (stderr).
  4. exactly ONE restated-enum retry, and its recovery is counted separately.
  5. a stable machine code 'depth_out_of_enum' so this cause is never confused with the
     D-2838 domain-cardinality FALLBACK (two causes behind one status = the BUG-260 shape).

Exit codes: 0 = intact, 1 = faults printed, 2 = cannot decide.
--selftest runs the known-answer controls only: the fold table, five mutant sources, and
two STUBBED end-to-end calls through merged_cribs_classify (no engine, no GPU).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # run as a script, not a module
    sys.path.insert(0, str(ROOT))
PRODUCER = ROOT / "pipeline" / "stage4_merged_call.py"
WRITER = "check_depth_enum_guard"

#: The old inline membership test that hid a second copy of the enum inside a bool.
FORBIDDEN_LITERAL = 'in ("universal", "cross-domain", "domain", "specialized")'

#: Known-answer fold table: (raw model output) -> (token the guard must produce).
FOLD_CASES: tuple[tuple[str, str], ...] = (
    ("domain", "domain"),
    ("DOMAIN", "domain"),
    (" Cross-Domain ", "cross-domain"),
    ("cross_domain", "cross-domain"),
    ("cross domain", "cross-domain"),
    ("specialized,", "specialized"),
    ('"universal"', "universal"),
    ("slug", "slug"),          # a true miss stays a miss: never coerced to "domain"
    ("", ""),
)

#: The smallest FB that survives build_merged_prompt + the semantic validator.
FB_STUB: dict = {
    "name": "Feedback Lag",
    "definition": "A delay between action and consequence degrades learning.",
    "mechanism": "The controller cannot attribute effect to cause.",
    "boundary": "Applies where the delay exceeds the actor's memory window.",
    "consequence": "Oscillation and over-correction.",
    "source_cluster": "cluster_1",
}


def fold_faults(fn) -> list[str]:
    """Run the known-answer fold table against the live normaliser."""
    faults: list[str] = []
    for raw, want in FOLD_CASES:
        got = fn(raw)
        if got != want:
            faults.append(f"{WRITER}: normalise_depth_token({raw!r}) -> {got!r}, expected {want!r}")
    return faults


def source_faults(src: str) -> list[str]:
    """Pin the four limbs of the guard in the producer source."""
    faults: list[str] = []
    if src.count("VALID_DEPTHS = {") != 1:
        faults.append(f"{WRITER}: {PRODUCER.name} declares the depth enum {src.count('VALID_DEPTHS = {')}x - the set must have ONE home (D-3460a)")
    if FORBIDDEN_LITERAL in src:
        faults.append(f"{WRITER}: {PRODUCER.name} still carries the inline enum literal {FORBIDDEN_LITERAL!r} - a second home is a second truth")
    if "normalise_depth_token(result.get(\"depth\"))" not in src:
        faults.append(f"{WRITER}: {PRODUCER.name} does not fold the raw depth before the membership test (D-3460a)")
    if '_DEPTH_ENUM_STATS["misses"] += 1' not in src:
        faults.append(f"{WRITER}: {PRODUCER.name} does not COUNT an out-of-enum depth (D-3460a)")
    if "depth_out_of_enum" not in src:
        faults.append(f"{WRITER}: {PRODUCER.name} carries no stable 'depth_out_of_enum' code - the cause merges into the D-2838 FALLBACK (BUG-260 shape)")
    if "restated-enum retry" not in src:
        faults.append(f"{WRITER}: {PRODUCER.name} does not attempt the ONE restated-enum retry (D-3460a)")
    if '_DEPTH_ENUM_STATS["recovered"] += 1' not in src:
        faults.append(f"{WRITER}: {PRODUCER.name} does not COUNT a recovered miss - a save must not read as a clean first pass")
    return faults


def stubbed_call_faults(monkeypatch) -> list[str]:
    """End-to-end through merged_cribs_classify with the transport stubbed out.

    Control A: a spelling variant is FOLDED with NO second model call.
    Control B: a genuine miss is COUNTED, re-asked EXACTLY once, and the recovery is a
               canonical label (and is still counted as a miss).
    """
    import pipeline.stage4_merged_call as mod

    faults: list[str] = []
    real_json = mod.call_omlx_json
    real_focused = mod.classify_depth_focused
    try:
        base = {
            "application": "Use it to shorten the feedback loop before tuning gains.",
            "discipline": "theoretical physics",
            "domains": ["emerging"],
            "evidence": "cited",
            "failure_mode": "Over-correction.",
            "elaboration": "Delay exceeds the memory window.",
            "keywords": "feedback, delay",
        }
        # Control A: fold only, no retry.
        calls: list[str] = []

        def _focused_stub(*_a, **_k):
            calls.append("focused")
            return "domain"

        mod.classify_depth_focused = _focused_stub
        mod.call_omlx_json = lambda **_k: dict(base, depth="Cross Domain ")
        before = mod.depth_enum_stats()
        got = mod.merged_cribs_classify(dict(FB_STUB), boundary=False, model="stub")
        if got.get("depth") != "cross-domain":
            faults.append(f"{WRITER}: CONTROL A FAILED - a spelling variant was not folded (depth={got.get('depth')!r})")
        if calls:
            faults.append(f"{WRITER}: CONTROL A FAILED - a spelling variant spent a model retry ({calls})")
        if mod.depth_enum_stats()["misses"] != before["misses"]:
            faults.append(f"{WRITER}: CONTROL A FAILED - a spelling variant was counted as a miss")

        # Control B: a true miss -> counted + exactly one retry + recovered.
        calls.clear()
        mod.call_omlx_json = lambda **_k: dict(base, depth="slug")
        before = mod.depth_enum_stats()
        got = mod.merged_cribs_classify(dict(FB_STUB), boundary=False, model="stub")
        after = mod.depth_enum_stats()
        if got.get("depth") != "domain":
            faults.append(f"{WRITER}: CONTROL B FAILED - the retry did not recover a label (depth={got.get('depth')!r})")
        if len(calls) != 1:
            faults.append(f"{WRITER}: CONTROL B FAILED - expected exactly ONE restated-enum retry, saw {len(calls)}")
        if after["misses"] - before["misses"] != 1:
            faults.append(f"{WRITER}: CONTROL B FAILED - the miss was not counted")
        if after["recovered"] - before["recovered"] != 1:
            faults.append(f"{WRITER}: CONTROL B FAILED - the recovery was not counted apart")

        # Control C: a miss whose retry also fails must stay COUNTED and must not crash.
        calls.clear()

        def _focused_raises(*_a, **_k):
            calls.append("focused")
            raise RuntimeError("stub transport failure")

        mod.classify_depth_focused = _focused_raises
        before = mod.depth_enum_stats()
        try:
            mod.merged_cribs_classify(dict(FB_STUB), boundary=False, model="stub")
        except Exception:
            pass  # the row fails closed downstream; what matters is the count
        after = mod.depth_enum_stats()
        if after["misses"] - before["misses"] != 1 or after["recovered"] != before["recovered"]:
            faults.append(f"{WRITER}: CONTROL C FAILED - a failed retry was not counted as an unrecovered miss")
        if len(calls) != 1:
            faults.append(f"{WRITER}: CONTROL C FAILED - expected exactly ONE retry attempt, saw {len(calls)}")
    finally:
        mod.call_omlx_json = real_json
        mod.classify_depth_focused = real_focused
    return faults


def selftest() -> int:
    from pipeline.stage4_merged_call import normalise_depth_token

    try:
        src = PRODUCER.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"{WRITER}: cannot read {PRODUCER.name} ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    faults = fold_faults(normalise_depth_token) + source_faults(src) + stubbed_call_faults(None)
    controls: list[str] = []
    if not source_faults(src + '\nVALID_DEPTHS = {"domain"}\n'):
        controls.append(f"{WRITER}: CONTROL FAILED - a second enum home did not fire")
    if not source_faults(src.replace('_DEPTH_ENUM_STATS["misses"] += 1', "pass")):
        controls.append(f"{WRITER}: CONTROL FAILED - a removed miss-counter did not fire")
    if not source_faults(src.replace("restated-enum retry", "retry")):
        controls.append(f"{WRITER}: CONTROL FAILED - a removed restated-enum retry did not fire")
    if not source_faults(src + "\nx = merged.get('depth') " + FORBIDDEN_LITERAL + "\n"):
        controls.append(f"{WRITER}: CONTROL FAILED - the inline enum literal did not fire")
    if not fold_faults(lambda _raw: "domain"):
        controls.append(f"{WRITER}: CONTROL FAILED - a coercing normaliser did not fire")
    faults += controls
    for f in faults:
        print(f)
    print(f"{WRITER}: {'SELFTEST PASS' if not faults else 'SELFTEST FAIL'} "
          f"({len(FOLD_CASES)} fold cases, 3 stubbed calls, 5 mutant controls)")
    return 0 if not faults else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--selftest", action="store_true", help="known-answer controls only")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    try:
        src = PRODUCER.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"{WRITER}: cannot read {PRODUCER.name} ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    from pipeline.stage4_merged_call import normalise_depth_token

    faults = fold_faults(normalise_depth_token) + source_faults(src)
    for f in faults:
        print(f)
    print(f"{WRITER}: {'ok the depth enum has one home, a fold, a count and one retry' if not faults else f'{len(faults)} fault(s)'}")
    return 0 if not faults else 1


if __name__ == "__main__":
    sys.exit(main())
