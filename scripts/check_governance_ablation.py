#!/usr/bin/env python3
"""Governance ablation audit (T-469 / D-3646 improvement 1, Petrov).

The failure this measures: a governance doc is ~70% lines the model already knows (or states twice), and
every such line is re-read on every turn — pure token cost with zero information. This instrument does NOT
rewrite a doc (governance/AGENT_RULES.md is append-only, D824, and protected). It emits a ranked prune map
and enforces a SHRINK-ONLY ceiling on redundant (duplicate) blocks, so new bloat is refused at the door.

Three deterministic axes (model-free, so it is cheap and reproducible):
  * REDUNDANT  — an exact duplicate block (same normalized body); pure bloat, safe to prune.
  * BOILERPLATE — a block restating near-universal practice a frontier model already applies (advisory).
  * VAGUE      — a block with no checkable verb and no measurement (advisory).

Modes (config-first: the population and thresholds live in config/governance_ablation.yaml, never here):
  (no args)   --check    fail-closed rail: every population path present + redundant count <= ceiling.
  --report              the ranked teaches / already-known / redundant / vague map; exit 0 (advisory).
  --selftest            known-answer controls on synthetic docs (no disk doc touched).

Exit: 0 ok | 1 defect (a new duplicate above the ceiling, or a missing/empty population path).
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_REL = "config/governance_ablation.yaml"
CONFIG = ROOT / CONFIG_REL
SCHEMA_VERSION = "1.0"


def load_config() -> dict:
    """Load and shape-check the ablation config; fail closed (C16) on an unreadable or empty file."""
    try:
        cfg = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - re-raised below with the path context C16 requires
        raise RuntimeError(f"{CONFIG_REL} unreadable: {exc}") from exc
    if not isinstance(cfg, dict) or not cfg.get("population"):
        raise RuntimeError(f"{CONFIG_REL} is empty or lacks a non-empty 'population' list")
    if "duplicate_ceiling" not in cfg:
        raise RuntimeError(f"{CONFIG_REL} lacks 'duplicate_ceiling' (the shrink-only contract)")
    return cfg


def normalize(body: str) -> str:
    """Drop separator/blank lines so a cosmetic `---` never hides a duplicate, then strip."""
    kept = [ln for ln in body.splitlines() if ln.strip() not in ("---", "")]
    return "\n".join(kept).strip()


def extract_blocks_from_text(text: str, heading: str, min_chars: int) -> list[dict]:
    """Split text into claim blocks at every heading match. Pure: the selftest proves this on synthetic text."""
    lines = text.splitlines()
    starts = [i for i, ln in enumerate(lines) if re.match(heading, ln)]
    blocks: list[dict] = []
    for j, start in enumerate(starts):
        end = starts[j + 1] if j + 1 < len(starts) else len(lines)
        body = "\n".join(lines[start + 1 : end])
        if len(normalize(body)) < min_chars:
            continue
        blocks.append({"line": start + 1, "heading": lines[start].strip(), "body": body})
    return blocks


def find_duplicates(blocks: list[dict]) -> list[dict]:
    """Return redundant blocks: every block after the first with a byte-identical normalized body."""
    seen: dict[str, int] = {}
    redundant: list[dict] = []
    for blk in blocks:
        key = hashlib.sha256(normalize(blk["body"]).encode("utf-8")).hexdigest()
        if key in seen:
            redundant.append({"first_line": seen[key], "dup_line": blk["line"], "heading": blk["heading"],
                              "lines_saved": len(normalize(blk["body"]).splitlines())})
        else:
            seen[key] = blk["line"]
    return redundant


def boilerplate_hits(block: dict, cfg: dict) -> list[str]:
    """The boilerplate phrases a block restates (empty when below the declared match threshold)."""
    spec = cfg.get("boilerplate") or {}
    phrases = [str(p).lower() for p in (spec.get("phrases") or [])]
    lowered = block["body"].lower()
    hits = [p for p in phrases if p in lowered]
    return hits if len(hits) >= int(spec.get("match_min", 2)) else []


def is_vague(block: dict, cfg: dict) -> bool:
    """A block shorter than vague_min_chars that names no checkable verb — a claim you cannot measure."""
    if len(normalize(block["body"])) >= int(cfg.get("vague_min_chars", 120)):
        return False
    lowered = block["body"].lower()
    return not any(re.search(r"\b" + re.escape(v) + r"\b", lowered) for v in (cfg.get("checkable_verbs") or []))


def scan(cfg: dict) -> dict:
    """Run every axis over every population doc; return the full result map (pure of any printing)."""
    result: dict = {"docs": [], "faults": []}
    for entry in cfg["population"]:
        rel = str(entry.get("path"))
        path = ROOT / rel
        if not path.is_file():
            result["faults"].append(f"{rel}: population path is missing")
            continue
        blocks = extract_blocks_from_text(path.read_text(encoding="utf-8"), str(entry.get("heading")), int(cfg["min_block_chars"]))
        if not blocks:
            result["faults"].append(f"{rel}: no claim block cleared min_block_chars ({cfg['min_block_chars']})")
        redundant = find_duplicates(blocks)
        boiler = [b for b in blocks if boilerplate_hits(b, cfg)]
        vague = [b for b in blocks if is_vague(b, cfg)]
        result["docs"].append({"path": rel, "blocks": len(blocks), "redundant": redundant,
                               "boilerplate": boiler, "vague": vague})
    return result


def report(cfg: dict) -> int:
    """Print the ranked prune map and the ceiling reading. Advisory: exit 0 always."""
    res = scan(cfg)
    total_dup = 0
    total_saved = 0
    print(f"== governance ablation report ({SCHEMA_VERSION}) ==")
    for doc in res["docs"]:
        dup = doc["redundant"]
        total_dup += len(dup)
        total_saved += sum(d["lines_saved"] for d in dup)
        print(f"\n{doc['path']}: {doc['blocks']} block(s); redundant={len(dup)}; "
              f"boilerplate={len(doc['boilerplate'])}; vague={len(doc['vague'])}")
        for d in dup:
            print(f"  REDUNDANT  first@{d['first_line']} dup@{d['dup_line']}  -{d['lines_saved']} lines  {d['heading'][:70]}")
        for b in doc["boilerplate"]:
            print(f"  BOILERPLATE @{b['line']}  matches={boilerplate_hits(b, cfg)}  {b['heading'][:70]}")
        for b in doc["vague"]:
            print(f"  VAGUE      @{b['line']}  {b['heading'][:70]}")
    print(f"\nTOTAL redundant blocks={total_dup}  (lines reclaimable={total_saved})  ceiling={cfg['duplicate_ceiling']}")
    print("NOTE: pruning is an OWNER GATE - AGENT_RULES.md is append-only (D824); the ceiling may only go DOWN.")
    for f in res["faults"]:
        print(f"  FAULT {f}")
    return 0


def check(cfg: dict) -> int:
    """The fail-closed rail: population present + redundant count within the shrink-only ceiling."""
    res = scan(cfg)
    faults = list(res["faults"])
    redundant = sum(len(d["redundant"]) for d in res["docs"])
    ceiling = int(cfg["duplicate_ceiling"])
    if redundant > ceiling:
        faults.append(f"{redundant} redundant block(s) exceed the shrink-only ceiling {ceiling}: a NEW duplicate "
                      f"entered - prune it or the ceiling may not be raised (run --report)")
    if faults:
        print(f"FAIL governance-ablation (T-469): {len(faults)} fault(s)")
        for f in faults:
            print(f"  {f}")
        return 1
    print(f"ok governance-ablation (T-469): {redundant} redundant block(s) <= ceiling {ceiling}; population "
          f"{len(res['docs'])} doc(s) present and non-empty")
    return 0


def selftest() -> int:
    """Known-answer controls on synthetic text: the instrument must SEE a planted defect and PASS a clean doc."""
    cfg = {"min_block_chars": 40, "duplicate_ceiling": 1,
           "boilerplate": {"match_min": 2, "phrases": ["use type hints", "write docstrings"]},
           "vague_min_chars": 120, "checkable_verbs": ["run", "assert", "verify"]}
    dup_doc = ("## Rule A\nalways verify the store before serving, and assert the row equals the re-derivation\n"
               "## Rule B\nalways verify the store before serving, and assert the row equals the re-derivation\n"
               "## Rule C\nrun the gate and check that it exits zero on a clean tree, never on a partial one\n")
    clean_doc = ("## Rule A\nrun the store gate and assert every row equals its re-derivation from the source\n"
                 "## Rule B\npin the digest in config and verify the consumer resolves it at startup time\n")
    boiler_doc = "## Style\nuse type hints and write docstrings on all functions that cross a module boundary\n"
    vague_doc = "## Ethos\nbe careful and thoughtful about the work.\n"

    checks: list[tuple[str, bool]] = []
    d_dup = find_duplicates(extract_blocks_from_text(dup_doc, "^## ", 40))
    checks.append(("a planted exact duplicate is SEEN", len(d_dup) == 1 and d_dup[0]["dup_line"] > d_dup[0]["first_line"]))
    d_clean = find_duplicates(extract_blocks_from_text(clean_doc, "^## ", 40))
    checks.append(("a clean doc yields ZERO duplicates", d_clean == []))
    blk_boiler = extract_blocks_from_text(boiler_doc, "^## ", 40)[0]
    checks.append(("a boilerplate block is FLAGGED", len(boilerplate_hits(blk_boiler, cfg)) >= 2))
    blk_vague = extract_blocks_from_text(vague_doc, "^## ", 40)[0]
    checks.append(("a vague block is FLAGGED", is_vague(blk_vague, cfg)))
    # ceiling: 1 duplicate vs ceiling 1 -> GREEN ; vs ceiling 0 -> RED
    cfg_ok = dict(cfg, duplicate_ceiling=1)
    cfg_red = dict(cfg, duplicate_ceiling=0)
    checks.append(("a duplicate within the ceiling is GREEN", _check_rc_on_text(dup_doc, cfg_ok) == 0))
    checks.append(("a duplicate above the ceiling is RED", _check_rc_on_text(dup_doc, cfg_red) == 1))

    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"  [{'ok' if ok else 'FAIL'}] {name}")
    if failed:
        print(f"selftest FAIL ({len(failed)} of {len(checks)} controls failed)")
        return 1
    print(f"selftest ok (governance-ablation): {len(checks)} known-answer controls")
    return 0


def _check_rc_on_text(text: str, cfg: dict) -> int:
    """Run the ceiling rule against synthetic text (no disk): the pure core the live --check also uses."""
    redundant = find_duplicates(extract_blocks_from_text(text, "^## ", int(cfg["min_block_chars"])))
    return 0 if len(redundant) <= int(cfg["duplicate_ceiling"]) else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: bare -> --check; --report -> advisory map; --selftest -> controls."""
    ap = argparse.ArgumentParser(description="Governance ablation audit (T-469)")
    ap.add_argument("--report", action="store_true", help="print the ranked prune map (advisory, exit 0)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls on synthetic docs")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    cfg = load_config()
    if args.report:
        return report(cfg)
    return check(cfg)


if __name__ == "__main__":
    sys.exit(main())
