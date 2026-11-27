# corpus_alignment_additive_pass.spec.md — DRAFT design spec (R5: model-drafted, runner unbuilt)

**Status:** DRAFT — a SPEC PLAN, NOT yet paired with a `tests/test_corpus_alignment_additive_pass_spec.py`
contract. Per `specs/README.md` rule 1, the contract is minted in the SAME change that wires the
first detector. Until then this file is a DESIGN, not a rail.

**Authority:** owner ask "do we need to redownload those 445 source or what exactly is required that
all current newest corpus with all source files are aligned in each S0–S1/S1.5/S2 checkpoints?"
(2026-11-27). Answered in `governance/evidence/NOOBPROOF_ANSWERS_20261127.md` §1 and
`governance/evidence/CORPUS_ALIGNMENT_AND_IV_GOVERNANCE_20261127.md`.

**Grounded in:** `config/corpus_landing.yaml` (serving.run `rechunk-v4-20260929` = 7,649 rows / 929
source_books; declared `corpus-pass-20261112` has ZERO rows; corpus_state.open because 1,096 bytes
unconverted + 555 never chunked), `config/task_register.yaml` T-375 (1,096 distinct bytes), T-380
(555 works never chunked), T-413 (grow by addition, never re-chunk), `scripts/measure_corpus_identity.py`.

---

## 1. THE PROBLEM (verified — noobproof)

The owner asked whether the 445 source files need re-downloading. **They do NOT.** The 445 are source
files that already have a `.md` artifact next to them (the pre-door era's content trace). What is
actually missing is different and bigger:

- **1,096 distinct library BYTES are converted by nothing** on this host (T-375, measured by content
  hash, not names).
- **555 of 1,490 corpus works were never chunked** (T-380).
- Only **5 books** need a real re-download (T-399's DOWNLOAD bucket).

The misalignment the owner sensed is real but is a **run-id misalignment**, not a file misalignment:
the serving face (`rechunk-v4-20260929`) is 929 works, while the declared corpus pass
(`corpus-pass-20261112`) is 1,486 works but has ZERO rows. So "full corpus at S1.5" is **not** all
1,400+ sources today — it is 929 served.

## 2. THE DECISION

Fix by **addition, never re-chunk**: land the missing works as a **separate run id, S0–S6, merged at
S6 behind the dedup gate** (T-413). The baseline (`rechunk-v4`) stays intact for the whole duration.

- T-375: convert the 1,096 distinct byte-sets, one conversion per byte-set (bytes beat name, D-3407).
- T-380: run a corpus pass over the 555 already-admitted-but-never-chunked works under its own run id.
- T-413: the ~557 new books enter as a delta, merged at S6, never re-keying a baseline segment.

## 3. INVARIANTS (falsifiable)

### INV-C1 — the 445 are NOT re-downloaded
The 445 beside-artefact source files are already converted and are NOT re-downloaded or re-converted.
*Failure prevented:* re-downloading 445 files that already have content (wasted cost + duplicate work).

### INV-C2 — worklist is keyed by DIGEST, not by name
The corpus pass is planned in DIGESTS (`source_sha256`), one conversion per byte-set, so a second
spelling of the same bytes joins the SAME artifact. *Failure prevented:* converting 25 books twice
because they are held under two names (T-375 measured 25 digests over 50 files).

### INV-C3 — grow by ADDITION, never re-chunk
New books enter as a NEW run id; no write to the baseline run directory; merge at S6 behind the dedup
gate with a measured duplicate rate. *Failure prevented:* the corpus-pass orphan (T-413) — re-chunking
the corpus and losing the servable baseline.

### INV-C4 — collision is COUNTED, not silently resolved
If two delta books collapse onto the same baseline fb_id, the higher-tier source wins AND the collision
is counted. *Failure prevented:* silent source loss at merge.

### INV-C5 — a conversion ADDS a source, never re-labels a stored fact
Nothing in the additive pass may change what the corpus SAYS — a conversion adds a source, it never
re-labels a stored fact (T-375 gate). *Failure prevented:* the additive pass mutating existing
knowledge under the guise of "aligning".

## 4. ACCEPTANCE GATE (draft)

`python3 scripts/check_delta_run_isolation.py` (from T-413): (1) a NEW run id; no write to baseline;
(2) passage gate runs before embed (delta never re-admits BUG-1487 corruption); (3) merge at S6 behind
dedup gate with duplicate rate reported; (4) higher-tier source wins on fb_id collision, counted.

**MTR reference:** backs steps 3 (T-393+T-412), 5 (T-375+T-380+T-413), 6 (T-399), 8 (T-398) of the
consequential order in `governance/evidence/RESEARCH_DECISIONS_20261127.md` §7.
