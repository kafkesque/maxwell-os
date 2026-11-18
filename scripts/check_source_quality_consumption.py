#!/usr/bin/env python3
"""T-390 — prove the SOURCE-QUALITY STAMP is READ, not merely written.

WHY THIS RAIL EXISTS. `pipeline/source_quality.py` stamps every S4 record with `source_quality` and
HOLDS a cluster whose every resolved source is uncertifiable. D-3469 measured the consequence of the
missing consumer: the live store held 1,359 ALL-corrupt rows, of which 758 carried
`classification_status = CLEAN` and `s5_reason = entail` — corruption retrievable AS TRUSTED
KNOWLEDGE. A stamp nobody reads is an annotation; the row is still served.

T-390 names three missing consumers. This rail proves which of them exist and refuses to let the
difference be assumed:

  1. S5 READS IT, PROVEN BY A CONTROL. Not by inspection: a synthetic row carrying the declared HELD
     value is fed to `verify_one_record`, and the rail asserts (a) the verdict is QUARANTINE, (b) the
     method is `source_quality_held`, (c) the reason is the typed `source_uncertifiable`, NOT the
     `unknown` fallback, and (d) the NLI was NEVER CALLED. The last one is the whole point: a verifier
     that agrees with destroyed source text manufactures certification (BUG-1465).
  2. THE GATE IS NOT A BLANKET QUARANTINE. The anti-vacuity control: an identical row WITHOUT the held
     value must REACH the verifier. A gate that quarantines everything would pass join 1 and destroy S5.
  3. ABSENT IS NOT ZERO (D-2957). A row predating the stamp is not accused; the rail proves it.
  4. NO SECOND DERIVATION. `source_quality` is derived in ONE home (`pipeline/source_quality.py`); any
     other module assigning it is a second home for the same fact (C12/D-2642). This is also the reason
     the gate forbids deriving it from the FB text, which is clean by construction and proves nothing.
  5. S6 DOES NOT READ IT YET — DECLARED, DATED, OWED. Owner decision 2026-11-18 (option C then A):
     the S5 consumer lands now; the STORE COLUMN lands with the delta's S6, because back-stamping
     7,649 served rows is a schema migration on the artifact every answer reads and the delta rewrites
     the store anyway. An OWED limb is reported with its authority, never silently green.

Usage:
    python3 scripts/check_source_quality_consumption.py
    python3 scripts/check_source_quality_consumption.py --selftest
"""

from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

CENSUS_REL = "config/source_quality_census.yaml"
SERVING_GATE_REL = "config/serving_gate.yaml"
PRODUCER_REL = "pipeline/source_quality.py"
CONSUMER_REL = "pipeline/verify_record.py"
COMMITTER_REL = "pipeline/stage6_commit.py"

#: The declared deferral of the STORE COLUMN. A rail may not invent a debt; it names the owner word.
S6_OWED_BY = "owner decision 2026-11-18 (C then A) / D-3469 remedy 3 / T-390 limb (b)"


def _yaml(rel: str) -> dict:
    """Read a config. Missing or unparseable RAISES - never an empty default (C16)."""
    path = REPO / rel
    if not path.is_file():
        raise FileNotFoundError(f"check_source_quality_consumption: missing {rel} — fail-closed (C12/C16)")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def declared() -> tuple[str, str, str]:
    """(field, held_value, reason) READ from config; undeclared is a FAULT, not a default (C12)."""
    gate = (_yaml(CENSUS_REL).get("gate") or {})
    field = str(gate.get("field") or "")
    held = str((gate.get("values") or {}).get("held") or "")
    sg = (_yaml(SERVING_GATE_REL).get("serving_gate") or {})
    prefix = "SOURCE UNCERTIFIABLE"
    reason = next((str(r.get("reason")) for r in (sg.get("detail_rules") or [])
                   if str(r.get("prefix")) == prefix), "")
    return field, held, reason


def _probe_row(**over: object) -> dict:
    """A row that will reach the verifier and be quarantined by IT, so join 2 can tell the two apart."""
    row = {
        "fb_id": "rail-probe",
        "name": "rail probe",
        "definition": "A probe row that exists only inside this rail.",
        #: 150 is the declared FLOOR (`MECHANISM_MIN_LENGTH`); a shorter probe would be quarantined by the
        #: mechanism gate BEFORE the NLI, and join 2 would then "fail" for a reason that is not its subject.
        "mechanism": (
            "A probe mechanism long enough to clear the declared floor: the probe exists to show that an "
            "ordinary row travels past the source-certification gate and reaches the verifier, which is the "
            "only way to tell a real gate apart from a blanket refusal of every row."
        ),
        "source_books": ["probe.md"],
        "evidence_passages": ["probe passage"],
        "content_type": "principle",
    }
    row.update(over)
    return row


def consumption_problems(field: str, held: str, reason: str, *, verify=None,
                         calls: list | None = None) -> tuple[list[str], dict]:
    """The joins over an INJECTABLE verifier, so the controls never load a model (D-400).

    `verify(fb)` is called exactly as S5 calls it. `calls` collects every row that reached the NLI:
    the live path installs a sentinel in place of `stage5_verify.deberta_check` (and restores it in a
    `finally`), so neither branch can load 435M parameters to answer a question about branch ORDER.
    """
    faults: list[str] = []
    report: dict = {}
    calls = [] if calls is None else calls

    if not field or not held:
        faults.append("the census declares no gate.field / gate.values.held - the producer and its consumer "
                      "cannot be joined to the same vocabulary (C12)")
        return faults, report
    if not reason:
        faults.append('config/serving_gate.yaml has no detail rule for "SOURCE UNCERTIFIABLE" - the verdict '
                      "would fall back to `unknown`, which reads as a decision while naming nothing")
        return faults, report

    if verify is None:  # the live path: the seam is the verifier's own model call, patched and restored
        from pipeline import stage5_verify  # noqa: PLC0415 — deferred: the rail must import cheap
        from pipeline import verify_record as vr  # noqa: PLC0415

        original = stage5_verify.deberta_check

        def sentinel(fb: dict):  # type: ignore[no-untyped-def]
            calls.append(fb)
            return False, 0.0, "NEUTRAL probe: the verifier was consulted"

        def live(fb: dict):  # type: ignore[no-untyped-def]
            stage5_verify.deberta_check = sentinel
            try:
                return vr.verify_one_record(fb)
            finally:
                stage5_verify.deberta_check = original

        verify = live

    # 1. the HELD row quarantines on the STAMP, with the typed reason, and the NLI is never called
    outcome = verify(_probe_row(**{field: held}))
    report["held_method"] = outcome.verification_method
    report["held_reason"] = outcome.s5_reason
    if outcome.status != "QUARANTINE":
        faults.append(f"a row whose {field} is {held} came back {outcome.status} - the stamp is not a gate")
    if outcome.verification_method != "source_quality_held":
        faults.append(f"the held row was judged by {outcome.verification_method!r}, not by the stamp")
    if outcome.s5_reason != reason:
        faults.append(f"the held row's reason is {outcome.s5_reason!r}, not {reason!r} - a reason that does "
                      f"not name the field is a verdict nobody can audit (the fallback is `unknown`)")
    if calls:
        faults.append(f"the NLI was consulted {len(calls)} time(s) for a HELD row - a verifier agreeing with "
                      f"destroyed source text is exactly the certification BUG-1465 measured")

    # 2. anti-vacuity: the SAME row without the held value MUST reach the verifier
    calls.clear()
    verify(_probe_row())
    report["servable_reached_nli"] = bool(calls)
    if not calls:
        faults.append("no ordinary row reached the verifier - the gate quarantines EVERYTHING, which would "
                      "pass join 1 while destroying S5 (a control that cannot tell its subject from its absence)")

    # 3. absent is not zero (D-2957)
    calls.clear()
    verify(_probe_row())
    if not calls:
        faults.append("a row carrying NO stamp was refused - absent is not zero (D-2957)")

    return faults, report


def second_derivations(root: Path | None = None) -> list[str]:
    """Modules that ASSIGN `source_quality` outside its one home, found by AST (never by grep).

    The gate's constraint is that no code path derives source quality from the FB text. An AST join is
    the honest version: it sees `x["source_quality"] = ...` and `obj.source_quality = ...` alike, and it
    cannot be fooled by a comment or a string in a docstring.
    """
    base = Path(root) if root else REPO
    offenders: list[str] = []
    for path in sorted((base / "pipeline").glob("*.py")):
        if path.name == Path(PRODUCER_REL).name:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            offenders.append(f"{path.name} (unparseable - cannot be cleared)")
            continue
        for node in ast.walk(tree):
            targets: list[ast.AST] = []
            if isinstance(node, ast.Assign):
                targets = list(node.targets)
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
                targets = [node.target]
            for target in targets:
                name = ""
                if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                    name = str(target.slice.value)
                elif isinstance(target, ast.Attribute):
                    name = target.attr
                if name == "source_quality":
                    offenders.append(f"{path.name}:{getattr(node, 'lineno', '?')}")
    return offenders


# ── controls: known-answer ────────────────────────────────────────────────────────────────────────
def selftest() -> int:
    """Every join must FIRE on a broken fixture, not only pass on the live tree."""
    held = 0
    total = 0

    def check(label: str, condition: bool, detail: object = None) -> None:
        nonlocal held, total
        total += 1
        if condition:
            held += 1
            print(f"  ok   {label}")
        else:
            print(f"  FAIL {label}  {detail}")

    FIELD, HELD, REASON = "source_quality", "HELD_ALL_CORRUPT", "source_uncertifiable"

    def fake_verify(reads_stamp: bool = True, blanket: bool = False, reasons: bool = True):  # type: ignore[no-untyped-def]
        """A verifier whose defects are the four this rail claims to see."""
        class Out:
            def __init__(self, status: str, method: str, reason: str) -> None:
                self.status, self.verification_method, self.s5_reason = status, method, reason

        def verify(fb: dict):  # type: ignore[no-untyped-def]
            if blanket or (reads_stamp and str(fb.get(FIELD) or "") == HELD):
                return Out("QUARANTINE", "source_quality_held", REASON if reasons else "unknown")
            COLLECTOR["calls"].append(fb)
            return Out("QUARANTINE", "deberta-nli", "unknown")
        return verify

    COLLECTOR: dict = {"calls": []}

    def calls_to(verify):  # type: ignore[no-untyped-def]
        COLLECTOR["calls"] = []
        faults, rep = consumption_problems(FIELD, HELD, REASON, verify=verify, calls=COLLECTOR["calls"])
        return faults, rep, COLLECTOR["calls"]

    faults, rep, seen = calls_to(fake_verify())
    check("a correct gate is CLEAN", faults == [], faults)
    check("the held row is reported as judged by the STAMP", rep["held_method"] == "source_quality_held", rep)

    faults, _, _ = calls_to(fake_verify(reads_stamp=False))
    check("a verifier that IGNORES the stamp is a FAULT (joined on the verifier's own method)",
          any("judged by" in f for f in faults), faults)

    faults, _, _ = calls_to(fake_verify(reasons=False))
    check("a verdict whose reason falls back to `unknown` is a FAULT", any("reason is" in f for f in faults), faults)

    faults, _, _ = calls_to(fake_verify(blanket=True))
    check("a gate that quarantines EVERYTHING is a FAULT (anti-vacuity)", any("EVERYTHING" in f for f in faults),
          faults)

    faults, _, _ = calls_to(fake_verify())
    check("no NLI call is made for the held row", not any("NLI was consulted" in f for f in faults), faults)

    faults, _ = consumption_problems(FIELD, "", REASON, verify=fake_verify())
    check("an undeclared held value is a FAULT", any("cannot be joined" in f for f in faults), faults)

    faults, _ = consumption_problems(FIELD, HELD, "", verify=fake_verify())
    check("a missing detail rule is a FAULT", any("fall back to" in f for f in faults), faults)

    # join 4 over a synthetic tree: one home is clean, a second assignment is not
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as tmp:
        pipe = Path(tmp) / "pipeline"
        pipe.mkdir()
        (pipe / Path(PRODUCER_REL).name).write_text(
            'def stamp(rec):\n    rec["source_quality"] = "x"\n    return rec\n')
        (pipe / "reader.py").write_text('def read(rec):\n    return rec.get("source_quality")\n')
        check("the producer assigning the field is NOT an offence", second_derivations(Path(tmp)) == [],
              second_derivations(Path(tmp)))
        (pipe / "copycat.py").write_text('def derive(rec):\n    rec["source_quality"] = rec["definition"]\n'
                                         '    return rec\n')
        found = second_derivations(Path(tmp))
        check("a SECOND home for the same fact is a FAULT (join 4)",
              len(found) == 1 and "copycat.py" in found[0], found)

    print(f"\n  controls {held}/{total} held")
    return 0 if held == total else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Prove the source-quality stamp is READ, not only written (T-390).")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    field, held, reason = declared()
    faults, report = consumption_problems(field, held, reason)
    faults += [f"a SECOND home derives `source_quality` (the producer is {PRODUCER_REL}): {o}"
               for o in second_derivations()]

    print("source-quality consumption (T-390)")
    print(f"  field           : {field}  (declared in {CENSUS_REL}#gate.field)")
    print(f"  held value      : {held}")
    print(f"  typed reason    : {reason}  (declared in {SERVING_GATE_REL}#detail_rules)")
    print(f"  S5 reads it     : {'YES' if report.get('held_method') == 'source_quality_held' else 'NO'}"
          f"  -> {report.get('held_reason')}")
    print(f"  servable reaches NLI : {'YES' if report.get('servable_reached_nli') else 'NO'}")
    print(f"  S6 reads it     : NO - OWED, {S6_OWED_BY}")
    if faults:
        print("FAIL source-quality consumption")
        for f in faults:
            print(f"  - {f}")
        return 1
    print("ok source-quality consumption: S5 decides on the STAMP before the verifier is consulted, the gate")
    print("   is not a blanket quarantine, absent is not zero, and the field has ONE home - so a held row")
    print("   cannot be re-certified by a verifier that agrees with its own destroyed source text")
    print("   OWED: the S6 store column (limb b) lands with the delta, not now (owner word 2026-11-18).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
