#!/usr/bin/env python3
"""stage6_declaration_selftest.py — known-answer controls for the BUG-1681 run-declaration verifier.

WHY THIS FILE EXISTS (owner-approved instrument class rule, 2026-11-21). Every instrument that
admits a commit must ship a `--selftest` carrying a known positive from the real corpus AND the
hardest realistic negative — not the easiest one. This session lost three instruments to the easy
negative (7-word shingle, vocabulary Jaccard, sentence containment: each scored its easiest
negative correctly and its hardest one wrong), so the rule is mechanical from here on: the controls
below are the negatives that would actually occur, and each one is a shape the live corpus can take.

THE NEGATIVES, each a real failure mode rather than a hypothetical:
  1 UNDECLARED DROP  the sidecar gains a 5th mis-stamped row and the declaration still names 4 —
                     the exact silent loss the declaration exists to prevent.
  2 FOREIGN CLAIM    the declaration names a row this run's loader never saw — a promise about a
                     corpus that is not being committed.
  3 FALSE PRESERVATION the declared `preserved_at` exists but does not contain the row (the natural
                     mistake: pointing at a sidecar that was materialised EMPTY, BUG-1680) — a
                     preservation claim that does not hold is the silent loss wearing a receipt.
  4 STALE DECLARATION rows DO commit while the declaration still says the tier is empty.
  5 NO OWNER WORD    an exclusion nobody admitted.
  6 TYPE DRIFT       the declaration quotes a content_type the sidecar does not carry.

The verifier lives in `pipeline/stage6_commit.py` (one home, D-3136); this module only asks it
questions, so a control cannot drift from the rule it tests.
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.non_fb_tier_declaration import (  # noqa: E402
    verify_non_fb_tier_declaration,
)


def _receipt(*rows: tuple[str, str], tier_rows: int = 0) -> dict:
    return {
        "run_id": "run-SELFTEST",
        "tier_rows": tier_rows,
        "excluded": {
            "not_a_commit_role": len(rows),
            "not_a_commit_role_by_content_type": {"principle": len(rows)},
            "not_a_commit_role_records": [
                {
                    "fb_id": fid,
                    "name": f"row {fid}",
                    "stamped_content_type": ct,
                    "source_sidecar": "growth_edges.jsonl:1",
                }
                for fid, ct in rows
            ],
        },
    }


def _declaration(records: list[dict], **over: object) -> dict:
    decl = {
        "__path": "selftest/non_fb_tier_declaration.json",
        "schema_version": "1.0",
        "run_id": "run-SELFTEST",
        "declaration": "declared_empty_with_named_exclusions",
        "owner_word": "approved 2026-11-21 (option a)",
        "excluded_records": records,
    }
    decl.update(over)
    return decl


def _rec(fid: str, ct: str, preserved_at: str) -> dict:
    return {"fb_id": fid, "name": f"row {fid}", "stamped_content_type": ct, "preserved_at": preserved_at}


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        hold = Path(td) / "growth_edges.jsonl"
        hold.write_text('{"fb_id":"aaa1"}\n{"fb_id":"bbb2"}\n', encoding="utf-8")
        empty = Path(td) / "process_templates.jsonl"
        empty.write_text("", encoding="utf-8")

        good_rows = [_rec("aaa1", "principle", str(hold)), _rec("bbb2", "principle", str(hold))]
        receipt = _receipt(("aaa1", "principle"), ("bbb2", "principle"))

        controls: list[tuple[str, bool, str]] = []

        # KNOWN POSITIVE — the real corpus shape: two excluded rows, both declared, both on disk.
        p = verify_non_fb_tier_declaration(_declaration(list(good_rows)), receipt)
        controls.append(("known positive: both excluded rows declared and present -> PASS", not p, str(p)))

        # 1 UNDECLARED DROP — the sidecar gained a row the declaration does not name.
        p = verify_non_fb_tier_declaration(
            _declaration([good_rows[0]]), _receipt(("aaa1", "principle"), ("bbb2", "principle"))
        )
        controls.append((
            "hard negative 1: an UNDECLARED exclusion is refused (the silent drop)",
            any("NOT declared" in s for s in p),
            str(p),
        ))

        # 2 FOREIGN CLAIM — the declaration names a row this run never excluded.
        p = verify_non_fb_tier_declaration(
            _declaration(list(good_rows) + [_rec("ccc3", "principle", str(hold))]),
            _receipt(("aaa1", "principle"), ("bbb2", "principle")),
        )
        controls.append((
            "hard negative 2: a row this run never excluded is refused (a promise about another corpus)",
            any("not excluded by this run" in s for s in p),
            str(p),
        ))

        # 3 FALSE PRESERVATION — preserved_at exists but does not hold the row.
        p = verify_non_fb_tier_declaration(
            _declaration([_rec("aaa1", "principle", str(empty)), good_rows[1]]),
            _receipt(("aaa1", "principle"), ("bbb2", "principle")),
        )
        controls.append((
            "hard negative 3: preserved_at that does not contain the row is refused (an empty sidecar)",
            any("not present in its declared preserved_at" in s for s in p),
            str(p),
        ))

        # 4 STALE DECLARATION — rows commit while the declaration says the tier is empty.
        p = verify_non_fb_tier_declaration(
            _declaration(list(good_rows)),
            _receipt(("aaa1", "principle"), ("bbb2", "principle"), tier_rows=2),
        )
        controls.append((
            "hard negative 4: a stale declaration beside committed rows is refused",
            any("stale declaration" in s for s in p),
            str(p),
        ))

        # 5 NO OWNER WORD — the exclusion nobody admitted.
        p = verify_non_fb_tier_declaration(_declaration(list(good_rows), owner_word="  "), receipt)
        controls.append((
            "hard negative 5: no owner word -> refused",
            any("owner_word" in s for s in p),
            str(p),
        ))

        # 6 TYPE DRIFT — the declaration quotes a content_type the sidecar does not carry.
        p = verify_non_fb_tier_declaration(
            _declaration([_rec("aaa1", "growth_edge", str(hold)), good_rows[1]]), receipt
        )
        controls.append((
            "hard negative 6: a quoted content_type the sidecar does not carry is refused",
            any("the sidecar says" in s for s in p),
            str(p),
        ))

        # 7 UNKNOWN KIND — the vocabulary is closed, so a new kind cannot slip in by spelling.
        p = verify_non_fb_tier_declaration(
            _declaration(list(good_rows), declaration="declared_empty"), receipt
        )
        controls.append((
            "hard negative 7: an undeclared declaration kind is refused",
            any("unknown declaration" in s for s in p),
            str(p),
        ))

        # 8 D-3614 NAMED EXCLUSIONS — the kind whose claim is about NAMED RECORDS, so a NON-EMPTY tier
        # does not falsify it. The positive half: the same four exclusions now sit beside ONE committed
        # tier row (the growth_edge record the population repair restored to its own sidecar).
        p = verify_non_fb_tier_declaration(
            _declaration(list(good_rows), declaration="named_exclusions"),
            _receipt(("aaa1", "principle"), ("bbb2", "principle"), tier_rows=1),
        )
        controls.append((
            "D-3614 positive: `named_exclusions` survives a NON-EMPTY tier (the claim is the records, not the count)",
            not p,
            str(p),
        ))

        # 9 D-3614 HARD NEGATIVE — the new kind must NOT buy amnesty: an UNDECLARED drop beside a
        # committed tier row is still refused. This is the control that stops the kind from becoming a
        # licence, and it is the one a reader would skip.
        p = verify_non_fb_tier_declaration(
            _declaration([good_rows[0]], declaration="named_exclusions"),
            _receipt(("aaa1", "principle"), ("bbb2", "principle"), tier_rows=1),
        )
        controls.append((
            "D-3614 hard negative: `named_exclusions` cannot hide an UNDECLARED drop",
            any("not declared" in s or "bbb2" in s for s in p),
            str(p),
        ))

    ok = 0
    for label, passed, detail in controls:
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
        if not passed:
            print(f"      verifier said: {detail}")
        ok += 1 if passed else 0
    print(f"{ok}/{len(controls)} stage6 declaration controls")
    return 0 if ok == len(controls) else 1


if __name__ == "__main__":
    sys.exit(selftest())
