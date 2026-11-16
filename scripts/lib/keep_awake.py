#!/usr/bin/env python3
"""ONE KEEP-AWAKE READER for every act that runs longer than an idle-sleep timer (BUG-1526, D-3313).

WHY THIS FILE EXISTS, IN THE OWNER'S OWN WORDS. A 20-minute measurement was killed by the machine sleeping through
it, and the question asked was: "why is it not codified that long sessions are automatically caffeinated?" The
answer on 2026-11-16 was that it IS codified — `config/rail_registry.yaml#keep_awake` declares `caffeinate -dimsu -w
<pid>` — but only TWO readers existed and neither of them was the act that ran longest:

  * `scripts/run_ladder.py#power_assertion`  — the whole-set scan (730-1,218 s), the original D-3313 case;
  * `pipeline/probe_run.py` / `pipeline/run_diagnostic.py` — two hand-rolled copies with their own flags.

`tools/model_eval_suite.py` (a 48-item reviewer gate is ~500 s and a re-bench 1,142-1,288 s) held nothing. So the
declaration was right, the coverage was not, and the failure cost a whole sitting: an interrupted run is not a
shorter run, it is a run whose remaining rows resume against a clock, an engine and a worktree that all moved —
the D-3273 shape (a verdict with a hole in it that the receipt cannot see).

WHAT THIS MODULE IS NOT. It is not a second declaration home (C12/D-3034): the command, the flags and the wait
flag are READ from `config/rail_registry.yaml#keep_awake`, and an absent block is reported as a NOTE rather than
filled with a default — an assertion nobody declared is not one this module may claim. `scripts/run_ladder.py`
still carries its own function over the same block; that is a duplicated READER, not a duplicated fact, and it is
named here as debt (T-451) rather than silently tolerated or half-consolidated during a crash recovery.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent.parent
REGISTRY = ROOT / "config" / "rail_registry.yaml"


def declaration(path: Path | None = None) -> dict[str, Any]:
    """Read `keep_awake` from the ONE declared home; an unreadable or absent block is {} and never a default.

    Raises:
        RuntimeError: the registry exists but cannot be parsed — a silent {} would report "no assertion" for a
            file that merely had a typo, which is the C16 silent-error shape.
    """
    target = path or REGISTRY
    if not target.is_file():
        return {}
    try:
        import yaml  # lazy at import time, required at the act (C12 keeps the switch in config)
    except ImportError as exc:
        # MEASURED 2026-11-16, the same morning this file was written: a fresh shell after a logout resolved
        # `python3` to /usr/bin/python3 (framework 3.12, no pyyaml) instead of the DECLARED
        # config/pipeline_config.yaml#run.python_bin (/Users/barn/miniforge3/bin/python3, BUG-607). The first draft
        # of this function answered `{}` on that ImportError, i.e. it reported "no keep-awake declared" for a
        # registry that declares one - the C16 silent-error shape, in the very module written to stop a silent
        # degradation. An unimportable yaml is a FAULT about the INTERPRETER, never an absent declaration.
        raise RuntimeError("keep_awake cannot read its declaration: this interpreter cannot import yaml ("
                           + type(exc).__name__ + "). Run the DECLARED interpreter "
                           "(config/pipeline_config.yaml#run.python_bin) rather than a bare `python3` (BUG-607)."
                           ) from exc
    try:
        doc = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - re-raised with its home named
        raise RuntimeError("keep_awake unreadable at " + str(target) + ": " + type(exc).__name__ + " "
                           + str(exc)[:120]) from exc
    block = doc.get("keep_awake")
    return block if isinstance(block, dict) else {}


def hold(absence: str = "note", registry: Path | None = None) -> tuple[object | None, str]:
    """Hold the machine awake for as long as THIS process lives; return (handle, the line to print).

    The release is the child's own `-w <pid>` binding, so the assertion CANNOT outlive the act even if the act is
    killed (MEASURED 2026-11-04: a killed tree does not run its `finally`). `release()` is therefore
    belt-and-braces, not the mechanism.

    Args:
        absence: "note" (loud, not fatal) or "fatal" (refuse to start) when the declaration names no command.
        registry: test seam; defaults to the declared home.

    Returns:
        (handle, message). handle is a live child or None; message is never empty.
    """
    block = declaration(registry)
    command = str(block.get("command") or "")
    flags = [str(f) for f in (block.get("flags") or [])]
    wait_flag = str(block.get("wait_flag") or "")
    if not command or not flags or not wait_flag:
        if absence == "fatal":
            return None, ("FAIL-CLOSED (C16): this act may be SUSPENDED by idle sleep and "
                          "config/rail_registry.yaml#keep_awake declares no command/flags/wait_flag (D-3313)")
        return None, ("note: NO power assertion held - config/rail_registry.yaml#keep_awake declares none, so an "
                      "idle sleep could suspend this act mid-verdict (D-3313/BUG-1526)")
    argv = [command, *flags, wait_flag, str(os.getpid())]
    try:
        handle = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError as exc:
        return None, ("note: " + command + " could not start (" + type(exc).__name__ + ") - this act holds NO power "
                      "assertion, so an idle sleep could suspend it mid-verdict (D-3313/BUG-1526)")
    return handle, ("power assertion HELD (" + " ".join(argv) + ") - this act cannot be suspended by idle sleep "
                    "(D-3313/BUG-1526)")


def release(handle: object | None) -> None:
    """End the assertion; a handle that is already gone is not an error (the act still ran)."""
    if handle is None:
        return
    try:
        handle.terminate()  # type: ignore[attr-defined]
    except OSError:
        return


def _selftest() -> int:
    """Known answers in BOTH directions: a declaration that holds, one that degrades, one that must refuse."""
    import tempfile

    ok = 0
    bad = 0

    def check(label: str, got: Any, want: Any) -> None:
        nonlocal ok, bad
        if got == want:
            ok += 1
            print("  ok   " + label)
        else:
            bad += 1
            print("  FAIL " + label + ": got " + repr(got) + " want " + repr(want))

    with tempfile.TemporaryDirectory() as td:
        base = Path(td)
        full = base / "full.yaml"
        full.write_text("keep_awake:\n  command: /bin/sleep\n  flags: ['0']\n  wait_flag: '-w'\n",
                        encoding="utf-8")
        bare = base / "bare.yaml"
        bare.write_text("ladder: justfile\n", encoding="utf-8")
        broken = base / "broken.yaml"
        broken.write_text("keep_awake: [unclosed\n", encoding="utf-8")

        handle, message = hold(registry=full)
        check("a declared command is HELD", handle is not None, True)
        check("the assertion is bound to THIS pid with the declared wait_flag",
              str(os.getpid()) in message and " -w " in message, True)
        release(handle)
        release(handle)  # idempotent: a second release is not an error

        handle_none, note = hold(registry=bare)
        check("an absent block holds NOTHING", handle_none is None, True)
        check("an absent block is LOUD, never silent", "NO power assertion held" in note, True)
        handle_fatal, fatal = hold(absence="fatal", registry=bare)
        check("a declared FATAL absence refuses", "FAIL-CLOSED" in fatal and handle_fatal is None, True)

        raised = False
        try:
            hold(registry=broken)
        except RuntimeError:
            raised = True
        check("an unparseable registry RAISES rather than reading as 'none declared' (C16)", raised, True)

    live = declaration()
    check("the LIVE registry declares a keep-awake command (the wiring is not decorative)",
          bool(live.get("command")) and bool(live.get("flags")) and bool(live.get("wait_flag")), True)
    print("keep_awake selftest: " + str(ok) + " ok, " + str(bad) + " FAIL")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(_selftest() if "--selftest" in sys.argv else 0)
