# S2 RESUME STRESS TEST — kill it, then prove nothing was lost

Generated 2026-11-14 00:31:40 by `scripts/s2_resume_stress.py` (BUG-1451/1452/1453). Every row below is a MEASUREMENT, not a statement of intent: the stage ran as a subprocess and was killed with SIGKILL (no handler, no flush) at the stated moment, or was fed a deliberately broken checkpoint, and the checkpoint on disk was read afterwards.

## Fixture

- probe run id: `probe-resume-stress` (donor `canary`), 12 convergent clusters ≤20 segments: `cluster_1113`, `cluster_185`, `cluster_2206`, `cluster_2705`, `cluster_3125`, `cluster_3313`, `cluster_3346`, `cluster_3364`, `cluster_455`, `cluster_4664`, `cluster_5107`, `cluster_5108`
- generator: the configured S2 model through a real `pipeline/stage2_extract.py` subprocess at temp=0.0, with the D-3465 decode policy asserted at the first call
- wall: 182s over 8 trials
- final checkpoint: 9 records / 47347 bytes / 12 cluster ids marked processed / 0 gated

## Trials

| trial | expectation | observed | verdict |
|---|---|---|---|
| `kill-cycle-1` | SIGKILL beat | after a checkpoint beat (+1.5s); rc=-9 wall=59.2s records=3 checkpoint=16283B processed=5 gated=0 unmarked=0 | PASS |
| `kill-cycle-2` | SIGKILL beat | after a checkpoint beat (+1.5s); rc=-9 wall=73.3s records=7 checkpoint=37113B processed=10 gated=0 unmarked=0 | PASS |
| `kill-cycle-3 (resume to completion)` | run to completion | ran to completion; rc=0 wall=31.1s records=9 checkpoint=47347B processed=12 gated=0 unmarked=0 | PASS |
| `lost-sidecar` | .segids deleted → reconstructed from the records (BUG-1451 B) | rc=0 records=9 named=9 expected_remaining=3 | PASS |
| `stale-sidecar` | 2 clusters unmarked → recovered, NOT re-extracted (BUG-1451 C) | rc=0 unmarked=['cluster_5107', 'cluster_5108'] records=9→9 expected_remaining=0 | PASS |
| `torn-checkpoint` | half a line appended → exit 2, bytes unchanged (BUG-1451 D) | rc=2 torn_sha=4d5144f68848b863 sha_after=4d5144f68848b863 | PASS |
| `foreign-corpus` | records from another run id → exit 2, bytes unchanged (BUG-1451 D) | rc=2 sha_after=d4a62192016d88e3 | PASS |
| `shrink-guard` | undeclared shrink raises; declared shrink (force_shrink=True) does not | undeclared shrink raised=True | PASS |

## Invariants

I1 NOTHING IS LOST — every fb_id present before a kill survived the resume.
I2 NOTHING IS DUPLICATED — no fb_id appears twice after any kill position.
I3 NOTHING IS SILENT — a recovered cluster and a reconstructed sidecar are NAMED in the run's output.
I4 NOTHING IS OVERWRITTEN — an unreadable or foreign checkpoint is refused with exit 2 and its bytes are unchanged.
I5 THE WRITE GATE GATES — an undeclared shrink raises, and a declared one does not (BUG-1452).

## Verdict

**PASS** — all invariants held.
