#!/usr/bin/env python3
"""check_dependency_drift.py — read every external dependency's LIVE version and, on drift, print the re-derivation
checklist its consumers owe (BUG-1513; the systemic cure for the one-by-one upgrade fix).

THE PROBLEM. An external dependency (engine, harness) changes OUTSIDE the repo — the app updates itself and the repo is
never told, so every artifact DERIVED from it goes stale and nothing names that set. MEASURED 2026-11-15: oMLX 0.7.3
-> 0.8.0rc1 left six seats dead (BUG-1511) and Goose.app 1.59.0 sat beside a 1.57.0 PATH binary (BUG-1513) — each
found by accident. This reader makes "which dependents are stale" a lookup, not a recall.

THE SIX FACES (mirrors hardware_calibrate.py's tri-state, D-3036/BUG-1148):
    --record   snapshot each live version into governance/dependency_versions.jsonl (append-only) — REFUSED unless
               every declared consumer's `verify:` probe exits 0 (BUG-1708 Option C); `--attest WHY` records anyway
    --check    compare live vs last recorded; rc 0 equal, 1 DRIFT (checklist printed), 2 CANNOT MEASURE
    --selftest offline known-answer controls (a change fires, an equal is quiet, an unreadable is rc 2)
    --adopt <version> <build> [--apply]   pin the ruler from ONE reading of the installed bundle (T-454). It does NOT
               move the drift baseline: adopting is the act that CREATES the debt, `--record` is the act that pays it
    --plan   [--dependency <id>]          the declared steps, DONE/TODO/UNDERIVED + the command for each
    --apply  [--dependency <id>]          run the TODO steps in declared order, SKIPPING every DONE one
    --attest WHY                          record an EXCEPTION to the freshness gate: dated, carried in the receipt
                                          row, and printed by --check for as long as that row is the baseline

The last three exist because (T-454, owner-reported 2026-11-16) an answer described `--apply --dependency omlx` as if it
existed and argparse said `error: unrecognized arguments`: a verb that lives in prose and not in the parser costs a run
to discover, so each verb here is REAL or REFUSED BY NAME — no third state.

C12: every dependency, path, command and consumer lives in config/dependencies.yaml, never here. A version that cannot
be READ is CANNOT MEASURE (rc 2, loud), never guessed (D-3273).

Usage: python3 scripts/check_dependency_drift.py --record | --check | --selftest | --plan | --apply
       python3 scripts/check_dependency_drift.py --adopt <version> <build> [--apply]   # preview by default
"""


import argparse
import json
import plistlib
import re
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))
from lib import calib_reading as cr  # noqa: E402  (C21: the ONE reader of a receipt population)
from lib.calib_reading import _append_jsonl  # noqa: E402  (C6: the ONE sanctioned JSONL writer)

MANIFEST = ROOT / "config" / "dependencies.yaml"
RECEIPT = ROOT / "governance" / "dependency_versions.jsonl"
WRITER = "scripts/check_dependency_drift.py"

RC_OK, RC_DRIFT, RC_CANNOT = 0, 1, 2
#: The three legal step states, no fourth: a step this reader cannot DERIVE reads UNDERIVED with its reason, never
#: DONE by default — a silent green is the defect class this file exists to remove (BUG-457).
DONE, TODO, UNDERIVED = "DONE", "TODO", "UNDERIVED"
#: The tokens a config-declared command may use. `{python}` is the interpreter RUNNING this reader: MEASURED
#: 2026-11-16 a bare `python3` in this shell has no yaml, and --plan's output is what --apply executes.
TOKENS = ("python", "model", "tokens", "suite", "version", "build")


class StepCommandRefused(Exception):
    """A step's command cannot be built from config. Raised, never guessed (C12/C16)."""


class Refused(Exception):
    """A verb refused BY NAME before reading or writing — rc 2 in `main`, never rc 1: 1 means DRIFT (a
    measurement that disagrees) here, and a mistyped id is not a measurement (BUG-457)."""


def _manifest() -> dict[str, Any]:
    """Load the ONE home of the dependency set (C12). A missing/empty manifest is a fault, never a pass."""
    data = yaml.safe_load(MANIFEST.read_text(encoding="utf-8")) or {}
    deps = data.get("dependencies")
    if not isinstance(deps, list) or not deps:
        raise Refused(f"{MANIFEST.name} declares no dependencies (C16)")
    #: A VERSIONED DEPENDENCY WITH NO CONSUMERS SWITCHES ITS OWN GATE OFF (audit 2026-11-24): `freshness([])` has
    #: nothing to prove, so one typo (`consumer:` for `consumers:`) would record freely and silently. An empty list is
    #: far more likely a typo than a fact, and "nothing derives from this" is not a property an ENGINE has.
    for d in deps:
        if d.get("version") and not (d.get("consumers") or []):
            raise Refused(f"dependency {d.get('id')!r} declares a version but NO consumers — a dependency nothing "
                          f"derives from cannot be gated, and an empty list is more likely a typo than a fact (C16)")
    return data


def _resolve_pointer(pointer: str, *, base: Path) -> Any:
    """Walk a dotted `a.b.c` pointer into a YAML file, so a path is referenced once (C12). Raises if absent."""
    node: Any = yaml.safe_load(base.read_text(encoding="utf-8")) or {}
    for key in pointer.split("."):
        if not isinstance(node, dict) or key not in node:
            raise KeyError(f"pointer {pointer!r} does not resolve in {base}")
        node = node[key]
    return node


def read_version(dep: dict[str, Any]) -> str | None:
    """Read one dependency's LIVE version. Returns None when it cannot be read (CANNOT MEASURE, never a guess)."""
    spec = dep.get("version") or {}
    kind = spec.get("kind")
    try:
        if kind == "command":
            argv = spec.get("argv")
            if not isinstance(argv, list) or not argv:
                return None
            out = subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=30)
            if out.returncode != 0:
                return None
            text = (out.stdout or out.stderr or "").strip()
            return text.splitlines()[-1].strip() if text else None
        if kind == "plist":
            pref = spec.get("path_ref") or {}
            raw_path = _resolve_pointer(str(pref.get("pointer", "")), base=ROOT / str(pref.get("file", "")))
            kref = spec.get("key_ref")
            if kref:
                key = str(_resolve_pointer(str(kref.get("pointer", "")), base=ROOT / str(kref.get("file", ""))))
            else:
                key = str(spec.get("key", ""))
            with open(Path(str(raw_path)).expanduser(), "rb") as fh:
                value = plistlib.load(fh).get(key)
            return str(value) if value is not None else None
        return None
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException, subprocess.TimeoutExpired):
        return None


def load_baseline() -> dict[str, str]:
    """The LAST recorded version per dependency id (None-safe). An absent file is an EMPTY baseline."""
    out: dict[str, str] = {}
    if not RECEIPT.is_file():
        return out
    for line in RECEIPT.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("id") and row.get("version"):
            out[str(row["id"])] = str(row["version"])
    return out


def last_rows() -> dict[str, Any]:
    """The LAST recorded row per dependency id, WHOLE. `--check` needs the row and not only its version, because a
    baseline taken under `--attest` is an EXCEPTION — and an exception that reads exactly like a proven baseline is
    the silent mute this file exists to remove (a number cannot be un-mended; a NOTE can be read).

    THE FILTER IS `load_baseline`'s FILTER, deliberately and exactly (`id` AND `version`): MEASURED 2026-11-24, a later
    version-less row made the two readers pick DIFFERENT rows, so `--check` printed "ok: all dependenc(ies) match"
    over an ATTESTED baseline without its NOTE. Two readers of one append-only store must select the same row or the
    store has two baselines."""
    rows: dict[str, Any] = {}
    if not RECEIPT.is_file():
        return rows
    for line in RECEIPT.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict) and row.get("id") and row.get("version"):
            rows[str(row["id"])] = row
    return rows


def compare(recorded: dict[str, str], live: dict[str, str | None]) -> tuple[list[str], list[str]]:
    """PURE: (drifted_ids, cannot_measure_ids). Equal -> neither list; changed -> drifted; None/unrecorded -> cannot."""
    drift: list[str] = []
    cannot: list[str] = []
    for dep_id, version in live.items():
        if version is None:
            cannot.append(dep_id)
        elif dep_id not in recorded:
            cannot.append(dep_id)  # no baseline yet: a comparison against nothing is not a pass
        elif recorded[dep_id] != version:
            drift.append(dep_id)
    return drift, cannot


def ceiling_breach(dep: dict[str, Any], version: str | None) -> str | None:
    """PURE: why `version` sits ABOVE the dependency's declared `known_good_max`, or None.

    A ceiling that no reader enforces is the exact defect this file exists to remove — BUG-1708's own sentence, "a
    conjunct that is declared and not enforced is a claim". MEASURED 2026-11-24: `pi` declares `known_good_max: 0.79.9`
    with a comment calling 1.5.2 a BREAKING bump, and NO reader in this tree ever read the cell, so `--record` would
    have baselined a version the manifest forbids. PEP 440 when both sides parse; a REFUSAL naming both strings when
    they do not — a guessed comparison is worse than a stated one (D-3273)."""
    ceiling = str(dep.get("known_good_max") or "").strip()
    if not ceiling or version is None:
        return None
    try:
        import packaging.version as pv  # noqa: PLC0415  (optional dep: named if absent)
    except ImportError:
        return f"the declared ceiling {ceiling!r} cannot be checked: `packaging` is not importable"
    try:
        live_v, cap = pv.Version(str(version)), pv.Version(ceiling)
    except pv.InvalidVersion:
        return f"live {version!r} vs the declared ceiling {ceiling!r} are not both PEP 440 versions — not compared"
    if live_v > cap:
        return (f"live {version} is ABOVE the declared known_good_max {ceiling}, which this manifest calls a BREAKING "
                f"bump — recording it would baseline a version the tree forbids; the act that lifts a ceiling is a "
                f"migration, never a --record")
    return None


def _print_checklist(dep: dict[str, Any], recorded: str, live: str) -> None:
    print(f"  DRIFT {dep['id']}: recorded {recorded!r} -> live {live!r}")
    consumers = dep.get("consumers") or []
    if not consumers:
        print("        (no declared consumers — nothing to re-derive)")
    for c in consumers:
        print(f"        - {c.get('artifact')}  via {c.get('rail')}")
        print(f"          re-derive: {c.get('re_derive')}")


def record(dep_id: str | None = None, *, attest: str | None = None) -> int:
    """Snapshot each live version as the baseline — REFUSED unless every declared consumer's `verify:` probe exits 0
    (BUG-1708 Option C, owner word 2026-11-24).

    WHY THE REFUSAL EXISTS. `--record` moves the ruler the drift rail measures FROM, so it is the act that says "the
    dependents this change owes have been re-derived". MEASURED 2026-11-24: the pin had been moved to 0.8.1 while no
    reviewer passed under it, so re-recording then would have turned this rail green on an audit nobody performed —
    the one declaration an audit cannot undo (D-3547: `open` is a shrink-only ceiling axis, and a mended number is
    indistinguishable from a measured one). The same freshness idea, one layer apart, is FT-2 MOVE 3's budget.

    THE GATE IS PER-DEPENDENCY, AND ON THE PAYMENT ACT ONLY. Per-dependency because refusing omlx must not stop goose
    from paying a debt it can prove — a gate that blocks unrelated work is a gate operators route around. Payment-act
    only because `--adopt` CREATES the debt: requiring fresh dependents before the ruler may move would deadlock every
    upgrade. So `--attest WHY` is the ONE declared exception, dated and carried in the row."""
    manifest = _manifest()
    deps = [d for d in manifest["dependencies"] if dep_id is None or str(d.get("id")) == dep_id]
    if not deps:
        print(f"FAIL-CLOSED (dependency-drift): no dependency with id {dep_id!r} is declared in {MANIFEST} (C16)",
              file=sys.stderr)
        return RC_CANNOT
    rows: list[Ctx] = []
    refused: list[str] = []
    timeout_s = manifest.get("probe_timeout_s")  # declared, so a hung probe cannot stop the gate returning (LOW-2)
    for dep in deps:
        did = str(dep["id"])
        verdicts = freshness(list(dep.get("consumers") or []), timeout_s=timeout_s)
        at = datetime.now(UTC).isoformat(timespec="seconds")  # AFTER the probes: one honest stamp per dependency
        _print_freshness(dep, verdicts, at=at, installed=install_time(dep))
        may, blockers = gate(verdicts)
        version = read_version(dep)
        #: TWO MORE WAYS A BASELINE CAN BE A LIE, both found by the 2026-11-24 audit, both refused HERE rather than in
        #: a caller that would have to remember: a version that could not be READ (writing `version: null` and then
        #: printing "baseline written" was a success message over nothing — and it also fed the two-readers-one-row
        #: split), and a version ABOVE the manifest's own declared ceiling. The FIRST DRAFT OF THIS BLOCK read the
        #: version condition as a literal string, so `if why:` was always true and every dependency was refused as
        #: unreadable — caught by running the live path, which is why the block is now a list of named problems.
        problems: list[tuple[str, str]] = []
        if version is None:
            problems.append((f"{did}:version", "the live version cannot be READ, so there is no value to record"))
        if breach := ceiling_breach(dep, version):
            problems.append((f"{did}:known_good_max", breach))
        for artifact, why in problems:
            may = False
            blockers = [*blockers, {"artifact": artifact, "state": UNPROVEN, "rc": None, "detail": why}]
            print(f"  FAIL {did}: {why}")
        if not may and attest is None:
            refused.append(did)
            for b in blockers:  # the DETAIL is already printed above; this line names the blocker, not the essay
                print(f"  REFUSED {did}: {b['artifact']} is {b['state']}"
                      + (f" (rc {b['rc']})" if b.get("rc") is not None else "") + " — see the line above")
            continue
        if attest and may:
            print(f"  NOTE {did}: --attest was given but every consumer is PROVEN — no exception is stamped")
        rows.append(receipt_row(did, version, at, blockers, attest))
        print(f"  RECORDED {did}: {version}" + ("  [ATTESTED EXCEPTION]" if blockers and attest else ""))
    if rows:
        try:
            _append_jsonl(RECEIPT, rows)  # C6 via safe_write_jsonl: a receipt that is not durable did not happen
        except Exception as exc:  # noqa: BLE001  (the writer is STRICTER than the readers: a torn line exits 1 = DRIFT)
            print(f"FAIL-CLOSED (dependency-drift): the baseline was NOT written — {type(exc).__name__}: {exc}",
                  file=sys.stderr)
            return RC_CANNOT
        print(f"baseline written to {RECEIPT.relative_to(ROOT)} ({len(rows)} row(s))")
    if refused:
        print(f"\nREFUSED --record for {len(refused)} dependenc(ies): {', '.join(refused)}. Moving that baseline "
              f"would assert that the dependents above were re-derived under the live instrument, and the probe says "
              f"they were not (BUG-1708). Two honest routes: clear the blocker (the command is printed above), or "
              f"record the exception in ONE dated, auditable act — `--record --attest \"<what you did instead>\"` — "
              f"which `--check` will keep reporting for as long as that row is the baseline.")
        return RC_CANNOT
    return RC_OK


def _unproven_name(entry: Any) -> str:
    """The artifact named by one `attested.unproven` entry — the dict shape written since 2026-11-24 or the bare
    string older rows carry. One reader, both shapes, so a format change cannot hide an exception."""
    return str((entry or {}).get("artifact") if isinstance(entry, dict) else entry)


def check() -> int:
    manifest = _manifest()
    deps = {d["id"]: d for d in manifest["dependencies"]}
    recorded = load_baseline()
    live = {dep_id: read_version(dep) for dep_id, dep in deps.items()}
    drift, cannot = compare(recorded, live)
    for dep_id in cannot:
        why = "unreadable" if live[dep_id] is None else "no recorded baseline"
        print(f"  CANNOT MEASURE {dep_id}: {why}")
    for dep_id in drift:
        _print_checklist(deps[dep_id], recorded[dep_id], str(live[dep_id]))
    ceilings = {i: b for i, b in ((i, ceiling_breach(d, live[i])) for i, d in deps.items()) if b}
    for dep_id, why in ceilings.items():  # no baseline can be "equal" to a version its own manifest forbids
        print(f"  ABOVE CEILING {dep_id}: {why}")
    #: AN ATTESTED BASELINE IS NOT A PROVEN ONE, and `--check` is where that difference has to survive: the drift
    #: verdict is about versions (rc 0/1/2) and must not move for an exception, but the reader is told, every run,
    #: which baselines were written without the freshness probe passing.
    for dep_id, row in last_rows().items():
        att = row.get("attested")
        if isinstance(att, dict):
            print(f"  NOTE {dep_id}: the baseline at {row.get('at')} was taken under an ATTESTED exception — "
                  f"unproven: {', '.join(_unproven_name(u) for u in (att.get('unproven') or [])) or '(unrecorded)'}; "
                  f"why: {att.get('why')}")
    if drift or ceilings:
        print(f"\nFAIL: {len(drift)} dependenc(ies) drifted from their recorded version, {len(ceilings)} above its "
              f"declared ceiling — re-derive the "
              f"checked-list above BEFORE relying on any artifact cut from them. `--record` now refuses until every "
              f"declared consumer's `verify:` probe exits 0 (BUG-1708): clearing this line is an ACT, not a "
              f"re-baseline.")
        return RC_DRIFT
    if cannot:
        print(f"\nCANNOT MEASURE {len(cannot)} dependenc(ies) — loud, NOT a pass (BUG-457): take a baseline "
              f"with --record when the dependency is present.")
        return RC_CANNOT
    print(f"\nok: all {len(live)} dependenc(ies) match their recorded version.")
    return RC_OK




# ══ T-454: adopt / plan / apply — an upgrade as ONE RESUMABLE ACT ═════════════════════════════════════════
Ctx, Step = dict[str, Any], dict[str, Any]


# ══ BUG-1708 OPTION C (owner word 2026-11-24): THE FRESHNESS GATE ON `--record` ═══════════════════════════
#: The three states a consumer's freshness can be in, and there is no fourth — the same discipline as a plan step's
#: DONE/TODO/UNDERIVED: a consumer this reader cannot PROVE reads UNGATED *with its reason printed*, never PROVEN by
#: default (BUG-457: a silent green is the defect class this file exists to remove).
PROVEN, UNPROVEN, UNGATED = "PROVEN", "UNPROVEN", "UNGATED"


def install_time(dep: Step) -> str | None:
    """The nearest READABLE "when did this bundle last change": the mtime of the plist the version is read through.

    Named as a PROXY and not as an install timestamp — an in-place app update touches it, which is exactly the event
    that creates the debt, and no macOS API here reports a true install date to an unprivileged reader. A CLI harness
    declares no such file, so None is printed as "--", never guessed (D-3273)."""
    spec = dep.get("version") or {}
    if spec.get("kind") != "plist":
        return None
    try:
        pref = spec.get("path_ref") or {}
        pointer = str(_resolve_pointer(str(pref.get("pointer", "")), base=ROOT / str(pref.get("file", ""))))
        return datetime.fromtimestamp(Path(pointer).expanduser().stat().st_mtime, UTC).isoformat(timespec="seconds")
    except (OSError, ValueError, KeyError, yaml.YAMLError):
        return None


def consumer_probe(consumer: Step, *, run: bool = True, timeout_s: float | None = None) -> Ctx:
    """Run ONE consumer's declared `verify.argv`; return its verdict. A consumer declaring none is UNGATED BY NAME.

    WHY A LIVE PROBE AND NOT A STORED RECEIPT. A receipt dated yesterday proves what was true yesterday, while
    `--record` asserts "the baseline I am writing is honest NOW". Taking the reading at the moment of the claim is
    strictly stronger than comparing a stored timestamp to an install time, and it needs no second store (D-2642).
    The install time is still PRINTED beside it, because it is what makes the debt legible: "the bundle changed at T0,
    the probe was taken at T1".

    WHY IT ALSO RUNS THE COMMAND. A `re_derive:` cell is prose that no parser executes, so it rots invisibly —
    MEASURED 2026-11-24 (BUG-1726): this manifest told two consumers to run `check_agent_surface.py --check`, and
    argparse refuses that flag (`FATAL: unknown argument(s)`, rc 1). Nobody found it until the cell was executed."""
    artifact = str(consumer.get("artifact") or "(unnamed consumer)")
    spec = consumer.get("verify") or {}
    argv = spec.get("argv")
    if not isinstance(argv, list) or not argv:
        return {"artifact": artifact, "state": UNGATED, "argv": [], "rc": None,
                "detail": str(spec.get("unprovable") or
                              "no `verify:` block is declared in config/dependencies.yaml, so this consumer's "
                              "re-derivation is prose that no command backs")}
    try:
        built = [_substitute(part, {"python": sys.executable}, strict=True) for part in argv]
    except StepCommandRefused as exc:  # a declaration this reader cannot build is a hole, not a pass (C16)
        return {"artifact": artifact, "state": UNGATED, "argv": [str(a) for a in argv], "rc": None, "detail": str(exc)}
    if not run:
        return {"artifact": artifact, "state": UNPROVEN, "argv": built, "rc": None, "detail": "not run"}
    try:
        #: `cwd=ROOT` BECAUSE EVERY DECLARED COMMAND IS REPO-RELATIVE (audit 2026-11-24): measured from /tmp, the goose
        #: probe answered `python: can't open file 'scripts/check_agent_surface.py'` and the gate refused a dependency
        #: whose artifact was fine — a control that fails, and would pass, for a reason unrelated to the rule.
        done = subprocess.run(built, capture_output=True, text=True, cwd=ROOT, timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"artifact": artifact, "state": UNGATED, "argv": built, "rc": None,
                "detail": f"the probe did not finish inside {timeout_s}s — a gate that can hang is a gate that stops "
                          f"being run"}
    except OSError as exc:
        return {"artifact": artifact, "state": UNGATED, "argv": built, "rc": None, "detail": f"cannot run: {exc}"}
    if done.returncode == 0:
        return {"artifact": artifact, "state": PROVEN, "argv": built, "rc": 0,
                "detail": str(spec.get("proves") or "")}
    #: ON FAILURE THE `proves:` SENTENCE IS THE WRONG DIAGNOSIS — it states what rc 0 would have meant, so a reader was
    #: shown a SUCCESS claim beside a FAIL line and had to guess the cause (audit 2026-11-24). The command's own last
    #: words are the evidence; the promise is not.
    said = [ln.strip() for ln in (done.stderr or done.stdout or "").splitlines() if ln.strip()]
    return {"artifact": artifact, "state": UNPROVEN, "argv": built, "rc": done.returncode,
            "detail": (said[-1][:240] if said else "(the command printed nothing)")}


def freshness(consumers: list[Step], probes: list[Ctx] | None = None, *, run: bool = True,
              timeout_s: float | None = None) -> list[Ctx]:
    """PURE over its arguments (D-3527): a control supplies synthetic probes and gets a real verdict, and the live
    record path runs through this same function. One entry per declared consumer, IN DECLARED ORDER.

    `probes` given but MISSING an artifact is UNPROVEN, never PROVEN by absence: a control that forgets a consumer
    must fail loudly rather than certify it."""
    out: list[Ctx] = []
    for idx, c in enumerate(consumers):
        artifact = str(c.get("artifact") or "(unnamed consumer)")
        if probes is None:
            out.append(consumer_probe(c, run=run, timeout_s=timeout_s))
            continue
        #: THE DECLARATION DECIDES UNGATED, THE READING DECIDES PROVEN/UNPROVEN. Asking the declaration WITHOUT running
        #: it keeps one consumer in ONE state however it is fed — a consumer that reads G on the live path and U under a
        #: control would make the control's answer about the harness instead of about the rule.
        declared = consumer_probe(c, run=False)
        if declared["state"] == UNGATED:
            out.append(declared)
            continue
        #: PROBES ARE KEYED BY POSITION, NOT BY ARTIFACT NAME (audit 2026-11-24): two consumers naming the same artifact
        #: shared one verdict, so a control could certify the second by the first's reading — the exact "a control must
        #: not pass for the wrong reason" failure. A short list is UNPROVEN for the rest, never PROVEN by absence.
        got = probes[idx] if idx < len(probes) else None
        out.append(dict(got) if got else {"artifact": artifact, "state": UNPROVEN, "argv": [], "rc": None,
                                         "detail": "no probe was supplied for this consumer"})
    return out


def gate(verdicts: list[Ctx]) -> tuple[bool, list[Ctx]]:
    """PURE: (may_record, blockers). A dependency declaring NO consumers has nothing to re-derive and passes — that is
    the one case where silence is the correct answer, and `_print_freshness` says so out loud rather than leaving it
    as an empty list that reads like an oversight."""
    blockers = [v for v in verdicts if v.get("state") != PROVEN]
    return (not blockers), blockers


def receipt_row(dep_id: str, version: str | None, at: str, blockers: list[Ctx], attest: str | None) -> Ctx:
    """PURE: the only receipt row this gate permits. An attestation is stamped ONLY when a blocker exists —
    `--attest` on an already-green gate must not manufacture an exception, or one act would claim two different
    things and the count of attested baselines would overstate the debt."""
    row: Ctx = {"id": dep_id, "version": version, "at": at, "by": WRITER}
    if blockers and attest:
        #: THE STATE AND THE RC TRAVEL WITH THE ARTIFACT (audit 2026-11-24): a name alone cannot distinguish "attested
        #: over an rc-2 measurement" from "attested over a declaration that no command backs" a month later, and those
        #: are different debts. Old rows carry bare strings; `check()` reads both shapes.
        row["attested"] = {"by": "owner word via --attest", "why": attest,
                           "unproven": [{"artifact": str(b.get("artifact")), "state": str(b.get("state")),
                                         "rc": b.get("rc")} for b in blockers]}
    return row


def _print_freshness(dep: Step, verdicts: list[Ctx], *, at: str, installed: str | None) -> None:
    """One line per consumer: the artifact, its rail's exit, and what that reading was taken against. Even a PROVEN
    consumer prints — a gate you cannot see the readings of is indistinguishable from one that always passes."""
    consumers = list(dep.get("consumers") or [])
    if not consumers:
        print(f"  freshness {dep['id']}: no declared consumers — nothing re-derives from it, nothing to prove")
        return
    print(f"  freshness {dep['id']}: bundle last changed {installed or '-- (not a readable bundle)'}, "
          f"probe taken {at}")
    for v in verdicts:
        cmd = " ".join(str(a) for a in (v.get("argv") or [])) or "<no command declared>"
        mark = "ok  " if v.get("state") == PROVEN else "FAIL"
        print(f"    {mark} {v['artifact']:<34} {v['state']:<8} {cmd}"
              + (f"  -> rc {v['rc']}" if v.get("rc") is not None else ""))
        if v.get("detail"):
            print(f"         {v['detail']}")


def _profile_file(dep: Step, step: Step) -> Path:
    """The document the steps rewrite: the adopt step's `write.file`, else the version pointer (a path spelled once)."""
    p = (((step or {}).get("write") or {}).get("file")
         or ((dep.get("version") or {}).get("path_ref") or {}).get("file"))
    if not p:
        raise Refused(f"dependency {dep.get('id')!r} names no document for its steps")
    return ROOT / str(p)


def read_live_pair(step: Step) -> tuple[str | None, str | None]:
    """The installed (version, build) in ONE plist read — they cannot come apart; unreadable -> (None, None)."""
    ref = step.get("live_pair") or {}
    try:
        base = ROOT / str(ref.get("file", ""))
        keys = [str(_resolve_pointer(str(ref.get(f"{k}_key_pointer", "")), base=base)) for k in ("version", "build")]
        with open(Path(str(_resolve_pointer(str(ref.get("path_pointer", "")), base=base))).expanduser(), "rb") as fh:
            info = plistlib.load(fh)
        v, b = (info.get(k) for k in keys)
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException, yaml.YAMLError):
        return None, None
    return (str(v) if v is not None else None), (str(b) if b is not None else None)


def adopt_refusal(tv: str | None, tb: str | None, live: tuple[str | None, str | None]) -> str | None:
    """PURE: why this typed pair may not be adopted, or None. The half-adoption (BUG-1530): a gate row keys on the
    version STRING alone, so a one-field edit leaves a ruler that only LOOKS consistent — both pairs are printed."""
    lv, lb, tv, tb = *live, str(tv or "").strip(), str(tb or "").strip()
    if lv is None or lb is None:
        return ("the installed bundle cannot be READ through the plist pointers the adopt step declares (live_pair) — "
                "an adoption is a claim about an INSTALLED instrument, so both values must be read")
    if not tv or not tb:
        return f"a typed value is EMPTY (version={tv!r} build={tb!r}) — two fields that must agree need two names"
    if (tv, tb) != (lv, lb):
        return f"the typed pair {tv!r} / {tb!r} is NOT the installed pair {lv!r} / {lb!r} (BUG-1530)"
    return None


def _yaml_scalar(value: str, previous: str) -> str:
    """Render a cell so YAML reads back THE SAME STRING: bared, `build: '3731'` becomes int 3731 (MEASURED 2026-11-16:
    an `isdigit()` draft let `2.0` through as a float and the post-write check refused the file)."""
    q = previous[0] if previous[:1] in ("'", '"') else ""
    if q or (value and yaml.safe_load("k: " + value) == {"k": value}):
        return q + value.replace(q, q * 2) + q
    return "'" + value.replace("'", "''") + "'"


def _rewrite_adopted(text: str, *, cells: list[str], values: dict[str, str]) -> tuple[str, list[str]]:
    """Rewrite the VALUE SPANS of `cells` in `qualification.adopted` as TEXT: a re-render would delete ~200 lines of
    rationale and bare `build: '3731'` to int 3731 (D-3280)."""
    lines = text.splitlines(keepends=True)
    depth = lambda ln: len(ln) - len(ln.lstrip())  # noqa: E731  (a cell's nesting, read not guessed)
    qual = next((i for i, ln in enumerate(lines) if ln.strip() == "qualification:"), 0)
    at = next((i for i in range(qual + 1, len(lines))
               if lines[i].strip() == "adopted:" and depth(lines[i]) > depth(lines[qual])), None)
    if at is None:
        raise ValueError("no `qualification.adopted:` block to adopt into")
    end = next((i for i in range(at + 1, len(lines)) if lines[i].strip() and depth(lines[i]) <= depth(lines[at])),
               len(lines))
    for key in cells:
        hit = [i for i in range(at + 1, end) if re.match(r"^\s*" + key + r":", lines[i])]
        if len(hit) != 1:
            raise ValueError(f"expected exactly ONE `{key}:` line in qualification.adopted, found {len(hit)}")
        old = lines[hit[0]]
        m = re.match(r"^(\s*" + key + r":\s*)(.*?)(\s*(?:#.*)?)$", old.rstrip("\n"))
        lines[hit[0]] = (m.group(1) + _yaml_scalar(values[key], m.group(2)) + m.group(3)
                         + ("\n" if old.endswith("\n") else ""))
    return "".join(lines), list(cells)


def _substitute(raw: Any, values: Ctx, *, strict: bool) -> str:
    """Fill one argv element's `{token}`s; `strict` raises on a missing value (C16), a display fill leaves `<token>`."""

    def repl(m: re.Match[str]) -> str:
        if m.group(1) in values and values[m.group(1)] not in (None, ""):
            return str(values[m.group(1)])
        if strict:
            raise StepCommandRefused(f"token {{{m.group(1)}}} has no value — the command cannot be built from config")
        return "<" + m.group(1) + ">"

    return re.sub(r"\{(" + "|".join(TOKENS) + r")\}", repl, str(raw))


def plan_ctx(profile: Ctx, *, live: tuple[str | None, str | None], rows: list[Ctx] | None, gate_rows: Ctx | None,
             face_version: str | None, claim_rc: int | None, profile_label: str = "the declared profile") -> Ctx:
    """PURE in its arguments (D-3527): a control supplies synthetic declarations and gets a real answer, and the live
    plan runs through this same function. Per candidate it counts rows surviving `population()`."""
    ad = (profile.get("qualification") or {}).get("adopted") or {}
    req = {str(s["require_gate"]): [] for s in (profile.get("roles") or {}).values() if (s or {}).get("require_gate")}
    cands: Ctx = {}
    for c in profile.get("candidates") or []:
        m = str(c.get("model") or "")
        kept = cr.population(profile, [r for r in (rows or []) if str(r.get("model") or "") == m],
                             cr.rank_prompt_tokens(c))[0]
        last = max(kept, key=lambda r: str(r.get("measured_at") or r.get("ts") or ""), default={})
        #: THE SIZE A RE-RECORD MUST USE, AND WHY IT CANNOT COME FROM A RECEIPT ALONE (audit 2026-11-24, HIGH). Every
        #: receipt is filtered to the LIVE engine (D-3179), so the population a re-record exists to rebuild is EMPTY by
        #: construction right after an engine change: `--apply` stopped at step 2 with "token {tokens} has no value" on
        #: every candidate, i.e. the runbook could not run in the one situation it exists for. The declared sizes are
        #: the honest fallback — the candidate's own `rank_at`, else the profile's `record.prompt_tokens` (2048, already
        #: declared at config/hardware_profile.yaml#record). Neither is invented; the `<rank_at>` placeholder survives
        #: for a declaration that carries neither, and the note beside it says where to add one.
        declared = c.get("rank_at") or (profile.get("record") or {}).get("prompt_tokens")
        cands[m] = {"count": len(kept), "tokens": last.get("prompt_tokens") or declared}
        for role in c.get("roles") or []:  # which models a gated role's bench must be re-drawn for
            if role in req and m not in req[role]:
                req[role].append(m)
    #: `doc` is carried whole and LABELLED BY THE CALLER: a remedy must say where to edit, and no path is named here.
    return {"live": {"version": live[0], "build": live[1]}, "cands": cands, "doc": profile, "req": req,
            "adopted": {"version": str(ad.get("version") or "").strip(), "build": str(ad.get("build") or "").strip()},
            "gate_rows": dict(gate_rows or {}), "face": face_version, "claim_rc": claim_rc, "label": profile_label}


def _r(state: str, evidence: str, subs: list[Ctx] | None = None, notes: list[str] | None = None) -> Ctx:
    return {"state": state, "evidence": evidence, "subs": list(subs or []), "notes": list(notes or [])}


# ── the five DERIVATIONS: each returns {state, evidence, subs, notes} ────────────────────────────────────
def check_adopted(ctx: Ctx) -> Ctx:
    """DONE iff the adopted version AND build both equal the LIVE pair (BUG-1530)."""
    lv, lb, ad = ctx["live"]["version"], ctx["live"]["build"], ctx["adopted"]
    if lv is None or lb is None:
        return _r(UNDERIVED, "the installed bundle cannot be read through the declared plist pointers")
    if (ad["version"], ad["build"]) == (lv, lb):
        return _r(DONE, f"adopted {ad['version']}/b{ad['build']} == live {lv}/b{lb}")
    return _r(TODO, f"adopted {ad['version'] or 'NOT DECLARED'}/b{ad['build'] or '-'} != live {lv}/b{lb}",
              [{"version": lv, "build": lb}])


def check_readings(ctx: Ctx) -> Ctx:
    """DONE iff EVERY candidate has >= min_readings_per_candidate rows surviving `population()`: `--record` APPENDS, so
    receipts of the wrong fixture are ONE reading and raw-line counts read DONE on a hopeless population (D-3273)."""
    floor, cands = int(ctx["doc"].get("min_readings_per_candidate") or 0), ctx["cands"]
    if floor <= 0 or not cands:
        return _r(UNDERIVED, "config declares no candidates, or no min_readings_per_candidate to be at a floor")
    short = {m: i for m, i in cands.items() if i["count"] < floor}
    if not short:
        return _r(DONE, f"{len(cands)}/{len(cands)} candidate(s) >= {floor} surviving reading(s)")
    return _r(TODO, ", ".join(f"{m} {i['count']}/{floor}" for m, i in short.items()),
              [{"model": m, "tokens": i["tokens"]} for m, i in short.items()],
              [f"{m}: no surviving receipt AND no declared size, so its prompt size is UNDERIVED — declare it at "
               f"{ctx['label']}"
               f"#record.prompt_tokens (or its rank_at); do not invent one, a wrong size re-populates a DIFFERENT "
               f"population (D-3273)." for m, i in short.items() if i["tokens"] is None])


def _why_no_pass(gate: str, eng: dict[str, str], ad: str) -> str:
    """PURE: why `gate` has no seat-funding row under `ad`, with EVERY case NAMED rather than a total (D-3526)."""
    under = sorted(m for m, e in eng.items() if e == ad)
    if under:
        return (f"{len(under)} row(s) carry that ruler and NONE passed ({', '.join(under)}) — a re-bench that FAILED "
                f"funds no seat, so it is not evidence the gate was re-drawn")
    if bare := sorted(m for m, e in eng.items() if not e):
        return f"{len(bare)} row(s) carry NO engine ({', '.join(bare)}) — under NO ruler (BUG-1520)"
    if other := sorted({e for e in eng.values() if e}):
        return f"{len(eng)} row(s) measured under ANOTHER ruler ({', '.join(other)}) — not {ad}"
    return "no receipt at all"


def check_gates(ctx: Ctx) -> Ctx:
    """DONE iff every role-REQUIRED gate has a row that PASSED under the ADOPTED ruler.

    THREE TRAPS, each NAMED rather than counted (D-3526): a row with no `engine` field is under NO ruler and may
    never qualify a seat (BUG-1520); a row under ANOTHER ruler measured a different instrument; and a row under the
    ADOPTED ruler whose `pass` is not True FUNDS NO SEAT. That third one is the reason this function has a docstring
    at all: MEASURED 2026-11-16, the first draft of this check counted such a row as DONE, so a re-bench that FAILED
    (plan_quality / gpt-oss-20b-MXFP4-Q8, acc 0.7083 then 0.625 under 0.8.0rc1) read as "the gate is re-drawn" — the
    one fact a post-upgrade plan must never be able to report, because it is exactly the fact a broken upgrade
    produces. A count of rows is not a count of gates."""
    ad, parts, miss, subs = ctx["adopted"]["version"], [], [], []
    if not ad:
        return _r(UNDERIVED, "no adopted version is declared, so no row can be counted as under it")
    for gate, models in ctx["req"].items():
        rows = ctx["gate_rows"].get(gate) or {}
        eng = {m: str((r or {}).get("engine") or "").strip() for m, r in rows.items()}
        passed = sorted(m for m, r in rows.items() if eng[m] == ad and (r or {}).get("pass") is True)
        if passed:
            parts.append(f"{gate} {len(passed)} row(s) PASS under {ad} ({', '.join(passed)})")
            continue
        miss.append(gate)
        parts.append(f"{gate} 0 PASS under {ad}: " + _why_no_pass(gate, eng, ad))
        suite = str(((ctx["doc"].get("gates") or {}).get(gate) or {}).get("suite") or "")
        if not suite:
            return _r(UNDERIVED, "; ".join(parts) + f"; no {ctx['label']}#gates.{gate}.suite to run")
        subs += [{"suite": suite, "model": m} for m in models]
    return _r(DONE if not miss else TODO, "; ".join(parts), subs)


def check_face(ctx: Ctx) -> Ctx:
    """DONE iff the generated seat face speaks under the adopted ruler (a stale face reads as a live claim)."""
    f, ad = ctx["face"], ctx["adopted"]["version"]
    if f is None or not ad:
        return _r(UNDERIVED, "the face cannot be read (profile `out`) or no adopted version is declared")
    return _r(DONE if f == ad else TODO, f"face {f} {'==' if f == ad else '!='} adopted {ad}")


def check_claim(ctx: Ctx) -> Ctx:
    """DONE iff the claim rail exits 0: deriving it here would be a SECOND implementation of a rail that owns it (C21)."""
    rc = ctx["claim_rc"]
    return (_r(UNDERIVED, "the claim rail did not run, so its verdict is unknown") if rc is None else
            _r(DONE if rc == 0 else TODO, f"check_seat_claim.py --check rc {rc}"))


#: The declared `check:` words this reader implements. A step naming any other is UNDERIVED BY NAME — never DONE and
#: never dropped: a plan that omits a step it cannot read is a plan with a hole.
CHECKS = {"adopted_matches_live": check_adopted, "candidate_reading_counts": check_readings,
          "gate_ruler_rows": check_gates, "face_engine_version": check_face, "seat_claim_rc": check_claim}


def build_plan(steps: list[Step], ctx: Ctx) -> list[Ctx]:
    """PURE: one entry per declared step IN DECLARED ORDER — a plan whose order were incidental is not a runbook."""
    out = []
    for s in steps:
        sid, word = str(s.get("id") or "").strip(), str(s.get("check") or "").strip()
        out.append({"id": sid or "(no id)", "step": s, **(CHECKS[word](ctx) if word in CHECKS else _r(
            UNDERIVED, "the step declares no id" if not sid else
            f"check {word!r} is not a derivation this reader implements ({', '.join(sorted(CHECKS))})"))})
    return out


def _commands(step: Step, subs: list[Ctx], ctx: Ctx, *, strict: bool) -> list[list[str]]:
    """The argv list(s) that clear ONE step's TODO from config; raises if it cannot be built (C16). A TEMPLATE step runs
    ONCE PER ITEM: `--record` appends per model, and a candidate at the floor must be SKIPPED."""
    base = {"python": sys.executable, "version": ctx["live"]["version"], "build": ctx["live"]["build"]}
    if step.get("text"):
        return [[_substitute(step["text"], base, strict=strict)]]
    argv = step.get("argv") or (step.get("template") or {}).get("argv")
    if not isinstance(argv, list) or not argv:
        raise StepCommandRefused(f"step {step.get('id')!r} declares no command — a step with no argv is prose, and "
                                 f"prose is what --apply cannot run")
    return [[_substitute(p, {**base, **one}, strict=strict) for p in argv] for one in (subs or [{}])]


def _walk(dep: Step, ctx: Ctx, *, run: bool) -> int:
    """The plan, and (with `run`) its applier: ONE walk, so `--plan` prints the command `--apply` runs.

    NEVER RUNS A STEP ALREADY DONE — that is what resumable means here: `--record` APPENDS, so re-running a satisfied
    readings step pollutes the population with a duplicate (moving the median it exists to produce) and burns engine
    minutes. The first non-zero exit STOPS (a later step measured on a failed one is a fabricated receipt, D-3273), and
    `adopt` is never run: it needs a version and a build the operator NAMES."""
    built = build_plan(list(dep["steps"]), ctx)
    todo = [i for i in built if i["state"] != DONE]
    print(f"T-454 {'apply' if run else 'plan'} for {dep['id']} — {len(built)} declared step(s) in declared order, "
          f"{len(built) - len(todo)} DONE / {len(todo)} TODO:")
    ran = 0
    for item in built:
        try:
            shown = [" ".join(a) for a in _commands(item["step"], item["subs"], ctx, strict=False)]
        except StepCommandRefused as exc:
            shown, item["state"] = ["REFUSED: " + str(exc)], UNDERIVED
        owed = item["step"].get("owner_owed")
        print(f"{item['state']:<9} {item['id']:<9} {item['evidence']}  -> {shown[0]}"
              f"{'  [OWNER-OWED: --apply never runs it]' if owed else ''}")
        for line in [*shown[1:], *(f"!! {n}" for n in item["notes"])]:
            print(f"{'':21}{line}")
        if not run or item["state"] == DONE:
            continue
        if item["state"] == UNDERIVED:
            print(f"  REFUSED {item['id']}: {item['evidence']}")
            return RC_CANNOT
        try:
            argvs = _commands(item["step"], item["subs"], ctx, strict=True)
        except StepCommandRefused as exc:
            print(f"  REFUSED {item['id']}: {exc}")
            return RC_CANNOT
        if owed:
            print(f"  OWNER-OWED {item['id']}: adopt needs a version and a build the OPERATOR names. Run: {shown[0]}")
            continue
        for argv in argvs:
            print(f"  RUN  {' '.join(argv)}")
            code = subprocess.run(argv, cwd=ROOT).returncode
            if code != 0:
                print(f"  STOPPED at {item['id']}: `{' '.join(argv)}` exited {code}; nothing after it runs — a later "
                      f"step measured on a failed one is a fabricated receipt (D-3273).")
                #: A STEP THAT EXITED 1 IS NOT A DRIFTED MEASUREMENT (audit 2026-11-24): rc 1 here means "the plan did
                #: not complete", and only a comparison of two readings may claim drift.
                return RC_CANNOT
            ran += 1
    if run:
        print(f"  ran {ran} command(s) over {len(todo)} TODO step(s); re-run --plan." if todo else
              "  nothing to run: every declared step reads DONE — no receipt was appended, nothing was written.")
    else:
        print(f"\nT-454 plan: {len(built) - len(todo)} DONE / {len(todo)} TODO" if todo else
              f"\nT-454 plan: {len(built)} DONE / 0 TODO — every declared step reads DONE; there is nothing to "
              f"re-derive on this host.")
    return RC_OK


def _live_ctx(dep: Step, step: Step, profile: Ctx) -> Ctx:
    """Read this host's declarations ONCE, then hand them to the pure context builder."""
    if str(ROOT / "scripts") not in sys.path:  # so `detect` resolves when this module is IMPORTED, not only run
        sys.path.insert(0, str(ROOT / "scripts"))
    from hardware_calibrate import detect  # noqa: PLC0415  (C21: the ONE reader of the host's fingerprint)

    rows = cr.receipts(profile, detect(profile))  # already filtered to THIS chip AND THIS engine version
    face = None
    try:
        doc = yaml.safe_load((ROOT / str(profile["out"])).read_text(encoding="utf-8")) or {}
        #: the face stamps the ruler under `hardware.engine_version` (MEASURED shape of --write); the top-level form is
        #: accepted too, so a re-shape does not read as UNREADABLE — which looks exactly like a stale face.
        face = str(doc.get("engine_version") or (doc.get("hardware") or {}).get("engine_version") or "") or None
    except (OSError, KeyError, yaml.YAMLError, AttributeError):  # reported unreadable, never a silent "stale"
        face = None
    #: THE CLAIM RAIL IS ASKED, NOT RE-IMPLEMENTED (C21), through the argv its own step declares, so --plan and --apply
    #: cannot disagree about what "the claim holds" means.
    claim = next((s for s in dep.get("steps") or [] if s.get("check") == "seat_claim_rc"), {})
    argv = [_substitute(p, {"python": sys.executable}, strict=False) for p in (claim.get("argv") or [])]
    return plan_ctx(profile, live=read_live_pair(step), rows=rows, gate_rows=cr.gates(profile), face_version=face,
                    claim_rc=(subprocess.run(argv, capture_output=True, text=True, cwd=ROOT).returncode
                              if argv else None),
                    profile_label=str(_profile_file(dep, step).relative_to(ROOT)))


def _pick(manifest: Ctx, dep_id: str | None) -> tuple[Step, Step, Ctx]:
    """(dependency, adopt step, profile) or REFUSE BY NAME: a dependency with no runbook is not an EMPTY plan — it is
    not a plan, and "0 steps, all done" for it would be the vacuous pass (D-2644)."""
    deps = [d for d in manifest["dependencies"] if isinstance(d.get("steps"), list) and d.get("steps")]
    if dep_id is not None:
        known = [str(d["id"]) for d in manifest["dependencies"]]
        if dep_id not in known:
            raise Refused(f"unknown --dependency {dep_id!r}; declared ids: {', '.join(known)}")
        deps = [d for d in deps if str(d.get("id")) == dep_id]
        if not deps:
            raise Refused(f"dependency {dep_id!r} declares no `steps:` block (or an empty one) — an empty plan is not "
                          f"a plan")
    elif len(deps) != 1:
        raise Refused("no dependency declares a `steps:` block" if not deps else
                      f"{len(deps)} dependencies declare steps ({', '.join(str(d['id']) for d in deps)}); name one with "
                      f"--dependency")
    step = next((s for s in deps[0]["steps"] if s.get("check") == "adopted_matches_live"), None)
    if step is None:
        raise Refused(f"dependency {deps[0].get('id')!r} declares no adopted_matches_live step, so the installed pair "
                      f"cannot be read and no adoption cell can be named")
    return deps[0], step, (yaml.safe_load(_profile_file(deps[0], step).read_text(encoding="utf-8")) or {})


def plan(dep_id: str | None) -> int:
    """`--plan`: the declared steps and the exact command that clears each. 0 model calls, 0 writes."""
    dep, step, profile = _pick(_manifest(), dep_id)
    return _walk(dep, _live_ctx(dep, step, profile), run=False)


def apply_plan(dep_id: str | None) -> int:
    """`--apply`: run the TODO steps in declared order, SKIPPING every step already DONE (see `_walk`)."""
    dep, step, profile = _pick(_manifest(), dep_id)
    return _walk(dep, _live_ctx(dep, step, profile), run=True)


def adopt(typed_version: str | None, typed_build: str | None, *, apply: bool, dep_id: str | None) -> int:
    """`--adopt <version> <build> [--apply]`: THE HALF THAT MAKES "TWO FIELDS THAT MUST AGREE" IMPOSSIBLE TO DISAGREE.

    A gate row keys on the version string alone, so a build the declaration does not carry is invisible (BUG-1530): edit
    one cell by hand and the declaration looks consistent while the object is not. So the cells are written from ONE
    reading of the installed bundle, in one write, and the drift baseline is deliberately LEFT STANDING (BUG-1708
    Option C): the ruler moved, so every dependent is owed a re-derivation, and `--record` is the act that pays it —
    only once each consumer's `verify:` probe exits 0. PREVIEW IS THE DEFAULT."""
    dep, step, _p = _pick(_manifest(), dep_id)
    live = read_live_pair(step)
    cells = [str(c) for c in ((step.get("write") or {}).get("cells") or [])]
    refusal = adopt_refusal(typed_version, typed_build, live) or (
        None if cells else "the adopt step declares no write.cells — the cells it may touch are config (C12)")
    if refusal is not None:
        print(f"REFUSED --adopt: {refusal}", file=sys.stderr)
        return RC_CANNOT
    path = _profile_file(dep, step)
    text = path.read_text(encoding="utf-8")
    values = {"version": live[0], "build": live[1], "adopted_on": date.today().isoformat()}
    try:
        new_text, changed = _rewrite_adopted(text, cells=cells, values=values)
    except ValueError as exc:
        print(f"REFUSED --adopt: {exc} — refusing a rewrite it cannot prove surgical (C16)", file=sys.stderr)
        return RC_CANNOT
    old = ((yaml.safe_load(text) or {}).get("qualification") or {}).get("adopted") or {}
    print(f"  bundle   {live[0]} / build {live[1]} (read through {path.relative_to(ROOT)}#detect.paths)")
    for key in changed:
        print(f"  {key:<10} {old.get(key)!r} -> {values[key]!r}")
    if not apply:
        print(f"\nPREVIEW — nothing written. Re-run with --apply to write these {len(changed)} cell(s) in "
              f"{path.relative_to(ROOT)}. The drift baseline is NOT moved by this act: adopting the ruler CREATES the "
              f"debt, so `--record` pays it once every declared consumer's probe exits 0.")
        return RC_OK
    from lib import write_guard  # noqa: PLC0415  (D-401/I1: the ONE whole-document writer)
    try:
        #: SURGICAL TEXT, not a YAML re-render (D-3280): comments and the rationale survive and `build: '3731'` stays a
        #: string; write_document then proves the bytes on disk are the bytes given.
        write_guard.write_document(path, new_text, writer=WRITER, owned_keys={write_guard.OWNED_ANY})
    except write_guard.WriteRefused as exc:
        print(f"REFUSED --adopt: the write guard refused the document write: {exc}", file=sys.stderr)
        return RC_CANNOT
    new = ((yaml.safe_load(new_text) or {}).get("qualification") or {}).get("adopted") or {}
    if (new.get("version"), new.get("build")) != (live[0], live[1]):
        print(f"FAIL-CLOSED (dependency-drift): the document reads version={new.get('version')!r} "
              f"build={new.get('build')!r}, not the read pair — an adoption that did not land is not an adoption (C16)",
              file=sys.stderr)
        return RC_CANNOT
    print(f"  written  {path.relative_to(ROOT)} ({len(changed)} cell(s); every other byte preserved)")
    #: BUG-1708 OPTION C (2026-11-24) — THE BASELINE IS DELIBERATELY NOT MOVED HERE, and this line is the fix.
    #: It used to `return record(...)` under the reasoning "one act: the baseline moves WITH the adoption". That
    #: reasoning is what made the drift rail GREEN at the exact instant the ruler moved and nobody had measured under
    #: it — MEASURED: the pin sat at 0.8.1 for a day while `--check` would have had nothing to report. Adopting is the
    #: act that CREATES the debt; paying it is `--record`, which now runs the consumers' probes first. Keeping them in
    #: one act would either deadlock every upgrade (fresh dependents required before the ruler may move) or mute the
    #: rail (a ruler move that also moves the baseline). Neither is acceptable, so they are two verbs with two jobs.
    print(f"  baseline NOT moved: this act CREATES the drift debt. Clear it with "
          f"`python3 scripts/check_dependency_drift.py --record --dependency {dep['id']}` once every declared "
          f"consumer's `verify:` probe exits 0 (`--plan --dependency {dep['id']}` prints the declared order).")
    return RC_OK


def _selftest_freshness() -> list[tuple[str, Any, Any]]:
    """The BUG-1708 Option C controls, BOTH directions, all synthetic (D-3527): no control asserts anything about this
    host's engine, its seat or its receipts. `states()` renders a verdict list as one letter per consumer, so a control
    cannot pass by moving the defect to another consumer (the same reason `_selftest_plan` uses `st()`)."""
    cons: list[Step] = [{"artifact": "a.yaml", "verify": {"argv": ["{python}", "-c", "pass"]}},
                        {"artifact": "b.jsonl", "verify": {"unprovable": "no rail reads it"}},
                        {"artifact": "c.md"}]
    green: list[Step] = [{"artifact": n, "verify": {"argv": ["{python}", "-c", "pass"]}} for n in ("a.yaml", "b.jsonl")]

    def states(verdicts: list[Ctx]) -> str:
        """One letter per consumer, MAPPED EXPLICITLY: PROVEN/UNPROVEN/UNGATED share no first letter — they do share
        `U`, which is why an initialism would have read an UNGATED consumer as an UNPROVEN one (caught by these
        controls on the first run, which is what controls are for)."""
        return "".join({PROVEN: "P", UNPROVEN: "X", UNGATED: "G"}[str(v["state"])] for v in verdicts)

    def may(verdicts: list[Ctx]) -> bool:
        return gate(verdicts)[0]

    proven: Ctx = {"artifact": "a.yaml", "state": PROVEN, "argv": ["x"], "rc": 0, "detail": ""}
    cannot: Ctx = {"artifact": "a.yaml", "state": UNPROVEN, "argv": ["x"], "rc": 2, "detail": ""}
    both = [proven, proven]
    return [
        ("freshness: PROVEN / UNGATED / UNDECLARED -> PGG, and the gate BLOCKS the record",
         (states(freshness(cons, probes=[proven])), may(freshness(cons, probes=[proven]))),
         ("PGG", False)),
        ("freshness: every consumer proven -> the gate PERMITS the record",
         (states(freshness(green, probes=both)), may(freshness(green, probes=both))), ("PP", True)),
        ("freshness: a dependency with NO consumers has nothing to prove, and is permitted",
         (freshness([]), may(freshness([]))), ([], True)),
        ("freshness: rc 2 (cannot measure) is UNPROVEN, never a pass (BUG-457)",
         (states(freshness(cons, probes=[cannot])), may(freshness(cons, probes=[cannot]))),
         ("XGG", False)),
        ("freshness: a SHORT probe list leaves the rest UNPROVEN, never proven by absence",
         (states(freshness(cons, probes=[])), may(freshness(cons, probes=[]))), ("XGG", False)),
        ("freshness: an empty verify.argv is UNGATED, not an empty command that passes",
         consumer_probe({"artifact": "z", "verify": {"argv": []}}, run=False)["state"], UNGATED),
        ("freshness: an UNDECLARED verify names the config key (an actionable refusal, not 'a consumer failed')",
         "no `verify:` block" in consumer_probe({"artifact": "c.md"}, run=False)["detail"], True),
        ("freshness: an unprovable consumer carries its DECLARED reason verbatim, never a generic one",
         consumer_probe({"artifact": "b", "verify": {"unprovable": "no rail reads it"}}, run=False)["detail"],
         "no rail reads it"),
        ("freshness: the probe really EXECUTES and reads the rc (0 -> PROVEN, 1 -> UNPROVEN)",
         (consumer_probe({"artifact": "p", "verify": {"argv": ["{python}", "-c", "raise SystemExit(0)"]}})["state"],
          consumer_probe({"artifact": "q", "verify": {"argv": ["{python}", "-c", "raise SystemExit(1)"]}})["state"]),
         (PROVEN, UNPROVEN)),
        ("receipt: an attested exception NAMES its unproven consumers, and a green gate stamps NO exception",
         (receipt_row("d", "1.0", "T", [{"artifact": "a", "state": UNPROVEN, "rc": 2}], "ran it by hand")["attested"],
          "attested" in receipt_row("d", "1.0", "T", [], "ran it by hand")),
         ({"by": "owner word via --attest", "why": "ran it by hand",
           "unproven": [{"artifact": "a", "state": UNPROVEN, "rc": 2}]}, False)),
        ("ceiling: a live version above the declared known_good_max is a breach, equal is not, unparsable refuses",
         (bool(ceiling_breach({"known_good_max": "0.79.9"}, "1.5.2")),
          ceiling_breach({"known_good_max": "0.79.9"}, "0.79.9"),
          ceiling_breach({"known_good_max": "0.79.9"}, None),
          "not both PEP 440" in str(ceiling_breach({"known_good_max": "0.79.9"}, "one-five-two"))),
         (True, None, None, True)),
    ]


def selftest() -> int:
    """Known-answer controls: a control never seen to fire is a comment (BUG-492). The T-454 ones answer OFFLINE from
    declarations they SUPPLY (D-3527) — none asserts anything about this host."""
    cases = [("equal versions do not drift", compare({"a": "1.0"}, {"a": "1.0"}), ([], [])),
             ("a changed version drifts", compare({"a": "1.0"}, {"a": "1.1"}), (["a"], [])),
             ("an unreadable version cannot measure", compare({"a": "1.0"}, {"a": None}), ([], ["a"])),
             ("an unrecorded dependency cannot measure", compare({}, {"a": "1.0"}), ([], ["a"])),
             *_selftest_plan(), *_selftest_freshness()]
    bad = [n for n, got, want in cases if got != want]
    for name, got, want in cases:
        print(f"  {'ok  ' if got == want else 'FAIL'} {name}"
              + ("" if got == want else f" :: got {got!r}, want {want!r}"))
    print(f"selftest: {'ok - every control fired' if not bad else f'FAIL - {len(bad)} control(s) did not fire'} "
          f"({len(cases)} controls)")
    return RC_OK if not bad else RC_CANNOT


def _selftest_plan() -> list[tuple[str, Any, Any]]:
    """The T-454 controls, BOTH directions, all synthetic (D-3527): `st()` gives the five states as D/T/U in DECLARED
    order, so a control cannot pass by moving the defect to another step."""
    ids = ["adopt", "readings", "gates", "face", "claim"]
    words = ["adopted_matches_live", "candidate_reading_counts", "gate_ruler_rows", "face_engine_version", "seat_claim_rc"]
    steps: list[Step] = [{"id": i, "check": w} for i, w in zip(ids, words)]
    steps[0].update({"owner_owed": True, "text": "{python} -m adopt {version} {build}"})
    steps[1]["template"] = {"argv": ["{python}", "-m", "rec", "{model}", "{tokens}"]}
    steps[2]["template"] = {"argv": ["{python}", "-m", "bench", "{suite}", "{model}"]}
    steps[3]["argv"], steps[4]["argv"] = ["{python}", "-m", "write"], ["{python}", "-m", "claim"]
    prof = {"qualification": {"adopted": {"version": "9.9.9", "build": "777", "adopted_on": "2026-01-01"}},
            "record": {"prompt_tokens": 2048, "fixture": {"id": "synthetic-v1"}}, "prompt_size_tolerance": 0.15,
            "receipts_min_decode_tokens": 24, "min_readings_per_candidate": 3,
            "gates": {"g_alpha": {"suite": "suite_alpha"}},
            "roles": {"r_gated": {"require_gate": "g_alpha"}, "r_plain": {"require_gate": None}},
            "candidates": [{"model": "alpha-1", "roles": ["r_gated"], "rank_at": 2048},
                           {"model": "beta-2", "roles": ["r_plain"], "rank_at": 2048}]}

    def at(**kw: Any) -> Ctx:
        """Plan the DECLARED steps against declarations supplied HERE, never against this host (D-3527)."""
        o = {"version": "9.9.9", "build": "777", "counts": {"alpha-1": 3, "beta-2": 3}, "claim": 0,
             #: `pass: True` is NOT decoration: a row under the adopted ruler that did not pass funds no seat, so a
             #: fixture without it was asserting DONE about a gate no bench had ever drawn a pass under (D-3526).
             "gate": {"g_alpha": {"alpha-1": {"engine": "9.9.9", "pass": True}}},
             "face": "9.9.9", "live": ("9.9.9", "777"), **kw}
        prof["qualification"]["adopted"].update({"version": o["version"], "build": o["build"]})
        rows = [{"model": m, "prompt_tokens": 2048, "generation_tokens": 128, "fixture_id": "synthetic-v1",
                 "measured_at": f"2026-01-{i + 1:02d}T00:00:00"} for m, n in o["counts"].items() for i in range(n)]
        return {i["id"]: i for i in build_plan(steps, plan_ctx(prof, live=o["live"], rows=rows, gate_rows=o["gate"],
                                                                face_version=o["face"], claim_rc=o["claim"]))}

    def st(**kw: Any) -> str:
        """The five states as D/T/U in DECLARED order."""
        return "".join(at(**kw)[i]["state"][0] for i in ids)

    doc = ("# a comment that must survive\nqualification:\n  adopted:\n    version: 1.0\n    #: a rationale\n"
           "    build: '9'\n    adopted_on: '2026-01-01'\n    why: keep me\n")
    new, _ = _rewrite_adopted(doc, cells=["version", "build", "adopted_on"],
                              values={"version": "2.0", "build": "10", "adopted_on": "2026-02-02"})
    parsed = yaml.safe_load(new)["qualification"]["adopted"]
    ref = [str(adopt_refusal(*a)) for a in (("9.9.9", "778", ("9.9.9", "777")), ("9.9.9", "777", (None, None)),
                                            ("", "777", ("9.9.9", "777")))]
    try:
        _commands({"id": "x"}, [], {"live": {"version": "1", "build": "1"}}, strict=True)
        no_cmd = "built"
    except StepCommandRefused as exc:
        no_cmd = str(exc)
    short, held, bare = {"alpha-1": 3, "beta-2": 2}, {"alpha-1": 3}, {"g_alpha": {"alpha-1": {"ts": "t1"}}}
    #: A profile that declares NEITHER a size nor a rank_at — the one case where `<tokens>` is the honest answer.
    undeclared = {**prof, "record": {"fixture": {"id": "synthetic-v1"}},
                  "candidates": [{"model": "gamma-3", "roles": []}]}
    unread = {i["id"]: i for i in build_plan(steps, plan_ctx(undeclared, live=("9.9.9", "777"), rows=[],
                                                             gate_rows={}, face_version="9.9.9", claim_rc=0))}
    return [
        ("all five steps DONE on an agreeing synthetic tree", st(), "DDDDD"),
        ("... and the plan keeps the DECLARED order", list(at()), ids),
        ("adopt: the BUILD differing ALONE (the half-adoption, BUG-1530)", st(build="778"), "TDDDD"),
        ("adopt: an unreadable bundle -> UNDERIVED, never a silent DONE", st(live=(None, None)), "UDDDD"),
        ("readings: a candidate at 2/3 -> TODO, NAMING it, one command at its own receipt's size",
         (st(counts=short), at(counts=short)["readings"]["evidence"], at(counts=short)["readings"]["subs"]),
         ("DTDDD", "beta-2 2/3", [{"model": "beta-2", "tokens": 2048}])),
        #: THE OLD CONTROL ASSERTED `tokens is None` HERE, i.e. it certified the defect (audit 2026-11-24, HIGH):
        #: after an engine change NO receipt survives, so a <tokens> placeholder made the one re-record the runbook
        #: exists for impossible to run. Both directions are now pinned: a DECLARED size resolves, an undeclared one
        #: still reads <tokens> with the note that says where to add it.
        ("readings: no surviving receipt -> the candidate's DECLARED rank_at, so the re-record is BUILDABLE",
         (at(counts=held)["readings"]["subs"][0]["tokens"],
          "UNDERIVED" in " ".join(at(counts=held)["readings"]["notes"])), (2048, False)),
        ("readings: neither a receipt nor a declared size -> the <tokens> placeholder AND the note (C16, no guess)",
         (unread["readings"]["subs"][0]["tokens"], "UNDERIVED" in " ".join(unread["readings"]["notes"])),
         (None, True)),
        ("gates: an engine-LESS row is under NO ruler, NAMED not counted",
         (st(gate=bare), "carry NO engine" in at(gate=bare)["gates"]["evidence"]), ("DDTDD", True)),
        ("gates: a row under ANOTHER ruler -> TODO, and the message NAMES that ruler (not 'no receipt at all')",
         (st(gate={"g_alpha": {"alpha-1": {"engine": "8.8.8"}}}),
          "ANOTHER ruler (8.8.8)" in at(gate={"g_alpha": {"alpha-1": {"engine": "8.8.8"}}})["gates"]["evidence"]),
         ("DDTDD", True)),
        ("gates: a row under the ADOPTED ruler that did NOT pass is NOT evidence the gate was re-drawn",
         (st(gate={"g_alpha": {"alpha-1": {"engine": "9.9.9", "pass": None}}}),
          "NONE passed" in at(gate={"g_alpha": {"alpha-1": {"engine": "9.9.9", "pass": None}}})["gates"]["evidence"]),
         ("DDTDD", True)),
        ("face stale / unreadable, claim rc1 / not run",
         (st(face="8.8.8"), st(face=None), st(claim=1), st(claim=None)), ("DDDTD", "DDDUD", "DDDDT", "DDDDU")),
        ("a step naming an unknown check is UNDERIVED by name; a commandless step is REFUSED, not guessed",
         (build_plan([{"id": "mike", "check": "no_such_derivation"}], plan_ctx(
             prof, live=("9.9.9", "777"), rows=[], gate_rows={}, face_version=None, claim_rc=None))[0]["state"],
          "declares no command" in no_cmd), (UNDERIVED, True)),
        ("adopt refuses a disagreeing pair, an unreadable bundle, an empty value; accepts the installed pair",
         ("NOT the installed pair" in ref[0], "cannot be READ" in ref[1], "EMPTY" in ref[2],
          adopt_refusal("9.9.9", "777", ("9.9.9", "777"))), (True, True, True, None)),
        ("rewrite: exactly the three cells change, comments and rationale survive, the build stays a STRING",
         (parsed["version"], parsed["build"], parsed["adopted_on"], parsed["why"], isinstance(parsed["build"], str),
          len([1 for a, b in zip(doc.splitlines(), new.splitlines()) if a != b])),
         ("2.0", "10", "2026-02-02", "keep me", True, 3)),
    ]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Detect drift between external dependencies and their recorded versions, and run an upgrade "
                    "as ONE resumable command (adopt / plan / apply).")
    ap.add_argument("--record", action="store_true",
                    help="snapshot each live version as the baseline (REFUSED unless every declared consumer's "
                         "verify probe exits 0 — BUG-1708 Option C)")
    ap.add_argument("--attest", metavar="WHY", default=None,
                    help="record despite an unproven consumer: one dated exception, carried in the receipt row and "
                         "reported by --check for as long as that row is the baseline")
    ap.add_argument("--check", action="store_true", help="the rail: drift -> rc 1 + the checklist")
    ap.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    ap.add_argument("--plan", action="store_true",
                    help="print the declared steps, DONE/TODO/UNDERIVED, and the exact command that clears each")
    ap.add_argument("--apply", action="store_true",
                    help="RUN the TODO steps in declared order, SKIP every step already DONE, stop on failure")
    ap.add_argument("--adopt", nargs=2, metavar=("VERSION", "BUILD"), default=None,
                    help="adopt the installed bundle's version+build as the ruler (preview unless --apply)")
    ap.add_argument("--dependency", default=None, help="which declared dependency (needed when >1 declares steps)")
    args = ap.parse_args(argv)
    given = sum(bool(x) for x in (args.record, args.check, args.selftest, args.plan))
    problems = [(args.dependency is not None and not (args.record or args.plan or args.apply or args.adopt),
                 "--dependency qualifies --record | --plan | --apply | --adopt only"),
                (args.adopt is not None and given, "--adopt does not combine with another verb"),
                (args.attest is not None and not args.record, "--attest qualifies --record only (it records an "
                                                              "exception to the freshness gate)"),
                (args.record and args.attest is not None and not str(args.attest).strip(),
                 "--attest needs a non-empty WHY: an exception with no stated reason cannot be audited"),
                (args.adopt is None and args.apply and given, "--apply combines with nothing but --dependency"),
                (args.adopt is None and not args.apply and given != 1,
                 "exactly one of --record | --check | --selftest | --plan is required")]
    for bad, why in problems:
        if bad:
            print(f"FAIL-CLOSED (dependency-drift): {why} (C16)", file=sys.stderr)
            return RC_CANNOT
    try:
        if args.adopt is not None:
            return adopt(args.adopt[0], args.adopt[1], apply=args.apply, dep_id=args.dependency)
        return (apply_plan(args.dependency) if args.apply else selftest() if args.selftest else
                record(attest=args.attest, dep_id=args.dependency) if args.record else
                plan(args.dependency) if args.plan else check())
    except Refused as exc:
        print(f"REFUSED (dependency-drift): {exc} (C16)", file=sys.stderr)
        return RC_CANNOT


if __name__ == "__main__":
    sys.exit(main())
