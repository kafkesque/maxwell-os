#!/usr/bin/env python3
"""source_quality.py — stamp and gate a record by the measured quality of its SOURCE files (BUG-1465).

WHY THIS EXISTS
---------------
The S5 evidence gate (`stage5_verify._evidence_cleanliness_gate`, D2496/BUG-181#1) detects artifact
CHARACTERS: CSS selectors, `{=html}`, calibre markers, image placeholders. Two-column interleaving is
none of those. It is clean ASCII in the wrong order, so it scores an artifact ratio of 0.0 and passes.
Measured 2026-11-14: **286 of 286** SCRAMBLED-source FBs passed S5 untouched, then were NLI-verified
against the same scrambled passage — self-consistent, therefore invisible to a self-referential
verifier. 1,359 of 7,649 committed rows (17.8%) are ALL-source corrupt and 758 of them are
live-retrievable as trusted knowledge.

So the question "may this claim be certified?" cannot be answered from the FB text. It is answered from
the measured quality of the source `.md` files the FB was drawn from, which is a deterministic,
model-free measurement (scripts/source_quality_census.py, 8.5 s for 1,531 books, no model load).

WHAT IT MAY CLAIM (D-3273)
--------------------------
This module classifies the SOURCE, never the principle. `HELD_ALL_CORRUPT` means the sources cannot
certify the claim; it does NOT mean the claim is false, and it does NOT mean the principle should be
deleted (D-2630). Held rows go to a sidecar so the measurement survives and a later re-extraction can
reconcile against them.

THE FOUR STATES (declared in config/source_quality_census.yaml -> gate.values, C12)
-----------------------------------------------------------------------------------
  SERVABLE_CERTIFIED  every resolved source is CLEAN or CLEAN_MINOR -> served AND certifying
  SERVABLE_LABELLED   served, NOT certifying: at least one resolved source cannot certify
                      (DIRTY = intact but artifacted, DIRTY_LOSSY = destroyed chars,
                      SCRAMBLED = unknown reading order, STUB = no content)
  HELD_ALL_CORRUPT    every resolved source is STUB, SCRAMBLED or DIRTY_LOSSY -> excluded, held
  UNRESOLVED          no source resolved to the census -> SERVED (D-2957: absent is not zero, so an
                      unmatched filename is not evidence of corruption — it is a resolver gap)

RETIRED VALUES: SERVABLE, MIXED_SOURCE (T-397). They may still appear on historical artifacts and mean
"served, never certifying". They are never produced again, and must never be read as a certification.

THE AXIS (T-397 / BUG-1483)
---------------------------
The census carries `class` (which rule fired) and `severity` (how much damage it represents). This
gate reads SEVERITY. A class-only gate cannot see that a DIRTY_LOSSY book irreplaceably lost
characters, so it stamped 259 S1.5 clusters of destroyed-character text SERVABLE.
Certification is UNANIMOUS over the resolved sources, because the checkpoint does not record which
source each evidence passage came from (T-407 stamps it). Existential ("one clean co-source
certifies") was an over-claim: measured 1,100 of 2,064 S2 FBs certified only by a co-source, 611 of
them carrying an uncertifiable source.

HARD CONSTRAINTS
----------------
  * imports nothing from pipeline.omlx_call or ollama — no model is loaded, so this is safe to call
    while a lane runs (BUG-1181).
  * writes only crash-safe (tempfile -> fsync -> os.replace, C6).
  * `on_missing_census: fail` by default: a missing census must not silently serve uncertified rows
    (C16, no silent errors). Regenerating it costs 8.5 s.

USAGE
-----
    python3 pipeline/source_quality.py --selftest
    python3 pipeline/source_quality.py --audit            # dry-run counts over the live S2 checkpoint
    python3 pipeline/source_quality.py --audit --write-receipt
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

_ROOT = Path(__file__).resolve().parents[1]

#: I001 is a false positive HERE and the reason is structural: the path bootstrap must run BEFORE the first-party
#: import it enables, so isort cannot group them at the top of the file. Declared, not muted (the same declaration
#: scripts/check_task_decidability.py carries for the same reason).
# ruff: noqa: I001
if str(_ROOT) not in sys.path:                    # importable whether this is RUN or IMPORTED
    sys.path.insert(0, str(_ROOT))

from scripts.lib import write_guard  # noqa: E402 - BUG-1540: the mode rule has ONE home, imported not copied


def _inherit_mode(tmp: str, destination: Path) -> None:
    """Give the temp file the DESTINATION's mode, through the rule's ONE home (BUG-1540, MEASURED 2026-11-17).

    `tempfile.mkstemp` creates 0600 and `os.replace` carries that mode onto the artifact, so both writers below
    silently NARROWED what they wrote: two tracked receipts under governance/evidence read 0o600 against the
    declared 0o644 and `scripts/check_file_modes.py` named them, while git - which records one permission bit -
    could not see it in `git status`, `git diff` or any staged-bytes rail. Nothing here re-implements the rule:
    `write_guard.inherit_mode` reads the declared policy (an existing destination keeps its own mode; a new one
    takes config/artifact_ownership.yaml#write_policy.new_file_mode).
    """
    write_guard.inherit_mode(tmp, destination)
_CFG_PATH = _ROOT / "config" / "source_quality_census.yaml"

# Run as a bare script (`python3 pipeline/source_quality.py`) puts pipeline/ on sys.path, not the repo
# root, so `from pipeline.x import y` would fail. Same bootstrap idiom as stage4_merge/prestage.
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

#: BUG-1181 guard: this module must never pull in the engine client. Declared as a module constant so
#: the selftest can assert it against sys.modules after import.
_FORBIDDEN_IMPORTS = ("pipeline.omlx_call", "ollama")


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load and validate the gate + reconcile config. Fail-closed on a missing key (C12/C16)."""
    with open(path or _CFG_PATH, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for block in ("gate", "reconcile", "report"):
        if block not in cfg:
            raise SystemExit(f"FAIL: {_CFG_PATH.name} is missing the '{block}' block")
    g = cfg["gate"]
    for key in ("enabled", "action", "on_missing_census", "field", "basis_field", "values",
                "severity_rule", "legacy_values", "hold_output", "receipt", "receipt_digest_chars"):
        if key not in g:
            raise SystemExit(f"FAIL: gate is missing '{key}'")
    for key in ("certified", "labelled", "held", "unresolved"):
        if key not in g["values"]:
            raise SystemExit(f"FAIL: gate.values is missing '{key}'")
    sr = g["severity_rule"]
    for key in ("certifying", "uncertifiable"):
        if not sr.get(key):
            raise SystemExit(f"FAIL: gate.severity_rule.{key} is empty (C12: the axis is declared)")
    overlap = set(sr["certifying"]) & set(sr["uncertifiable"])
    if overlap:
        raise SystemExit(f"FAIL: gate.severity_rule: {sorted(overlap)} is both certifying and "
                         f"uncertifiable — the lattice would have no truth value for it")
    legacy = set(g["legacy_values"])
    clash = legacy & set(g["values"].values())
    if clash:
        raise SystemExit(f"FAIL: gate.legacy_values reuses a live value: {sorted(clash)}")
    if g["action"] not in ("hold", "stamp_only"):
        raise SystemExit(f"FAIL: gate.action must be hold|stamp_only, got {g['action']!r}")
    if g["on_missing_census"] not in ("fail", "stamp_unknown"):
        raise SystemExit("FAIL: gate.on_missing_census must be fail|stamp_unknown")
    return cfg


def build_folder(rec: dict[str, Any]) -> Callable[[str], str]:
    """Build the declared book-key normalizer (same fold the reconcile uses — one declaration)."""
    compiled = [re.compile(p) for p in rec["book_key_strip"]]
    ws = re.compile(r"\s+")
    collapse = rec["book_key_collapse_ws"]

    def fold(name: str) -> str:
        out = os.path.basename(name or "")
        for pat in compiled:
            out = pat.sub("", out)
        return ws.sub(collapse, out).strip().lower()

    return fold


def _census_text(path: Path) -> str:
    """The census bytes as TEXT, strictly - a BOM is a change in the WRITER, never something a reader repairs.

    D-2646 keeps every byte-level decode decision in ONE home (`scripts/lib/artifact_encoding.py`) and this reader
    carried a SECOND one: `encoding="utf-8-sig"`. Its only effect over `utf-8` is to STRIP a BOM when one is present,
    which is a SILENT REPAIR of bytes that a GATING measurement is then derived from - the BUG-1480 class (a number
    that is internally consistent and externally misleading), one layer below the number.

    MEASURED 2026-11-17 before the change: `governance/evidence/source_quality_census.jsonl` begins `b'{"rel_'` (no
    BOM), no writer in this repo emits one, and the only occurrence of the label anywhere under the scan roots was
    this line - so the tolerance could never fire on a real census. It existed to HIDE a writer change rather than to
    read one, and `check_encoding_homes` was RED with exactly that finding ("names utf-8-sig with no allow entry").

    The decode stays FAIL-CLOSED and NAMES ITS SUBJECT (C16/D-2644's own complaint: a bare UnicodeDecodeError reads
    as a bug in the reader and names no artifact). Verified byte-identical for the live census: the class and severity
    maps are unchanged row for row.
    """
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(
            f"FAIL: {path} is not UTF-8 ({exc.reason} at byte {exc.start}) - the census is MACHINE-GENERATED, so a BOM "
            "or a foreign codec means something other than the writer wrote it; regenerate with "
            "`python3 scripts/source_quality_census.py --write` rather than teaching the reader to repair the bytes"
        ) from exc


def _load_census_axis(cfg: dict[str, Any], fold: Callable[[str], str], axis: str) -> dict[str, str]:
    """Load {folded_book_key: <axis>} from the census report (strict UTF-8, one JSON object per line).

    TWO AXES, TWO ACCESSORS (T-397). `class` says which rule fired; `severity` says how much damage
    the firing represents. They are NOT interchangeable, so they are not one function with a default:
    `load_census` (class) is what the annotation strata join on
    (`scripts/build_t391_blind_sample.py`), and `load_census_severity` is what the certification gate
    reads. A single accessor that changed meaning would silently re-stratify a panel that has already
    been answered by a human — the BUG-1480 failure mode (a lookup that cannot fail is a lookup that
    lies).

    T-396 adds a THIRD axis for the same reason: `text_layer` answers a question neither of the other
    two can — WHOSE text this is (the author's, or a machine transcription). It does not gate on its
    own; it is the provenance a reader needs to state a caveat it can be held to (BUG-1477).
    """
    if axis not in ("class", "severity", "text_layer"):
        raise SystemExit(f"FAIL: unknown census axis {axis!r}")
    #: T-396: the provenance axis lives in the PROVENANCE census, not the source-quality one. They are different
    #: artifacts because they answer different questions and are produced by different machines (the quality
    #: census is deterministic text statistics; the provenance census opens the container). One column per file,
    #: ONE classifier per column: a text_layer written by two probes would be two truths for one book (BUG-677).
    if axis == "text_layer":
        rel = cfg["gate"].get("provenance_census")
        if not rel:
            raise SystemExit("FAIL: config gate.provenance_census is not declared — the provenance axis has no "
                             "source (C12: every axis names the artifact that carries it)")
        path = (_ROOT / rel).resolve()
    else:
        path = (_ROOT / cfg["report"]["path"]).resolve()
    if not path.exists():
        if cfg["gate"]["on_missing_census"] == "fail":
            raise SystemExit(f"FAIL: source-quality census not found: {path}\n"
                             f"      the gate will not classify rows against a missing census (C16).\n"
                             f"      regenerate with: python3 scripts/source_quality_census.py --write")
        return {}
    out: dict[str, str] = {}
    rank = cfg["gate"]["severity_rank"]
    tl_rank = cfg["gate"].get("text_layer_rank") or {}
    if axis == "text_layer" and not tl_rank:
        raise SystemExit(
            "FAIL: config gate.text_layer_rank is not declared — the provenance axis has no collision rule, "
            "so two census rows folding to one book would resolve by FILE ORDER (C12 / BUG-1483 class)"
        )
    unknown: set[str] = set()
    unknown_tl: set[str] = set()
    for line in _census_text(path).splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        key = fold(os.path.basename(rec["rel_path"]))
        if axis == "class":
            out[key] = rec["class"]
            continue
        if axis == "text_layer":
            # T-396 / BUG-1477: PROVENANCE. `or "UNPROBED"` keeps a pre-stamp census readable WITHOUT
            # pretending it measured the layer — absence of a probe is UNPROBED, never NATIVE (D-3487).
            layer = rec.get("text_layer") or "UNPROBED"
            if layer not in tl_rank:
                unknown_tl.add(layer)
                continue
            prev = out.get(key)
            if prev is None or tl_rank[layer] > tl_rank.get(prev, -1):
                out[key] = layer
            continue
        # BUG-1483: severity is the axis that says HOW MUCH damage. `or rec["class"]` keeps
        # an older census (no severity column) readable AND still gating on its class, rather
        # than silently defaulting every book to a permissive value.
        sev = rec.get("severity") or rec["class"]
        if sev not in rank:
            unknown.add(sev)
        prev = out.get(key)
        # Collision -> the HIGHER rank wins (conservative + independent of file order).
        if prev is None or rank.get(sev, -1) > rank.get(prev, -1):
            out[key] = sev
    if unknown:
        raise SystemExit(f"FAIL: census carries severity value(s) {sorted(unknown)} that "
                         f"gate.severity_rank does not declare — the collision rule would be "
                         f"arbitrary for them (C12: every vocabulary is declared)")
    if unknown_tl:
        raise SystemExit(f"FAIL: census carries text_layer value(s) {sorted(unknown_tl)} that "
                         f"gate.text_layer_rank does not declare — the collision rule would be "
                         f"arbitrary for them (C12: every vocabulary is declared)")
    return out


def load_census(cfg: dict[str, Any], fold: Callable[[str], str]) -> dict[str, str]:
    """Load {folded_book_key: CLASS}. The T-383/annotation join — unchanged by T-397 on purpose."""
    return _load_census_axis(cfg, fold, "class")


def load_census_severity(cfg: dict[str, Any], fold: Callable[[str], str]) -> dict[str, str]:
    """Load {folded_book_key: SEVERITY}. What the certification gate reads (T-397 / BUG-1483)."""
    return _load_census_axis(cfg, fold, "severity")


def load_census_text_layer(cfg: dict[str, Any], fold: Callable[[str], str]) -> dict[str, str]:
    """Load {folded_book_key: TEXT_LAYER}. PROVENANCE, not damage (T-396 / BUG-1477).

    The value says whose characters these are: NATIVE (the author's text layer), OCR (a machine
    transcription — readable, but every character is a guess), NO_TEXT_LAYER, or UNPROBED. It is NOT an
    input to `classify()`: a book may be perfectly served and still be an OCR transcription, and the
    caveat belongs beside the claim rather than inside the admit/exclude decision. A consumer that treats
    UNPROBED as NATIVE has re-created BUG-1477 (D-3487: absence of evidence is not a native layer).
    """
    return _load_census_axis(cfg, fold, "text_layer")


def classify(books: list[str], census: dict[str, str], fold: Callable[[str], str],
             rule: dict[str, Any], values: dict[str, str]) -> tuple[str, str]:
    """Return (source_quality, basis) for a record whose sources are `books`.

    THE LATTICE (T-397) — certification is UNANIMOUS, service is EXISTENTIAL. There is no ratio to
    tune, which is why this cannot drift with corpus size:

        no source resolved                      -> UNRESOLVED          served, not certifying
        every resolved source is certifying     -> SERVABLE_CERTIFIED  served AND certifying
        every resolved source is uncertifiable  -> HELD_ALL_CORRUPT    excluded
        otherwise                               -> SERVABLE_LABELLED   served, not certifying

    The order matters: "every ... uncertifiable" is tested BEFORE the labelled default, or a fully
    destroyed bundle would fall through to a served state. (The R5 packet's prose listed the middle
    two clauses in the opposite order, which contradicts itself; the code is authoritative here.)

    WHY UNANIMOUS: an FB's source list is the union of the sources of every passage in its cluster,
    and the checkpoint does not record which source each evidence passage came from. "One certifying
    source certifies the bundle" therefore launders a destroyed-source claim whenever a co-source is
    clean — measured 1,100 of 2,064 S2 FBs (53%), 611 of them carrying an uncertifiable source.
    Unanimity is the only claim the current data can support. T-407 removes the need for it by
    stamping per-passage provenance at S2.
    """
    resolved: dict[str, int] = {}
    for name in books or []:
        sev = census.get(fold(name))
        if sev is not None:
            resolved[sev] = resolved.get(sev, 0) + 1
    n_resolved = sum(resolved.values())
    n_total = len(books or [])
    counts = ";".join(f"{k}={v}" for k, v in sorted(resolved.items())) or "none"
    certifying = set(rule["certifying"])
    uncertifiable = set(rule["uncertifiable"])
    basis = (f"resolved={n_resolved}/{n_total} [{counts}] "
             f"sevs={len(resolved)} certifying={sum(v for k, v in resolved.items() if k in certifying)}")
    if not resolved:
        return values["unresolved"], basis
    if all(sev in certifying for sev in resolved):
        return values["certified"], basis
    if all(sev in uncertifiable for sev in resolved):
        return values["held"], basis
    return values["labelled"], basis


def contamination(books: list[str], census: dict[str, str], fold: Callable[[str], str],
                  rule: dict[str, Any]) -> str:
    """'none' | 'intact' | 'contaminated' — is a record's source set free of uncertifiable sources?

    This is a RECEIPT BREAKDOWN, deliberately not a fourth stored enum value: a stored value is a
    schema commitment, a counted split is free and reversible. It answers the question the four-state
    lattice cannot, namely whether a SERVABLE_LABELLED row is labelled because characters were
    destroyed (unverifiable) or merely because measurable artifacts are present (verifiable).
    Measured 2026-11-15 on the live S2 checkpoint: 864 intact vs 914 contaminated of 1,778 labelled.
    """
    sev = [census[fold(b)] for b in books or [] if fold(b) in census]
    if not sev:
        return "none"
    return "contaminated" if any(s in set(rule["uncertifiable"]) for s in sev) else "intact"


def stamp(record: dict, verdict: str, basis: str, cfg: dict[str, Any]) -> dict:
    """Write the source-quality stamp onto a record. Two NEW fields; nothing is overloaded."""
    g = cfg["gate"]
    record[g["field"]] = verdict
    record[g["basis_field"]] = basis
    return record


def _write_jsonl_crash_safe(records: list[dict], path: Path) -> None:
    """tempfile -> fsync -> os.replace -> READ BACK. Never a partial file (C6) and never a silent one (C16).

    The read-back is 2026-11-20's R5 finding on this module: the crash-safe sequence proves the WRITE completed, not
    that the bytes on disk are the ones intended, and `pipeline/io_guard.safe_write_jsonl` (the repo's other JSONL
    writer) verifies both the byte count and the record count. Two writers, one contract. The mode-preserving step
    is kept here because BUG-1540 fixed mkstemp's 0600 leaking onto the artifact.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    expected = 0
    try:
        _inherit_mode(tmp, path)      # BUG-1540: mkstemp's 0600 must not become the artifact's mode
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for rec in records:
                line = json.dumps(rec, ensure_ascii=False) + "\n"
                f.write(line)
                expected += len(line.encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    on_disk = path.stat().st_size
    written = sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())
    if on_disk != expected or written != len(records):
        raise OSError(
            f"BUG-1264 read-back: {path.name} holds {on_disk} bytes / {written} record(s), intended "
            f"{expected} bytes / {len(records)} record(s) — the artifact does not match what was written.")


def partition(records: list[dict], books_of: Callable[[dict], list[str]],
              cfg: dict[str, Any]) -> tuple[list[dict], list[dict], dict[str, Any]]:
    """Stamp every record and split (kept, held). Returns (kept, held, receipt).

    `books_of` extracts the source book list from a record, because S2 FBs and S1.5 clusters and S4
    cluster wrappers do not share a key. One callable keeps the module usable at every stage.
    """
    g = cfg["gate"]
    fold = build_folder(cfg["reconcile"])
    census = load_census_severity(cfg, fold)   # T-397: severity, not class
    rule = g["severity_rule"]
    kept: list[dict] = []
    held: list[dict] = []
    tally: dict[str, int] = {}
    cont: dict[str, int] = {}
    for rec in records:
        verdict, basis = classify(books_of(rec), census, fold, rule, g["values"])
        stamp(rec, verdict, basis, cfg)
        tally[verdict] = tally.get(verdict, 0) + 1
        if verdict == g["values"]["labelled"]:
            c = contamination(books_of(rec), census, fold, rule)
            cont[c] = cont.get(c, 0) + 1
        if verdict == g["values"]["held"] and g["action"] == "hold":
            held.append(rec)
        else:
            kept.append(rec)
    receipt = {
        "gate": "BUG-1465",
        "action": g["action"],
        "axis": "severity",              # T-397: what the gate read. A receipt must name its axis.
        "census_rows": len(census),
        "input_records": len(records),
        "tally": dict(sorted(tally.items())),
        "kept": len(kept),
        "held": len(held),
        "certified": tally.get(g["values"]["certified"], 0),
        "served": len(kept),
        "certifying_share": round(tally.get(g["values"]["certified"], 0) / len(records), 4)
        if records else None,
        # of the rows that serve without certifying: characters intact (verifiable) vs an
        # uncertifiable source present (attribution unknown until T-407).
        "labelled_breakdown": dict(sorted(cont.items())),
    }
    receipt["digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True).encode()).hexdigest()[: int(g["receipt_digest_chars"])]
    return kept, held, receipt


def _read_jsonl(path: Path) -> list[dict]:
    """Read a JSONL ledger. A malformed line RAISES: crash-safe writes guarantee valid JSON, so a bad line is
    real corruption and skipping it would be a silent delete (C16/BUG-1656)."""
    rows: list[dict] = []
    if not path.exists():
        return rows
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise RuntimeError(
                f"BUG-1656: {path.name} line {i} is not JSON ({e}) — refusing to merge a ledger I cannot read; "
                "silently dropping it would delete an exclusion record.") from e
    return rows


def _held_key(rec: dict) -> str:
    """The identity of a held row: the CLUSTER, never the invocation (BUG-1656).

    A held cluster is never marked processed, so it is re-attempted on every invocation. Keying by invocation
    would append one record per resume; keying by cluster lets a re-attempt UPDATE the verdict in place while an
    older exclusion is never lost (D-2630: never a delete).
    """
    return str(rec.get("cluster_id") or rec.get("fb_id") or rec.get("id") or "")


def _merge_held(existing: list[dict], new: list[dict]) -> list[dict]:
    """Union two held ledgers by `_held_key`: the NEWEST verdict wins, the order of first appearance is kept.

    A record with no identity is appended rather than merged — refusing to lose it is worth a duplicate.
    """
    merged: list[dict] = []
    index: dict[str, int] = {}
    for rec in list(existing) + list(new):
        key = _held_key(rec)
        if key and key in index:
            merged[index[key]] = rec
        else:
            if key:
                index[key] = len(merged)
            merged.append(rec)
    return merged


def _write_text_crash_safe(text: str, path: Path) -> None:
    """tempfile -> fsync -> os.replace -> READ BACK, for a single text artifact (the receipt).

    R5, 2026-11-20: the receipt is external state too, and it was written by an inline copy of the crash-safe
    sequence with no verification. One contract for every artifact this module produces.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        _inherit_mode(tmp, path)   # BUG-1540: mkstemp's 0600 must not become the artifact's mode
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    back = path.read_text(encoding="utf-8")
    if back != text:
        raise OSError(
            f"BUG-1264 read-back: {path.name} does not match what was written "
            f"({len(back)} chars on disk vs {len(text)} intended) — refusing to report a receipt that is not there.")


def _refuse_to_shrink_a_receipt(receipt_path: Path, receipt: dict[str, Any]) -> None:
    """BUG-1662: a smaller measurement may not overwrite a larger one's evidence under the same run id.

    Measured 2026-11-20: a four-cluster probe ran without pinning `MAXWELL_RUN_ID`, so its receipt was written
    to `governance/evidence/BUG1465_GATE_RECEIPT_corpus-pass-20261112.json` — the tracked evidence of the corpus
    pass — and replaced it (24 input records -> 4, served 21 -> 3, `SERVABLE_CERTIFIED` 1 -> 0). The held LEDGER
    survived (BUG-1656's merge), which is exactly what made the loss quiet: the ledger grew while the receipt
    that describes it shrank. This is BUG-1656 one level up — a per-invocation artifact standing in for a
    cumulative one — so it gets the same answer: refuse, loudly, rather than merge two different measurements.

    A refusal is the right outcome because a receipt is a claim about ONE measurement. Averaging or max()-ing two
    claims would invent a third that neither run made. The operator's remedy is a distinct run id; the repository
    already ships the instrument (`pipeline/probe_run.py` pins `MAXWELL_RUN_ID=probe`, BUG-1442).

    Args:
        receipt_path: where the receipt would be written (run-id scoped, from config).
        receipt: the receipt about to be written.

    Raises:
        RuntimeError: if an existing receipt is unreadable, or measures more input records than this one.
    """
    if not receipt_path.exists():
        return
    try:
        prior = json.loads(receipt_path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 - every failure here is a refusal, never a silent overwrite
        raise RuntimeError(
            f"BUG-1662: the existing receipt {receipt_path.name} is unreadable ({type(e).__name__}: {e}). "
            f"Refusing to overwrite evidence that cannot be read back (C16).") from e
    prior_in, new_in = prior.get("input_records"), receipt.get("input_records")
    if isinstance(prior_in, int) and isinstance(new_in, int) and new_in < prior_in:
        raise RuntimeError(
            f"BUG-1662: refusing to replace {receipt_path.name} — it measures {prior_in} input records "
            f"({prior.get('served')} served) but this run measures only {new_in}. A smaller run under the same "
            f"run id destroys the larger run's evidence. Re-run under its OWN run id "
            f"(`MAXWELL_RUN_ID=probe`, see pipeline/probe_run.py — BUG-1442), or delete the old receipt "
            f"deliberately if it is really superseded.")


def persist(held: list[dict], receipt: dict[str, Any], cfg: dict[str, Any], run_id: str) -> dict[str, str]:
    """Write the held sidecar and the receipt. Paths come from config templates (C12).

    BUG-1656: the sidecar is a CUMULATIVE LEDGER, not a per-invocation snapshot. It used to be replaced wholesale
    (11 held records 6,681 bytes -> 1 record 551 bytes between two invocations), which contradicted this module's
    own promise ("never a delete, D-2630") and made "excluded on what basis" unanswerable after one resume. The
    receipt now names the LEDGER (`held_records_on_disk`, `held_ledger_sha256`) and its digest covers those fields,
    so a receipt always describes the whole exclusion record rather than the delta that happened to be measured.
    """
    g = cfg["gate"]
    held_path = (_ROOT / g["hold_output"].format(run_id=run_id)).resolve()
    receipt_path = (_ROOT / g["receipt"].format(run_id=run_id)).resolve()
    # BUG-1662: BEFORE anything is written. The ledger merge is cumulative and would survive; the receipt would
    # not, so checking after the ledger write would leave the ledger describing a measurement whose receipt is gone.
    _refuse_to_shrink_a_receipt(receipt_path, receipt)
    merged = _merge_held(_read_jsonl(held_path), held)
    _write_jsonl_crash_safe(merged, held_path)
    chars = int(g["receipt_digest_chars"])
    ledger_sha = hashlib.sha256(
        "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in merged).encode()).hexdigest()[:chars]
    receipt["held_records_on_disk"] = len(merged)
    receipt["held_ledger_sha256"] = ledger_sha
    receipt["digest"] = hashlib.sha256(
        json.dumps({k: v for k, v in receipt.items() if k != "digest"}, sort_keys=True).encode()
    ).hexdigest()[:chars]
    _write_text_crash_safe(json.dumps(receipt, indent=2, sort_keys=True) + "\n", receipt_path)
    return {"held": str(held_path), "receipt": str(receipt_path)}


def books_of_fb(rec: dict) -> list[str]:
    """Source book list from an S2 FB or an S4 cluster wrapper."""
    return rec.get("source_books") or []


def _selftest() -> None:
    """Known-answer controls. No file I/O beyond the config; no model."""
    # BUG-1181: importing this module must not have pulled the engine in.
    for mod in _FORBIDDEN_IMPORTS:
        assert mod not in sys.modules, f"BUG-1181 violation: {mod} was imported"

    cfg = load_config()
    g = cfg["gate"]
    v = g["values"]
    rule = g["severity_rule"]
    # T-397: the annotation axis is UNTOUCHED. reconcile.materially_corrupted answers a different
    # question (may this row enter the gold-set denominator, where DIRTY is repairable at chunk time).
    assert set(cfg["reconcile"]["materially_corrupted"]) == {"STUB", "SCRAMBLED"}
    # and the certification axis is NOT the same set: character loss is uncertifiable but annotatable.
    assert "DIRTY_LOSSY" in rule["uncertifiable"]
    assert "DIRTY_LOSSY" not in cfg["reconcile"]["materially_corrupted"]
    assert not (set(rule["certifying"]) & set(rule["uncertifiable"]))
    fold = build_folder(cfg["reconcile"])
    # The fold must collapse a real z-library tail and keep word boundaries (the bug the reconcile
    # selftest caught: collapsing whitespace to "" makes 'clean book' -> 'cleanbook').
    assert fold("Clean Book  (z-library.sk, 1lib.sk, z-lib.sk).md") == "clean book"

    # SEVERITY census, all four lattice cells represented.
    census = {"clean": "CLEAN", "minor": "CLEAN_MINOR", "dirty": "DIRTY",
              "lossy": "DIRTY_LOSSY", "scram": "SCRAMBLED", "stub": "STUB"}
    # every resolved source certifying -> CERTIFIED
    assert classify(["clean", "minor"], census, fold, rule, v)[0] == v["certified"]
    # one destroyed-character source -> HELD even beside a certifying one? NO: held needs ALL
    # uncertifiable. [clean, lossy] is served labelled — see the launder control below.
    assert classify(["lossy", "stub"], census, fold, rule, v)[0] == v["held"]
    assert classify(["scram", "scram"], census, fold, rule, v)[0] == v["held"]
    # A DIRTY book serves but never certifies.
    assert classify(["dirty"], census, fold, rule, v)[0] == v["labelled"]
    # THE FIX (BUG-1483): a clean CO-SOURCE must not certify a bundle that also carries an
    # uncertifiable source. Before T-397 this returned SERVABLE (certified) for both of these.
    assert classify(["clean", "scram"], census, fold, rule, v)[0] == v["labelled"]
    assert classify(["clean", "lossy"], census, fold, rule, v)[0] == v["labelled"]
    # direction must not depend on ordering
    assert classify(["scram", "clean"], census, fold, rule, v)[0] == v["labelled"]
    # unresolved is NOT a certification and NOT corruption (D-2957)
    assert classify(["nonexistent.pdf"], census, fold, rule, v)[0] == v["unresolved"]
    # empty source list must not read as held (absent is not zero)
    assert classify([], census, fold, rule, v)[0] == v["unresolved"]
    # the retired values must never be produced again
    live = set(v.values())
    assert v["certified"] not in g["legacy_values"] and v["labelled"] not in g["legacy_values"]
    assert live & set(g["legacy_values"]) == set()

    # partition() stamps and splits, and the receipt accounts for every input record
    recs = [{"id": "a", "source_books": ["scram"]},
            {"id": "b", "source_books": ["clean", "scram"]},
            {"id": "c", "source_books": ["clean"]},
            {"id": "d", "source_books": []}]
    cfg_hold = json.loads(json.dumps(cfg))
    cfg_hold["gate"]["action"] = "hold"
    kept, held, receipt = _partition_with_census(recs, cfg_hold, census, fold)
    assert [r["id"] for r in held] == ["a"], held
    assert [r["id"] for r in kept] == ["b", "c", "d"]
    assert receipt["input_records"] == 4 and receipt["kept"] == 3 and receipt["held"] == 1
    assert sum(receipt["tally"].values()) == 4
    assert all(r[g["field"]] for r in recs)

    # stamp_only must never drop a row
    cfg_stamp = json.loads(json.dumps(cfg))
    cfg_stamp["gate"]["action"] = "stamp_only"
    kept2, held2, _ = _partition_with_census(recs, cfg_stamp, census, fold)
    assert len(kept2) == 4 and held2 == []

    # the two axes must not be interchangeable: a class census fed to the gate labels DIRTY_LOSSY
    # books as plain DIRTY (certifying), which is exactly BUG-1483's defect. Assert the accessors
    # are separate functions so this cannot be "fixed" by editing one call site.
    # BUG-1656: the held sidecar is a CUMULATIVE LEDGER, not a per-invocation snapshot. These four controls pin the
    # merge that makes a second invocation EXTEND the exclusion record instead of erasing the first.
    first = [{"cluster_id": "c1", "source_quality": "HELD", "basis": "SCRAMBLED"}]
    second = [{"cluster_id": "c2", "source_quality": "HELD", "basis": "STUB"}]
    m = _merge_held(first, second)
    assert [r["cluster_id"] for r in m] == ["c1", "c2"], m
    m2 = _merge_held(m, [{"cluster_id": "c1", "source_quality": "HELD", "basis": "DIRTY"}])
    assert len(m2) == 2, f"a re-attempted held cluster must UPDATE, not duplicate: {m2}"
    assert m2[0]["basis"] == "DIRTY", "the newest verdict must win"
    assert _held_key({"fb_id": "f9"}) == "f9" and _held_key({}) == "", "identity falls back to fb_id, then blank"
    assert len(_merge_held([], first + [dict(first[0])])) == 1, "duplicates inside one invocation collapse too"
    assert load_census is not load_census_severity
    print("selftest PASS")


def _partition_with_census(records: list[dict], cfg: dict[str, Any], census: dict[str, str],
                           fold: Callable[[str], str]) -> tuple[list[dict], list[dict], dict[str, Any]]:
    """partition() against an in-memory SEVERITY census — the selftest entry point (no report file)."""
    g = cfg["gate"]
    rule = g["severity_rule"]
    kept: list[dict] = []
    held: list[dict] = []
    tally: dict[str, int] = {}
    for rec in records:
        verdict, basis = classify(books_of_fb(rec), census, fold, rule, g["values"])
        stamp(rec, verdict, basis, cfg)
        tally[verdict] = tally.get(verdict, 0) + 1
        if verdict == g["values"]["held"] and g["action"] == "hold":
            held.append(rec)
        else:
            kept.append(rec)
    receipt = {"input_records": len(records), "tally": tally, "kept": len(kept), "held": len(held)}
    return kept, held, receipt


def _audit(write_receipt: bool) -> int:
    """Dry-run the gate over the live S2 checkpoint. Reads only; writes only if asked."""
    from pipeline.stamp import get_pipeline_run_id

    s2_path = _ROOT / "knowledge pipeline" / "stage2_extract" / "corpus-pass-20261112" / "checkpoint.jsonl"
    if not s2_path.exists():
        print(f"FAIL: S2 checkpoint not found: {s2_path}")
        return 1
    records = []
    with open(s2_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    cfg = load_config()
    kept, held, receipt = partition(records, books_of_fb, cfg)
    print(json.dumps(receipt, indent=2, sort_keys=True))
    print("\nheld sample (first 5):")
    for rec in held[:5]:
        print(f"  {rec.get('fb_id', '')[:16]}  {rec.get('source_quality_basis')}  "
              f"{(rec.get('source_books') or ['?'])[0][:60]}")
    print("\ncannot-resolve sample (first 3):")
    n = 0
    for rec in kept:
        if rec.get(cfg["gate"]["field"]) == cfg["gate"]["values"]["unresolved"]:
            print(f"  {rec.get('fb_id', '')[:16]}  {(rec.get('source_books') or ['?'])[0][:70]}")
            n += 1
            if n >= 3:
                break
    if write_receipt:
        run_id = get_pipeline_run_id()
        paths = persist(held, receipt, cfg, run_id)
        print(f"\nwrote {paths['held']}\nwrote {paths['receipt']}")
    else:
        print("\n(dry run - nothing written; add --write-receipt to persist the hold sidecar)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BUG-1465: stamp + gate records by source quality")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--audit", action="store_true", help="dry-run over the live S2 checkpoint")
    ap.add_argument("--write-receipt", action="store_true", help="persist hold sidecar + receipt")
    args = ap.parse_args(argv)
    if args.selftest:
        _selftest()
        return 0
    if args.audit:
        return _audit(args.write_receipt)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
