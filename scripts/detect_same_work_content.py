#!/usr/bin/env python3
"""detect_same_work_content.py — READ-ONLY full-text content dedup (Option B, D-2737).

Complements scripts/detect_title_renames.py. The title-level detector only sees
near-duplicates that SHARE title shingles (typos, subtitle variants, BUG-604 mis-splits).
This detector catches the OTHER class: the SAME work under DIFFERENT titles that share
zero title characters ("Systemantics" == "The Systems Bible") — by shingling the FULL
DOCUMENT TEXT, not the title. Same author + near-identical content => same work.

Sovereign (C2/C3/C22): reads only local MD files via source_path, no network, no new
dependency (numpy only, already in the pipeline). Deterministic (seeded MinHash +
blake2b shingle hash) so results do not drift run-to-run.

DETECTOR, not a gate: never merges, never writes to the pipeline. Surfaces candidate
pairs for owner gating. Candidate generation uses MinHash (128 hashes, recall-oriented
low threshold so no false negatives), then EXACT Jaccard on the full (capped) shingle
sets for the few flagged pairs.

Exit codes: 0 = ran clean (candidates are expected, reported not failed);
            1 = config/cache read error; 2 = --selftest control failure.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

import numpy as np  # noqa: E402
import yaml  # noqa: E402

from pipeline.book_metadata import compute_source_id  # noqa: E402

CONFIG_REL = "config/eval_integrity.yaml"
_DEFAULTS: dict[str, Any] = {
    "shingle_k": 5,
    "num_hashes": 128,
    "recall_threshold": 0.30,
    "report_threshold": 0.50,
    "max_shingles_per_doc": 100000,
    "min_words": 200,
    "blob_min_chars": 120,
    "front_matter_chars": 60000,
    "seed": 20260930,
    "metadata_cache_file": "knowledge pipeline/checkpoints/book_metadata.jsonl",
    "report_file": "governance/same_work_content_candidates.json",
}

_WORD_RE = re.compile(r"[a-z0-9]+")

# FRONT-MATTER FACTS (BUG-1679): a book DECLARES its edition facts on its copyright page.
# Measured yield over 40 random corpus books: year 92%, ISBN 57%, edition 40%. This is
# DECLARED metadata (stated by the artifact), so it needs no model call and no similarity
# inference — it is the authoritative layer beneath every text-similarity instrument, each of
# which failed to separate same-work from same-domain-different-work in this corpus.
_FM_EDITION = re.compile(
    r"\b(first|second|third|fourth|fifth|sixth|seventh|1st|2nd|3rd|4th|5th)\b[^.\n]{0,45}?\b(edition|ed\.)\b",
    re.I,
)
_FM_YEAR = re.compile(
    r"(?:©|\(c\)|copyright|first published|published|printing)\D{0,25}(19[5-9]\d|20[0-2]\d)", re.I
)
_FM_ANY_YEAR = re.compile(r"\b(19[5-9]\d|20[0-2]\d)\b")
_FM_ISBN = re.compile(r"ISBN(?:[^0-9]{0,12})((?:97[89][- ]?)?[0-9][0-9\- ]{8,20}[0-9Xx])", re.I)
_FM_COPYRIGHT_BY = re.compile(
    r"copyright\s*(?:©|\(c\))?\s*(?:19|20)\d\d\s*by\s*([A-Z][A-Za-z.'\- ]{2,60}(?:,\s*[A-Z][A-Za-z.'\- ]{2,60})*)",
    re.I,
)
_EDITION_ORDINAL = {
    "first": 1,
    "1st": 1,
    "second": 2,
    "2nd": 2,
    "third": 3,
    "3rd": 3,
    "fourth": 4,
    "4th": 4,
    "fifth": 5,
    "5th": 5,
    "sixth": 6,
    "seventh": 7,
}


def front_matter_facts(text: str, window: int | None = None, blob_min_chars: int | None = None) -> dict[str, Any]:
    """Harvest the edition facts a book DECLARES on its copyright/title pages.

    Args:
        text: raw file content.
        window: characters of front matter to read (config-first; default ``front_matter_chars``).
        blob_min_chars: passed through to ``strip_nonprose``.

    Returns:
        ``{year, edition, edition_ordinal, isbn, copyright_by}``. Every key is ``None`` when the
        page does not declare it — ABSENCE IS NULL, NEVER A DEFAULT (D-2957), so a consumer can
        tell "not stated" from "stated as X".
    """
    if window is None:
        window = int(_DEFAULTS["front_matter_chars"])
    front = strip_nonprose(text[: int(window)], blob_min_chars)
    # DECLARED year only. The bare-year fallback is REMOVED: a year found anywhere is an
    # inference (Black Swan's front matter carries "1987" from a cited title), and absence is
    # NULL, never a default (D-2957). A book that declares no year gets year=None.
    year_m = _FM_YEAR.search(front)
    ed_m = _FM_EDITION.search(front)
    isbn_m = _FM_ISBN.search(front)
    by_m = _FM_COPYRIGHT_BY.search(front)
    return {
        "year": int(year_m.group(1)) if year_m else None,
        "edition": ed_m.group(0).strip()[:60] if ed_m else None,
        "edition_ordinal": _EDITION_ORDINAL.get(ed_m.group(1).lower()) if ed_m else None,
        "isbn": re.sub(r"[^0-9Xx]", "", isbn_m.group(1)) if isbn_m else None,
        "copyright_by": by_m.group(1).strip()[:120] if by_m else None,
    }

# Non-prose spans are REMOVED before shingling (BUG-1677). A markdown rip carries embedded
# base64 cover/render blobs (`kotobee="…"`, data URIs, image payloads). Those blobs differ
# between rips of the SAME book, so every blob character becomes a unique junk shingle that
# inflates the union and DEFLATES Jaccard: a true duplicate scored jac=0.38 (cont=0.56) before
# this strip and jac=0.96 after. Left unhandled the detector systematically MISSES duplicates.
_BLOB_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"<!--.*?-->", re.S),  # html/xml comments
    re.compile(r"\{=[a-z]+\}"),  # pandoc attribute markers
    re.compile(r"!\[[^\]]*\]\([^)]*\)"),  # images
    re.compile(r"\]\([^)]*\)"),  # link targets
)


def strip_nonprose(text: str, blob_min_chars: int | None = None) -> str:
    """Remove embedded non-prose blobs so shingles measure PROSE, not rip-specific payloads.

    Args:
        text: raw markdown/txt content of one ingested copy.
        blob_min_chars: minimum run length of base64-alphabet characters treated as a blob.
            Defaults to ``blob_min_chars`` from the config block (config-first, C12).

    Returns:
        The same text with comments, pandoc markers, images, link targets and any run of
        base64-alphabet characters at/above ``blob_min_chars`` replaced by a single space.
        Prose word order is preserved, therefore word k-grams remain comparable across rips.
    """
    if blob_min_chars is None:
        blob_min_chars = int(_DEFAULTS["blob_min_chars"])
    patterns = (
        *_BLOB_PATTERNS,
        re.compile(r"[A-Za-z0-9+/=%]{" + str(int(blob_min_chars)) + ",}"),
    )
    out = text
    for pat in patterns:
        out = pat.sub(" ", out)
    return out


def _load_config() -> dict[str, Any]:
    """Load the `same_work_content` block from eval_integrity.yaml (C12 config home)."""
    cfg_path = _PROJECT_ROOT / CONFIG_REL
    if not cfg_path.exists():
        return dict(_DEFAULTS)
    data = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    block = data.get("same_work_content") or {}
    merged = dict(_DEFAULTS)
    merged.update({k: v for k, v in block.items() if k in _DEFAULTS})
    return merged


def _shingle_hash(shingle: str) -> int:
    """Stable 64-bit hash (blake2b) — deterministic across runs/processes."""
    return int.from_bytes(hashlib.blake2b(shingle.encode("utf-8"), digest_size=8).digest(), "big")


def word_shingles(text: str, k: int) -> set[str]:
    """Word k-gram set over lowercase alnum tokens."""
    words = _WORD_RE.findall(text.lower())
    if len(words) < k:
        return set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def minhash_signature(shingle_hashes: np.ndarray, num: int, seed: int) -> np.ndarray:
    """MinHash signature: h_i(x) = (a_i * x + b_i) mod 2^64, min over all shingle hashes."""
    rng = np.random.default_rng(seed)
    a = rng.integers(1, 2**63, size=num, dtype=np.uint64)
    b = rng.integers(0, 2**63, size=num, dtype=np.uint64)
    x = shingle_hashes.astype(np.uint64)
    # (num, len(x)) broadcast; uint64 wraps mod 2^64 exactly as intended.
    h = (a[:, None] * x[None, :] + b[:, None])
    return h.min(axis=1)


def _estimate_jaccard(sa: np.ndarray, sb: np.ndarray) -> float:
    return float((sa == sb).sum()) / len(sa)


def _exact_jaccard(ha: np.ndarray, hb: np.ndarray) -> float:
    inter = np.intersect1d(ha, hb, assume_unique=True)
    return float(inter.size) / float(ha.size + hb.size - inter.size)


def load_metadata(cache_rel: str) -> list[dict[str, str]]:
    """Read the metadata cache (JSONL). Raises on missing/unreadable corpus."""
    cache_path = _PROJECT_ROOT / cache_rel
    if not cache_path.exists():
        raise FileNotFoundError(f"metadata cache not found: {cache_path}")
    recs: list[dict[str, str]] = []
    with cache_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                recs.append(json.loads(line))
    return recs


def _representatives(recs: list[dict[str, str]]) -> tuple[list[dict[str, Any]], int]:
    """One representative per distinct source_id, with an EXISTING local source_path."""
    by_id: dict[str, dict[str, Any]] = {}
    for r in recs:
        author = (r.get("author") or "").strip()
        title = (r.get("title") or "").strip()
        sp = (r.get("source_path") or "").strip()
        sid = compute_source_id(author, title)
        if sid not in by_id:
            by_id[sid] = {"source_id": sid, "author": author, "title": title, "path": sp}
        elif sp and not by_id[sid]["path"]:
            by_id[sid]["path"] = sp
    reps: list[dict[str, Any]] = []
    missing = 0
    for r in by_id.values():
        if r["path"] and os.path.exists(r["path"]):
            reps.append(r)
        else:
            missing += 1
    return reps, missing


def _full_text_hashes(path: str, cfg: dict[str, Any]) -> np.ndarray:
    """Read MD file -> word shingles -> sorted unique int64 hashes (capped)."""
    k = int(cfg["shingle_k"])
    cap = int(cfg["max_shingles_per_doc"])
    with open(path, encoding="utf-8") as fh:
        text = strip_nonprose(fh.read(), int(cfg.get("blob_min_chars", _DEFAULTS["blob_min_chars"])))
    sh = word_shingles(text, k)
    if not sh:
        return np.array([], dtype=np.uint64)
    hashes = np.array([_shingle_hash(s) for s in sh], dtype=np.uint64)
    if hashes.size > cap:
        rng = np.random.default_rng(int(cfg["seed"]))
        hashes = rng.choice(hashes, size=cap, replace=False)
    return np.unique(hashes)


def run_scan(cfg: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """MinHash candidate generation + exact-Jaccard verification over distinct works."""
    recs = load_metadata(cfg["metadata_cache_file"])
    reps, missing = _representatives(recs)
    num = int(cfg["num_hashes"])
    seed = int(cfg["seed"])
    recall = float(cfg["recall_threshold"])
    report_thr = float(cfg["report_threshold"])
    min_words = int(cfg["min_words"])

    sigs: list[np.ndarray] = []
    full: list[np.ndarray] = []
    skipped = 0
    for r in reps:
        hashes = _full_text_hashes(r["path"], cfg)
        # min_words gate: a near-empty doc cannot support content resemblance
        if hashes.size < min_words:
            skipped += 1
            sigs.append(None)  # type: ignore[arg-type]
            full.append(hashes)
            continue
        full.append(hashes)
        sigs.append(minhash_signature(hashes, num, seed))

    candidates: list[dict[str, Any]] = []
    n = len(reps)
    for i in range(n):
        if sigs[i] is None:
            continue
        for j in range(i + 1, n):
            if sigs[j] is None:
                continue
            est = _estimate_jaccard(sigs[i], sigs[j])
            if est >= recall:
                exact = _exact_jaccard(full[i], full[j])
                if exact >= report_thr:
                    candidates.append(
                        {
                            "a_id": reps[i]["source_id"],
                            "b_id": reps[j]["source_id"],
                            "a": f"{reps[i]['author']} — {reps[i]['title']}",
                            "b": f"{reps[j]['author']} — {reps[j]['title']}",
                            "similarity": round(exact, 4),
                        }
                    )
    candidates.sort(key=lambda c: c["similarity"], reverse=True)
    summary = {
        "records": len(recs),
        "distinct_works": n,
        "full_text_resolved": len(reps),
        "missing_source_path": missing,
        "skipped_short_docs": skipped,
        "candidate_count": len(candidates),
    }
    return summary, candidates


def _crash_safe_write(path: Path, payload: dict[str, Any]) -> None:
    """C6: tempfile -> fsync -> os.replace."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".same_work_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _selftest() -> int:
    """Known-answer controls (BUG-492): the shingling+MinHash math must fire correctly."""
    k = int(_DEFAULTS["shingle_k"])
    num = int(_DEFAULTS["num_hashes"])
    seed = int(_DEFAULTS["seed"])
    fails: list[str] = []

    # Control 1: SAME work, DIFFERENT titles (shared body, different title line) -> FLAGGED.
    body = " ".join(f"the system is governed by a set of laws that interact in nonlinear ways {i}" for i in range(500))
    t_a = f"Systemantics {body}"
    t_b = f"The Systems Bible {body}"
    ha = np.array([_shingle_hash(s) for s in word_shingles(t_a, k)], dtype=np.uint64)
    hb = np.array([_shingle_hash(s) for s in word_shingles(t_b, k)], dtype=np.uint64)
    sig_a = minhash_signature(ha, num, seed)
    sig_b = minhash_signature(hb, num, seed)
    est = _estimate_jaccard(sig_a, sig_b)
    if est < _DEFAULTS["recall_threshold"]:
        fails.append(f"same-work-different-title not flagged: est={est:.3f}")

    # Control 2: two CLEARLY distinct works -> NOT flagged.
    t_c = " ".join(f"a history of the roman empire and its legions across europe {i}" for i in range(500))
    hc = np.array([_shingle_hash(s) for s in word_shingles(t_c, k)], dtype=np.uint64)
    sig_c = minhash_signature(hc, num, seed)
    est2 = _estimate_jaccard(sig_a, sig_c)
    if est2 >= _DEFAULTS["recall_threshold"]:
        fails.append(f"distinct works falsely flagged: est={est2:.3f}")

    # Control 3: identical text -> ~1.0 resemblance.
    est3 = _estimate_jaccard(sig_a, sig_a)
    if est3 < 0.999:
        fails.append(f"identical text resemblance not 1.0: {est3:.3f}")

    # Control 4 (BUG-1677): SAME prose + DIFFERENT embedded base64 blobs -> still flagged.
    # This is the control that was MISSING. Without strip_nonprose the blobs become unique
    # junk shingles on each side and a true duplicate falls below the gate (measured: 0.38).
    blob_a = "Tlg2SlBXDEhCREdGUgEHBwNYSlBXB0BNAAMdBx1XWV1OSlBXC0pLBFBGWkNXWV0SAw0EEQAXU09R" * 900
    blob_b = "Qk9URUVCB0EHBwNYSlBXB0BNAAMdBx1XWV1OSlBXC0pLBFBGWkNXWV0SAw0EEQAXU09RWl0cBAER" * 900
    ta = strip_nonprose(f'![](imgs/cover.png){{.kInteractive kotobee="{blob_a}"}}\n{body}')
    tb = strip_nonprose(f'![](../cover.png)\n\n{body}\n<!-- tail {blob_b} -->')
    ha4 = np.array([_shingle_hash(s) for s in word_shingles(ta, k)], dtype=np.uint64)
    hb4 = np.array([_shingle_hash(s) for s in word_shingles(tb, k)], dtype=np.uint64)
    jac4 = _exact_jaccard(np.unique(ha4), np.unique(hb4))
    if jac4 < 0.85:
        fails.append(f"blob-dilution control failed: same prose + different blobs scored jac={jac4:.3f}")

    # Control 5 (BUG-1679): a DECLARED copyright page must be harvested exactly, and an
    # undeclared page must return None (absence is null, never a default — D-2957).
    fm = front_matter_facts(
        "Cover design: Alan Smith\nCopyright © 2014 by Alexander Osterwalder, Yves Pigneur.\n"
        "Second Edition\nISBN 978-1-118-96805-5\nAll rights reserved."
    )
    if fm["year"] != 2014:
        fails.append(f"front-matter year not harvested: {fm['year']}")
    if fm["edition_ordinal"] != 2:
        fails.append(f"front-matter edition ordinal not harvested: {fm['edition']}")
    if not fm["isbn"] or len(fm["isbn"]) < 10:
        fails.append(f"front-matter ISBN not harvested: {fm['isbn']}")
    if not fm["copyright_by"] or "Osterwalder" not in fm["copyright_by"]:
        fails.append(f"front-matter copyright_by not harvested: {fm['copyright_by']}")
    bare = front_matter_facts("just prose with no declaration at all, nothing to see")
    if any(v is not None for v in bare.values()):
        fails.append(f"undeclared front matter invented facts: {bare}")

    # Control 6 (BUG-1679): a CITED year must never become the book's own year.
    cited = "Foreword\nSee Smith, The Black Swan (1987) for a full account.\n" + ("filler text " * 300)
    if front_matter_facts(cited)["year"] is not None:
        fails.append(f"cited year harvested as the book's own: {front_matter_facts(cited)['year']}")
    declared = cited + "Copyright © 2007 by Nassim Nicholas Taleb."
    if front_matter_facts(declared)["year"] != 2007:
        fails.append(f"declared year lost behind cited year: {front_matter_facts(declared)['year']}")

    # Control 7 (D-3613 clause 1, owner word 2026-11-21): THE HARD NEGATIVE - a DIFFERENT work in the
    # SAME domain, SAME format, sharing real material with the other one. Control 2 is the EASY negative
    # (roman history vs systems theory: nothing in common), and this session proved that an instrument
    # validated on the easy negative is not validated: vocabulary Jaccard scored its same-work floor 0.249
    # BELOW its different-work ceiling 0.375 precisely because its negative shared a domain. The shape a
    # real corpus produces is the COMPANION VOLUME - the owner-ruled Hooked vs its Supplemental Workbook:
    # same publisher, same furniture, shared preface and shared vocabulary, ~a quarter of the body reused,
    # and two different products. The control therefore asserts a BAND, not a floor: comfortably under the
    # report threshold (so no merge is proposed) and measurably above zero (so it is a real near-miss and
    # not the trivial case Control 2 already covers).
    preface = " ".join(f"this preface explains why the subject matters to practitioners {i}" for i in range(120))
    shared = " ".join(f"the shared worked example walks through the same procedure step by step {i}" for i in range(240))
    own_b = " ".join(f"the companion workbook asks the reader to practise a different drill {i}" for i in range(700))
    companion_a = strip_nonprose(preface + " " + shared + " " + body)
    companion_b = strip_nonprose(preface + " " + shared + " " + own_b)
    sig_ca = minhash_signature(
        np.array([_shingle_hash(s) for s in word_shingles(companion_a, k)], dtype=np.uint64), num, seed
    )
    sig_cb = minhash_signature(
        np.array([_shingle_hash(s) for s in word_shingles(companion_b, k)], dtype=np.uint64), num, seed
    )
    est7 = _estimate_jaccard(sig_ca, sig_cb)
    if est7 >= float(_DEFAULTS["report_threshold"]):
        fails.append(f"companion volume falsely flagged as the same work: est={est7:.3f}")
    if est7 <= 0.02:
        fails.append(f"companion control is trivially distinct (est={est7:.3f}) - it is not the hard negative")

    if fails:
        print("FAIL detect_same_work_content selftest: " + " | ".join(fails))
        return 2
    print(
        f"ok detect_same_work_content selftest: 6/6 (same-work-diff-title est={est:.3f}, "
        f"distinct est={est2:.3f}, identical={est3:.3f}, blob-immune jac={jac4:.3f}, "
        f"companion est={est7:.3f}, front-matter year={fm['year']} ed={fm['edition_ordinal']})"
    )
    return 0


def _run(report: bool) -> int:
    cfg = _load_config()
    summary, cands = run_scan(cfg)
    print(
        f"same_work_content scan: {summary['records']} records -> {summary['distinct_works']} distinct works "
        f"({summary['full_text_resolved']} full-text resolved, {summary['missing_source_path']} missing path, "
        f"{summary['skipped_short_docs']} short-doc skipped) -> {summary['candidate_count']} candidate pairs "
        f"(exact Jaccard >= {cfg['report_threshold']})"
    )
    if report and cands:
        report_path = _PROJECT_ROOT / cfg["report_file"]
        report_path.parent.mkdir(parents=True, exist_ok=True)
        _crash_safe_write(
            report_path,
            {
                "schema_version": "1.0",
                "detector": "scripts/detect_same_work_content.py",
                "mode": "READ-ONLY candidates — owner gate required, never auto-merge (D-2737)",
                "shingle_k": cfg["shingle_k"],
                "num_hashes": cfg["num_hashes"],
                "report_threshold": cfg["report_threshold"],
                **summary,
                "candidates": cands,
            },
        )
        print(f"wrote {report_path} ({len(cands)} candidates)")
        for c in cands[:20]:
            print(f"  {c['similarity']:.3f}  {c['a']}  <=>  {c['b']}")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return _selftest()
    return _run(report="--report" in argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
