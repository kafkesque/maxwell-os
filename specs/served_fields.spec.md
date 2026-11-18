# specs/served_fields.spec.md — the fields a serving surface publishes are CLAIMS

**Authority:** D-2989 · **Decided:** 2026-10-13 · **Subjects:** T-107 (owner word), BUG-767, BUG-768
**Applies to:** `config/served_fields.yaml` (the ONE home), `scripts/check_served_fields.py` (the rail),
`config/feedback.yaml` + `scripts/check_feedback_parity.py` (the ledger↔cache arm),
`maxwell_mcp_server.py` / `pipeline/stage6_okf_export.py` / `pipeline/stage6b_anytype_push.py` (the surfaces).
**Paired contract:** `tests/test_served_fields_spec.py` — one named test per invariant (D-2978).

## Why this spec exists

A serving surface that publishes a store column makes a CLAIM about the store. Until this spec, nothing joined the
claim to the registers that already own the column's truth (`config/derivations.yaml` — the home and status of every
derived value, D-2646; `config/store_columns.yaml` — every column's role and status, D-2960). MEASURED 2026-10-13:
53 advertised store fields joined, **3 of them flagged by a register that owns the fact** and still published to
agents, and a fourth defect hidden behind them (the principle the metric was named after is satisfied by only 21% of
served rows). The rail is a JOIN, never a census: a second census of the same fact is the defect the registers exist
to prevent (C12/D-2642).

---

### INV-1 — An advertised field is a CLAIM, and the advertisement is read from the AST
- **Correct:** the advertised set is the string KEYS of the dicts in each declared surface (`kind: dict_keys`) or the
  string constants that name a field (`kind: string_mentions`), INTERSECTED with `PRAGMA table_info(fbs)`: an
  advertised key that names a store column is a claim; a key that does not is payload structure.
- **Wrong:** a hand-maintained field list (it drifts), or a text scan a comment can satisfy.
- **Status:** ✅ SATISFIED — `advertised_fields()` reads the AST; `test_the_scan_reads_the_ast_and_joins_the_store`,
  `test_a_comment_cannot_advertise_a_field`.

### INV-2 — A flagged advertised field MUST carry a declaration
- **Correct:** if either register flags the column (`derivations`: `dead_but_read` | `declared_but_empty` |
  `orphan_magic_threshold`; `store_columns`: `status: debt`), the field carries a `declared` row (an owner word) or
  an `acknowledged` row (a SOURCE-owned repair) in `config/served_fields.yaml`.
- **Wrong:** publishing a value a register calls defective while nothing names it — the BUG-511 family, where a value
  nothing writes is presented as a measurement.
- **Status:** ✅ SATISFIED — `test_an_undeclared_advert_is_refused` (known answer), and the LIVE run reports 0
  undeclared of 53 joined fields.

### INV-3 — The owner word is vocabulary-checked and SIGNED
- **Correct:** the word is one of `retire` | `keep` | `keep-and-declare` | `keep-and-repair` | `promote <field>`; any
  other word is refused BY NAME, and a word that is not `pending` without an `anchor` is refused (T-101: an unsigned
  decision is not a rule).
- **Wrong:** accepting `drop` / `keep-as-is` the way the re-anchor sheet once accepted `keep`/`replace`/`drop`/`add`
  — a token no reader implements.
- **Status:** ✅ SATISFIED — `test_a_word_outside_the_vocabulary_is_refused`, `test_an_unsigned_word_is_refused`.

### INV-4 — A declaration tracks its subject in BOTH directions
- **Correct:** a `declared`/`acknowledged` field that NO declared surface advertises is a DEFECT (an assertion whose
  subject is gone — BUG-488/D-405); a flagged field that IS advertised with no row is a DEFECT (INV-2).
- **Wrong:** the BUG-548 shape (the record kept as if it were the rule), in either direction.
- **Status:** ✅ SATISFIED — `test_a_stale_declaration_is_refused`, `test_an_acknowledgement_must_still_be_advertised`.

### INV-5 — A promotion names a home that RESOLVES
- **Correct:** `promote <field>` requires a `promotions` entry whose `home` is `path.py::symbol` and whose file AND
  symbol exist; the rail asserts it.
- **Wrong:** a promotion that names a home which is only a hope (a plan dressed as a fact).
- **Status:** ✅ SATISFIED — `test_a_promotion_must_name_a_resolving_home` drives a MISSING home to a DEFECT and
  asserts the declared `corroboration` home resolves (`pipeline/schema_accessor.py::isor_score`, D2284).

### INV-6 — The debt is LOUD, not fatal, and its ceiling is SHRINK-ONLY
- **Correct:** `rc 2` when the owner word is owed (or written but not landed) and the count is within
  `coverage.max_declared_debt`; `rc 1` when the count EXCEEDS the ceiling, or on any defect; `rc 0` at the floor.
- **Wrong:** a silent pass (the value is published and nobody is told), or a fatal rail that blocks the commit
  frontier on an owner-gated act (BUG-457 tri-state).
- **Status:** ✅ SATISFIED — `test_the_debt_is_loud_not_fatal_and_shrink_only` (the live rail returns 2 with
  debt == ceiling == 3, floor 0).

### INV-7 — The feedback LOOP is RETIRED and the guard proves the ABSENCE (D-3555)
- **Correct:** `config/feedback.yaml` declares no ledger, no aggregate and no threshold set; `pipeline/feedback.py`
  exports no producer, no cache writer and no formula; `scripts/check_feedback_parity.py` proves the store holds no
  `fb_feedback` table, no non-NULL `feedback_score` and no non-zero `feedback_count`, and turns RED if any appears.
- **Wrong:** a live writer with no producer, or a "parity" rail comparing an empty ledger to an empty cache and
  calling the result green (the BUG-1589 shape this invariant was rewritten for).
- **Status:** ✅ SATISFIED — `test_the_retirement_guard_fires_and_the_formula_is_gone`,
  `test_the_rail_owns_no_formula_and_reads_no_ledger`, plus the mutation lock
  `the_feedback_absence_guard_is_load_bearing` (seen red through its own control).

### INV-8 — Absence is NULL, never hollow, DECLARED, and now PERMANENT
- **Correct:** `feedback_score` stays NULL with `feedback_count` 0 on every row (D-2957), and the reader reports
  `state: 'no_feedback'`. `config/feedback.yaml#absence` declares the shape and `permanent: true`; the SURVIVOR
  (`serving.neutral_prior`) is still declared and read fail-closed by `pipeline/retrieve.py`.
- **Wrong:** a stored `0.0` for "nobody rated this", or a wire `null` an agent cannot tell from a score of 0.0.
- **Status:** ✅ SATISFIED — `test_an_empty_ledger_leaves_the_absence_absent`.

### INV-9 — A failed read is NEVER a healthy verdict
- **Correct:** `get_fb_feedback_stats` returns a tri-state (`measured` | `no_feedback` | `unmeasured`) and, on error,
  `needs_retirement: None` with the error text — an unmeasured value can never be read as "this FB is fine" (C16).
- **Wrong:** returning `needs_retirement: False` from an `except` clause (the error-leak class).
- **Status:** ✅ SATISFIED — `test_a_failed_read_reports_unmeasured`.

### INV-10 — A granted owner word is JOINED to the thing it names, never restated
- **Correct:** the T-118 word `tier` is granted in `config/served_fields.yaml#tier_policy`, and its vocabulary is
  asserted against the string CONSTANTS of the measure's OWN home function
  (`pipeline/schema_accessor.py::isor_score`); a tier token that exists only in config is refused as a rival
  definition of the value it claims to read (C12/D-2642), and an unsigned word is refused (T-101).
- **Wrong:** a tier vocabulary declared in config but absent from the measure; a grant with no date and no author;
  a declaration that omits the block entirely while the policy gate it answers is GRANTED — silence is the fault.
- **Status:** ✅ SATISFIED — `test_the_tier_word_is_joined_to_the_measure_it_names`.

### INV-11 — A WIRE SHAPE has ONE home: the builder, joined to the declaration
- **Correct:** the corroboration tuple and the feedback signal are each assembled in exactly ONE function
  (`pipeline/corroboration.py::corroboration_tuple`, `pipeline/feedback.py::feedback_wire`), and the key list
  declared in config (`promotions.corroboration.keys`, `wire.keys`) is asserted against those functions' own
  constants by the rail. Three surfaces publishing one contract therefore cannot drift apart (D-2993/D-2994).
- **Wrong:** a shape restated in config and diverging from the builder (the BUG-499/BUG-502 class applied to a
  payload); a builder that does not resolve; a declared consumer that does not exist.
- **Status:** ✅ SATISFIED — `test_the_wire_shapes_equal_the_builders_that_emit_them`,
  `test_the_corroboration_builder_publishes_a_measure_and_never_a_default`.

### INV-12 — A COMPLETED owner word is joined in BOTH directions
- **Correct:** a retiring word that landed is recorded in `retired` with its word and anchor, and the field is
  advertised by NO declared surface — refused if it is (the retirement did not land), refused if the word or its
  anchor is missing (T-101). An agent can no longer read a fabricated value on a row that was never wrong.
- **Wrong:** `borp_score: 0.0` still leaving the machine on a payload that says it was retired; a retirement that
  exists only as prose in a handoff.
- **Status:** ✅ SATISFIED — `test_the_retired_field_left_every_declared_surface` (the AST scan of the payload's own
  keys no longer finds the retired column).

## Non-goals (out of scope for this spec)
- The COLUMN-shape census of the store — `config/store_columns.yaml` / `scripts/check_store_columns.py` own it
  (BUG-766 tracks its six population-shape drifts).
- The retrieval ranking policy — `specs/retrieval_serving.spec.md` owns it (INV-3 there; `_rank_sql()` is its home).
- The tier MEASURE itself (author independence × domain diversity × source count) — `pipeline/schema_accessor.py` and
  `config/derivations.yaml` own it (D2284/D2309). This spec owns only the POLICY that consumes it (INV-10, T-118).

## Open items recorded by this spec (so they are not blindspots)
1. The owner words for `borp_score`, `feedback_score` and `classification_status` are PENDING (T-107) — the rail
   reports rc 2 (loud, not fatal) until they land, and it refuses a half-move.
2. The serving neutral prior is still a LITERAL in `pipeline/retrieve.py:1070,1071,1090,1091`; the change-set moves
   all four reads onto `config/feedback.yaml#serving.neutral_prior` (declared here, owed to T-107).
3. `isor` — the real corroboration signal (D2284/D2309/D2185, 6,591 populated rows) — is advertised by NO surface
   today; the `corroboration` promotion is the recommendation, not yet a fact.
4. **T-118 is GRANTED (2026-10-14)**: the single-source disposition is `tier`, declared in
   `config/served_fields.yaml#tier_policy` and machine-joined by INV-10. The CHANGE-SET it owes is still open: the
   three surfaces keep publishing `borp_score: 0.0` and publish no tier (BUG-767), so the policy is declared with no
   consumer until that act lands — recorded here rather than implied.
