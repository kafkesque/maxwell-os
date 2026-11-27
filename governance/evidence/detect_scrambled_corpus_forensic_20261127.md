# detect_scrambled.py — corpus-scale forensic audit (2026-11-27)

## What this is
A read-only, no-write probe of `pipeline/detect_scrambled.py` over the LIVE S1
checkpoint, run BEFORE wiring the detector into the S1 admission path (the
measure-before-commit rule: a serious implementation is measured on real data
first, and this measurement REJECTS the wiring).

Checkpoint measured: `stage1_chunk/corpus-pass-20261124/checkpoint.jsonl`
Receipt threshold under test: `0.01` (governance/evidence/detect_scrambled_calibration_20261127.json#best.threshold)

## Headline result
At the published threshold `0.01`, the detector would HOLD **45,420 of 451,393
scored passages — 10.06% of the corpus**. A fail-closed gate that drops one
passage in ten is not a gate, it is a mass deletion. The 24-row calibration
subset that produced the receipt was not representative, so all three component
signals are confounded at corpus scale and the confound was invisible in the
subset.

## Signal decomposition (why the 45,420 holds are wrong)
`fragment_severance = max(soft_hyphen_share, mid_clause_share, page_glue_share)`.

| component | holds at ≥0.01 | share of holds | root-cause confound |
|---|---|---|---|
| `mid_clause_share` | 35,260 | 77.6% | legitimate **chunk-boundary severance** — stage1_chunk splits mid-sentence, so every chunk's first/last fragment starts lowercase and ends without terminal punctuation |
| `soft_hyphen_share` | 6,839 | 15.1% | **justified-text hyphenation leakage** — U+00AD at the original printed line-break ("knowl·edge", "psy·chologist"), one coherent stream, NOT interleave |
| `page_glue_share` | 4,670 | 10.3% | **index page references** — "660f", "647f" (page + figure marker), not column glue |

Each component fires on a *different* legitimate artifact. The three are not
proxies for the same defect; they are three detectors bolted together by a
`max`, and each one is individually confounded.

## Root cause of the calibration miss
The 24-row subset was 12 hand-picked Jung passages + 12 clean Range passages.
It contained:
- no index page (so `page_glue` scored 0 on every clean row),
- no front-matter hyphenation (so `soft_hyphen` scored 0 on every clean row),
- no chunk-boundary-severed passage (so `mid_clause` scored 0 on every clean row).

Every clean row scored `0.000` on all three axes, and every Jung row scored
`≥0.013` on `soft_hyphen` alone — so the subset proved "soft hyphen present vs
absent", not "interleave vs clean". At corpus scale the same `soft_hyphen`
signal fires on Nordic Ideology (910 holds), Strategic Analytics (446),
Encyclopedia of Electronic Components (435) — none of which is the two-column
interleave the detector was built to catch.

## What the actual corruption is (re-inspection of the Jung source)
The genuine scrambled passages (subset `scram_0..11`) ARE two-column interleave:
two text streams woven line-by-line, words split across the weave
("indiv idual", "tenden·cies", "natur·ally"). But the SAME book's front matter
shows the OTHER artifact — single-column justified hyphenation ("knowl·edge of
the human mind") — which is coherent, correctly-ordered, and REPAIRABLE by
stripping U+00AD and de-joining.

So `soft_hyphen_share` is **necessary but not sufficient** for interleave: it
cannot tell a woven column split from a printed line-break hyphen. And the
signal that *would* discriminate (interior mid-clause severance / topic-jump)
adds **zero** incremental recall when the boundary fragments are excluded
(`max(soft_hyphen, page_glue, mid_clause_interior)` held the identical 11,420
as `max(soft_hyphen, page_glue)` alone) — it is pure noise in this corpus.

## Conclusion
The detector in its current form **must NOT be wired into S1 admission**. Its
signal set conflates two-column interleave with three unrelated artifact
classes. Wiring it would either over-hold (10% at threshold 0.01) or, with the
confounded `mid_clause` removed, still hold hyphenation leakage and index
references that are not interleave.

The T-412 gate **remains open**, and the detector needs re-scoping against a
REPRESENTATIVE corpus sample before any wiring is attempted.

## Decision required (owner / senior architect)
The repair-vs-hold classification is the fork, and it is circular in the
current signal:

- **Repair-first** (strip U+00AD + de-join in the S0/S1 repair step) would
  DESTROY the soft-hyphen signal that the interleave detector depends on, so
  the interleave detection must then be re-scoped to a non-hyphen signal
  (coherence/topic-jump) — the exact signal that stopword-adjacency (rejected)
  and mid-clause (confounded) both failed to supply.
- **Hold-first** (treat U+00AD presence as a hold) accepts that hyphenation
  leakage and index references are over-held, and relies on scoped re-extraction
  to re-admit them — wasteful but safe.
- **Discriminate** (build a coherence-based interleave detector) is the correct
  long-term answer but is a neural, non-deterministic signal. It would introduce
  a resident model into the currently model-free, deterministic S1 admission
  path and collide with the BUG-1181 residency/scheduler class (AGENT_RULES §5:
  an unload of ANY resident model stops the scheduler every resident shares) —
  not a blanket "no neural model" rule, but a real residency cost that must be
  accepted explicitly before any such detector is wired.

Recommendation: **do not ship the current detector; re-scope T-412 around a
coherence/topic-jump discriminator with a representative calibration panel, and
route the U+00AD leakage to the S0/S1 repair step (D-3478 "DIRTY is a repair
class") where it belongs.**

## Repro
```
python3 - <<'PY'
import json, sys; sys.path.insert(0,'.')
from pipeline.detect_scrambled import load_config, fragment_severance
from pipeline.pipeline_paths import STAGE1_CHECKPOINT
cfg = load_config('config/scrambled_detector.yaml'); t = 0.01
held = scored = 0
for line in open(STAGE1_CHECKPOINT, encoding='utf-8'):
    line = line.strip()
    if not line: continue
    seg = json.loads(line); r = fragment_severance(seg.get('text',''), cfg)
    if r is None: continue
    scored += 1; held += r >= t
print(f'{held}/{scored} held ({held/scored:.2%})')
PY
```
