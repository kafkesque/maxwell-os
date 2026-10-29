"""retry_guard.py — the ONE derivation of a bounded caller-side re-issue: a turn whose owed tool call the ENGINE's
own parser ate (BUG-951 symptom 2 / BUG-1079 attribution) is re-asked, with a nudge that names the missing call, up
to a per-call ceiling and a run budget (T-217 / T-215 limb 2, D-3201).

WHY THIS IS A MODULE AND NOT THREE LITERALS IN EACH CALLER. MEASURED 2026-10-27:
`scripts/harmony_red_loop.py` carried `RETRY_CEILING = 2`, `RETRY_BUDGET = 12` and a `RETRY_NUDGE` literal - the
guard's whole shape - as module constants. A bound that lives in a constant is a bound no decision can move without
editing code (C12), and a nudge that lives in a literal is a re-ask no second caller can share without COPYING it
(C19 drift). The same shape was wanted by `scripts/measure_subagent_loop.py` (the shared engine witness that already
owns the byte window the guard reads), but that file is OVER the R5 deep-tier source cap and cannot be edited without
T-221's split - so the bound could not reach the caller that needed it. Paid twice because the shape lived INSIDE a
fixture.

So the bound lives here, once (C12/D-2642): `retry_ceiling` (per owed call) and `retry_budget` (per run), read from
their declared home `config/agent_context.yaml#turn_budget.retry_guard`, plus the `nudge` (the re-ask's body, which
must DIFFER from the failed attempt because R7 pins temperature 0.0 and a byte-identical re-issue is a deterministic
replay - measured 2026-10-27: 6 identical re-issues recovered 0 of 3) and the `wall_cost` note (the repair's extra
wall seconds are recorded against the ratified per_turn_budget_s - a repair reported as a clean turn is the D-3201
decision 3 drift).

WHAT THIS IS NOT. It is not a caller and not a verdict: it never issues a request, never reads the engine log, and
never classifies a turn. It only answers "may THIS lost call be re-issued, and with what words" - the detection
(`engine_parse_error` from the engine's own byte window) and the attribution remain in the caller
(`scripts/harmony_red_loop.py` inherits them from `scripts/measure_subagent_loop.py`). A green retry is a REPAIR,
never engine health: the parser still refuses headers.
"""
from __future__ import annotations

import pathlib
from typing import Any

REPO = pathlib.Path(__file__).resolve().parents[2]
CONFIG = REPO / "config/agent_context.yaml"


def config() -> dict[str, Any]:
    """The declared home of the retry bounds, loaded here so a caller cannot pass the WRONG config.

    Same shape as `transport_wall.config()`: the home lives here and the readers take only what they need, so a
    caller that loads `config/engine.yaml` for host/port cannot hand an ENGINE config to a reader looking for
    `turn_budget.retry_guard` (the fail-closed branch would fire for the wrong reason - BUG-1088's shape).
    """
    import yaml
    if not CONFIG.is_file():
        raise SystemExit(f"FATAL: {CONFIG.relative_to(REPO)} is absent - the retry bounds have no home to read "
                         f"(C12/C16)")
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}


def _block(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    return ((cfg if cfg is not None else config()).get("turn_budget") or {}).get("retry_guard") or {}


def bounds(cfg: dict[str, Any] | None = None) -> tuple[int, int]:
    """`(retry_ceiling, retry_budget)` from the declared home, FAIL-CLOSED: the guard must not invent a bound (C12/C16).

    The inequality `1 <= ceiling <= budget` is the part that cannot live in config: a config edit may change either
    number, and this refuses a ceiling of zero (a guard that can never re-issue is not a guard) or a budget below
    the ceiling (a run budget the per-call ceiling can never reach makes the ceiling a dead declaration - the
    two-fold headroom comment in config records the measured ~1-in-5 loss that set 12 against 2).
    """
    block = _block(cfg)
    ceiling = block.get("retry_ceiling")
    budget = block.get("retry_budget")
    if isinstance(ceiling, bool) or isinstance(budget, bool) or not isinstance(ceiling, int) or not isinstance(budget, int):
        raise SystemExit(f"FATAL: config/agent_context.yaml#turn_budget.retry_guard bounds must be integers, got "
                         f"{ceiling!r} and {budget!r} - a bound derived from a non-count is not derived (C12/C16)")
    if not (1 <= ceiling <= budget):
        raise SystemExit(f"FATAL: retry bounds (ceiling={ceiling}, budget={budget}) violate 1 <= ceiling <= budget - "
                         f"a zero ceiling is a guard that cannot re-issue, and a budget below the ceiling makes the "
                         f"ceiling unreachable (C12)")
    return ceiling, budget


def nudge(cfg: dict[str, Any] | None = None) -> str:
    """The re-issue's BODY from the declared home, FAIL-CLOSED - and it must NAME the missing call.

    Load-bearing rather than polite: at temperature=0.0 (R7) an identical prompt is an identical replay, so a retry
    that repeats the request byte-for-byte recovers NOTHING (measured 2026-10-27: 0 of 6 re-issues recovered 0 of 3
    lost calls for 100.9 s). The nudge is the smallest prompt change that can change the generation, and it carries
    the `{tool}` placeholder the caller formats with the owed tool's name - so the read refuses a body that lost it.
    """
    value = _block(cfg).get("nudge")
    if not isinstance(value, str) or not value.strip() or "{tool}" not in value:
        raise SystemExit("FATAL: config/agent_context.yaml#turn_budget.retry_guard.nudge is absent, empty, or lost "
                         "its {tool} placeholder - a re-ask that does not name the missing call cannot differ "
                         "meaningfully from the failed attempt (C12/C16)")
    return value


def wall_cost(cfg: dict[str, Any] | None = None) -> str:
    """The D-3201 decision-3 note from the declared home: a repair's extra wall seconds are recorded against the
    ratified per_turn_budget_s, and a repair reported as a clean turn is drift. FAIL-CLOSED like the rest."""
    value = _block(cfg).get("wall_cost")
    if not isinstance(value, str) or not value.strip():
        raise SystemExit("FATAL: config/agent_context.yaml#turn_budget.retry_guard.wall_cost is absent or empty - "
                         "the repair's accounting note has no home to read (C12/C16)")
    return value


def may_retry(kind: str, streak: int, guard_on: bool, retries_used: int,
              ceiling: int, budget: int) -> bool:
    """PURE (T-215 limb 2): may THIS turn be re-issued? The bounds are PASSED IN, read once by the caller from
    `bounds()` - so the same function answers both sides of the control with no hidden config read.

    Only a LOST CALL is retryable, and only a lost call is attributable: `engine_parse_error` means the engine's own
    log refused the header inside this turn's byte window (the caller detected it from the engine's byte window,
    BUG-1079's attribution) - the guard is not a guess. Everything else is REFUSED, deliberately:
      allowance    the model spent the allowance the ROLE grants - retrying re-buys the same wall, and calling that
                   a lost call is the misattribution BUG-1079 fixed one layer up;
      silent_stop / answered   the model did not emit a call and the engine did not eat one: that is a DECLINED
                   call, and a guard that retried it would inflate the call count with calls the model never made.
    Both bounds are checked here so the bound cannot be forgotten at the call site, and `guard_on` is a parameter
    rather than a global so the same function answers both sides of the control."""
    if not guard_on or kind != "engine_parse_error":
        return False
    return streak < ceiling and retries_used < budget
