"""BUG-1345 control — every name the probe's `python -c` harness imports from `pipeline.*` must EXIST.

THE DEFECT. `pipeline/probe_run.py` builds a `python -c` script and imported `_process_cluster` into it from
`pipeline.stage2_extract`. That name is a CLOSURE inside `run_stage2` — module-level nothing — so every probe
run died at the import line with `ImportError: cannot import name '_process_cluster'` before it read one
cluster. Nothing caught it: no test, no ladder line, no rail ever executes the harness body, so the failure
was invisible until someone ran a probe by hand.

THE CONTROL IS A RESOLUTION, NOT A GREP. It reads the harness SOURCE out of probe_run.py (the f-string that
becomes the `-c` body), parses its `from pipeline... import ...` lines, and resolves every name against the
real module. A name that exists only as a local, a closure or a typo fails here, at test time, for free.

Two guards keep it from being a control that cannot fail: one asserts the parser actually found imports (a
vacuous control reports success), and one asserts the pre-fix name is STILL absent at module level — that is
the direction that would have fired on the pre-fix text.
"""

from __future__ import annotations

import importlib
import re
import subprocess
from pathlib import Path

import pytest

from pipeline.probe_run import require_stage_ok

SOURCE: Path = Path(__file__).resolve().parents[1] / "pipeline" / "probe_run.py"
HARNESS_START: str = '[sys.executable, "-c", f"""'
HARNESS_END: str = '"""],'
IMPORT_LINE: re.Pattern[str] = re.compile(r"^from (pipeline[\w.]*) import (.+)$", re.MULTILINE)


def harness_body() -> str:
    """The `-c` script text, read from the file that builds it (never re-typed here)."""
    text: str = SOURCE.read_text(encoding="utf-8")
    start: int = text.index(HARNESS_START) + len(HARNESS_START)
    end: int = text.index(HARNESS_END, start)
    return text[start:end]


def harness_imports() -> list[tuple[str, list[str]]]:
    """(module, [name, ...]) for every `from pipeline... import ...` line in the harness body."""
    found: list[tuple[str, list[str]]] = []
    for match in IMPORT_LINE.finditer(harness_body()):
        names: list[str] = [name.strip() for name in match.group(2).split(",") if name.strip()]
        found.append((match.group(1), names))
    return found


def test_the_parser_actually_finds_the_harness_imports() -> None:
    """A control that matches nothing always passes — this makes that impossible."""
    imports: list[tuple[str, list[str]]] = harness_imports()
    assert len(imports) >= 3, f"expected the harness's pipeline imports, parsed {imports}"
    assert any(module == "pipeline.stage2_extract" for module, _ in imports), imports


def test_every_name_the_harness_imports_resolves_at_module_level() -> None:
    """THE control: a closure or a typo in the harness import list fails HERE, not on the next probe run."""
    missing: list[str] = []
    for module, names in harness_imports():
        resolved = importlib.import_module(module)
        for name in names:
            if not hasattr(resolved, name):
                missing.append(f"{module}.{name}")
    assert missing == [], (
        "the probe harness imports name(s) that do not exist at module level — every probe run would die on "
        f"ImportError (BUG-1345): {missing}"
    )


def test_the_pre_fix_name_is_still_absent_so_this_control_would_have_fired() -> None:
    """The both-directions half: `_process_cluster` is a closure, so the pre-fix import line MUST fail."""
    stage2 = importlib.import_module("pipeline.stage2_extract")
    assert not hasattr(stage2, "_process_cluster"), (
        "_process_cluster now exists at module level — if that is deliberate, re-check whether the harness "
        "should import it rather than this control being loosened"
    )


# ── BUG-1345's second half: a failed CHILD must not be read as an empty result ──────────────────────
# Raised by the R5 review of the first fix: every stage runs as a `python -c` child and `returncode` was
# never read, so the very failure this bug produced (a child dying on its first import) reached the caller
# as an empty checkpoint and a zero count.
def _completed(returncode: int, stderr: str = "") -> subprocess.CompletedProcess[str]:
    """A fake CompletedProcess — no process is spawned, so the control is pure."""
    return subprocess.CompletedProcess(args=["python", "-c", "…"], returncode=returncode,
                                       stdout="", stderr=stderr)


def test_a_zero_exit_is_accepted_silently() -> None:
    assert require_stage_ok("S2", _completed(0)) is None


def test_a_nonzero_exit_RAISES_and_names_the_code_and_the_childs_last_line() -> None:
    with pytest.raises(RuntimeError) as excinfo:
        require_stage_ok("S2", _completed(1, "noise\nImportError: cannot import name '_process_cluster'\n"))
    message = str(excinfo.value)
    assert message.startswith("S2 subprocess exited 1:")
    assert "ImportError: cannot import name '_process_cluster'" in message, message


def test_a_nonzero_exit_with_NO_stderr_still_names_the_absence() -> None:
    """The child that dies before it can speak is the case that hid BUG-1345 for weeks."""
    with pytest.raises(RuntimeError) as excinfo:
        require_stage_ok("S5", _completed(2))
    assert "exited 2" in str(excinfo.value)
    assert "wrote nothing to stderr" in str(excinfo.value)


def test_every_stage_call_site_checks_its_childs_exit_code() -> None:
    """A helper nothing calls is a comment: each of S2/S4/S5 must invoke it on its own result."""
    text: str = SOURCE.read_text(encoding="utf-8")
    for stage in ("S2", "S4", "S5"):
        assert f'require_stage_ok("{stage}", result)' in text, f"{stage} does not check its child's exit code"
    assert text.count("subprocess.run(") == text.count('require_stage_ok("'), (
        "every subprocess.run in this module must be followed by an exit-code check"
    )
