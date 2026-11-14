#!/usr/bin/env python3
"""Export the annotator replies as CSVs a person can open and filter.

WHY: five model replies arrived as JSON. JSON is for machines; the owner asked to EXAMINE them, which
means a spreadsheet. This exports four tables that together answer every question the sitting can
answer:

  principles_all.csv   one row per principle - filter by model, by bundle, by quote status
  summary_by_model.csv one row per model - how many principles, how many quotes verified, fabrication
  bundle_matrix.csv    one row per bundle - every model's principle NAMES side by side, for eyeballing
  agreement.csv        one row per model pair - how often two readers saw the same bundle the same way

TWO GUARDS THE JSON ROUND COULD NOT SEE:
- IDENTICAL FILES. If two submitted files hash the same, they are ONE reviewer, not two. The exporter
  detects it, marks the later one DUPLICATE_OF and drops it from the agreement table - otherwise a
  copied file reports as 100% agreement with itself and inflates the result.
- IT WRITES utf-8-sig so Excel opens non-ASCII text without mojibake.

NOTHING HERE IS A QUALITY VERDICT (D-3273): a verified quote proves grounding, not importance; lost
bundles are reported as MISSING, never as zero.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

REPO_START = Path(__file__).resolve().parent


def _repo_root(start: Path) -> Path:
    """Walk up to the directory that owns config/pipeline_config.yaml."""
    for cand in (start, *start.parents):
        if (cand / "config/pipeline_config.yaml").exists():
            return cand
    raise SystemExit(f"repo root not found above {start}")


REPO = _repo_root(REPO_START)
PACKET = REPO / "governance/evidence/T383_ANNOTATION_PACKET_20261114.jsonl"
OUTDIR = REPO / "governance/evidence/annotator_csv"

MIN_QUOTE_CHARS = 25      # a shorter "quote" cannot ground anything; it is a word, not evidence
NEAR_QUOTE_SHARE = 0.90   # share of a quote's 5-word shingles that must appear in one passage
MATCH_CONTAINMENT = 0.60  # per-principle vocabulary overlap that counts as the same principle
AGREE_MEAN = 0.60         # mean bidirectional coverage that counts as bundle agreement
STEM_PREFIX = 6           # crude lemma width; see stem()
SENSITIVITY_GRID = [(0, 0.55, 0.55), (0, 0.60, 0.60), (6, 0.50, 0.50), (6, 0.55, 0.55),
                    (6, 0.60, 0.60), (6, 0.65, 0.65)]
STOP = {
    "the", "a", "an", "of", "to", "and", "or", "in", "on", "for", "is", "are", "be", "by", "with",
    "as", "at", "from", "that", "this", "it", "its", "their", "your", "you", "we", "they", "can",
    "not", "no", "more", "than", "when", "which", "who", "into", "then", "there", "these",
}


def norm(text: str) -> str:
    """Collapse whitespace and case so a quote is compared to source text, not to formatting."""
    return " ".join(str(text or "").lower().split())


def stem(word: str) -> str:
    """Crude, dependency-free lemma approximation: truncate to STEM_PREFIX characters.

    WHY: the first agreement rule compared whole words, so "constructing" / "constructed" /
    construction counted as three different concepts. gpt reads "constructing a novel response"
    where Claude reads "constructed designs" - the same claim, scored as no overlap. With no
    stemmer on the box (nltk, snowballstemmer, spacy all absent) and no appetite for adding a
    dependency to a metric, prefix truncation is the cheapest sound approximation: it merges
    inflections and derivatives that share a root ("design/designed/designs", "select/selecting/
    selections", "strategy/strategic"). It is an APPROXIMATION and it says so: it will also merge
    unrelated words that share a six-letter prefix, which slightly inflates overlap. Declared, not
    hidden.
    """
    return word[:STEM_PREFIX] if len(word) > STEM_PREFIX else word


def tokens(text: str, prefix: int = STEM_PREFIX) -> set[str]:
    """Distinctive lowercase word tokens, stopwords removed, then stemmed."""
    return {
        (w[:prefix] if prefix and len(w) > prefix else w)
        for w in re.findall(r"[a-z0-9]+", str(text).lower())
        if len(w) > 2 and w not in STOP
    }


def load_packet() -> dict[str, dict]:
    """Bundle id -> band, size, passages."""
    out: dict[str, dict] = {}
    with PACKET.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                row = json.loads(line)
                out[row["cluster_id"]] = {
                    "band": row.get("band"),
                    "size": row.get("size"),
                    "texts": [str(s.get("text") or "") for s in row.get("segments") or []],
                }
    return out


def _walk_objects(text: str) -> dict[str, list[dict]]:
    """Scan concatenated JSON objects and keep every one that names a cluster_id.

    WHY A WALK AND NOT json.loads: the replies arrive as one object per line, and several models
    disregard that and emit them all on ONE line with no separator. json.loads rejects that whole
    file; raw_decode walks it object by object.
    """
    dec = json.JSONDecoder()
    out: dict[str, list[dict]] = {}
    i = 0
    while i < len(text):
        j = text.find("{", i)
        if j < 0:
            break
        try:
            obj, end = dec.raw_decode(text, j)
        except json.JSONDecodeError:
            i = j + 1
            continue
        if isinstance(obj, dict) and obj.get("cluster_id"):
            out[str(obj["cluster_id"])] = list(obj.get("principles") or [])
        i = end
    return out


def load_reply(path: Path) -> tuple[dict[str, list[dict]], str]:
    """Parse one model's reply. Returns (cluster_id -> principles, file status).

    TRANSPORT DAMAGE IS REPAIRED AND DECLARED, NEVER HIDDEN. One submitted file carried `\\\\"`
    (a backslash-backslash-quote) where the model meant `\\"` - a quote inside a quote, escaped one
    level too deep by whatever chat UI copied it. Strict JSON therefore ended the string early and
    the two bundles holding such a quote were unparseable, which would have been reported as
    "bundles missing" - a measurement error, since absent is not zero (D-2957). The repair is a
    one-level unescape of that exact sequence, it only fires when strict parsing loses bundles, the
    count is checked against the number of "cluster_id" headers the file itself declares, and the
    status records it. A wrong repair cannot pass silently: the quotes are then verified against the
    source text, so mangled text shows up as NOT_IN_SOURCE.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    out = _walk_objects(text)
    declared = text.count('"cluster_id"')
    status = "OK"
    if len(out) < declared and '\\\\"' in text:
        alt = _walk_objects(text.replace('\\\\"', '\\"'))
        if len(alt) > len(out):
            status = f"OK_UNESCAPED_QUOTES:{len(alt) - len(out)}"
            out = alt
    if len(out) != declared:
        status += f"_DECLARED{declared}_PARSED{len(out)}"
    return out, status


def shingles(text: str, n: int = 5) -> set[tuple[str, ...]]:
    """Word n-gram set, used to score a quote that is not an exact substring."""
    words = re.findall(r"[a-z0-9]+", str(text).lower())
    if len(words) < n:
        return set()
    return set(tuple(words[i : i + n]) for i in range(len(words) - n + 1))


def quote_status(quote: str, texts: list[str]) -> tuple[str, int, float]:
    """GRADED quote check: exact, punctuation-normalised, near, absent, or too short.

    WHY GRADED AND NOT BINARY: the first version of this exporter returned FOUND/NOT_IN_SOURCE, and
    it scored a quote differing by one em dash as a FABRICATION - it reported 22 fabricated claims,
    several of which were real sentences of the books. A metric that cannot tell a typographic edit
    from an invented sentence is worse than no metric, because it inflates the one number the whole
    instrument rests on. The ladder is therefore explicit and only the bottom rung is "fabricated":
      FOUND_EXACT        identical after collapsing whitespace and case
      FOUND_NORMALISED   identical after also stripping punctuation (em dash, smart quotes, hyphens)
      NEAR_QUOTE         >=NEAR_QUOTE_SHARE of the quote's 5-word shingles are in one passage
      NOT_IN_SOURCE      none of the above - the sentence is not in the books
      QUOTE_TOO_SHORT    under MIN_QUOTE_CHARS, cannot ground anything

    Returns (status, passage_number_or_0, score) with score = best containment seen in [0, 1].
    This is the SAME ladder as verify_annotator_output_20261114.py; the two must not drift.
    """
    raw = str(quote or "").strip()
    if len(raw) < MIN_QUOTE_CHARS:
        return "QUOTE_TOO_SHORT", 0, 0.0
    q = norm(raw)
    alpha = " ".join(re.findall(r"[a-z0-9]+", raw.lower()))
    for i, text in enumerate(texts, 1):
        if q and q in norm(text):
            return "FOUND_EXACT", i, 1.0
    for i, text in enumerate(texts, 1):
        flat = " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))
        if alpha and alpha in flat:
            return "FOUND_NORMALISED", i, 1.0
    best, best_pass = 0.0, 0
    qs = shingles(raw)
    if qs:
        for i, text in enumerate(texts, 1):
            share = len(qs & shingles(text)) / len(qs)
            if share > best:
                best, best_pass = share, i
    if best >= NEAR_QUOTE_SHARE:
        return "NEAR_QUOTE", best_pass, round(best, 3)
    return "NOT_IN_SOURCE", 0, round(best, 3)


def quote_ok(status: str) -> bool:
    """A quote is grounded unless the ladder puts it at or below NOT_IN_SOURCE.

    SINGLE READER FOR THE VERDICT (D-3034): the matrix, the summary and the fabrication rate all
    ask this function rather than re-deriving "which statuses count as passing" three times.
    """
    return status.startswith("FOUND") or status == "NEAR_QUOTE"


def principle_tokens(p: dict, prefix: int = STEM_PREFIX) -> set[str]:
    """The distinctive vocabulary of one principle: its name plus its claim."""
    return tokens(f"{p.get('name') or ''} {p.get('claim') or ''}", prefix)


def containment(a: set[str], b: set[str]) -> float:
    """How much of the SHORTER vocabulary appears in the longer; 0.0 when either is empty."""
    if not a or not b:
        return 0.0
    return len(a & b) / min(len(a), len(b))


def principle_match(pa: list[dict], pb: list[dict], threshold: float = MATCH_CONTAINMENT,
                    prefix: int = STEM_PREFIX) -> tuple[float, float, float]:
    """Match principles one-to-one, best-first, in BOTH directions.

    WHY PER-PRINCIPLE AND NOT PER-BUNDLE: comparing the union of a bundle's words on each side
    punishes whoever wrote MORE principles, and comparing best matches only in one direction
    punishes whoever wrote FEWER. Neither bias is knowledge. So each side's principles are matched
    against the other side's, and the two coverage directions are reported separately before they
    are averaged - a reader can then see that a 1-to-many split (one model packing three of the
    other's principles into one) is a GRANULARITY difference, not a disagreement.

    Returns (mean_coverage, coverage_a, coverage_b) all in [0, 1].
    """
    if not pa and not pb:
        return 1.0, 1.0, 1.0
    if not pa or not pb:
        return 0.0, 0.0, 0.0
    ta = [principle_tokens(p, prefix) for p in pa]
    tb = [principle_tokens(p, prefix) for p in pb]
    cov_a = sum(1 for t in ta if any(containment(t, u) >= threshold for u in tb)) / len(ta)
    cov_b = sum(1 for t in tb if any(containment(u, t) >= threshold for u in ta)) / len(tb)
    return (cov_a + cov_b) / 2, cov_a, cov_b


def agree(pa: list[dict], pb: list[dict]) -> bool:
    """Agreement on one bundle; two empty answers agree, one empty does not.

    A THRESHOLDED RATE IS A WEAK CLAIM (D-3273): the same five files produce anywhere from 4% to
    88% pairwise agreement depending on the matching threshold, so this boolean is a summary of the
    declared parameters, not a fact about the readers. `principle_match` also returns the continuous
    score, and agreement.csv reports that continuous score alongside the rate for this reason.
    """
    return principle_match(pa, pb)[0] >= AGREE_MEAN


def grounded_passages(cid: str, principles: list[dict], packet: dict[str, dict]) -> set[int]:
    """Which passages of the bundle a reader actually grounded in, on VERIFIED evidence.

    NOT the `passage_index` the model claims - the passage its quote was actually FOUND in. This is
    the only convergence signal in the whole set that does not depend on anyone's choice of words or
    on how many principles a reader decided to write, so it is immune to the granularity effect that
    makes lexical agreement unreadable (one model packing three of another's principles into one).
    """
    out: set[int] = set()
    texts = packet[cid]["texts"]
    for p in principles:
        _, pid, _ = quote_status(str(p.get("quote") or ""), texts)
        if pid:
            out.add(pid)
    return out


def passage_overlap(a: set[int], b: set[int]) -> float | None:
    """Share of the smaller cited-passage set that both readers used; None when either is empty."""
    if not a or not b:
        return None
    return len(a & b) / min(len(a), len(b))


LEDGER = REPO / "governance/evidence/annotator_digests.jsonl"


def ledger_seen() -> dict[str, str]:
    """digest -> "label@first_seen", from every previous export run.

    WHY THIS EXISTS (found 2026-11-14, after the hole had already opened): the duplicate check compared
    the files of ONE submission set against each other. That catches a copy submitted alongside its
    original, and it does NOT catch a STALE copy - a file that matched another model's EARLIER revision
    becomes "independent" the moment that other model is re-run and saved over its own path. That is not
    hypothetical: claude001.txt held digest 9ed8e60f at 16:19, was replaced at 16:37 by a different run,
    and kimi001.txt still holds 9ed8e60f - so the set-local rule would now count five readers where the
    truth is four independent answers plus one unattributable copy. A digest is a fact and it outlives a
    filename, so it is written down once and read forever.
    """
    out: dict[str, str] = {}
    if not LEDGER.is_file():
        return out
    for line in LEDGER.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out[str(row["digest"])] = f"{row['label']}@{row['first_seen']}"
    return out


def ledger_append(rows: list[dict]) -> None:
    """Append first-sightings only; a digest already in the ledger is never rewritten (append-only)."""
    known = ledger_seen()
    fresh = [r for r in rows if str(r["digest"]) not in known]
    if not fresh:
        return
    with LEDGER.open("a", encoding="utf-8") as f:
        for r in fresh:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    """Write one CSV as utf-8-sig so Excel opens it without mojibake."""
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main() -> None:
    """Read the replies named on the command line and export the four tables."""
    import sys
    files = [Path(a) for a in sys.argv[1:]]
    if not files:
        print("usage: export_annotator_csv_20261114.py <reply.txt> [reply.txt ...]")
        raise SystemExit(2)
    packet = load_packet()
    OUTDIR.mkdir(parents=True, exist_ok=True)

    seen: dict[str, str] = {}
    history = ledger_seen()
    models: dict[str, dict[str, list[dict]]] = {}
    meta: dict[str, str] = {}
    submissions: list[dict] = []
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for path in files:
        label = path.stem.replace("001", "").replace("_reply", "")
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        submissions.append({"label": label, "digest": digest, "bytes": len(raw), "first_seen": stamp})
        if digest in seen:
            meta[label] = f"DUPLICATE_OF:{seen[digest]}"
            continue
        seen[digest] = label
        if digest in history:
            prior_label = history[digest].split("@")[0]
            if prior_label != label:
                meta[label] = f"STALE_COPY_OF:{history[digest]}"
        models[label], parse_status = load_reply(path)
        if meta.get(label, "").startswith("STALE"):
            meta[label] += f"|{parse_status}"
        else:
            meta[label] = parse_status

    all_rows: list[list] = []
    per_model: list[list] = []
    matrix: list[list] = []
    for cid, info in packet.items():
        row = [cid, info["band"], info["size"]]
        for label in sorted(models):
            pr = models[label].get(cid)
            names = "; ".join(str(p.get("name") or "") for p in pr) if pr else ""
            fab = sum(1 for p in pr or [] if not quote_ok(quote_status(str(p.get("quote") or ""), info["texts"])[0]))
            row += [len(pr) if pr is not None else "", fab if pr else "", names]
        matrix.append(row)

    for label in sorted(models):
        answers = models[label]
        n_b, n_pr = 0, 0
        status_counts: Counter[str] = Counter()
        none_b = 0
        for cid, principles in answers.items():
            if cid not in packet:
                continue
            n_b += 1
            if not principles:
                none_b += 1
            for i, p in enumerate(principles, 1):
                n_pr += 1
                status, pid, score = quote_status(str(p.get("quote") or ""), packet[cid]["texts"])
                status_counts[status] += 1
                all_rows.append([
                    label, cid, packet[cid]["band"], packet[cid]["size"], i,
                    str(p.get("name") or ""), str(p.get("claim") or ""), str(p.get("quote") or ""),
                    len(str(p.get("quote") or "")), p.get("passage_index", ""), status, pid, score,
                ])
        missing = len(packet) - n_b
        verified = sum(v for k, v in status_counts.items() if quote_ok(k))
        fabricated = status_counts["NOT_IN_SOURCE"] + status_counts["QUOTE_TOO_SHORT"]
        per_model.append([
            label, meta.get(label, "OK"), n_b, missing, n_pr,
            status_counts["FOUND_EXACT"], status_counts["FOUND_NORMALISED"], status_counts["NEAR_QUOTE"],
            verified, status_counts["NOT_IN_SOURCE"], status_counts["QUOTE_TOO_SHORT"],
            f"{fabricated / n_pr:.1%}" if n_pr else "n/a", none_b,
        ])

    names = sorted(models)
    agr: list[list] = []
    sens: list[list] = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = models[names[i]], models[names[j]]
            shared = [c for c in set(a) & set(b) if c in packet]
            both_speak = [c for c in shared if a[c] and b[c]]
            scores = [principle_match(a[c], b[c]) for c in both_speak]
            mean_score = sum(s[0] for s in scores) / len(scores) if scores else 0.0
            cov_a = sum(s[1] for s in scores) / len(scores) if scores else 0.0
            cov_b = sum(s[2] for s in scores) / len(scores) if scores else 0.0
            srt = sorted(s[0] for s in scores)
            median = srt[len(srt) // 2] if srt else 0.0
            ov_all: list[float] = []
            ov_big: list[float] = []
            for c in both_speak:
                v = passage_overlap(grounded_passages(c, a[c], packet),
                                    grounded_passages(c, b[c], packet))
                if v is None:
                    continue
                ov_all.append(v)
                if packet[c]["size"] >= 3:
                    ov_big.append(v)
            hits = sum(1 for c in shared if agree(a[c], b[c]))
            speak_hits = sum(1 for c in both_speak if agree(a[c], b[c]))
            agr.append([
                names[i], names[j], len(shared), len(both_speak), hits,
                f"{hits / len(shared):.1%}" if shared else "n/a",
                f"{speak_hits / len(both_speak):.1%}" if both_speak else "n/a",
                f"{mean_score:.3f}" if scores else "n/a",
                f"{median:.3f}" if scores else "n/a",
                f"{cov_a:.3f}" if scores else "n/a",
                f"{cov_b:.3f}" if scores else "n/a",
                sum(1 for c in shared if not a[c] and b[c]),
                sum(1 for c in shared if a[c] and not b[c]),
                sum(1 for c in shared if not a[c] and not b[c]),
                f"{sum(ov_all) / len(ov_all):.3f}" if ov_all else "n/a",
                f"{sum(ov_big) / len(ov_big):.3f}" if ov_big else "n/a",
                len(ov_big),
            ])
            for prefix, thr, agg in SENSITIVITY_GRID:
                scored = [principle_match(a[c], b[c], thr, prefix)[0] for c in both_speak]
                rate = f"{sum(1 for s in scored if s >= agg) / len(scored):.1%}" if scored else "n/a"
                sens.append([names[i], names[j], prefix or "none", thr, agg, len(both_speak), rate])

    write_csv(OUTDIR / "principles_all.csv",
              ["model", "cluster_id", "band", "bundle_size", "principle_index", "name", "claim",
               "quote", "quote_chars", "passage_index", "quote_status", "quote_found_in_passage",
               "quote_score"],
              all_rows)
    write_csv(OUTDIR / "summary_by_model.csv",
              ["model", "file_status", "bundles_answered", "bundles_missing", "principles",
               "quotes_exact", "quotes_normalised", "quotes_near", "quotes_verified",
               "quotes_not_in_source", "quotes_too_short", "fabrication_rate",
               "bundles_answered_none"],
              per_model)
    header = ["cluster_id", "band", "bundle_size"]
    for label in names:
        header += [f"{label}_principles", f"{label}_fabricated", f"{label}_names"]
    write_csv(OUTDIR / "bundle_matrix.csv", header, matrix)
    write_csv(OUTDIR / "agreement.csv",
              ["model_a", "model_b", "bundles_shared", "bundles_both_speak", "bundles_agree",
               "agreement_rate", "agreement_when_both_speak", "mean_principle_match",
               "median_principle_match", "coverage_a_mean",
               "coverage_b_mean", "a_silent_b_speaks", "b_silent_a_speaks", "bundles_both_silent",
               "passage_overlap_all", "passage_overlap_bundles_3plus", "n_bundles_3plus"],
              agr)
    write_csv(OUTDIR / "agreement_sensitivity.csv",
              ["model_a", "model_b", "stem_prefix", "match_threshold", "agree_threshold",
               "bundles_both_speak", "agreement_rate"],
              sens)

    ledger_append(submissions)
    for dup, status in meta.items():
        if status.startswith("STALE"):
            print(f"WARNING: {dup} is byte-identical to an EARLIER revision of {status.split(':', 1)[1]} "
                  f"- it is a copy, not an independent reader; read its agreement figures as self-agreement.")
        if status.startswith("DUPLICATE"):
            print(f"WARNING: {dup} is byte-identical to {status.split(':')[1]} - excluded from agreement.")
        elif status != "OK":
            print(f"NOTE: {dup} file status = {status} (unparseable bundles were recovered, not dropped)")
    independent = [l for l, s in meta.items() if l in models and not s.startswith(("DUPLICATE", "STALE"))]
    print(f"independent models: {len(independent)} of {len(files)} files "
          f"({', '.join(sorted(independent))})")
    for l, s in meta.items():
        if l in models and s.startswith("STALE"):
            print(f"  NOT independent: {l} - a copy of an earlier {s.split(':', 1)[1].split('|')[0]}")
    print(f"wrote 4 CSVs to {OUTDIR.relative_to(REPO)}")
    print(f"principles rows: {len(all_rows)}")
    for label, status in meta.items():
        if label in models:
            counts = Counter(r[10] for r in all_rows if r[0] == label)
            print(f"  {label}: " + ", ".join(f"{k} {v}" for k, v in counts.most_common()))


if __name__ == "__main__":
    main()
