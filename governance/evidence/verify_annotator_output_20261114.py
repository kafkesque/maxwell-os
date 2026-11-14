#!/usr/bin/env python3
"""Verify LLM-annotator output for the T-383 gold set, and measure cross-model agreement.

WHY: the owner asked whether the annotation sitting could be delegated to other LLMs. It can, as a
SCREENING instrument, but only if the answer is machine-checkable - otherwise four models produce four
opinions and the pipeline's quality is decided by tone. The master prompt
(governance/evidence/ANNOTATOR_MASTER_PROMPT_20261114.md) therefore FORCES every principle to carry a
verbatim quote. This script checks those quotes against the source passages with no model in the loop,
so a fabricated principle is an arithmetic fact rather than a matter of taste.

WHAT IT REPORTS
- per model: bundles answered, principles, quotes found / not found, fabrication rate, none-rate;
- pairwise agreement between models (lexical token containment, the same rule the gold scorer uses);
- agreement against the pipeline's own extraction where a bundle has already been extracted.

WHAT IT MAY NOT CLAIM (D-3273): agreement is not truth. This measures whether readers converge, not
whether a principle is correct; quote verification proves a principle is GROUNDED IN TEXT, never that
it is the RIGHT abstraction. A shared blind spot is invisible here.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Iterable

REPO_START = Path(__file__).resolve().parent


def _repo_root(start: Path) -> Path:
    """Walk up to the directory that owns config/pipeline_config.yaml."""
    for cand in (start, *start.parents):
        if (cand / "config/pipeline_config.yaml").exists():
            return cand
    raise SystemExit(f"repo root not found above {start}")


REPO = _repo_root(REPO_START)
PACKET = REPO / "governance/evidence/T383_ANNOTATION_PACKET_20261114.jsonl"
LANE = REPO / "knowledge pipeline/stage2_extract/corpus-pass-20261112/checkpoint.jsonl"

MIN_QUOTE_CHARS = 25   # a shorter "quote" cannot ground anything; it is a word, not evidence
NEAR_QUOTE_SHARE = 0.90  # share of a quote's 5-word shingles that must appear in one passage
MATCH_CONTAINMENT = 0.60
STOP = {
    "the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "is", "are", "be", "by", "with",
    "as", "at", "from", "that", "this", "it", "its", "their", "your", "you", "we", "they", "can",
    "not", "no", "more", "than", "when", "which", "who", "into", "then", "there", "these",
}


def norm(text: str) -> str:
    """Collapse whitespace and case so a quote is compared to source text, not to formatting."""
    return " ".join(str(text or "").lower().split())


def tokens(text: str) -> set[str]:
    """Distinctive lowercase word tokens; stopwords removed so 'the' cannot create a match."""
    return {w for w in re.findall(r"[a-z0-9]+", str(text).lower()) if len(w) > 2 and w not in STOP}


def load_packet(path: Path) -> dict[str, list[str]]:
    """Bundle id -> the passage texts an annotator is allowed to quote from."""
    out: dict[str, list[str]] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            out[row["cluster_id"]] = [str(s.get("text") or "") for s in row.get("segments") or []]
    return out


def load_model(path: Path) -> dict[str, list[dict]]:
    """One annotator's answers: cluster_id -> principles. Tolerates fenced or prefaced JSON."""
    out: dict[str, list[dict]] = {}
    text = path.read_text(encoding="utf-8", errors="replace")
    for blob in re.findall(r"\{.*?\}\s*(?=\{|\Z)", text, re.S) or []:
        try:
            obj = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("cluster_id"):
            out[str(obj["cluster_id"])] = list(obj.get("principles") or [])
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and obj.get("cluster_id"):
            out.setdefault(str(obj["cluster_id"]), list(obj.get("principles") or []))
    return out


def shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    """Word n-gram set, used to score a quote that is not an exact substring."""
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    if len(words) < n:
        return set()
    return set(tuple(words[i : i + n]) for i in range(len(words) - n + 1))


def quote_status(quote: str, passages: list[str]) -> tuple[str, int, float]:
    """Grade a quote against the source: exact, punctuation-normalised, near, or absent.

    WHY GRADED AND NOT BINARY: the first version returned FOUND/NOT_IN_SOURCE, and it scored a quote
    that differed by one em dash as a FABRICATION. That is a false accusation, and a metric that
    cannot tell a typographic edit from an invented sentence is worse than no metric - it inflates the
    one number the whole instrument rests on. So the ladder is explicit, and only the last rung is
    "fabricated":
      FOUND_EXACT         identical after collapsing whitespace and case
      FOUND_NORMALISED    identical after also removing punctuation (em dash, smart quotes, hyphens)
      NEAR_QUOTE          >=NEAR_QUOTE_SHARE of the quote's 5-word shingles are in one passage
      NOT_IN_SOURCE       none of the above - the sentence is not there
      QUOTE_TOO_SHORT     under MIN_QUOTE_CHARS, cannot ground anything

    Returns (status, passage_number_or_0, score) where score is the best containment seen in [0,1].
    """
    raw = str(quote or "").strip()
    if len(raw) < MIN_QUOTE_CHARS:
        return "QUOTE_TOO_SHORT", 0, 0.0
    q = norm(raw)
    alpha = " ".join(re.findall(r"[a-z0-9]+", raw.lower()))
    best, best_pass = 0.0, 0
    for i, text in enumerate(passages, 1):
        if q and q in norm(text):
            return "FOUND_EXACT", i, 1.0
    for i, text in enumerate(passages, 1):
        flat = " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))
        if alpha and alpha in flat:
            return "FOUND_NORMALISED", i, 1.0
    qs = shingles(raw)
    if qs:
        for i, text in enumerate(passages, 1):
            share = len(qs & shingles(text)) / len(qs)
            if share > best:
                best, best_pass = share, i
    if best >= NEAR_QUOTE_SHARE:
        return "NEAR_QUOTE", best_pass, round(best, 3)
    return "NOT_IN_SOURCE", 0, round(best, 3)


def agree(a: set[str], b: set[str]) -> bool:
    """Two principles agree when the shorter one's distinctive tokens are mostly inside the longer."""
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= MATCH_CONTAINMENT


def bundle_agree(pa: list[dict], pb: list[dict]) -> bool:
    """Agreement on ONE bundle, with the empty case handled as a real answer.

    Two annotators both saying "nothing to extract here" AGREE. The previous rule compared token
    sets and therefore scored two Nones as a disagreement, which pushed every agreement figure down
    by exactly the number of none-bundles - a systematic, one-directional error in the instrument.
    """
    if not pa and not pb:
        return True
    if not pa or not pb:
        return False
    return agree(name_set(pa), name_set(pb))


def name_set(principles: Iterable[dict]) -> set[str]:
    """All distinctive tokens of one annotator's principles for a bundle, as a flat set."""
    acc: set[str] = set()
    for p in principles:
        acc |= tokens(str(p.get("name") or "") + " " + str(p.get("claim") or ""))
    return acc


def main(argv: list[str]) -> int:
    """Verify every supplied model file and print the agreement matrix."""
    if not argv:
        print(__doc__)
        print("usage: verify_annotator_output_20261114.py <modelA.jsonl> [modelB.jsonl ...]")
        return 2
    packet = load_packet(PACKET)
    lane: dict[str, list[dict]] = {}
    if LANE.exists():
        with LANE.open(encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("source_cluster") in packet:
                    lane.setdefault(rec["source_cluster"], []).append(rec)
    models: dict[str, dict[str, list[dict]]] = {}
    print(f"{'model':>28} {'bundles':>8} {'princ':>6} {'quotes ok':>10} {'fabricated':>11} {'none':>6}")
    for path in map(Path, argv):
        answers = load_model(path)
        models[path.stem] = answers
        n_pr = ok = bad = none = 0
        for cid, principles in answers.items():
            if not principles:
                none += 1
                continue
            for p in principles:
                n_pr += 1
                status = quote_status(str(p.get("quote") or ""), packet.get(cid, []))[0]
                ok += status.startswith("FOUND") or status == "NEAR_QUOTE"
                bad += status == "NOT_IN_SOURCE"
        rate = f"{bad / n_pr:.1%}" if n_pr else "n/a"
        print(f"{path.stem:>28} {len(answers):>8} {n_pr:>6} {ok:>10} {bad:>11} {rate:>6} {none:>6}")
    if len(models) < 2:
        print("\nONE MODEL ONLY: cross-model agreement needs at least two files.")
        return 0
    names = sorted(models)
    print("\nPAIRWISE AGREEMENT (bundles where the two annotators' principle tokens largely coincide):")
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = models[names[i]], models[names[j]]
            shared = [c for c in set(a) & set(b)]
            hits = sum(1 for c in shared if bundle_agree(a[c], b[c]))
            print(f"   {names[i]} vs {names[j]}: {hits}/{len(shared)} bundles agree"
                  f" ({hits/len(shared):.0%})" if shared else f"   {names[i]} vs {names[j]}: no shared bundles")
    if lane:
        print("\nAGAINST THE PIPELINE (not truth - agreement only):")
        for name in names:
            shared = [c for c in set(models[name]) & set(lane)]
            if not shared:
                continue
            hits = sum(1 for c in shared if bundle_agree(models[name][c], lane[c]))
            print(f"   {name} vs Qwen3-Coder: {hits}/{len(shared)} bundles agree ({hits/len(shared):.0%})")
    print("\nLIMITS: fabricated != wrong (a misquoted true principle still counts as fabricated, and a")
    print("faithful quote of a non-principle counts as grounded); agreement != truth (D-3273).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
