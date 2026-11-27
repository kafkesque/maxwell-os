"""Deterministic specificity/granularity scalar for the depth axis (D-3647 / T-476, stage 1 SIGNAL).

Re-implements Ko et al. 1811.05085 ("Domain Agnostic Real-Valued Specificity Prediction") as a
MODEL-FREE, deterministic, real-valued specificity scalar ``s in [0,1]`` over ``source_text``.
Specificity is "the amount and exactness of detail expressed in language" (2610.01046); the scalar
is an ordinal PRIOR plus a decisiveness band, never a hard rule.

WHY "prior + band, never a hard rule" (D-3647 clause 4 / 2610.01046). Specificity is a WEAK anchor
on technical docs: the general-domain SpeciTeller and the Ko et al. target-adapted predictor produce
same-sentence rank agreement between -0.066 and 0.510. So this module feeds stage 2 SELECT as a cheap
prior, and its decisiveness band is REPORTED but not yet ACTED on -- the skip-the-LLM-call gate ships
only after a measured confusion matrix on a hand-checked depth subset (the T-412 clause-1 rule).

TAXONOMY INDEPENDENCE (D-3647). :func:`specificity_scalar` depends ONLY on ``config/depth_signal.yaml``
(feature weights, lexicons, length parameters). It reads no depth label and no ``depth_classes.yaml``,
so a 4->5 level promotion never touches the scalar. The ordinal PRIOR (:func:`depth_prior`) maps ``s``
onto the closed menu using equal-width bands derived from the class COUNT in ``depth_classes.yaml``
(via :mod:`pipeline.depth_rubric`), so a promotion re-bands automatically with no second calibration
surface. generator != verifier != signal (D-3647 clause 1): this module loads NO model (BUG-1181) and
performs no I/O beyond reading its config once (cached).
"""
from __future__ import annotations

import argparse
import functools
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SIGNAL_CONFIG = REPO / "config" / "depth_signal.yaml"

# The T-476 gate runs this file directly (``python3 pipeline/depth_signal.py --validate``), which puts
# ``pipeline/`` on sys.path[0] instead of the repo root; make ``pipeline.*`` importable in both modes.
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

# Structural (syntactic) patterns. The tunable numbers and lexicons live in config/depth_signal.yaml
# (C12): acronym min/max length, notation chars, weights, scale, length ceiling, and the lexicons.
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9']*")
_SENTENCE_TERMINALS = ".!?"

# Model-loading libraries this module must NEVER import (BUG-1181: unloading any resident oMLX
# model stops the scheduler every resident shares). The scalar is deterministic and model-free.
_MODEL_LIB_NAMES = ("torch", "transformers", "ollama", "sentence_transformers")


def _assert_no_model_load() -> None:
    """Fail-closed (C16): refuse to import if THIS module pulled a neural/embedding runtime.

    Checks this module's OWN globals (not ``sys.modules``): another stage may legitimately hold a
    resident model, but a stray ``import torch`` here would place ``torch`` in this module's
    namespace and is the exact BUG-1181 defect the no-model-load contract forbids.
    """
    offenders = [m for m in _MODEL_LIB_NAMES if m in globals()]
    if offenders:
        raise RuntimeError(
            f"depth_signal must not import a model-loading library (BUG-1181): {offenders}. "
            "The specificity scalar is deterministic and model-free; remove the import."
        )


_assert_no_model_load()


@dataclass(frozen=True)
class DepthSignal:
    """The stage-1 SIGNAL output: scalar + ordinal prior + decisiveness band.

    Attributes:
        scalar: specificity s in [0,1] (higher = more specific = narrower scope).
        prior_level: the depth level label ``s`` maps to (member of depth_classes.yaml).
        prior_index: 0-based ordinal index of ``prior_level`` in the closed menu (0 = broadest).
        decisiveness: normalized distance to the nearest boundary, in [0,1]; 1.0 = band center
            (maximally decisive), 0.0 = exactly on a boundary (maximally ambiguous).
        margin: raw distance to the nearest internal boundary, in [0, 1/(2n)] for n classes.
        skip_recommended: True only when the config skip gate is enabled AND decisive; the gate is
            OFF until the band is calibrated (D-3647 clause 4), so this is False in production today.
    """

    scalar: float
    prior_level: str
    prior_index: int
    decisiveness: float
    margin: float
    skip_recommended: bool


@functools.lru_cache(maxsize=1)
def load_signal_config() -> dict:
    """Load ``config/depth_signal.yaml`` (cached). Fail-closed on any parse/validation error (C16)."""
    try:
        cfg = yaml.safe_load(SIGNAL_CONFIG.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 — C16: never silently degrade
        raise RuntimeError(f"depth_signal.yaml unreadable: {e}") from e
    if not isinstance(cfg, dict) or not isinstance(cfg.get("signal"), dict):
        raise RuntimeError("depth_signal.yaml is empty or lacks the 'signal' block")
    sig = cfg["signal"]
    weights = sig.get("weights")
    if not isinstance(weights, dict):
        raise RuntimeError("depth_signal.yaml#signal.weights must be a mapping (C16)")
    for name in ("generality", "specificity", "notation", "length"):
        if name not in weights or not isinstance(weights[name], (int, float)):
            raise RuntimeError(f"depth_signal.yaml#signal.weights.{name} missing or non-numeric (C16)")
    scale = sig.get("scale")
    if not isinstance(scale, (int, float)) or scale <= 0:
        raise RuntimeError("depth_signal.yaml#signal.scale must be > 0 (C16)")
    length = sig.get("length")
    if not isinstance(length, dict) or not isinstance(length.get("max_words"), int) or length["max_words"] <= 0:
        raise RuntimeError("depth_signal.yaml#signal.length.max_words must be a positive int (C16)")
    acronym = sig.get("acronym")
    if not isinstance(acronym, dict) or not isinstance(acronym.get("min_len"), int) or not isinstance(acronym.get("max_len"), int):
        raise RuntimeError("depth_signal.yaml#signal.acronym min_len/max_len must be ints (C16)")
    if acronym["min_len"] > acronym["max_len"]:
        raise RuntimeError("depth_signal.yaml#signal.acronym min_len exceeds max_len (C16)")
    for key in ("general_lexicon", "hedge_lexicon"):
        if not isinstance(sig.get(key), list) or not sig[key]:
            raise RuntimeError(f"depth_signal.yaml#signal.{key} must be a non-empty list (C16)")
    if not isinstance(sig.get("notation_chars"), str) or not sig["notation_chars"]:
        raise RuntimeError("depth_signal.yaml#signal.notation_chars must be a non-empty string (C16)")
    skip = sig.get("skip")
    if not isinstance(skip, dict) or not isinstance(skip.get("enabled"), bool) or not isinstance(skip.get("threshold"), (int, float)):
        raise RuntimeError("depth_signal.yaml#signal.skip must declare enabled (bool) + threshold (C16)")
    return sig


def _features(text: str) -> tuple[dict[str, float], int]:
    """Return the deterministic feature vector and the word count for ``text``.

    Pure, model-free: acronyms, numbers, notation, proper nouns (specific), abstract words + hedges
    (general), and a saturating length term. All thresholds/lexicons come from config.
    """
    sig = load_signal_config()
    acronym_min = sig["acronym"]["min_len"]
    acronym_max = sig["acronym"]["max_len"]
    notation_chars = sig["notation_chars"]
    general = frozenset(sig["general_lexicon"])
    hedge = frozenset(sig["hedge_lexicon"])

    words: list[str] = []
    spec_count = 0
    gen_count = 0
    for m in _WORD_RE.finditer(text):
        word = m.group()
        words.append(word)
        lower = word.lower()
        # general signal: abstract/universal words + hedges (push s DOWN)
        if lower in general or lower in hedge:
            gen_count += 1
        # specific signal: acronym, number, or mid-sentence proper noun (push s UP)
        if word.isupper() and word.isalpha() and acronym_min <= len(word) <= acronym_max:
            spec_count += 1
        elif any(ch.isdigit() for ch in word):
            spec_count += 1
        else:
            prev_ch = text[m.start() - 1] if m.start() > 0 else ""
            is_sentence_initial = m.start() == 0 or prev_ch in _SENTENCE_TERMINALS or prev_ch in "\n\r"
            if (
                not is_sentence_initial
                and word.isalpha()
                and word[0].isupper()
                and word[1:].islower()
            ):
                spec_count += 1

    n = len(words)
    # notation share over non-space characters (bounded, deterministic)
    non_space = sum(1 for ch in text if not ch.isspace())
    notation_count = sum(1 for ch in text if ch in notation_chars)
    notation_ratio = (notation_count / non_space) if non_space else 0.0

    # length feature: saturating log (Granuscore: specificity is non-linear beyond length)
    max_words = sig["length"]["max_words"]
    length_feature = math.log(1 + n) / math.log(1 + max_words)

    feats = {
        "specificity": (spec_count / n) if n else 0.0,
        "generality": (gen_count / n) if n else 0.0,
        "notation": notation_ratio,
        "length": length_feature,
    }
    return feats, n


def specificity_scalar(text: str) -> float:
    """Return the deterministic specificity scalar ``s in [0,1]`` over ``text``.

    TAXONOMY-INDEPENDENT: depends only on ``config/depth_signal.yaml`` (no depth label, no
    ``depth_classes.yaml``). Higher ``s`` = more specific = narrower epistemic scope.
    """
    sig = load_signal_config()
    w = sig["weights"]
    feats, _ = _features(text)
    pos = w["specificity"] * feats["specificity"] + w["notation"] * feats["notation"] + w["length"] * feats["length"]
    neg = w["generality"] * feats["generality"]
    raw = pos - neg
    return 1.0 / (1.0 + math.exp(-sig["scale"] * raw))


def depth_prior(text: str) -> DepthSignal:
    """Map the specificity scalar onto the closed depth menu, with a decisiveness band.

    The prior level is the equal-width band containing ``s`` over the class COUNT from
    ``config/depth_classes.yaml`` (via :mod:`pipeline.depth_rubric`); a 4->5 promotion re-bands
    automatically. ``skip_recommended`` is False unless the (uncalibrated) skip gate is enabled.
    """
    # Lazy import keeps specificity_scalar taxonomy-independent (D-3647): only the PRIOR reads the menu.
    from pipeline.depth_rubric import load_depth_classes

    s = specificity_scalar(text)
    classes = sorted(load_depth_classes()["classes"], key=lambda c: c["id"])
    n_classes = len(classes)
    prior_index = min(int(s * n_classes), n_classes - 1)
    prior_level = classes[prior_index]["label"]

    internal = [i / n_classes for i in range(1, n_classes)]
    margin = min(abs(s - b) for b in internal) if internal else 0.0
    half_width = 0.5 / n_classes
    decisiveness = (margin / half_width) if half_width > 0 else 1.0
    decisiveness = min(1.0, max(0.0, decisiveness))

    skip_cfg = load_signal_config()["skip"]
    skip_recommended = bool(skip_cfg["enabled"]) and decisiveness >= skip_cfg["threshold"]

    return DepthSignal(
        scalar=s,
        prior_level=prior_level,
        prior_index=prior_index,
        decisiveness=decisiveness,
        margin=margin,
        skip_recommended=skip_recommended,
    )


# ── validation gate (T-476: python3 pipeline/depth_signal.py --validate) ─────────────────────
def _validate() -> int:
    """Prove the scalar is deterministic, bounded, config-first, model-free, taxonomy-independent."""
    sig = load_signal_config()  # raises C16 on malformed config -> gate fails closed
    problems: list[str] = []

    # 1. config-first: the signal config must carry NO depth menu (taxonomy independence). The scalar
    #    reads ONLY this file; the level labels/definitions live in depth_classes.yaml (via depth_rubric),
    #    and only the ordinal PRIOR (depth_prior) reads them.
    for k in ("classes", "labels", "definitions", "menu"):
        if k in sig:
            problems.append(f"signal.{k} is a depth menu; level labels belong in depth_classes.yaml only")
    # The parsed data (not comments) must not reference the depth menu file: the scalar reads only this file.
    def _mentions_menu(node: object) -> bool:
        if isinstance(node, dict):
            return any(_mentions_menu(v) for v in node.values())
        if isinstance(node, (list, tuple)):
            return any(_mentions_menu(v) for v in node)
        return isinstance(node, str) and "depth_classes" in node

    if _mentions_menu(sig):
        problems.append("depth_signal.yaml data references depth_classes.yaml; the scalar must be taxonomy-independent")

    # 2. determinism + range + weak-monotonic sanity.
    fixtures = {
        "general": "Every system always obeys the fundamental law in all cases, without exception.",
        "specific": "The BERT model applies masked language modeling with a 15% masking probability across 12 transformer layers (fine-tuned via LoRA).",
        "empty": "",
        "short": "a",
    }
    for name, text in fixtures.items():
        a = specificity_scalar(text)
        b = specificity_scalar(text)
        if a != b:
            problems.append(f"non-deterministic on {name!r}: {a} != {b}")
        if not (0.0 <= a <= 1.0):
            problems.append(f"scalar out of range on {name!r}: {a}")
    s_gen = specificity_scalar(fixtures["general"])
    s_spec = specificity_scalar(fixtures["specific"])
    if not (s_spec > s_gen):
        problems.append(f"specific fixture did not out-score general fixture ({s_spec:.4f} <= {s_gen:.4f})")

    # 3. prior consistency against the closed menu.
    from pipeline.depth_rubric import load_depth_classes
    labels = {c["label"] for c in load_depth_classes()["classes"]}
    for name, text in fixtures.items():
        sig_out = depth_prior(text)
        if sig_out.prior_level not in labels:
            problems.append(f"prior level {sig_out.prior_level!r} not in depth_classes.yaml on {name!r}")
        if not (0.0 <= sig_out.decisiveness <= 1.0):
            problems.append(f"decisiveness out of range on {name!r}: {sig_out.decisiveness}")
        if sig_out.skip_recommended:
            problems.append("skip_recommended is True while the uncalibrated skip gate must stay OFF (D-3647 clause 4)")

    # 4. no model load (BUG-1181): the module must not pull a neural/embedding runtime.
    forbidden = ("torch", "transformers", "ollama", "sentence_transformers")
    loaded = {m.split(".")[0] for m in sys.modules}
    hit = [m for m in forbidden if m in loaded]
    if hit:
        problems.append(f"model-loading module(s) already imported: {hit}")
    src = Path(__file__).read_text(encoding="utf-8")
    for m in forbidden:
        if re.search(rf"^\s*(import|from)\s+{m}\b", src, flags=re.MULTILINE):
            problems.append(f"module imports model-loading library {m} (BUG-1181)")

    if problems:
        print("FAIL depth signal:", "; ".join(problems))
        return 1
    print(
        "ok depth signal: deterministic specificity scalar in [0,1], config-first, model-free, "
        f"taxonomy-independent prior over {len(labels)}-level menu "
        f"(general={s_gen:.4f} < specific={s_spec:.4f}); skip gate OFF (uncalibrated, D-3647 clause 4)"
    )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Deterministic depth specificity signal (D-3647/T-476)")
    p.add_argument("--validate", action="store_true", help="run the T-476 gate and exit")
    p.add_argument("--text", help="score one text and print scalar + prior (debug)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.validate:
        return _validate()
    if args.text is not None:
        out = depth_prior(args.text)
        print(
            f"scalar={out.scalar:.4f} prior={out.prior_level} decisiveness={out.decisiveness:.4f} "
            f"margin={out.margin:.4f} skip_recommended={out.skip_recommended}"
        )
        return 0
    _build_parser().print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
