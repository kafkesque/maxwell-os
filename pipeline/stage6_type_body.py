#!/usr/bin/env python3
"""stage6_type_body.py — what a role's `type_body` IS, and what this build DECLARES un-backfilled (D-2943/F5.4).

WHY THIS MODULE EXISTS (T-420, method of T-221). `pipeline/stage6_commit.py` sat 687 bytes past the 100,000-byte R5
source cap (BUG-1492), and a module past that cap could not be whole-file reviewed while its own size blocked the
diff route too (BUG-1498). These two functions are a COHESIVE pair about ONE subject (the ontology's body contract for
a content_type, and the honest declaration of the rows this build leaves NULL); they have no consumer inside
`stage6_commit.py` that needs them local, and they are pure apart from a READ-ONLY sqlite handle. Moving them here
returns the parent under the cap WITHOUT touching a call site: the parent re-exports both names, so
`from pipeline.stage6_commit import build_type_body` keeps working byte-for-byte (how `tests/test_non_fb_commit.py`
imports it).

WHAT DID NOT MOVE, DELIBERATELY. Everything that writes, every schema/DDL, and the whole `run_stage6` orchestrator
stay in the parent: a cap is paid by moving COHESION, never by splitting an act from its verification.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from pipeline.content_types import type_body_fields  # D-2943: the role->body-field ontology (C21)
from pipeline.serving_gate import (
    content_types_without_factual_claim,  # D-2942: the roles with no NLI factual claim (C12)
)

__all__ = ["build_type_body", "_legacy_type_body_null"]


def build_type_body(fb: dict) -> str | None:
    """The role-specific body as a JSON object string (D-2943); None when the role declares none.

    The field list comes from the ONTOLOGY (`config/content_types.yaml::s2_body_fields` minus
    `core_body`, via `pipeline.content_types.type_body_fields`) — it is never re-declared here (C12).
    Only fields PRESENT on the record are kept: an absent key must not become a fabricated "" (that is
    exactly how slop enters a store — a field nobody extracted reading as extracted).

    FAIL-LOUD: a role being committed that declares no body fields is a config/ontology regression,
    not an empty body (C16).
    """
    content_type = str(fb.get("content_type") or "")
    fields = type_body_fields(content_type)
    if not fields:
        raise RuntimeError(
            f"type_body: content_type {content_type!r} declares no s2_body_fields outside core_body — "
            "refusing to commit a role whose body contract the ontology does not declare (C12/C16). "
            "Fix config/content_types.yaml, do not invent a body here."
        )
    body = {f: fb[f] for f in fields if fb.get(f) not in (None, "")}
    return json.dumps(body, ensure_ascii=False, sort_keys=True) if body else None


def _legacy_type_body_null(db_path: Path, run_id: str) -> dict:
    """Declare the rows this build does NOT back-fill (F5.4), so the gap is visible, not silent.

    The 14 `tool_instruction` rows already in the store predate the `type_body` column. They are the
    BUG-714 mislabels (code snippets, not tool instructions) and are slated for retype; back-filling
    them here would entangle THIS change with that decision. Counted and reported instead.
    """
    if not db_path.exists():
        return {"count": 0, "content_types": {}}
    roles = sorted(content_types_without_factual_claim())
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        has_table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='fbs'"
        ).fetchone()
        if not has_table:
            return {"count": 0, "content_types": {}}
        columns = {r[1] for r in conn.execute("PRAGMA table_info(fbs)")}
        placeholders = ",".join("?" for _ in roles)
        if "type_body" not in columns:
            # Pre-migration store: the column does not exist yet, so EVERY row of these roles is
            # un-backfilled. Reported as such instead of crashing or silently reporting zero.
            rows = list(conn.execute(
                f"SELECT content_type, COUNT(*) FROM fbs WHERE content_type IN ({placeholders}) GROUP BY 1",
                roles,
            ))
            note = ("type_body column absent (pre-migration): every row of these roles is "
                    "un-backfilled (BUG-714 retype owns them)")
        else:
            rows = list(conn.execute(
                f"SELECT content_type, COUNT(*) FROM fbs "
                f"WHERE content_type IN ({placeholders}) AND (type_body IS NULL OR type_body = '') "
                f"GROUP BY 1",
                roles,
            ))
            note = ("pre-dates the type_body column; BUG-714 retype owns them "
                    "(governance/FORENSIC_AUDIT_D2590_20261012.md F5.4)")
    finally:
        conn.close()
    return {"count": sum(r[1] for r in rows), "content_types": {r[0]: r[1] for r in rows}, "note": note}
