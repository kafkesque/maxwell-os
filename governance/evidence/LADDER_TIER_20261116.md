# WHERE THE LADDER'S 1,219 s ACTUALLY GOES — the tier boundary MEASURED, not guessed (2026-11-16)

Reading of `temp/ladder_receipt.json` (measured 2026-11-15T23:11:35Z at HEAD `5d9d31f1`, `elapsed_seconds`
1,218.6, `line_count` 252, 21 faults). This file exists because T-447's premise was recorded as *"three rails are
580.6 s of the 1,298.6 s"*, which is TRUE and UNDERSTATES the concentration in a way that would have produced the
wrong tier boundary. No model calls, no rails run: this is arithmetic over a receipt that already existed.

## The distribution

| cut | rails moved out | seconds moved out | interactive tier left | speed-up |
|---|---|---|---|---|
| rails >= 20 s | 13 | 900.1 (74%) | 319.1 s | 3.8x |
| rails >= 5 s | 35 | 1,096.6 (90%) | 122.6 s | **9.9x** |
| rails < 5 s only | 217 | 1,096.6 | 122.6 s | 9.9x |

* **252 declaring lines, 1,219.2 s of measured line time** (the receipt's own `elapsed_seconds` is 1,218.6, so the
  per-line sum accounts for the whole act — there is no unmeasured overhead worth hunting).
* **187 of 252 rails are under 1 s** and together cost ~90 s. The tail is not where the time is.
* The top 5 lines alone are 694.5 s (57%): `check_tests` 332.1, `check_rail_mutations` 241.1,
  `check_boundary_rehearsal` 53.5, then two at 34.4 and 33.4.

## The boundary this implies (and why not the obvious one)

The obvious design is "move the three rails everybody knows are slow" — 580.6 s, leaving ~638 s. That is still too
slow to be taken every session, so the tier would be declared and then skipped, which is the failure mode T-447
exists to remove (a receipt nobody takes is a receipt that ages silently).

**The cut at 5 s is the one that makes the interactive tier genuinely affordable: 122.6 s, 9.9x faster, carrying 217
of 252 rails — i.e. 86% of the rail POPULATION for 10% of the time.** Cost is concentrated, so the tier split can buy
an order of magnitude without making 86% of the tree's assertions unread.

## What the declaration must carry, or the split is a mute

1. **Per-rail TIER and a declared FRESHNESS BUDGET** — a slow rail may be absent from the interactive tier only while
   its last receipt is younger than its budget. Without the age reader the split is exactly the mute the ladder's own
   comments warn about (a rail nothing runs).
2. **The receipt must move out of `temp/`** (T-445/T-447). `temp/ladder_receipt.json` is gitignored at `.gitignore:38`,
   so today the tree's honest state is one `rm` away from being unknowable, and its previous state was a scan that
   BEGAN and never recorded a finish.
3. **One justfile edit, not many.** MEASURED (BUG-1516): ANY change to a declaring line flips
   `run_ladder --receipt-check` from rc 1 to rc 2 on the `line_set_fingerprint` (current `a20e6d7b50512fe3`), so every
   pending ladder line must ride in the SAME edit — including `check_depth_enum_guard`, which has no ladder line at
   all today, and the `check_run_pointer` false red (it runs transitively through `pipeline/integrity_check.py`, and
   `check_rail_registry` does not model transitive invocation).
4. **The 21 recorded faults are why this is urgent rather than tidy.** The first whole-set reading found 22 red rails
   where 4 were known, and the receipt is now 12+ hours stale — the tree's honest state has been unknowable for most
   of a day precisely because the reading costs 20 minutes and nothing schedules it.

## Consequence for the sequence

T-447 is the ENABLER for T-448 (triage and pay the 18 red rails): paying 18 rails one reading at a time at 1,219 s
each is 6 hours of pure measurement. At 123 s per interactive reading the same work becomes affordable per session,
which is what "the honest verdict is cheap enough to take" means. Building the split before paying the reds is
therefore the correct order, and this file is the number the split should be built to.
