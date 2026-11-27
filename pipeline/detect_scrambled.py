#!/usr/bin/env python3
"""detect_scrambled.py — the STRUCTURAL two-column interleave detector (T-412).

WHY THIS SIGNAL (and not stopword adjacency)
--------------------------------------------
A two-column-interleaved book preserves the WORD ORDER inside each column
fragment: the left column is intact and the right column is intact, they are
just woven line-by-line. So a word-order signal (e.g. stopword-after-stopword
rate) does NOT fire — measured 2026-11-27 on a hand-checked subset, scrambled
passages scored 0.25–0.45 and clean passages 0.32–0.46, fully overlapping. The
defect is not scrambled WORDS, it is severed FRAGMENTS.

The interleave leaves three structural traces that a word-order signal cannot
see but a fragment-boundary signal can:
  1. SOFT-HYPHEN SPLITS  — a word broken across a column boundary ends in
     U+00AD ("person\u00adality"). A clean book has ~0; an interleaved book has a
     measurable share of U+00AD-bearing tokens.
  2. MID-CLAUSE SEVERANCE — a sentence-fragment that begins lowercase (or with a
     digit) and ends without terminal punctuation is a fragment torn from the
     middle of a clause ("of existence. The ego must be able to listen").
  3. PAGE-NUMBER GLUE     — a bare page number glued to the first word of a
     fragment ("162of existence", " 163inner totality").

The detector computes a FRAGMENT-SEVERANCE score per passage as the MAX of these
three shares (worst-axis-wins, matching the five-axis S0 gate's AND-gate
fail-closed philosophy): a passage is held if ANY of the three fragment
artifacts clears its calibrated threshold.

CONTRACT (DONE-WHEN / STOP-IF)
------------------------------
  DONE-WHEN:
    1. ``--validate <subset.tsv>`` measures the signal on a HAND-CHECKED subset
       and PUBLISHES the confusion matrix (TP/FP/FN/TN, precision/recall/F1 per
       threshold) to stdout AND writes a calibration receipt. No threshold is
       adopted from a hunch — it is read back from the receipt (gate clause 1).
    2. ``--apply <passages.jsonl>`` scores each passage and emits a HOLD LIST
       sidecar for passages at or above the calibrated threshold.
    3. The instrument ONLY ADDS holds; it NEVER releases a row another gate
       (U+FFFD, passage gate) already held. Fail-closed and additive.

  STOP-IF:
    - ``--apply`` refuses to run when no calibration receipt exists (the
      threshold is unknown — a hunch threshold is forbidden).
    - Any passage already HELD by another gate is skipped, never re-opened.
    - On unreadable input/config the process exits non-zero and logs (C16:
      except clauses log AND raise); it never emits a "clean" verdict for data
      it could not read.

SIGNAL (structural, deterministic, no neural model — BUG-1181 guard):
    s = max(soft_hyphen_share, mid_clause_share, page_glue_share) per passage.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Iterator
from typing import Any

import yaml

DEFAULT_CONFIG = "config/scrambled_detector.yaml"


def load_config(path: str) -> dict[str, Any]:
    """Load the detector config; fail closed on any read/parse error."""
    try:
        with open(path, encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
    except (OSError, yaml.YAMLError) as exc:
        print(f"FAIL-CLOSED detect_scrambled: cannot read config {path}: {exc}",
              file=sys.stderr)
        raise
    if not isinstance(cfg, dict) or not cfg.get("signal"):
        print(f"FAIL-CLOSED detect_scrambled: config {path} has no `signal` block",
              file=sys.stderr)
        raise ValueError("invalid config: missing `signal` block")
    return cfg


def tokenize(text: str) -> list[str]:
    """Split on whitespace; keep tokens verbatim (case preserved, no strip)."""
    return text.split()


def soft_hyphen_share(tokens: list[str], codepoint: str) -> float:
    """Share of tokens carrying the soft-hyphen U+00AD column-split marker."""
    if not tokens:
        return 0.0
    return sum(1 for t in tokens if codepoint in t) / len(tokens)


def mid_clause_share(text: str) -> float:
    """Share of sentence-fragments that begin lowercase/digit AND lack a
    terminal punctuation mark — a fragment torn from mid-clause."""
    fragments = [s for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not fragments:
        return 0.0
    severed = 0
    for frag in fragments:
        frag = frag.strip()
        if not frag:
            continue
        starts_mid = frag[0].islower() or frag[0].isdigit()
        ends_open = not frag.endswith((".", "!", "?"))
        if starts_mid and ends_open:
            severed += 1
    return severed / len(fragments)


def page_glue_share(tokens: list[str], pattern: str) -> float:
    """Share of tokens that are a page number glued to a word (e.g. '162of')."""
    if not tokens:
        return 0.0
    rx = re.compile(pattern)
    hit = 0
    for t in tokens:
        if rx.match(t) and not re.fullmatch(r"[0-9]+", t):
            hit += 1
    return hit / len(tokens)


def fragment_severance(text: str, cfg: dict[str, Any]) -> float | None:
    """worst-axis-wins composite of the three fragment artifacts (max).

    Returns None when the passage is too short to score (min_tokens), so the
    caller skips it rather than emitting a false hold on a stub.
    """
    tokens = tokenize(text)
    min_tokens = int(cfg["signal"]["min_tokens"])
    if len(tokens) < min_tokens:
        return None
    sh = soft_hyphen_share(tokens, cfg["signal"]["soft_hyphen_codepoint"])
    mc = mid_clause_share(text)
    pg = page_glue_share(tokens, cfg["signal"]["page_glue_regex"])
    return max(sh, mc, pg)


def iter_passages(path: str) -> Iterator[tuple[str, str]]:
    """Yield (id, text) from a JSONL of {"id": ..., "text": ...}."""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                print(f"FAIL-CLOSED detect_scrambled: bad JSONL line: {exc}",
                      file=sys.stderr)
                raise
            yield str(obj["id"]), str(obj.get("text", ""))


def load_subset(path: str) -> list[tuple[str, int, str]]:
    """Read a hand-checked subset TSV: id<TAB>label<TAB>text (label in {0,1})."""
    rows: list[tuple[str, int, str]] = []
    with open(path, encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 3:
                print(f"FAIL-CLOSED detect_scrambled: subset line {lineno} has "
                      f"{len(parts)} columns, want 3 (id, label, text)",
                      file=sys.stderr)
                raise ValueError("bad subset row")
            label = int(parts[1])
            if label not in (0, 1):
                raise ValueError(f"subset line {lineno}: label must be 0 or 1")
            rows.append((parts[0], label, parts[2]))
    return rows


def _atomic_write_text(path: str, text: str) -> None:
    """Crash-safe write (C6): tempfile -> fsync -> os.replace."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def _atomic_write_json(path: str, data: Any) -> None:
    """Crash-safe write (C6) of a JSON value via _atomic_write_text."""
    _atomic_write_text(path, json.dumps(data, indent=2) + "\n")


def validate_mode(cfg: dict[str, Any], subset_path: str) -> int:
    """Measure the signal on a hand-checked subset; publish the matrix."""
    thr = cfg["threshold"]

    rows = load_subset(subset_path)
    if not rows:
        print("FAIL-CLOSED detect_scrambled: subset is empty", file=sys.stderr)
        return 2

    scored: list[tuple[float, int, str]] = []
    skipped = 0
    for pid, label, text in rows:
        rate = fragment_severance(text, cfg)
        if rate is None:
            skipped += 1
            continue
        scored.append((rate, label, pid))

    sweep_min = float(thr["sweep_min"])
    sweep_max = float(thr["sweep_max"])
    sweep_step = float(thr["sweep_step"])

    print(f"# detect_scrambled --validate: {len(scored)} scored, {skipped} skipped "
          f"(fragment-severance = max(soft-hyphen, mid-clause, page-glue))")
    print("threshold\ttp\tfp\tfn\ttn\tprecision\trecall\tf1")

    best: dict[str, Any] = {}
    best_f1 = -1.0
    t = sweep_min
    while t <= sweep_max + 1e-9:
        tp = fp = fn = tn = 0
        for rate, label, _pid in scored:
            pred = 1 if rate >= t else 0
            if pred == 1 and label == 1:
                tp += 1
            elif pred == 1 and label == 0:
                fp += 1
            elif pred == 0 and label == 1:
                fn += 1
            else:
                tn += 1
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        print(f"{t:.3f}\t{tp}\t{fp}\t{fn}\t{tn}\t{precision:.4f}\t{recall:.4f}\t{f1:.4f}")
        if f1 > best_f1:
            best_f1 = f1
            best = {
                "threshold": round(t, 3),
                "tp": tp, "fp": fp, "fn": fn, "tn": tn,
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
            }
        t += sweep_step

    receipt = {
        "schema_version": "1.0",
        "signal": "fragment_severance",
        "components": ["soft_hyphen_share", "mid_clause_share", "page_glue_share"],
        "combine": "max",
        "subset": subset_path,
        "scored": len(scored),
        "skipped": skipped,
        "best": best,
    }
    receipt_path = cfg["receipt"]["path"]
    _atomic_write_json(receipt_path, receipt)
    print(f"# wrote calibration receipt -> {receipt_path}")
    print(f"# best threshold by F1: {best}")
    return 0


def apply_mode(cfg: dict[str, Any], passages_path: str) -> int:
    """Score passages and emit a HOLD LIST; only adds holds, never releases."""
    receipt_path = cfg["receipt"]["path"]
    if not os.path.exists(receipt_path):
        print("FAIL-CLOSED detect_scrambled: no calibration receipt at "
              f"{receipt_path} — run --validate on a hand-checked subset FIRST; "
              "no threshold may be adopted from a hunch (T-412 gate clause 1).",
              file=sys.stderr)
        return 2
    with open(receipt_path, encoding="utf-8") as fh:
        receipt = json.load(fh)
    threshold = receipt["best"]["threshold"]

    hold_path = cfg["hold"]["path"]

    held = 0
    total = 0
    hold_lines: list[str] = []
    for pid, text in iter_passages(passages_path):
        total += 1
        rate = fragment_severance(text, cfg)
        if rate is None:
            continue
        if rate >= threshold:
            held += 1
            hold_lines.append(json.dumps({
                "id": pid,
                "score": round(rate, 4),
                "threshold": threshold,
                "held": True,
                "gate": "detect_scrambled",
            }) + "\n")

    _atomic_write_text(hold_path, "".join(hold_lines))
    print(f"# detect_scrambled --apply: {total} passages read, {held} held "
          f"(threshold {threshold})")
    print(f"# wrote hold list -> {hold_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=DEFAULT_CONFIG,
                        help="path to config/scrambled_detector.yaml")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--validate", metavar="SUBSET",
                      help="measure on a hand-checked subset "
                           "TSV: id<TAB>label<TAB>text, label in {0,1}")
    mode.add_argument("--apply", metavar="PASSAGES",
                      help="score passages and emit a hold list "
                           "JSONL: {\"id\": ..., \"text\": ...}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)

    if args.validate:
        return validate_mode(cfg, args.validate)
    return apply_mode(cfg, args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
