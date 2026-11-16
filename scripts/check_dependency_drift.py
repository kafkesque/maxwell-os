#!/usr/bin/env python3
"""check_dependency_drift.py — read every external dependency's LIVE version and, on drift, print the re-derivation
checklist its consumers owe (BUG-1513; the systemic cure for the one-by-one upgrade fix).

THE PROBLEM. An external dependency (engine, harness) changes OUTSIDE the repo — the app updates itself and the repo is
never told, so every artifact DERIVED from it goes stale and nothing names that set. MEASURED 2026-11-15: oMLX 0.7.3
-> 0.8.0rc1 left six seats dead (BUG-1511) and Goose.app 1.59.0 sat beside a 1.57.0 PATH binary (BUG-1513) — each
found by accident. This reader makes "which dependents are stale" a lookup, not a recall.

THE SIX FACES (mirrors hardware_calibrate.py's tri-state, D-3036/BUG-1148):
    --record   snapshot each live version into governance/dependency_versions.jsonl (append-only)
    --check    compare live vs last recorded; rc 0 equal, 1 DRIFT (checklist printed), 2 CANNOT MEASURE
    --selftest offline known-answer controls (a change fires, an equal is quiet, an unreadable is rc 2)
    --adopt <version> <build> [--apply]   pin the ruler from ONE reading of the installed bundle (T-454)
    --plan   [--dependency <id>]          the declared steps, DONE/TODO/UNDERIVED + the command for each
    --apply  [--dependency <id>]          run the TODO steps in declared order, SKIPPING every DONE one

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
        raise SystemExit(f"FAIL-CLOSED (dependency-drift): {MANIFEST} declares no dependencies (C16)")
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


def _print_checklist(dep: dict[str, Any], recorded: str, live: str) -> None:
    print(f"  DRIFT {dep['id']}: recorded {recorded!r} -> live {live!r}")
    consumers = dep.get("consumers") or []
    if not consumers:
        print("        (no declared consumers — nothing to re-derive)")
    for c in consumers:
        print(f"        - {c.get('artifact')}  via {c.get('rail')}")
        print(f"          re-derive: {c.get('re_derive')}")


def record(dep_id: str | None = None) -> int:
    """Snapshot each live version as the baseline. `dep_id` narrows it to ONE dependency: `--adopt --apply` must
    move the baseline to the ADOPTION POINT for the dependency it adopted and only that one, or a drift still owed
    a checklist would be silently absorbed by re-baselining something nobody touched."""
    manifest = _manifest()
    deps = [d for d in manifest["dependencies"] if dep_id is None or str(d.get("id")) == dep_id]
    if not deps:
        print(f"FAIL-CLOSED (dependency-drift): no dependency with id {dep_id!r} is declared in {MANIFEST} (C16)",
              file=sys.stderr)
        return RC_CANNOT
    rows = []
    at = datetime.now(UTC).isoformat(timespec="seconds")
    for dep in deps:
        version = read_version(dep)
        rows.append({"id": dep["id"], "version": version, "at": at, "by": WRITER})
        print(f"  RECORDED {dep['id']}: {version if version is not None else 'NOT RECORDED (cannot measure)'}")
    _append_jsonl(RECEIPT, rows)  # C6 via safe_write_jsonl: a receipt that is not durable did not happen
    print(f"baseline written to {RECEIPT.relative_to(ROOT)} ({len(rows)} row(s))")
    return RC_OK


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
    if drift:
        print(f"\nFAIL: {len(drift)} dependenc(ies) drifted from their recorded version — re-derive the "
              f"checked-list above BEFORE relying on any artifact cut from them. Re-baseline with --record "
              f"once the dependent artifacts have been re-cut.")
        return RC_DRIFT
    if cannot:
        print(f"\nCANNOT MEASURE {len(cannot)} dependenc(ies) — loud, NOT a pass (BUG-457): take a baseline "
              f"with --record when the dependency is present.")
        return RC_CANNOT
    print(f"\nok: all {len(live)} dependenc(ies) match their recorded version.")
    return RC_OK




# ══ T-454: adopt / plan / apply — an upgrade as ONE RESUMABLE ACT ═════════════════════════════════════════
Ctx, Step = dict[str, Any], dict[str, Any]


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
        cands[m] = {"count": len(kept), "tokens": last.get("prompt_tokens")}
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
              [f"{m}: no surviving receipt, so its prompt size is UNDERIVED — declare it at {ctx['label']}"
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
            code = subprocess.run(argv).returncode
            if code != 0:
                print(f"  STOPPED at {item['id']}: `{' '.join(argv)}` exited {code}; nothing after it runs — a later "
                      f"step measured on a failed one is a fabricated receipt (D-3273).")
                return RC_DRIFT if code == 1 else RC_CANNOT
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
                    claim_rc=subprocess.run(argv, capture_output=True, text=True).returncode if argv else None,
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
    reading of the installed bundle, in one write, and the baseline is re-recorded in the same act — drift is then
    measured FROM the adoption point. PREVIEW IS THE DEFAULT."""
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
              f"{path.relative_to(ROOT)} and re-record the {dep['id']} baseline from this point.")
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
    return record(str(dep["id"]))  # one act: the baseline moves WITH the adoption, not after it


def selftest() -> int:
    """Known-answer controls: a control never seen to fire is a comment (BUG-492). The T-454 ones answer OFFLINE from
    declarations they SUPPLY (D-3527) — none asserts anything about this host."""
    cases = [("equal versions do not drift", compare({"a": "1.0"}, {"a": "1.0"}), ([], [])),
             ("a changed version drifts", compare({"a": "1.0"}, {"a": "1.1"}), (["a"], [])),
             ("an unreadable version cannot measure", compare({"a": "1.0"}, {"a": None}), ([], ["a"])),
             ("an unrecorded dependency cannot measure", compare({}, {"a": "1.0"}), ([], ["a"])),
             *_selftest_plan()]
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
    return [
        ("all five steps DONE on an agreeing synthetic tree", st(), "DDDDD"),
        ("... and the plan keeps the DECLARED order", list(at()), ids),
        ("adopt: the BUILD differing ALONE (the half-adoption, BUG-1530)", st(build="778"), "TDDDD"),
        ("adopt: an unreadable bundle -> UNDERIVED, never a silent DONE", st(live=(None, None)), "UDDDD"),
        ("readings: a candidate at 2/3 -> TODO, NAMING it, one command at its own receipt's size",
         (st(counts=short), at(counts=short)["readings"]["evidence"], at(counts=short)["readings"]["subs"]),
         ("DTDDD", "beta-2 2/3", [{"model": "beta-2", "tokens": 2048}])),
        ("readings: no surviving receipt -> the <rank_at> placeholder + where to declare the size",
         (at(counts=held)["readings"]["subs"][0]["tokens"],
          "UNDERIVED" in " ".join(at(counts=held)["readings"]["notes"])), (None, True)),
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
    ap.add_argument("--record", action="store_true", help="snapshot each live version as the baseline")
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
    problems = [(args.dependency is not None and not (args.plan or args.apply or args.adopt),
                 "--dependency qualifies --plan | --apply | --adopt only"),
                (args.adopt is not None and given, "--adopt does not combine with another verb"),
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
                record() if args.record else plan(args.dependency) if args.plan else check())
    except Refused as exc:
        print(f"REFUSED (dependency-drift): {exc} (C16)", file=sys.stderr)
        return RC_CANNOT


if __name__ == "__main__":
    sys.exit(main())
