#!/usr/bin/env python3
"""scripts/check_depth_verification.py — T-478/D-3647: a depth LABEL is entailment-checked, never inspected.

WHY THIS RAIL EXISTS (T-478 / D-3647 stage 3). Before T-477, an S4 `depth` label was a string S5 carried
through unexamined: a row whose S4 classifier wrote `depth: universal` stayed `universal` even when its
evidence only entailed a narrow sub-specialty. That is the BUG-1465 self-consistent-blindness shape one level
up — the label is *inspected* (read back and re-persisted) rather than *entailment-checked* (re-derived from
evidence against each level's DEFINITION). T-477 added `pipeline/stage5_verify.py::depth_check`, which scores
the evidence against ``depth_rubric.depth_nli_hypotheses()`` (the config definitions) and re-labels the FB when
the chosen level does not entail while a more-conservative one does. This rail is the FALSIFIER for that act:
it feeds a HELD-OUT mislabeled fixture through the real ``depth_check`` and proves the label that survives is
the one the NLI entailed — never the one the classifier merely wrote.

Three claims, each a fault if it fails:

  (i)   ENTAILMENT, NOT INSPECTION — ``depth_check`` must CALL ``_nli_pair_scores`` (the DeBERTa entailment
        primitive) and derive its hypotheses from ``depth_nli_hypotheses()`` (the config definitions), so a
        mislabeled fixture (S4 wrote ``universal``, evidence only entails ``specialized``) is RE-LABELED to
        ``specialized``. If ``depth_check`` merely read ``fb_depth`` back, the wrong label would survive.
  (ii)  ONE HOME, GATED ON THE NLI — ``verify_one_record`` is the only live caller of ``depth_check``, and it
        asks it ONLY when the factual path reached ``deberta-nli``. A mechanism-gate FAILURE or contaminated
        evidence must never run a depth NLI against destroyed characters.
  (iii) NO INSPECTION-ONLY ROUTE TO SERVING — the corrected ``depth`` reaches the store/checkpoint ONLY when
        ``depth_label`` is non-empty, and ``depth_label`` is set ONLY from ``depth_check``'s NLI return. An
        empty/absent verification therefore never overwrites S4's depth with a fabricated string, and a
        ``VerificationOutcome`` with no depth NLI emits NO ``depth`` cell at all.

READ-ONLY. It writes no store, no artifact and no receipt; every NLI touch is a stubbed, model-free control
(the same pattern ``scripts/check_verification_sequence.py`` uses), so it can prove the entailment wiring
without loading DeBERTa.

Exit: 0 = the depth label is entailment-checked and cannot reach serving by inspection only | 1 = a named fault.
"""
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path
from typing import Any

ROOT: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HOME_MODULE: str = "pipeline/verify_record.py"
DEFINITION_MODULE: str = "pipeline/stage5_verify.py"
#: This rail itself exercises ``depth_check`` in its controls; a read-only falsifier is not a second WRITER.
THIS_RAIL: str = "scripts/check_depth_verification.py"
SCAN_ROOTS: tuple[str, ...] = ("pipeline", "scripts")

#: The definition token that is UNIQUE to the ``specialized`` level (config/depth_classes.yaml). A held-out
#: mislabeled fixture re-labels toward this level ONLY IF the evidence entails it — the proof that the label
#: comes from entailment, not from reading the classifier's string back.
_SPECIALIZED_DEFINITION_TOKEN: str = "sub-specialty"


def _python_files() -> list[Path]:
    """Return every live .py file the census governs (pipeline/ + scripts/, no caches, no history)."""
    out: list[Path] = []
    for root in SCAN_ROOTS:
        for path in (ROOT / root).rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if "/__pycache__/" in rel:
                continue
            out.append(path)
    return sorted(out)


def _called_names(tree: ast.AST) -> set[str]:
    """Return the bare names this module CALLS (``f(...)`` and ``mod.f(...)`` both yield ``f``)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute):
            names.add(func.attr)
        elif isinstance(func, ast.Name):
            names.add(func.id)
    return names


def check_one_home() -> list[str]:
    """Claim (ii) census: no live module other than the home (or the definition/this rail) calls ``depth_check``."""
    faults: list[str] = []
    allowed = {HOME_MODULE, DEFINITION_MODULE, THIS_RAIL}
    for path in _python_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel in allowed:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        except SyntaxError as exc:  # C16: a file we cannot parse is a fault, never a silent skip
            faults.append(f"{rel}: cannot be parsed ({exc.msg} at line {exc.lineno})")
            continue
        if "depth_check" in _called_names(tree):
            faults.append(f"{rel}: calls depth_check() outside the ONE home (T-478/D-3647)")
    return faults


def check_depth_check_is_nli() -> list[str]:
    """Claim (i) static half: ``depth_check`` must call the NLI primitive and the definition hypotheses."""
    faults: list[str] = []
    src = (ROOT / DEFINITION_MODULE).read_text(encoding="utf-8")
    try:
        tree = ast.parse(src, filename=DEFINITION_MODULE)
    except SyntaxError as exc:
        return [f"{DEFINITION_MODULE}: cannot be parsed ({exc.msg})"]

    fn: ast.FunctionDef | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "depth_check":
            fn = node
            break
    if fn is None:
        return [f"{DEFINITION_MODULE}: depth_check is not defined — the verifier that must exist does not"]

    called = _called_names(fn)
    if "_nli_pair_scores" not in called:
        faults.append(
            "depth_check does not call _nli_pair_scores() — the depth label is NOT entailment-scored (inspection-only)"
        )
    if "depth_nli_hypotheses" not in called:
        faults.append(
            "depth_check does not call depth_nli_hypotheses() — its hypotheses are not the config definitions "
            "(the verifier could drift from the prompt)"
        )
    # NOTE: `fb_depth` IS legitimately called to seed the STARTING label of the ladder walk (and as the
    # fail-closed fallback when there is no model/evidence), so it is NOT a fault here — the VERDICT is the
    # NLI re-derivation, which the dynamic control proves (a mislabeled fixture is re-labeled). The inspection
    # defect is caught by the dynamic half (claim i), not by forbidding the seed read.
    return faults


def _install_depth_nli_stub():
    """Replace the model loader and the NLI primitive with a model-free, definition-grounded stub.

    The stub returns ENTAIL only for the hypothesis whose text carries the ``specialized`` definition token
    and NEUTRAL for every other level, so a held-out mislabeled fixture can only re-label to ``specialized`` —
    and only because the NLI said so, not because the classifier's string was read back.
    """
    from pipeline import stage5_verify

    orig_pair = stage5_verify._nli_pair_scores
    orig_load = stage5_verify._load_dual_encoders

    def stub_load():
        return object(), None  # non-None sentinel: depth_check proceeds to NLI

    def stub_pair(premise: str, hypothesis: str, *, raise_on_error: bool = False):
        if _SPECIALIZED_DEFINITION_TOKEN in hypothesis:
            return 0.90, 0.05, 0.05  # entail
        return 0.05, 0.90, 0.05  # neutral (no entail, no contra) — walk to the next level

    stage5_verify._nli_pair_scores = stub_pair
    stage5_verify._load_dual_encoders = stub_load

    def restore() -> None:
        stage5_verify._nli_pair_scores = orig_pair
        stage5_verify._load_dual_encoders = orig_load

    return restore


def _mislabeled_fixture() -> dict[str, Any]:
    """A HELD-OUT fixture: S4 mislabeled it ``universal``, but the evidence names a narrow sub-specialty."""
    return {
        "fb_id": "d" * 64,
        "name": "Depth Fixture",
        "definition": "A fixture whose depth label must be corrected by entailment, not trusted from S4.",
        "depth": "universal",  # the classifier's WRONG string
        "evidence_passages": [
            "This applies only inside a narrow sub-specialty of a named instrument technique; carrying it to "
            "another field requires re-derivation from that field's own corpus."
        ],
    }


def _outcome(depth_label: str):
    """A minimal, fully-populated VerificationOutcome — the depth-cell guards are what this rail falsifies."""
    from pipeline.verify_record import VerificationOutcome

    return VerificationOutcome(
        verification_results=[],
        fact_passed=True,
        fact_score=0.9,
        mech_passed=True,
        mech_score=1.0,
        enrich_passed=True,
        enrich_score=0.9,
        isor={"rating": "independent", "n_sources": 1},
        status="PASS",
        s5_reason="ENTAIL",
        confidence_score=0.5,
        needs_human_review=False,
        epistemic_status="grounded",
        practicality="high",
        verification_method="deberta-nli",
        verifier_model="stub",
        depth_label=depth_label,
    )


def check_entailment_controls() -> list[str]:
    """Claim (i)+(iii) dynamic half: a mislabeled fixture is re-labeled by entailment, and fail-closed holds."""
    faults: list[str] = []
    try:
        from pipeline import stage5_verify
        from pipeline.verify_record import verify_one_record
    except Exception as exc:  # noqa: BLE001 — an unimportable verifier IS the fault this rail reports
        return [f"cannot import depth verifier ({type(exc).__name__}: {exc})"]

    restore = _install_depth_nli_stub()
    try:
        # (i) entailment, not inspection: S4 wrote 'universal'; only 'specialized' entails → it must be re-labeled.
        label, score, detail, low = stage5_verify.depth_check(_mislabeled_fixture())
    finally:
        restore()
    if label != "specialized":
        faults.append(
            f"ENTAILMENT: a mislabeled fixture (depth=universal, evidence only entails specialized) "
            f"was NOT re-labeled — depth_check returned {label!r} (the classifier's string was inspected, not "
            f"the entailment)"
        )
    if low:
        faults.append(f"ENTAILMENT: the re-labeled depth {label!r} was marked low_confidence — a corrected label must be a real verdict")
    if score <= 0.0:
        faults.append("ENTAILMENT: the re-labeled depth carried no positive NLI score")

    # (iii-a) an empty verification must emit NO depth cell (no inspection-only route, no fabricated overwrite).
    empty = _outcome("")
    if "depth" in empty.store_cells():
        faults.append("ROUTE: a VerificationOutcome with empty depth_label still wrote a store 'depth' cell (empty overwrite)")
    if "depth" in empty.checkpoint_cells():
        faults.append("ROUTE: a VerificationOutcome with empty depth_label still wrote a checkpoint 'depth' cell")

    # (iii-b) a populated verification emits the corrected depth to BOTH faces (the served corpus reads the checkpoint).
    filled = _outcome("specialized")
    if filled.store_cells().get("depth") != "specialized":
        faults.append("ROUTE: store_cells() did not carry the corrected depth 'specialized'")
    if filled.checkpoint_cells().get("depth") != "specialized":
        faults.append("ROUTE: checkpoint_cells() did not carry the corrected depth 'specialized' (S6 would read S4's stale label)")

    # (ii) a failing mechanism gate must never run the depth NLI (destroyed evidence is never scored).
    depth_calls: list[dict[str, Any]] = []
    orig_depth_check = stage5_verify.depth_check

    def counting_depth_check(fb: dict) -> tuple[str, float, str, bool]:
        depth_calls.append(dict(fb))
        return "specialized", 0.9, "stub", False

    stage5_verify.depth_check = counting_depth_check
    orig_deberta = stage5_verify.deberta_check

    def stub_deberta(fb: dict) -> tuple[bool, float, str]:
        return True, 0.99, "ENTAIL"

    stage5_verify.deberta_check = stub_deberta
    try:
        short = verify_one_record(
            {
                "fb_id": "e" * 64,
                "name": "Depth Short",
                "definition": "A definition.",
                "mechanism": "Too short.",
                "evidence_passages": ["A passage long enough to be clean evidence."],
                "evidence_passages_shown": ["A passage long enough to be clean evidence."],
            }
        )
    finally:
        stage5_verify.depth_check = orig_depth_check
        stage5_verify.deberta_check = orig_deberta
    if depth_calls:
        faults.append(f"GATE: depth_check was ASKED {len(depth_calls)} time(s) after the mechanism gate already failed (D2506 ordering)")
    if short.depth_label:
        faults.append(f"GATE: a mechanism-gate FAILURE still produced depth_label {short.depth_label!r} (depth NLI must be gated on deberta-nli)")

    return faults


def selftest() -> int:
    """Known-answer controls: a mislabeled fixture is corrected by entailment, and inspection-only routes are dead."""
    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")

    # The held-out fixture must actually be mislabeled (so the control is a real falsifier, not a self-approval).
    check("fixture is mislabeled", _mislabeled_fixture()["depth"] == "universal", _mislabeled_fixture()["depth"])

    restore = _install_depth_nli_stub()
    try:
        from pipeline import stage5_verify

        label, score, detail, low = stage5_verify.depth_check(_mislabeled_fixture())
        check("mislabeled -> specialized", label == "specialized", f"got {label!r} ({detail})")
        check("corrected label is a verdict", not low, str(low))
        check("corrected label scored", score > 0.0, str(score))
    finally:
        restore()

    # Empty verification never writes a depth cell.
    check("empty depth -> no store cell", "depth" not in _outcome("").store_cells())
    check("empty depth -> no checkpoint cell", "depth" not in _outcome("").checkpoint_cells())
    check("filled depth -> store cell", _outcome("specialized").store_cells().get("depth") == "specialized")
    check("filled depth -> checkpoint cell", _outcome("specialized").checkpoint_cells().get("depth") == "specialized")

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print(
        "selftest ok (check_depth_verification): a mislabeled depth fixture is re-labeled by entailment "
        "(not inspection), an empty verification emits no depth cell, and a filled one reaches both faces"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true", help="known-answer controls only, no live-file census")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    files = _python_files()
    faults = check_one_home()
    faults += check_depth_check_is_nli()
    faults += check_entailment_controls()

    if faults:
        print(f"FAIL depth-verification (T-478): {len(faults)} fault(s) | scanned {len(files)} live .py file(s)")
        for fault in faults:
            print(f"  - {fault}")
        return 1
    print(
        "ok depth-verification (T-478): the depth label is entailment-checked (not inspected), depth_check has "
        f"ONE home gated on deberta-nli, and no inspection-only route reaches serving (scanned {len(files)} file(s))"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
