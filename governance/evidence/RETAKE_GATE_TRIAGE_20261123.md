# THE RE-TAKE GATE'S 10 IDS ARE *PARTIAL* BUGS, NOT A BOOKKEEPING GAP

**Measured 2026-11-23 21:2x, while attempting what looked like a ten-line repair.** `scripts/bug_status.py
--retake-gate` fails with `10 NEW open bug(s) above BUG-1620 carry no re-take command (ceiling 0)`. The gate's own
message says "add the one line that re-measures the headline number". That instruction, applied literally, was about
to write **ten commands for ten headlines that have already been superseded inside their own entries.**

## The state map the register actually holds (newest entry per id)

| id | newest entry says | headline intact? |
|---|---|---|
| BUG-1694 | `(MED)` — one entry only | **yes** — S0.5 still writes the cache once, at the end |
| BUG-1703 | `(HIGH, PARTIAL 2026-11-23c)` — limbs (a) and (b) LANDED | **no** — the remaining limb is (c), the declared `residency_policy` |
| BUG-1704 | `(HIGH, PARTIAL 2026-11-23)` — limbs (a) and (b) fixed | **no** — the remainder is the live-bounded claim |
| BUG-1705 | `(HIGH, MITIGATED 2026-11-23b)` — 0.8.1 tested and retained | **no** — mitigation landed; the opt-out is the residue |
| BUG-1707 | `(MED)` — one entry only | **yes** — verified below, still live |
| BUG-1708 | `(HIGH, PARTIAL 2026-11-23b)` — "`adopted 0.8.1/b3845 == live`, the rail now passes" | **no** — the currency conjunct is wired |
| BUG-1709 | `(LOW)` — one entry only | **yes** |
| BUG-1710 | `(HIGH, PARTIAL 2026-11-23c)` — limbs (1) and (2) landed | **no** — the paired-draw rule is the residue |
| BUG-1711 | `(MED, OPEN 2026-11-23)` — one entry only | **yes** — re-measured below: no declared population |
| BUG-1712 | `(HIGH, PARTIAL 2026-11-23b)` — limb (b) landed | **no** — the cause claim is the residue |

**Five of the ten are PARTIAL**: their original headline is no longer the open question, so a re-take of the headline
would measure a closed limb and read green for the wrong reason. This is the same class as BUG-1618's "six stale
censuses": the register accumulates amendments per id and the gate reads the id, not the newest state.

## What was actually re-taken and verified in this act (no register edit)

```
BUG-1707  -> every measured string still returned VERBATIM by front_matter_facts:
             ('97803930699521','97803930699521'), ('06881565681','06881565681'), ('13978152937600502','13978152937600502')
BUG-1711  -> declared shard population: False | bench keys carry ceilings + a suite name, no membership
BUG-1703  -> residency present in engine_ab_receipts.jsonl: 0 of 35 rows. The newest row (measured 2026-11-23T12:42,
             engine 0.8.3) carries conditions = {single_flight, concurrency, cached_tokens} only.
BUG-1708  -> declared adopted: 0.8.1 / 3845; hardware_calibrate --json opens by dropping 174 receipts as invalidated
             under [35x 0.7.3, 19x 0.7.3.dev2, 43x 0.7.3rc1, 41x 0.8.0rc1, 15x 0.8.2, 21x 0.8.3] "not the current 0.8.1".
```

**BUG-1703 is the one to read twice — and the first reading here was WRONG, on the record.** The paragraph this
replaces said "no row on disk carries a residency field", which is true of `governance/engine_ab_receipts.jsonl`
(35 rows, 0 residency) and **irrelevant**: limb (a) stamps `governance/calibration_receipts.jsonl`, where the census is
**198 rows, 2 carrying `residency`, `residency_policy` = `{None: 196, 'as_is': 1, 'clean_pool': 1}`**. Reading the wrong
store produced a confident refutation of a claim that had landed — the same stale-census class as BUG-1618, made by
this doc an hour ago and corrected here rather than left standing. The OPEN limb is therefore not the stamp but the
**filter**: `receipts()` does not exclude a non-`clean_pool` row, so a median can still pool 196 rows of unknown
conditions with 2 known ones.

## Why nothing was written this act

The append script refused before touching the file (`FAIL-CLOSED: BUG-1703 appears 4 time(s) … refusing to guess`) —
which is the only reason this entry exists instead of ten wrong commands. **The next act is a per-limb triage, not an
append:** for each of the ten, read the newest entry, name the REMAINING limb, and write the re-take for that limb — or
close the id if no limb remains. Five are mechanical (1694, 1707, 1709, 1711 and the writer-census for 1703-a); five
need their newest entry read first (1703-c, 1704, 1705, 1708, 1710, 1712).

**A finding about the instrument itself, filed rather than fixed:** the gate's advice ("add the one line that
re-measures the headline number") is unsafe for any id whose newer entry supersedes its headline, and the register
holds 1,562 ids of exactly that shape. The gate should read the NEWEST entry per id. That is a change to
`scripts/bug_status.py` and it is not made here.

---

## RESOLVED 2026-11-23 21:45 — the triage ran as two delegated read-only passes, and the gate is green

Ten re-take blocks were appended, each to the **newest** entry for its id (`temp/append_retake_10_v2.py`; the first
version was refused by its own guard before touching the file, which is why this section exists). Every command was
RUN by a delegate and re-run here before it was written down.

`ok retake gate: 0 new / 352 legacy open bug(s) carry no re-take command (ceilings 0 / 357, legacy shrink-only) of 411
open`, rc 0. Divergence rail rc 0, register 1,562 ids / 411 open / 1,149 closed / 2 held / 0 divergent.

**What the ten actually are, after the triage — and three are not what the id suggests:**

| id | verdict after triage |
|---|---|
| 1694 | LIVE — one write site (`:433`), no periodic flush |
| 1703 | LIVE — the *filter*, not the stamp (see above) |
| 1704 | **LATENT** — inside the 43.5 GiB target only because `roles.review` is `None`; seating any reviewer re-opens it |
| 1705 | **VENDOR-OWNED** — bisect terminated at 0.8.1 by rule, all six builds keep rows, no operator act closes it |
| 1707 | LIVE — all three malformed ISBNs returned verbatim |
| 1708 | LIVE — the residual is the **drift baseline**: `DRIFT omlx: recorded '0.8.0rc1' -> live '0.8.1'`, and the rail's own message says re-record *after* re-cutting dependents |
| 1709 | LIVE — the face still prescribes the SPEED instrument for a gate failure |
| 1710 | LIVE — limb (3) is declaration-only: `pool/draw keys: ['tier_pooling']` |
| 1711 | LIVE — four shards by `glob`, declared key list `[]` |
| 1712 | LIVE — and the journal already answers its cheap half: **4 of 5 repeated COLD digests flip**, two from an abstention to a verdict |

The 1712 reading is the one to carry forward: the draw-noise class (BUG-1710) reaches **abstentions**, not just
verdicts, on 30 cold draws already in `governance/r5_reviews.jsonl` — no new call required.

### A number this doc got wrong for one hour, and the number that replaces it

The gate prints `ceilings 0 / 357`, and 357 is the **declared ceiling** for legacy ids — it was read here as a
*measurement* and reported as "357 → 352, the shrink-only direction". There was no 357-to-352 movement: the legacy
READING is **352**, and it was never 357 at any point today. The real finding is bigger and worse than the one that
was mis-stated: **352 of the 411 open bugs carry no way to re-take them.** By the register's own words (D-3597) that
makes 86% of the open register *memory rather than findings*, which is the most honest single explanation of the pace
available anywhere in this tree. It is a policy question (close them as archived memory, or declare them out of scope),
not a rail question, and it is not decided here.

Attribution was also checked rather than assumed, because a re-take line that satisfies the WRONG bug would be a
silent false green: `scan()` was driven over the register directly and the ten blocks are held by exactly the ten
intended ids, `unexpected: []`, `targets missing: []`. The gate also already implements "the last header wins" for
status, so **F5 as originally framed is not needed** — the mechanism is correct. What misleads is the RESPONSE TEXT
("add the one line that re-measures the headline number"), which is unsafe advice for the six PARTIAL ids. The repair
is a string, not a rule.
