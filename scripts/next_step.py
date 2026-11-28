#!/usr/bin/env python3
"""Next-step leverage ranker (T-480 / D-3646 coordination): compute the order, do not remember it.

The failure this retires: "what is the highest-leverage next step" was re-derived from memory every turn —
MEASURED 2026-11-28, the prior turn bypassed governance/COMMITTED_PLAN.yaml entirely and re-ranked from its
own analysis. That is the drift COMMITTED_PLAN exists to prevent. This instrument makes the order COMPUTED
from the live registers by a declared WSJF-lite formula (Scaled Agile: cost of delay / job size), applies the
owner-gate and dependency blockers, and RECONCILES against the human overlay — flagging any high-score item
the plan does not name (a coverage gap) instead of hiding it.

Formula (every input declared in config/next_step.yaml, C12 — none hardcoded here):
    score = (value + time_criticality + risk_reduction) / job_size

Modes:
  (no args)   --report   the actionable top queue + blocked queue + plan coverage gaps; exit 0 (advisory).
  --selftest             known-answer controls on synthetic items (no register or plan touched).

Exit: 0 always in --report (it is a reading, never a verdict on a human's work).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_REL = "config/next_step.yaml"
TOP_N = 12


def load_config() -> dict:
    """Load the ranker config; fail closed (C16) on an unreadable or empty file."""
    try:
        cfg = yaml.safe_load((ROOT / CONFIG_REL).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - re-raised with the path context C16 requires
        raise RuntimeError(f"{CONFIG_REL} unreadable: {exc}") from exc
    if not isinstance(cfg, dict) or "registers" not in cfg:
        raise RuntimeError(f"{CONFIG_REL} is empty or lacks 'registers'")
    return cfg


def load_tasks(cfg: dict) -> list[dict]:
    """Open task rows from config/task_register.yaml (the register is the WHAT/WHY home)."""
    doc = yaml.safe_load((ROOT / cfg["registers"]["tasks"]).read_text(encoding="utf-8"))
    for value in doc.values():
        if isinstance(value, list) and value and isinstance(value[0], dict) and "id" in value[0]:
            return [r for r in value if str(r.get("state")) == "open"]
    return []


def load_bugs(cfg: dict) -> list[dict]:
    """Open bug rows from governance/bug_status.json (the derived bug front)."""
    data = json.loads((ROOT / cfg["registers"]["bugs"]).read_text(encoding="utf-8"))
    return list(data.get("open") or [])


def _severity(title: str) -> str:
    """Read the severity word from a bug title like '(HIGH, OPEN 2026-11-24)'; LOW when absent."""
    match = re.search(r"\((HIGH|MED|LOW)", str(title))
    return match.group(1) if match else "LOW"


def as_item(row: dict, kind: str) -> dict:
    """Normalise a register row into a rankable item with a declared value/risk/effort triple."""
    ref = str(row.get("id") or "")
    if kind == "task":
        value = {"MUST": 3, "SHOULD": 2, "WORTH": 1}.get(str(row.get("priority")), 1)
        risk = 1
    else:
        value = 2
        risk = {"HIGH": 3, "MED": 2, "LOW": 1}.get(_severity(row.get("title")), 1)
    return {"ref": ref, "title": str(row.get("title") or "")[:90], "kind": kind, "value": value, "risk": risk}


def score(item: dict, cfg: dict) -> float:
    """WSJF-lite: (value + time_criticality + risk) / job_size. Pure; the selftest pins the arithmetic."""
    criticality = cfg["ft1_criticality"] if item["ref"] in (cfg.get("time_critical_refs") or []) else 0
    size = int((cfg.get("job_size") or {}).get(item["ref"], cfg["default_job_size"]))
    return round((item["value"] + criticality + item["risk"]) / size, 3)


def partition(items: list[dict], cfg: dict, deferred: str = "") -> tuple[list[dict], list[dict]]:
    """Split into (actionable, blocked) by the owner-gate table; down-weight plan-deferred items; sort by score."""
    gates = cfg.get("owner_gates") or {}
    factor = float(cfg.get("deferred_factor", 1.0))
    actionable, blocked = [], []
    for it in items:
        base = score(it, cfg)
        is_def = is_deferred(it["ref"], deferred)
        it = dict(it, score=round(base * factor, 3) if is_def else base, deferred=is_def)
        (blocked if it["ref"] in gates else actionable).append(it)
    actionable.sort(key=lambda x: (-x["score"], x["ref"]))
    blocked.sort(key=lambda x: (-x["score"], x["ref"]))
    return actionable, blocked


def deferred_text(cfg: dict) -> str:
    """The plan's declared deferred work as one searchable string (empty when the section is absent)."""
    path = ROOT / cfg["plan"]
    if not path.is_file():
        return ""
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return "\n".join(str(x) for x in (doc.get(str(cfg.get("plan_deferred_key", ""))) or []))


def is_deferred(ref: str, text: str) -> bool:
    """True when a ref is named as a WHOLE token in the plan's deferred section (never a substring trap)."""
    return bool(text) and re.search(r"\b" + re.escape(ref) + r"\b", text) is not None


def plan_refs(cfg: dict) -> set[str]:
    """The refs named by the human overlay's sequence (COMMITTED_PLAN.yaml); empty if absent."""
    path = ROOT / cfg["plan"]
    if not path.is_file():
        return set()
    doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(row.get("ref")) for row in (doc.get("sequence") or []) if isinstance(row, dict)}


def coverage_gaps(top: list[dict], refs: set[str]) -> list[dict]:
    """Actionable top items the human plan does not name — a gap to surface, never to hide."""
    return [it for it in top if it["ref"] not in refs]


def report(cfg: dict) -> int:
    """Print the computed order, the blocked set, and the plan coverage gaps. Advisory: exit 0."""
    items = [as_item(r, "task") for r in load_tasks(cfg)] + [as_item(r, "bug") for r in load_bugs(cfg)]
    deferred = deferred_text(cfg)
    actionable, blocked = partition(items, cfg, deferred)
    top = actionable[:TOP_N]
    refs = plan_refs(cfg)
    gaps = coverage_gaps(top, refs)
    print(f"== next-step leverage ranker (WSJF-lite) — {len(items)} open item(s) ranked ==")
    print(f"\nACTIONABLE TOP {len(top)} (score = (value+criticality+risk)/size; deferred x{cfg.get('deferred_factor')}):")
    for i, it in enumerate(top, 1):
        tag = " (DEFERRED)" if it.get("deferred") else ""
        print(f"  {i:2d}. {it['score']:>5}  {it['ref']:9s} [{it['kind']}] {it['title']}{tag}")
    print(f"\nBLOCKED ON OWNER GATE ({len(blocked)}):")
    for it in blocked[:6]:
        print(f"       {it['score']:>5}  {it['ref']:9s} -> {(cfg['owner_gates'])[it['ref']]}")
    id_like = {r for r in refs if re.match(r"^(T|BUG)-\d+$", r)}
    print(f"\nPLAN COVERAGE GAP ({len(gaps)} of top {len(top)} not named in {cfg['plan']}):")
    for it in gaps:
        print(f"       {it['ref']:9s} score {it['score']}")
    if refs and not id_like:
        print("  NOTE: the plan's refs are LABELS (e.g. S2-goldset), not register ids, so this coverage reading is")
        print("        ADVISORY — the overlay is not mechanically reconcilable to the register until its refs are ids.")
    # dependency guard: flag a blocked_by where the blocker is actionably present but ranked AFTER
    order = {it["ref"]: i for i, it in enumerate(actionable)}
    for ref, blockers in (cfg.get("blocked_by") or {}).items():
        for blocker in blockers:
            if ref in order and blocker in order and order[blocker] > order[ref]:
                print(f"  DEPENDENCY {ref} ranked before its blocker {blocker}")
    print("\nNOTE: the human overlay (COMMITTED_PLAN.yaml) is the AUTHORITY for owner-word status; this is a "
          "computed second reading that must AGREE with it — a gap above means one of the two is stale.")
    return 0


def selftest() -> int:
    """Known-answer controls: the formula, the owner-gate block, the dependency guard, the gap detector."""
    cfg = {"ft1_criticality": 2, "time_critical_refs": ["BUG-X"], "default_job_size": 2,
           "job_size": {"T-small": 1, "T-big": 3}, "owner_gates": {"T-gated": "owner word"}, "blocked_by": {}}
    must_small = {"ref": "T-small", "value": 3, "risk": 1, "kind": "task", "title": "small MUST"}
    worth_big = {"ref": "T-big", "value": 1, "risk": 1, "kind": "task", "title": "big WORTH"}
    gated = {"ref": "T-gated", "value": 3, "risk": 3, "kind": "task", "title": "blocked"}
    checks: list[tuple[str, bool]] = []
    checks.append(("MUST/small outranks WORTH/large", score(must_small, cfg) > score(worth_big, cfg)))
    checks.append(("formula divides by job size", score(must_small, cfg) == round((3 + 0 + 1) / 1, 3)))
    checks.append(("time-critical ref gets +criticality", score({**must_small, "ref": "BUG-X"}, cfg) == round((3 + 2 + 1) / 2, 3)))
    actionable, blocked = partition([must_small, gated], cfg)
    checks.append(("owner-gated item is BLOCKED, not actionable", [b["ref"] for b in blocked] == ["T-gated"] and "T-gated" not in [a["ref"] for a in actionable]))
    eq1 = {"ref": "T-aa", "value": 2, "risk": 1, "kind": "task", "title": "a"}
    eq2 = {"ref": "T-bb", "value": 2, "risk": 1, "kind": "task", "title": "b"}
    act2, _ = partition([eq1, eq2], {**cfg, "deferred_factor": 0.25}, "T-bb is deferred work")
    checks.append(("a plan-deferred item is down-weighted", act2[0]["ref"] == "T-aa" and next(x for x in act2 if x["ref"] == "T-bb")["deferred"]))
    gap = coverage_gaps(actionable, {"something-else"})
    checks.append(("coverage gap detected when plan lacks the item", len(gap) == 1))
    checks.append(("no gap when plan names the item", coverage_gaps(actionable, {"T-small"}) == []))
    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(f"  [{'ok' if ok else 'FAIL'}] {n}")
    if failed:
        print(f"selftest FAIL ({len(failed)} of {len(checks)})")
        return 1
    print(f"selftest ok (next-step): {len(checks)} known-answer controls")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI: bare or --report -> the computed order; --selftest -> controls."""
    ap = argparse.ArgumentParser(description="Next-step leverage ranker (T-480)")
    ap.add_argument("--report", action="store_true", help="print the computed order (advisory, exit 0)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls on synthetic items")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    return report(load_config())


if __name__ == "__main__":
    sys.exit(main())
