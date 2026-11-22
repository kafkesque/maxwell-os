"""non_fb_tier_declaration.py — a run's DECLARED-EMPTY non-principle tier, and the checks that make it falsifiable.

BUG-1681. MEASURED 2026-11-21 (run corpus-pass-20261112): `growth_edges.jsonl` holds 4 extracted records, all
stamped `content_type: principle`, so the D2590 tier's RULE 1 excludes every one of them; `process_templates` /
`process_instances` / `tool_instructions` are genuinely ZERO. The tier therefore commits 0 rows, and the commit
gate's "0 tier rows is never a no-op" rule HOLDs S6 — correctly, because a silent zero is indistinguishable from a
broken loader.

THE REPAIR IS NOT TO RELABEL THE FOUR. Their `content_type` is what extraction decided; rewriting it to make the
tier non-empty is ontological drift, and it would commit unverified rows under a role nobody measured. It is also
not to flip `stage6.commit_non_fb_types` off: a global flip disables the tier for the NEXT corpus too, which moves
the silence from one run to every run.

THE REPAIR IS A DECLARATION THE MACHINE CAN CHECK. The run writes `non_fb_tier_declaration.json` naming each
excluded record, where it survives, and the owner word that admitted the exclusion. Every claim in it is then
checked against the loader's OWN measurement — never against the file itself — so the declaration can only admit a
commit it happens to describe:

  · the declaration KIND is from a closed vocabulary;
  · the run it declares is the run being committed;
  · an `owner_word` exists (an exclusion nobody admitted is not a declaration);
  · the declared fb_ids EQUAL the loader's excluded set, in BOTH directions — an undeclared drop fails, and a
    declaration naming a row this run never saw fails (it describes a different corpus);
  · each declared `stamped_content_type` EQUALS the sidecar's own value (the declaration quotes the row, not a
    memory);
  · each `preserved_at` EXISTS and CONTAINS the row (a preservation claim that does not hold is the silent loss
    wearing a receipt — the natural mistake being an EMPTY sidecar materialised by BUG-1680's workaround);
  · no declaration of the DECLARED-EMPTY kind sits beside COMMITTED rows (a stale zero is a false statement;
    a `named_exclusions` declaration is a claim about NAMED RECORDS, so it survives a non-empty tier — D-3614).

WHY THIS IS A MODULE AND NOT A FUNCTION IN THE WRITER (T-221 / check_review_class): `pipeline/stage6_commit.py`
was already within 300 bytes of the 100,000-byte whole-file review cap, so the rule moves to its own home rather
than pushing the writer past a cap that exists to keep it reviewable. One home for the rule (D-3136): the pre-S6
gate and S6 itself call THESE functions, so a declaration that admits the gate cannot be read differently at the
write.

THE TIER THIS DECLARATION GOVERNS — D2590 / D-2942 / D-2943 (moved verbatim from
`pipeline/stage6_commit.py` on 2026-11-21, so the writer stays under the 100,000-byte whole-file review cap,
T-221; the writer now holds a one-line pointer to this home):

# D2590 / D-2942 / D-2943 — THE NON-PRINCIPLE (procedural + episodic) COMMIT TIER
WHY THIS EXISTS (measured 2026-10-12, run rechunk-v4-20260929): S4 ROUTES non-principle objects into
sidecar JSONL files, and S6 ingested ONLY checkpoint.jsonl. So 1,049 extracted records (PT 774 /
PI 156 / TI 94 / GE 25) sat on disk — extracted, routed, written, NEVER committed, NEVER indexed,
NEVER retrievable — while the store reported a complete 6,591 rows. That silence is the defect
(C16/C23): the corpus read as "knowledge only, no procedures" when the procedures had been
extracted months earlier. The three rules below are the whole fix, and each is config- or
ontology-driven (C12), fail-loud (C16) and receipted (no silent drop).

  RULE 1 — SELECT BY THE ROW'S OWN `content_type`, never by the file it happens to sit in.
           Measured: growth_edges.jsonl holds 187 `principle` rows and process_templates.jsonl
           holds 9; a whole-file ingest would commit mislabelled, unverified rows as non-FB objects.
  RULE 2 — THE QUARANTINE SHELF IS NEVER A SOURCE (D2616): quarantined.jsonl is a HOLD shelf.
  RULE 3 — IDEMPOTENT (C23): the WRITE is skipped for an fb_id the store already holds (the caller
           records ALREADY_STORED) and a repeated fb_id inside a sidecar keeps its first occurrence.
           Measured today: 0 internal duplicates, so rule 3 removes nothing NOW — it exists for the
           NEXT run, and the dry run proves a second pass inserts 0 rows.
  RULE 4 — THE TIER IS A PROPERTY OF THE RUN, NOT OF THE STORE'S HISTORY: a record already stored is
           STILL returned, because the S6 checkpoint and the Parquet snapshot must describe the run
           identically on every pass. MEASURED: omitting them made a re-run's checkpoint shrink
           13.8% and io_guard's SHRINK GUARD refused the write — the guard was right, and the fix
           belongs here, not in a force flag.

The rows carry NO S5 pass, because S5 verifies TRUTH CLAIMS and these roles carry none. Their
disposition is therefore NOT invented here: `serving_gate.derive_status(None, content_type=...)`
answers (QUARANTINE, s5_not_applicable) — NOT-APPLICABLE, not undecidable and never PASS (a
promotion would manufacture trust, R5/D2298) — and the pre-write comparator in `insert_fb` still
refuses any pair that is not the rule's own output (D-2942). Consequence, stated plainly: D2590
makes this knowledge PERSISTENT and EXPLICITLY retrievable (include_quarantine=True + the
`content_type` facet), not default-served. Default-serving it is a VERIFICATION-DESIGN question
(how IS a tool instruction verified?) and remains owner-gated (BUG-714 contract, A1/A3).
"""

from __future__ import annotations

import json
from pathlib import Path

from pipeline.pipeline_paths import S4_DIR

ROOT = Path(__file__).resolve().parent.parent  # `preserved_at` is repo-relative (C12: no absolute paths in data)
NON_FB_TIER_DECLARATION_FILE = "non_fb_tier_declaration.json"
NON_FB_DECLARATION_KINDS = (
    # The tier commits ZERO rows, and these N records are why. The claim is "the tier is EMPTY",
    # so a committed tier row falsifies it outright (the stale check below).
    "declared_empty_with_named_exclusions",
    # The tier commits rows AND these N records are still excluded, each with its preserved_at.
    # D-3614 (2026-11-22): the exclusion is a claim about NAMED RECORDS, not about the tier's size —
    # so it survives a tier that is non-empty. Added because the blanket stale check read a
    # `named_exclusions` declaration as a lie the moment the D-3614 population repair put ONE
    # growth_edge-stamped record back into growth_edges.jsonl; the claim had not changed, only the
    # population the claim was written against. Re-cut the declaration, never relax the exclusion.
    "named_exclusions",
)
# The kinds whose ENTIRE claim is "the tier is empty" — only these are falsified by a committed row.
EMPTY_TIER_KINDS = ("declared_empty_with_named_exclusions",)


def load_non_fb_tier_declaration(run_id: str) -> dict | None:
    """The run's declared non-principle tier shape, or None when the run declares nothing."""
    path = S4_DIR / run_id / NON_FB_TIER_DECLARATION_FILE
    if not path.exists():
        return None
    try:
        decl = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"BUG-1681: {path} is not standalone JSON ({exc}) — a declaration that cannot be parsed cannot be "
            "checked, so it cannot admit a commit (C16)."
        ) from exc
    if not isinstance(decl, dict):
        raise RuntimeError(f"BUG-1681: {path} must hold a JSON object, not {type(decl).__name__}")
    decl["__path"] = str(path)
    return decl


def verify_non_fb_tier_declaration(declaration: dict, receipt: dict) -> list[str]:
    """Check a declared empty tier against the loader's own measurement. Returns problem strings (empty = ok)."""
    problems: list[str] = []
    where = declaration.get("__path") or NON_FB_TIER_DECLARATION_FILE
    kind = str(declaration.get("declaration") or "")
    if kind not in NON_FB_DECLARATION_KINDS:
        problems.append(
            f"{where}: unknown declaration {kind!r} — admitted kinds are {list(NON_FB_DECLARATION_KINDS)}"
        )
    if str(declaration.get("run_id") or "") != str(receipt.get("run_id") or ""):
        problems.append(
            f"{where}: declares run {declaration.get('run_id')!r} but this commit is {receipt.get('run_id')!r} — "
            "a declaration only describes its own run"
        )
    if not str(declaration.get("owner_word") or "").strip():
        problems.append(f"{where}: no `owner_word` — an exclusion nobody admitted is not a declaration")

    if kind in EMPTY_TIER_KINDS and int(receipt.get("tier_rows") or 0) > 0:
        problems.append(
            f"{where}: declares an EMPTY tier while the loader committed {receipt.get('tier_rows')} row(s) — a "
            "stale declaration is a false statement (remove or re-cut it, never leave it standing); a declaration "
            "that NAMES records rather than counting the tier must use the `named_exclusions` kind (D-3614)"
        )

    declared = declaration.get("excluded_records")
    if not isinstance(declared, list) or not declared:
        problems.append(f"{where}: `excluded_records` must be a non-empty list — an empty declaration says nothing")
        return problems

    measured = {
        str(r.get("fb_id") or ""): r
        for r in receipt.get("excluded", {}).get("not_a_commit_role_records", [])
    }
    declared_ids = [str(r.get("fb_id") or "") for r in declared if isinstance(r, dict)]
    if len(set(declared_ids)) != len(declared_ids):
        problems.append(f"{where}: the same fb_id is declared twice")
    missing = sorted(set(measured) - set(declared_ids))
    extra = sorted(set(declared_ids) - set(measured))
    if missing:
        problems.append(
            f"{where}: {len(missing)} row(s) are excluded by the loader but NOT declared (the undeclared drop this "
            f"file exists to prevent): {missing[:5]}"
        )
    if extra:
        problems.append(
            f"{where}: {len(extra)} declared row(s) are not excluded by this run's loader — the declaration "
            f"describes a corpus that is not being committed: {extra[:5]}"
        )
    for rec in declared:
        if not isinstance(rec, dict):
            problems.append(f"{where}: every `excluded_records` entry must be an object")
            continue
        fid = str(rec.get("fb_id") or "")
        if not fid:
            problems.append(f"{where}: an entry carries no fb_id")
            continue
        truth = measured.get(fid)
        if truth and str(rec.get("stamped_content_type") or "") != str(truth.get("stamped_content_type") or ""):
            problems.append(
                f"{where}: {fid[:16]} declares content_type {rec.get('stamped_content_type')!r} but the sidecar says "
                f"{truth.get('stamped_content_type')!r} — the declaration must quote the row, not a memory"
            )
        preserved = str(rec.get("preserved_at") or "")
        if not preserved:
            problems.append(
                f"{where}: {fid[:16]} names no `preserved_at` — an exclusion must say where the record survives"
            )
            continue
        path = Path(preserved) if Path(preserved).is_absolute() else ROOT / preserved
        if not path.exists():
            problems.append(f"{where}: {fid[:16]} declares preserved_at {preserved!r}, which does not exist")
        elif fid not in path.read_text(encoding="utf-8", errors="replace"):
            problems.append(
                f"{where}: {fid[:16]} is not present in its declared preserved_at {preserved!r} — a preservation "
                "claim that does not hold is exactly the silent loss (C16)"
            )
    return problems


def surface_run_declaration(run_id: str, receipt: dict) -> dict | None:
    """Attach the run's declared-empty tier to S6's receipt, and SAY it. Returns the declaration or None.

    WHY S6 ITSELF MUST SPEAK (BUG-1681): the pre-S6 gate is a door, and a door that is not in the room prints
    nothing. S6 would otherwise log "non-principle tier: 0 row(s)" — the exact sentence that let four extracted
    records look like a no-op — so the declaration is verified against the SAME loader measurement the gate used
    (one home), printed by name, and carried into the S6 receipt record.
    """
    decl = load_non_fb_tier_declaration(run_id)
    if decl is None:
        return None
    problems = verify_non_fb_tier_declaration(decl, receipt)
    receipt["run_declaration"] = {
        "kind": decl.get("declaration"),
        "owner_word": decl.get("owner_word"),
        "excluded_records": [
            {"fb_id": r.get("fb_id"), "name": r.get("name"), "preserved_at": r.get("preserved_at")}
            for r in (decl.get("excluded_records") or []) if isinstance(r, dict)
        ],
        "problems": problems,
        "declared_at": decl.get("__path"),
    }
    if problems:
        print(f"❌ BUG-1681: the run's tier declaration does not hold ({len(problems)} problem(s)) — a commit of "
              f"this run's non-principle tier would be a silent drop: {problems[:3]}")
    else:
        print(f"⚠️  BUG-1681: this run DECLARES an empty non-principle tier with "
              f"{len(decl.get('excluded_records') or [])} named exclusion(s); owner word {decl.get('owner_word')!r}")
    return decl
