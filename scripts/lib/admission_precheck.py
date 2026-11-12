#!/usr/bin/env python3
"""admission_precheck.py — the questions that can be asked BEFORE the copy is spent (BUG-1418).

WHY THIS MODULE EXISTS. MEASURED 2026-11-12 over the last three admission receipts: **44 of 135 rows were `skipped`
because their bytes carry no extractable text layer**, and every one of them had already been COPIED into the corpus
and then moved out to the quarantine. The copy was paid to learn a fact ~1 s of reading answers, and the quarantine
grew at the refusal rate (BUG-1410's class). BUG-886 taught the same lesson one question earlier — a 137 MB truncated
`.epub` was copied and then failed S0 — and its fix ("ask BEFORE the copy; the refusal is cheap and the copy is
not") is the rule this module follows.

WHY IT IS A MODULE. `scripts/apply_admission.py` stood at 99,037 chars against the R5 deep tier's declared 100,000
floor (BUG-1416): a precheck written in place would have taken the tree's most consequential writer past the point
where any reviewer can be sent it. Extracted, the applier gains the headroom and this file is small enough to be
judged on its own.

WHAT IT DOES NOT DO. It does not reinterpret the policy. The text-layer question is `stage0_convert.probe_text_layer`
— the SAME instrument, the SAME declared window (`probe_pages`, then `probe_window_pages`) and the SAME floor
(`min_chars`), read from the same one home — so it cannot reach a verdict the stage would not, only reach it earlier.
The GROUNDS travel with the verdict (`text_probe_identity`), because BUG-1409 settled that a skip is a READING:
decided only while the parameters it was taken under are still in force.
"""
from __future__ import annotations

from pathlib import Path

from pipeline.pipeline_paths import S0_TEXT_MIN_CHARS, S0_TEXT_SCAN_POLICY, text_probe_identity


def precopy_text_refusal(source: Path, kind: str) -> tuple[str, dict[str, int]] | None:
    """S0's OWN text-layer question, asked BEFORE the copy is spent — (sentence, grounds) or None (BUG-1418).

    MEASURED 2026-11-12 over the last three receipts: 44 of 135 rows were `skipped` because their bytes carry no
    extractable text layer, and every one of them had ALREADY been copied into the corpus and then moved out to the
    quarantine — the copy was paid to learn a fact ~1 s of reading answers, and the quarantine grew because the
    refusal rate did (BUG-1410's class). The 137 MB truncated-`.epub` lesson (BUG-886) was the same lesson one
    question earlier: ask BEFORE the copy, and the refusal is cheap.

    THE QUESTION IS NOT RE-IMPLEMENTED. It is `stage0_convert.probe_text_layer` — the SAME instrument, the SAME
    declared window (`probe_pages` then `probe_window_pages`) and the SAME floor (`min_chars`), read from the same
    one home — so this cannot reach a different verdict than the stage would, it can only reach it earlier. The
    GROUNDS come back with it (`text_probe_identity`), because BUG-1409 settled that a skip is a READING: it is
    decided only while the parameters it was taken under are still in force, and a receipt without them would
    either honour the verdict forever or never.

    FAIL-CLOSED, TWICE. A probe that cannot run returns None and the row proceeds exactly as before (poppler absent,
    an unreadable page window); a policy other than `skip` — say `ocr` — is not second-guessed here at all.
    """
    if kind.lower() != "pdf" or S0_TEXT_SCAN_POLICY != "skip":
        return None
    from pipeline.stage0_convert import (
        probe_text_layer,  # late: a heavy reader only a pdf act needs
    )
    probe = probe_text_layer(source)
    if probe is None or probe[0] >= S0_TEXT_MIN_CHARS:
        return None
    return (f"image-heavy scan ({probe[0]} selectable chars on the first {probe[1]} pages) — skipped by "
            f"scan_policy=skip; NOTHING was copied and nothing is owed", text_probe_identity())


