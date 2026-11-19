#!/usr/bin/env python3
"""check_call_deadline.py — T-394: the model call is bounded on the clock and the engine stops when the reader is gone.

WHY THIS RAIL EXISTS (T-394 / BUG-1469 / D-3474). BUG-1469 measured that lane 1 sat with a frozen checkpoint for
18 minutes at zero CPU while omlx-server burned 81% of a core generating for a client that was no longer reading;
engine CPU fell to 0.8% within seconds of the client dying. The 180 s wall-clock guard in pipeline/omlx_call.py
could not fire because stage2_extract.py joined its worker pool through ThreadPoolExecutor's context manager,
whose shutdown(wait=True) is an UNTIMED join; the child and the supervisor also ignored their stop signals. An
unbounded sink does not just waste time, it invalidates every remaining wall-clock lane estimate.

THE REMEDY IS FOUR PARTS, AND THIS RAIL FALSIFIES THE WIRING OF EACH, never the live behaviour it cannot run:
  1. `pipeline/omlx_call.py` — `_post_with_wall_clock` joins a daemon thread on `wall_clock_deadline`, closes the
     session on expiry (client-side cancel), and the payload carries a `max_tokens` cap (server-side bound).
  2. `pipeline/stage2_extract.py` — `_thread_pool_nowait` exits with `shutdown(wait=False, cancel_futures=True)`,
     so the main thread never waits on an untimed join.
  3. `scripts/s2_supervise.py` — `stop_child` SIGTERMs the child's process group and escalates to SIGKILL after a
     grace period, so a stop signal reaches the thread pool rather than being ignored.
  4. `config/pipeline_config.yaml` — the deadlines are DECLARED (wall_clock_deadline_sec, stall_kill_seconds),
     never hardcoded (C12).

CLAUSES 1-3 OF THE GATE ARE LIVE BEHAVIOURS (a stub engine that never streams; engine CPU returning to idle with
the child alive; SIGTERM killing the child group in under 30 s). Clause 4 — "the bound costs nothing in quality" —
is NOT a wedge and is no longer asked of one: it is measured on the frozen fixture's own `created_at` clock by
`scripts/check_deadline_margin.py` (D-3588, see `config/call_deadline.yaml#margin`), because a deadline that never
fires cannot change what the pipeline produces. A read-only rail cannot run any of them, so it falsifies the
RECORD instead: `evidence_file` must carry a PASS row per required clause, and the LAST row per clause wins (an
append-only receipt can be superseded, and a stale PASS must not mask a fresh FAIL).

Exit: 0 = every landmark present, every deadline declared, all clauses recorded PASS | 1 = FAULT (a fix is not
landed, a deadline is not declared, or the wedge has not run) | 2 = FATAL (the config or a code file is unreadable).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402

CONFIG_REL = "config/call_deadline.yaml"


class Fatal(Exception):
    """The config or a declared code file is unreadable. Never a fault: an unreadable contract cannot falsify."""


def load_config(path: Path) -> dict:
    """The declaration, refused rather than defaulted when any limb is missing (C12: no value without a home)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    for key in ("code", "config_file", "config_keys", "evidence_file", "evidence_clauses"):
        if key not in doc:
            raise Fatal(f"{path}#{key} is not declared — a bound with no declared shape is unfalsifiable (T-394)")
    code = doc.get("code")
    if not isinstance(code, dict) or not code:
        raise Fatal(f"{path}#code is not a non-empty mapping — a contract with no code landmarks has no shape")
    for fname, marks in code.items():
        if not isinstance(fname, str) or not fname:
            raise Fatal(f"{path}#code has a non-string file key")
        if not isinstance(marks, list) or not marks or not all(isinstance(m, str) and m for m in marks):
            raise Fatal(f"{path}#code[{fname!r}] is not a non-empty list of non-empty strings")
    if not isinstance(doc.get("config_file"), str) or not doc["config_file"]:
        raise Fatal(f"{path}#config_file is not a non-empty string")
    if not isinstance(doc.get("config_keys"), list) or not doc["config_keys"]:
        raise Fatal(f"{path}#config_keys is not a non-empty list")
    if not isinstance(doc.get("evidence_file"), str) or not doc["evidence_file"]:
        raise Fatal(f"{path}#evidence_file is not a non-empty string")
    clauses = doc.get("evidence_clauses")
    if not isinstance(clauses, list) or not clauses or not all(isinstance(c, int) for c in clauses):
        raise Fatal(f"{path}#evidence_clauses is not a non-empty list of ints")
    return doc


def read_code(code_map: dict) -> tuple[dict, list[str]]:
    """(counts, faults). Every declared landmark must be present in its file's text; a missing landmark is a fault."""
    faults: list[str] = []
    present = 0
    missing = 0
    for fname, marks in code_map.items():
        fpath = REPO / fname
        try:
            text = fpath.read_text(encoding="utf-8")
        except OSError as exc:
            raise Fatal(f"{fpath} is unreadable: {exc}") from exc
        for mark in marks:
            if mark in text:
                present += 1
            else:
                missing += 1
                faults.append(f"{fname} lacks the landmark {mark!r} — the BUG-1469 remedy is not wired")
    counts = {
        "files": list(code_map.keys()),
        "landmarks_present": present,
        "landmarks_missing": missing,
    }
    return counts, faults


def _walk_values(node: object):
    """Yield (key, value) for every dict entry anywhere under `node`, so a deadline is found wherever it lives."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _walk_values(v)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_values(item)


def read_config_keys(config_file: str, keys: list[str]) -> tuple[dict, list[str]]:
    """(counts, faults). Every key must be declared in the config with a positive integer value."""
    fpath = REPO / config_file
    try:
        doc = yaml.safe_load(fpath.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{fpath} is unreadable: {exc}") from exc
    found: dict[str, list[object]] = {}
    for k, v in _walk_values(doc):
        if k in keys:
            found.setdefault(str(k), []).append(v)
    faults: list[str] = []
    for key in keys:
        positive = [v for v in found.get(key, []) if isinstance(v, int) and v > 0]
        if not positive:
            faults.append(f"{config_file} does not declare `{key}` with a positive integer value")
    counts = {
        "config": config_file,
        "keys_required": list(keys),
        "keys_found": sorted(found.keys()),
    }
    return counts, faults


def read_evidence(evidence_file: str, clauses: list[int]) -> tuple[dict, list[str]]:
    """(counts, faults). Absent is a FAULT (the wedge has not run); present but malformed is FATAL."""
    fpath = REPO / evidence_file
    if not fpath.exists():
        counts = {
            "evidence": evidence_file,
            "exists": False,
            "clauses_recorded": [],
            "clauses_required": list(clauses),
        }
        faults = [
            f"live-wedge evidence absent at {evidence_file} — the fix is coded but clauses "
            f"{sorted(clauses)} have not been run (T-394 gate 1-4)"
        ]
        return counts, faults
    recorded: list[int] = []
    last: dict[int, object] = {}
    try:
        with fpath.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise Fatal(f"{fpath} has a non-JSON line: {exc}") from exc
                c = row.get("clause")
                if isinstance(c, int):
                    # THE LAST ROW WINS, per clause. An append-only receipt can be SUPERSEDED by a later run, and
                    # a reader that counts any PASS ever recorded lets a stale PASS mask a fresh FAIL — the same
                    # shape the bug register had to fix when closure prose never reached state (C15). Each
                    # instrument owns its own clause, so last-wins across instruments is exactly right here.
                    last[c] = row.get("result")
    except OSError as exc:
        raise Fatal(f"{fpath} is unreadable: {exc}") from exc
    recorded = [c for c, result in sorted(last.items()) if result in ("PASS", "ok", "passed", True)]
    missing = [c for c in clauses if c not in recorded]
    faults = [f"clause {c} is not recorded as PASS in {evidence_file}" for c in missing]
    counts = {
        "evidence": evidence_file,
        "exists": True,
        "clauses_recorded": sorted(recorded),
        "clauses_required": list(clauses),
    }
    return counts, faults


def _describe(counts: dict) -> str:
    return (
        f"code {counts.get('landmarks_present')}/{counts.get('landmarks_present', 0) + counts.get('landmarks_missing', 0)} "
        f"landmarks | config keys found {counts.get('keys_found')} | evidence {counts.get('exists')} "
        f"clauses {counts.get('clauses_recorded')}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no live read")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        cfg = load_config(Path(args.config))
        code_counts, code_faults = read_code(cfg["code"])
        cfg_counts, cfg_faults = read_config_keys(str(cfg["config_file"]), [str(k) for k in cfg["config_keys"]])
        ev_counts, ev_faults = read_evidence(str(cfg["evidence_file"]), [int(c) for c in cfg["evidence_clauses"]])
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_call_deadline): {exc}")
        return 2
    faults = code_faults + cfg_faults + ev_faults
    if faults:
        print("FAIL call deadline (T-394): the bound is not yet proven —")
        for fault in faults:
            print("  - " + fault)
        print(f"  measured: code {code_counts['landmarks_present']} present / "
              f"{code_counts['landmarks_missing']} missing | "
              f"config keys found {cfg_counts['keys_found']} | "
              f"evidence exists={ev_counts['exists']} clauses {ev_counts['clauses_recorded']}")
        return 1
    print(f"ok call deadline (T-394): all landmarks wired, deadlines declared, all clauses recorded — "
          f"code {code_counts['landmarks_present']} present, "
          f"config keys found {cfg_counts['keys_found']}, evidence clauses {ev_counts['clauses_recorded']}")
    return 0


# ——— known-answer controls ———


def _write(root: Path, name: str, text: str) -> Path:
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def selftest() -> int:
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        # 1. a fully-wired code map is GREEN (no faults)
        a = _write(root, "a.py", "def f():\n    session.close()\n")
        counts, faults = read_code({str(a): ["session.close()"]})
        check("present landmark is green", not faults, str(faults))

        # 2. a missing landmark is a FAULT
        counts, faults = read_code({str(a): ["def _post_with_wall_clock"]})
        check("missing landmark is a fault", any("lacks" in f for f in faults), str(faults))

        # 3. an unreadable code file is FATAL
        try:
            read_code({str(root / "absent.py"): ["x"]})
            check("missing code file is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing code file is Fatal", True)

        # 4. a config declaring a positive deadline is GREEN
        cfg = _write(root, "cfg.yaml", "wall_clock_deadline_sec: 180\nstall_kill_seconds: 1800\n")
        counts, faults = read_config_keys(str(cfg), ["wall_clock_deadline_sec", "stall_kill_seconds"])
        check("positive deadlines are green", not faults, str(faults))

        # 5. a config missing a deadline is a FAULT
        cfg2 = _write(root, "cfg2.yaml", "wall_clock_deadline_sec: 180\n")
        counts, faults = read_config_keys(str(cfg2), ["wall_clock_deadline_sec", "stall_kill_seconds"])
        check("missing deadline is a fault", any("stall_kill_seconds" in f for f in faults), str(faults))

        # 6. a non-positive deadline is a FAULT
        cfg3 = _write(root, "cfg3.yaml", "wall_clock_deadline_sec: 0\nstall_kill_seconds: -1\n")
        counts, faults = read_config_keys(str(cfg3), ["wall_clock_deadline_sec", "stall_kill_seconds"])
        check("non-positive deadline is a fault", len(faults) == 2, str(faults))

        # 7. complete evidence is GREEN
        ev = _write(root, "ev.jsonl", '{"clause": 1, "result": "PASS"}\n{"clause": 2, "result": "PASS"}\n'
                                      '{"clause": 3, "result": "PASS"}\n{"clause": 4, "result": "PASS"}\n')
        counts, faults = read_evidence(str(ev), [1, 2, 3, 4])
        check("complete evidence is green", not faults, str(faults))

        # 8. incomplete evidence is a FAULT
        ev2 = _write(root, "ev2.jsonl", '{"clause": 1, "result": "PASS"}\n')
        counts, faults = read_evidence(str(ev2), [1, 2, 3, 4])
        check("missing clause is a fault", any("clause 2" in f for f in faults), str(faults))

        # 9. absent evidence is a FAULT (the wedge has not run), not a FATAL
        counts, faults = read_evidence(str(root / "absent.jsonl"), [1, 2, 3, 4])
        check("absent evidence is a fault", any("absent" in f for f in faults), str(faults))
        check("absent evidence is not fatal", len(faults) == 1, str(faults))

        # 10. a LATER row SUPERSEDES an earlier one: a stale PASS must not mask a fresh FAIL
        ev3 = _write(root, "ev3.jsonl", '{"clause": 4, "result": "PASS", "instrument": "a"}\n'
                                        '{"clause": 4, "result": "FAIL", "instrument": "b"}\n')
        counts, faults = read_evidence(str(ev3), [4])
        check("a later FAIL supersedes an earlier PASS", any("clause 4" in f for f in faults), str(faults))

        # 11. the same rule in the other direction: a re-run that PASSES clears a recorded FAIL
        ev4 = _write(root, "ev4.jsonl", '{"clause": 4, "result": "FAIL"}\n{"clause": 4, "result": "PASS"}\n')
        counts, faults = read_evidence(str(ev4), [4])
        check("a later PASS supersedes an earlier FAIL", not faults, str(faults))

        # 12. a config missing a required limb is FATAL
        p = root / "limb.yaml"
        p.write_text("code: {a.py: [x]}\nconfig_file: c.yaml\nconfig_keys: [k]\nevidence_clauses: [1]\n",
                     encoding="utf-8")
        try:
            load_config(p)
            check("missing evidence_file is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing evidence_file is Fatal", True)

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print("selftest ok (check_call_deadline): 12 controls held — present landmark green; missing landmark, "
          "missing/non-positive deadline and missing/absent clause each fault; a later row SUPERSEDES an earlier "
          "one in both directions; unreadable code, unreadable config and missing config limb each fatal")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
