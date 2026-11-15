
---

## 0. ID CORRECTION 2026-11-15 — THIS DOCUMENT'S "NEXT FREE ID: D-3469" WAS CONSUMED BEFORE IT LANDED

When this document was written (2026-11-14) it reserved **D-3469** for the diff-scope record. By 2026-11-15 **D-3469 was already a different decision** — *"SOURCE QUALITY IS GATED AT S4 INTAKE FROM THE MEASURED SOURCE, NOT AT S5 FROM THE FB TEXT"* — minted in between. So **every pointer in this document that said "D-3469" meant a record that did not exist, and the id it named belongs to something else.** The diff-scope record is **D-3512**.

This is the BUG-405 shape the register already names ("the reason outlived the item") in its purest form: **a HELD document that reserves a FUTURE id cannot verify that id at design time, so the reservation is a claim with no reader until the moment it matters — and by then the world has moved.** MEASURED cost: 8 pointers in `config/r5_review_gate.yaml`, 7 in `scripts/r5_review_gate.py`, 17 in `scripts/check_r5_verdicts.py`, 4 in `scripts/r5_code_review.py`, 6 here, 3 in `governance/buglog.md`, 2 in `governance/CONTEXT_INDEX.md` — all corrected in the same commit; 3 frozen historical records were left alone deliberately (they were TRUE when written), and **D-3509's minted prose still cites D-3469 in one sentence and one `related:` edge, which an append-only registry cannot fix — D-3512 declares that stale pointer rather than hiding it.**

**The rule this buys, and it is worth more than the correction:** *a reserved id is verified at MINT time, never at design time — so a held document must say "the next free id AT LANDING TIME", and the landing must re-derive it.* The mint already refuses an id that is not the next free one (D-2660); the only thing missing was the discipline of not promising an id in advance.
# BUG-1264 / T-111 — READY TO LAND: the decision record and the patch, held for the boundary window

**WHY THIS IS HELD RATHER THAN LANDED (read before applying anything here).**
BUG-1264's OWED limb is a *declared rule*, and the rule's reader is three lines of `certify()`. Landing the declaration
without the reader is the exact anti-pattern D-3034 names ("a declaration with no reader is not a control") and this
register has punished it repeatedly. Landing the reader without the declaration is the reverse: a rail enforcing an
undocumented scope. **They must land in the same commit.** The same commit is blocked today by ONE thing: `scripts/*` is
deep tier, so the edit owes an R5 APPROVE, and the deep reviewer (`gpt-oss-20b-MXFP4-Q8`) is a model that may not be
loaded while the S2 lane holds the engine (BUG-1181). So this file holds both halves, fully specified, so the window is
execution rather than design.

Expected cost at the window: ~30 minutes of editing + 4 rail runs + one R5 verdict per touched file.

---

## 1. THE DECISION RECORD (next free id: D-3512) — mint with
`/Users/barn/miniforge3/bin/python3 scripts/recompute_decision_summary.py --mint temp/mint_d3469.yaml --apply`

```yaml
- id: D-3512
  date: '2026-11-15'
  state: ACTIVE
  category: 'THE REVIEW UNIT FOR A MODULE PAST THE SOURCE CAP IS THE CHANGE, NOT THE FILE — AND THE FILE-LEVEL READING STAYS, AS A SEPARATE NON-BLOCKING RECORD (T-111, BUG-1264, D-2969, BUG-1199, BUG-746)'
  title: 'THE REVIEW UNIT FOR A MODULE PAST THE SOURCE CAP IS THE CHANGE — the identity is the staged diff against HEAD, the whole-file reading survives as a non-blocking record, and no cap is raised'
  bugs:
    - BUG-1264
  tasks:
    - T-111
  related:
    - D-2969
    - D-3352
    - BUG-746
    - BUG-1199
    - BUG-1311
    - D-3323
  files:
    - config/r5_review_gate.yaml
    - scripts/check_r5_verdicts.py
    - scripts/r5_review_gate.py
    - governance/buglog.md
  decision: |
    D-2969 declared the review unit for an oversized module to be the CHANGE and had no reader: `certify()`
    (`scripts/check_r5_verdicts.py`) returns `oversized` from the byte count BEFORE it consults the journal, so no
    verdict of any scope could land a diff, and the only remaining doors were the three BUG-1264 named and refused
    (re-draw until green, rewrite the file to satisfy a concern nobody filed, do not fix).

    THE MEASUREMENT THAT FORCES IT NOW. `wc -m` at HEAD, 2026-11-14: `pipeline/stage4_merge.py` 152,966,
    `pipeline/stage6_commit.py` 100,687, against a declared cap of 100,000. The SECOND of those is the cap's own
    anchor — `config/r5_review_gate.yaml:112` bounds 100,000 on "stage6_commit.py (98,664 chars) returned a real
    verdict (APPROVE 2026-10-12)" — so the largest module ever demonstrated reviewable has since crossed the line.
    The stale third claim in T-111 (`stage2_extract.py`, 92,024) is corrected there: it was never over the cap.

    RULING 1 - THE IDENTITY OF A DIFF-SCOPED VERDICT IS THE STAGED DIFF AGAINST HEAD, and it is computed by ONE
    function shared by the gate and the rail (C12/D-2646): `sha256_16(git diff --cached --no-color --no-ext-diff
    -U3 -- <path>)`. Both halves already run in the same index, so the bytes the reviewer reads and the bytes the
    rail re-derives are the same bytes; a restage between them changes the digest and INVALIDATES the verdict, which
    is the correct behaviour and is a control in the matrix below.

    RULING 2 - THE WHOLE-FILE READING SURVIVES AND IS NON-BLOCKING. A file-level verdict is still correct for a NEW
    file and still the right reading for a module inside the cap; it simply stops being the thing a one-line change
    inherits. Where both exist, the diff verdict decides and the file reading is printed as a separate note.

    RULING 3 - NO CAP IS RAISED AND NO THIRD DOOR IS OPENED. The diff carries its own declared cap
    (`diff_scope.max_chars`), because the reviewer's context bound is a property of the reviewer and not of the
    question. A diff past that cap is REFUSED with the split route named, exactly as today.

    RULING 4 - ONE COMMIT. The two-commit constraint T-111 records is a NEW-MODULE constraint (the rehearsal overlays
    only DECLARED mutation subjects and refuses a path it cannot see, BUG-1322); this route adds no new path and no
    new rail. A NEW module introduced with this change would reintroduce the constraint.

    WHAT THIS DOES NOT DO. It does not license re-drawing a REJECT (BUG-1199/D-3323 unchanged: a diff-scoped REJECT is
    terminal on those bytes), and it does not touch the draw policy — a diff-scoped APPROVE is read by the same
    budget and contested clauses as a whole-file one.
```

---

## 2. THE PATCH — 2 files, ~55 lines

### 2a. `config/r5_review_gate.yaml` — the declared block (place after `draw_policy:`)

```yaml
# ── DIFF-SCOPED REVIEW (D-3512; BUG-1264; T-111) ─────────────────────────────────────────────────
# WHY THIS EXISTS: D-2969 declared the review unit for an over-cap module to be the CHANGE and gave it no reader, so
# `certify()` refused on the byte count before consulting the journal and the only doors left were the three BUG-1264
# names (re-draw until green / rewrite to satisfy an unfiled concern / do not fix).
# THE IDENTITY IS RE-DERIVABLE ON BOTH SIDES: sha256_16 of `git diff --cached --no-color --no-ext-diff -U3 -- <path>`
# computed by ONE function (r5_review_gate.py#staged_diff_digest) that both the gate and the rail import (C12).
# THE FILE-LEVEL READING IS NOT DELETED. It is non-blocking where a diff verdict exists, and it is still the whole
# truth for a NEW file — a gate that stops reading whole files is a different, worse gate.
diff_scope:
  decision: D-3512
  scope_word: diff                 #: the value a journal row carries in `scope`; whole-file rows carry `file`
  diff_cap_chars: 60000            #: the DIFF's own cap. Bounded by the reviewer's context, not by the file's size;
                                   #: anchor it on the first measured failure before changing it (D-2956/C16).
  base: staged_vs_head             #: `git diff --cached` against HEAD, -U3, no colour, no external diff driver
  file_level_reading: non_blocking #: where a diff verdict exists; a file verdict alone still certifies an in-cap file
```

### 2b. `scripts/r5_review_gate.py` — the ONE home for the identity (new, ~18 lines)

```python
DIFF_SCOPE_KEY: str = "diff_scope"

def staged_diff(rel: str, diff: dict) -> bytes:
    """The CHANGE a diff-scoped verdict is about: `git diff --cached` against HEAD, in the DECLARED format (D-3512).

    The format flags are not decoration: `--no-color`, `--no-ext-diff` and a pinned `-U3` are what make the digest
    re-derivable by the rail from the same index. An external diff driver or a terminal colour mode would make two
    readings of the same change differ, i.e. a verdict about bytes nobody can reproduce.
    """
    out = subprocess.run(
        ["git", "diff", "--cached", "--no-color", "--no-ext-diff", "-U3", "--", rel],
        cwd=str(REPO), capture_output=True, check=False,
    )
    if out.returncode != 0:
        raise SystemExit("FAIL-CLOSED: `git diff --cached` failed for " + rel + " (C16): "
                         + out.stderr.decode("utf-8", "replace")[:400])
    return out.stdout

def staged_diff_digest(rel: str, diff: dict) -> tuple[str, int]:
    """(sha256_16 of the staged change, its size in chars) — the identity a diff-scoped verdict and the rail share."""
    blob = staged_diff(rel, diff)
    return hashlib.sha256(blob).hexdigest()[:16], len(blob.decode("utf-8", "replace"))
```

### 2c. `scripts/check_r5_verdicts.py` — the reader (`certify()` + `check_staged()`)

**One preparatory refactor, no behaviour change:** the terminal + budget reading currently sits inline in `certify()`
after the `approves` filter. Extract it into `_budget_reading(draws, policy, budget) -> str` so the diff draws are read
by the SAME clauses rather than by a copy — the whole point is that a diff verdict is not a weaker verdict. `certify()`
keeps its positional signature plus one defaulted argument, so the existing selftest calls (which pass eight positionals)
keep working and case 1 in the matrix proves it.

```python
# certify(): one new optional argument and one clause. The ORDER is preserved: size is still mechanical and first,
# because a diff that is too large for the reviewer is a refusal regardless of what the journal holds.
def certify(rel, digest, size, cap, draws, policy, acked, budget, scope=None):
    ...
    if size > cap:
        d = scope or {}
        if not d.get("present"):
            return "oversized"                       # unchanged: no diff was derivable, so nothing new is claimed
        if d["size"] > d["diff_cap"]:
            return "diff_oversized"                  # the diff's own cap, not the file's
        diff_draws = [x for x in draws if str(x.get("scope") or "file") == "diff"
                      and str(x.get("diff_sha256_16") or "") == d["digest"]]
        if not diff_draws:
            return "oversized"                       # nothing was drawn ABOUT this change
        return _budget_reading(diff_draws, policy, budget)   # the SAME contested/under_budget clauses as a file draw
    ...  # in-cap path unchanged
```

`check_staged()` builds `scope` only for an oversized file and only when the config declares `diff_scope`:

```python
if len(blob) > cap:
    dcfg = cfg.get(DIFF_SCOPE_KEY) or {}
    if dcfg:
        digest_d, size_d = staged_diff_digest(rel, dcfg)
        scope = {"present": True, "digest": digest_d, "size": size_d,
                 "diff_cap": int(dcfg["diff_cap_chars"])}
```
and the journal row's `scope` defaults to `"file"` so every existing row keeps its meaning (absent is not zero,
D-2957: the reader treats a missing field as `file`, never as `diff`).

### 2d. `scripts/r5_review_gate.py#gate_one` — the drawing side (~6 lines)

A `--scope diff` flag on `scripts/r5_review_gate.py`: when set and the file is over cap, the SOURCE becomes the staged
diff and the FILE becomes the context file (the reviewer needs both — the diff is the question, the file is the world it
lands in). The row it writes carries `scope: diff`, `diff_sha256_16`, and the same budget field. **No other reading
changes.**

---

## 3. THE CONTROL MATRIX — 6 cases, all deterministic, no model

| # | subject | journal holds | certify() must return |
|---|---|---|---|
| 1 | 152,966-char file, no diff declared | file APPROVE @4000 | `oversized` (**today's behaviour, preserved**) |
| 2 | same file, diff present | diff APPROVE @4000 on the MATCHING digest | `ok` |
| 3 | same file, diff present | diff APPROVE on a STALE digest (simulated restage) | `oversized` |
| 4 | same file, diff present | diff REJECT then diff APPROVE on the same digest, no ack | `contested` (BUG-1199 unchanged) |
| 5 | same file, diff present | diff APPROVE drawn at 2000, budget 4000 | `under_budget` |
| 6 | diff of 61,000 chars | diff APPROVE @4000 | `diff_oversized` |

Cases 1 and 3 are the two that matter: 1 proves the change cannot LOOSEN the rail for a file nobody diffed, and 3
proves a verdict cannot migrate to different bytes. Add all six to `--selftest` (it is git-free and model-free today,
so they cost nothing at the boundary) and keep the two existing known-answer controls that hold `oversized` in place.

---

## 4. WHAT MUST BE TRUE BEFORE MINTING

- [ ] the lane has ended (BUG-1181: the deep reviewer is a model)
- [ ] `governance/r5_reviews.jsonl` rows carry `scope` — the existing rows do not, and the reader's default is `file`
- [ ] the R5 verdict for `scripts/check_r5_verdicts.py` and `scripts/r5_review_gate.py` is APPROVED **at budget 4000**
      (a sub-budget APPROVE refuses by D-3352's own clause, and the two files are ~41k and ~61k chars, i.e. inside the cap)
- [ ] the `diff_cap_chars: 60000` value is anchored: the FIRST diff-scoped draw that returns UNPARSED/truncated sets the
      real number downward, and that measurement is written beside the key (never raised without one)
- [ ] `config/task_register.yaml` T-111 is CLOSED by the same commit, with the closure receipt naming the six controls
- [ ] `config/r5_review_gate.yaml#writer_census.remedy` stops naming T-221 (a task CLOSED 2026-11-02 for a DIFFERENT
      file) and names D-3512 for over-cap modules, keeping the split as the named alternative

---

## 5. HARDENING ADDED 2026-11-15 BY FORENSIC AUDIT — THREE CLAUSES THE DESIGN NEEDS BEFORE IT IS MINTED

**Context: the boundary window this document waited for is OPEN.** Its checklist item 1 ("the lane has ended — BUG-1181: the deep reviewer is a model") is now satisfied: no S2 lane is running, and on 2026-11-15 the deep reviewer returned **15 verdicts in one sitting** (13 staged deep-tier files plus 2 after a fix), 13 APPROVE / 2 REJECT, on the local engine. So the remedy is executable, and these three clauses are what it needs.

**CLAUSE A — THE ROUTE MAY NEVER REVIEW ITS OWN LOOSENING (anti-self-licensing).**
This change edits `scripts/check_r5_verdicts.py` and `scripts/r5_review_gate.py`, i.e. **the instrument that judges commits.** If those two files are reviewed at **diff scope**, the gate would be asked to approve its own loosening from a ~55-line window, and the window would omit the whole policy it sits inside. Ruling: **the diff-scope route may never be used to review a change to the review gate, to the writer census (`config/r5_review_gate.yaml`), to any file that defines or reads the cap, or to this document's own clauses.** Those must be reviewed **WHOLE-FILE** (both files are in-cap: measured 2026-11-15 at 44,120 and 60,543 chars). This is the one clause without which the change cannot be safely landed at all.

**CLAUSE B — STATE THE WEAKENING AS A NON-CLAIM, IN THE RECORD.**
A whole-file reading is the only instrument that can notice a change that is bad *in context* — a deleted function whose callers remain, a semantic change whose meaning lives outside the `-U3` window. For an in-cap file that reading survives. **For an over-cap file it does not exist, so a diff-scoped APPROVE is a strictly weaker reading of the same file.** The record must say so in as many words, and must say why it is nevertheless accepted: **because the alternative is that the file cannot be edited at all** (measured 2026-11-15: `git diff --cached` refuses it at every scope, forever). A weaker reading chosen knowingly is a decision; the same reading chosen silently is drift.

**CLAUSE C — AFTER A DIFF-SCOPED VERDICT, COMMIT; DO NOT RE-STAGE.**
The identity is `sha256_16(git diff --cached …)`, so **any `git add` between the review and the commit changes the digest and invalidates the verdict** — correctly, but expensively. MEASURED 2026-11-15 on the commit this remedy is meant to unblock: a `git add -A` run *after* the reviews re-staged a file and turned a green rail red. The refusal text must therefore name the rule in one line: *"a diff-scoped verdict is about the INDEX that was reviewed — after it, run `git commit`, never `git add`."* No helper, no wrapper, no new rail: a sentence in the refusal, and the digest check already enforces it.

**AND ONE MEASUREMENT THAT ANCHORS THE UNANCHORED THRESHOLD.** Section 4 left `diff_cap_chars: 60000` to be "anchored on the first measured failure". It can be anchored NOW, from the other direction: the whole-file cap of 100,000 is itself anchored on `stage6_commit.py` returning a real verdict at 98,664 chars, so **the largest prompt known to return a verdict is ~98,664 chars and 60,000 sits 39 % below it.** The pending `pipeline/stage4_merge.py` diff — the change this remedy exists to land — is **4,529 chars**, i.e. **34× smaller than the file it belongs to** (155,689) and 13× inside the diff cap. `60000` is therefore conservative on measured ground, not a chosen number; the first UNPARSED/truncated diff draw still sets it downward (D-2956/C16).

---

## 6. WHAT THE AUDIT CHANGED ABOUT THE ORDER OF WORK

`pipeline/stage4_merge.py` is **declared shrink-only debt** in `config/r5_review_gate.yaml#writer_census` and its worktree copy is **+2,723 bytes** above its HEAD size of 152,966, because the uncommitted 37 lines are the `--only-fb-ids` scoped-append path that **T-418 depends on**. So landing it under this remedy would commit a **growth on a shrink-only file**. That conflict must be resolved explicitly before the landing, not discovered during it — either the growth is declared a licensed feature (T-418's prerequisite) or it is offset. It is named here so the boundary window spends its time executing rather than negotiating a rule nobody wrote down.
