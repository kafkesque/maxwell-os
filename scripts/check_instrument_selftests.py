#!/usr/bin/env python3
"""check_instrument_selftests.py — RUN every declared instrument's own `--selftest` (D-3613 clause 1).

WHY THIS IS A RAIL AND NOT A REVIEW STEP. MEASURED 2026-11-21: three instruments were each validated on the
easiest negative available, and each failed the hard one — the 7-word shingle scored a TRUE duplicate 0.557
(base64 blobs), vocabulary Jaccard left the same-work floor (0.249) ABOVE the different-work ceiling (0.375),
and sentence containment scored a same edition 0.011. Every one of them "had been validated". A rule enforced by
attention was measured failing three times in one session, so the rule is enforced by a rail instead: an
instrument may be cited in a decision only if it ships `--selftest` and that selftest PRINTS both a
known-positive and the hardest realistic negative. This script does not re-implement a single control — it
witnesses the instrument's own verdict, which is the only way a control can be trusted to test the code that
ships rather than a copy of it (D-3136: one home for the rule).

WHAT FAILS:
  · the declared command is missing or is not runnable                      (the instrument cannot prove itself)
  · the selftest exits non-zero                                            (the instrument says it is broken)
  · the known-positive label is absent from the output                     (no real-corpus control)
  · the hard-negative label is absent from the output                      (only the easy negative was tested)
  · the two labels are the SAME string                                     (one control posing as two)
  · an entry carries no `known_limits`                                     (an instrument with no stated blind spot)
  · an entry carries no `measures:` / `does_not_measure:`                  (D-3614 clause 5: an instrument that never
                                                                           says which question it leaves UNASKED)
  · `measures:` and `does_not_measure:` are the same string                (the ceremony the field exists to prevent)
  · `config/instruments.yaml` is missing or unparsable                      (C12: the population has one home)

Exit 0 = every declared instrument proved itself on both controls; non-zero = a citation is unsupported.

USAGE
  python3 scripts/check_instrument_selftests.py            # run the rail
  python3 scripts/check_instrument_selftests.py --selftest # the rail's own known-answer controls
"""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DECLARATION = ROOT / "config" / "instruments.yaml"
TIMEOUT_SECS = 300


def _load() -> dict:
    import yaml

    if not DECLARATION.exists():
        raise SystemExit(
            f"FAIL-CLOSED: {DECLARATION.relative_to(ROOT)} is absent — the instrument population has ONE home "
            "(C12) and an unreadable home is not an empty population"
        )
    return yaml.safe_load(DECLARATION.read_text(encoding="utf-8")) or {}


def _python_bin() -> str:
    """The interpreter pin `run.python_bin`, proved by scripts/resolve_python.sh (BUG-1000 / D-3145).

    WHY NOT A BARE `python3`. This rail's first live run FAILED all three instruments for a reason that had
    nothing to do with the instruments: the `python3` inherited from PATH was 3.9, which can import neither
    numpy nor yaml (measured: ``No module named 'numpy'``, ``cannot import name 'UTC'``). That is BUG-1000's
    class exactly — a bare interpreter NAME resolved by PATH ORDER — and the repair is the repository's own
    single reader rather than a second copy of the pin in this file (C12/C12c).
    """
    proc = subprocess.run(  # noqa: S603 - the repository's own resolver, not user input
        ["sh", str(ROOT / "scripts" / "resolve_python.sh")],
        cwd=str(ROOT), capture_output=True, text=True, check=False,
    )
    if proc.returncode != 0:
        raise SystemExit(
            "FAIL-CLOSED: scripts/resolve_python.sh refused the interpreter pin — an instrument run on the "
            "WRONG interpreter reports the INSTRUMENT broken (BUG-1000). Fix the pin, never the verdict.\n"
            + (proc.stdout or "") + (proc.stderr or "")
        )
    return proc.stdout.strip()


def _honour_pin(cmd: list[str]) -> list[str]:
    """Replace a leading bare `python3` with the declared interpreter (the file stays portable, C26)."""
    if cmd and Path(cmd[0]).name == "python3":
        return [_python_bin(), *cmd[1:]]
    return list(cmd)


def _run(cmd: list[str], timeout: int = TIMEOUT_SECS) -> tuple[int, str]:
    """Run one declared command and return (exit code, combined output). Never raises on a bad command."""
    try:
        proc = subprocess.run(  # noqa: S603 - the command is declared in config, not user input
            cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout, check=False
        )
    except FileNotFoundError:
        return 127, f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout}s"
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def instrument_faults(doc: dict, runner=_run) -> tuple[list[str], list[str]]:
    """Every fault in the declared population, plus the prose lines that report each admitted instrument.

    Pure apart from the injected `runner`, so the rail's own controls can substitute a fake instrument and
    prove BOTH directions: an entry missing its hard negative must fire, and a correct entry must not.
    """
    faults: list[str] = []
    notes: list[str] = []
    entries = doc.get("instruments")
    if not isinstance(entries, list) or not entries:
        faults.append("config/instruments.yaml declares no instruments — an empty population cannot be cited")
        return faults, notes
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            faults.append("an `instruments:` entry is not a mapping")
            continue
        ident = str(entry.get("id") or "").strip()
        if not ident:
            faults.append("an `instruments:` entry carries no id")
            continue
        if ident in seen:
            faults.append(f"{ident}: declared TWICE — one instrument, one entry")
            continue
        seen.add(ident)
        pos = str(entry.get("known_positive_label") or "").strip()
        neg = str(entry.get("hard_negative_label") or "").strip()
        if not pos:
            faults.append(f"{ident}: no `known_positive_label` — the instrument may be cited without a real-corpus control")
        if not neg:
            faults.append(f"{ident}: no `hard_negative_label` — the rule exists because the EASY negative was measured passing while the hard one failed")
        if pos and pos == neg:
            faults.append(f"{ident}: the known-positive and hard-negative labels are the same string ({pos!r}) — one control posing as two")
        if not str(entry.get("known_limits") or "").strip():
            faults.append(f"{ident}: no `known_limits` — an instrument admitted without its blind spot written down will be read as covering everything")
        # D-3614 clause 5 (owner's "test it, then codify"): MEASURED 2026-11-22, two false greens in one night and
        # BOTH from an instrument answering a question adjacent to the one that mattered (run_pointer counted rows;
        # preflight counted records while 28 sat in the wrong population). So the joint is a DECLARATION pair.
        measures = str(entry.get("measures") or "").strip()
        not_measures = str(entry.get("does_not_measure") or "").strip()
        if not measures:
            faults.append(f"{ident}: no `measures:` — an instrument that never states WHICH quantity it reduces cannot be cited for one")
        if not not_measures:
            faults.append(f"{ident}: no `does_not_measure:` — a green tick from an instrument whose UNASKED question is unstated is the 2026-11-22 false green (D-3614 clause 5)")
        if measures and measures == not_measures:
            faults.append(f"{ident}: `measures:` and `does_not_measure:` are the same string — a declaration that answers its own negation is ceremony, not a joint")
        cmd = entry.get("command")
        if isinstance(cmd, str):
            cmd = shlex.split(cmd)
        if not isinstance(cmd, list) or not cmd:
            faults.append(f"{ident}: no runnable `command`")
            continue
        code, out = runner(_honour_pin([str(c) for c in cmd]))
        if code != 0:
            detail = out.strip().splitlines()[-1] if out.strip() else "no output"
            faults.append(f"{ident}: selftest exited {code} ({detail[:160]}) — the instrument says it is broken, so it may not be cited")
            continue
        missing = [label for label in (pos, neg) if label and label not in out]
        if missing:
            faults.append(
                f"{ident}: selftest PASSED but printed no {('known-positive', 'hard-negative')[missing[0] == neg]} "
                f"label {missing!r} — a green run that never shows the control it is being trusted for is not evidence"
            )
            continue
        notes.append(f"{ident}: known-positive {pos!r} + hard-negative {neg!r} both printed ({' '.join(cmd)})")
    return faults, notes


def check() -> int:
    doc = _load()
    faults, notes = instrument_faults(doc)
    entries = doc.get("instruments") or []
    print(f"instrument class: {len(entries)} declared instrument(s), rule = {str(doc.get('decision') or '?')}")
    for note in notes:
        print(f"  ok {note}")
    for fault in faults:
        print(f"  !! {fault}")
    if faults:
        print(f"FAIL instrument-class: {len(faults)} fault(s) — an instrument that cannot show its hard negative may not be cited (D-3613)")
        return 1
    print("ok instrument-class: every declared instrument exits 0 and prints BOTH its known-positive and its hardest realistic negative")
    return 0


# ── the rail's own controls: both directions, including the exact shape it exists to catch ──────────────────
def _fake(out: str, code: int = 0):
    return lambda cmd: (code, out)


def selftest() -> int:
    good = {
        "instruments": [
            {
                "id": "inst-good",
                "command": ["true"],
                "known_positive_label": "same-work",
                "hard_negative_label": "companion",
                "known_limits": "stated",
                "measures": "whether two files are one work",
                "does_not_measure": "which copy is the better keeper",
            }
        ]
    }
    controls: list[tuple[str, bool, str]] = []

    faults, _ = instrument_faults(good, runner=_fake("ok selftest: 6/6 (same-work est=1.0, companion est=0.35)"))
    controls.append(("known positive: a green run naming BOTH controls is admitted", not faults, str(faults)))

    faults, _ = instrument_faults(good, runner=_fake("ok selftest: 5/5 (same-work est=1.000, distinct est=0.000)"))
    controls.append((
        "hard negative: a green run that never prints its HARD negative is refused (the 2026-11-21 defect)",
        any("hard-negative" in f or "hard negative" in f for f in faults),
        str(faults),
    ))

    faults, _ = instrument_faults(good, runner=_fake("FAIL selftest: breakdown", code=2))
    controls.append(("a non-zero selftest is refused even though the words appear", any("exited 2" in f for f in faults), str(faults)))

    no_limits = {"instruments": [{k: v for k, v in good["instruments"][0].items() if k != "known_limits"}]}
    faults, _ = instrument_faults(no_limits, runner=_fake("same-work companion"))
    controls.append(("an entry with no declared `known_limits` is refused", any("known_limits" in f for f in faults), str(faults)))

    same = {"instruments": [{**good["instruments"][0], "hard_negative_label": "same-work"}]}
    faults, _ = instrument_faults(same, runner=_fake("same-work"))
    controls.append(("one label posing as two controls is refused", any("same string" in f for f in faults), str(faults)))

    # ── D-3614 clause 5: the measures/does_not_measure joint (codified from the 2026-11-22 false greens) ──────
    blind = {"instruments": [{k: v for k, v in good["instruments"][0].items() if k != "does_not_measure"}]}
    faults, _ = instrument_faults(blind, runner=_fake("same-work companion"))
    controls.append((
        "D-3614 clause 5: a green run whose instrument never states its UNASKED question is refused",
        any("does_not_measure" in f for f in faults),
        str(faults),
    ))

    ceremony = {"instruments": [{**good["instruments"][0], "does_not_measure": "whether two files are one work"}]}
    faults, _ = instrument_faults(ceremony, runner=_fake("same-work companion"))
    controls.append((
        "D-3614 clause 5: `measures:` restating `does_not_measure:` is refused (a declaration that answers its own negation)",
        any("same string" in f for f in faults),
        str(faults),
    ))

    empty = {"instruments": []}
    faults, _ = instrument_faults(empty, runner=_fake(""))
    controls.append(("an EMPTY population is refused, never read as 'nothing to check'", bool(faults), str(faults)))

    ok = 0
    for label, passed, detail in controls:
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
        if not passed:
            print(f"      rail said: {detail}")
        ok += 1 if passed else 0
    print(f"{ok}/{len(controls)} instrument-class controls")
    return 0 if ok == len(controls) else 1


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    return check()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
