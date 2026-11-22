#!/usr/bin/env python3
"""scripts/calibrate_phase_b_identity.py — measure whether "name+definition cosine" (bge-m3)
separates a reworded SAME concept from a DIFFERENT concept (D-3118 Phase B calibration).

WHY THIS INSTRUMENT EXISTS. D-3118 Phase B was ratified as "name+definition cosine + threshold,
default OFF", and its threshold has been UNCALIBRATED for four weeks (D-3621 #4/#8b). The one
number the governance has been waiting for is: at what cosine does a reworded body of the SAME
concept stop reading as a DIFFERENT concept. The identical-input rerun pair idem_a / idem_b is
the clean population to measure it on, because the two arms share corpus/chunker/models/taxonomy
and differ ONLY in the S2 sampler's decode — so a same-concept_key row across the arms is a
reworded body of the SAME concept (POSITIVE), and a different-concept_key row is a DIFFERENT
concept (NEGATIVE).

WHAT IT MEASURES, THREE SIGNALS, ONE TASK. The Phase B primitive is "name+definition cosine", but
that blends two signals that must be read apart or the finding will over-claim (D-3273):
  name_cos     — cosine of the NAME embedding. The name is what concept_key already folds; high
                 name_cos on a same-name pair is the Phase-A signal, not a Phase-B discovery.
  def_cos      — cosine of the DEFINITION embedding. THIS is the paraphrase question: can bge-m3
                 tell a reworded definition of the SAME concept from a definition of a DIFFERENT
                 concept? (The D-2932 hazard lives here: bge-m3 STS measures RELATEDNESS, not
                 paraphrase, and was retired as non-discriminative in the grounding path.)
  namedef_cos  — cosine of the "name definition" embedding. The ratified Phase B primitive.

WHY THE EXIT CODE. D-3621 rule: "an instrument that computes a reproducibility loss is not an
instrument until it has an exit code and a ladder line." This script exits 0 ONLY when it
produces a threshold AND reports the separation honestly; it exits 2 when bge-m3 fails to
separate positives from negatives (so a future caller cannot mistake a failed calibration for a
number). It exits 1 on an input/embedding fault (fail-closed, C16).

No LLM anywhere in this module (D-343): identity is deterministic + a frozen local embedder.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.dedup_identity import concept_key  # noqa: E402
from pipeline.embeddings import embed_texts_bge_m3  # noqa: E402
from pipeline.io_guard import safe_write  # noqa: E402  C6 atomic write (tmp → fsync → os.replace)

#: The three text variants embedded per row. `namedef` is the ratified Phase B primitive; the
#: other two exist to localise WHERE any separation lives (name vs definition), so a finding can
#: never claim the blend when only one limb carries it.
SIGNALS: tuple[str, ...] = ("name", "def", "namedef")

#: The cosine floor below which we declare "no separation". A separation below this is the
#: D-2932 non-discrimination result and MUST exit 2, not emit a threshold (C16: no silent fail).
MIN_SEPARATION_FOR_THRESHOLD: float = 0.10


def _load_checkpoint(path: Path) -> list[dict]:
    """Load a line-delimited JSONL S5 checkpoint (the pretty-printed JSONL form)."""
    records: list[dict] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def _embed(rows: list[dict]) -> dict[str, np.ndarray]:
    """Embed the three text variants for every row; returns one float32 matrix per signal.

    The name is the short concept label; the definition is the body's one-sentence claim. The
    `namedef` text is `name + " " + definition`, matching D-3118's "name+definition cosine".
    """
    texts: dict[str, list[str]] = {s: [] for s in SIGNALS}
    for r in rows:
        name = str(r.get("name") or "").strip()
        definition = str(r.get("definition") or "").strip()
        texts["name"].append(name)
        texts["def"].append(definition)
        texts["namedef"].append(f"{name} {definition}".strip())
    out: dict[str, np.ndarray] = {}
    for signal in SIGNALS:
        vecs = embed_texts_bge_m3(texts[signal])
        vecs = np.asarray(vecs, dtype=np.float32)
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0  # a zero vector must not NaN the cosine (and is itself a signal)
        out[signal] = vecs / norms
    return out


def _cosine(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pairwise cosine between two L2-normalised matrices; shape (len(a), len(b))."""
    return a @ b.T


def _sweep(pos: np.ndarray, neg: np.ndarray) -> dict:
    """Best threshold over the [0,1] grid by F1, with precision/recall at that threshold.

    `pos` and `neg` are 1-D cosine scores. A pair is "predicted same-concept" when cos >= t.
    Precision = true positives / predicted positives; recall = true positives / all positives.
    """
    if pos.size == 0 or neg.size == 0:
        return {"best_threshold": None, "precision": None, "recall": None, "f1": None,
                "auc": None, "mean_pos": float(pos.mean()) if pos.size else None,
                "mean_neg": float(neg.mean()) if neg.size else None}
    best: dict = {}
    for t in np.arange(0.50, 1.0001, 0.01):
        tp = float((pos >= t).sum())
        fp = float((neg >= t).sum())
        fn = float((pos < t).sum())
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        if not best or f1 > best["f1"]:
            best = {"threshold": float(t), "precision": precision, "recall": recall, "f1": f1}
    # AUROC via rank: fraction of (pos, neg) pairs where pos > neg (ties counted half).
    combined = np.concatenate([pos, neg])
    ranks = combined.argsort(kind="stable").argsort()
    pos_ranks = ranks[: pos.size]
    auc = (pos_ranks.sum() - pos.size * (pos.size - 1) / 2.0) / (pos.size * neg.size)
    best["auc"] = float(auc)
    best["mean_pos"] = float(pos.mean())
    best["mean_neg"] = float(neg.mean())
    best["separation"] = float(pos.mean() - neg.mean())
    return best


def _full_matrix_sweep(cos_matrix: np.ndarray, pos_idx: list[tuple[int, int]],
                       neg_pairs: list[tuple[int, int]],
                       thresholds: tuple[float, ...]) -> dict[str, dict]:
    """FPR/FNR across the WHOLE pair space for one signal's cosine matrix (D-3624 issue (b)).

    `pos_idx` are same-concept_key/diff-fb_id pairs (a reworded body of the SAME concept); `neg_pairs`
    are ALL different-concept_key pairs (a different concept). The balanced sample answers "does the
    signal separate?"; this sweep answers "what does a SINGLE threshold BUY across the full 463x466
    space?" — the precision-first question. The hazard D-3621 names is exactly the tail the balanced
    sample under-represents: different concepts whose cosine reaches near 1.0 (the related-concept tail).
    """
    pos = np.array([cos_matrix[i, j] for i, j in pos_idx], dtype=np.float64)
    neg = np.array([cos_matrix[i, j] for i, j in neg_pairs], dtype=np.float64)
    sweep: dict[str, dict] = {}
    for t in thresholds:
        tp = float((pos >= t).sum())
        fp = float((neg >= t).sum())
        fn = float((pos < t).sum())
        tn = float((neg < t).sum())
        sweep[str(t)] = {
            "threshold": t,
            "n_pos": int(pos.size),
            "n_neg": int(neg.size),
            "false_positives": int(fp),
            "false_negatives": int(fn),
            "fpr": round(fp / (fp + tn), 6) if (fp + tn) else None,
            "fnr": round(fn / (tp + fn), 6) if (tp + fn) else None,
            "pos_min_cosine": round(float(pos.min()), 6),
            "neg_max_cosine": round(float(neg.max()), 6),
        }
    return sweep


def main() -> int:
    ap = argparse.ArgumentParser(description="D-3118 Phase B cosine-threshold calibration.")
    ap.add_argument("--arm-a", type=Path,
                    default=PROJECT_ROOT / "knowledge pipeline" / "stage5_verify" / "idem_a" / "checkpoint.jsonl")
    ap.add_argument("--arm-b", type=Path,
                    default=PROJECT_ROOT / "knowledge pipeline" / "stage5_verify" / "idem_b" / "checkpoint.jsonl")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / "governance" / "phase_b_calibration_20261122.json")
    ap.add_argument("--embed/--no-embed", dest="embed", action="store_true", default=True,
                    help="embed and calibrate (default); --no-embed reports identity stats only")
    args = ap.parse_args()

    a = _load_checkpoint(args.arm_a)
    b = _load_checkpoint(args.arm_b)
    if not a or not b:
        print(f"calibrate_phase_b: empty checkpoint (A={len(a)}, B={len(b)}) — fail-closed", file=sys.stderr)
        return 1

    # ── identity stats (deterministic, no embeddings) ────────────────────────────────
    ck_a = {r.get("fb_id"): concept_key(str(r.get("name") or "")) for r in a}
    ck_b = {r.get("fb_id"): concept_key(str(r.get("name") or "")) for r in b}
    fb_a = {r.get("fb_id") for r in a}
    fb_b = {r.get("fb_id") for r in b}
    ck_a_set = set(ck_a.values())
    ck_b_set = set(ck_b.values())
    stats = {
        "rows_a": len(a), "rows_b": len(b),
        "fb_id_intersection": len(fb_a & fb_b),
        "concept_key_intersection": len(ck_a_set & ck_b_set),
        "concept_key_recall_a": round(len(ck_a_set & ck_b_set) / len(ck_a_set), 4) if ck_a_set else None,
    }

    # POSITIVE pairs: same concept_key, DIFFERENT fb_id (a reworded body of the SAME concept).
    # NEGATIVE pairs: different concept_key (a different concept).
    b_by_ck: dict[str, list[int]] = {}
    for j, rb in enumerate(b):
        b_by_ck.setdefault(ck_b[rb.get("fb_id")], []).append(j)
    pos_idx: list[tuple[int, int]] = []
    neg_idx: list[tuple[int, int]] = []
    for i, ra in enumerate(a):
        ck = ck_a[ra.get("fb_id")]
        for j in b_by_ck.get(ck, []):
            if ra.get("fb_id") != b[j].get("fb_id"):
                pos_idx.append((i, j))
        # negative: the first different-concept_key partner in the other arm, one per row,
        # so the calibration reads the SAME positive population against a DIFFERENT-concept
        # population of equal size (a balanced control, not a 463x466 all-pairs blow-up).
        for j, rb in enumerate(b):
            if ck_b[rb.get("fb_id")] != ck:
                neg_idx.append((i, j))
                break
    stats["same_concept_key_diff_fb_id_positives"] = len(pos_idx)
    stats["different_concept_key_negatives_sampled"] = len(neg_idx)

    report: dict = {"identity_stats": stats, "signals": {}}

    if not args.embed:
        report["note"] = "identity stats only (--no-embed); no threshold computed"
        args.out.parent.mkdir(parents=True, exist_ok=True)
        safe_write(args.out, json.dumps(report, indent=2) + "\n", shrink_guard=False)
        print(json.dumps(stats, indent=2))
        return 0

    # ── embed once per arm, then pairwise cosine ──────────────────────────────────────
    emb_a = _embed(a)
    emb_b = _embed(b)

    separated = False
    for signal in SIGNALS:
        cos = _cosine(emb_a[signal], emb_b[signal])
        pos_scores = np.array([cos[i, j] for i, j in pos_idx], dtype=np.float64)
        neg_scores = np.array([cos[i, j] for i, j in neg_idx], dtype=np.float64)
        result = _sweep(pos_scores, neg_scores)
        report["signals"][signal] = {
            "n_pos": int(pos_scores.size), "n_neg": int(neg_scores.size),
            **result,
        }
        sep = result.get("separation")
        if signal == "namedef" and sep is not None and sep >= MIN_SEPARATION_FOR_THRESHOLD:
            separated = True

    # ── full-matrix sweep: ALL-PAIRS FPR/FNR, not the balanced sample ─────────────────
    # The balanced sample answers "does the signal separate?" (AUC/separation). The full matrix
    # answers "what does a SINGLE threshold BUY across the whole 463x466 pair space?" — the
    # precision-first question. The hazard D-3621 names is exactly the tail the balanced sample
    # under-represents: different concepts whose cosine reaches near 1.0 (the related-concept tail).
    # D-3624 issue (b): the embedding_recall gate indexes the DEFINITION vector ALONE, so the
    # definition-only full-matrix error rate must be measured alongside `namedef` — the namedef
    # figure does not transfer to the definition-only gate. Both reuse the already-embedded
    # matrices from `_embed` (no re-embedding). The different-concept_key pair index is
    # signal-invariant, so build it once.
    neg_pairs: list[tuple[int, int]] = []
    for i, ra in enumerate(a):
        ck_i = ck_a[ra.get("fb_id")]
        for j, rb in enumerate(b):
            if ck_b[rb.get("fb_id")] != ck_i:
                neg_pairs.append((i, j))
    full_matrix: dict[str, dict] = {}
    for signal in ("namedef", "def"):
        cos_matrix = _cosine(emb_a[signal], emb_b[signal])
        full_matrix[signal] = _full_matrix_sweep(cos_matrix, pos_idx, neg_pairs, (0.75, 0.85))
    report["full_matrix"] = full_matrix

    report["separation_floor"] = MIN_SEPARATION_FOR_THRESHOLD
    report["verdict"] = "SEPARATED" if separated else "NOT_SEPARATED"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    safe_write(args.out, json.dumps(report, indent=2, sort_keys=True) + "\n", shrink_guard=False)

    print(json.dumps(report, indent=2))
    print(f"\nLADDER: namedef separation={report['signals']['namedef'].get('separation')} "
          f"(floor {MIN_SEPARATION_FOR_THRESHOLD}) -> {report['verdict']}")
    if not separated:
        print("calibrate_phase_b: bge-m3 did NOT separate same-concept rewording from a different "
              "concept on namedef cosine — refusing to emit a threshold (exit 2, D-3621 rule)", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
