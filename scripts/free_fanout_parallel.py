#!/usr/bin/env python3
"""free_fanout_parallel.py — run N free-tier fan-outs AT ONCE, each one through the door.

WHY THIS EXISTS (2026-11-04, owner ask: "can we use the three API keys in parallel?"). The answer was measured
before it was built: the three free rungs answer concurrently (F0 0.12 s, F2 0.89 s, F1 4.16 s on a 4-token
completion in one shell), and each sits on a DIFFERENT vendor account, so an extra child on one rung buys wall
time but not throughput. What did NOT exist was a way to run several free children at once that is still the
door's act: `check_free_tier_delegate.py --fanout` runs ONE child and blocks, so three parallel runs meant three
terminals and three remembered credential exports — a human procedure, not an instrument.

WHAT THIS IS, AND WHAT IT IS NOT. It is a SCHEDULER: it decides how many children are in flight and it collects
their exit codes. It is NOT a second gate and NOT a second ledger. Every child is planned, refused or allowed,
run, and FILED by `check_free_tier_delegate.py --fanout`, which the scheduler invokes as a subprocess — so the
canary, the brief's location rule, the stage, the scrubbed HOME and the receipt keep exactly ONE home (C21,
D-3034). A caller therefore cannot reach a vendor this door would refuse, and there is no second copy of the
policy for the two to disagree about.

THE VERDICT IS THE CHILDREN'S EXIT CODES, READ STRUCTURALLY (BUG-1228). Since that bug the door returns 0 only
for a run whose ANSWER was read structurally (ANSWERED), 1 for a refusal and 2 for "cannot measure". That makes
the exit code a sufficient verdict here — this module never parses a child's prose, because prose is what the
last generation of this rail got wrong.

    python3 scripts/free_fanout_parallel.py --providers groq,nvidia,zai --brief /tmp/b.md --task 'question'
    python3 scripts/free_fanout_parallel.py --selftest        # offline controls, no network, no spend
"""
from __future__ import annotations

import argparse
import concurrent.futures
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.check_free_tier_delegate import ALLOW, REFUSE, UNKNOWN, load_policy  # noqa: E402

GATE = "free_delegate_gate"
DOOR = ROOT / "scripts" / "check_free_tier_delegate.py"
#: The door's tri-state, named here so the arithmetic below reads as the vocabulary it is (not as magic numbers).
DOOR_ALLOW, DOOR_REFUSE, DOOR_UNKNOWN = ALLOW, REFUSE, UNKNOWN


def declared_concurrency(policy: dict[str, Any]) -> int:
    """The cap read from the ONE place it is declared (C12), never defaulted in code."""
    fanout = ((policy.get(GATE) or {}).get("fanout") or {})
    value = int(fanout.get("concurrency") or 0)
    if value <= 0:
        raise SystemExit("CANNOT MEASURE: free_delegate_gate.fanout.concurrency is not declared — the scheduler "
                         "will not invent a number")
    return value


def plan_faults(providers: list[str], concurrency: int) -> list[str]:
    """PURE: everything wrong with the ASK, before a child is born or a byte leaves the machine.

    THE DUPLICATE RULE IS THE POINT OF THIS MODULE. Two children on ONE rung spend the same vendor quota twice
    and cannot answer faster than one, so "parallel" over a repeated provider is a slower way to do one job —
    and it is the shape that would also make two children race for the same rate limit. Different vendors share
    nothing, which is why the cap is a count of VENDORS rather than of jobs.
    """
    faults: list[str] = []
    if not providers:
        faults.append("REFUSED: no provider named — a parallel fan-out with nothing in flight is not a run")
    seen: set[str] = set()
    for name in providers:
        key = name.strip().lower()
        if not key:
            faults.append("REFUSED: an empty provider name is not a vendor")
        elif key in seen:
            faults.append(f"REFUSED: '{name}' is named twice. A second child on the SAME free rung spends the same "
                          f"quota for the same wall clock; parallelism across one vendor is not a speed-up, and it "
                          f"is not what this instrument is for")
        seen.add(key)
    if len(providers) > concurrency:
        faults.append(f"REFUSED: {len(providers)} provider(s) asked for and free_delegate_gate.fanout."
                      f"concurrency declares {concurrency} — lower the ask, or raise the DECLARATION (a number "
                      f"changed in code would be a second home for a policy)")
    return faults


def verdict_over(codes: list[int]) -> tuple[int, str]:
    """PURE: the run's own exit contract over the children's codes (the door's tri-state, joined).

    0 = every child was ALLOWED and ANSWERED. 1 = every child REFUSED (a decision, not a failure). 2 = anything
    else: one child could not be measured, or the children disagree — and a disagreeing fan-out is precisely the
    case where a single number would be a lie about the other two.
    """
    if not codes:
        return UNKNOWN, "CANNOT MEASURE: no child reported an exit code"
    distinct = set(codes)
    if distinct == {DOOR_ALLOW}:
        return ALLOW, f"all {len(codes)} child(ren) were ALLOWED and ANSWERED"
    if distinct == {DOOR_REFUSE}:
        return REFUSE, f"all {len(codes)} child(ren) were REFUSED"
    detail = ", ".join(f"rc{c}×{codes.count(c)}" for c in sorted(distinct))
    return UNKNOWN, (f"the children do NOT agree ({detail}) — a mixed fan-out is reported as CANNOT MEASURE, "
                     f"never as the majority's answer")


def run_one(provider: str, model: str, brief: str, task: str, turns: int) -> dict[str, Any]:
    """Run ONE child through the door and return what it said, how long it took, and the process's OWN code."""
    argv = [sys.executable, str(DOOR), "--fanout", "--provider", provider]
    if model:
        argv += ["--model", model]
    argv += ["--brief", brief, "--task", task]
    if turns:
        argv += ["--max-turns", str(turns)]
    started = time.monotonic()
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    return {
        "provider": provider,
        "model": model or "(tier default)",
        "rc": proc.returncode,
        "seconds": round(time.monotonic() - started, 2),
        "stdout": (proc.stdout or "").strip(),
        "stderr": (proc.stderr or "").strip(),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI: fan the same brief to several vendors at once, then report each child separately."""
    ap = argparse.ArgumentParser(description="run several free-tier fan-outs concurrently, each through the door")
    ap.add_argument("--providers", default="", help="comma-separated free rungs, one child each (e.g. groq,nvidia,zai)")
    ap.add_argument("--brief", default="", help="the brief the free children may see; it MUST live outside this repo")
    ap.add_argument("--task", default="", help="the question or job, identical for every child")
    ap.add_argument("--model", default="", help="optional per-rung override: 'groq=openai/gpt-oss-20b,zai=glm-4.5-flash'")
    ap.add_argument("--max-turns", type=int, default=0, help="turns per child (default: the declaration's)")
    ap.add_argument("--selftest", action="store_true", help="run the offline controls (no network, no spend)")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    policy = load_policy()
    concurrency = declared_concurrency(policy)
    faults = plan_faults(providers, concurrency)
    if faults:
        for line in faults:
            print(line)
        return REFUSE
    if not args.task.strip():
        print("CANNOT MEASURE: --task is empty — a fan-out with no question asks nothing")
        return UNKNOWN
    if not Path(args.brief).expanduser().is_file():
        print(f"CANNOT MEASURE: --brief {args.brief!r} is not a readable file")
        return UNKNOWN
    overrides = {}
    for part in (args.model or "").split(","):
        if "=" in part:
            key, _, value = part.partition("=")
            overrides[key.strip().lower()] = value.strip()

    print(f"FANNING OUT {len(providers)} child(ren) at concurrency {concurrency}: {', '.join(providers)}")
    print(f"  brief {Path(args.brief).expanduser()} · task {len(args.task.strip())} chars · each child is planned, "
          f"run and FILED by scripts/check_free_tier_delegate.py (no second gate, no second ledger)")
    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(run_one, p, overrides.get(p.lower(), ""), args.brief, args.task.strip(),
                               args.max_turns) for p in providers]
        results = [f.result() for f in futures]
    wall = round(time.monotonic() - started, 2)

    print("")
    for row in results:
        print(f"── {row['provider']} · {row['model']} · exit {row['rc']} · {row['seconds']}s")
        for line in [ln for ln in row["stdout"].splitlines() if ln.strip()]:
            print(f"   {line}")
        for line in [ln for ln in row["stderr"].splitlines() if ln.strip()][:4]:
            print(f"   [stderr] {line}")
    serial = round(sum(float(row["seconds"]) for row in results), 2)
    print("")
    print(f"WALL {wall}s vs SERIAL {serial}s — the saving is measured, not claimed "
          f"({round(serial / wall, 2) if wall else 0}× )")
    rc, detail = verdict_over([int(row["rc"]) for row in results])
    print(f"VERDICT {'ALLOW' if rc == ALLOW else ('REFUSE' if rc == REFUSE else 'CANNOT MEASURE')}: {detail}")
    return rc


def selftest() -> int:
    """Offline controls for the two PURE decisions — the scheduler has no other rule of its own."""
    cases: list[tuple[str, Any, Any, Any, Any]] = [
        ("two children on ONE rung are refused (parallelism across one vendor is not a speed-up)",
         bool(plan_faults(["groq", "groq"], 3)), True, "refused", True),
        ("a provider repeated with different CASE is the same vendor",
         bool(plan_faults(["Groq", "groq"], 3)), True, "refused", True),
        ("three DIFFERENT rungs are permitted at the declared concurrency of 3",
         plan_faults(["groq", "nvidia", "zai"], 3), [], "no fault", []),
        ("more providers than the DECLARED concurrency is refused, never silently clamped",
         bool(plan_faults(["groq", "nvidia", "zai", "p4"], 3)), True, "refused", True),
        ("no provider at all is refused (a fan-out with nothing in flight is not a run)",
         bool(plan_faults([], 3)), True, "refused", True),
        ("every child ALLOWED is ALLOW", verdict_over([0, 0, 0])[0], ALLOW, "verdict", ALLOW),
        ("every child REFUSED is REFUSE, which is a decision and not a failure", verdict_over([1, 1])[0],
         REFUSE, "verdict", REFUSE),
        ("a MIXED fan-out is CANNOT MEASURE — never the majority's answer (BUG-1228's lesson)",
         verdict_over([0, 1, 0])[0], UNKNOWN, "verdict", UNKNOWN),
        ("one unmeasurable child poisons the whole run's verdict", verdict_over([0, 2])[0], UNKNOWN, "verdict", UNKNOWN),
        ("no child reporting is CANNOT MEASURE, never ALLOW (absent is not zero, D-2957)",
         verdict_over([])[0], UNKNOWN, "verdict", UNKNOWN),
    ]
    failed = 0
    for name, got, want, label, want_label in cases:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} ({label}={got}, want {want_label})")
    live = declared_concurrency(load_policy())
    print(f"  [{'PASS' if live >= 1 else 'FAIL'}] LIVE: the concurrency cap is DECLARED, not assumed "
          f"(free_delegate_gate.fanout.concurrency={live})")
    failed += 0 if live >= 1 else 1
    print(f"selftest: {len(cases) + 1 - failed}/{len(cases) + 1} controls ({len(cases)} fixture + 1 live)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
