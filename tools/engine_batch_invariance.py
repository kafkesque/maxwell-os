#!/usr/bin/env python3
"""tools/engine_batch_invariance.py — is the EXTRACTION reproducible when the server batches? (D-3461's missing arm)

THE QUESTION, AND WHY IT IS ASKED BEFORE ANY OTHER A/B (RESEARCH_SWEEP_20261114 §8, "batch-invariance control
(batch 1 vs 8, byte-identical count) before any other A/B"). S2 runs at temperature 0.0, and temp=0.0 is NOT a
determinism guarantee: a server that batches concurrent requests can hand a kernel a different reduction order, and
`config`'s scheduler admits up to `scheduler.max_concurrent_requests` at once. If the SAME prompt yields a different
completion at batch width 1 than at batch width 8, then S2's output depends on how many clusters happened to be in
flight — which makes a 6.73 h run unreproducible and every later A/B uninterpretable, because the two arms differ by
scheduling as well as by the thing under test.

WHAT IT MEASURES, AND WHAT IT DELIBERATELY DOES NOT. It compares the RAW COMPLETION TEXT, byte for byte, for N
DISTINCT prompts executed (a) one at a time and (b) all at once. Raw text is used rather than "principles found"
because a parser can mask a difference (two different texts can parse to the same principle count) — and because a
parser would be a second instrument between the measurement and the thing measured (D-3273). N prompts are DISTINCT
so the server's prefix cache cannot equalise them; identical prompts would measure the cache, not the batching.

THE PASS CRITERION IS DECLARED HERE, BEFORE THE RUN, AND IT IS NOT BYTE-IDENTITY (CORRECTED 2026-11-24). The
byte-identical bar was WITHDRAWN by RESEARCH_SWEEP_20261114 §8.3, because `PHASE0_IDEMPOTENCY_REPORT.md` measured two
**width-1** runs of the same 521 clusters disagreeing at **jaccard 0.001**: byte-identity would reject a wider wave for
a property the serial run does not have either. The declared bar is therefore RELATIVE, and it is the one §8.3 states:

    admit the wider width iff its run-to-run DIVERGENCE RATE is NOT WORSE than the fixed-width baseline's.

So the instrument runs TWO arms and reports both: (A) width 1 twice — the BASELINE, which is a PRECONDITION and not a
pass; (B) width 1 vs width W — the TREATMENT. A treatment rate at or below the baseline's is admissible. A treatment
rate above it is the finding, and it is reported with the first differing character offset, because "differs" without a
site is an assertion.

WHAT THIS INSTRUMENT CANNOT DECIDE, stated because the first run did not state it (MEASURED 2026-11-24, honest
correction): it measures the CALL SHAPE IT SENDS, and the S2 prompt shape is S2's own (2,017-char bodies, ~463-token
completions, ontology-bearing JSON). A verdict from a short "list the principles" prompt is a verdict about THAT shape.
It may close a question about the engine; it may not close D-3459's control, which is scoped to S2. And §8.3 declares
the timing — "at the lane-1 boundary, on a SCRATCH run id" — so a run outside that window is evidence, not the control.

USAGE
  python3 tools/engine_batch_invariance.py                  # N=8, 256 max tokens, the configured generator model
  python3 tools/engine_batch_invariance.py --n 12 --max-tokens 384
  python3 tools/engine_batch_invariance.py --selftest       # known-answer controls: the comparator must speak
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import GEN_MODEL, S15_DIR  # noqa: E402

#: The extraction instruction is deliberately S2-SHAPED (find principles in a passage) without importing S2's own
#: prompt builder: this measures the ENGINE under S2-like load, and a prompt that changed with the stage would make
#: two runs of this instrument incomparable.
INSTRUCTION = (
    "Read the passage and list the distinct principles it states. Reply with a numbered list, one principle per "
    "line, no preamble.\n\nPASSAGE:\n"
)


def load_prompts(n: int, run_id: str) -> list[str]:
    """Return `n` DISTINCT prompts built from real passages, so the prefix cache cannot equalise them."""
    checkpoint = Path(S15_DIR) / run_id / "checkpoint.jsonl"
    segments = Path(S15_DIR).parent / "stage1_chunk" / run_id / "checkpoint.jsonl"
    source = segments if segments.exists() else checkpoint
    if not source.exists():
        raise SystemExit(f"no passages found: neither {segments} nor {checkpoint} exists "
                         f"(set MAXWELL_RUN_ID to a run that has one)")
    texts: list[str] = []
    seen: set[int] = set()
    with source.open(encoding="utf-8") as handle:
        for index, line in enumerate(handle):
            if not line.strip():
                continue
            if len(texts) >= n:
                break
            if index in seen:
                continue
            rec = json.loads(line)
            text = str(rec.get("text") or "").strip()
            if len(text) < 200:
                continue  # a stub passage exercises nothing an extraction prompt does
            texts.append(INSTRUCTION + text[:1200])
            seen.add(index)
    if len(texts) < n:
        raise SystemExit(f"only {len(texts)} usable passage(s) found in {source}, needed {n}")
    return texts


def run_pass(prompts: list[str], provider, workers: int, max_tokens: int) -> list[str]:
    """Generate every prompt with `workers` in flight, preserving the input order in the result."""

    def one(prompt: str) -> str:
        return str(provider.generate(prompt, max_tokens=max_tokens).text)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(one, prompts))


def compare(sequential: list[str], concurrent: list[str]) -> list[dict]:
    """Return one verdict per prompt: identical, or the FIRST offset at which they diverge.

    A whole-string `!=` says two completions differ; it does not say where. The offset is what lets a reader tell a
    trailing-newline artefact from a different principle — those are different findings with different remedies.

    THE PREFIX CASE IS HANDLED, AND SAYS SO (R5 draw 2026-11-24 raised it): when one completion is a prefix of the
    other, `zip(..., strict=False)` stops at the shorter length, `next()` finds no differing pair, and the offset falls
    back to `min(len(a), len(b))` — i.e. the point where the shorter string ENDED. That is the correct site: the
    divergence is not a substituted character, it is the longer completion continuing. `selftest` holds it as a
    known-answer control rather than leaving it to a reader to derive.
    """
    out: list[dict] = []
    for index, (a, b) in enumerate(zip(sequential, concurrent, strict=True)):
        if a == b:
            out.append({"index": index, "identical": True, "chars": len(a), "first_diff": None})
            continue
        offset = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), min(len(a), len(b)))
        out.append({"index": index, "identical": False, "chars": len(a),
                    "chars_concurrent": len(b), "first_diff": offset,
                    "seq_slice": a[offset:offset + 60], "con_slice": b[offset:offset + 60]})
    return out


class _EchoProvider:
    """A provider whose output is a pure function of its prompt — the known answer 'INVARIANT'."""

    def generate(self, prompt: str, max_tokens: int = 0):  # noqa: ARG002 - protocol shape
        class _R:
            text = f"echo:{len(prompt)}"

        return _R()


def divergence_rate(verdicts: list[dict]) -> float:
    """Share of compared prompts whose completions differ. The §8.3 statistic, per arm."""
    if not verdicts:
        raise ValueError("divergence_rate: no prompts compared — an empty arm is not a rate of zero")
    return sum(1 for v in verdicts if not v["identical"]) / len(verdicts)


def judge_arms(baseline: float, treatment: float) -> tuple[bool, str]:
    """§8.3's bar, as one expression: admit iff the treatment is NOT WORSE than the fixed-width baseline.

    NOT `<` — a wider wave that drifts no more often than the serial run is admissible, which is the whole point of
    withdrawing byte-identity. The margin is deliberately zero and not a tolerance: a tolerance would be a number
    nobody measured (C12/C20).
    """
    if treatment <= baseline:
        return True, (f"ADMISSIBLE: treatment drift {treatment:.3f} <= baseline drift {baseline:.3f} — the wider "
                      f"width adds no non-reproducibility the serial width does not already have")
    return False, (f"NOT ADMISSIBLE: treatment drift {treatment:.3f} > baseline drift {baseline:.3f} — the wider "
                   f"width IS worse than serial, so the difference would be attributable to scheduling")


def selftest() -> int:
    """Prove the RELATIVE bar speaks, in both directions, before trusting a verdict.

    A counter-style fake provider cannot model width-sensitivity — it drifts under any repeat, at any width — so the
    width-sensitive case is exercised on CONSTRUCTED verdicts through the same `compare`/`judge_arms` pair the real
    run uses. Two controls matter most: a treatment strictly worse than baseline must be REFUSED, and equal drift at
    both widths must NOT be blamed on batching (the byte-identity standard failed exactly this case, §8.3).
    """
    prompts = [f"prompt-{i}" for i in range(4)]
    controls: list[tuple[str, bool]] = []

    echo = _EchoProvider()
    base = compare(run_pass(prompts, echo, 1, 8), run_pass(prompts, echo, 1, 8))
    treat = compare(run_pass(prompts, echo, 1, 8), run_pass(prompts, echo, 4, 8))
    controls.append(("an invariant engine reads as invariant at both widths",
                     divergence_rate(base) == 0.0 and divergence_rate(treat) == 0.0))
    controls.append(("an invariant engine is ADMITTED", judge_arms(divergence_rate(base), divergence_rate(treat))[0]))

    serial = run_pass(prompts, _EchoProvider(), 1, 8)
    perturbed = list(serial)
    perturbed[1] = perturbed[1] + " (extra principle)"
    partial = compare(serial, perturbed)
    controls.append(("a single differing completion is DETECTED", divergence_rate(partial) == 0.25))
    controls.append(("the divergence offset is reported", partial[1]["first_diff"] is not None))
    controls.append(("a strictly worse treatment is REFUSED", not judge_arms(0.0, 1.0)[0]))
    controls.append(("a partially worse treatment is REFUSED", not judge_arms(0.25, 0.50)[0]))
    prefix = compare(["alpha beta"], ["alpha beta gamma"])
    controls.append(("a completion that is a PREFIX of the other diverges at the shorter string's end",
                     (not prefix[0]["identical"]) and prefix[0]["first_diff"] == len("alpha beta")))
    controls.append(("equal drift at both widths is NOT blamed on batching", judge_arms(0.75, 0.75)[0]))
    controls.append(("an unstable-but-no-worse treatment is ADMITTED", judge_arms(0.50, 0.25)[0]))

    for name, ok in controls:
        print(("  ok  " if ok else "  !!  ") + name)
    bad = [n for n, ok in controls if not ok]
    if bad:
        print(f"FAIL ({len(bad)} of {len(controls)} control(s) did not fire)")
        return 1
    print(f"ok selftest: {len(controls)}/{len(controls)} control(s) fire")
    return 0


def main(argv: list[str]) -> int:
    """Run both arms, or the controls; exit 1 only when the wider width is WORSE than the fixed-width baseline."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--n", type=int, default=8, help="distinct prompts (default 8; §8.3 declares 20)")
    parser.add_argument("--width", type=int, default=0,
                        help="treatment width (default 0 = all prompts at once); §8.3 declares 2")
    parser.add_argument("--max-tokens", type=int, default=256, help="completion ceiling per prompt (default 256)")
    parser.add_argument("--run-id", default="corpus-pass-20261112", help="run whose passages supply the prompts")
    parser.add_argument("--selftest", action="store_true", help="prove the comparator fires, using fake providers")
    args = parser.parse_args(argv[1:])

    if args.selftest:
        return selftest()

    from pipeline.providers.omlx_provider import (
        OMLXInferenceProvider,  # noqa: PLC0415 - only the real run needs it
    )

    prompts = load_prompts(args.n, args.run_id)
    width = args.width or len(prompts)
    provider = OMLXInferenceProvider(max_tokens_default=args.max_tokens)
    print(f"🔬 batch invariance (RELATIVE bar, RESEARCH_SWEEP §8.3): model={GEN_MODEL} "
          f"prompts={len(prompts)} max_tokens={args.max_tokens} treatment_width={width}")

    print("   arm A (BASELINE): width 1, twice — this is a PRECONDITION, not a pass")
    base_a = run_pass(prompts, provider, 1, args.max_tokens)
    base_b = run_pass(prompts, provider, 1, args.max_tokens)
    baseline = compare(base_a, base_b)

    print(f"   arm B (TREATMENT): width 1 vs width {width}")
    treat_b = run_pass(prompts, provider, width, args.max_tokens)
    treatment = compare(base_a, treat_b)

    rate_base = divergence_rate(baseline)
    rate_treat = divergence_rate(treatment)
    print(f"\n   baseline divergence rate  (width 1 vs 1): {rate_base:.3f}  "
          f"({sum(1 for v in baseline if v['identical'])}/{len(baseline)} identical)")
    print(f"   treatment divergence rate (width 1 vs {width}): {rate_treat:.3f}  "
          f"({sum(1 for v in treatment if v['identical'])}/{len(treatment)} identical)")

    for v in treatment:
        if not v["identical"]:
            print(f"   · prompt {v['index']} diverges at char {v['first_diff']} "
                  f"({v['chars']} vs {v['chars_concurrent']} chars)\n"
                  f"        width 1: {v['seq_slice']!r}\n        width {width}: {v['con_slice']!r}")

    admitted, why = judge_arms(rate_base, rate_treat)
    print(f"\n{'✅' if admitted else '❌'} {why}")
    if not admitted:
        print("   A treatment that drifts MORE than the serial baseline makes a run unreproducible for a reason "
              "attributable to scheduling. Record it before any quality claim; do not raise the width.")
    if rate_base > 0.0:
        print("   NOTE: the serial arm is itself unstable at this call shape, so this run can compare arms but "
              "cannot certify the engine as deterministic — and it is NOT the S2 control (S2's prompt shape).")
    return 0 if admitted else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
