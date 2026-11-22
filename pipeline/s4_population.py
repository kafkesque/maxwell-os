"""S4 ARTIFACT POPULATION CONTRACT (D-3614) — the spec that was missing.

ONE SENTENCE (the contract)
───────────────────────────
Every artifact S4 writes DECLARES the population it holds; a record appears in exactly one
artifact; and an artifact holds ONLY the rows whose role the artifact declares — the principle
checkpoint holds `principle` rows, a role sidecar holds its own role, and the HOLD shelf holds
rows whose ROLE IS UNDETERMINED and is never a commit source. A violation is REFUSED at the
boundary that would commit it, unless the run's own declaration NAMES the row and gives a
`preserved_at`.

WHY THIS MODULE EXISTS (measured, not theorised)
────────────────────────────────────────────────
The contract was violated in BOTH directions in corpus-pass-20261112, and both times the
violation was found by a downstream gate rather than by the producer:

  * 4 records in `growth_edges.jsonl` are stamped `content_type: principle`. S6's D2590 tier
    selects non-principle rows BY THE ROW'S OWN content_type, so those 4 were in NEITHER
    checkpoint — invisible until BUG-1681 named them.
  * 27 rows in `checkpoint.jsonl` carry `content_type: quarantine` and 1 carries
    `content_type: growth_edge`. The D-2965 leaf-label gate correctly refused them and
    `stage6.max_failed_ratio: 0.0` correctly ROLLED BACK the whole commit. Their live-router
    verdict was already `quarantine` — they were correctly identified and wrongly PLACED.

Neither is a labelling error. Both are a POPULATION error: S4's router decided where a record
belongs and nothing owned the invariant that the record actually went there. Because the
invariant was unowned, it could only be discovered where it hurt most (the commit boundary).

THE ONTOLOGICAL REASON THE 27 ARE NOT "FIXED" BY A RELABEL
──────────────────────────────────────────────────────────
`quarantine` in an S4 artifact means "some value, no determinable ROLE — HOLD for later
identification" (D-2591). `QUARANTINE` in the store's `status` column — where the 1,198
S5-quarantined rows live — means "role KNOWN, EVIDENCE insufficient" (D2330). Those are the
two ORTHOGONAL axes of D2323. Writing a role-undetermined row into the evidence-quarantine
shelf would be the axis CONFLATION this ontology exists to prevent, so the repair is not a
commit-time quarantine: the row leaves the principle population at the PRODUCER, into S4's own
HOLD shelf, which already holds 75 rows with exactly that meaning.

WHY A RELABEL OR A GLOBAL FLAG IS REFUSED
─────────────────────────────────────────
Stamping `principle` on the 27 would assert a role the extractor never decided (drift), and
flipping `stage6.commit_non_fb_types` would move the silence to every future run. The only
repair that leaves the system MORE truthful than it found it is: keep the router's verdict,
move the row to the population that verdict names, and RECEIPT the move.
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.content_types import CONTENT_TYPES  # noqa: E402  (one home for the role axis)
from pipeline.io_guard import safe_write, safe_write_jsonl  # noqa: E402  (C6 crash-safe writers)
from pipeline.pipeline_paths import (  # noqa: E402  (one home for artifact names)
    S4_GE_OUTPUT,
    S4_PI_OUTPUT,
    S4_PT_OUTPUT,
    S4_QUARANTINE_OUTPUT,
    S4_TI_OUTPUT,
    STAGE4_CHECKPOINT,
)

# artifact filename → the ONE role that artifact declares. The checkpoint is an artifact like any
# other: what makes it the PRINCIPLE population is that `principle` is its declared role, not that
# it is written by a different call site. HOLD shelf is deliberately absent: it declares no role.
ROLE_ARTIFACTS: dict[str, str] = {
    STAGE4_CHECKPOINT.name: "principle",
    S4_PT_OUTPUT: "process_template",
    S4_PI_OUTPUT: "process_instance",
    S4_GE_OUTPUT: "growth_edge",
    S4_TI_OUTPUT: "tool_instruction",
}
HOLD_SHELF: str = S4_QUARANTINE_OUTPUT
RECEIPT_NAME: str = "population_repair.json"
# role → the artifact that must hold it (derived, never hand-written: a second table would drift)
ROLE_TO_ARTIFACT: dict[str, str] = {role: name for name, role in ROLE_ARTIFACTS.items()}


def _load(path: Path) -> list[dict]:
    """Read a JSONL artifact into memory; an absent artifact is an EMPTY population, not an error."""
    if not path.exists():
        return []
    out: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as exc:  # C16: never skip a record silently
                raise RuntimeError(f"{path.name}:{lineno} is not JSON ({exc})") from exc
    return out


def populations(run_dir: Path) -> dict[str, list[dict]]:
    """Every artifact of one S4 run, keyed by filename (absent artifacts are empty lists)."""
    names = [*ROLE_ARTIFACTS, HOLD_SHELF]
    return {name: _load(run_dir / name) for name in names}


def _ct(row: dict) -> str:
    return str(row.get("content_type") or "").strip()


def faults(pops: dict[str, list[dict]], allowed: dict[str, set[str]] | None = None) -> list[str]:
    """Check the contract over one run's artifacts. Returns faults; empty means it holds.

    Args:
        pops: artifact filename → rows (see populations()).
        allowed: artifact filename → fb_ids a run DECLARATION names as excluded. A declared,
            receipted violation is not a fault — that is the whole point of BUG-1681's
            declaration: it converts a known loss into a NAMED loss. Undeclared is refused.

    Returns:
        A list of human-readable faults, each naming the row and both the value and the artifact.
    """
    allowed = allowed or {}
    out: list[str] = []
    checkpoint = STAGE4_CHECKPOINT.name
    if checkpoint in pops and not pops[checkpoint]:
        out.append(
            f"{checkpoint} is EMPTY — an empty principle population commits nothing, so passing it "
            "silently is indistinguishable from passing a broken run (fail-closed)"
        )
    for name, role in ROLE_ARTIFACTS.items():
        for row in pops.get(name, []):
            value = _ct(row)
            fb = str(row.get("fb_id") or "")
            if value == role:
                continue
            if fb and fb in allowed.get(name, set()):
                continue  # declared + receipted (BUG-1681) — named, never silent
            out.append(
                f"{name} declares role {role!r} but holds fb_id {fb[:12] or '?'} "
                f"({str(row.get('name') or '?')[:48]!r}) stamped {value or 'ABSENT'!r} — a record "
                f"belongs to the artifact its own role names, not to the artifact it was written beside"
            )
    seen: dict[str, str] = {}
    for name in [*ROLE_ARTIFACTS, HOLD_SHELF]:
        for row in pops.get(name, []):
            fb = str(row.get("fb_id") or "")
            if not fb:
                continue
            if fb in seen and seen[fb] != name:
                out.append(
                    f"fb_id {fb[:12]} appears in BOTH {seen[fb]} and {name} — the artifacts are a "
                    "PARTITION of the record set; a record in two populations is counted twice and "
                    "committed once"
                )
            seen.setdefault(fb, name)
    return out


def declared_allowances(run_dir: Path) -> dict[str, set[str]]:
    """Read the run's OWN declaration as the allowance list — one home, never a second table (C21).

    A violation the run declares is a NAMED loss, not a silent one (BUG-1681). The declaration is
    already verified in both directions against the loader's measurement by S6, so this module
    consumes it rather than restating it: an entry's `source_sidecar` says which artifact holds the
    record, and only that artifact gets the allowance.

    Returns:
        artifact filename → the fb_ids declared as excluded from it.
    """
    from pipeline.non_fb_tier_declaration import load_non_fb_tier_declaration

    decl = load_non_fb_tier_declaration(run_dir.name)
    allowed: dict[str, set[str]] = {}
    for rec in (decl or {}).get("excluded_records") or []:
        if not isinstance(rec, dict):
            continue
        artifact = str(rec.get("source_sidecar") or "").split(":")[0].strip()
        if artifact and rec.get("fb_id"):
            allowed.setdefault(artifact, set()).add(str(rec["fb_id"]))
    return allowed


def destination_for(row: dict) -> str:
    """The artifact a mispopulated row belongs in, by its OWN role.

    A role with a declared artifact goes to that artifact; anything else (a disposition: quarantine
    | noise_drop, or an absent label) goes to the HOLD shelf, because "no determinable role" has
    exactly one home and it is the shelf that is never a commit source.

    ONE EXCEPTION, measured rather than assumed (2026-11-22): a row whose content_type NAMES a role
    but which does not carry that role's DECLARED BODY cannot be committed under it either — the D2590
    tier refuses a bodyless row (`type_body` absent), so moving it into the role's sidecar only moves
    the halt. MEASURED on 57ed8f87 ('Mathematical Derivation As Evidence Source'): stamped
    `growth_edge`, shaped like a principle (definition/mechanism/boundary/consequence), no `body` — the
    growth_edge body its own role declares. Writing a body for it would be fabricating the field nobody
    extracted, so it goes to HOLD with the reason recorded. PLACEMENT and COMPLETENESS are different
    questions and a row can pass the first and fail the second.
    """
    value = _ct(row)
    if value in CONTENT_TYPES and value in ROLE_TO_ARTIFACT:
        if _declared_body_absent(row, value):
            return HOLD_SHELF
        return ROLE_TO_ARTIFACT[value]
    return HOLD_SHELF


def _declared_body_absent(row: dict, role: str) -> bool:
    """True when the role declares a body the row does not carry (the D2590 tier would refuse it)."""
    try:
        from pipeline.stage6_type_body import build_type_body

        return build_type_body(row) is None
    except Exception:  # noqa: BLE001 — a body-contract regression must not silently decide placement
        return False


def held_reason_for(row: dict) -> str:
    """WHY a row is on the HOLD shelf — the shelf's rows are findings, so each must say what it is."""
    value = _ct(row)
    if value in CONTENT_TYPES and value in ROLE_TO_ARTIFACT and _declared_body_absent(row, value):
        return f"role_declared_but_body_absent:{value}"
    return "no_determinable_role"


def plan_repair(pops: dict[str, list[dict]]) -> dict:
    """Plan the moves that make the contract hold, touching ONLY the artifacts that violate it.

    Scope is deliberately narrow: a row that sits in the RIGHT artifact is never moved, and the
    HOLD shelf is never drained (a held row is a finding, not a defect). Only the principle
    checkpoint is repaired in place, because it is the population whose violation HALTS a commit.

    Returns:
        {"moves": [{fb_id, name, content_type, from, to, reason}], "kept": {artifact: n}}
    """
    checkpoint = STAGE4_CHECKPOINT.name
    moves: list[dict] = []
    kept: dict[str, int] = {}
    for name in ROLE_ARTIFACTS:
        role = ROLE_ARTIFACTS[name]
        kept[name] = 0
        for row in pops.get(name, []):
            if _ct(row) == role:
                # D-3614 exception: RIGHT role, MISSING body — the tier refuses it as bodyless, so it
                # cannot stay in the commit population either. Only this narrow shape is moved out of a
                # role sidecar; a MIS-STAMPED row stays put and must be DECLARED (BUG-1681's 4).
                if _declared_body_absent(row, role):
                    moves.append({
                        "fb_id": str(row.get("fb_id") or ""),
                        "name": str(row.get("name") or ""),
                        "content_type": _ct(row),
                        "from": name,
                        "to": HOLD_SHELF,
                        "reason": f"declares role {role!r} but carries none of its declared body fields, "
                                  "so the D2590 tier refuses it as bodyless",
                    })
                else:
                    kept[name] += 1
                continue
            if name != checkpoint:
                continue  # a role sidecar's MIS-STAMP is DECLARED (BUG-1681), never silently moved
            moves.append({
                "fb_id": str(row.get("fb_id") or ""),
                "name": str(row.get("name") or ""),
                "content_type": _ct(row),
                "from": name,
                "to": destination_for(row),
                "reason": "the live router's verdict is not the role this artifact declares",
            })
    return {"moves": moves, "kept": kept}


def apply_repair(run_dir: Path, plan: dict) -> dict:
    """Execute a plan: move each row out of its artifact and into the one its outcome names, then receipt it.

    Crash-safe (C6): every artifact is written temp→fsync→os.replace by safe_write_jsonl. A source
    artifact SHRINKS by construction, so the shrink guard is overridden EXPLICITLY and the receipt
    records the before/after count of EVERY artifact it touched plus the row-level reason — never a
    silent shrink, and never a move a reader has to infer from a count (R-D410: nothing is deleted;
    every moved row is written to its destination first).

    Returns:
        The receipt written beside the run's artifacts (also the file the preflight reads to reconcile
        the authoritative count: `len(moves)` is the declared-routed term).
    """
    pops = populations(run_dir)
    moves = [m for m in plan.get("moves", []) if m.get("fb_id")]
    if not moves:
        return {"moves": [], "note": "contract already holds — nothing to repair"}
    at = datetime.now(UTC).isoformat()
    by_source: dict[str, dict[str, str]] = {}
    for m in moves:
        by_source.setdefault(m["from"], {})[m["fb_id"]] = m["to"]
    by_dest: dict[str, list[dict]] = {}
    before: dict[str, int] = {}
    after: dict[str, int] = {}
    for source, ids in by_source.items():
        rows = pops.get(source, [])
        before[source] = len(rows)
        kept: list[dict] = []
        for row in rows:
            fb = str(row.get("fb_id") or "")
            if fb not in ids:
                kept.append(row)
                continue
            match = next(m for m in moves if m["fb_id"] == fb and m["from"] == source)
            moved = dict(row)
            moved["population_repair"] = {
                "from": source, "to": match["to"], "verdict": match["content_type"],
                "at": at, "reason": match["reason"],
            }
            moved["held_reason"] = held_reason_for(row) if match["to"] == HOLD_SHELF else ""
            moved["preserved_at"] = f"{run_dir.name}/{match['to']}"
            by_dest.setdefault(match["to"], []).append(moved)
        after[source] = len(kept)
        safe_write_jsonl(run_dir / source, kept, force_shrink=True)
    for dest, rows in by_dest.items():
        existing = _load(run_dir / dest)
        have = {str(r.get("fb_id") or "") for r in existing}
        merged = existing + [r for r in rows if str(r.get("fb_id") or "") not in have]
        before[dest] = len(existing)
        after[dest] = len(merged)
        safe_write_jsonl(run_dir / dest, merged)
    # CUMULATIVE receipt: a repair is a LEDGER, never a snapshot (the BUG-1684 lesson applied to this
    # module's own output). A second apply appends its moves and a history entry instead of erasing the
    # first one's, so the preflight can always reconcile how many rows left WHICH artifact.
    prior = _load(run_dir / RECEIPT_NAME)
    prev = prior[0] if prior else {}
    merged_moves = list(prev.get("moves") or [])
    seen = {(m.get("from"), m.get("fb_id")) for m in merged_moves}
    merged_moves += [m for m in moves if (m["from"], m["fb_id"]) not in seen]
    receipt = {
        "schema_version": "1.0",
        "contract": "D-3614 S4 artifact population",
        "run": run_dir.name,
        "first_at": prev.get("first_at") or at,
        "at": at,
        "passes": list(prev.get("passes") or []) + [{
            "at": at, "moves": len(moves),
            "counts_before": before, "counts_after": after,
        }],
        "counts": after,
        "checkpoint_rows_removed": sum(
            1 for m in merged_moves if m.get("from") == STAGE4_CHECKPOINT.name
        ),
        "shrink_justified": "; ".join(
            f"{k}: {before[k]} -> {after[k]}" for k in sorted(before) if after[k] < before[k]
        ) + " — every removed row is NAMED below and was written to its destination first (R-D410)",
        "moves": merged_moves,
    }
    receipt["state_record_count"] = sync_state_scalar(run_dir)
    safe_write_jsonl(run_dir / RECEIPT_NAME, [receipt], force_shrink=True)
    return receipt


def sync_state_scalar(run_dir: Path) -> dict:
    """Keep the checkpoint's OWN resume guard describing the bytes this module just wrote.

    MEASURED 2026-11-22, before this function existed: `.state.json` carried `record_count: 3435` while the
    checkpoint held 3,439 rows — the scalar is written at the last PERIODIC checkpoint write, so a run that
    finished between two writes leaves the pair disagreeing. `stage4_merge` asserts the two on resume and
    DISCARDS the whole checkpoint when they differ ("Starting fresh — prior S4 progress discarded"), so a
    resume would have thrown away 3,411 FBs (14 h of producer work) on a disagreement that was no defect at
    all. A repair that rewrites the checkpoint OWNS the scalar that describes it: leaving the pair inconsistent
    would make this module's own output un-resumable — the BUG-1685 landmine, and the second-order version of
    the same mistake BUG-1684 records about the HOLD shelf.

    Returns:
        {"before": int, "after": int} — empty when the run carries no state sidecar (a legacy run).
    """
    state_path = Path(str(run_dir / STAGE4_CHECKPOINT.name) + ".state.json")
    if not state_path.exists():
        return {}
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 — C16: loud, never a silent skip
        raise RuntimeError(f"{state_path.name} is unreadable ({exc}) — cannot keep the resume guard honest") from exc
    if not isinstance(state, dict):
        return {}
    on_disk = sum(1 for _ in (run_dir / STAGE4_CHECKPOINT.name).open(encoding="utf-8") if _.strip())
    before = int(state.get("record_count") or -1)
    if before == on_disk:
        return {"before": before, "after": on_disk}
    state["record_count"] = on_disk
    state["record_count_reconciled_at"] = datetime.now(UTC).isoformat()
    state["record_count_reconciled_by"] = "pipeline/s4_population.py (D-3614/BUG-1685)"
    safe_write(state_path, json.dumps(state, ensure_ascii=False) + "\n", force_shrink=True)
    return {"before": before, "after": on_disk}


def _selftest() -> int:
    """Known-positive + the hardest realistic negatives (D-3613 clause 1: an instrument, not a vow)."""
    ck = STAGE4_CHECKPOINT.name
    checks: list[tuple[str, bool]] = []
    base = {
        ck: [{"fb_id": "a" * 64, "name": "Real Principle", "content_type": "principle"}],
        S4_GE_OUTPUT: [{"fb_id": "b" * 64, "name": "Real Edge", "content_type": "growth_edge",
                       "body": "an open tension the sources disagree about"}],
        S4_QUARANTINE_OUTPUT: [{"fb_id": "c" * 64, "name": "Held", "content_type": "principle"}],
    }
    checks.append(("known positive: a clean run's artifacts pass", faults(base) == [], True))
    pos = {**base, ck: base[ck] + [{"fb_id": "d" * 64, "name": "Trust As Infra", "content_type": "quarantine"}]}
    f = faults(pos)
    checks.append(("HARD POSITIVE: a `quarantine` row inside the principle checkpoint is refused",
                   len(f) == 1 and "quarantine" in f[0] and ck in f[0], True))
    plan = plan_repair(pos)
    checks.append(("repair sends it to the HOLD shelf, keeping its own verdict",
                   len(plan["moves"]) == 1 and plan["moves"][0]["to"] == HOLD_SHELF
                   and plan["moves"][0]["content_type"] == "quarantine", True))
    neg = {**base, ck: base[ck]
           + [{"fb_id": "e" * 64, "name": "Another Principle", "content_type": "principle"}]}
    checks.append(("HARD NEGATIVE: a legitimate principle row is NOT flagged and NOT moved",
                   faults(neg) == [] and plan_repair(neg)["moves"] == [], True))
    sidecar_ok = {**base, S4_GE_OUTPUT: base[S4_GE_OUTPUT]
                  + [{"fb_id": "f" * 64, "name": "Edge 2", "content_type": "growth_edge",
                      "body": "a second articulated tension"}]}
    checks.append(("HARD NEGATIVE: a sidecar row in its OWN home is not moved (no over-reach)",
                   faults(sidecar_ok) == [] and plan_repair(sidecar_ok)["moves"] == [], True))
    # THE SHAPE THE LIVE RUN FOUND, kept as a control so the rule cannot be re-derived wrongly later:
    # a row whose content_type NAMES a role it cannot fill. MEASURED: 57ed8f87 sits in growth_edges.jsonl
    # stamped `growth_edge` while shaped like a principle (no `body`), and the D2590 tier refuses it as
    # bodyless — so moving it into its role's sidecar only moved the halt. Its home is HOLD.
    bodyless = {**base, S4_GE_OUTPUT: base[S4_GE_OUTPUT]
                + [{"fb_id": "h" * 64, "name": "Bodyless Edge", "content_type": "growth_edge"}]}
    pb = plan_repair(bodyless)
    checks.append(("POSITIVE (measured shape): a role row carrying NONE of its declared body is planned "
                   "for HOLD, and is NOT counted as a committed sidecar row",
                   len(pb["moves"]) == 1 and pb["moves"][0]["to"] == HOLD_SHELF
                   and pb["kept"][S4_GE_OUTPUT] == 1, True))
    mirror = {**base, S4_GE_OUTPUT: base[S4_GE_OUTPUT]
              + [{"fb_id": "g" * 64, "name": "Bug1681", "content_type": "principle"}]}
    fm = faults(mirror)
    checks.append(("the MIRROR fault (BUG-1681) is caught in the opposite direction, and the repair "
                   "does NOT silently move a sidecar row",
                   len(fm) == 1 and "growth_edges" in fm[0] and plan_repair(mirror)["moves"] == [], True))
    dup = {**base, S4_QUARANTINE_OUTPUT: base[S4_QUARANTINE_OUTPUT]
           + [{"fb_id": "a" * 64, "name": "Same Id", "content_type": "principle"}]}
    checks.append(("a record in TWO populations is a fault (partition), even when both stamps are legal",
                   any("BOTH" in x for x in faults(dup)), True))
    declared = {**mirror}
    checks.append(("a DECLARED exclusion (BUG-1681's own receipt) clears the fault it names",
                   faults(declared, allowed={S4_GE_OUTPUT: {"g" * 64}}) == [], True))
    empty = {**base, ck: []}
    checks.append(("an EMPTY principle population is refused, not silently passed",
                   any("EMPTY" in x for x in faults(empty)), True))
    # BUG-1685: a repair that rewrites the checkpoint OWNS the resume guard's scalar. Two controls on a real
    # temp dir, because the defect is a FILE PAIR and no in-memory fixture can show it.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tdp = Path(td)
        safe_write_jsonl(tdp / ck, base[ck])
        (tdp / (ck + ".state.json")).write_text(json.dumps({"record_count": 3435}), encoding="utf-8")
        got = sync_state_scalar(tdp)
        checks.append(("BUG-1685 POSITIVE: a state scalar that disagrees with the bytes is reconciled",
                       got == {"before": 3435, "after": 1}, True))
        before_bytes = (tdp / (ck + ".state.json")).read_bytes()
        got2 = sync_state_scalar(tdp)
        checks.append(("BUG-1685 HARD NEGATIVE: a scalar that already AGREES is not rewritten (no gratuitous write)",
                       got2 == {"before": 1, "after": 1} and (tdp / (ck + ".state.json")).read_bytes() == before_bytes, True))
    for label, got, want in checks:
        print(("  ✅ " if got == want else "  ❌ ") + label)
    bad = [c for c in checks if c[1] != c[2]]
    print(f"{len(checks) - len(bad)}/{len(checks)} controls passed")
    return 0 if not bad else 1


def main(argv: list[str]) -> int:
    run_dir = ROOT / "knowledge pipeline" / "stage4_merge" / (argv[1] if len(argv) > 1 and not argv[1].startswith("-") else "corpus-pass-20261112")
    if "--selftest" in argv:
        return _selftest()
    pops = populations(run_dir)
    f = faults(pops, allowed=declared_allowances(run_dir))
    plan = plan_repair(pops)
    print(f"S4 population contract — {run_dir.name}")
    for name, role in ROLE_ARTIFACTS.items():
        print(f"  {name:28s} {len(pops[name]):6d} rows  declares {role}")
    print(f"  {HOLD_SHELF:28s} {len(pops[HOLD_SHELF]):6d} rows  declares NO role (never a commit source)")
    print(f"faults: {len(f)}")
    for line in f:
        print("  ❌ " + line)
    if not plan["moves"]:
        print("plan: nothing to move")
    else:
        print(f"plan: {len(plan['moves'])} move(s)")
        for m in plan["moves"]:
            print(f"  → {m['fb_id'][:12]} [{m['content_type']}] {m['from']} → {m['to']}  {m['name'][:52]!r}")
    if "--apply" in argv:
        receipt = apply_repair(run_dir, plan)
        after = receipt.get("counts") or {}
        print("applied: " + ", ".join(f"{k} → {v}" for k, v in sorted(after.items()))
              + f"; receipt → {run_dir.name}/{RECEIPT_NAME}")
        print(f"faults after: {len(faults(populations(run_dir), allowed=declared_allowances(run_dir)))}")
        return 0
    return 0 if not f else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
