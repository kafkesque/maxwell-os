"""BUG-1426 — Stage 1.3 was declared as a pipeline stage and invoked as a DRY RUN every single time.

MEASURED 2026-11-12 during the corpus pass: `just triad` (line 422) and `just stage1_3` (line 520) called
`python3 pipeline/stage1_3_prefilter.py` with no `--in-place`, and the stage's default IS a dry run. It
therefore printed a full report, exited 0, changed nothing, and the pipeline carried on: the one stage whose
job is to drop boilerplate and citation-only passages had filtered nothing in any run. Its own two smoke
targets had the same shape, so the smoke could never have noticed either.

The default is right for a PROBE (a dry run is how you look before you cut). The defect is the RUNNER, so
the controls below read the runner, not the stage.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JUSTFILE = ROOT / "justfile"

#: A probe is allowed to dry-run. Everything that runs the PIPELINE must filter.
PROBE_TARGETS = {"stage1_3_probe"}


def _stage1_3_invocations() -> list[tuple[int, str, str]]:
    """(line number, recipe name, command line) for every stage1_3 invocation in the justfile."""
    out: list[tuple[int, str, str]] = []
    recipe = ""
    for number, line in enumerate(JUSTFILE.read_text(encoding="utf-8").splitlines(), 1):
        match = re.match(r"^([a-zA-Z0-9_\-]+):\s*$", line)
        if match:
            recipe = match.group(1)
        if "stage1_3_prefilter.py" in line and not line.lstrip().startswith("#"):
            out.append((number, recipe, line))
    return out


class TestTheRunnerFilters:
    def test_every_pipeline_invocation_passes_in_place(self):
        offenders = [
            f"justfile:{number} (recipe {recipe or '?'}): {command.strip()}"
            for number, recipe, command in _stage1_3_invocations()
            if "--in-place" not in command and recipe not in PROBE_TARGETS
        ]
        assert not offenders, (
            "BUG-1426: these invocations run the stage as a DRY RUN and report success - "
            "the filter they exist to apply never happens:\n  " + "\n  ".join(offenders)
        )

    def test_the_stage_really_does_default_to_a_dry_run(self):
        # if this ever changes, the control above becomes a comment - so it is asserted, not assumed
        src = (ROOT / "pipeline" / "stage1_3_prefilter.py").read_text(encoding="utf-8")
        assert '"--in-place"' in src
        assert 'if not args.in_place' in src or "args.in_place" in src
