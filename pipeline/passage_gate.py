"""pipeline/passage_gate.py — the PASSAGE-LEVEL source-quality gate (BUG-1487 / D-3502).

WHY THIS EXISTS. U+FFFD (the Unicode REPLACEMENT character) is the one signal that a source passage
has IRRECOVERABLY lost characters: it is emitted when a byte cannot be decoded and cannot be repaired
downstream. A *book-level* label leaks the damage — a SCRAMBLED book carrying 19,090 U+FFFD still
reads `severity=SCRAMBLED` (BUG-1487) — so the gate runs PER SEGMENT, before embed.

WHAT IT IS. A PURE function over segment text + a config-driven threshold. Pure means it is testable
without the engine and cannot silently drift. `--scan` proves the detector on a REAL S1 checkpoint
(how many segments each threshold would drop) BEFORE it is wired into S1 admission — a forensic audit
on real data, not a promise (the repo's rule: measure before you commit a serious implementation).

WHAT IT IS NOT. It does not repair a lost character (impossible), it does not re-extract (that is the
S0 job under Fork C'), and it does not touch the chunk text of admissible segments. It only decides
admissible / inadmissible, and names the reason, so a drop is never silent (C16).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "pipeline_config.yaml"

REPLACEMENT_CHAR = "\ufffd"


def load_admission_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    """Read ``config#stage1.passage_gate`` fail-closed (C12/C16): an absent or incomplete block is refused.

    A missing threshold must never fall back to a silent code default — that is the magic-constant
    defect C12/C20 exist to remove. The gate is the load-bearing detector, so its thresholds are read
    loudly or not at all.
    """
    import yaml

    cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    block = (cfg.get("stage1") or {}).get("passage_gate")
    if not isinstance(block, dict):
        raise SystemExit(f"FATAL: {path}#stage1.passage_gate is not declared — refusing (C12/C16)")
    try:
        return {
            "enabled": bool(block["enabled"]),
            "fffd_max_absolute": int(block["fffd_max_absolute"]),
            "fffd_max_per_1000": float(block["fffd_max_per_1000"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"FATAL: {path}#stage1.passage_gate incomplete ({exc!r}) — refusing (C12/C16)") from exc


def fffd_profile(text: str) -> tuple[int, float]:
    """Return ``(count of U+FFFD, count per 1000 characters)``. Pure; empty text -> ``(0, 0.0)``."""
    n = text.count(REPLACEMENT_CHAR)
    per_1000 = (1000.0 * n / len(text)) if text else 0.0
    return n, per_1000


def admission_verdict(text: str, *, fffd_max_absolute: int, fffd_max_per_1000: float) -> dict[str, Any]:
    """The ONE decision: may this passage be embedded, and if not, why (named, never a silent drop).

    Inadmissible when the U+FFFD count exceeds ``fffd_max_absolute``, OR when the density guard is
    active (``fffd_max_per_1000 > 0``) and the density exceeds it. A density of 0 means "the absolute
    knob is the only guard", so a single ``fffd_max_absolute: 0`` yields the strict zero-leak bar.
    Thresholds are passed in, never read from a module global, so a test can prove each boundary.
    """
    n, per_1000 = fffd_profile(text)
    reasons: list[str] = []
    if n > fffd_max_absolute:
        reasons.append("replacement_char_absolute")
    if fffd_max_per_1000 > 0 and per_1000 > fffd_max_per_1000:
        reasons.append("replacement_char_density")
    return {
        "admissible": not reasons,
        "reasons": reasons,
        "fffd_count": n,
        "fffd_per_1000": round(per_1000, 4),
        "chars": len(text),
    }


def _iter_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


def scan(checkpoint: Path, *, thresholds: list[tuple[int, float]]) -> int:
    """Forensic audit: on a real S1 checkpoint, report how many segments each threshold would drop.

    Prints a sweep so the config threshold is chosen from the measured distribution, never assumed
    (C12/C20), and shows samples so a human can confirm the detector drops the RIGHT passages.
    """
    texts = [str(r.get("text", "")) for r in _iter_jsonl(checkpoint)]
    total = len(texts)
    if total == 0:
        print(f"checkpoint: {checkpoint}\nsegments: 0 — nothing to scan")
        return 0
    with_fffd = sum(1 for t in texts if REPLACEMENT_CHAR in t)
    print(f"checkpoint: {checkpoint}")
    print(f"segments: {total}")
    print(f"segments with >=1 U+FFFD: {with_fffd} ({with_fffd / total * 100:.3f}%)")
    print()
    print(f"{'abs_max':>8} {'per_1000_max':>13} {'dropped':>9} {'share':>9}")
    for a, p in thresholds:
        dropped = sum(
            1
            for t in texts
            if not admission_verdict(t, fffd_max_absolute=a, fffd_max_per_1000=p)["admissible"]
        )
        print(f"{a:>8} {p:>13} {dropped:>9} {dropped / total * 100:>8.3f}%")
    strict_a, strict_p = thresholds[0]
    bad = [
        (i, v)
        for i, t in enumerate(texts)
        for v in [admission_verdict(t, fffd_max_absolute=strict_a, fffd_max_per_1000=strict_p)]
        if not v["admissible"]
    ]
    print(f"\nsample inadmissible at abs={strict_a}/per1000={strict_p} (first 5 of {len(bad)}):")
    for i, v in bad[:5]:
        snippet = texts[i][:80].replace("\n", " ")
        print(f"  seg{i}: fffd={v['fffd_count']} per1000={v['fffd_per_1000']} chars={v['chars']}  {snippet!r}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI: ``--scan <checkpoint.jsonl>`` (forensic audit) or ``--selftest`` (known-answer controls)."""
    ap = argparse.ArgumentParser(description="Passage-level source-quality gate (BUG-1487/D-3502).")
    ap.add_argument("--scan", type=Path, help="scan an S1 checkpoint.jsonl and report drop counts (forensic audit)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls only; no file read")
    args = ap.parse_args(argv)
    if args.selftest:
        clean = "clean prose with no corruption."
        one = "one \ufffd stray glyph."
        two = "two \ufffd\ufffd stray glyphs."
        assert admission_verdict(clean, fffd_max_absolute=0, fffd_max_per_1000=0.0)["admissible"]
        assert not admission_verdict(one, fffd_max_absolute=0, fffd_max_per_1000=0.0)["admissible"]
        assert admission_verdict(one, fffd_max_absolute=1, fffd_max_per_1000=0.0)["admissible"]
        assert not admission_verdict(two, fffd_max_absolute=1, fffd_max_per_1000=0.0)["admissible"]
        assert fffd_profile("abc") == (0, 0.0)
        assert fffd_profile("") == (0, 0.0)
        print("ok passage-gate selftest: 6/6 controls passed")
        return 0
    if args.scan:
        load_admission_config()  # fail-closed read proves the config resolves
        sweep = [(a, 0.0) for a in (0, 1, 2, 3)]
        return scan(args.scan, thresholds=sweep)
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
