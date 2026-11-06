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
    python3 scripts/free_fanout_parallel.py --jobs /tmp/wave3.json      # THREE DIFFERENT tasks, one per vendor
    python3 scripts/free_fanout_parallel.py --selftest        # offline controls, no network, no spend

WHAT CHANGED 2026-11-06 (D-3357 / BUG-1319), BY QUOTATION (D-3038). The paragraph above read: "It is NOT a
second gate and NOT a second ledger." The GATE half still holds exactly — no policy is decided here and no child
is allowed or refused by this module. The LEDGER half is CORRECTED IN PLACE rather than deleted: the scheduler
now files ONE row about the WAVE (its shape, its wall clock, its serial sum, the children's joined verdict) into
`free_delegate_gate.fanout.wave_ledger`. That row is not a second copy of anything — it is a subject the child
rows CANNOT express: a child row carries a SECOND-RESOLUTION `ts`, so three children that started together are
indistinguishable, after the fact, from three children run one after another. MEASURED 2026-11-06 on the 8 waves
in `governance/free_delegate_fanout.jsonl`: every wave's children share one timestamp, and NOTHING in this tree
can answer "did the parallel lane save wall time?" — the question the lane exists for. A row about a CHILD is
still the door's, alone (C21).

AND THE WAVE NOW DECLARES ITS SHAPE, because the shape is what the wave may be CITED as (D-3273). `--jobs` asks N
DIFFERENT questions and buys N units of work in one wall clock; the legacy `--providers` + `--task` asks ONE
question and produces N drafts of ONE answer, whose deliverable is the DISAGREEMENT and never a vote. A wave with
some children repeating a task and others not is neither, so it is REFUSED by name rather than read as whichever
of the two a reader prefers. The vocabulary is declared in the policy and this module refuses to invent one.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.check_free_tier_delegate import (  # noqa: E402
    ALLOW,
    REFUSE,
    UNKNOWN,
    confined_path,
    load_policy,
)
from scripts.lib.free_wave_shape import (  # noqa: E402
    DISTINCT_TASKS,
    MIXED,
    SAME_QUESTION_TRIANGULATION,
    SHAPE_KEYS,
    mixed_refusal,
    task_digest,
    unknown_shape,
    wave_shape,
)

GATE = "free_delegate_gate"
DOOR = ROOT / "scripts" / "check_free_tier_delegate.py"
#: The door's tri-state, named here so the arithmetic below reads as the vocabulary it is.
DOOR_ALLOW, DOOR_REFUSE, DOOR_UNKNOWN = ALLOW, REFUSE, UNKNOWN

#: THE THREE DECLARED WAVE SHAPES (D-3357) ARE NOT DECLARED HERE. The rule that decides a wave's shape, and the
#: names it can return, live in `scripts/lib/free_wave_shape.py` — the PURE side of this lane's seam (T-221), where
#: a mutation can measure them: this module imports the free-tier door, so IT cannot run inside the mutation gate's
#: fixture (MEASURED 2026-11-06: the fixture copies `scripts/` and `config/`; the door needs `pipeline/` and
#: `agent/`). The SENTENCES a shape licenses live in `free_delegate_gate.fanout.wave_shapes`, read through
#: `declared_shapes`; the LIVE control below asserts the code's three names and the policy's three keys are equal.
#: The keys one job may carry (`--jobs`). A key that is NOT here is a typo, and a typo is REFUSED rather than
#: ignored: a job whose author spelled `model` as `modle` would otherwise run on the tier's default and read as
#: the run they asked for (D-3034 — a declaration nothing reads is not a control).
JOB_KEYS = ("provider", "brief", "task", "model")
WRITER = "free_fanout_parallel.py"


def fanout_block(policy: dict[str, Any]) -> dict[str, Any]:
    """THE traversal into `free_delegate_gate.fanout` — every reader in this module goes through it (C12/C21).

    Five readers walked this path by hand before (the cap, the shapes, the two ledgers, the selftest), and five
    copies of one traversal is five chances for one of them to read a different block after a policy edit.
    """
    block = ((policy.get(GATE) or {}).get("fanout") or {})
    return block if isinstance(block, dict) else {}


def declared_concurrency(policy: dict[str, Any]) -> int:
    """The cap read from the ONE place it is declared (C12), never defaulted in code."""
    fanout = fanout_block(policy)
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


def declared_shapes(policy: dict[str, Any]) -> dict[str, Any]:
    """The DECLARED shape vocabulary, or `{}`. Never defaulted: an absent vocabulary is not "the old one"."""
    shapes = fanout_block(policy).get("wave_shapes") or {}
    return shapes if isinstance(shapes, dict) else {}


def shape_of(jobs: list[dict[str, Any]], policy: dict[str, Any]) -> str:
    """The wave's shape in the DECLARED vocabulary, or a refusal when code and policy disagree (C12/C16)."""
    shapes = declared_shapes(policy)
    if not shapes:
        raise SystemExit("CANNOT MEASURE: free_delegate_gate.fanout.wave_shapes is not declared — the wave's shape "
                         "is what it may be CITED as, and this module will not invent a vocabulary")
    shape = wave_shape([str(job.get("task") or "") for job in jobs])
    disagreement = unknown_shape(shape, shapes)
    if disagreement:
        raise SystemExit(disagreement[0])
    return shape


def job_faults(jobs: list[dict[str, Any]]) -> list[str]:
    """PURE: the STRUCTURE of the ask (REFUSE-class). Whether a vendor may be reached is the DOOR's question."""
    faults: list[str] = []
    if not jobs:
        faults.append("REFUSED: no job at all — a fan-out with nothing in flight is not a run")
    for i, job in enumerate(jobs, start=1):
        if not isinstance(job, dict):
            faults.append(f"REFUSED: job {i} is {type(job).__name__}, not an object")
            continue
        unknown = sorted(set(job) - set(JOB_KEYS))
        if unknown:
            faults.append(f"REFUSED: job {i} carries undeclared key(s) {unknown} — a mistyped key would be ignored "
                          f"and the job would still run, which is an ask nobody made")
        missing = [key for key in ("provider", "task") if not str(job.get(key) or "").strip()]
        if missing:
            faults.append(f"REFUSED: job {i} is missing {missing}")
    return faults


def measurement_faults(jobs: list[dict[str, Any]]) -> list[str]:
    """PURE: what makes the ask UNMEASURABLE (UNKNOWN-class) — the same two checks the single-task path ran."""
    faults: list[str] = []
    for i, job in enumerate(jobs, start=1):
        if not str(job.get("task") or "").strip():
            faults.append(f"CANNOT MEASURE: job {i}'s task is empty — a child with no question asks nothing")
        brief = str(job.get("brief") or "").strip()
        if not brief:
            faults.append(f"CANNOT MEASURE: job {i} names no brief — every child reads an authored brief")
        elif not Path(brief).expanduser().is_file():
            faults.append(f"CANNOT MEASURE: job {i}'s brief {brief!r} is not a readable file")
    return faults


def load_jobs(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Read a `--jobs` file: a JSON list of {provider, brief, task, model?}. Returns (jobs, refusals)."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [], [f"REFUSED: --jobs {str(path)!r} does not exist"]
    except (OSError, ValueError) as exc:
        return [], [f"REFUSED: --jobs {str(path)!r} is not readable JSON ({exc})"]
    if not isinstance(raw, list):
        return [], [f"REFUSED: --jobs must hold a LIST of jobs, got {type(raw).__name__}"]
    return [job for job in raw if isinstance(job, dict)], job_faults(raw)


def file_wave(record: dict[str, Any]) -> Path:
    """Append the WAVE's own row to the declared ledger (C6: the ONE guarded appender), and return its path."""
    rel = fanout_block(load_policy()).get("wave_ledger") or ""
    target = confined_path(str(rel), "free_delegate_gate.fanout.wave_ledger")
    target.parent.mkdir(parents=True, exist_ok=True)
    from scripts.lib.write_guard import append_lines

    # The door's own reason for this line, verbatim in intent: append_lines READS the pre-image, so a ledger that
    # does not exist yet raises rather than creating one, and creating it empty is the zero-line pre-image the
    # suffix-only invariant is stated over. Done here for the same reason it is done there (BUG-1174).
    target.touch(exist_ok=True)
    append_lines(target, [json.dumps(record, sort_keys=True)], writer=WRITER)
    return target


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


def build_jobs(args: argparse.Namespace) -> tuple[list[dict[str, Any]], list[str]]:
    """PURE-ish: the ask, in ONE shape — a list of jobs. Two entry points, ONE run path (C21)."""
    if args.jobs:
        if args.providers or args.task.strip() or args.brief.strip():
            return [], ["REFUSED: --jobs and --providers/--brief/--task name TWO different asks in one run — a wave "
                        "is one ask, and the run path below would have to pick one of them for you"]
        return load_jobs(Path(args.jobs).expanduser())
    overrides: dict[str, str] = {}
    for part in (args.model or "").split(","):
        if "=" in part:
            key, _, value = part.partition("=")
            overrides[key.strip().lower()] = value.strip()
    providers = [p.strip() for p in args.providers.split(",") if p.strip()]
    return [{"provider": p, "brief": args.brief, "task": args.task.strip(), "model": overrides.get(p.lower(), "")}
            for p in providers], []


def main(argv: list[str] | None = None) -> int:
    """CLI: run N free-tier children at once — N DIFFERENT tasks (`--jobs`) or one question (`--task`) — each child
    through the door, then report each child separately and the wave as ONE measured row."""
    ap = argparse.ArgumentParser(description="run several free-tier fan-outs concurrently, each through the door")
    ap.add_argument("--providers", default="", help="comma-separated free rungs, one child each (e.g. groq,nvidia,zai)")
    ap.add_argument("--brief", default="", help="the brief the free children may see; it MUST live outside this repo")
    ap.add_argument("--task", default="", help="the question or job, IDENTICAL for every child (the triangulation shape)")
    ap.add_argument("--jobs", default="", help="a JSON list of {provider, brief, task, model?} — one DIFFERENT "
                                              "question per child (the throughput shape, D-3357)")
    ap.add_argument("--model", default="", help="optional per-rung override: 'groq=openai/gpt-oss-20b,zai=glm-4.5-flash'")
    ap.add_argument("--max-turns", type=int, default=0, help="turns per child (default: the declaration's)")
    ap.add_argument("--selftest", action="store_true", help="run the offline controls (no network, no spend)")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    policy = load_policy()
    concurrency = declared_concurrency(policy)
    jobs, faults = build_jobs(args)
    if not faults:
        faults = job_faults(jobs)
    if not faults:
        faults = plan_faults([str(job.get("provider", "")) for job in jobs], concurrency)
    #: EVERY fault above is REFUSE-class: a structural, width or vendor-repeat fault is a misask, not a reading.
    shape = ""
    if not faults:
        shape = shape_of(jobs, policy)          # raises (CANNOT MEASURE) when code and policy disagree
        faults = mixed_refusal(shape)
    if faults:
        for line in faults:
            print(line)
        return REFUSE

    faults = measurement_faults(jobs)
    if faults:
        for line in faults:
            print(line)
        return UNKNOWN

    declared_entry = (declared_shapes(policy).get(shape) or {})
    licenses = str(declared_entry.get("licenses") or "") if isinstance(declared_entry, dict) else str(declared_entry)
    print(f"FANNING OUT {len(jobs)} child(ren) at concurrency {concurrency}: "
          f"{', '.join(str(job['provider']) for job in jobs)}")
    print(f"  WAVE SHAPE {shape} — {licenses}")
    print(f"  {len({task_digest(str(job['task'])) for job in jobs})} distinct task digest(s) across "
          f"{len(jobs)} child(ren) · each child is planned, run and FILED by scripts/check_free_tier_delegate.py "
          f"(no second gate, no second ledger)")
    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(run_one, str(job["provider"]), str(job.get("model") or ""), str(job["brief"]),
                               str(job["task"]).strip(), args.max_turns) for job in jobs]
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
    # THE WAVE'S OWN ROW (D-3357): the subject no child row can express. A child row carries a second-resolution
    # `ts`, so children that started together are indistinguishable afterwards from children run one after another —
    # and "did the parallel lane save wall time?" is the question the lane exists for. Filed BEFORE the return so a
    # mixed wave files its row too: an unmeasurable run is a measurement.
    try:
        where = file_wave({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "shape": shape,
            "licenses": licenses,
            "providers": [str(job["provider"]) for job in jobs],
            "models": [str(job.get("model") or "(tier default)") for job in jobs],
            "task_sha256_16": [task_digest(str(job["task"])) for job in jobs],
            "child_rc": [int(row["rc"]) for row in results],
            "child_seconds": [float(row["seconds"]) for row in results],
            "wall_s": wall,
            "serial_s": serial,
            "speedup": round(serial / wall, 2) if wall else 0,
            "verdict": "ALLOW" if rc == ALLOW else ("REFUSE" if rc == REFUSE else "CANNOT MEASURE"),
            "verdict_detail": detail,
            "child_rows_live_in": str(fanout_block(policy).get("ledger") or ""),
            "ledger_writer": WRITER,
        })
        print(f"WAVE FILED: {where.relative_to(ROOT)} — the child rows stay the door's ({len(results)} of them)")
    except SystemExit as exc:            # a wave with no declared home is named, and the run still returns its verdict
        print(f"WAVE NOT FILED (rc {exc.code}): the wave_ledger is not declared — the children's rows are still on "
              f"disk, and this wave's wall clock is a claim until it has a home")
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
        # ── THE WAVE'S SHAPE (D-3357) — the one thing a wave may be CITED as, so it is the one thing a control must
        #    hold. Each control below states a claim a reader could otherwise make from the ledger alone.
        ("three DIFFERENT tasks are distinct_tasks — N units of work in one wall clock",
         wave_shape(["question A", "question B", "question C"]), DISTINCT_TASKS, "shape", DISTINCT_TASKS),
        ("ONE task asked of every child is same_question_triangulation — N drafts, ONE unit of work",
         wave_shape(["one question", "one question", "one question"]), SAME_QUESTION_TRIANGULATION, "shape",
         SAME_QUESTION_TRIANGULATION),
        ("a task is compared AFTER stripping, so ' q ' and 'q' are ONE question (not two units of work)",
         wave_shape([" q ", "q"]), SAME_QUESTION_TRIANGULATION, "shape", SAME_QUESTION_TRIANGULATION),
        ("one child is distinct_tasks — one unit of work, labelled honestly for what it is",
         wave_shape(["only question"]), DISTINCT_TASKS, "shape", DISTINCT_TASKS),
        ("two of three repeating is MIXED, and a mixed wave is REFUSED (it can be cited as neither shape)",
         bool(mixed_refusal(wave_shape(["a", "a", "b"]))), True, "refused", True),
        ("the refusal NAMES both lawful shapes, so the ask it wants is not left to the reader",
         all(key in (mixed_refusal(MIXED) or [""])[0] for key in (DISTINCT_TASKS, SAME_QUESTION_TRIANGULATION)),
         True, "named", True),
        ("a job carrying an UNDECLARED key is refused — a typo'd 'modle' must not run on the tier default",
         bool(job_faults([{"provider": "groq", "brief": "b", "task": "t", "modle": "x"}])), True, "refused", True),
        ("--jobs and --providers in ONE run is refused: a wave is one ask, and the run path would have to pick",
         bool(build_jobs(argparse.Namespace(jobs="j.json", providers="groq", task="t", brief="b", model=""))[1]),
         True, "refused", True),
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
    # ── THE CLOSED VOCABULARY (BUG-1316's discipline applied to a name instead of a threshold): the code's three
    #    shapes and the policy's must be the SAME SET. A shape the rule can return and the policy never declares
    #    would be read by `shape_of` as a code/config disagreement; a shape the policy declares and the rule can
    #    never return would be a declaration with no reader (D-3034).
    declared = declared_shapes(load_policy())
    same = sorted(SHAPE_KEYS) == sorted(declared)
    print(f"  [{'PASS' if same else 'FAIL'}] LIVE: every shape the rule can return is DECLARED in the policy "
          f"(code {sorted(SHAPE_KEYS)}, policy {sorted(declared)})")
    failed += 0 if same else 1
    home = str(fanout_block(load_policy()).get("wave_ledger") or "")
    print(f"  [{'PASS' if home else 'FAIL'}] LIVE: the wave's own row has a DECLARED home "
          f"(free_delegate_gate.fanout.wave_ledger={home or 'ABSENT'}) — a wall clock with no home is a claim")
    failed += 0 if home else 1
    print(f"selftest: {len(cases) + 3 - failed}/{len(cases) + 3} controls ({len(cases)} fixture + 3 live)")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
