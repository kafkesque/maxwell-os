# FT-2 — THE RE-TAKE POPULATION, MEASURED — and why the proposed mass archive is REFUSED

> **Written:** 2026-11-23 23:5x | **Commit at measurement:** `53ecb6bb` | **Register:** `governance/buglog.md`
> **Re-take every number here with one command** — §7 names them all. A number in this file that cannot be
> re-taken is the defect this file exists to talk about.

The proposal on the table ("FT-2: archive the 352 no-re-take bugs as ARCHIVED-MEMORY, converting 86 % of the
register from open work into declared history in one policy act") is **REFUSED on measurement**, not on taste.
The alternative is §5. Every claim below names the instrument that produced it.

---

## 1. The population, as it stands tonight (not as it was described)

    python3 scripts/bug_status.py --retake-gate
    ok retake gate: 0 new / 352 legacy open bug(s) carry no re-take command (ceilings 0 / 357, legacy shrink-only) of 411 open

So the *count* in the proposal is right: **352 of 411 open bugs** carry no runnable command in their own body.
What the count does **not** say — and what decides the policy — is *what those 352 are about*.

## 2. The three buckets (the measurement the proposal never took)

For each of the 352, the census's own `evidence` body was read (median body 1,901 chars; the census is
`scripts/bug_status.py#scan`, the ONE parser of that file, D-3212), and every artifact-shaped token in it
(`scripts/lib/artifact_tokens.tokens`) was tested for existence in the tree.

| bucket | rule | n | what it means |
|---|---|---|---|
| **A — the population expired by itself** | names ≥1 repo artifact and **none of them exist** | **8** | the surface the bug reports is gone from the tree; a retire is provable, not a judgement |
| **B — the surface is still live** | names ≥1 repo artifact and at least one **exists** | **296** | these are **real defects against real files**, today |
| **C — prose, no artifact named** | names no artifact-shaped token at all | **48** | of which **8 have an EMPTY body** (a heading with no paragraph) and 40 are prose only |
| | | **352** | |

Severity inside the 352: **12 CRITICAL · 99 HIGH · 190 MED · 51 LOW.**

The bucket-A ids are `BUG-288, 316, 366, 456, 789, 793, 1024, 1056`. The bucket-C empty-body ids are
`BUG-151, 160, 169, 224, 228, 237, 242, 267`. **Both lists are candidates, not verdicts**: existence of a token
is a parser-level fact, and a bug may name its surface in prose the tokenizer cannot see. That is why §5's first
move is a reader, not a writer.

**One near-miss control was run and came back clean**: 0 of the 352 carry an *indented* command line, so the
gate's "a line starts with a declared prefix" rule is not missing commands through indentation. The 352 is a
property of the register, not an artefact of the detector.

## 3. The rate — the arithmetic behind "why is this so slow"

| reading | value | source |
|---|---|---|
| legacy residue at seeding | 357 | `config/buglog_retake.yaml#retake.seeded_max_missing_legacy` (measured 2026-11-19) |
| legacy residue tonight | 352 | the re-take gate line in §1 |
| open population then → now | 365 → 411 | the same config note; the same gate line |
| **net** | residue **−5**, open **+46**, over 4 days | |

**≈1.25 residues paid per day. 352 ÷ 1.25 ≈ 282 days** to clear at the current rate — while the open list grew
by 46 in the same window. The birth gate is working (0 new bugs missing a re-take); the *legacy* debt is being
paid one act at a time, and every act costs a full session. D-3597 measured the same ratio from the other side:
5 of the last 10 closures closed by **refuting a stale number**, not by fixing code.

## 4. Why the mass archive is refused — four conflicts, each already decided

1. **It is the schema the owner explicitly rejected.** `D-3613` clause 2 (owner word 2026-11-21) records it
   verbatim: *"adopt the MECHANISM, reject the SCHEMA"*. The mechanism built for exactly this need is the
   `config/repair_waivers.yaml` **join** (`scripts/lib/repair_waivers.py`): a dated, scoped, owner-signed
   permission that never rewrites the register, because `governance/buglog.md` is 5.5 MB, append-only under D824,
   and bulk-rewriting it is *"the largest unrecoverable risk in the governance layer"*.
2. **It is the mute D-3547 closed, at register scale.** `open_n` is a ceiling axis (routing debt reads 85 open
   bugs against a shrink-only 57). An archive would take `open` 411 → 59 in one act **without fixing one defect**,
   and 296 of the 352 name a file that exists today. That is a declaration moving a row between addends — the
   precise move `outstanding = undecidable + owed` exists to make impossible.
3. **It would hide 12 CRITICAL defects.** Eleven of them are genuinely critical (`BUG-264, 465, 468, 475, 484,
   524, 559, 638, 642, 650, 677` — e.g. poisoned rows surviving every re-run; a truncated append-only
   `METRICS.jsonl`; 14 consumers of a retired alias map). A mass archive declares them "memory" on the same day
   it declares `BUG-288` memory, and no reader could tell the two apart afterwards.
4. **The token has no reader.** `config/gov_sync.yaml#state_tokens` = `[OPEN, CLOSED, FIXED, RESOLVED,
   SUPERSEDED, FILED, HELD]`; `bug_status.py`'s close/reopen/partial word sets contain no `ARCHIVED-MEMORY`, and
   nothing would consume it. `HELD` is the worked example of a token that existed and decided nothing across
   1,124 ids until BUG-1283 gave it a fold (and a rail that reads it). Inventing a second one is not a policy,
   it is a comment.

**The cost of NOT archiving** is stated honestly: the open list stays at 411 and a reader must be told that
352 of them cannot be re-taken. That is a reading, and §5 move 1 publishes it in the derived face rather than
hiding it behind a status word.

## 5. FT-2′ — the recommendation, in consequential order

Ordered by (cost, time, accuracy): each move is cheaper and more reversible than the one after it, and **no move
requires a register write until a measurement has made it decidable.**

### MOVE 1 — DECLARE THE THREE BUCKETS IN THE DERIVED FACE (no owner word; ~1 hour; no register write)
The census already computes `retake: yes|no` per open id and publishes it in `governance/bug_status.md`. Extend
that row with the bucket the bug's own body yields — `retake: no (artifact absent | artifact present | no
artifact named)` — using `lib/artifact_tokens` (already imported by this census, D-3212) and an existence test
injected exactly as `scripts/lib/decidability.absent_targets` does for tasks. Zero risk: it writes only the
derived file, which is regenerated. **Effect:** the 352 stops being one number and becomes three populations a
reader can act on, and the owner's next word becomes answerable ("retire the 8" is a decidable question;
"archive the 352" is not).

### MOVE 2 — RETIRE THE PROVABLY-EXPIRED, AS A STATUS EVENT, NOT A STATUS WORD (needs 1 owner word; ~1 act)
For bucket A (8 ids, after MOVE 1's reading confirms them) append **one status event each** —
`## BUG-<id> (<sev>, TOMBSTONED 2026-11-2x) — …` — carrying the one line that proves the absence
(`ls`/`test -e` of the artifacts the entry names). `TOMBSTONED` is already in `CLOSE_WORDS` (BUG-1031), so the
fold reads it with **no new token and no new reader**. Then drop `retake.max_missing_legacy` **357 → 349** — a
shrink, which is the only legal direction. `open` 411 → 403.

### MOVE 3 — RE-TAKE BY CLASS, WITH A RECEIPT — the only move that changes the ratio (needs 1 owner word + 1 instrument)
296 bugs name a surface that exists. Paying them one act each is the 282-day path of §3. The lever is that they
are **not 296 independent questions**: they are ~dozens of *classes* keyed by the artifact they name, and one
command re-takes a class (the store/lineage rows share `scripts/check_stage_lineage.py`; the drift rows share
`scripts/check_dependency_drift.py`). Declare a joinable mapping `artifact → command` **beside** the register (the
same shape as `repair_waivers`, never inside it), and let the census print
`retake: yes (class, receipt <date>)` **only when a receipt for that class exists and is younger than a declared
age** — older than the age reads RED, never "yes". The freshness budget is the borrowed market idea (an SLO
whose target is a *maximum age of measurement*, not a value): it converts the register from a document that
accumulates memory into one that decays unless re-measured, and it is the one control that stops §3's
`open +46 / residue −5` from recurring.

### MOVE 4 — REFUSED
Mass `ARCHIVED-MEMORY` archive of the 352 (§4).

### What the owner is being asked for, minimally
One word covers MOVE 2 and MOVE 3: *"retire what the tree proves absent, and re-take the rest by class with a
receipt — not by rewriting the register."* MOVE 1 needs no word and is the evidence for both.

## 6. What this file does NOT establish

- Not that bucket A is exactly 8: the token test is parser-level (a bug can name its surface in prose the
  tokenizer cannot see), which is why MOVE 2 comes **after** MOVE 1's reading.
- Not that bucket B's 296 all still reproduce: "names an existing artifact" is not "the defect is present".
  It says only that the surface the bug reports on **has not gone away**, which is enough to refuse an archive.
- Not that the re-take gate is a good gate: it detects a **command line**, never the command's **meaning**
  (declared at D-3273 and in `config/buglog_retake.yaml`); MOVE 3 adds receipts, and even then the claim is
  "a command ran on this class at this date", not "this bug is still true".
- Not a claim about the 59 open bugs that DO carry a re-take: they are outside this population by construction.

## 7. Re-take lines (every number above, one command each)

    python3 scripts/bug_status.py --retake-gate                       # 0 new / 352 legacy of 411 open
    python3 scripts/bug_status.py --selftest                          # the known-answer controls for the fold
    grep -n "max_missing_legacy" config/buglog_retake.yaml             # 357 seeded, shrink-only
    python3 - <<'PY'                                                   # the 8 / 296 / 48 split
    import sys; sys.path.insert(0,'scripts')
    import bug_status as B, pathlib
    from lib.artifact_tokens import tokens
    bugs=B.scan(B.BUGLOG.read_text(encoding='utf-8').splitlines()); cfg=B.retake_config()
    _,_,_,leg=B.retake_gate(bugs,cfg); R=pathlib.Path('.').resolve()
    def ok(t): return (R/t).exists() or any((R/b/t).exists() for b in ('scripts','pipeline','config','governance'))
    A=Bk=C=0
    for i in leg:
        tk=tokens(" ".join(str(bugs[i].get(k,'')) for k in ('title','evidence')))
        if not tk: C+=1
        elif any(ok(t) for t in tk): Bk+=1
        else: A+=1
    print("A",A,"B",Bk,"C",C)
    PY
    grep -n "state_tokens" config/gov_sync.yaml                        # the declared vocabulary (no ARCHIVED-MEMORY)

---

## 8. AMENDMENT (same day, 2026-11-23 late) — MOVE 1 LANDED, and two readings taken while the S0 pass ran

### 8.1 MOVE 1 is now an instrument, not a proposal — commit `011d87ad`

    python3 scripts/bug_status.py --retake-buckets
    re-take buckets over 352 legacy open id(s) with no runnable re-take command (boundary BUG-1620):
      artifact present   296  the surface the entry reports on EXISTS in the tree today - real work, not memory
      artifact absent      8  EVERY artifact the entry names is GONE: the population expired by itself (D-3547)
      no artifact named   48  prose only, of which 8 carry an EMPTY body: a re-take needs a subject first
      candidates for a TOMBSTONED event (verify each before writing): BUG-288, BUG-316, BUG-366, BUG-456,
      BUG-789, BUG-793, BUG-1024, BUG-1056

It is **PRINT-ONLY** and that is a design decision, not an omission: a committed derived face that read the
tree would go red the moment any file moved, which is precisely the cascade this act must not create. The
artifact roots are **discovered** at call time (repo root + its top-level directories), never declared — a
declared root list would be a second home for the layout (D-2642) that nothing re-takes. 4 paired controls,
72 in the census total. R5 `gpt-oss-20b-MXFP4-Q8` APPROVE @`3423656fcb32e925`.

### 8.2 A re-take of BUG-899 (latent, keyed-by-basename resume), and it is still clear — the append is OWED

`pipeline/stage0_convert.py#load_existing_checkpoint` builds the resume set **keyed by `source_file`** (a bare
basename), so a book whose NAME was converted elsewhere is skipped without its own artefact being asked. Re-taken
against tonight's adopted checkpoint and the live tree:

| reading | value | how |
|---|---|---|
| checkpoint rows / distinct `source_file` keys / duplicate keys | 1,532 / 1,532 / **0** | `python3 -c` over `checkpoint.jsonl` |
| files on disk in `books/` / distinct names / names shared by ≥2 files | 2,048 / 2,048 / **0** | `pathlib.rglob` over the books tree |
| names that collide with a checkpoint key | **0** | the join |

BUG-899's own 2026-10-17 reading was *"0 of the 439 live rows collide with the 130 basenames"* — the same
direction, a **3.5× larger** population, still clear. It stays OPEN as a latent defect for the reason its own
block gives (the failure would be silent and misattributed, and the obvious fix — dropping `existing` — would
wipe the checkpoint). **Owed:** append this as the re-take line on BUG-899, which also shrinks the legacy
residue 352 → 351 by the only legal direction.

### 8.3 The S0 pass runs, and the ingest door reads bigger than the work it defers

`MAXWELL_RUN_ID=corpus-pass-20261124 python3 pipeline/stage0_convert.py` (no `--run-id` flag exists; the run id
is the process global) found **1,557 books**, of which **612 were candidates** and **586 were DEFERRED** by the
ingest door (`pipeline/ingest_gate.py`, receipt `temp/ingest_deferrals/corpus-pass-20261124.json`,
`point: pre_s0`, `action: defer_new`, every reason `same_sanitized_stem`). The deferral receipt is TRUE and its
**reading is misleading**: all **586 of 586** deferred sources are already rows of the adopted checkpoint, and all
586 matched `.md` files are that checkpoint's own artefacts — measured, 0 exceptions. So the door held back
nothing that was not already converted.

The one-line improvement (not a defect, not minted): the receipt should carry `already_converted: 586` beside
`deferred_count: 586`, because a reader cannot otherwise tell a deferral that costs work from one that costs
nothing — the same "a number without its meaning" tax D-3597 names.

---

## 9. AMENDMENT 2 (2026-11-24) — OWNER WORD: FT-2 IS POLICY (D-3634), the retire population is **0**, and the door's 614 deferrals are 600 + 14 of its own artefacts

**The owner approved FT-2 on 2026-11-24.** It is minted as `D-3634` (ACTIVE) — the durable home, because an evidence
file is not where a decision lives (D-3321). §8.1's printed reading is SUPERSEDED by the corrected one below.

### 9.1 The first bucket reading was wrong at 5 of 8, and a reader caught it before anything was written

    python3 scripts/bug_status.py --retake-buckets
      artifact present          296   the surface the entry reports on EXISTS in the tree today
      artifact absent             3   every named artifact is gone AND no out-of-tree path is named — a REVIEW list
      named outside the tree      7   ~/, /Applications/, /tmp/: real paths this tree CANNOT read
      no artifact named          46   prose only, 8 with an EMPTY body

The first cut (commit `011d87ad`) called 8 ids ABSENT and printed them as *"candidates for a TOMBSTONED event"*.
Five name out-of-tree subjects — `~/.../oMLX/config.json` (**BUG-789**, a plaintext Hugging Face token),
`/Applications/...` (**BUG-1024**, OWNER-OWED), `~/.omlx/model_settings.json` (BUG-793), `~/` (BUG-316),
`/tmp/x.sh` (BUG-1056). **"I cannot see it" is not "it expired."** Fixed in `3ad9ba2c` (four-way bucket, two paired
controls, the print now says REVIEW list).

**Retire population: ZERO.** The 3 remaining ABSENT ids name only generic tokens (`book.md`, `labels.md`,
`checkpoint.jsonl`) whose entries are about a store column, a delivery process and backup slots — none has expired.
**Codified rule:** an absence proves a retire only when the entry's *subject* is itself an artifact.

### 9.2 The door's 614 deferrals: 600 are already-converted rows, 14 are the run's OWN artefacts re-offered

    python3 - <<'PY'   # join the deferral receipt to the checkpoint
    ...                # (the join used: path in {source_path} OR matched .md in {output_path})
    PY
    candidates 626 | deferred 614 | explained by a checkpoint row 600 | NOT explained 14

The 14 are `.md` artefacts the S0 pass itself wrote, offered back as candidate books and deferred because a `.pdf`
with the same sanitized stem exists (`Awakening to divine wisdom….md` ↔ its `.pdf`, and 13 more). Nothing is
blocked; the `.md` exists and its `.pdf` is a checkpoint row. **The receipt improvement is now measurable, not
speculative:** `ingest_deferrals` should carry `already_converted` and `is_own_artefact` beside `deferred_count`,
because a reader cannot tell a deferral that costs work from one that costs nothing — and this population grows by
one per converted PDF on every run.

### 9.3 What the pass actually produced (run id `corpus-pass-20261124`)

| reading | value |
|---|---|
| S0 checkpoint | **1,532 → 2,138 rows** (2,136 `.md` present on disk; 2 are rows whose SOURCE was deleted) |
| run 1 | Converted 605 · Skipped 951 · Deferred 586 · Failed 1 |
| run 2 (after BUG-1724) | Converted 0 · Skipped 1,542 · **Deferred 614 on its own line** · Failed 1 |
| the one real failure | `MIT Encyclopedia…pdf`, 11.5 MiB, killed by the declared flat `docling_fast_ceiling_s: 300` |

### 9.4 FT-1 sized, and why it should NOT be the next act

S1 would read **875.0 MB of markdown (≈219 M tokens) over 2,138 works**; the last full pass measured **22.5 h**
embedding (S1.5) and **4,432 clusters at 18.4 s/record ≈ 22.6 h** (S2). **FT-1 ≈ 45–55 h of engine wall clock**, and
BUG-1181 forbids any second model while it runs. It buys fresher corpus + a first-ever S6 input declaration; it does
**not** change what is served (D-3615 canonical_run stays `rechunk-v4-20260929` under its dated lag). Running it
before the S0/S1 identity and cluster defects land (**BUG-1700** conversions with no prose, **BUG-1701** the WORK
boundary unfounded, **BUG-1464** `max_cluster_size` unenforced over 284 breaches carrying 51.1 % of convergent
segments) would spend the 45–55 h producing chunks and clusters that must then be discarded. **Fix the identity and
cluster layer first; run FT-1 once.**
