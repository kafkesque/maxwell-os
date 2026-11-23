#!/usr/bin/env python3
"""check_config_audit.py — the C12 SHRINK-ONLY CEILING at the COMMIT BOUNDARY (BUG-1674).

WHY THIS WRAPPER EXISTS. `pipeline/config_audit.py --check-unchecked --strict` is the instrument that measures
the C12 shrink-only ceiling (config/pipeline_config.yaml#config_audit.unchecked_hardcoded: ceiling 0, direction
shrink_only). It ran on the ladder (justfile health/health-deep/audit) but NOT in the commit boundary, so a
commit that introduced a new hardcoded value breached ceiling 0 while `scripts/preflight_commit.py` stayed green
— the instrument was RED and the commit boundary never read it. The boundary's population is declared in
config/rail_registry.yaml#commit_boundary.must_contain, and config/rail_mutations.yaml#coverage.boundary_join
REFUSES any must_contain line that does not name a `scripts/*.py` script (D-2679), so the pipeline instrument
cannot join the boundary directly. This thin wrapper forwards the strict check and propagates its exit code.

THE CONTRACT (deliberately narrow, so a green reading means something):
  * the ONLY rule this wrapper adds over the instrument it forwards is the FORWARD ITSELF: a non-zero instrument
    exit is a non-zero wrapper exit, never softened, never re-derived from the ceiling (that is the instrument's
    own judgement, and re-deriving it here would be a second home — C12);
  * `--strict` is part of the forward's identity, not a config knob: the whole point of the boundary is that it
    always REFUSES a breach, so making the teeth configurable would be the BUG-1674 gap one layer down.

WHAT THIS RAIL DOES NOT DO. It does not re-implement the drift audit, does not rewrite the ceiling, and does not
run the instrument's own known-answer controls — those run on the ladder (`pipeline/config_audit.py --selftest`).
Its subject is the PROPAGATION, which is the exact thing that was missing.

usage: python3 scripts/check_config_audit.py [--selftest]
exit:  0 ceiling satisfied | 1 breach (or a failed known-answer control) | 2 the instrument could not run
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INSTRUMENT = PROJECT_ROOT / "pipeline" / "config_audit.py"

#: The flags that turn the instrument's REPORT into a REFUSAL. `--strict` is the teeth: without it the instrument
#: prints the breach and exits 0, so a commit introducing a hardcode would land green — the BUG-1674 shape. The
#: flag is a fixed part of the rail's identity (a commit boundary must always refuse), never a config knob (C12).
STRICT_FLAGS: tuple[str, ...] = ("--check-unchecked", "--strict")


def forward_rc(instrument_rc: int) -> int:
    """The whole of this rail's teeth: a RED instrument is a RED wrapper, never softened.

    This is the one line the mutation gate mutates (config/rail_mutations.yaml#mutations,
    id `a_nonzero_instrument_exit_must_propagate`): swallowing a breach is the exact BUG-1674 shape, where the
    instrument was RED while the commit boundary stayed green.
    """
    return 0 if instrument_rc == 0 else instrument_rc


def _selftest() -> int:
    """Known-answer controls for the one rule this wrapper adds over the instrument it forwards.

    The instrument has its OWN two-sided controls for the C12 ceiling, run on the ladder. This wrapper's subject
    is the FORWARD, so these controls are hermetic (they touch nothing outside this module) and prove the three
    directions that make the forward a refusal rather than a report.
    """
    failures = 0
    if forward_rc(1) == 0:
        print("FAIL a non-zero instrument exit must propagate (the wrapper must not swallow a breach)")
        failures += 1
    if forward_rc(0) != 0:
        print("FAIL a clean instrument exit must stay clean (the wrapper must not refuse a green tree)")
        failures += 1
    if "--strict" not in STRICT_FLAGS:
        print("FAIL the wrapper must forward --strict (without it the instrument reports a breach but exits 0)")
        failures += 1
    print("check-config-audit controls: " + str(3 - failures) + "/3 known-answer control(s) fire")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    """CLI: --selftest (hermetic controls) | default (forward the strict check and propagate its exit code)."""
    parser = argparse.ArgumentParser(description="the C12 shrink-only ceiling at the commit boundary (BUG-1674)")
    parser.add_argument("--selftest", action="store_true",
                        help="run the wrapper's own known-answer controls (hermetic: no instrument access)")
    args = parser.parse_args(argv)
    if args.selftest:
        return _selftest()
    try:
        completed = subprocess.run([sys.executable, str(INSTRUMENT), *STRICT_FLAGS])
    except OSError as exc:
        print(f"FATAL: could not run the instrument {INSTRUMENT}: {exc} — a commit boundary that cannot reach "
              f"its gate must not report green (C16)")
        return 2
    return forward_rc(completed.returncode)


if __name__ == "__main__":
    sys.exit(main())
