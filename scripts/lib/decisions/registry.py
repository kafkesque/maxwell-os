"""What the REGISTER IS: record-level well-formedness, the CONTENT-derived stamp, the derived census, and
the registry's declared records-only shape.

WHY (BUG-402/D-2655). `total_decisions`, `summary`, `decisions_sha256_16` and `written_by` are REDUNDANT
DERIVED DATA: they must equal values computed from the records, which are the single source of truth. They
used to live in config/decisions.yaml, which is append_only, and every one of them changes on every mint - so
no position inside an append-only file was compatible with its prefix receipt (BUG-539 was the symptom, not
the disease). They live in the census now, and this module derives and CHECKS them. Performs no write:
`write_census` stays in the entry point, because the writer's identity is derived from that file's own path
(D-2693/BUG-583).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import yaml

from .constants import (
    CENSUS_COMPARED_KEYS,
    CENSUS_JSON,
    CENSUS_REQUIRED_KEYS,
    CENSUS_SCHEMA_VERSION,
    DECISIONS_YAML,
    MINT_PAYLOAD_KEYS,
    REGISTRY_DERIVED_KEYS,
    ROOT,
    STATES,
    WRITER,
)
from .vocabulary import (
    canonical_state,
    normalized_id,
    spelling_problems,
    vocabulary_problems,
)


def licence_names(because: str, tokens: list[str]) -> list[str]:
    """Every token the ORDERING decision does NOT speak in its own payload (D-2972 generalised).

    WHY (D-2972 generalised): a licence proves an act is ATTRIBUTABLE; it does not prove the act is the one the
    decision ordered. A licence naming no target would let one order cover any record, so the ordering record
    must SPEAK the id it orders - the discipline the mint gate already applies to a decision and its bugs.
    ONE reader answers this for every in-place route (D-2642): a state transition and a pin shrink cannot hold
    two different opinions about what "the decision names its subject" means.
    """
    decisions = [r for r in ((yaml.safe_load(DECISIONS_YAML.read_text(encoding="utf-8")) or {})
                             .get("decisions") or []) if isinstance(r, dict)]
    index = {normalized_id(r): r for r in decisions}
    record = index.get(normalized_id({"id": because}))
    if not record:
        return list(tokens)
    payload = payload_text(record)
    return [t for t in tokens if t not in payload]


def licence_names_target(because: str, target: str) -> bool:
    """True when the ORDERING decision's own payload NAMES the record it moves (the one-token case)."""
    return not licence_names(because, [target])


def bug_licence_names_target(bug_text: str, target: str) -> bool:
    """True when a BUG record's own text NAMES the record it moves - the bug-grain twin of licence_names_target.

    WHY THIS EXISTS (BUG-1571, MEASURED 2026-11-17). A decision minted BY ITS OWN BUG, rather than by an order that
    names it, is UN-AMENDABLE: the in-place route requires an ordering record that names its target, and D-3537 -
    minted the same day from BUG-1560 and BUG-1556 - is named by NO record in the registry at all (scanned: 1634
    decisions, zero hits). So the only repair route for its prose was a DEAD END, which C27 forbids and which D-3273
    clause 3 already answered for a different rail ("the remedy must stay reachable").

    The RULE IS UNCHANGED and that is the point: the ordering record must SPEAK ITS SUBJECT. What widens is the
    SUBJECT SET of "ordering record" - a bug record is an order too, and a bug that names the record it moves is the
    same evidence a decision would be. Nothing is relaxed: a blank licence is still refused at both grains.
    """
    return bool(str(target or "").strip()) and re.search(re.escape(str(target)), str(bug_text or "")) is not None


def record_problems(decisions: list) -> list[str]:
    """Well-formedness: duplicate normalised ids, duplicate spellings of the same fact, missing fields."""
    problems: list[str] = []
    seen: dict[str, list[str]] = {}
    for d in decisions:
        seen.setdefault(normalized_id(d), []).append(str(d.get("id")))
        if "status" in d:
            problems.append(
                f"{d.get('id')}: carries a redundant legacy 'status:' key alongside 'state:' - one fact in "
                f"two places with nothing reconciling them (BUG-483/RC-2)"
            )
        # Only the fields the census and the id namespace DEPEND on are required. `title` is NOT one of
        # them: ~558 records legitimately describe themselves with `description:`/`decision:` - asserting a
        # schema I cannot back is the same error this bug is about (a declaration not grounded in reality).
        if not str(d.get("id") or "").strip():
            problems.append("a record carries no id - it cannot be cited, counted, or reconciled")
        if not str(d.get("category") or "").strip():
            problems.append(f"{d.get('id')}: no 'category' - it would be silently filed under GOV")
    for key, spellings in seen.items():
        if len(spellings) > 1:
            problems.append(f"duplicate decision id {key} under {spellings} (C21: one token, one namespace)")
    return problems


def decisions_digest(decisions: list) -> str:
    """Return the 16-hex-char content digest of the decisions list (BUG-402).

    The digest is taken over the RECORDS ONLY, never over the file, so writing the stamp cannot
    change the value it stamps.
    """
    payload = json.dumps(decisions, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def recompute(data: dict) -> tuple[int, dict, str]:
    """Return (total, summary, decisions_digest) computed from data["decisions"]."""
    decisions = data.get("decisions") or []
    total = len(decisions)

    state_counts: dict[str, int] = {s.lower(): 0 for s in STATES}
    category_counts: dict[str, int] = {}
    for d in decisions:
        state = canonical_state(d).lower()
        state_counts[state] = state_counts.get(state, 0) + 1
        category = d.get("category")
        if not str(category or "").strip():
            raise SystemExit(
                f"FAIL-CLOSED (BUG-483): decision {d.get('id')!r} carries no 'category' - it would be "
                f"silently filed under GOV, so the by_category census would be wrong (D-404)"
            )
        category_counts[category] = category_counts.get(category, 0) + 1

    summary: dict = {
        "total": total,
        **state_counts,
        "by_category": dict(sorted(category_counts.items())),
    }
    return total, summary, decisions_digest(decisions)


def census_document(data: dict, total: int, summary: dict, digest: str, registry_text: str) -> dict:
    """The D-2655 census artifact: a PURE FUNCTION of the registry bytes, so a re-run is a no-op (D-2646).

    WHY A SECOND FILE EXISTS AT ALL. config/decisions.yaml is append_only and its handoff receipt is a PREFIX
    rule: the receipted bytes must be a prefix of the bytes on disk. `total_decisions`, `summary`,
    `decisions_sha256_16` and `last_sync` ALL change on every mint, so NO position inside an append-only file is
    compatible with a prefix rule while a derived value lives there (BUG-539) - the mint's mid-file insert is the
    symptom, not the disease. The census therefore leaves the registry.

    `source_sha256` is the sha256 of the WHOLE registry file, so a reader can prove WHICH bytes this document
    describes (D-382: a pin is bytes-on-disk -> digest, never a remembered string). NO generation timestamp is
    carried: a volatile field in a compared document makes every comparison a false witness. `last_sync` was REMOVED from this document in D-2655 HALF B for
    the same reason: a WHEN belongs in an append-only journal (the handoff receipts, the write journal),
    which cannot lie about the past because it is never rewritten. Post-D-2655 this document is the ONLY
    home of the census: the registry carries no derived field at all.

    `written_by` is the DECLARED writer of record for this artifact (config/artifact_ownership.yaml), which is
    this script - two declarations of one fact are joined here rather than trusted twice.
    """
    return {
        "schema_version": CENSUS_SCHEMA_VERSION,
        "source_path": DECISIONS_YAML.relative_to(ROOT).as_posix(),
        "source_sha256": hashlib.sha256(registry_text.encode("utf-8")).hexdigest(),
        "written_by": WRITER,
        "decisions_sha256_16": digest,
        "total_decisions": total,
        "summary": summary,
    }


def census_text(document: dict) -> str:
    """Render the census deterministically: fixed key order, 2-space indent, trailing newline."""
    ordered = {key: document[key] for key in CENSUS_REQUIRED_KEYS}
    return json.dumps(ordered, indent=2, ensure_ascii=False) + "\n"


def census_problems(document: dict, path: Path = CENSUS_JSON) -> list[str]:
    """Drift between the census ON DISK and the census DERIVED from the registry (D-2655, D-2646).

    ABSENT is the error, never an empty census (BUG-487): a derived artifact nobody can read is a defect that
    must fail loudly, and 'nothing found' has never been 'clean' here. Every broken shape gets a NAMED refusal,
    because 'exit != 0' alone cannot tell a named refusal from a traceback (the BUG-541/BUG-544 class). The key
    SET is checked in BOTH directions: a key this writer does not derive cannot be compared, so it is NAMED
    rather than ignored - an undetected extra key is how a stale count survives every comparison.
    """
    try:
        rel = path.relative_to(ROOT).as_posix()
    except ValueError:
        rel = str(path)   # out-of-tree (a control fixture): DECIDE, never raise (BUG-541)
    if not path.exists():
        return [rel + ": ABSENT - the registry's derived census has no home on disk; re-derive it with "
                + WRITER + " (a missing derived artifact is a defect, never an empty one - BUG-487)"]
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [rel + ": UNREADABLE (" + type(exc).__name__ + "): " + str(exc)]
    try:
        on_disk = json.loads(raw)
    except json.JSONDecodeError as exc:
        return [rel + ": does not parse as JSON at line " + str(exc.lineno) + " column " + str(exc.colno)
                + " (" + exc.msg + ")"]
    if not isinstance(on_disk, dict):
        return [rel + ": is a " + type(on_disk).__name__ + ", not a mapping - the census is a document"]
    missing = [k for k in CENSUS_REQUIRED_KEYS if k not in on_disk]
    if missing:
        return [rel + ": declares no " + ", ".join(repr(k) for k in missing) + " - a census missing a key cannot "
                "be compared field by field, and a defaulted census is not a census (D-2644)"]
    stray = sorted(k for k in on_disk if k not in CENSUS_REQUIRED_KEYS)
    if stray:
        return [rel + ': carries key(s) ' + str(stray) + ' that this writer does not derive - it emits exactly '
                + str(len(CENSUS_REQUIRED_KEYS)) + ' key(s) in a fixed order, so an extra key came from a hand '
                'edit or from an older schema, and a census nobody derives is how a stale count survives every '
                'comparison (D-2646/BUG-540). Re-derive with ' + WRITER]
    problems: list[str] = []
    for key in CENSUS_COMPARED_KEYS:
        if on_disk.get(key) != document.get(key):
            problems.append(rel + "." + key + ": declared " + str(on_disk.get(key)) + ", actual "
                            + str(document.get(key)) + " - re-derive with " + WRITER)
    return problems


def registry_shape_problems(data: dict) -> list[str]:
    """The POST-D-2655 contract of config/decisions.yaml: RECORDS ONLY, and the records well formed.

    D-2655 HALF B (2026-09-26). The derived fields left this file because it is append_only and its handoff
    receipt is a PREFIX rule, while total_decisions / summary / last_sync change on every mint - no position
    inside an append-only file is compatible with that (BUG-539). The ABSENCE of those keys is therefore not
    "nothing to check": it IS the contract, and a key that comes back is DRIFT, because the next mint would have
    to move bytes inside the receipted region. A rule that can never fire would be a comment (BUG-540), so this
    one was SEEN to refuse: with total_decisions restored to a copy of the registry, --check exits 1 naming it.
    """
    problems: list[str] = []
    back = sorted(k for k in REGISTRY_DERIVED_KEYS if k in data)
    if back:
        problems.append("derived key(s) " + str(back) + ": config/decisions.yaml is append_only with a PREFIX"
                        " receipt, so a derived field inside it makes every mint a mid-file rewrite"
                        " (BUG-539/D-2655) - the census is config/decisions_summary.json"
                        " (run: --strip-derived-head to restore the declared shape)")
    records = data.get("decisions")
    if not isinstance(records, list) or not records:
        problems.append("decisions: not a non-empty list of records - an empty registry is a defect, never an"
                        " empty success (BUG-487)")
        return problems
    problems.extend(record_problems(records))
    problems.extend(spelling_problems(records))
    problems.extend(vocabulary_problems())
    return problems


def _diff(data: dict, total: int, summary: dict, digest: str) -> list[str]:
    """The PRE-D-2655 head check: LIVE ONLY as the one-shot strip's precondition (D-2655 HALF B).

    Post-strip this file carries no derived field, so there is nothing here to diff. It is kept, and
    kept honest, because --strip-derived-head must refuse to migrate a header that is ALREADY wrong.
    """
    problems: list[str] = []
    if data.get("total_decisions") != total:
        problems.append(
            f"total_decisions: declared {data.get('total_decisions')!r}, actual {total}"
        )
    declared = data.get("summary") or {}
    for key, actual in summary.items():
        if key == "by_category":
            declared_cats = declared.get("by_category") or {}
            all_keys = sorted(set(declared_cats) | set(actual))
            for ck in all_keys:
                if declared_cats.get(ck) != actual.get(ck):
                    problems.append(
                        f"summary.by_category[{ck!r}]: declared "
                        f"{declared_cats.get(ck)!r}, actual {actual.get(ck)!r}"
                    )
        elif declared.get(key) != actual:
            problems.append(
                f"summary.{key}: declared {declared.get(key)!r}, actual {actual!r}"
            )
    # ONE-WAY IS NOT A JOIN (audit F6, MEASURED 2026-09-25): iterating only over the DERIVED keys let a
    # declared key that is no longer canonical survive every run without a word, so a state removed from the
    # vocabulary would keep reporting a count nobody re-derives. Removal may not happen by silence (D-2645).
    for stray in sorted(k for k in declared if k not in summary):
        problems.append(
            f"summary.{stray}: declared but NOT a canonical key - a key the reader no longer derives must be "
            f"removed, not left reporting (D-2645/D-2646)"
        )

    # BUG-402 integrity stamp: a declaration with no writer cannot fail loudly, so it is checked.
    declared_digest = data.get("decisions_sha256_16")
    if declared_digest != digest:
        problems.append(
            f"decisions_sha256_16: declared {declared_digest!r}, actual {digest!r} "
            "(the record set changed or the stamp was hand-edited)"
        )
    if not str(data.get("last_sync") or "").strip():
        problems.append("last_sync: missing or blank (no sanctioned writer ran)")
    if data.get("written_by") != WRITER:
        problems.append(
            f"written_by: declared {data.get('written_by')!r}, expected {WRITER!r}"
        )
    # BUG-483: the well-formedness of the RECORDS is part of "in sync", so --check reports it.
    problems.extend(record_problems(data.get("decisions") or []))
    # D-2645/D-2646: the RULE side is part of "in sync" too - a policy state the vocabulary cannot count.
    problems.extend(vocabulary_problems())
    return problems


def payload_text(record: dict) -> str:
    """Return every prose field of one record, joined: the payload a CLONE would have copied verbatim (BUG-550)."""
    return " ".join(str(record.get(k) or "") for k in MINT_PAYLOAD_KEYS).strip()


def top_level_ids(decisions: list) -> list[str]:
    """The NORMALISED ids of the TOP-LEVEL records: an id nested inside a record's list is not a record (BUG-587)."""
    return [normalized_id(r) for r in decisions if isinstance(r, dict)]
