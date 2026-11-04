"""free_fanout_plan.py — the PURE fan-out plan: what a free fan-out WOULD do, decided before anything is spent.

WHY THIS IS ITS OWN MODULE (T-221/BUG-746 seam, 2026-11-04). The door sat at 94 % of the R5 reviewer's
100,000-char SOURCE CAP, and that cap is SHRINK-ONLY for a declared writer (D-3023): a real behaviour fix
(BUG-1241's in-rung model fallback) could not be added without making the whole-file APPROVE impossible. The rail
names the remedy — split the writer into R5-reviewable modules — and the planner is the natural seam, because it
is the part of the door that is PURE by construction: no network, no write, no clock, no model call. Everything it
decides is a question about DECLARATIONS, so every refusal here is a control that costs neither free quota nor a
byte of anybody's sovereignty.

THE RULE IT ENFORCES IS THE BRIEF'S LOCATION, NOT THE CHILD'S. The canary proves a child born OUTSIDE this
repository receives no project loader; it proves NOTHING about a brief carrying the repository's own text, and
--brief governance/whatever.md would hand a free tier exactly what the canary was run to exclude (C3). So a brief
inside ROOT is REFUSED, and the only way repository material reaches a free child is a human retyping it into a
file outside the tree — which is an act, not an accident.

ONE HOME: the door imports this and re-exports fanout_plan, so the CLI, the controls module and every caller keep
naming ONE door (C21), while a reader reviewing the plan reviews ~100 lines instead of ~1,500.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def fanout_plan(policy: dict[str, Any], block: dict[str, Any], provider: str, model: str,
                brief: str, task: str, max_turns: int, run_id: str, state: str, detail: str,
                root: Path = ROOT) -> tuple[int, list[str], dict[str, Any]]:
    """PURE: (rc, the refusal lines or [], the plan) for ONE free-tier fan-out. No network, no write, no clock.

    WHY THIS IS A SEPARATE PURE FUNCTION. Every question the door must answer before it spends anything - is the
    rung PROVEN clean, is the brief outside the tree, is there a task, where does the child get born - is a
    question about DECLARATIONS. Asked while the run is already moving, a door can only report what it did after it
    did it; asked here, each refusal is a control that costs neither free quota nor a byte of anybody's sovereignty.

    THE RULE THAT MATTERS MOST IS THE BRIEF'S LOCATION, NOT THE CHILD'S. The canary proves that a child born
    outside this repository receives no project loader. It proves NOTHING about a brief that carries the
    repository's own text, and `--brief governance/whatever.md` would hand a free tier exactly what the canary was
    run to exclude. So a brief inside ROOT is refused, and the only way repo material reaches the child is a human
    retyping it into a file outside the tree - which is an act, not an accident.
    """
    # THE CYCLE IS BROKEN LAZILY (the same seam the controls module uses): this module is imported BY the
    # door, so it may not import the door at module level. Every name below is a PURE declaration reader.
    from scripts.check_free_tier_delegate import (
        ALLOW,
        REFUSE,
        UNKNOWN,
        canary_instrument,
        credential_fault,
        declared_scrub_home,
        tier_for,
    )
    if state != "CLEAN":
        return REFUSE, [f"REFUSED: '{provider}' is not proven clean for free fan-out ({state}) - {detail}"], {}
    fanout = block.get("fanout") or {}
    if not isinstance(fanout, dict) or not str(fanout.get("ledger") or ""):
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.ledger is not declared — a fan-out with no receipt "
                        "home is an unrecorded act"], {}
    tier = tier_for(policy, provider)
    if not tier:
        return REFUSE, [f"REFUSED: '{provider}' is not a declared free rung"], {}
    chosen = model or str((tier.get("models") or [""])[0])
    if not chosen:
        return UNKNOWN, [f"CANNOT MEASURE: no model named and the tier for '{provider}' declares none"], {}
    if not task.strip():
        return UNKNOWN, ["CANNOT MEASURE: --task is empty — a fan-out with no question asks nothing"], {}
    if not brief.strip():
        return UNKNOWN, ["CANNOT MEASURE: --brief is empty — the free child must be given a brief you AUTHORED"], {}
    brief_path = Path(brief).expanduser()
    if not brief_path.is_file():
        return UNKNOWN, [f"CANNOT MEASURE: --brief {brief!r} is not a readable file"], {}
    resolved_brief = brief_path.resolve()
    if resolved_brief.is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: the brief ({resolved_brief}) sits INSIDE this repository. The canary proves a "
                        f"child born outside the tree receives no loader; it says NOTHING about a brief carrying "
                        f"the repository's own text, and this one would hand the free tier exactly what the "
                        f"canary was run to exclude. Author the brief for the free tier, outside the tree."], {}
    instrument = canary_instrument(block)
    stage_root = str(instrument.get("stage_dir") or "").strip()
    if not stage_root:
        return REFUSE, ["REFUSED: free_delegate_gate.canary.stage_dir is not declared — the child must be born "
                        "OUTSIDE this repository (BUG-1176)"], {}
    if Path(stage_root).expanduser().resolve().is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: stage_dir {stage_root!r} is INSIDE this repository"], {}
    home_rc, home, home_why = declared_scrub_home(block, root)
    if home_rc != ALLOW:
        # MEASURED 2026-11-03 (BUG-1220): a child born from an out-of-tree stage with --no-session --no-profile
        # still received the CLIENT's global skill library, because goose scans ~/.agents/skills into every
        # session. The stage's location was never what kept the context out; the child's HOME is.
        return REFUSE, [home_why], {}
    cli = str(fanout.get("cli") or "").strip()
    if not cli:
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.cli is not declared — the door will not guess which "
                        "binary births the child"], {}
    turns = int(max_turns or fanout.get("max_turns_default") or 0)
    if turns <= 0:
        return UNKNOWN, ["CANNOT MEASURE: no max_turns declared for the child"], {}
    auth_env = str(tier.get("api_key_env") or "").strip()
    if auth_env and not os.environ.get(auth_env):
        # MEASURED 2026-11-03 (BUG-1222): with no credential in its environment, a child born with the scrubbed
        # HOME stops BEFORE the network ("missing required key NVIDIA_API_KEY") — it does NOT fall back to the
        # client's store. So the door needs the credential in ITS OWN environment. Refusing here is the difference
        # between a door and a door-shaped hope.
        return REFUSE, [f"REFUSED: '{provider}' authenticates from ${auth_env} and this process does not carry "
                        f"it, so the child would be born unable to authenticate (BUG-1222). Export {auth_env} in "
                        f"this shell, then re-run: nothing else about the door changes."], {}
    if auth_env:
        # The variable being PRESENT is half the question (MEASURED 2026-11-03: it was present and held the
        # instruction's own placeholder, which the child shipped to the vendor and came back 401). Same refusal,
        # named for what was actually read.
        fault = credential_fault(os.environ.get(auth_env, ""))
        if fault:
            return REFUSE, [f"REFUSED: '{provider}' authenticates from ${auth_env} and {fault}, so the child "
                            f"would be born unable to authenticate (BUG-1222). Set {auth_env} to the real value "
                            f"in this shell, then re-run: nothing else about the door changes."], {}
    stage = Path(stage_root).expanduser() / run_id
    command = [cli, "run", "--no-session", "--no-profile", "--provider", provider, "--model", chosen,
               "--max-turns", str(turns), "-q", "-t", task.strip()]
    return ALLOW, [], {
        "stage": str(stage),
        "command": command,
        "brief": str(resolved_brief),
        "task": task.strip(),
        "home": home,
        "model": chosen,
        "turns": turns,
        "timeout_s": int(fanout.get("timeout_s") or 0),
        "ledger": str(fanout.get("ledger") or ""),
    }
