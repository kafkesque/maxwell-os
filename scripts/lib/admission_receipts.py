"""THE RECEIPT-READING LAYER - moved VERBATIM out of `scripts/apply_admission.py` (T-221/BUG-746).

WHY THIS MODULE EXISTS, IN ONE MEASUREMENT. The applier reached 152,894 chars against the deep reviewer's declared
cap of 100,000 (`config/r5_review_gate.yaml#tiers.deep.max_source_chars`), and `scripts/check_r5_verdicts.py --staged`
treats OVERSIZED as mechanical and unexemptable: the module did not become wrong, it became UNREVIEWABLE, and an
unreviewable module is uncommittable. So no fix to the admission lane could land at all - BUG-1409 order 2 was the
first act to discover it. The seam the code had already drawn was taken: READING receipts is one job, DECIDING and
PERFORMING an act is another.

WHAT IS NOT CHANGED. Both functions are byte-identical to the ones they replace, `apply_admission` re-imports them,
and every caller and every control resolves the same names - the move's acceptance test is the applier's own 85
known-answer controls, not the diff. The ONE late import (`ApplierError`) is deliberate: the error vocabulary belongs
to the writer, this module only raises it, and importing it at module scope would make the two modules a cycle.
"""
from __future__ import annotations

import json
from typing import Any


def read_receipts(decl: dict[str, Any]) -> list[dict[str, Any]]:
    """Every record every receipt carries — ONE reader for the indexes built from them (never a second derivation).

    A receipt this writer cannot read is LOUD (C16): it may not be treated as "no receipt", because that is how a
    rerun becomes a licence to overwrite bytes nobody can account for.
    """
    #: late, because BOTH names are the writer's (`resolve_root` resolves a declared root against the project):
    #: importing them at module scope would make the reader and the writer one import cycle.
    from apply_admission import ApplierError, resolve_root
    base = resolve_root(decl["receipt_prefix"])
    folder, stem = base.parent, base.name
    records: list[dict[str, Any]] = []
    if not folder.is_dir():
        return records
    for path in sorted(folder.glob(f"{stem}*{decl['receipt_extension']}")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            # C16: a receipt this writer cannot read is LOUD - it may not be treated as "no receipt".
            raise ApplierError(f"FATAL: receipt {path} cannot be read ({type(exc).__name__}: {exc})") from exc
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                #: BUG-927: A TORN TAIL IS NOT A CORRUPT RECEIPT. MEASURED 2026-10-18: this reader parses the
                #: receipt a RUNNING batch is still appending to (the day's own file grew 276 -> 422 records while
                #: the owner's tranches ran), so the LAST line can be half-written at the instant it is read. The
                #: old rule made that a FATAL "receipt carries a line that is not JSON" — a false fault, of exactly
                #: the shape that sends the owner round the loop again. Only the FINAL line may be skipped, and it
                #: is NAMED on the way past; every earlier line stays FATAL, because an interior gap is corruption
                #: and silence about it is how a rerun becomes a licence to overwrite bytes nobody can account for.
                if index == len(lines) - 1:
                    print(f"NOTE: {path.name} ends mid-line (a batch is still writing it) — that partial line is "
                          f"not a record yet and is not read; every earlier line parsed")
                    continue
                raise ApplierError(f"FATAL: receipt {path} carries a line that is not JSON: {line[:80]!r}") from exc
            record["_receipt"] = path.name
            records.append(record)
    return records


def receipt_index(decl: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Every target a previous run accounted for, by target path — the only thing that makes a rerun honest.

    A LATER REFUSAL MAY NOT ERASE AN EARLIER ADMISSION (BUG-932, MEASURED 2026-10-18 on the day's own receipt).
    The index was written LAST-WINS, so this ordinary sequence hid an admitted work from its own record:

        applied  …/Financial/Start-Up-Programme-Finance-Workbook-January-2013.docx  (md_sha256 e7ad6ab1…)
        refused  …/Financial/Start-Up-Programme-Finance-Workbook-January-2013.md    (no digest)

    Both rows write the SAME markdown target (the work is in the library twice: as the .docx that was converted and
    as the .md that is already a work). The refusal was itself a false fault of the old pre-BUG-928 code, but it did
    not merely linger: it OVERWROTE the applied record in the index, so every later run read "the markdown target
    already exists and NO receipt accounts for it" about a file whose admission was accounted for twice over. An
    index that lets a record with NO BYTES outrank a record WITH them is asking the weaker evidence first.

    So the rank is the evidence: `applied`/`already_applied` (a target proved by digest) outrank `failed`/`refused`
    (an attempt that proved nothing), and within a rank the last record wins (a later re-admission is the current
    truth). A target whose ONLY record is a refusal still refuses — the refusal is not ignored, it is only not
    allowed to speak louder than an admission.
    """
    rank = {"applied": 2, "already_applied": 2, "failed": 1, "refused": 1}
    index: dict[str, dict[str, Any]] = {}
    for record in read_receipts(decl):
        state = str(record.get("state") or "")
        if state not in rank:
            continue
        for path in (str(record.get("md_target") or ""), str(record.get("container_target") or "")):
            if not path:
                continue
            prior = index.get(path)
            if prior is None or rank[state] >= rank.get(str(prior.get("state") or ""), 0):
                index[path] = record
    return index
