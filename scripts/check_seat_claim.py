#!/usr/bin/env python3
"""check_seat_claim.py — the generated seat claim has a READER: contest `config/model_roles.yaml` against the
receipts it was derived from (BUG-1148, BUG-1201 limb b, BUG-1117 limb 1a).

THE CLASS, NOT THE INSTANCE (BUG-562's rule applied to a FACE). A generated document with no code reader cannot
be contradicted, so its drift is invisible: nothing breaks, so nothing complains. MEASURED 2026-10-31 (BUG-1148):
`config/model_roles.yaml` read brain=`gpt-oss-20b-MXFP4-Q8` while the resolver reading the SAME registers minutes
later said `Qwen3.6-35B-A3B-6bit` — the face a reader is most likely to open when asking "what is the brain" was
two seat-generations stale, and `check_governance_faces` covers the FOUR derived faces, this one not among them.
BUG-1201 limb (b) reached the same gap from the calibration side: an engine upgrade invalidated the whole
receipt population and NOTHING contested the seat claim built on it.

WHAT THIS RAIL IS. It reads the claim, obtains an INDEPENDENT re-derivation, and reports the disagreement. The
derivation is not taken here: `scripts/hardware_calibrate.py --check --json` publishes it, and that path REPLAYS
the existing ceiling receipt instead of sampling (`lib.calib_reading.replay_budget`) — a rail must be idempotent
and may never mint evidence by asking a question. So the derivation has ONE home and this file has none.

WHAT IT IS NOT. It carries NO ROUTE, and it never will: `config/model_assignments.yaml#harness_roles` stays the
routing home, and a face must never be cited as the route that carries a role (BUG-1117's surviving clause). A
READER is not a ROUTE. This rail exists so the face can be WRONG OUT LOUD, not so it can be obeyed.

TWO TIERS, because a rail that reddens on a reading teaches its reader to ignore it.
  CLAIM   (`model`, `source`, and the identity stamp `chip`/`ram_gb`/`engine_version`) — FATAL. A disagreement
          means the face names a seat the receipts do not support, or speaks under a different RULER (a receipt is
          keyed to chip + engine version, so a claim stamped with another version was cut under another ruler).
  STANDING (`status`, `value`, `n_readings`, `gate`; and the ENVIRONMENT readings `os`, `disk_free_gb`,
          `wired_limit_gb`, `bf16_native`, `perf_cores`) — a NOTE, never fatal. A median rate, a sample size and a
          free-disk figure MOVE when a new measurement lands; they are readings, not claims. Re-cutting the face
          is still the right act, and the note says so without pretending a seat is wrong.

EXIT (BUG-457 tri-state, the ladder's own contract):
  0  the face EQUALS its derivation on every claim field, and every role is seated
  1  the face CONTRADICTS its receipts — a stale seat, a dead seat (the face seats a model where nothing measured
     qualifies), a seat the resolver derives and the face never names, or a claim cut under a different ruler
  2  CANNOT MEASURE — the declaration or the face is unreadable, the resolver could not re-derive, or the seat is
     genuinely UNCALIBRATED in BOTH answers. Loud, never a quiet green (BUG-457); it is not a fault, because a
     fresh box has nothing measured yet and an uncalibrated seat it advertises is a truth, not a lie.

C12: the claim's path is READ from `config/hardware_profile.yaml#out`, never re-typed — that key is the ONE home
the writer itself reads, so a literal here would be the one-home rule broken in the file that reads it (the
2026-11-01 defect recorded for this exact path in `scripts/route_seat.py`, D-3042).

Usage: python3 scripts/check_seat_claim.py [--check] [--json] [--selftest]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "config" / "hardware_profile.yaml"
RESOLVER = ROOT / "scripts" / "hardware_calibrate.py"
if str(ROOT) not in sys.path:  # the repo idiom: runnable AND importable (C21)
    sys.path.insert(0, str(ROOT))
#: BUG-1515: the ONE home of a gate verdict (scripts/lib/calib_reading.py#gates), imported rather than re-read here —
#: a second reader of the bench ledgers would be the one-fact-two-homes defect inside the rail that contests faces.
from scripts.lib.calib_reading import gates  # noqa: E402

RC_OK, RC_FAULT, RC_LOUD = 0, 1, 2

#: what the DERIVATION said, which decides the exit code together with the faults.
DERIVED = "DERIVED"
DERIVED_UNCALIBRATED = "UNCALIBRATED"
DERIVE_FAILED = "FAILED"

#: fields whose disagreement means THE FACE LIES ABOUT A SEAT. `model` is the seat itself; `source` is whether
#: the seat rests on a reading at all, so a face saying MEASURED where the resolver says UNCALIBRATED promises
#: work nothing measured can do.
CLAIM_FIELDS = ("model", "source")
#: fields that MOVE when a new measurement lands: reported, never fatal.
STANDING_FIELDS = ("status", "value", "n_readings", "gate", "gate_ruler")
#: D-3526 (rule born D-3525, now superseded): A QUALIFICATION IS A CLAIM ABOUT THE RULER, so claiming one the receipts
#: do not support is a FAULT and not
#: a stale reading. The asymmetry is the point: a face that claims LESS than its receipts support is a face nobody
#: re-cut (a note), while a face that claims MORE is asserting evidence it does not have - the class this whole
#: sitting was spent on (a seat reading QUALIFIED on a release candidate's verdict, BUG-1520).
#: the IDENTITY part of the hardware stamp — the machine and the RULER, both of which a receipt is keyed to.
IDENTITY_FIELDS = ("chip", "ram_gb", "engine_version")
#: the ENVIRONMENT part: free disk moves every minute and an OS update moves the string, so contesting these
#: would redden the rail for reasons no seat depends on.
ENV_FIELDS = ("os", "disk_free_gb", "wired_limit_gb", "bf16_native", "perf_cores")


def claim_path() -> Path:
    """The generated face's path, READ from its declaration — never re-typed (C12/D-3042).

    `config/hardware_profile.yaml#out` is the ONE home: the writer (`scripts/hardware_calibrate.py --write`) reads
    the same key, so a second literal here would be a second home for one value. A missing declaration is LOUD
    (rc 2) rather than a default, because "the path is undeclared" and "the claim agrees" are different answers.
    """
    if not PROFILE.is_file():
        print(f"CANNOT MEASURE: {PROFILE} is absent — the claim's path is undeclared, so there is none to contest")
        raise SystemExit(RC_LOUD)
    try:
        cfg = yaml.safe_load(PROFILE.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        print(f"CANNOT MEASURE: {PROFILE} is unreadable ({exc}) — an unparseable declaration is not an absent one")
        raise SystemExit(RC_LOUD) from exc
    if not isinstance(cfg, dict) or not cfg.get("out"):
        print(f"CANNOT MEASURE: {PROFILE} declares no `out` — the claim has no declared home (C16)")
        raise SystemExit(RC_LOUD)
    return ROOT / str(cfg["out"])


def load_claim(path: Path) -> dict[str, Any]:
    """The stored claim. ABSENT or UNPARSEABLE is LOUD (rc 2): neither is evidence that the claim is right."""
    if not path.is_file():
        print(f"CANNOT MEASURE: {path} does not exist — no claim has been cut on this host yet")
        raise SystemExit(RC_LOUD)
    try:
        claim = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        print(f"CANNOT MEASURE: {path} is not parseable ({exc}) — a corrupt face is not a claim to contest")
        raise SystemExit(RC_LOUD) from exc
    if not isinstance(claim, dict) or not isinstance(claim.get("roles"), dict):
        print(f"CANNOT MEASURE: {path} carries no `roles` mapping — nothing to contest (C16)")
        raise SystemExit(RC_LOUD)
    return claim


def derive() -> tuple[str, dict[str, Any], str]:
    """Ask the resolver for a side-effect-free re-derivation: (state, payload, detail).

    `sys.executable`, not a `python3` literal: the interpreter that runs the rail is the interpreter that runs the
    resolver, so a venv or a pinned build cannot silently disagree with itself. `--check` replays the receipt and
    writes nothing, which is why a ladder line may run this as often as it likes.
    """
    try:
        run = subprocess.run(
            [sys.executable, str(RESOLVER), "--check", "--json"],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
        )
    except OSError as exc:
        return DERIVE_FAILED, {}, f"the resolver could not be started ({exc})"
    if run.returncode not in (RC_OK, RC_LOUD):
        # rc 1 is the resolver's own "the probe itself failed" - it is NOT evidence the claim is wrong, so it is
        # reported as CANNOT MEASURE and never converted into a fault, and its stderr is carried out (C16).
        detail = (run.stderr or run.stdout or "").strip().splitlines()
        return DERIVE_FAILED, {}, " ".join(detail[-1:]) or f"the resolver exited {run.returncode}"
    try:
        payload = json.loads(run.stdout)
    except json.JSONDecodeError:
        return DERIVE_FAILED, {}, "the resolver's --json face was not parseable — nothing to contest"
    state = DERIVED_UNCALIBRATED if run.returncode == RC_LOUD else DERIVED
    detail = run.stderr.strip()
    return state, payload, detail


def compare(claim: dict[str, Any], derived: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Contest a claim against a derivation: (faults, notes). PURE, so the controls can drive it directly.

    The split is the design: a fault says A SEAT IS WRONG, a note says A READING HAS MOVED. Mixing the two is how
    a rail becomes noise, and noise is how a real fault gets walked past.
    """
    faults: list[str] = []
    notes: list[str] = []
    claimed_roles = claim.get("roles") or {}
    derived_roles = derived.get("roles") or {}
    for role in sorted(set(claimed_roles) | set(derived_roles)):
        if role not in claimed_roles:
            faults.append(
                f"role {role!r} is DERIVED but ABSENT from the face — a seat the face does not name"
            )
            continue
        if role not in derived_roles:
            faults.append(
                f"role {role!r} is in the face but the resolver declares no such role — "
                "a seat nothing can serve"
            )
            continue
        claimed, fresh = claimed_roles[role] or {}, derived_roles[role] or {}
        for field in CLAIM_FIELDS:
            if claimed.get(field) != fresh.get(field):
                faults.append(
                    f"role {role!r}: {field} reads {claimed.get(field)!r} in the face, "
                    f"{fresh.get(field)!r} from the receipts"
                )
        #: D-3526: OVER-CLAIMING IS A FAULT, UNDER-CLAIMING IS A NOTE. A face that says QUALIFIED while its own
        #: receipts support only PROVISIONAL is asserting a qualification it does not have - which is exactly how the
        #: reviewer seat read QUALIFIED on a release candidate's verdict for a whole sitting (BUG-1520). The reverse
        #: direction stays a note below, because a seat that claims LESS is merely stale, and calling that fatal would
        #: redden the rail every time a measurement improves.
        if str(claimed.get("status") or "") == "QUALIFIED" and str(fresh.get("status") or "") != "QUALIFIED":
            faults.append(
                f"role {role!r}: the face claims QUALIFIED but its receipts support "
                f"{fresh.get('status')!r} - a qualification is a claim about the RULER that measured it (D-3526): "
                f"{str(fresh.get('gate_ruler') or 'the receipts name no ruler')}"
            )
        for field in STANDING_FIELDS:
            if claimed.get(field) != fresh.get(field):
                notes.append(
                    f"role {role!r}: {field} reads {claimed.get(field)!r} in the face, "
                    f"{fresh.get(field)!r} from the receipts"
                )
    claimed_hw = claim.get("hardware") or {}
    derived_hw = derived.get("hardware") or {}
    for field in IDENTITY_FIELDS:
        if claimed_hw.get(field) != derived_hw.get(field):
            faults.append(
                f"hardware.{field} reads {claimed_hw.get(field)!r} in the face, {derived_hw.get(field)!r} live — "
                "the claim was cut under a DIFFERENT ruler (a receipt is keyed to chip + engine version)"
            )
    for field in ENV_FIELDS:
        if claimed_hw.get(field) != derived_hw.get(field):
            notes.append(
                f"hardware.{field} reads {claimed_hw.get(field)!r} in the face, {derived_hw.get(field)!r} live "
                "(an environment reading: not contested)"
            )
    return faults, notes


def gate_notes(cfg: dict[str, Any], derived: dict[str, Any], gate_rows: dict[str, dict[str, dict[str, Any]]]) -> list[str]:
    """NAME THE RULER BEHIND EVERY GATE (BUG-1515). PURE, so the controls can drive it directly.

    A QUALIFIED seat is TWO measurements welded together: a SPEED reading (a calibration receipt, keyed to
    chip + engine version since D-3179, so an upgrade drops the whole population by name) and an ACCURACY verdict
    (a gate bench row, which carries NO engine field at all). MEASURED 2026-11-15: 0 of 56 rows across the two
    bench ledgers carry `engine`, and the newest predates the 0.7.3 -> 0.8.0rc1 upgrade, so a seat reading
    `gate=True` today welds a LIVE speed cell to an accuracy cell from the PREVIOUS ruler.

    THIS IS A NOTE, NOT A FAULT, and the split is deliberate. The seat is not wrong — the reading it cites is real —
    but its ruler is UNNAMED, and an unnamed ruler is the false pretence this file exists to make loud. A fault here
    would delete every seat on the day of every upgrade, which is the opposite of what a note is for; a note printed
    on every run cannot be walked past, which is what "loud" (BUG-457) means.
    """
    live = str((derived.get("hardware") or {}).get("engine_version") or "")
    roles = cfg.get("roles") or {}
    out: list[str] = []
    for role, seat in sorted((derived.get("roles") or {}).items()):
        seat = seat or {}
        gate_id = (roles.get(role) or {}).get("require_gate")
        if not gate_id:
            continue  # a role that declares no gate has no ruler to name (D-3189 names the absence instead)
        model = str(seat.get("model") or "")
        if not model:
            #: BUG-1515 (measured 2026-11-16): an UNCALIBRATED seat has no model, so it has no gate cell to
            #: attribute — the note used to print `resolves to NO row for ''`, which reads as a broken gate when the
            #: truth is a seat with no model. Its own `why` already names the remedy, so this axis stays silent.
            continue
        row = ((gate_rows.get(str(gate_id)) or {}).get(model)) or {}
        if not row:
            out.append(
                f"role {role!r}: gate {gate_id} resolves to NO row for {model!r} — the gate behind this seat is "
                "UNRESOLVED, so its accuracy claim cites a cell nobody can read (BUG-1515)"
            )
            continue
        measured_under = str(row.get("engine") or "")
        stamp = str(row.get("ts") or "no timestamp")
        #: D-3526: the SEAT's own verdict on whether that ruler could qualify her, APPENDED rather than re-derived.
        #: `gate_ruler` is the resolver's output (the ONE home of the rule), so this rail reports what was decided
        #: instead of deciding it again (C12/D-2646). Without this suffix the note below reads as a green light -
        #: "the SAME ruler as the live engine" - while the seat is in fact withheld from QUALIFIED by that ruler.
        ruler_claim = str(seat.get("gate_ruler") or "")
        suffix = ("; NOT QUALIFYING: " + ruler_claim) if ruler_claim else ""
        if measured_under and measured_under == live:
            out.append(f"role {role!r}: gate {gate_id} measured under engine {measured_under} ({stamp}) — the SAME "
                       f"ruler as the live engine{suffix}")
            continue
        ruler = ("engine " + measured_under) if measured_under else "NO RECORDED ENGINE"
        out.append(
            f"role {role!r}: gate {gate_id} measured under {ruler} ({stamp}) while the live engine is {live!r} — "
            f"RULER STALE/UNNAMED (BUG-1515): the seat's speed cell is current, its accuracy cell is not, and a "
            f"`gate=True` here must never be read as 'qualified under this engine'{suffix}"
        )
    return out


def qualification_census(cfg: dict[str, Any], derived: dict[str, Any]) -> list[str]:
    """A face where NOT ONE gated seat reads QUALIFIED is a NAMED alarm, never a quiet reading. PURE.

    WHY THIS EXISTS (BUG-1529). D-3525 shipped a `[final]`-only allow-list onto a machine whose ONLY engine is
    0.8.0rc1, so every gated seat flipped to PROVISIONAL - correctly applying a wrong rule - and NOTHING anywhere
    said so. A face that withholds every qualification is indistinguishable from a face reporting a hard measurement:
    both read as "the resolver spoke", and that ambiguity is what let the rule survive a sitting and an owner review.
    The remedy for a mass demotion is not a rail that can go green; it is a sentence printed on every run saying the
    harness is currently resting on ZERO qualification.

    A NOTE, not a fault, and the distinction is load-bearing: a zero-qualified face is the CORRECT reading for a few
    minutes after every engine change (the evidence under the old instrument is legitimately stale), so making it
    fatal would teach us to skip the rail. Loud on every run is what "loud" means (BUG-457).
    """
    roles = cfg.get("roles") or {}
    seats = derived.get("roles") or {}
    gated = [role for role, spec in sorted(roles.items()) if (spec or {}).get("require_gate") and role in seats]
    if not gated:
        return []   # a host that gates nothing has no qualification to census (D-3189 names that absence itself)
    qualified = [role for role in gated if str((seats.get(role) or {}).get("status") or "") == "QUALIFIED"]
    if qualified:
        return []
    return [
        f"NO SEAT READS QUALIFIED: all {len(gated)} gated role(s) ({', '.join(gated)}) hold no qualification on the "
        f"live instrument. A face that withholds EVERY seat is indistinguishable from a measurement, which is why it "
        f"is named here instead of inferred (D-3526/BUG-1529) - read the gate_ruler line on each seat for the reason"
    ]


def gate_notes_from_disk(derived: dict[str, Any]) -> list[str]:
    """The IMPURE edge: read the profile + the bench ledgers, then hand the pure classifier its two faces."""
    try:
        cfg = yaml.safe_load(PROFILE.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:  # C16: log the reason, never a silent empty note list
        return [f"the gate ledgers could not be classified: {PROFILE} is unreadable ({exc}) — every gate's ruler "
                f"is UNNAMED for this run"]
    return gate_notes(cfg, derived, gates(cfg)) + qualification_census(cfg, derived)


def exit_code(faults: list[str], state: str) -> int:
    """The tri-state from the two answers that decide it: contradiction is FATAL, cannot-measure is LOUD."""
    if state == DERIVE_FAILED:
        return RC_LOUD
    if faults:
        return RC_FAULT
    return RC_LOUD if state == DERIVED_UNCALIBRATED else RC_OK


def _fixture() -> tuple[dict[str, Any], dict[str, Any]]:
    """A claim and a derivation that AGREE, in the shape the resolver actually emits."""
    roles = {
        "brain": {"model": "m-brain", "source": "MEASURED", "status": "PROVISIONAL", "value": 55.0,
                  "n_readings": 3, "gate": None},
        "review": {"model": "m-review", "source": "MEASURED", "status": "QUALIFIED", "value": 0.34,
                   "n_readings": 3, "gate": True},
    }
    hardware = {"chip": "chip-x", "ram_gb": 64.0, "engine_version": "1.0", "os": "os-a",
                "disk_free_gb": 117.3, "wired_limit_gb": 0.0, "bf16_native": False, "perf_cores": "8"}
    base = {"hardware": dict(hardware), "roles": {r: dict(v) for r, v in roles.items()}}
    return json.loads(json.dumps(base)), json.loads(json.dumps(base))


def controls() -> list[tuple[str, bool]]:
    """Known-answer controls (BUG-492/D-3036): a rail never seen to answer is a comment.

    Each control is a SYNTHETIC pair whose verdict is known by construction, and BOTH directions are proved — the
    rail must FIRE on the defect and stay QUIET on the correct claim. A control set that only shows greens is a
    rubber stamp.
    """
    out: list[tuple[str, bool]] = []

    claim, fresh = _fixture()
    out.append(("a face that EQUALS its derivation is quiet in both directions", compare(claim, fresh) == ([], [])))

    # D-3526: OVER-CLAIMING A QUALIFICATION IS A FAULT; UNDER-CLAIMING IS ONLY STALE. Both directions, because a
    # rule that fires on both directions would redden the rail every time a measurement improves.
    claim, fresh = _fixture()
    fresh["roles"]["review"]["status"] = "PROVISIONAL"
    fresh["roles"]["review"]["gate_ruler"] = "the r5_review verdict was measured under 0.9.0, the ADOPTED ruler is 0.8.0rc1 - D-3526"
    faults, notes = compare(claim, fresh)
    out.append((
        "a face claiming QUALIFIED on receipts that support only PROVISIONAL is a FAULT and names the ruler (D-3526)",
        len(faults) == 1 and "QUALIFIED" in faults[0] and "D-3526" in faults[0],
    ))
    claim, fresh = _fixture()
    claim["roles"]["review"]["status"] = "PROVISIONAL"
    faults, notes = compare(claim, fresh)
    out.append((
        "a face claiming LESS than its receipts support stays a NOTE, never a fault (staleness is not a false claim)",
        faults == [] and any("status" in n for n in notes),
    ))

    claim, fresh = _fixture()
    fresh["roles"]["brain"]["model"] = "m-other"
    faults, _notes = compare(claim, fresh)
    out.append((
        "the BUG-1148 shape: a STALE SEAT is a fault, and it NAMES the role",
        len(faults) == 1 and "brain" in faults[0] and "model" in faults[0],
    ))

    claim, fresh = _fixture()
    fresh["hardware"]["engine_version"] = "1.1"
    faults, notes = compare(claim, fresh)
    out.append((
        "the BUG-1201 shape: an ENGINE UPGRADE re-stamps the ruler and is a fault, never a note",
        len(faults) == 1 and "engine_version" in faults[0] and notes == [],
    ))

    claim, fresh = _fixture()
    fresh["roles"]["brain"] = {"model": None, "source": "UNCALIBRATED"}
    faults, _notes = compare(claim, fresh)
    out.append((
        "a DEAD SEAT is a fault: the face seats a model where the receipts seat NOTHING",
        any("model" in f and "brain" in f for f in faults) and any("source" in f for f in faults),
    ))

    claim, fresh = _fixture()
    del claim["roles"]["review"]
    faults, _notes = compare(claim, fresh)
    out.append((
        "a seat the resolver DERIVES and the face never names is a fault",
        len(faults) == 1 and "review" in faults[0] and "ABSENT" in faults[0],
    ))

    claim, fresh = _fixture()
    fresh["roles"]["brain"]["value"] = 51.2
    fresh["roles"]["brain"]["n_readings"] = 4
    faults, notes = compare(claim, fresh)
    out.append((
        "a rate that moved with a new measurement is a NOTE, never a fault (a reading is not a claim)",
        faults == [] and len(notes) == 2,
    ))

    claim, fresh = _fixture()
    fresh["hardware"]["disk_free_gb"] = 91.0
    fresh["hardware"]["os"] = "os-b"
    faults, notes = compare(claim, fresh)
    out.append((
        "free disk and the OS string are ENVIRONMENT readings: notes, never faults",
        faults == [] and len(notes) == 2,
    ))

    agreed_uncalibrated = {"model": None, "source": "UNCALIBRATED"}
    claim, fresh = _fixture()
    claim["roles"]["brain"] = dict(agreed_uncalibrated)
    fresh["roles"]["brain"] = dict(agreed_uncalibrated)
    out.append((
        "UNCALIBRATED agreed by BOTH is not a fault — it is an uncalibrated seat, and the EXIT says LOUD",
        compare(claim, fresh)[0] == []
        and exit_code([], DERIVED_UNCALIBRATED) == RC_LOUD
        and exit_code([], DERIVED) == RC_OK,
    ))

    claim, fresh = _fixture()
    fresh["roles"]["brain"]["model"] = "m-other"
    out.append((
        "a contradiction outranks cannot-measure: a fault is rc 1 even when the resolver also reported one",
        exit_code(["x"], DERIVED_UNCALIBRATED) == RC_FAULT,
    ))

    out.append((
        "a resolver that could not re-derive is LOUD (rc 2), never a fault and never a green",
        exit_code([], DERIVE_FAILED) == RC_LOUD,
    ))

    # ── BUG-1515: the gate's RULER, both directions ────────────────────────────────────────────────────────────
    gate_cfg = {"roles": {"review": {"require_gate": "r5_review"}, "brain": {}}}
    gate_fresh = {"hardware": {"engine_version": "1.0"},
                  "roles": {"review": {"model": "m-review", "gate": True}, "brain": {"model": "m-brain"}}}
    same = gate_notes(gate_cfg, gate_fresh, {"r5_review": {"m-review": {"pass": True, "engine": "1.0",
                                                                     "ts": "2026-01-01T00:00:00"}}})
    out.append((
        "a gate measured under the LIVE engine is NAMED as the same ruler and never cries STALE (BUG-1515)",
        len(same) == 1 and "SAME" in same[0] and "STALE" not in same[0],
    ))
    stale = gate_notes(gate_cfg, gate_fresh, {"r5_review": {"m-review": {"pass": True,
                                                                       "ts": "2025-01-01T00:00:00"}}})
    out.append((
        "a gate row with NO engine field is reported RULER STALE/UNNAMED and names the role (BUG-1515)",
        len(stale) == 1 and "STALE" in stale[0] and "review" in stale[0] and "NO RECORDED ENGINE" in stale[0],
    ))
    unresolved = gate_notes(gate_cfg, gate_fresh, {})
    out.append((
        "a seat whose gate resolves to NO row is UNRESOLVED, not silently skipped (BUG-1515)",
        len(unresolved) == 1 and "UNRESOLVED" in unresolved[0],
    ))
    out.append((
        "a role that declares NO gate produces no ruler note — the absence is D-3189's to name, not this one's",
        gate_notes(gate_cfg, gate_fresh, {"r5_review": {}}) == unresolved,
    ))

    # ── BUG-1529: A FACE THAT WITHHOLDS EVERY SEAT SAYS SO — both directions, because a census that only ever
    # fires is indistinguishable from one that always fires (the demotion must be loud, and the normal case silent).
    zero = {"roles": {"review": {"status": "PROVISIONAL", "gate_ruler": "r"}, "brain": {"status": "UNDER-SAMPLED"}}}
    out.append((
        "a face where NO gated seat is QUALIFIED is NAMED loudly, not left to be inferred (BUG-1529)",
        len(qualification_census(gate_cfg, zero)) == 1
        and "NO SEAT READS QUALIFIED" in qualification_census(gate_cfg, zero)[0]
        and "review" in qualification_census(gate_cfg, zero)[0]
        and "brain" not in qualification_census(gate_cfg, zero)[0],
    ))
    one = {"roles": {"review": {"status": "QUALIFIED"}, "brain": {"status": "UNDER-SAMPLED"}}}
    out.append((
        "one QUALIFIED seat is enough to keep the census silent — an ungated role cannot mask it either way",
        qualification_census(gate_cfg, one) == []
        and qualification_census({"roles": {"brain": {}}}, zero) == [],
    ))
    return out


def selftest() -> int:
    """The known-answer controls only: no claim is read and no resolver is run."""
    out = controls()
    for name, ok in out:
        print(("  PASS  " if ok else "  FAIL  ") + name)
    fired = sum(1 for _, ok in out if ok)
    print(f"selftest: {fired}/{len(out)} control(s) answered as declared")
    return RC_OK if fired == len(out) else RC_FAULT


def audit(as_json: bool) -> int:
    """Contest the stored claim against a re-derivation and return the tri-state."""
    path = claim_path()
    claim = load_claim(path)
    state, derived, detail = derive()
    faults: list[str] = []
    notes: list[str] = []
    if state != DERIVE_FAILED:
        faults, notes = compare(claim, derived)
        #: BUG-1515: the RULER behind each gate, named on every run. A note can never move the exit code, so the
        #: rail keeps its tri-state while the false pretence ("QUALIFIED") loses its cover.
        notes = notes + gate_notes_from_disk(derived)
    rc = exit_code(faults, state)
    if as_json:
        print(
            json.dumps(
                {"rc": rc, "state": state, "claim": str(path), "detail": detail,
                 "faults": faults, "notes": notes, "derived": derived},
                indent=2,
                sort_keys=True,
            )
        )
        return rc
    print(f"seat claim: {path}")
    if state == DERIVE_FAILED:
        print(f"  !! the resolver could not re-derive: {detail}")
    else:
        claimed_hw, derived_hw = claim.get("hardware") or {}, derived.get("hardware") or {}
        print(f"  claim     {claimed_hw.get('chip')} / {claimed_hw.get('ram_gb')} GiB / "
              f"engine {claimed_hw.get('engine_version')}")
        print(f"  derived   {derived_hw.get('chip')} / {derived_hw.get('ram_gb')} GiB / "
              f"engine {derived_hw.get('engine_version')}")
        print(f"  planning  {derived.get('planning_gb')} GiB replayed from "
              f"{derived.get('planning_readings')} reading(s), NO SAMPLE TAKEN")
        if detail:
            # the resolver's own warnings (a dropped receipt population, a malformed row) are carried, not
            # swallowed: a rail that hides its instrument's complaints reports a cleanliness it never measured.
            print(f"  --  resolver said: {detail}")
    for note in notes:
        print(f"  ~   {note}")
    for fault in faults:
        print(f"  !!  {fault}")
    if rc == RC_OK:
        print(f"VERDICT the seat claim EQUALS its derivation ({len(derived.get('roles') or {})} role(s), "
              "no contradiction)")
    elif rc == RC_FAULT:
        print(f"VERDICT the seat claim CONTRADICTS its receipts ({len(faults)} fault(s)) — re-cut it, do not "
              "hand-edit it: python3 scripts/hardware_calibrate.py --write")
    else:
        print("VERDICT cannot measure — loud, NOT a pass (BUG-457): " + (detail or "the seat is UNCALIBRATED in "
              "both answers, or the budget cannot be planned"))
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else "")
    ap.add_argument("--check", action="store_true", help="contest the claim; tri-state exit (default)")
    ap.add_argument("--json", action="store_true", help="machine-readable receipt, carrying its own rc")
    ap.add_argument("--selftest", action="store_true", help="the rail's own known-answer controls (D-3036)")
    args = ap.parse_args(argv)
    if args.selftest and args.check:
        raise SystemExit("FAIL-CLOSED (seat-claim): exactly ONE of --check | --selftest is required (C16)")
    return selftest() if args.selftest else audit(args.json)


if __name__ == "__main__":
    sys.exit(main())
