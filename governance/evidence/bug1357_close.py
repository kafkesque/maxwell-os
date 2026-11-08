"""bug1357_close.py - append the BUG-1357 block to governance/buglog.md THROUGH write_guard.

Suffix-only (append_lines): the buglog is append-only and its ledger lock spans read/compose/replace/re-read,
so a record added here carries attribution (BUG-796's rail reads that journal).
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import append_lines

BUGLOG = Path("governance/buglog.md")

BLOCK = """
## BUG-1357 (MED, FIXED 2026-11-08) — THE FAN-OUT CAP DECLARED A SCHEDULING MODE NOBODY MEASURED, AND THE ONE FIGURE IT CITED WAS THE WRONG QUANTITY
**SYMPTOM.** `config/engine.yaml#fanout.max_parallel: 3` governs every local fan-out in this repository (D-3005)
and nothing had ever measured whether three concurrent requests are served in ONE decode pass or in THREE. The
block carried a prior — a serial queue — supported by a single figure: a 3-wide local wave took 3.88x the WALL
CLOCK of one request. That figure is an observation about LATENCY. The quantity a cap needs is AGGREGATE
THROUGHPUT, and the two are not the same question: under continuous batching a wide wave also takes longer than one
request and still serves two to three times as many tokens in the same minute.

**WHY IT MATTERED.** The two worlds license opposite caps. Under a queue, widening a wave buys nothing but latency
and prefill pressure, so a cap is doing all the work and a "fast-track" on fan-out width is impossible. Under
batching, width is the ONLY aggregate lever the engine has, and a cap of 3 leaves measured capacity unspent. A
number that decides a cap cannot rest on a prior, and this repository had no instrument that could contradict it
(BUG-492).

**FIX.** `config/engine.yaml#engine.batching` now DECLARES `mode`, the implemented `modes` list, `cap_home` (a
pointer at `fanout.max_parallel`, so 3 has one home) and `cap_basis`, which names the reason the cap has its value
so a measurement can contradict it. `scripts/check_engine_batching.py` measures `serial wall / concurrent wall` for
identical work at the declared width, requires composite tokens on both legs to agree within a declared tolerance,
discards a warm-up call, requires every round to land on the SAME SIDE of a declared band, and takes the MODE from
the WIDEST measured width while judging the CAP's reason separately. It reds on disagreement in either direction,
answers CANNOT DECIDE (exit 2) inside the band, and stamps every receipt with the engine build and an age limit so
a reading cannot outlive the build it describes. Wired as `just engine-batching` — deliberately NOT in the health
recipe, which is fail-fast and fast.

**THE READING (MEASURED 2026-11-08, four runs, engine build 0.7.3 / 3574).** Fixture Qwen3-4B-Instruct-2507-4bit,
192 tokens per request, temperature 0.0, warm-up discarded:
- width 3: serial 11.7-12.1 s vs concurrent 9.1-9.7 s → **1.23-1.30x** aggregate (six independent rounds)
- width 6: serial 23.8-25.1 s vs concurrent 10.6-11.0 s → **2.17-2.27x** aggregate (576 → 1152 tokens, drift 0%)
A serial queue returns about 1.00x at EVERY width, so 2.24x is decisive: **the engine BATCHES.** The declared mode
was `serial` and it was wrong; it is now `continuous`.

**THE INSTRUMENT WAS ALSO WRONG ON ITS FIRST RUN, AND THAT IS PART OF THE RECORD.** Two rounds read 1.56x and
1.23x; their MEDIAN (1.40x) was reported as a clean `continuous` while one of the two readings sat inside the
undecided band — a verdict assembled out of a direction the instrument never observed — and the 1.56x was the model
still warming after load. Two mechanisms were added because of it: one discarded warm-up call, and the rule that
every round must share a side of the band or the answer is CANNOT DECIDE. The reading has been stable to ±0.03
since. An instrument that cannot be caught being wrong is not an instrument.

**THE CONTROL, SEEN TO FAIL.** `mode` was mutated to `serial` in config and the live control exited 1:
"declared 'serial' but measured 'continuous' at 2.24x — the declaration has gone STALE (D-3034: a reason may not
outlive the defect it was written for)". Config restored byte-identically (`cmp` clean), selftest PASS again.

**WHAT THIS DOES NOT DO.** It does NOT raise `fanout.max_parallel`. The cap's declared reason is `cap_basis: memory`
and that reason is correct: a fan-out child is a whole agent CONVERSATION, so a wider wave multiplies prefill — the
compute-bound half — and the adaptive prefill throttle that evicts residents (BUG-803, BUG-950). The 2.20x belongs
to a BOUNDED-CALL pool (a recipe with `mode: oneshot`) behind the memory gate T-143 exists to build, and it stays
recorded as an UNEXPLOITED LEVER rather than being spent on the wrong resource.

**WITNESS.** `scripts/check_engine_batching.py` (selftest + live) · `config/engine.yaml#engine.batching` ·
`governance/engine_batching.jsonl` (the ledger) · `justfile` recipe `engine-batching` · **D-3395** · T-143's
evidence.
"""

lines = BLOCK.lstrip("\n").rstrip("\n").split("\n") + [""]
rep = append_lines(BUGLOG, lines, writer="governance/evidence/bug1357_close.py", backup=True)
print(rep)
