#!/usr/bin/env python3
"""scripts/build_t391_blind_sample.py — T-391: the BLIND three-way sample a human can answer in ~30 minutes.

WHY THIS EXISTS. Every class in this project is a guess until a person has read real bundles and said what is
in them. The 11 bundles of T-383 already did that for a hand-picked hard set; T-391 does it for the LIBRARY,
stratified by the one signal that is cheap, deterministic and already measured — fragment_share — so the answer
separates "not running prose" from "damaged prose". The output is a decision instrument: whether DIRTY and
FRAGMENTED books may be extracted at all, which is ~35 h of lane time on the answer.

WHAT MAKES IT AN INSTRUMENT RATHER THAN A READING LIST.
  * DETERMINISTIC. Seeded; two builds are byte-identical. The sample can be handed to a second reader.
  * BLIND. A bundle carries passages, a passage count and a book count — never a class, a band, a cluster id or
    any model's opinion. The band is recorded in the manifest only, so the annotator cannot infer suspicion.
  * DELIBERATE ALLOCATION, NOT PROPORTIONAL. A proportional draw of 30 estimates one global share to about
    +/-18 points and answers nothing. A banded draw answers "does this band EVER yield a real principle".
  * HONEST ABOUT ITS POWER. 7-8 bundles per band can find a POSITIVE ("this band does yield principles") and
    cannot prove a NEGATIVE. The manifest says so; the instructions say so.

Usage:
    python3 scripts/build_t391_blind_sample.py --build
    python3 scripts/build_t391_blind_sample.py --selftest
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import random
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import STAGE1_5_CHECKPOINT, STAGE1_CHECKPOINT  # noqa: E402
from pipeline.source_quality import (  # noqa: E402  (reuse the declared join, C21)
    build_folder,
    load_census,
)

CONFIG_PATH = ROOT / "config" / "source_quality_census.yaml"

#: CSV columns, in order. Excel-safe by construction: every answer cell is Y/N or free text, and no value is a
#: number-shaped string Excel would coerce to a date (the BUNDLE_REVIEW(old).csv disaster, 2026-11-14).
CSV_COLUMNS: tuple[str, ...] = (
    "bundle",
    "file",
    "passages",
    "books",
    "Q1_damaged_text_YN",
    "Q2_readable_but_no_principle_YN",
    "Q3_has_principle_YN",
    "principle_quote_10_40_words",
    "confidence_1to3",
    "note",
)

INSTRUCTIONS = """T-391 — BLIND THREE-WAY SAMPLE (24 bundles, ~24 minutes)

WHAT THIS IS
  Twenty-four bundles. Each is a handful of passages taken from one or more books in your library. You answer ONE
  question per bundle, in three parts. Your answers decide whether ~18 hours of extraction should be spent on one
  class of book in the corpus, or deferred until those books are re-converted. Six bundles are controls: they are
  known-good text, and if you find no principles in them then the instrument is broken and the other answers mean
  nothing - so answer them honestly rather than kindly.

WHAT YOU DO, PER BUNDLE — about one minute each
  Read the passages. Then tick EXACTLY ONE of three boxes:

    Q1 = Y   THE TEXT IS DAMAGED.  Word order is scrambled, columns are interleaved, sentences break mid-word,
             OCR garbage, page numbers and headers are mixed into the prose, or it is not prose at all.
             -> You do NOT need to look for a principle. Q1 wins if the text is broken.
             THE HARD CASE, AND THE WHOLE POINT OF THIS SAMPLE: a design book, a cookbook or a monograph built
             from captions and short labels looks "chopped up" without being DAMAGED - it is simply not running
             prose. That is Q2, not Q1. Q1 is for text whose ORDER is wrong. Q2 is for text whose order is fine
             but whose content is not a reusable claim.

    Q2 = Y   THE TEXT IS FINE BUT THERE IS NO PRINCIPLE.  You can read every sentence and it makes sense, but
             it only defines something, tells a story, lists a table of contents, gives background, or
             describes what the document is about. Nothing an experienced practitioner could take away and use.

    Q3 = Y   THERE IS A PRINCIPLE.  The passages teach a general, transferable claim that a practitioner could
             reuse elsewhere. If you tick Q3, you MUST paste 10-40 words copied EXACTLY from the passage that
             states it. Copy-paste, do not retype, do not paraphrase, do not merge two sentences.

  Then set confidence: 3 = certain, 2 = fairly sure, 1 = a coin flip.

THE THREE THINGS PEOPLE GET WRONG
  1. Q3 IS NOT "IT IS INTERESTING". A clear definition of a technical term is Q2, not Q3. "Categorial grammar
     combines expressions by a formal calculus" defines a tool; it does not teach a reusable principle.
  2. "NONE" IS THE EXPECTED ANSWER MOST OF THE TIME. Two thirds of your library is not principle-bearing
     prose. Ticking Q2 or Q1 often is CORRECT, not lazy.
  3. DO NOT RESCUE A BUNDLE. If the passages almost say something, that is Q2. A wrong principle in the answer
     sheet is worse than a missing one — this sheet is the ruler that measures the machine.

HOW TO FILL IT IN
  1. Open  T391_ANSWER_SHEET.csv  in a spreadsheet OR in any plain text editor. One row per bundle, 30 rows.
  2. The bundle files are in this same folder:  b01.txt ... b30.txt. The row already names its file.
  3. Fill Q1/Q2/Q3 with a single capital Y or N. Leave the other two as N.
  4. Save. Do not rename the file. Do not convert it to .xlsx and back — Excel silently reformats text cells and
     destroyed a previous answer sheet that way.
  5. When you are done, say "T-391 done" and the answers get scored.

DO NOT
  * Do not look anything up. This is a measure of the text, not of your knowledge.
  * Do not read ahead or compare bundles. Each is independent.
  * Do not skip a bundle. If you truly cannot decide, tick Q1 and write "cannot tell" in the note — that is data.

WHAT YOUR 24 MINUTES BUYS, HONESTLY
  Eighteen bundles in the tested class can PROVE that class usable (one real principle is enough to prove it).
  They cannot PROVE it unusable — that would take far more bundles. So the result is read as: if the eighteen
  yield zero principles, that is strong evidence to stop extracting that class; if they yield three or four, the
  class is fine and the problem is our instrument, not the books. Both outcomes are worth 24 minutes.

  WHY ONLY 24 AND WHY THESE: a larger sample was designed and then cut. Two thirds of it would have asked you to
  confirm things the machine already measures (a book with three soft hyphens is not a knowledge problem, and we
  can count soft hyphens). What no machine here can answer is whether a book that merely LOOKS choppy is actually
  damaged or is simply built from captions. That question is what is left.
"""


def _load_cfg() -> dict[str, Any]:
    """Load the declared T-391 block (C12: no threshold, path or seed lives in this file)."""
    import yaml

    cfg = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    return cfg


def _write(path: Path, text: str) -> None:
    """Crash-safe write (C6): tempfile -> fsync -> os.replace, in the destination directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _iter_jsonl(path: Path):
    """Yield parsed records, one line at a time (the S1 checkpoint is 1 GB; never load it whole)."""
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def _fragment_share(text: str, cfg: dict[str, Any]) -> float | None:
    """fragment_share of a text, using the CENSUS's own definition so the stratum is comparable.

    A non-blank line that matches a markup pattern is structural leakage and is skipped; every other non-blank
    line shorter than `max_fragment_chars` counts as a fragment. Returns None when there is no prose to score.
    """
    max_frag = int(cfg["two_column_suspect"]["max_fragment_chars"])
    markup_res = [re.compile(p) for p in cfg["markup_line_patterns"]]
    non_blank = fragments = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if any(r.match(stripped) for r in markup_res):
            continue
        non_blank += 1
        if len(stripped) < max_frag:
            fragments += 1
    return (fragments / non_blank) if non_blank else None


def _worst_class(books: list[str], census: dict[str, str], fold, order: list[str]) -> str | None:
    """The worst census class among the books a cluster was built from, or None when none resolves.

    Worst-class precedence is the census's own (STUB > SCRAMBLED > DIRTY > CLEAN): a cluster that touches one
    broken book is a broken cluster for the purpose of asking "may this class be extracted".
    """
    resolved = [census[fold(b)] for b in books if fold(b) in census]
    if not resolved:
        return None
    ranks = {name: i for i, name in enumerate(order)}
    return min(resolved, key=lambda c: ranks.get(c, len(ranks)))


def _passage(text: str, limit: int) -> str:
    """Trim a passage to the character cap at a word boundary so no word is broken by the printer."""
    text = text.strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit // 2 else cut).rstrip() + " …"


def build(dest: Path | None = None, reveal: bool = False) -> dict[str, Any]:
    """Build the sample and return the manifest. Pure w.r.t. its seed: same seed, same bytes.

    When ``reveal`` is true, also write ``T391_REVEAL.json`` — the bundle→cluster_id→segment_ids mapping that
    the blind manifest deliberately omits (T-406). The digest is computed identically either way, so the reveal
    carries the same seal and can be refused unless it equals the live manifest digest.
    """
    cfg = _load_cfg()
    t = cfg["t391"]
    rng = random.Random(int(t["seed"]))

    clusters = [
        r
        for r in _iter_jsonl(Path(STAGE1_5_CHECKPOINT))
        if not r.get("is_noise") and int(r.get("size") or 0) >= int(t["min_segments"])
    ]
    clusters.sort(key=lambda r: str(r["cluster_id"]))
    population = len(clusters)

    pool_n = min(int(t["candidate_pool"]), population)
    candidates = rng.sample(clusters, pool_n)

    needed: set[str] = set()
    for c in candidates:
        needed.update(str(s) for s in (c.get("segment_ids") or []))

    texts: dict[str, str] = {}
    for rec in _iter_jsonl(Path(STAGE1_CHECKPOINT)):
        sid = rec.get("segment_id")
        if sid in needed:
            texts[sid] = rec.get("text") or ""
            if len(texts) == len(needed):
                break

    fold = build_folder(cfg["reconcile"])
    census = load_census(cfg, fold)
    order = list(cfg["reconcile"]["class_order"])

    scored: list[tuple[str, dict[str, Any], float]] = []
    for c in candidates:
        present = [texts[str(s)] for s in (c.get("segment_ids") or []) if texts.get(str(s))]
        # A cluster whose segments are missing from S1 cannot be scored or printed: skip rather than
        # measure a partial join (D-2957: absent is not zero).
        if len(present) < int(t["min_segments"]):
            continue
        share = _fragment_share("\n".join(present), cfg)
        if share is None:
            continue
        cls = _worst_class([str(b) for b in (c.get("source_books") or [])], census, fold, order)
        if cls is None:
            continue  # unmatched: no class to stratify on, and it is counted in the manifest instead
        scored.append((cls, c, share))

    per_stratum: dict[str, list[tuple[dict[str, Any], float]]] = {}
    for cls, c, share in scored:
        per_stratum.setdefault(cls, []).append((c, share))
    for cls in per_stratum:
        per_stratum[cls].sort(key=lambda p: str(p[0]["cluster_id"]))

    out = dest or (ROOT / t["out_dir"])
    out.mkdir(parents=True, exist_ok=True)

    # FAIL-CLOSED: a stratum that cannot fill its allocation refuses the build rather than silently
    # re-weighting the sample. A short stratum means the pool is too small to answer the question it was
    # allocated to, and a quietly backfilled sample would report a number nobody declared.
    short = {k: (len(per_stratum.get(k, [])), int(v)) for k, v in t["allocation"].items()
             if len(per_stratum.get(k, [])) < int(v)}
    if short:
        raise SystemExit(f"REFUSED: stratum pool too small (have, want) {short} — raise candidate_pool")
    chosen: list[tuple[str, dict[str, Any], float]] = []
    for cls in sorted(t["allocation"], key=lambda k: order.index(k) if k in order else 99):
        want = int(t["allocation"][cls])
        chosen.extend((cls, c, sh) for c, sh in per_stratum.get(cls, [])[:want])

    rows: list[dict[str, str]] = []
    reveal_rows: list[dict[str, Any]] = []
    for i, (_stratum, c, _share) in enumerate(chosen, start=1):
        tag = f"b{i:02d}"
        seg_ids = sorted(str(s) for s in (c.get("segment_ids") or []))[: int(t["max_passages"])]
        body = [f"BUNDLE {tag}", ""]
        books = sorted(set(map(str, c.get("source_books") or [])))
        body.append(f"{len(seg_ids)} passages from {len(books)} book(s).")
        body.append("")
        for n, sid in enumerate(seg_ids, start=1):
            body.append(f"--- PASSAGE {n} ---")
            body.append(_passage(texts.get(sid, ""), int(t["max_passage_chars"])))
            body.append("")
        _write(out / f"{tag}.txt", "\n".join(body))
        rows.append(
            {
                "bundle": tag,
                "file": f"{tag}.txt",
                "passages": str(len(seg_ids)),
                "books": str(len(books)),
                **{k: "" for k in CSV_COLUMNS[4:]},
            }
        )
        reveal_rows.append(
            {
                "bundle": tag,
                "stratum": _stratum,
                "cluster_id": c.get("cluster_id"),
                "segment_ids": [str(s) for s in (c.get("segment_ids") or [])],
                "source_books": sorted(set(map(str, c.get("source_books") or []))),
                "fragment_share": round(_share, 6),
                "displayed_passages": seg_ids,
            }
        )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(CSV_COLUMNS))
    writer.writeheader()
    writer.writerows(rows)
    _write(Path(ROOT) / t["answer_sheet"] if dest is None else out / "T391_ANSWER_SHEET.csv", buf.getvalue())
    _write(out / "START_HERE.txt", INSTRUCTIONS)

    achieved = {b: sum(1 for x, _, _ in chosen if x == b) for b in t["allocation"]}
    manifest: dict[str, Any] = {
        "task": "T-391",
        "seed": int(t["seed"]),
        "population_clusters": population,
        "candidate_pool": pool_n,
        "scored": len(scored),
        "requested_allocation": dict(t["allocation"]),
        "achieved_allocation": achieved,
        "stratum": "census class of the cluster's worst source book (manifest only, never in a bundle)",
        "pool_by_stratum": {k: len(v) for k, v in sorted(per_stratum.items())},
        "fragment_share_by_bundle": {f"b{i:02d}": round(sh, 4) for i, (_, _, sh) in enumerate(chosen, 1)},
        "unmatched_pool_candidates": sum(1 for c in candidates
                                         if not _worst_class([str(b) for b in (c.get("source_books") or [])],
                                                             census, fold, order)),
        "bundles": len(chosen),
        "digest": hashlib.sha256(
            "\n".join(f"{b}:{c['cluster_id']}:{round(s, 6)}" for b, c, s in chosen).encode()
        ).hexdigest()[:16],
        "power": (
            f"allocation {dict(t['allocation'])}: a POSITIVE proves a class CAN carry a principle; a NEGATIVE "
            "cannot prove it cannot. The strata are deliberately UNEQUAL because the question is about one "
            "class (SCRAMBLED) against a control, so no corpus-wide share may be reported from this sample."
        ),
    }
    manifest["stratum_of_bundle"] = {f"b{i:02d}": b for i, (b, _, _) in enumerate(chosen, start=1)}
    _write(out / "T391_MANIFEST.json", json.dumps(manifest, indent=2) + "\n")
    if reveal:
        _write(out / "T391_REVEAL.json", json.dumps(reveal_rows, indent=2) + "\n")
    return manifest


def selftest() -> int:
    """Prove determinism, count, blindness and Excel-safety. Returns a process exit code."""
    a = tempfile.mkdtemp(prefix="t391a_")
    b = tempfile.mkdtemp(prefix="t391b_")
    ma = build(Path(a))
    build(Path(b))
    files_a = sorted(p.name for p in Path(a).iterdir())
    files_b = sorted(p.name for p in Path(b).iterdir())
    assert files_a == files_b, "file lists differ between two builds"
    for name in files_a:
        if name.endswith(".txt") or name.endswith(".csv"):
            assert (Path(a) / name).read_bytes() == (Path(b) / name).read_bytes(), f"{name} not byte-identical"
    bundles = [n for n in files_a if re.fullmatch(r"b\d\d\.txt", n)]
    total = sum(int(v) for v in ma["requested_allocation"].values())
    assert len(bundles) == total, f"{len(bundles)} != {total}"
    cfg = _load_cfg()
    forbidden = [str(x) for x in cfg["t391"]["forbidden_tokens"]]
    for name in bundles:
        text = (Path(a) / name).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{name} leaks class token {token}"
        assert "cluster" not in text.lower(), f"{name} leaks a cluster id"
    sheet = list(csv.DictReader((Path(a) / "T391_ANSWER_SHEET.csv").open(encoding="utf-8")))
    assert len(sheet) == total, f"answer sheet has {len(sheet)} rows"
    assert tuple(sheet[0].keys()) == CSV_COLUMNS, "answer sheet columns drifted"
    for row in sheet:
        assert re.fullmatch(r"b\d\d", row["bundle"]), row
        assert row["file"] == row["bundle"] + ".txt", row
    print(f"selftest OK: {total} bundles, {len(sheet)} rows, deterministic, blind, Excel-safe")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="T-391 blind three-way sample builder")
    ap.add_argument("--build", action="store_true", help="write bundles, answer sheet, manifest, instructions")
    ap.add_argument("--selftest", action="store_true", help="prove determinism, count, blindness, Excel-safety")
    ap.add_argument("--reveal", action="store_true", help="also write T391_REVEAL.json (bundle->cluster_id->segment_ids) for T-406")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if args.build:
        m = build(reveal=args.reveal)
        print(json.dumps({k: v for k, v in m.items() if k != "stratum_of_bundle"}, indent=2))
        print("\nwrote:", ROOT / _load_cfg()["t391"]["out_dir"])
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
