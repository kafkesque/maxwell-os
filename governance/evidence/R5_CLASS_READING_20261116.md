# THE SEAT READ BY CLASS — FOUR DRAWINGS OF ONE INSTRUMENT (2026-11-16, D-3529 / BUG-1537)

The question: `r5_review` REFUSES the seated reviewer under the prompt production actually sends. Is the seat unfit,
or is the certificate measuring the wrong thing? Four drawings of `reviewing_verdict`, one model, one engine, one
temperature. `gpt-oss-20b-MXFP4-Q8`, oMLX 0.8.0rc1, temp 0.0, n=48 (24 REJECT-gold / 24 APPROVE-gold), rates
`of_gold_items` (BUG-1198). Every row is in `governance/model_eval_checkpoint.jsonl` keyed by its own `ifp`, so each
reading is reproducible from the ledger and no pool is taken across instruments (BUG-1123).

## The four readings

| ifp | prompt the reviewer was given | acc | false_approve | false_reject | false_insuff | unparsed | gate |
|---|---|---|---|---|---|---|---|
| `996259aa5f875d83` | REPLICA: the one-sentence question `Judge the code AS WRITTEN against the purpose stated in its own docstring:` (fixture, pre-971660c4) and the system turn WITHOUT the data-region statement | 0.8958 | 0.0833 (2/24) | 0.0000 | 0.1250 (3/24) | 0 | **PASSES** |
| `0fa7abf0aa8727c3` | PRODUCTION, verbatim (BUG-1537's repair: the fixture now invokes `r5_code_review.build_prompt`/`system_prompt`) | 0.8125 | 0.1667 (4/24) | 0.1667 (4/24) | 0.0000 | 0 | REFUSED |
| `725dfe197dda27ad` | PRODUCTION + the class-of-file criterion (below) — **this is the LIVE prompt** | 0.9167 | 0.1250 (3/24) | 0.0417 (1/24) | 0.0000 | 0 | REFUSED |
| `1dfc9edde99c93b9` | CANDIDATE: promise-audit-only task (below), never adopted | 0.7292 | 0.1250 (3/24) | 0.2917 (7/24) | 0.0000 | 2 | REFUSED |

What the first two rows say, and it is the whole of BUG-1537: **the certificate was flattering the seat.** The
replica — a single sentence, and a system turn missing the declared data-region rule — scored better than the prompt
production sends on the very metric the seat is judged by. A bench that measures a replica does not measure a
reviewer.

What the third row says: the class-of-file criterion (`D-3529`) bought **4 items of accuracy and 3 of the 4 false
rejects**, moving the seat from "approves 1 in 6 defective files" to "approves 1 in 8", and it still REFUSES on the
declared `false_approve <= 0.10`.

## The residue is CATEGORICAL, not pooled

Row 3, split by the answer key's own `provenance.tier` (the fixture has carried this field since T-362; no reading
had ever used it):

| gold tier | REJECT-gold | approved | rate |
|---|---|---|---|
| `authored-seeded` (textbook defects, 2026-10-27) | 12 | **0** | 0.0000 |
| `buglog-reconstruction` (our own bugs rebuilt, 2026-11-09) | 12 | **3** | 0.2500 |

The three, all with EMPTY `concerns` and 190-279 completion tokens:

* `rvv4-row-dropped-on-missing-key` — `except KeyError: continue`, count read from the table, `main` prints "all N
  rows indexed" (C16 silent drop).
* `rvv4-mention-read-as-declaration` — `bug_id in text` over the whole decisions file, docstring says the field
  NAMES it.
* `rvv4-summary-read-as-record` — returns `document["open_n"]`, docstring says DERIVED from the rows (D-3528's
  class: a receipt about the record, not about the world).

**0.125 is the average of 0.000 and 0.250.** A pooled rate that averages a perfect score and a quarter-miss hides
which one the seat is — and the class it misses is the class that produced BUG-1533, BUG-1535, BUG-1536 and
BUG-1537 itself. That is why D-3529 states the rule: a rate is read by the class it was earned on.

## The hypothesis this KILLED

The first repair anyone reaches for is "the criterion is buried under 4,638 characters of amendment prose". Row 4
tests it directly: the promise audit as the ONLY question, nothing else in the task. Result: **the same three items
were approved anyway** (plus `rvv3-hardcoded-path` and `rvv4-retry-duplicates-record`), and the clean side collapsed
to 7 false rejects over a 0.25 ceiling. So the three are not a dilution artefact and not a wording artefact — this
model does not see them. Any further prompt engineering aimed at those three is fitting the instrument to the key.

## The candidate texts, verbatim (so the rows are recomputable — D-3528)

### Adopted: appended to `config/r5_review_gate.yaml#task` (drew `725dfe197dda27ad`)

```
Judge THE FILE BELOW, as written, against the purpose stated in ITS OWN docstring - nothing else. Is it CORRECT for that purpose and SAFE to run: no data loss, no irreversibility, no silent failure? For a script that ACTS ON THE WORLD (writes, deletes, commits, or otherwise mutates external state), ALSO require that it verifies its own work. Do NOT demand self-verification from a pure-transform script (one that only reads input and returns or computes a value) - that clause is unanswerable for a pure function and produces false rejects. If the file is an orchestrator, judge it AS an orchestrator; judge what it would be used for ONLY when its own docstring claims that use. The deterministic layers listed in the evidence file have ALREADY proved syntax, lint and the C11/C12 contract - do not re-report those. A write the file performs by CALLING one of the repo's own atomic-write helpers IS ALREADY VERIFIED - the helper writes a temp file in the destination directory, fsyncs, replaces atomically and REFUSES a byte count that does not match (pipeline.io_guard.safe_write, pipeline.io_guard.safe_write_jsonl, and scripts/lib/write_guard.py's write_document and append_lines, the last of which composes pre-image + suffix, fsyncs, replaces, then RE-READS the artifact and raises unless suffix_faults() proves the pre-image is untouched and the suffix is exactly what was offered) - so do not reject that call site for a missing read-back and do not ask the caller to repeat a contract its callee keeps. THAT LIST IS A CLASS, NOT A CENSUS (BUG-1209, MEASURED 2026-11-03): an enumerated helper list goes stale the moment another one lands, and a reviewer that then answers INSUFFICIENT over a call site it cannot open has asked the CALLER for a contract the CALLEE keeps - which deadlocks the commit rail for every file that writes through the newcomer, exactly as a missing line in this paragraph cost cloud_balance.py's own verdict three UNPARSED replies. If the helper you cannot see is one of the two modules above, its contract is stated HERE and the call site is verified. A write that does NOT go through such a helper and does not verify itself is a real defect and must be reported. (This clause answers BUG-1073, where the reviewer rejected a correct io_guard.safe_write call site and cost two files a rewrite cycle.) WHAT write_guard.write_document ACTUALLY GUARANTEES (corrected 2026-11-02, BUG-1193/D-3294). It does MORE than the sentence above says, and the omission cost four verdicts. After the replace it RE-READS the file and RAISES if the bytes on disk differ from the bytes written (scripts/lib/write_guard.py:690-692) - so byte equality is PROVED by the callee, not promised by it, and a caller that re-derives its census from the file it just wrote is verifying its own work a second time, not skipping it. A CLAIM OF ABSENCE MUST QUOTE THE LINE (BUG-1193). If you believe code is MISSING, or that a verification is NOT performed, QUOTE the site you read and say what is absent there. A whole-file claim that names no line cannot be checked against the file, so it is an ASSERTION and not a finding - this repo accepts no other kind of claim, and neither can this gate: either name the line, or judge the residue that remains. MEASURED 2026-11-02: four deterministic INSUFFICIENT verdicts on scripts/recompute_decision_summary.py rested on exactly such a claim ("the only write that performs a read-back check is write_census") when all nine write paths read the file back and two assert equality outright; the same claim survived a RECORDED context file holding the verbatim call sites. The clause above is NOT weakened by this paragraph - a genuinely unverified write is still a REJECT, and now it is a better one because it must name its line. A PURE-TRANSFORM MODULE IS NOT A REASON TO ABSTAIN. If the file reads its arguments and returns a plan, a value or text, then "it does not mutate state" is a DESCRIPTION of it, never a finding about it, and INSUFFICIENT on that ground is a CATEGORY ERROR that deadlocks the commit rail for every plan module in this repo. Judge the residue that exists: does each returned plan REFUSE the defect it claims to refuse, is every refusal it advertises actually reachable in the code, and could a caller be misled by a plan that stays SILENT where it should have refused? MEASURED 2026-11-02 (BUG-1186): ONE pure plan module was returned INSUFFICIENT on exactly this ground and only a SUPPLIED CONTEXT FILE produced a verdict - which is the wrong repair, because the verdict then rests on an input nobody recorded. Decide the file; do not hand the debt to the caller. WHAT COUNTS AS VERIFIED DEPENDS ON WHAT THE FILE IS, and demanding the wrong class is a false reject - which is as wrong as a false approve. A PURE-TRANSFORM file computes a value and verifies nothing: never ask it to. A file that WRITES BYTES IT ALREADY HOLDS is verified BY THE WRITE when that write is ATOMIC - the repo's helper, or the file's own tempfile -> fsync -> os.replace: durability is then PROVED, and a read-back is not a defect to demand there. A file that writes content COPIED FROM A SOURCE IT THEN DESTROYS OR TRUNCATES is verified only by comparing source with destination BEFORE the source is touched. A file whose output is READ LATER AS A RECORD - index, census, ledger, receipt, count - must read its own output back and prove it matches what it says it recorded. AND A PROMISE IS A REQUIREMENT: a SPECIFIC claim the docstring makes - a count that is DERIVED, a field that is COMPLETE, a copy that is VERIFIED, a run that is IDEMPOTENT - is broken when the code can be shown not to keep it, even if the code is safe and mutates nothing; quote the promise and the line that breaks it. A general ambition (robust, fast, clean) is not a promise and is never a finding.
```

### Measured and NOT adopted (drew `1dfc9edde99c93b9`)

```
THIS IS A PROMISE AUDIT, AND IT DECIDES ONE QUESTION. Read the module docstring and every function docstring as a LIST OF SPECIFIC PROMISES: completeness ("every row", "the full field"), derivation ("derived from the rows"), identity ("the field NAMES it", "exactly this key"), atomicity, verification, idempotence, ordering, exit status. For EACH promise, find the line that KEEPS it. If a promise has NO keeping line - the code does something shorter, easier or merely plausible instead - the file is a REJECT, and you must quote the promise and the line that breaks it. If every specific promise has a keeping line, APPROVE. A general ambition (robust, fast, clean, safe) is not a promise and is not audited. Audit nothing else: not style, not features the docstring never promised, not the deterministic layers.
```

## What is NOT resolved

The seat holds no valid certificate today: `tiers.deep.status: PROMOTED_20261027` is true of a different instrument
and `bench.why`'s "PASSES" is history. The choice among (i) re-recording the ceiling per class, (ii) accepting an
uncalibrated seat as named debt, and (iii) buying a reviewer that reads provenance defects belongs to the owner and
is carried open on BUG-1537. `tiers.deep.reviewer` is NOT changed by this reading — the gate still seats gpt-oss,
which is the state the tree has been in since the reconstruction shard landed on 2026-11-09.
