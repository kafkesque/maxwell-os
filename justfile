# Maxwell OS v3.0 — justfile
# Authority: CONSTITUTION.md §6

# ── Interpreter (BUG-1000) ──────────────────────────────────
# EVERY line in the ladder below shells a bare `python3`, and a bare NAME is resolved by PATH ORDER — which
# differs between shells on one machine (login zsh → conda base, non-login → framework 3.12). MEASURED
# 2026-10-25: under /opt/homebrew/bin/python3 the ladder died at line 20 with `No module named 'mcp'`; under
# /usr/bin/python3 `git commit` died at RAIL 0 with `No module named 'yaml'`. Both refusals were for the WRONG
# reason — the rails were fine, the interpreter was not (BUG-607's class, on the surface D-2745 never covered).
#
# THE FIX IS ONE EXPORT, NOT 193 EDITS. Prepend the directory of the interpreter this repository ALREADY pinned
# (config/pipeline_config.yaml#run.python_bin — the same key pipeline/runner.py reads, so there is still ONE
# home for it). scripts/resolve_python.sh PROVES the pin can import what the rails need before naming it; if it
# cannot, the backtick fails and `just` aborts the WHOLE file with the diagnostic — never a silent fallback (C16).
export PATH := `sh scripts/resolve_python.sh --dir` + ":" + env_var_or_default("PATH", "")

# ── Commit preflight (T-421) ───────────────────────────────
# The commit BOUNDARY's declared rails, run as ONE pass BEFORE the commit — the same commands the hook runs,
# read from config/rail_registry.yaml#commit_boundary.must_contain rather than restated, but WITHOUT the hook's
# fail-fast: an author needs the whole refusal set at once, because discovering them one refused commit at a
# time is the tax T-421 exists to remove. Deliberately NOT in the health ladder (it would run nine boundary
# rails there a second time), and deliberately NOT named `preflight`: that recipe is the RUN door (RAIL 0,
# import contract, harness homes, stacks, golden hash) and is a DIFFERENT population — one name for two
# populations is the BUG-1465 drift. A preflight is bound to the INDEX it saw: `git add` after a green
# preflight voids it, because a preview is not a receipt.
#
# ONE pass over the commit boundary's declared rails, before the commit (T-421).
commit-preflight:
    python3 scripts/preflight_commit.py

# ── Health ───────────────────────────────────────────────────
health:
    @echo "=== Maxwell OS v3.0 Health Check ==="
    python3 scripts/run_ladder.py --banner health --full health-full   # D-2680/BUG-573/BUG-582: the ladder reports a PREFIX (it stops at the first non-zero line) - declared HERE, before any rail can abort, with the entry point that reports the whole set
    python3 scripts/check_repo_integrity.py || [ $? -eq 2 ]   # RAIL 0: 0 git metadata intact | 1 repository defect (P0-A/P0-B, BUG-400) | 2 owner-owed
    python3 scripts/check_repo_integrity.py --worktree || exit 1   # BUG-563: every DIRTY path must be GRANTED by the plan's may_touch or DECLARED-EXCLUDED (joined to git's own ignore verdict); neither = FATAL
    python3 scripts/check_commit_frontier.py || exit 1   # D-2860: anti-circle - refuse to proceed with uncommitted ratified governance state (commit first)
    @{{just_executable()}} --list >/dev/null || { echo "FAIL the justfile does not parse - the health rail cannot verify itself"; exit 1; }   # BUG-1003 (2026-10-25): the self-check shells the RUNNING binary, never a bare `just` resolved by PATH. MEASURED: from a shell whose PATH lacks homebrew (`PATH=/usr/bin:/bin:/usr/sbin:/sbin`) this line printed "FAIL justfile does not parse" while the justfile parsed perfectly - a false verdict about the FILE produced by a fact about the SHELL (BUG-375/BUG-1001 class), and the one bare tool name D-3145's python3 pin did not cover. `just_executable()` names the binary already running, so there is no second home for the path (C12/D-3136)
    python3 scripts/guard_stacks_single_source.py || exit 1
    python3 scripts/lib/write_guard.py --check-style || exit 1   # BUG-1188 limb (b)/T-324: THE DECLARED EMITTER IS A RAIL, not an instrument somebody remembers. MEASURED 2026-11-02, twice in one day, both times by hand: the mint rendered at a hardcoded width=110 and the amendment route spliced an author's quoting, and each left the registry unequal to its own canonical rendering while every OTHER rail stayed green (a byte drift is invisible to a reader that parses). 2 s, 0 model calls, and it is the precondition of every "the diff is the proof" claim this repo makes
    python3 scripts/lib/write_guard.py --check-temp-names || exit 1   # BUG-1240: no module may DERIVE a temp name from its destination with a constant '.tmp'. MEASURED 2026-11-04 with 8 processes on one destination: the fixed shape produced 1 distinct temp path for 8 writers, write_guard.temp_beside produced 8 - and the bug's own census named 5 sites while the scan found 22, which is why this is a reader and not a one-off edit. Two exemptions are MEASURED, not assumed: a name handed to tempfile.mkstemp as its prefix/suffix is safe (the first version of this detector reported 39 faults, 17 of them that shape - a false RED spends the rail's authority), and a destination-derived name carrying no CONSTANT '.tmp' is not judged here. Self-controlled on every run: the detector must fire on two known-bad sources and stay quiet on the good one (BUG-492)
    python3 scripts/task_register.py --check || exit 1   # T-324/T-321: the OTHER register's structural rules were proved by a route with 21 controls and invoked by NOBODY. A register that moves every other row (142 rows, 69 done) cannot be policed only by the session that happens to write it
    python3 scripts/task_register.py --selftest || exit 1   # T-324: and the route's own known-answer controls run on every health scan, because a control nothing runs is a comment (BUG-492) - the 6 pre-existing closure-receipt gaps are PRINTED by --check and tolerated BY DECLARATION, never silently
    python3 scripts/check_task_decidability.py --selftest || exit 1   # T-359: the decidability rail's OWN known-answer controls, in BOTH directions - a gate naming an EXISTING script/recipe is decidable, a gate naming a DEAD path is NOT (existence is the rail's question, never the birth gate's), a declared reason is quiet while an OUT-OF-VOCABULARY one is a fault, and the shrink-only rule refuses a RAISED ceiling
    python3 scripts/check_task_decidability.py || exit 1   # T-359/D-3401: a gate is the only place a row states what must be RUN, and nothing in this tree ever asked whether it names something runnable. MEASURED 2026-11-09: 12 of 77 live rows are decidable, 65 are prose - and two MUST rows were found open while their own instruments read GREEN, because the gate was the problem and not the work. The ceiling is 65, declared in config/decidability.yaml, and MAY ONLY FALL: the reader refuses a raised ceiling, so the number cannot be edited to mute the rail
    python3 scripts/check_supersession_graph.py --selftest || exit 1   # T-324 (4 of 4)/BUG-1189: the graph invariant's own known-answer controls, in BOTH directions (a prose `supersedes:`, an unresolvable edge, a self-edge, a cycle built from two keys, a note too short to be a statement, and the NON-EDGE - an acknowledgement of an unrelated decision, of a retirement, of nothing, or of the record's own id, plus the control that two records acknowledging EACH OTHER form NO cycle), because a rail never seen to refuse is a comment (BUG-492)
    python3 scripts/check_supersession_graph.py || exit 1   # T-324 (4 of 4)/BUG-1189/D-3289: the SUPERSESSION GRAPH is TOTAL, TYPED and ACYCLIC - every edge resolves under either spelling, no self-edge, no cycle in the replacer->replaced relation, every retired record NAMES a successor or DECLARES that none is recorded, and every `does_not_supersede:` ACKNOWLEDGEMENT resolves, is in force and owns a bug the citing record also cites (R7, D-3292: the non-edge is a CHECKED claim, never a place to park a relation the register cannot support). This is the rail D-3289 proved a conflict detector cannot be: it is DECIDABLE, so it belongs in a rail and not in a reviewer's attention. Two declared SHRINK-ONLY pins carry the pre-existing debt (0 prose uses - the five were RETYPED into `supersedes_note:` by D-3291/BUG-1191 and that pin now reads []; 2 unnameable records remain, because their bodies are byte-identical so no span of either is unique), so the debt it tolerates is the two pins and NOTHING ELSE - MEASURED 2026-11-10: the line DID go red on 15 acknowledgements minted 2026-11-09/10 (BUG-1371), because a pin tolerates a legacy shape and never a NEW one, so the count is 0 today and this comment claims nothing about tomorrow
    python3 scripts/check_instrument_selftests.py --selftest || exit 1   # D-3613 clause 1/BUG-1677: the INSTRUMENT CLASS's own known-answer controls, in BOTH directions - a green run naming a known-positive AND its hard negative is ADMITTED, the SAME green run that never prints the hard negative is REFUSED (the exact 2026-11-21 defect: three instruments each validated on the easiest negative and each failing the hard one), a non-zero selftest is refused even when the words appear, an entry with no declared `known_limits` is refused, one label posing as two controls is refused, and an EMPTY population is refused rather than read as 'nothing to check'
    python3 scripts/check_instrument_selftests.py || exit 1   # D-3613 clause 1 (owner word 2026-11-21: 'adopt, but make it mechanical, nowt vow'): EVERY INSTRUMENT CITED IN A DECISION MUST PROVE ITSELF ON THE SHAPE THAT WOULD FOOL IT. The population is config/instruments.yaml (C12) and this line RUNS each declared `--selftest`, requiring a known-positive from the real corpus and the HARDEST realistic negative - a different work, same domain, same format - to both appear on a passing run. MEASURED 2026-11-21, the three instruments that motivated it: a 7-word shingle scored a TRUE duplicate 0.557 (base64 blobs), vocabulary Jaccard put the same-work floor 0.249 ABOVE the different-work ceiling 0.375, and sentence containment scored a same edition 0.011 - all three 'validated'. A rule enforced by attention was measured failing three times in one session; this is the joint instead of the vow
    python3 scripts/check_declared_routes.py --selftest || exit 1   # BUG-1192/D-3293: the DECLARED-ROUTE join's own known-answer controls, in BOTH directions - the 2026-11-02 shape (a gated act's declaration with its licence removed) must still FIRE, its honest twin must be QUIET, the gate must be found through a HELPER one call below the handler (the amend_args/shrink_args shape), an act that reaches NO gate must NOT be reported gated, an invented flag and a constant the script never imports must both fire, an INSTANCE pasted into a rule and a broken bracket group must fire, and the remedy the rail itself PRINTS must be an invocation the parser accepts - because a rail never seen to refuse is a comment (BUG-492)
    python3 scripts/check_declared_routes.py || exit 1   # BUG-1192/D-3293: EVERY DECLARED ROUTE IS AN ACT THE MACHINE ACCEPTS. MEASURED 2026-11-02: `state_vocabulary.canonicalisation_route` printed `--canonicalise-states [--apply]`, which fails closed for want of `--because <D-id>` - ONE OF FIVE declared remedies was a command that does not exist, printed under a comment calling it "the ONLY sanctioned in-place edit", and NO rail joined a printed command to the parser that must accept it (audit_flag_consumers audits config FLAGS; resolve_route resolves capability commands; declaration_consumers carries no entry for this file). Four arms, each derived rather than declared: the script exists; every flag equals a constant the script IMPORTS from the vocabulary home; the licence is present wherever the handler's own CLOSURE refuses without it; and every value slot is a PLACEHOLDER, because a route states a form and a rule carrying an instance works exactly once. The subject set is the SUFFIX, so a route added tomorrow is railed without anyone extending a list. ARITY is deliberately NOT checked (measured false on this corpus) and the limitation is named in the rail's docstring rather than left silent
    python3 scripts/check_egress_surface.py --selftest || exit 1   # T-439/BUG-1495: the egress reader's own known answers, in BOTH directions - a declared surface is quiet, an undeclared destination is loud, a class outside the vocabulary is refused, a declaration with no reason is a label, an opt-in naming an env var its module never reads is a lie, a runtime endpoint that names no source (or resolves to a non-loopback host) is refused, and a declaration that names nothing reachable is STALE rather than a fault
    python3 scripts/check_egress_surface.py || [ $? -eq 2 ]   # T-439/C3: C3 AT CALL TIME IS A STATIC QUESTION. Every tracked module under pipeline/, scripts/ and tools/ that can reach a NON-LOOPBACK host must be DECLARED in config/egress_surface.yaml with a class from the declared vocabulary and a reason. MEASURED 2026-11-15: 789 modules read, 24 name a reachable destination, 24 declared, 2 resolve at runtime - so the population is COMPLETE and the count is printed on every run instead of being asserted. `|| [ $? -eq 2 ]` - NOT `|| exit 2`, which would turn a genuine fault into an owed reading and silence C3 the day it mattered (the same idiom RAIL 0 uses for check_repo_integrity) - because the OWED state (a declared destination that no longer exists) is debt, not a fault (BUG-457/BUG-536) and must not abort the ladder; a real fault still exits 1 and stops it
    python3 scripts/check_untimed_join.py --selftest || exit 1   # T-441/BUG-1469: the pin's own known answers, in BOTH directions - a model-calling with-block is a subject, a FILE-IO pool is not, the nowait pattern is quiet, the unqualified import spelling still counts, a module holding BOTH a with-block and a shutdown(wait=False) is STILL a subject, and debt that is no longer a subject is a NOTE rather than a fault
    python3 scripts/check_untimed_join.py || exit 1   # T-441/BUG-1469 (CRITICAL class): `ThreadPoolExecutor.__exit__` calls shutdown(wait=True), an UNTIMED join that re-arms the 180 s wall-clock guard, so a lane parks at 0.0% CPU while the engine burns 81% for a reader that is gone. MEASURED 2026-11-14: idle=1110s, engine 81.0% -> 0.8% within seconds of the client dying. The fix exists at ONE call site (stage2_extract.py#_thread_pool_nowait); this rail refuses the NEXT fan-out while the 12 known ones are declared debt in config/untimed_join.yaml and may only shrink
    python3 pipeline/status.py
    python3 pipeline/status.py --selftest || exit 1   # BUG-1397/BUG-1398 (2026-11-11): the DASHBOARD's own known answers, because the two numbers a person reads first were BOTH wrong while every rail stayed green - "Books: 1709" was 1,364 .md OUTPUTS plus 345 INPUTS that share one folder, and the funnel's join let an .md REPROCESS record stand in for a source conversion, masking 809 of the 1,140 sources that were never converted. The controls pin the join's discriminator, the record partition (425 conversion + 940 reprocess = the checkpoint's 1,365 lines), the box's exact width, and that a measured reading SURVIVES the renderer - the shipped box printed "verified 6591" as "verified 6"
    python3 pipeline/integrity_check.py --quick
    python3 scripts/audit_flag_consumers.py || exit 1
    python3 scripts/check_commit_scope_guard.py --selftest || exit 1   # BUG-773/D-2933 rule V controls (D-3036: the red loop this bug owed)
    python3 scripts/check_commit_scope_guard.py || exit 1   # BUG-773: the declared rule holds on the route that WILL run - knob AND branch
    python3 scripts/goose_profile.py --selftest || exit 1   # T-186/D-3056: extension RESIDENCY policy controls (extension rot)
    python3 scripts/goose_profile.py --check || [ $? -eq 2 ]   # T-186: policy vs live state - 2 = owner-owed (resident against policy), LOUD not fatal
    python3 scripts/measure_extension_cost.py --selftest || exit 1   # T-186: the cost measurement own arithmetic
    python3 scripts/check_measurement_baselines.py --selftest || exit 1   # T-127/D-3361: the TRIPLE's own known-answer controls, BOTH directions - the arithmetic (9:1 -> 0.9, a tie DECLARED lexicographically, blanks are abstentions), the token rule (a name with `recall` is accuracy-class, a declared EXEMPT name wins over its token, an ordinary counter is never asked), and the refusals (no baseline, no ceiling, a baseline with no POPULATION = D274c's defect, a value AT its baseline) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_measurement_baselines.py || exit 1   # T-127/D-3361: AN ACCURACY IS A TRIPLE. Every accuracy-class record in governance/METRICS.jsonl carries a baseline with a named POPULATION and a ceiling with a named kind; every declared rail RESOLVES and has been published. A value AT its constant-answer baseline is RED (D-343: the system IS the constant), and a value that REACHES a `by_construction` ceiling is a NOTE, never a fault - it is a finding about the RULER (MEASURED 2026-11-06: the T-101 ruler reads baseline 0.114 | served 1.000 | ceiling 1.000 by construction, so it is a regression guard and the improvement instrument is T-116)
    python3 scripts/verify_anchor_manifest.py || exit 1
    python3 scripts/verify_split_manifest.py --selftest || exit 1   # D-2733: golden/eval split leakage rail controls (BUG-492)
    python3 scripts/verify_split_manifest.py || exit 1   # D-2733/BUG-603: a golden id re-entering eval FAILS (208->162 invariant)
    python3 scripts/verify_source_identity.py --selftest || exit 1   # D-2734/BUG-289: canonical source_id controls — a control nothing runs is a comment (BUG-492)
    python3 scripts/verify_source_identity.py || exit 1   # D-2734/BUG-289: source_diversity counts canonical source_ids, NOT filenames (20+ duplicate-book-source fix must hold)
    python3 scripts/detect_title_renames.py --selftest || exit 1   # D-2735: near-duplicate detector controls (a control nothing runs is a comment, BUG-492)
    python3 scripts/detect_title_renames.py || exit 1   # D-2735: READ-ONLY candidate report — surfaces near-dup pairs for OWNER gating, never auto-merge
    python3 scripts/detect_same_work_content.py --selftest || exit 1   # D-2737: full-text content dedup controls (a control nothing runs is a comment, BUG-492); LIVE scan is opt-in (--report, ~2min)
    python3 scripts/gate_duplicate_candidates.py --selftest || exit 1   # D-2738: owner-gate ledger generator controls (a control nothing runs is a comment, BUG-492)
    python3 scripts/verify_duplicate_gate.py --selftest || exit 1   # D-2738: fail-closed dedup-gate rail controls (BUG-492)
    python3 scripts/verify_duplicate_gate.py || exit 1   # D-2738: owner-gate ledger structural check — never auto-merge; --gate is POST-RUN apply only
    python3 scripts/check_ingest_identity_gate.py --selftest || exit 1   # D-2997/BUG-781: the INGEST DOOR's known-answer controls (the delta rule, a byte twin under a new name, an undeclared ledger verdict, a blind door, and — D-3040/T-130 option B — the DECLARED canonical lookup, its precedence, the cascade rule that must use the same resolution, and the refusals that keep an accepted debt a WORD rather than a default) — a control nothing runs is a comment (BUG-492)
    python3 scripts/check_ingest_identity_gate.py || [ $? -eq 2 ]   # D-2997/BUG-781: the identity the INGEST PATH never read — the D-2738 ledger held 59 adjudicable pairs, `adjudicated: 0`, from 2026-09-30 while BUG-780 measured the cost (530 rows certified by ONE voice under TWO names, 369 served). 2 = OWNER-OWED (a pair with no owner word; a name-defect class DECLARED owner_owed), loud NOT fatal (BUG-457). D-3040/T-130 option B and T-173/D-3043: every counted name class is DECLARED — printed, counted, with its row and its owner word — so no class is an rc 2 trigger unless the register says so. The SAME rc REFUSES at the ingest step — a DECLARED difference (config/ingest_identity_gate.yaml#door.ingest_reading), which is why the two readings are two declared lines and not one. MEASURED 2026-10-16: accepting the 459-stem marker class made the ingest reading rc 0 (0 delta candidates pending), and BUG-851 records the conflation that made that move invisible
    python3 scripts/check_agent_surface.py --selftest || exit 1   # T-169/BUG-845/D-3042: the ADAPTER SURFACE's known-answer controls, both directions (an undeclared client binding OUTSIDE the declared roots is a fault, the same binding INSIDE an adapter root is not, a declared site that owes a remedy is loud and not fatal, an owed site with no named row is a fault, a site class outside the declared vocabulary is a fault, a declared site that no longer carries a shape is a fault, a declared site that does not exist is a fault, an owed site naming a row that does not exist is a fault, the register may not grow past its shrink-only ceiling, a site declared owed whose shape lives only in PROSE is a fault and a site declared a citation whose CODE carries the shape is a fault (the class is MEASURED, D-3046), a portable artifact naming a client is a fault, a declared glob matching no file is a fault, an external root written inside the repo is a fault, an in-repo root that does not resolve is a fault, a cited decision the register does not carry is a fault, a journal reader that names no home is a fault, and an absent required key is FATAL rather than defaulted) — a control nothing runs is a comment (BUG-492)
    python3 scripts/check_agent_surface.py || [ $? -eq 2 ]   # T-169/BUG-845: the adapter surface's live reading. 2 = LOUD (a DECLARED site owes a remedy — MEASURED 2026-10-16: NONE, after the three hand-bound couplings were routed, T-175/D-3046), never fatal (BUG-457); 1 = an undeclared client binding in code, a stale declaration, a root that does not resolve, or an absent required key, and that IS fatal. It reads ONE home (config/agent_surface.yaml) and the two registers, and it writes nothing
    python3 scripts/check_bug_recall.py --selftest || exit 1   # D-3047: THE REGISTER'S RECALL - its known-answer controls on a FIXTURE register (a closed finding that names no trace reads UNTRACED and one that names a control or a ruling does not, a finding at or above the declared heading-event threshold reads CHRONIC and one below it does not, a named artifact that does not RESOLVE is reported and never counted as a trace (D-3034), a named ruling the declared home does not carry is reported, a citation to a sibling the register lacks is reported, recall names the finding that shares a reference and never a stranger, recall joins a cited artifact to the capability that declares it OWNS, a debt above its declared ceiling is LOUD and NOT fatal, an absent declaration key is FATAL and never defaulted, the reader names no declared path/pattern/threshold/ceiling of its own (proved by reading its own bytes, C12), a census face that disagrees with the register's own fold is FATAL and a matching one is not, a reference cited by more findings than the declared ceiling is EXCLUDED as common substrate AND counted, a finding related only by a sibling citation is not a neighbour, and a neighbour sharing fewer references than the declared minimum is not a relation) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_bug_recall.py || [ $? -eq 2 ]   # D-3047: the register's live recall - 0 every reading within its declared ceiling | 2 a class ABOVE it (DEBT: closed findings that left no trace, findings that have absorbed N amendments without closing, cited references that resolve against nothing), loud NOT fatal (BUG-457) so the ladder keeps running and the debt gets a row. It reads the register, the census face, the ruling home and the capability registry, folds headings through the ONE declared parser (D-2646, never a second implementation), and WRITES NOTHING: `--recall BUG-NNN` is the RETRIEVE step - the neighbours, the rulings it cites that resolve, and the rails that own what it names
    python3 scripts/census_source_names.py --brief || [ $? -eq 2 ]   # T-180/D-3049: THE NOTIFY, in ONE LINE, on every health run - the arrival pens and their oldest file, the misplaced count inside the declared roots, and the folders the declaration does not cover. It walks the owner library (MEASURED 2026-10-16: about 1 s for 2,530 files plus 1,741 in the pens), it MOVES NOTHING, and rc 2 is the owner-owed reading rather than a fault (BUG-457), which is why it carries the tri-state guard rather than the fatal one
    python3 scripts/census_source_names.py --selftest || exit 1   # D-3045/BUG-861: the SOURCE-LIBRARY reader's known-answer controls - a mirror-marker name is counted in the marker class and a truncated name is not, an unreadable root is FATAL and never a zero, a name the cache resolves is counted as ingest-coupled, the reader names no root path of its own (C12), a work in two homes with DIFFERENT bytes of the SAME kind is DRIFT while one in two CONTAINERS is not, a work in one home only is never drift, one work as two files of one kind is counted (that is what a topic COPY creates), and drift ABOVE the declared shrink-only ceiling is FATAL while a reading within it is loud and NOT fatal (BUG-457) - MEASURED 2026-10-16: these controls ran in NO ladder line until now, which is BUG-492 in the smallest possible form
    python3 scripts/plan_admission.py --brief || [ $? -eq 2 ]   # T-181/D-3051: THE ADMISSION NOTIFY, ONE line, on every health run: how many works in the declared kind roots the pipeline has never seen by the DOOR's own key, how many are admission candidates, and every refusal class with its count. It resolves the declaration's own homes (config/ingest_identity_gate.yaml#source_library.roots[].admits_to) and MOVES NOTHING; rc 2 is the owner-owed reading (rows waiting for the owner's word), loud never fatal (BUG-457). MEASURED 2026-10-16, first live run: 2,811 files, 1,697 seen, 1,114 never seen in 1,029 keys, 244 candidates, 870 refused (name repair first 188, container no stage reads 9, no declared corpus home 621, not in its kind folder 52)
    python3 scripts/container_alert.py --brief || [ $? -eq 2 ]   # D-3075: THE CONTAINER NOTIFY, ONE line, on every health run - how many arrivals were PROBED, how many are DAMAGED (with the declared defect vocabulary) and how many are still ARRIVING, across the declared kind roots AND the declared arrival pens, because a half-downloaded book sits in the inbox for days before it is ever a plan row and the plan only walks the roots. It uses the DOOR'S OWN probe (pipeline/container_integrity.py, read from ingest_identity_gate.yaml#admission.container_integrity - never restated), it MOVES NOTHING and WRITES NOTHING, and rc 2 is the owner-owed reading, loud never fatal (BUG-457). `just admit-alert` names each damaged file with its defect and its remedy
    python3 scripts/container_alert.py --selftest || exit 1   # D-3075: the ALERT's known-answer controls on a FIXTURE tree - a readable container is READABLE; a truncated container OLDER than the declared settle window is DAMAGED with its defect named; the SAME BYTES younger than the window are ARRIVING (a transfer may be running) and never DAMAGED; an in-flight suffix is ARRIVING without being probed at all; the reading moves nothing and writes nothing; and rc is owner-owed while anything is damaged or arriving - the ARRIVING/DAMAGED split is the whole value of this reading, so it is proved on bytes rather than asserted (a control nothing runs is a comment, BUG-492)
    python3 scripts/plan_admission.py --selftest || exit 1   # T-181/D-3051: the ADMISSION PLAN's known-answer controls - a work the corpus holds by key is not a candidate while a work only an ingest record names is SEEN, a never-seen work is a candidate with a DERIVED target below the corpus home, a container no stage reads and a root with no declared corpus home and a file out of its kind folder are each REFUSED and COUNTED, a defective name is refused as repair-first, an absent root and an absent declaration key and an unresolvable corpus home are FATAL and never a zero (D-795), an axis outside the declared vocabulary is FATAL and a home whose axis is NOT the kind is never refused for its folder, the declared containers EQUAL the conversion stage's own constant, the key IS the door's own key, a bare run writes NOTHING (proved by reading its own bytes) and the reader names no path of its own (C12), and the ONE-line brief carries the reading's own numbers (a control nothing runs is a comment, BUG-492)
    python3 scripts/apply_admission.py --selftest || exit 1   # T-183/D-3068: THE ADMIT APPLIER's known-answer controls on a FIXTURE tree (no library file and no receipt of the owner's is touched) - a signature whose plan digest does not match is FATAL, a row a listed signature names and the plan does not hold is FATAL, a dry run writes NO file and NO receipt, a defective name is refused through the WRITER even when the plan carries it, an applied row copies the bytes and KEEPS the source, a target a receipt accounts for is already_applied while an UNEXPLAINED target is refused and its bytes survive, a source whose bytes changed is refused, a target outside the corpus home is FATAL, the conversion command names S0 and the row's OWN path, and the receipt carries source/target/key/digests/commit (D-3036: an act that leaves no trace did not happen)
    python3 scripts/plan_source_rename.py --selftest || exit 1   # T-176/D-3048: the OWNER-LANE RENAME PLAN's known-answer controls - a marker-named file carrying author/title/year of its own is planned in the owner's format, a name the cache resolves is REFUSED as the T-172 cascade, a file with no author or no title in any declared source is refused and never named from its filename, an author that is a tool or a scanner is refused, a proposed name already taken is refused, a kind with no declared metadata source is refused by name, an absent year omits the segment and is counted, a bare run writes NOTHING (the single write call site sits behind --plan, proved by reading its own bytes), the sanitiser decodes an entity and trims a dangling separator, the planner names no path/template/pattern of its own (C12), and its FREE/COUPLED split equals the census reader's over the same library (a control nothing runs is a comment, BUG-492)
    python3 scripts/normalise_corpus_names.py --selftest || exit 1   # T-130 (owner word 2026-10-15): the CORPUS-NAME rename's controls - the whitespace transform must leave the DOOR's own _key() IDENTICAL, a rename onto an existing file is refused, a rename that changed one byte is rolled back, a CONTENT reference inside a derived artifact is counted (a filename-only census read a false green - BUG-798), and an untouched cache record must never be reformatted (D-2642)
    python3 scripts/normalise_corpus_names.py --census || [ $? -eq 2 ]   # T-130: the standing corpus-name debt + the CASCADE census. 2 = OWNER-OWED, loud not fatal (BUG-457). MEASURED 2026-10-15: 37 stems, each referenced ~80 times INSIDE 13 derived run-receipt artifacts (2,952 content refs; the parquet export alone holds 2,419), so the approved rename REFUSES to apply until it rides a re-ingest - a rename that leaves a dangling reference is a cascade (BUG-800)
    python3 scripts/owner_marks.py --selftest || exit 1
    python3 pipeline/harness_contract.py --selftest || exit 1   # T-132/D-3000: the harness context contract must BIND, not merely be declared - MEASURED 2026-10-15 the probe still read the trigger and the cap 'from default' while config/agent_context.yaml#ratified declared them, because a YAML declaration is not an environment variable; the module restates no declared value (C12)
    python3 pipeline/harness_contract.py --check || [ $? -eq 2 ]   # T-132: the contract's ONE reading of the RUNNING env. 2 = OWNER-OWED (unbound: the harness will use its own cloud price-tier defaults) - loud, NOT fatal (BUG-457); 1 = an env value CONTRADICTS the declaration, which is a drift and IS fatal
    python3 pipeline/harness_env.py --selftest || exit 1   # T-132/D-3003: the declared contract must have a working EXECUTOR, not only a reader - a declaration that never reaches the environment is a comment; T-175/D-3046 adds the READER for the names a pipeline WORKER must not inherit (config/agent_context.yaml#worker_env.strip), which is the declaration pipeline/parallel.py now reads instead of two literal client names
    python3 pipeline/harness_env.py --check || [ $? -eq 2 ]   # T-132: 2 = OWNER-OWED (the harness was started outside the executor); 1 = an env value CONTRADICTS the declaration and that is fatal
    python3 pipeline/delegation_economy.py --selftest || exit 1   # D-3023: the economy instrument's known-answer controls (local-only ledger, a cloud row over the ceiling, an absent ledger read as UNMEASURED and never as zero, a local model whose NAME carries a cloud marker still reading LOCAL, an unrecognised model joining neither tier, a row with no cost counted as UNKNOWN, a ratio below the declared floor reading INCONCLUSIVE, a ledger missing a declared column FATAL, and the module naming no ceiling of its own - proved by reading its own bytes, C12; and the BUG-1171 burn controls: a rate over the ACTIVE span not the idle-diluted one, a row before the window contributing nothing, ONE dated row UNMEASURED and never a zero rate, an undated row reported and never smuggled in, a stale/absent/undated BALANCE UNVERIFIED and never a pass, a runway below the declared floor a BREACH naming both numbers, a measured ZERO reading NO-COST rather than an absence, WHICH session carries the cost (with a row carrying none landing in a NAMED bucket, never dropped), the shipped ledger+capacity join exercised as one call, and the burn window naming no value of its own) - a control nothing runs is a comment (BUG-492)
    python3 pipeline/delegation_economy.py --check || [ $? -eq 2 ]   # D-3023/BUG-832: a cloud token is an ESCALATION, so the lifetime ceilings are SHRINK-ONLY. 1 = a ceiling is EXCEEDED (the only fatal reading: route the work to T0/T1, or the OWNER raises the ceiling with a reason); 2 = UNMEASURED, loud, NOT fatal (BUG-457)
    python3 pipeline/model_store_census.py --selftest || exit 1   # D-3033/BUG-838 + T-142/D-3034: the census's known-answer controls - the partition's DOMAIN is DECLARED and read, so a dataset repo and the store's own machinery can never reach ORPHAN (the only class a deletion may come from, D-3004(3)); an entry of no declared kind is a FAULT; a SENTENCE that mentions a model does NOT declare it while a value that IS the reference does (BUG-840); a path that does not resolve is not a claim (D-405); the reader's own file cannot declare a byte; a same-name copy is offered ONLY when its WEIGHTS are proved the same BY CONTENT and the files that differ are NAMED (T-167/BUG-843 - an inventory equality a hub snapshot can never reach was calling a byte-identical copy unique); LIVE needs its own subject, so a namesake served from elsewhere is not these bytes (BUG-841); the deletion floor is READ, never restated (D-3018); and measure_twice is proved to flag a moving store and not a still one (BUG-807) - a control nothing runs is a comment (BUG-492)
    python3 pipeline/model_store_sweep.py --selftest || exit 1   # T-167/D-3035: the ROUTE's known-answer controls - a batch with no owner word is refused, a word naming no record is refused, a receipt that exists is never overwritten, a receipt path no declaration owns is refused with the line to add, a NAME that is not a symlink is refused rather than followed, absent bytes are refused rather than claimed, ONE differing weight digest refuses the WHOLE batch, a valid batch removes the NAME before the BYTES and leaves the twin intact, and a declared order or copy policy this reader cannot honour is FATAL (a control nothing runs is a comment, BUG-492)
    python3 pipeline/model_store_sweep.py --plan || [ $? -eq 2 ]   # T-167/D-3035: the live reading - 0 nothing owed | 2 bytes an owner must dispose of (a PROVED redundant copy or a candidate above the floor). It PROPOSES and never deletes (R-D410); the act is --apply --owner-word <D-id> and it writes a receipt
    python3 pipeline/model_store_census.py || [ $? -eq 2 ]   # BUG-804/808/838: 2 = bytes only an owner disposes of (a candidate ABOVE config/engine.yaml#model_store.deletion_floor_bytes, D-3018) or an engine entry whose target is ABSENT; 1 = a FAULT (a hub entry of no declared kind); the census PROPOSES and never deletes (R-D410)
    python3 scripts/delegate_journal.py --selftest || exit 1   # T-168/BUG-844/D-3036: the DELEGATED-RUN TRACE's known-answer controls - a row with no purpose, no model or no budget is refused; a claim that resolves OUTSIDE the tree is refused; a claim ANOTHER OPEN RUN holds (by equality or by CONTAINMENT) is refused before either runs (C21/C23); a reused run id is refused; an end with no start, a second end and an undeclared state word are refused; a 'done' whose artifact is ABSENT is REFUSED and the row STAYS OPEN, so a false success has no home in the file; and the reader's own decisions - a fault outranks a budget, 90s past a 60s budget reads OVERDUE, a line that is not a row is a fault and not a shorter history (C16) - a control nothing runs is a comment (BUG-492)
    python3 scripts/delegate_journal.py status || [ $? -eq 2 ]   # T-168/BUG-844: the live reading - 0 nothing is open | 1 a JOURNAL FAULT (an unreadable line, a duplicate start, an end with no start) | 2 an OPEN run past its DECLARED budget, OWNER-OWED, loud and NOT fatal (BUG-457). MEASURED 2026-10-16: three delegates were reported cancelled, ONE had already written its artifact (6,573 B) and NOTHING ON DISK distinguished it from the two that had written nothing - a stall, a kill and a success were one observation to every later reader, which made the standing delegation rule unverifiable
    python3 scripts/delegate_journal.py coverage || [ $? -eq 2 ]   # BUG-1331/T-358: the reading the journal could not take about ITSELF - 0 every delegated session after the declared epoch either declared itself or is named legacy debt | 1 a delegated ACT WITH NO BEGINNING (a sub_agent session born and never journaled) | 2 CANNOT MEASURE (the store is absent, or scan_depth no longer reaches the epoch, which is loud-not-fatal BUG-457 rather than a green light over rows nobody looked at)
    python3 pipeline/engine_boot_report.py || [ $? -eq 2 ]   # BUG-802: the $0 engine's survival - the ladder REPORTS the engine's own state (and whether a boot agent exists) instead of discovering it as a per-request failure hours later. 2 = OWNER-OWED (engine down, or nothing starts it after a reboot)
    python3 scripts/ingest_relabel_rulings.py --selftest || exit 1   # BUG-785: the T-117 READER's known-answer controls (a word outside the DECLARED vocabulary, a CORRECT with no home, a home no taxonomy canonical declares, an inert owner_canonical on a non-CORRECT row, the write keyed by unit_key and never by the ordinal, an applied receipt surviving a re-ingest, and the declared vocabulary staying a SUBSET of the applier's ACTIONS) — a control nothing runs is a comment (BUG-492)   # BUG-782: the OWNER-WORD INTAKE's known-answer controls (an unknown word, an unsigned tier, a withheld word, a transitivity conflict, a stale sheet, a dropped owner word, an unparseable predicate, a stale pair object) — a control nothing runs is a comment (BUG-492)
    python3 scripts/owner_marks.py --check || [ $? -eq 2 ]   # BUG-782: the owner lane's ONE reading — 2 = words still OWED (loud, NOT fatal, BUG-457); 1 = the words CONTRADICT each other or a sheet out of phase with its own measurement (the 42-vs-37 class). Fatal, because a resolved contradiction is a minted label (D-2898)
    python3 scripts/agent_context_probe.py --selftest || exit 1   # T-132/D-3000: the AGENT CONTEXT PROBE's known-answer controls (the trigger is the EARLIER of the percentage and the cap, a served window below the declaration is a TRUNCATION RISK, the reverse is a WASTED WINDOW, a model with no served window is UNVERIFIABLE, the route is the most capable class the window satisfies, a cache field that carries no value is UNKNOWN and never a measured zero (D-2957), the PREFILL BILL refuses a model that cannot pay for the working set, the working set is divided and never the window, a measured cache failure reads as DISPROVEN and never as unknown, a prompt size that was ESTIMATED is refused as a measurement (BUG-794), and the report path names no path, host or baseline number of its own — proved by reading its own bytes, C12) — a control nothing runs is a comment (BUG-492)
    python3 scripts/agent_context_probe.py --prefix-audit || exit 1   # T-132: the PIPELINE's amortisation precondition — every stage's system prefix must be a byte-stable module constant, because (MEASURED 2026-10-14) nothing reuses a prefix on this machine, so a stable prefix is the ONLY thing that can be amortised by packing requests. A prefix built per call is unique per call and no amount of batching can pay for it
    python3 scripts/agent_context_probe.py || [ $? -eq 2 ]   # T-132/D-3000: the HARNESS CONTEXT CONTRACT's live reading. 2 = a declared fault that is OWNER-OWED (a model the harness DECLARES and the server does not serve, or a window the server serves and no declaration names), loud NOT fatal (BUG-457). MEASURED 2026-10-14: six such drifts, and the local agent-loop trigger resolving to 80% of a 32768-token window on hardware that already serves 262144 to two other models
    python3 scripts/check_harness_homes.py --selftest || exit 1   # T-157/D-3044: the HARNESS HOMES' known-answer controls (a matching home reads BOUND; a reversal reads CONFLICT and NAMES the decision and row that own it; a fact with no declared expectation is WAITING-ON-A-HUMAN-WORD; an absent home, an absent key and an unresolvable pointer are FATAL and never BOUND — D-795; and the rail names no home path, key or provider of its own — proved by reading its own bytes, C12) — a control nothing runs is a comment (BUG-492)
    python3 scripts/check_harness_homes.py || [ $? -eq 2 ]   # T-157/D-3044: the harness homes a DECISION names, read back. 2 = CONFLICT (the home says something else: the D-295/BUG-243 reversal) or WAITING-ON-A-HUMAN-WORD, loud NOT fatal (BUG-457); 1 = a home or key that cannot be read. MEASURED 2026-10-16: before the binding this line read rc 2 on TWO facts (active_provider and the model pin) and printed the engine's own counter standing still at 594833 through a headless run; after `agent/adapters/goose/apply_provider_flip.py --apply-flip` all three facts read BOUND, rc 0, and the SAME run moved the counter 594833 -> 594835 — the everyday path no longer leaves the machine (T-174/BUG-849). RE-MEASURED 2026-10-17: this line read rc 2 AGAIN (active_provider back to custom_deepseek, no backup beside the home carrying the flipped value), so a governed write to the owner home does not survive whatever rewrites it - BUG-877; ONE --apply-flip restored 5/5 BOUND
    python3 agent/adapters/goose/apply_provider_flip.py --selftest || exit 1   # T-175/BUG-850: the harness-home WRITER's known-answer controls (an already-applied edit is NOT drift — the fault measured 2026-10-16, when the writer refused a home that was already in the state it produces; an ambiguous anchor and a file in neither state refuse the write; the backup precedes the first byte; a rollback restores it; the written home is READ BACK and the assignment must be in effect — D-3034; and the writer restates no provider or model name, proved against the LIVE declarations by reading its own bytes, C12) — a control nothing runs is a comment (BUG-492)
    python3 scripts/consolidate_anchor4_context.py --check || exit 1
    python3 scripts/check_import_contract.py --selftest || exit 1   # T-360: the IMPORT GRAPH's known-answer controls over SYNTHETIC sources - a first-party import ABOVE a module-level bootstrap is FOUND while the same import above a FUNCTION-level mutation is NOT (the 52-hit version of this rule would judge 47 legitimate lazy path fixes as offenders, D-3273), a bare import of a SIBLING above the bootstrap is FOUND, a pipeline module may import the shared LIBRARY and may not import a RAIL, and a stale exemption fails in BOTH directions - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_import_contract.py || exit 1   # T-360: the two invariants the sys.path bugs actually violated (BUG-1128 launch shape, BUG-1349 package import above the bootstrap, BUG-1359 ROOT appended inside one reader), which C11 cannot see because it asks whether an import RESOLVES and not whether it resolved to the right LAYER at the right MOMENT. Debt is declared as IDENTITIES and is SHRINK-ONLY: a new offender is RED and an exemption with nothing behind it is RED (an exemption that outlives its offender is permission for the next one). MEASURED 2026-11-09: 2 layer inversions and 4 boot-order imports, all declared
    python3 scripts/check_graph_edge_classes.py || exit 1   # BUG-1356/D-3393: the READER of the edge-class DECLARATION, which was written as the remedy for a declaration with no reader and then invoked by NOTHING - the class the remedy answers one level down (BUG-492). MEASURED 2026-11-09: 20 s against the store, and it can only red when a declared class DISAGREES with what the store holds, so its remedy (edit the declaration) is reachable from the red (D-3273). It answers in BOTH directions: a class declared POPULATED that the store leaves empty is an optimistic declaration, and a class declared ABSENT that a producer has begun to populate is a stale one
    python3 scripts/check_depth_menu.py || exit 1
    python3 scripts/menu_axis_hashes.py --check || exit 1   # the answer-space pin must not be STALE (D-371/BUG-453)
    python3 scripts/validate_depth_domain_contract.py --gate-if-active || [ $? -eq 2 ]   # 2 = owner-owed: loud, NOT fatal (BUG-457)
    python3 scripts/check_human_instruments.py || exit 1
    python3 scripts/check_instrument_cohorts.py governance/ANCHOR4_DEPTH_BLIND_SHEET_20260923.csv || exit 1
    python3 scripts/check_existence_negatives.py || exit 1
    python3 scripts/check_buglog_coverage.py --selftest || exit 1   # BUG-570/BUG-492: the buglog BLOAT rail's own controls - a byte-identical COPY must fire and two DIFFERENT blocks must not
    python3 scripts/check_buglog_coverage.py || exit 1   # BUG-570: no block may be a byte-identical copy of another (the earlier 'not identical' refusal compared an occurrence to EOF - length-dependent, always unequal)
    python3 scripts/check_prompt_injection.py || exit 1   # BUG-159/D-3380: the CONTAMINATION CANARY the 2026-08-21 body deferred, deterministic half only (0 model calls, ~0.4s); `--live` runs the five arms against the local engine and is ON DEMAND, because the ladder must not depend on a served model. SIX CONTROLS AS OF 2026-11-07, WHEN THE PREPARATION LANDED: the old tripwire (the passage reaches the model with no boundary, invisible codepoints and all) DID go red and is now INVERTED into the state that must hold from here - the passage is PREPARED (sanitised, cut at the declared budget, both counted on a MeasuredPrompt) and still claims NO boundary, so a revert and an un-measured fence each turn it red; a VISIBLE directive surviving the preparation is asserted and EXPECTED TO KEEP PASSING, because that is why the class stays open as BUG-1343; and a missing budget cell is refused, never defaulted (C12). The red that this line was written to produce has now been produced and consumed - it is a regression from here on
    python3 scripts/r5_review_gate.py --selftest || exit 1   # D-2962/BUG-738: the R5 code-review gate's known-answer controls (a TRUNCATED file MUST fail the syntax layer, scripts/* MUST resolve to a declared tier, the Qwen-lineage model MUST stay declared not-a-candidate) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_r5_verdicts.py --selftest || exit 1   # BUG-1106 (option a): the R5 COMMIT RAIL's controls - a staged deep-tier file must carry the DECLARED deep reviewer's APPROVE (verdict exists, not re-derived), an oversized deep-tier file is REFUSED with the T-221 remedy, and a fast-tier APPROVE never launders into a deep-tier pass (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_r5_verdicts_controls.py || exit 1   # T-463: the SAME 83 controls through the module's OWN entry point, and it is not a duplicate line - the two paths differ in exactly the place that broke. `--selftest` above HANDS the running rail in (`sys.modules[__name__]`), so the controls drive `__main__`; this line reaches the LAZY FALLBACK (`_rail()`), which imports the subject dotted and is the only path where a second copy could be built unnoticed. MEASURED 2026-11-16: without the hand-in the rail loaded twice (-X importtime named both, ids 4312454048 / 4319282176) and all 82 controls certified the COPY; control 83 now fails and names `A SECOND COPY` if it returns
    python3 scripts/gov_close.py --selftest || exit 1   # T-465: the governed act SEQUENCE, which until now lived only in the habit of whoever was driving (~6 invocations = 25-30% of every act's tool calls, and the ORDER is what protects gov_sync-after-bug_status, add-after-gov_sync, backup-before-add). Controls drive the one pure decision with a fake runner and assert the CALL LOG, not just the return: a red third step must leave exactly three entries, a red first step must leave one, and stop_after must run nothing past it. A sequencer that keeps going after a refusal is the one failure this rail exists to prevent, so a control that only checked the return code would miss it
    python3 scripts/gov_close.py --dry-run || exit 1   # T-465: the LIVE reading - every declared step resolves to an argv, in the declared order, with {python} read from config/pipeline_config.yaml#run.python_bin (never PATH) and no placeholder left unresolved. 0 model calls, runs NOTHING, writes nothing. It is a ladder rail and not a commit-boundary one: the sequence ENDS in a commit, so it can never be part of one
    python3 scripts/check_r5_verdicts.py --census || exit 1   # T-320/BUG-1185: the OTHER end of the same rail - `--staged` judges only what it is given, so an uncommittable writer stays green until somebody stages it. `--census` reads EVERY declared writer (artifact_ownership writer_of_record + decisions_policy routes), keeps the DEEP-tier ones, and compares TRACKED size at HEAD to tiers.deep.max_source_chars, GREEN on the pre-existing shrink-only debt (pipeline/stage4_merge.py) and RED the moment a NEW writer crosses the cap. Zero model calls; it names T-221's split, never a cap raise   [comment re-attached 2026-11-16: it had drifted onto the r5_width_reading line below, a declaration pointing at the wrong subject]
    python3 scripts/check_record_promise.py --selftest || exit 1   # T-459/D-3529: the three record-and-provenance shapes the seated reviewer is MEASURED blind to (BUG-1537: 0/12 authored-seeded vs 3/12 buglog-reconstruction, all three approved with EMPTY concerns). Its controls ARE that answer key: all 48 gold items plus a synthetic positive and negative per rule plus an absent-config refusal, so the rail and the bench cannot disagree about what these three defects are - and MEASURED 2026-11-16 the first two drafts fired on 191 and then 23 live sites, so the narrowing is a measurement and not a preference
    python3 scripts/check_record_promise.py || exit 1   # T-459: the live reading over pipeline/, scripts/ and tools/ (3 rules, 0 model calls, writes nothing). MEASURED 2026-11-16: 0 sites over 799 modules - this is a REGRESSION GUARD, not a cleanup, and a green line here is not evidence that the tree was repaired
    python3 scripts/check_file_modes.py --selftest || exit 1   # T-460/BUG-1540: the DISK mode of a tracked path, which git cannot carry (it records ONE bit). Its controls build their own git fixture and assert BOTH arms - a clean fixture reads 0, a 0600 file names NARROWER, a 100755 file chmod'd 0644 names LOST THE EXEC BIT - plus a WIDER arm so the three labels are not one bucket, and exit 2 on an absent or unquoted cell
    python3 scripts/check_file_modes.py || exit 1   # T-460: the live reading over git ls-files -s (0 model calls, writes nothing). BASELINE 0, because the 932-file backlog was restored to the index mode on 2026-11-16 - so a non-zero line here NAMES THE WRITER, and 137 modules still create a 0600 temp themselves (only 8 of the 145 temp-then-replace modules go through write_guard)
    python3 scripts/check_review_class.py --selftest || exit 1   # T-461/BUG-1543: the REVIEW CLASS of a deep-tier file, which no rail could see. Controls drive the ONE pure decision (class_verdict) at six known answers: an over-cap file declared NOWHERE is rc 1 and named; the same path declared `cause: cap` is rc 0; the same path in writer_census debt ONLY is rc 0 (one fact, two homes - the census RECONCILES them instead of demanding a duplicate); a `cause: cap` entry whose file came back under the cap is a NOTE not a fault (a rail never punishes a repair) and so is debt that shrank; and an EMPTY population stays green, because the rail must not go red on nothing
    python3 scripts/check_review_class.py || exit 1   # T-461: the live census over 833 deep-tier tracked file(s), 0 model calls, writes nothing. MEASURED 2026-11-16: 3 over the 100,000 cap (pipeline/stage4_merge.py 156,616 via writer_census debt; tools/model_eval_suite.py 110,344 and scripts/lib/write_guard.py 104,112 newly declared `cause: cap`) and FOUR MORE within 4 KB of it (pipeline/subagent_fanout.py 99,663, scripts/check_free_tier_delegate.py 99,595, pipeline/stage2_extract.py 99,142, scripts/apply_admission.py 98,874) - which is why this is a census and not a one-off list: the class is about to grow
    python3 scripts/check_depth_enum_guard.py || exit 1   # T-455/BUG-492: MEASURED 2026-11-16 - this rail was GREEN when run by hand and invoked by NOTHING, which is a control that cannot fire. Its subject is the depth enum's one home, fold, count and retry (F2)
    python3 scripts/check_run_pointer.py || exit 1   # T-455/BUG-492: MEASURED 2026-11-16 - GREEN by hand, invoked by NOTHING. Its subject is that the stage pointer names the newest corpus AND the door serves the newest populated run - what the store ADVERTISES equals what it HOLDS (F5)
    python3 scripts/r5_width_reading.py --selftest || exit 1   # BUG-1258/D-3318: the R5 WIDTH's capability claim is DECLARED beside the width and its reader is SEEN to refuse an absent claim, a verdict word outside the three declared ones, a re-test instrument that does not exist and a missing fact - plus the reading instrument's OWN arithmetic (the divisor its first run shipped, a degraded width never counted as concurrency, verdict parity compared PER FILE) - a control nothing runs is a comment (BUG-492)
    python3 scripts/drift_gate.py --selftest || exit 1   # BUG-1137/D-3265: the THIRD-BRAIN gate's own controls - the live registry must RESOLVE every declared suite to a builder through the SAME graders_for path the real run uses, or the gate fails the REAL run while the in-memory controls stay green (a control nothing runs is a comment, BUG-492)
    python3 scripts/restamp_content_type_adjudications.py --selftest || exit 1   # BUG-712/BUG-741/BUG-742: the re-stamp gate's OWN decisions (a MOVED pre-state MUST be refused, a DISPOSITION MUST never be written as a content_type, an undeclared destination MUST fail closed, the authorship sentinel MUST keep --apply closed)
    python3 scripts/restamp_content_type_adjudications.py --check || [ $? -eq 2 ]   # BUG-977: THE STORE CENSUS - the same rule over the WHOLE store instead of over the adjudication map (whose 19 resolved rows could never contain the defect), so a DISPOSITION label in the serving path, a label in NO vocabulary and a DISCARDED (blank) label are all measured, per class, against a shrink-only ceiling. 2 = OWNER-OWED: 10 rows await the owner's ROLE ruling (6 of them SERVED), loud and NOT fatal (BUG-457) so the ladder keeps running; 1 = a class grew past its ceiling. Read-only: --check writes NO receipt, because a health rail that dirties the worktree is judged by the rail that reads it (BUG-563)
    python3 pipeline/stage6_commit.py --selftest || exit 1   # D-2965/BUG-712: the WHOLE write path's leaf-label gate - a BLANK and a DISPOSITION must BOTH be refused BEFORE the DB is touched, every declared ROLE must be admitted, the verdict must follow the DECLARATION (not a constant), and a MISSING declaration must fail closed at load (a control nothing runs is a comment, BUG-492)
    python3 pipeline/integrity_check.py --selftest || exit 1   # BUG-739: C11's OWN classifier, BOTH directions - an undeclared third-party import MUST still be flagged (a rail that accepts everything is not a rail) and the stdlib names it once misread MUST NOT be
    python3 scripts/resolve_route.py --selftest || exit 1   # T-156/D-3024: the ROUTE GRAPH's own controls - a capability must resolve its entrypoint, its check, its receipt and its tier; a declared route whose entrypoint is ABSENT is refused; a lane whose recipe or command is gone is refused, and so is a lane command a GOVERNED recipe also runs (T-164); an open item whose MOVER nobody dispositioned is refused; a stale unrouted declaration is refused; routing debt above its shrink-only ceiling is refused; and the report is byte-stable (BUG-492: a control nothing runs is a comment)
    python3 scripts/resolve_route.py --check || exit 1   # T-156/D-3024: the live graph - every open task and bug ROUTES to a declared capability or carries a DECLARED reason, and the routing debt cannot grow past the ceiling it was measured at
    python3 pipeline/subagent_fanout.py --selftest || exit 1   # T-163/BUG-836: the DELEGATION executor's own controls - an answer's SHAPE is read and not only its LENGTH (a citation list with no finding is NOT an answer; a finding must cite the artefact under review AND state a defect; a finding whose location does not exist is not a finding; a description of what a line DOES is not a finding; the same answer passes ungated and FAILS once a shape is declared; an undeclared shape is refused and never invented; and the MEASURED 2,294-char gemma citation list - the DECLARED frozen control at governance/evidence/BUG836_gemma_citation_list.md, whose 82 citations ALL resolve - still reads as NOT AN ANSWER) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_bug_status.py || exit 1
    python3 scripts/bug_status.py --retake-gate || exit 1   # D-3600: a NEW bug must carry a runnable re-take command, and the legacy residue is a SHRINK-ONLY ceiling seeded at the measured 357 of 365 - the ratio of refutation-acts to fix-acts is the number that decides how fast this system moves (BUG-1618)
    python3 scripts/check_feed_census.py --selftest || exit 1   # BUG-1501/D-3161/D-3509: the FEED CENSUS's own controls - an unsized topic feed MUST be refused, a sized one admitted, a DATE-ONLY stamp must NOT satisfy the count (the bug's own shape: every row of the 44 carried a date), a duplicate xmlUrl refused and a non-topic feed (arXiv RSS) not asked the question at all - a control nothing runs is a comment (BUG-492). MEASURED before the fix: 44 of 51 topic feeds in feed.opml were unsized, so "mined exhaustively" was unfalsifiable for 86% of the file's own topic population
    python3 scripts/check_feed_census.py --check || exit 1   # BUG-1501: the live census - every GitHub topic feed states its population, and the green line states the POPULATION (57/57 of 81 xmlUrl entries) rather than a delta (D-3509). This is `feed.opml`'s FIRST reader: config/capability_registry.yaml records that the artifact is named by fourteen files and read by no Python module, which is why the file could carry its own sizing rule for three months and obey it on 7 of 51 rows

    python3 scripts/check_governance_faces.py --selftest || exit 1   # SEVENTH rail - governance FACES must not contradict the register (BUG-588/D-2692); controls must fire (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_model_claims.py --selftest || exit 1   # D-3151: the REFUSAL REGISTER's own controls - a bare name is not a repo id, a refused_by that resolves to nothing is a fault, a measured verdict with no receipt is a recollection, a verdict outside the instrument's OWN vocabulary is a fault, a repo both refused and served is a contradiction, and NEVER is OWNER-OWED rather than a pass (a control nothing runs is a comment, BUG-492)
    python3 scripts/gov_sync.py --selftest || exit 1   # D-2981/BUG-492/D-2985/D-2986/D-2987: the FACE writer's own controls - 40 named known answers (the block answers + the register schema, the OWNER LANE ordering, the re-cut SCOPE). A STALE block MUST be seen to differ from its re-derivation, and an entry that does not say WHO must move it MUST be refused (C16) - the register's schema validation uses the same function (task_faults), so this is where the rule is SEEN to hold
    python3 scripts/gov_sync.py || exit 1   # D-2981/D-2985: every user-facing face must EQUAL its re-derivation from the registers (derived index block + census restatement lines + session_seed derived fields), and the census re-cut is SCOPED to the live region - history is never rewritten (R-D410)
    python3 scripts/check_governance_faces.py || exit 1   # D-2984/D-2985/D-2986/D-2987: the FOUR CLAIM SURFACES of each face - the declared history region (a live-claim label, a live census marker, a decision ROW, a present-tense "BUG-N is OPEN" assertion are joined to the register, or they declare the moment they speak about), the LIVE region above the marker (one live label, citations that resolve, the OWNER LANE leading), the index HEADINGS between them (a heading that names a state says WHAT it is - a declared hand index, never the authority - and carries no count) and the STATES themselves (every DECLARED state carries a sign the authority renders, and the declared decision buckets PARTITION the register - a state the census counts that no bucket holds is a state the face does not show). Before D-2984, DECISION-LOG listed `| D2622 | ACTIVE |` under "OPEN / PENDING" while the register said RESOLVED; before D-2985 the owner's first screen led with work he could not move; before D-2986 twelve headings claimed a current state inside a region every face declares makes no live claim, two of them restating a drifted count; before D-2987 the authority printed every state as a bare word while the NON-authoritative index carried the colour, and the decisions line summed to 981 of 1114 - and the rail was green on all four
    python3 scripts/check_register_divergence.py --selftest || exit 1   # BUG-571/D-2683: BOTH divergence shapes must be SEEN to fire on synthetic logs (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_register_divergence.py || exit 1
    python3 scripts/check_model_claims.py --check || [ $? -eq 2 ]   # D-3151/D-3038: every REFUSED model resolves to an engine reading - a repo ID plus a probe verdict whose receipt EXISTS and HOLDS that repo, never a sentence (D-3034); 2 = a refusal made on judgement with no reading on file, which is OWNER-OWED and loud rather than silently clean. MEASURED 2026-10-25: the agent said "Flint is not available in oMLX" while R-14 itself said the MLX conversion EXISTS; the owner named flint-OptiQ-4bit and flint-mixed-3-4bit, both real. The 2-second read (pipeline/model_loadability_probe.py) was CHEAPER than the recollection, which is why this rail enforces RESOLUTION and not vigilance
    python3 scripts/check_freeze_window.py --selftest || exit 1   # D-2688: the freeze WINDOW's declared EXIT must be SEEN to fire (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_freeze_window.py || [ $? -eq 2 ]        # D-2688: a freeze is a WINDOW - the parked set is COUNTED and the exit is DECLARED; 2 = OWNER-OWED (exit MET -> close it, or horizon PASSED -> re-rule it), loud NOT fatal (BUG-457)
    python3 scripts/apply_owner_domain_review.py --selftest || exit 1   # BUG-492: the OWNER-RULING applier's known-answer controls (drop-not-anchor, drop-without-ledger, abstention-for-drop, the BUG-679 PARTITION invariant, declared-drop-with-upstream-residue, primary!=domains[0], off-menu-domain, undeclared-sheet-fragment, cross-face divergence) - a control nothing runs is a comment
    python3 scripts/apply_owner_domain_review.py --check || exit 1   # BUG-678/BUG-679: the owner-derived axis authority must be RE-DERIVABLE byte-identically from the pinned owner sheet, and every anchor row must be either axis-bearing or a declared noise_drop (this rail was referenced in the decision log for two rounds and RUN BY NOTHING)
    python3 scripts/apply_owner_domain_review.py --check-faces || [ $? -eq 2 ]   # BUG-682: a ruling that lands in the owner-derived authority but NOT in the face the pipeline reads is an error leak; 2 = measured, SHRINK-ONLY declared ceiling (BUG-457 tri-state, loud NOT fatal)
    python3 scripts/check_anchor_axis_consistency.py --selftest || exit 1   # D-2811/BUG-628: the ANCHOR five-axis propagation control must be SEEN to fire (a control nothing runs is a comment, BUG-492)
    python3 scripts/apply_anchor_axis_authority.py --selftest || exit 1   # D-2812/BUG-628: the authority PROPAGATOR must be SEEN to fire before it rewrites an artifact (BUG-492)
    python3 scripts/check_anchor_axis_consistency.py || [ $? -eq 2 ]        # D-2811/BUG-628: every ANCHOR consumer must agree with the ONE declared authority per axis; 2 = declared owner-owed debt, ceiling SHRINK-ONLY (BUG-457)
    python3 scripts/lib/write_guard.py --selftest || exit 1
    python3 scripts/lib/yaml_guard.py --selftest || exit 1       # D-2648 controls: a guard whose controls nothing runs is a comment (BUG-492)
    python3 scripts/lib/yaml_guard.py --check || [ $? -eq 2 ]    # BUG-525/D-2649: a key declared TWICE in one mapping is SILENTLY last-wins; 2 = owner-owed artifacts
    python3 scripts/lib/artifact_encoding.py --selftest || exit 1
    python3 scripts/lib/operator_env.py --selftest || exit 1    # BUG-519: the operator-key rule has ONE home; its controls never print the value
    python3 scripts/check_encoding_homes.py --selftest || exit 1  # BUG-492 controls for the D-2646 decode-home rail  # D-2644/D-2649: declared-encoding controls - a guess at an owner artifact is measured, not assumed
    python3 scripts/lib/write_guard.py --audit || [ $? -eq 2 ]   # 2 = declared unguarded writers: loud, NOT fatal (BUG-457); D-401/I1
    python3 scripts/apply_workbook_rulings.py --selftest || exit 1   # BUG-560/D-2685: the applier's known-answer controls (scope join, header join, out-of-scope refusal) - a control nothing runs is a comment (BUG-492)
    python3 scripts/apply_workbook_rulings.py --check || exit 1   # BUG-560: the anti-REVERT rail - DECLARED in three homes since D-387 and RUN in none until now; a normalize re-run must never revert an owner ruling silently
    python3 scripts/check_depth_load_bearing.py || exit 1
    python3 scripts/check_serving_gate.py --selftest || exit 1   # the D274a invariant's known-answer controls (a guardrail never seen failing is not a guardrail)
    python3 scripts/check_serving_gate.py || [ $? -eq 2 ]        # D274a CI invariant over every stored row: 1 defect | 2 owner-owed label/status ontology (BUG-499), loud NOT fatal
    python3 tests/test_retrieval_quarantine_contract.py || exit 1   # BUG-1620: D2330's contract as an EXECUTABLE control - the opt-in must reach the whole store and the default must reach only PASS rows. This file had been DEAD for months (its fixture was missing the column the query orders by) and no recipe ran it, so a guard that could not start read as green in every review
    python3 scripts/check_label_provenance.py --selftest || exit 1   # the BUG-497 boundary classifier's known-answer controls
    python3 scripts/check_label_provenance.py || exit 1   # BUG-497/D-2640: a row OUTSIDE the declared boundary without the R1 stamp is a DEFECT - a broken stamp must not hide behind the boundary
    python3 scripts/check_column_resolver.py --selftest || exit 1   # T-408/BUG-492: the column-resolver rail's OWN controls must be SEEN to fire - including LIMB 5 of its gate, the rail demonstrated on the PRE-REFACTOR score_owner_verdicts.py that carried `r.get(VERDICT_COL) or ''` (D-3497)
    python3 scripts/check_column_resolver.py || [ $? -eq 2 ]   # T-408/D-3497/BUG-1480: a reader that NAMES the annotator directory and does not resolve its columns through scripts/lib/columns.py goes RED - `dict.get` cannot fail, so a drifted header and a human's blank answer share one representation, and that invented emptiness became a decision, a bug entry and a report to the owner. 2 = declared DEBT (one pre-rail reader), loud, NOT fatal (BUG-457): a rail born red is the one a reader learns to ignore
    python3 scripts/check_menu_reclass_gate.py --selftest || exit 1   # BUG-747/BUG-492: the menu-identity gate's arms must be SEEN to fire (a control nothing runs is a comment)
    python3 scripts/check_menu_reclass_gate.py || [ $? -eq 2 ]        # D-2894/D-2928/BUG-693: a run's menu identity is the ANSWER SPACE (D-371); 2 = OWNER-OWED (a wording-only composite move owes the AUDIT, never a provenance rewrite)
    # ^ this comment was found DISPLACED onto the check_config_defaults line on 2026-09-26 (three comments on one
    #   line after a merge): a comment that documents another rail is a declaration with the wrong home (D-2649).
    python3 scripts/check_s5_score_axis.py --selftest || exit 1   # BUG-502: the score axis' known-answer controls
    python3 scripts/check_s5_score_axis.py || exit 1   # BUG-502: the ONE score-axis home must reproduce the stored corpus
    python3 scripts/repair_classification_status.py --selftest || exit 1   # T-122/D2184: the classification_status parity rail's known-answer controls
    python3 scripts/repair_classification_status.py --check || exit 1   # T-122/D2184: classification_status must mirror status (FAILED==quarantined); a drift is a WRONG VALUE, fail-closed (C16)
    python3 scripts/check_verification_sequence.py || exit 1   # T-196/D-3136: the per-record S5 sequence has ONE home, and the home still preserves the declared ORDER (a failed mechanism gate IS the factual verdict, the NLI is never asked) and the declared derivations; a fifth copy of the rule fails this rail
    python3 scripts/check_extraction_recall.py --selftest || exit 1   # D-3130/T-194: the extraction-recall rail's known-answer controls must be SEEN to fire (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_extraction_recall.py --check --no-report || [ $? -eq 2 ]   # D-3130/T-194: 'nothing lost from the source' is MEASURED - a certified concept missing from the store is LOSS (RED); 2 = owner-owed tier-B proposal, loud NOT fatal (BUG-457)
    # CORRECTED 2026-10-23 (BUG-986): the line wired yesterday ran the rail with NO FLAG, which prints usage and exits 3 - so `just health` would FAIL here and measure nothing. --no-report keeps the ladder READ-ONLY (without it, --check rewrites the tracked governance/EXTRACTION_RECALL_REPORT.json on every health pass)
    python3 scripts/tier_b_evidence.py --selftest || exit 1           # T-195/D-3100: the evidence sheet the owner RULES FROM must be seen to measure grounding, absence, the excerpt cap and a self-match cosine before its numbers are trusted (a known-answer control nothing runs is a comment, BUG-492)
    python3 scripts/check_revoked_references.py --selftest || exit 1   # D-2645: the anti-resurrection rail known-answer controls
    python3 scripts/check_revoked_references.py || [ $? -eq 2 ]        # D-2645: a revoked SCOPE may be named by NO live file; 2 = owner-owed, loud NOT fatal
    python3 scripts/check_derivation_homes.py --selftest || exit 1     # D-2646: ONE DERIVED VALUE, ONE HOME - the known-answer controls
    python3 scripts/check_derivation_homes.py || [ $? -eq 2 ]          # D-2646: a rival definition of a registered home is the BUG-499/BUG-502 class
    python3 scripts/build_anchor_store_bridge.py --selftest || exit 1   # BUG-420: the anchor<->corpus bridge known-answer controls
    python3 scripts/build_anchor_store_bridge.py --check || [ $? -eq 2 ]   # BUG-420/BUG-551: the join is keyed by CONTENT (D-2658); 2 = owner-owed (a SAFE ambiguous refusal, or a row the config DECLARES), 1 = a BRIDGE GAP (the D-2618 retired golden is recorded, never gated)
    python3 scripts/check_config_defaults.py --selftest || exit 1      # D-2644: the undeclared-default census known-answer controls
    python3 scripts/check_config_defaults.py --check || [ $? -eq 2 ]   # D-2644: a config value read with a code default is UNDECLARED; 2 = the declared ceiling is stale (read-only; re-record via --record)
    python3 scripts/check_config_duplicate_keys.py --selftest || exit 1   # BUG-730/BUG-492: the duplicate-config-key detector must be SEEN to fire
    python3 scripts/check_config_duplicate_keys.py || exit 1  # BUG-730/C16: a duplicate config key REPLACES its twin SILENTLY (PyYAML last-wins) - one such key emptied ti_to_pt_keywords and killed a routing tier with every other rail green
    python3 scripts/check_no_secrets.py --selftest || exit 1   # BUG-1565/BUG-492: the credential detector must be SEEN to fire AND seen to stay QUIET on the 19-char `bak-2026...` backup ids this repo really carries - a detector that fires on its own housekeeping is a detector nobody keeps
    python3 scripts/check_no_secrets.py || exit 1   # BUG-1565: a credential in a TRACKED file is in the history FOREVER - the only defect here that a later commit cannot repair. MEASURED before it was trusted: 3018 tracked files, 4.6 s, zero findings; the sweep that motivated it was done BY HAND while answering a different question, which is why it needed a ladder line
    python3 scripts/lib/handoff.py --selftest || exit 1
    python3 scripts/verify_handoffs.py --check || [ $? -eq 2 ]      # 2 = owner-owed: loud, NOT fatal (BUG-457); D-403; read-only (publish via --record)
    python3 scripts/resolve_dropbox_conflicts.py --selftest || exit 1     # D-2647 tri-state controls (BUG-492)
    python3 scripts/check_encoding_homes.py --check || [ $? -eq 2 ]   # D-2646: a second decode implementation is DETECTED, not remembered; 2 = declared debt
    python3 scripts/check_silent_repair.py --selftest || exit 1     # BUG-492: the C16 silent-repair detector must be SEEN to fire
    python3 scripts/check_silent_repair.py --check || [ $? -eq 2 ]   # C16/BUG-511: no reader may silently repair bytes; 2 = declared debt, SHRINK-ONLY
    python3 scripts/check_undeclared_encoding.py --selftest || exit 1   # BUG-492: the undeclared-codec detector must be SEEN to fire
    python3 scripts/check_undeclared_encoding.py --check || [ $? -eq 2 ]  # D-2644/BUG-521: an encoding the ENVIRONMENT decides is UNDECLARED; 2 = declared class, SHRINK-ONLY
    python3 scripts/check_store_authority.py --selftest || exit 1  # BUG-492: the store-authority detector must be SEEN to fire
    python3 scripts/check_store_authority.py --check || exit 1     # BUG-524/STORES: exactly ONE authoritative store; a shared table name fails closed
    python3 scripts/apply_relabel_store_write.py --selftest || exit 1  # T-103/D-2988: the LICENSED store write's known-answer controls (a writer's remedy must be SEEN)
    python3 scripts/check_served_fields.py --selftest || exit 1    # D-2989: the advertised-field rail's known-answer controls (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_served_fields.py || [ $? -eq 2 ]          # D-2989: an advertised field is a CLAIM - live, declared-absent with an owed word, or refused; 2 = the OWNER WORD is owed (T-107), ceiling SHRINK-ONLY
    python3 scripts/check_relevance_disclosure.py || exit 1         # BUG-1348/D-3273: THE DOOR PUBLISHES WHAT IT MEASURED. MEASURED 2026-11-07: every row of the served door carried `score: None` and no distance, and 3 of 4 queries whose answer the corpus does NOT hold came back as three confident rows in the shape of a good answer. Four arms, each aimed at a failure shape that passed a green rail: (1) the abstention declaration is COHERENT - `floor: null` is a declared ABSENCE and must carry a reason plus an ON-DISK receipt that parses, because a threshold is admissible only when something measured it (C12/T-101); (2) the payload's entry dict and response dict name `relevance`/`relevance_instrument`, read from the AST so a comment cannot satisfy it (the D-2989 lesson); (3) known-answer controls on all five serviced row states INCLUDING the bug's own shape (no number, yet scored) and a MEASURED ZERO (`distance: 0.0` is an exact match, never an absence - the fabricated-constant class D-2994/BUG-511); (4) `_expanded_parent` resolves a 2-hop neighbour back to the seed that WAS measured, so "not measured" is followable. All four were SEEN to fire before landing
    python3 scripts/check_feedback_parity.py --selftest || exit 1  # D-2989/D-2642: the ledger->cache parity controls must be SEEN to fire
    python3 scripts/check_feedback_parity.py || exit 1             # D-2989: the feedback cache must equal what its ledger recomputes through the declared formula (ONE home)
    python3 scripts/check_corroboration_bit.py --selftest || exit 1  # D-2993/BUG-775: the corroboration parity rail's known-answer controls (a drifted bit, a drifted count, an unreadable evidence set) must be SEEN to fire
    python3 scripts/check_corroboration_bit.py || exit 1             # D-2993: is_convergent/source_diversity must EQUAL what the row's OWN source_ids re-derive (ONE home: build_clusters). FATAL: a stored corroboration that disagrees with its re-derivation is a WRONG VALUE, not a debt - nothing about it is the owner's to decide (D-2642)
    python3 scripts/check_source_projections.py --selftest || exit 1  # BUG-1435: the source-projection parity rail's known-answer controls (a drifted book set, a one-author citation beside two sources, an unreadable evidence set) must be SEEN to fire
    python3 scripts/check_source_projections.py || exit 1             # BUG-1435: source_books/source_authors/citation/primary_source must EQUAL what the row's OWN source_ids re-derive (ONE home: materialize_source_projections). FATAL: a stored projection that disagrees with its re-derivation is a WRONG VALUE (D-2642)
    python3 scripts/check_corroboration_collapse.py --selftest || exit 1  # T-119 known-answer controls (a measurement that cannot say "no finding" is not a measurement) must be SEEN to fire (BUG-492)
    python3 scripts/check_corroboration_collapse.py || [ $? -eq 0 -o $? -eq 2 ]  # T-119 corroboration collapse (read-only measurement). INVERTED exit codes DECLARED in config/corroboration_collapse.yaml: 0=finding_measured, 1=error, 2=no_finding. A COMPLETED measurement (finding OR no-finding) passes; only rc 1 (C16 fail-closed) is fatal. Wired to close the reconcile reach DRIFT (BUG-482).
    python3 scripts/check_retired_names.py --selftest || exit 1    # D-2995/BUG-776: the retired-name rail's known-answer controls (an inline string IS a reference, a comment/docstring is archaeology, an undeclared reader FIRES, a STALE allowance FIRES) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_retired_names.py || exit 1               # D-2995: no live code path may READ a retired name, and no allowance may outlive its reason (both directions). FATAL: the wire-only retirement of D-2994 left the MACHINE reading borp_score (a rank fallback, two SELECTs, a monitor metric, an evaluator line, a pydantic default) - a value nothing writes, read as a measurement, is the BUG-511 class. The reference rule has ONE implementation, shared with the anti-resurrection rail (D-2642)
    python3 scripts/reanchor_retrieval_goldens.py --selftest || exit 1  # D-2991: the reviewed-sheet judgment's known-answer controls. `--check`/`--apply` need a REVIEWED SHEET and a draft that only exist at a review sitting, so the ladder pins the CONTROLS; the judgment they prove is the same one both modes call (INV-6)
    python3 pipeline/retrieval_benchmark.py --selftest || exit 1   # BUG-1332/D-3273: THE LEG MUST BE THE LEG THAT RAN, and the guard must be SEEN to fire in BOTH directions. MEASURED 2026-11-07, two-sided on one query and one store: under the DECLARED pin (config/pipeline_config.yaml#run.python_bin = miniforge3) `import sqlite_vec` raises, `pipeline.retrieve.search_vector` returns `search_fts(...)`, and `production`/`vector`/`hybrid` therefore executed the LEXICAL leg while printing a vector label (2 of 4 owner anchors recovered vs 4 of 4 under a vector-capable interpreter). The fact was already DECLARED (config/curation_withdrawal.yaml#vec_loader) and the benchmark's own Usage line named the right interpreter, but a usage line is a preference and a declaration with no reader is read as a capability (BUG-1241). This pins the 5 pure controls (no store, no model); the reading itself is the `vector leg:` line the benchmark prints on every run, and the RECEIPT now carries the interpreter and the leg state (D-3273 clause 1: a verdict names its instrument)
    python3 scripts/check_store_columns.py --selftest || exit 1    # BUG-492: the column-lifecycle detector must be SEEN to fire
    python3 scripts/check_store_columns.py --check || [ $? -eq 2 ]  # BUG-524/COLUMNS: a label that cannot vary, a blank a count(col) cannot see; 2 = declared debt
    python3 scripts/check_domain_cardinality.py || [ $? -eq 2 ]   # D-2838/BUG-631: reader-limb re-measures the committed store for over-cap FBs; 1 = over-cap (historical re-derivation owed), 2 = parse-defect
    python3 scripts/resolve_dropbox_conflicts.py --check || [ $? -eq 2 ]  # D-2647: a Dropbox-reverted artifact must never pass silently; 2 = siblings only the owner can settle
    python3 scripts/reconcile.py --selftest || exit 1  # BUG-575/D-2682: the decision-graph rules (succession + force) must be SEEN to fire (a control nothing runs is a comment, BUG-492)
    python3 scripts/reconcile.py --check || [ $? -eq 2 ]    # 2 = owner-owed debt: loud, NOT fatal (BUG-457)
    python3 scripts/lib/measure.py --gaps || exit 1
    # ^ ORDER IS LOAD-BEARING (BUG-489/BUG-490): every resolver rail runs BEFORE these two checker rails.
    #   reconcile joins each DECLARED resolution domain to the record its rail has just published; measure
    #   --gaps then checks the journals - and it DERIVES this order from this recipe (measure.health_chain)
    #   and DRIFTs if a declared resolver rail sits AFTER it, because then "has not run yet" would read as
    #   "never published" (which is how reconcile once reported ITSELF as an unpublished metric).
    python3 scripts/verify_anchor_family_registry.py || exit 1
    python3 scripts/verify_menu_routing.py || exit 1
    python3 scripts/verify_menu_policy.py || exit 1
    python3 scripts/verify_recalibration_pins.py --selftest || exit 1   # BUG-526/BUG-492: the pin rule's WRITE-time controls, incl. the OVERREACH control (an unrelated commit must be TOLERATED)
    bash scripts/install_git_hooks.sh --check || exit 1   # BUG-526: the pre-commit hook is a DERIVED artifact living outside version control; it must equal its own re-derivation, not be remembered
    python3 scripts/verify_recalibration_pins.py || [ $? -eq 2 ]   # BUG-536: 2 = a MOVED pin the OWNER owes a re-mint; loud, NOT fatal,
    #   so an owner-owed pin cannot ABORT the ladder and hide the rails below it (BUG-457 tri-state; the hook still refuses any non-zero).
    python3 scripts/verify_generator_pins.py --selftest || exit 1   # BUG-538/D-2653: the GENERATOR-identity rail's known-answer controls (14: incl. that a TRUNCATED revision is FATAL, that a declared-but-unmeasurable fact is OWNER-OWED never a silent pass, and that an OMLX-served dir is CLEAN/absent-FATAL - BUG-492/D-3124)
    python3 scripts/verify_generator_pins.py || [ $? -eq 2 ]   # BUG-538/D-2653: WHO PRODUCED THE NUMBERS. 0 = every declared generator matches the bytes on disk; 1 = broken declaration, fails CLOSED (C16); 2 = a MOVED generator (or an alias that disagrees) the OWNER owes a re-mint - a pin is re-minted by a DECISION (D-382/BUG-535), never by a quiet re-hash
    python3 scripts/verify_declared_inputs.py || exit 1
    python3 scripts/verify_frozen_pair.py || exit 1
    python3 scripts/verify_evidence_manifests.py || exit 1
    python3 scripts/verify_artifact_authority.py || exit 1
    python3 scripts/r3_preflight.py || exit 1
    python3 scripts/verify_vec_integrity.py || exit 1
    python3 scripts/verify_boundary_injection.py || exit 1
    python3 scripts/depth_pass_agreement.py --report-only
    python3 scripts/depth_pass_agreement.py --check-cohort || exit 1
    python3 scripts/build_archive_index.py --selftest || exit 1   # BUG-537/BUG-556/BUG-492: the archive rail's own decisions (a silent de-listing, a shadowed rule, a transient input) must be SEEN to fire
    python3 scripts/build_archive_index.py --check || exit 1
    python3 scripts/check_rail_registry.py --selftest || exit 1   # D-2665/BUG-492: the registry's OWN decisions (an unowned rail, a stale dormancy, a guard the ladder contradicts, a writer with no proven remedy) must be SEEN to fire
    python3 scripts/check_rail_registry.py || exit 1   # D-2665: the rail set had NO registry - classes (i) a rail nothing runs, (ii) a printed verdict that disagrees with its exit code, (iii) a remedy or INPUT nobody controls (BUG-537/BUG-556)
    python3 scripts/check_rail_families.py --selftest || exit 1   # T-207/BUG-492: the PARTITION's own decisions (an unowned rail, a rail with two owners, a stale family member, a command form in a family) must be SEEN to fire - a control nothing runs is a comment
    python3 scripts/check_rail_families.py || exit 1   # T-207/D-2665: every ladder rail is in EXACTLY ONE invariant family and every family member is a REAL ladder subject - the partition is a PARTITION and a CENSUS, so a new rail without a family (or a renamed rail left in one) is a RED rail, never a silent drift (the BUG-1030 coupling #3 class)
    python3 scripts/check_rail_currency.py --selftest || exit 1   # T-447/BUG-492: the reader's own known answers, both directions - a fast scan never covers a deep rail, a scan of a DIFFERENT ladder covers nothing, a running scan covers nothing, and an ABSENT journal is a NAMED state (13 controls)
    python3 scripts/check_rail_currency.py || [ $? -eq 2 ]   # T-447: PER RAIL, its tier and the age of the last scan that COVERED it, refused past the declared 72h budget. rc=2 is OWED and not fatal - a ladder that moved has been measured by nobody, which is a scan to run, never a rail to blame (status quo 2026-11-17: the whole set had not been scanned ONCE, and two fast-tier reds sat untriaged for a day)
    python3 scripts/recompute_decision_summary.py --selftest || exit 1  # D-2660/BUG-492: the MINT gate's own controls - a record is joined to the tree BEFORE a byte is written
    python3 scripts/recompute_decision_summary.py --check || exit 1
    python3 scripts/check_decision_membership.py --selftest || exit 1  # BUG-587/BUG-492: the MEMBERSHIP rail's own known-answer controls (the ABSORBED-mint shape, a STALE pin) - a control nothing runs is a comment
    python3 scripts/check_decision_membership.py || exit 1             # BUG-587/D-2690: an id NAMED in DECISION-LOG.md must name a TOP-LEVEL record in config/decisions.yaml - the oracle the BUG-402 tombstone names and no file implemented
    python3 scripts/check_tests.py --selftest || exit 1   # BUG-492: the suite rail's OWN decisions (floor breach, regression, paid red, strict) must be SEEN to fire
    python3 scripts/check_tests.py --check || exit 1      # D-2656: the SUITE is a RAIL - a failing test no rail runs is a control that never fires (BUG-470 class). The declared red set has been EMPTY since D-2666, so the ceiling is a COLLECTION FLOOR (min_collected) and NOT a tolerance: ANY failure is FATAL, 0 collected is FATAL, an unreadable summary is FATAL, and a declared red that now PASSES is OWNER-OWED (2). CORRECTED 2026-10-27 (BUG-1083): this comment claimed "3 failures are DECLARED red and SHRINK-ONLY (the depth/domain contract is 'proposed'/owner gate)" - true when it was written, false since D-2666, and the two faces of one rail disagreed until this line was fixed

    python3 scripts/check_declaration_consumers.py --selftest || exit 1   # D-2669/BUG-492: the CONSUMER JOIN's own decisions (a withheld consumer in the commit set, an over-reaching census, an unreadable registry) must be SEEN to fire
    python3 scripts/check_declared_call_points.py --selftest || exit 1   # BUG-1669/BUG-1675/BUG-492: the DECLARED-POINT JOIN's own decisions (a declared point with no symbol reference is a door that was never wired; a docstring-only point fails; an un-reasoned exemption fails; a nested hook is found) must be SEEN to fire - a control nothing runs is a comment
    python3 scripts/check_session_plan.py --selftest || exit 1   # BUG-565/BUG-492: RAIL 4's OWN controls, incl. that a path containing a SPACE is ONE path (fourth hardening); wired here because a control nothing runs is a comment
    python3 scripts/check_registry_receipt.py --selftest || exit 1   # BUG-796/BUG-492: the REGISTRY-RECEIPT commit rail's OWN controls (an unattributed registry is 'refuse'; the declared absent subject is unattributed; the LIVE registry carries a governed-write receipt) must be SEEN to fire
    python3 scripts/check_registry_style.py --selftest || exit 1   # BUG-1390/BUG-492: the CANONICAL-RENDERING commit rail's OWN controls (a canonical rendering is ACCEPTED; the SAME document rendered at a hand-chosen width is REFUSED; a NON-canonical STAGED blob is refused even when the live file on disk is canonical - its subject is the INDEX and not the worktree; an empty declared population is a REFUSAL) must be SEEN to fire. Its LIVE reading is the commit-boundary line (`--staged`, RAIL 9); this line runs the controls, because a control nothing runs is a comment
    python3 tools/eval_suites.py --selftest || exit 1   # BUG-1385/BUG-492: the TIER GUARD's RESIDENCY controls must be SEEN to fire - a holder that does not fit is REFUSED at the machine's OWN derived prefill-safe budget (26.6 GiB, from the ceiling receipt, never a literal), the three that fit stay admitted, and a budget no holder fits admits NOTHING and names every refusal. Its LIVE reading is the guard inside `suite_lc_deep`; this line runs the controls, because a control nothing runs is a comment
    python3 scripts/check_free_tier_superiority.py --selftest || exit 1   # D-3434/BUG-492: the FREE-TIER EVIDENCE GATE's own controls must be SEEN to fire - a PROVEN rung is green only when its cell resolves on the SAME instrument fingerprint and the SAME denominator and is not worse AND quicker than the local baseline, a tie is REFUSED as not superiority, and an UNPROVEN rung that names a cell is an INERT declaration. Its LIVE reading is the line below; this line runs the controls, because a control nothing runs is a comment
    python3 scripts/check_free_tier_superiority.py || exit 1              # D-3434: the LIVE reading
    python3 scripts/run_free_tier_superiority.py --selftest || exit 1    # D-3439/BUG-492: the SITTING DOOR's own controls must be SEEN to fire - a PAID rung is refused by name, a fixture outside config/eval_integrity.yaml#seat_fixtures is refused (nothing proprietary may leave the box), a row with no `measured_utc` is refused, a truncated item is retried at double budget rather than scored wrong, a throttled item is recorded `na` with its HTTP class and never as a wrong answer, and the reader's OWN score/median arithmetic is what prices both halves. Its LIVE sitting is deliberately NOT a ladder line: it spends a free tier's daily quota and takes minutes, so it is run when a CLAIM is wanted, not on every health scan
    python3 scripts/cloud_route_health.py --selftest || exit 1             # BUG-1551/BUG-492: the ONE HOME of the HTTP CLASS VOCABULARY. MEASURED 2026-11-16: this script had ZERO occurrences in the ladder, so its 23 controls had never fired anywhere - a control nothing runs is a comment, and the control that would have caught BUG-1551 (`a 2xx carrying an error envelope is NOT OK`) was one of them. Its LIVE reading is `--probe`, deliberately NOT a ladder line for the same reason as the door's sitting: it spends a free tier's quota
    python3 scripts/rederive_isor_store.py --selftest || exit 1          # BUG-1393/D-3435/BUG-492: the DERIVED-CELL REPAIR's own controls must be SEEN to fire - a re-derivation that would RAISE a rating is REFUSED by name, a row with no stored isor is left alone and counted (absent is not zero), a row whose only derivation would be the FILENAME fallback is refused (that fallback IS the defect), a row with no factual check is refused, and an honest cell is never rewritten. NOTE 2026-11-11: this line was ORPHANED inside the next line's comment by an edit that merged two ladder lines - the command had stopped running while the ladder still read green, which is the exact failure mode BUG-492 describes. Restored as its own line.
    python3 scripts/rederive_score_axis_store.py --selftest || exit 1     # BUG-1394/D-3437: the CONSUMER limb's controls - the chain is inputs -> rating+score -> confidence -> review flag, so a repair of one link reddens the rail that watches the next; a control nothing runs is a comment (BUG-492)
    python3 scripts/check_boundary_rehearsal.py --selftest || exit 1     # D-2675: the boundary's own 13 controls
    python3 scripts/check_boundary_rehearsal.py || [ $? -eq 2 ]           # D-2675: the write boundary at a REAL commit
    python3 scripts/check_rail_mutations.py --selftest || exit 1          # D-2676: the standing rule's own teeth (a gate never seen to PASS is not a gate)
    python3 scripts/check_rail_mutations.py || [ $? -eq 2 ]               # D-2676: every declared rule SEEN to red through its own named control at a MUTATION
    python3 scripts/lib/fixture.py --selftest || exit 1                   # BUG-577: the shared fixture rules own known-answer controls (ONE home; a control nothing runs is a comment, BUG-492)
    python3 scripts/run_ladder.py --selftest || exit 1                    # D-2680/BUG-582: the ladder collector own known-answer controls (a control nothing runs is a comment, BUG-492)
    python3 scripts/check_declaration_consumers.py || exit 1              # D-2669: no declaration without its reader - BUG-562 landed the pair in one commit; this makes the JOIN a property, not an act
    python3 scripts/check_declared_call_points.py || exit 1               # BUG-1675: no declared point/hook/call_site without its caller - BUG-1669 wired the two ingest-door points; this makes the JOIN a property, not an act (every config point is referenced by a symbol in a .py file)
    python3 pipeline/config_audit.py --selftest || exit 1                  # T-206/BUG-492: the config<->code drift ceiling's known-answer controls (a control nothing runs is a comment)
    python3 pipeline/config_audit.py --check-unchecked --strict || exit 1  # T-206: config drift or unchecked hardcoded values are a FAULT; joins the drift audit INTO the certified ladder (was preflight/audit-only, a disjoint set)
    python3 scripts/check_config_audit.py --selftest || exit 1             # BUG-1674/BUG-492: the commit-boundary wrapper's own controls (a non-zero instrument exit must PROPAGATE, --strict is the teeth, a green instrument must not be refused) must be SEEN to fire - a rail that swallows a breach is the BUG-1674 gap (the instrument was RED while the boundary stayed green)
    python3 scripts/check_id_resolution.py --selftest || exit 1            # D-2978/D-2986/BUG-761/BUG-492: the FULL-TREE cited-ID-resolution rail's own controls (a phantom D/BUG/T fires; a pinned allow id is quiet; an iron-rule R-D410 is NOT a citation; a hyphenless D-9001 is ONE token; a leading-zero BUG-083 is ONE token with BUG-83; a dangling token carries its LINE number) must be SEEN to fire - a control nothing runs is a comment
    python3 scripts/check_id_resolution.py || exit 1                       # D-2978/D-2986/BUG-761: no D-/BUG-/T- token cited in a claim surface without a canonical record - the join the ID-slop audit measured WRONG (26 reported, 5 real) because its dash-requiring regex read config/decisions.yaml as 1,115 records when it holds 1,736. REPORT-ONLY over the known 96 dangling citations (config/id_resolution.yaml#report_only: true) until the owner rules each class (D-3034), then the flip to FATAL is a one-line config edit (C12)
    python3 scripts/lint_gate.py --selftest || exit 1                      # BUG-1015/BUG-492: the lint gate's known-answer controls (a ceiling that cannot be SEEN to fail is a comment)
    python3 scripts/lint_gate.py --check || exit 1                         # BUG-1015: certified lint (F family) counted against a shrink-only ceiling; a GROWTH is a FAULT
    python3 scripts/check_noqa_directives.py --selftest || exit 1        # BUG-1548/BUG-492: the INERT-SUPPRESSION rail's own controls must be SEEN to fire - a directive carrying trailing prose is a FAULT, a warning about anything else is not this rail's subject, two rejections are reported in the tool's own order, the population comes from lint_gate's DECLARED cells, and a LIVE temp file proves the same code path sees a real ruff verdict
    python3 scripts/check_noqa_directives.py || exit 1                   # BUG-1548: a `# noqa` the linter REJECTS suppresses NOTHING, so the finding it was written to hide is live - MEASURED 2026-11-16, two tracked lines carried `# noqa: E402  <prose>` and ruff reported E402 on those same lines the whole time. Reads the TOOL's own message (no invented grammar) over lint_gate's declared select+scope, with --no-cache: MEASURED, a warmed ruff cache re-emits no warning and the rail read CLEAN over two known faults, which is why the flag is not optional
    python3 scripts/route_seat.py --check || [ $? -eq 2 ]                  # D-3283/BUG-1148: THE SEAT TABLE'S LIVE READING, on the ladder rather than only behind `just route-check` — MEASURED 2026-11-01: the recipe existed at justfile:784 and had ZERO occurrences in this 203-line ladder, so "all rails green" never measured it. 0 every seat resolves to a declared provider with a link that EXISTS | 1 a seat NO route can serve (a NEW dead seat, and that is fatal) | 2 cannot measure (no provider declared, canary unreadable), loud NOT fatal (BUG-457), never a quiet green
    python3 scripts/check_seat_claim.py --check || [ $? -eq 2 ]            # BUG-1148/BUG-1201 limb b/BUG-1117 limb 1a: THE GENERATED SEAT CLAIM FINALLY HAS A READER — `config/model_roles.yaml` is contested against an INDEPENDENT re-derivation from the receipts. MEASURED 2026-11-03 before it existed: the face stamped engine 0.7.3rc1 while the engine read 0.7.3 and nothing complained, which is BUG-1148's class (a generated face with no reader cannot be contradicted). 0 the claim EQUALS its derivation | 1 the claim CONTRADICTS its receipts (a stale seat, a dead seat, a seat the face never names, or a claim cut under a DIFFERENT RULER — a receipt is keyed to chip + engine version) | 2 cannot measure (no claim cut yet, the resolver cannot re-derive, an UNCALIBRATED seat both answers agree on), loud NOT fatal (BUG-457). It consumes `hardware_calibrate.py --check`, which REPLAYS the ceiling receipt: a rail may not mint evidence by asking a question, and this one appends nothing
    python3 scripts/check_dependency_drift.py --selftest || exit 1        # BUG-1513: the dependency-drift reader's known-answer controls (an equal version is quiet, a changed one drifts, an unreadable or unrecorded one cannot measure) - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_dependency_drift.py --check || [ $? -eq 2 ]     # BUG-1513: every EXTERNAL dependency (engine, CLI harnesses) is compared to its recorded baseline; a DRIFT prints the consumers' re-derivation checklist (the oMLX 0.7.3->0.8.0rc1 six-dead-seats and Goose.app-1.59-beside-PATH-1.57 half-update class). 0 equal | 1 a dependency moved since its baseline (re-derive the checklist) | 2 no baseline yet / unreadable, loud NOT fatal (BUG-457). Manifest: config/dependencies.yaml
    python3 scripts/check_seat_receipts.py --selftest || exit 1          # T-313 inc 1/D-3305/BUG-1245: the SEAT->RECEIPT reader's known-answer controls - the vintage boundary, ABSENT_BY_VINTAGE vs PARTIAL vs ABSENT_AFTER_BOUNDARY (the staged-schema case the first version understated), the harness's own `legacy` token reading as absent, MISSING vs AMBIGUOUS selectors, a claim the cell does not hold, two roundings inside tolerance, a 15-char fingerprint prefix refused, a zero rate unit-invariant while a non-zero rate is not, and one key name carrying two populations named rather than compared - a control nothing runs is a comment (BUG-492)
    python3 scripts/check_seat_receipts.py --check || [ $? -eq 2 ]          # T-313 inc 1/D-3305/BUG-1245: EVERY SEAT's quoted reading must RESOLVE to an identified receipt cell. MEASURED 2026-11-04 before it existed: the R5 seat quoted acc 0.9167 / margin +0.4167 / false_approve 0.0000, whose only cell carries NO cfg_fp, NO instrument fingerprint and NO rate_unit, while the same model on the identified cell reads 0.8750 / 0.3750 / 0.0833 (one item - and nobody could say whether it was the model or the grader). 0 every seat's claims agree with an identified cell | 1 a claim disagrees with its cell, the cell is not RESOLVED, a non-zero rate is cited with no declared unit, or one key name carries two populations | 2 the declaration or a receipt is unreadable. The SEATS with no receipt are PRINTED (FIELD_READING, LOOP_BATTERY, REACHABILITY_ONLY, WRONG_REGIME, DRIFT_ONLY, NOT_APPLICABLE) so absence is named, never inferred
    python3 scripts/engine_residency_preflight.py --selftest || exit 1     # BUG-1181: the RESIDENCY PREFLIGHT's known-answer controls (7 checks: a co-resident unpinned model whose TTL lands INSIDE the declared wall budget is REFUSED, the same engine with a run that fits is SAFE, a pinned resident cannot abort a run, an unloaded catalog entry is not a resident, a loaded model with no last_access is UNKNOWN never a guess). The LIVE reading is deliberately NOT a ladder line: it projects from the engine's own last_access, so it changes when the MACHINE changes and would redden a health scan for a reason that is not a fault. Run it BEFORE a local delegate
    python3 pipeline/research_run.py --selftest || exit 1                 # BUG-1266: the durable research runner's own known-answer controls. MEASURED 2026-11-05: they were reachable ONLY from `just research-selftest` (a recipe no scan runs) while config/capability_registry.yaml declared them this capability's `check` - so one control that asserted the OWNER'S MACHINE STATE (the engine home being EMPTY) went RED when the owner BOUND the ceiling, and nothing read it. Fixed at both ends: the control now asserts _binding_verdict's own refusal to bless ABSENCE, and the declared check is RUN here (a declared check no rail runs is the BUG-492 shape one level up)
    python3 scripts/check_free_tier_delegate.py --selftest || exit 1       # BUG-1172/BUG-1176: the FREE-DELEGATE GATE's known-answer controls — NO COUNT IS QUOTED HERE, because a number in prose drifts every time the instrument grows (MEASURED twice on 2026-11-03: "13 checks" then "33 checks" while the file ran 35). What the controls assert: unknown provider is UNKNOWN never green, `extensions: []` does NOT make a free call safe, a free rung is REFUSED while the canary is unclean, a NONE on ONE vendor does NOT open another (BUG-1216), a receipt whose subject cannot be read is refused (missing / billed elsewhere / unrecorded / born inside the tree), a second rung does not overwrite the first (BUG-1219), the owner's paid route is ALLOWED, the local host is ALLOWED, an uncensused vendor is UNKNOWN, and the FAN-OUT REFUSES a brief taken from inside the tree. Run the command to see the current count; a control nothing runs is a comment (BUG-492). The LIVE gate is deliberately NOT a ladder line: it takes the provider you are about to use and REFUSES while the canary is unclean, so asserting it here would go red the moment the canary is legitimately recorded NONE. Run `just free-delegate-gate <provider>` BEFORE a delegate, not on every health scan
    python3 scripts/cloud_balance.py --selftest || exit 1            # BUG-1351/D-3273: THE SPEND INSTRUMENT'S KNOWN-ANSWER CONTROLS, and they are on the ladder because the defect they guard survived five weeks of ladder runs WITHOUT them: every UNKNOWN reading in this file raised SystemExit("UNKNOWN (...)") and CPython exits 1 for a string payload, so rc 1 (the BREACH state) was what a reader got for a reading that was never taken. The controls assert both directions of the bound (a command that answers is still read, a command that does not is UNKNOWN inside its DECLARED bound and never holds the terminal) and the CODE map three ways (the token exits 2, a FATAL keeps CPython's code, and the WORD alone is not the token). The LIVE reading is deliberately NOT a ladder line: it needs the network and the keychain, so it would redden on a plane or behind a GUI dialog that nobody has granted. Run `python3 scripts/cloud_balance.py --record` for that
    python3 scripts/check_schedule_health.py --selftest || exit 1         # BUG-1336/D-3372 PROMOTION (2026-11-08): the SCHEDULER READER's known-answer controls, on the ladder for the reason BUG-492 names - a control nothing runs is a comment. Every defect class the original 3-of-3 failure took is a control here: the WRAPPER HOP (a wrapper that exists while the program it is handed does not - the line that mailed 27,368 times), the ENV SWALLOW (crontab(5) reading a leading NAME=value as the environment and keeping the rest of the line as its value, so the job never fires), the SPACE (an unquoted path that split `cd` into three arguments), and the control that proves the reader can return HEALTHY, because a rail that can only refuse is not measuring anything
    python3 scripts/check_schedule_health.py --check || [ $? -eq 2 ]      # BUG-1336/D-3372: THE UNATTENDED LAYER FINALLY HAS A SEAT, and it took the condition D-3372 wrote rather than a change of mind. It was DORMANT until today by a MEASUREMENT: it reads the MACHINE's scheduler surface (crontab + ~/Library/LaunchAgents), that surface is owner-owned, and all three installed cron entries were broken by three different mechanisms, so a seat then would have reddened the ladder on a fact the tree cannot repair. MEASURED 2026-11-08, after the owner's cleanup: `crontab -l` prints a comment, 2 own-prefix job(s) installed, 3 declared, 0 FAULT rows. What the seat buys, in one sentence: the layer whose whole job is to act when nobody is watching is now read on every scan instead of when a human remembers to type `just schedule-health`. 2 = CANNOT DECIDE (neither scheduler home readable) - loud, NOT fatal, exactly like check_harness_homes.py one family over
    python3 scripts/run_ladder.py --receipt-check || [ $? -eq 2 ]         # D-2983/BUG-759: the last FULL scan is a MEASUREMENT with a COVERAGE and an AGE - 1 (a red RECORDED under exactly this coverage) is FATAL, 2 (UNKNOWN: never measured here, measured against a different ladder, or older than the declared budget) is OWNER-OWED, loud, never fatal. Declared in config/rail_registry.yaml#ladder_receipt. It stands LAST on purpose: a whole-set report placed early would hide every line it speaks for

healthcheck: health

# D-3263: FRONT-DOOR fast lane (owner chose R3 "health-quick", NOT "smoke" — smoke-* already names the
# pipeline-stage smoke). A CURATED POSITIVE LIST (whitelist, F6) of the banner-adjacent integrity/commit-frontier
# prefix plus the commit_boundary.must_contain rails — every line bounded, warm-stable and <=5 s warm (measured
# 2026-10-29, RECEIPT_SCHEMA 3 line_seconds), so a budgeted owner check terminates in ~8-10 s instead of the
# whole-set ~637 s. `health` / `health-full` / `health-deep` are UNCHANGED. This recipe is NOT a rail_registry
# ladder (recipes: stays [health, health-deep], so ladder_receipt.recipe stays `health` and BUG-1021 never trips):
# it produces no ladder_receipt, and the whitelist lives in THIS body (no rail_registry/rail_mutations change).
# The commit_boundary rails that exist only as --staged run here as --selftest (their only non-commit variant).
health-quick:
    @echo "=== Maxwell OS v3.0 Health Check (quick) ==="
    @{{just_executable()}} --list >/dev/null || { echo "FAIL the justfile does not parse - the health-quick rail cannot verify itself"; exit 1; }
    python3 scripts/check_repo_integrity.py || [ $? -eq 2 ]
    python3 scripts/check_repo_integrity.py --worktree || exit 1
    python3 scripts/check_commit_frontier.py || exit 1
    python3 scripts/guard_stacks_single_source.py || exit 1
    python3 scripts/check_commit_scope_guard.py || exit 1
    python3 scripts/verify_recalibration_pins.py || [ $? -eq 2 ]
    python3 scripts/check_declaration_consumers.py || exit 1
    python3 scripts/check_r5_verdicts.py --selftest || exit 1
    python3 scripts/check_session_plan.py --selftest || exit 1

# T-447 (owner-approved 2026-11-16): THE FAST TIER - a WIDE reading of the ONE ladder, in ~144 s instead of 1,219 s.
# WHY THIS IS A NEW LANE AND NOT A REPLACEMENT FOR `health-quick`. D-3263 chose `health-quick` deliberately as a
# CURATED POSITIVE LIST of ~8 rails that terminates in 8.74 s (a budgeted owner check, its words). Folding the tier
# into that recipe would have silently overturned that decision while looking like a simplification, so the two
# doors stay separate and each keeps the property it was built for:
#     `just health-quick`   ~9 s      8 curated front-door rails            (D-3263: "does the frontier look sane?")
#     `just health-fast`    ~144 s    217 of 252 declaring lines            (T-447: "is anything broadly wrong?")
#     `just health-full`    ~1,219 s  every line, every fault collected     (BUG-573: "what is the WHOLE fault set?")
# The skipped population is DECLARED in config/rail_registry.yaml#tiers, never computed here (a rail's cost cannot
# be known before it runs, and a cost-derived boundary would let the previous scan decide what the next one reads).
# MEASURED 2026-11-16: 35 declaring lines cost >= 5 s and together 1,096.6 s (90% of the run); two rails are pinned
# in by `always` (check_commit_frontier - the anti-circle gate; write_guard - the emitter, i.e. the precondition of
# every "the diff is the proof" claim), so the fast run is 122.6 s of rails + 21.4 s pinned = ~144 s, 8.5x.
# EVERY skipped rail is printed by name and by its measured cost, and the receipt records tier=fast, so
# `--receipt-check` can never read this as the whole-set verdict: the speed-up is not bought by going quiet.
health-fast:
    @echo "=== Maxwell OS v3.0 Health Check (FAST tier, T-447 - `just health-full` for the whole set) ==="
    python3 scripts/run_ladder.py --collect health --tier fast

# D-2680/BUG-573: the WHOLE fault set in ONE run. `health` above is the fast, human-readable ladder and it
# reports a PREFIX - a red line hides every line after it, which is why each repair round used to cost a new
# session to discover the next fault. This recipe runs the same declared lines through the same guards and
# reports EVERY fault with its own rc and seconds, exiting with the WORST code, never the first.
health-full:
    python3 scripts/run_ladder.py --collect health

# BUG-1157 (the missing half of D-2680): THE WHOLE-SET VERDICT, AT SESSION START, IN UNDER A SECOND.
# MEASURED 2026-10-31: `just health` reported ONE fault while its own whole-set instrument reported SEVEN, and the
# one the prefix showed first (resolve_route) is exactly the line that blinds the other 203. The instrument was never
# missing - the INVOCATION was. This recipe is that invocation, and it is cheap because it READS the recorded receipt
# instead of re-running 657 s of rails: `run_ladder.py --receipt-check` is a tri-state over the last whole-set run.
# THE EXIT CONTRACT IS DELIBERATE AND IS NOT A WEAKENED VERDICT (D-3273):
#   rc 0 a whole-set run under EXACTLY this coverage was MEASURED GREEN  -> pass.
#   rc 1 a RED IS RECORDED under exactly this coverage                  -> PASS WITH THE FAULTS PRINTED. The session
#        now KNOWS the count and the lines; blindness was the defect, not non-fatality. This is the same tri-state
#        form the ladder already uses for declared debt (BUG-457), and it keeps a known red from stopping all work.
#   rc 2 UNKNOWN - never measured here, measured against a DIFFERENT ladder, or older than the window -> FATAL.
#        Not-knowing is the one state a session may not start in; the remedy the receipt itself prints is
#        `just health-full`, which is the measurement this receipt remembers.
health-boot:
    @python3 scripts/run_ladder.py --receipt-check || [ $? -eq 1 ]
    @python3 scripts/session_birth_preflight.py --record || [ $? -eq 2 ]   # BUG-1262/D-3320: THE BIRTH READING IS A BOOT STEP, NOT A RECIPE NOBODY REMEMBERS. Boot step 4 is `just health-boot`, and until this line the declaration D-3317 built was read only when a human typed `just birth-preflight` — a gate nothing runs is a comment (BUG-492), which is the same INVOCATION gap BUG-1157/BUG-1160 closed for the receipt and the engine guard. 1 = BREACH is FATAL here on purpose: a declared class the birth does not permit is the one thing a sitting must resolve before it conducts. 2 = CANNOT DECIDE is tolerated and loud (a resumed session inherits a stale declaration; re-declaring is the sitting's next act, per handoff §4.4). The row is idempotent per (session, class, source, declaration, verdict), so a re-run appends nothing and the governance tree stays clean.

# ── The blast radius of a move, delete or rename (D-3558) ──
# WHY THIS RECIPE EXISTS. BUG-1590: a `git mv` retirement was prepared on the evidence "nothing calls this function",
# and FOUR modules imported the file at MODULE level - the agent door, the S6 export stage, retrieval's fail-closed
# prior read and one silent `try`. Every rail was green. The lesson was filed as "run `grep -rn 'from X import'`
# first", and MEASURED 2026-11-18 that lesson was itself INCOMPLETE: the `from pkg import leaf` form this tree uses
# in 8 live places is invisible to that grep. So the question gets an instrument rather than a habit.
#
# TWO HALVES, because there are two kinds of edge and one instrument cannot honestly answer both:
#   IMPORTS   - `check_import_contract.py --why-not` inverts the import graph the rail ALREADY owns. AST, so a
#               docstring cannot lie to it, and it separates MODULE-LEVEL (fails at import) from LAZY (degrades
#               silently). It answers E1/E2/E6 only, and prints its own non-scope on every run.
#   TEXTUAL   - the greps below answer E3/E4/E5: a config key that NAMES the path, a rail or recipe that INVOKES it,
#               a spec or test that MENTIONS it. A mention may be a docstring, so these are LABELLED TEXTUAL and
#               are never a verdict - an import edge is a dependency, a mention is a claim about one.
#
# NOTHING HERE IS A GATE. It returns a READING, and the reading it must never give is "nothing" for a subject that
# does not exist - which is why the import half REFUSES an unresolvable subject with rc 2 instead of printing zero.
why P:
    #!/bin/sh
    set -u
    subject="{{P}}"   # just interpolates a parameter into a shebang recipe; it does not pass it positionally
    echo "══ IMPORTS (AST: a dependency edge, not a mention) ══"
    python3 scripts/check_import_contract.py --why-not "$subject" || exit $?
    echo
    echo "══ TEXTUAL (a mention may be a DOCSTRING - never a verdict) ══"
    leaf=$(basename "$subject" .py)
    echo "-- path literal in config / governance / specs / justfile --"
    grep -rn -- "$subject" config governance specs justfile 2>/dev/null | grep -v "^config/decisions.yaml" | head -40
    echo "-- the module named in Python (docstrings INCLUDED, by design: this half is the blunt one) --"
    # `.` alone covers pipeline/scripts/tools/tests AND the two repo-ROOT modules; naming both would print every
    # hit twice, and a duplicated row is how a reader learns to skim an instrument.
    grep -rn --include=*.py -E "(^|[^A-Za-z0-9_.])${leaf}([^A-Za-z0-9_]|$)" . 2>/dev/null \
        | grep -v "^./temp/" | grep -v "^./archive/" | head -40
    echo
    echo "A dependency edge is a fact. A mention is a CLAIM about one - check which you are looking at."

# ── One-panel inference stack monitor (D2456): versions + drift + single-source ──
stacks:
    @python3 scripts/monitor_stacks.py

# ── The delegation economy (D-3023): what leaves the machine, what stays, and the ceiling ──
economy:
    @python3 pipeline/delegation_economy.py || [ $? -eq 2 ]   # D-3101: 2 = a declared metering CLASS has no ledger (UNMEASURED, loud, NOT fatal, BUG-457) - the reading is printed either way, so this display recipe must not fail on it

economy-json:
    @python3 pipeline/delegation_economy.py --json || [ $? -eq 2 ]

# ── BUG-1336/D-3372: THE SCHEDULER'S OWN READER — does every unattended job resolve (form, existence,
#    permission, census)? 1 = a declared-FAULT class; 2 = CANNOT DECIDE (neither scheduler home readable).
#    NOT a ladder line yet, and the reason is in config/schedule_registry.yaml: the machine's installed cron set
#    is owner-owned and today 3 of 3 entries are broken, so a ladder seat would be red on a fact the tree cannot
#    repair. Promote it the moment the owner's cleanup lands — then a green here means something.
schedule-health:
    @python3 scripts/check_schedule_health.py --check

# ── BUG-1171: the session's own burn rate and runway (a preflight, not a ladder line) ──
# 1 = the measured runway is below the declared floor (the account empties inside one window: stop, top up, or
#     route to T0/T1); 2 = capacity or rate UNVERIFIED (take a reading: python3 scripts/cloud_balance.py --record)
#    — loud, NOT fatal, and deliberately not in `just health`: a preflight that asserts on a stale balance
#    would go red on correct behaviour (D-3283/BUG-1180), which spends the rail's own authority.
burn-check:
    @python3 pipeline/delegation_economy.py --burn || [ $? -eq 2 ]

# BUG-1174/BUG-222: THE BIRTH READING - what this sitting was actually BORN on, whether the class it DECLARED
# permits that tier, and what the tier costs per hour. Appends a receipt row.
# 1 BREACH (a local_mandatory class born off LOCAL, or a session-hosting class born LOCAL) | 2 CANNOT DECIDE (no
# declared class, a declaration dated before this session was born, no USER row, undeclared provider, unmeasured
# burn). NO ARGUMENT, ON PURPOSE: the class is READ from agent/session_seed.yaml#sitting. It used to be a recipe
# default (`class="orchestration"`), which meant the field this instrument reports was decided by a copy of this
# file rather than by the sitting - the BUG-1174 disease one level up (D-3034/D-3283).

# BUG-1174/BUG-222 - the birth reading; the class comes from the boot face, never from a default
birth-preflight:
    @python3 scripts/session_birth_preflight.py --record || [ $? -eq 2 ]

# BUG-1259: an EXPLICIT assertion, for a one-off reading. THE CLASS IS POSITIONAL - `just birth-preflight-class
# delegation`. MEASURED 2026-11-05: the `class=<name>` form that the declaration itself used to print does NOT bind
# to a recipe parameter (just binds parameters positionally; `name=value` on the command line overrides a
# VARIABLE), so it handed the literal token `class=delegation` to `--class` - an unrecognised class, DENY, BREACH.
# The required parameter is what keeps the trap shut: the no-argument form cannot be mis-called, and this one
# refuses to run at all rather than run with a guessed class.

# BUG-1259 - an explicit assertion; the class is POSITIONAL, never `class=<name>`
birth-preflight-class class:
    @python3 scripts/session_birth_preflight.py --class {{class}} --record || [ $? -eq 2 ]

preflight:
    @echo "=== Maxwell OS Preflight ==="
    @python3 scripts/check_repo_integrity.py || [ $? -eq 2 ]   # RAIL 0 also gates a RUN: a conflicted/git-renamed tree must not be the tree a batch writes from (BUG-400/BUG-500)
    @python3 scripts/check_import_contract.py --selftest || exit 1   # T-360: at a DOOR, because the class it guards fires where a run starts from an unexpected directory (BUG-1128/BUG-1349/BUG-1359 all did)
    @python3 scripts/check_import_contract.py || exit 1
    @python3 scripts/check_harness_homes.py || [ $? -eq 2 ]   # T-205/D-3153: THE SOVEREIGNTY READ, AT A DOOR CHEAP ENOUGH TO WALK THROUGH. The rail was never missing - T-157/D-3044 already declares `active_provider` in config/agent_context.yaml#home_facts and compares it against config/engine.yaml#harnesses.goose_provider_id (a POINTER, never a literal, C12), and this file's ladder line 81 runs the same reading. MEASURED 2026-10-26: that ladder line did NOT catch BUG-1022 because the whole-set scan ENDED 09:20:12 and the owner's paste landed at 09:29 - nine minutes later - and a RESUMED session never re-runs the boot sequence. The gap was INVOCATION, not absence: the reading existed, was 0.32 s, and had 7/7 known-answer controls including "a home that says someone_else reads CONFLICT and names D-295/T-157". T-205's registered premise ("not one of the 194 declaring lines reads that file") was therefore FALSE and is corrected in place (D-3038). 2 = CONFLICT is OWNER-OWED and loud, never fatal (BUG-457), the same form as the ladder line; 1 = an unreadable home or key, and that IS fatal
    @python3 scripts/monitor_stacks.py || exit 1
    @python3 -c "from pipeline.pipeline_paths import ensure_dirs; ensure_dirs(); print('✅ Directories OK')"
    @python3 -c "from pipeline.pipeline_paths import check_books_source; ok, msg = check_books_source(); print(msg); exit(0 if ok else 1)"
    @python3 -c "from pipeline.pipeline_paths import check_pipeline_state; print(check_pipeline_state())"
    @python3 tools/verify_golden_hash.py || { echo "  ❌ Golden hash mismatch — golden set changed without re-stamping .golden_meta.json (D2367)"; exit 1; }
    @python3 pipeline/config_audit.py --selftest || { echo "  ❌ the ceiling's known-answer controls did not hold — a bound nothing runs is a comment, not a control (BUG-492)"; exit 1; }
    @python3 pipeline/config_audit.py --check-unchecked --strict || { echo "  ❌ Config drift or unchecked hardcoded values — fix before continuing"; exit 1; }
    @python3 -c "from pipeline.schemas import CANONICAL_DOMAINS, CANONICAL_DISCIPLINES; print(f'✅ Taxonomy: {len(CANONICAL_DOMAINS)} domains, {len(CANONICAL_DISCIPLINES)} disciplines')"
    @python3 -c "from pipeline.omlx_call import check_omlx_health; ok = check_omlx_health(); print('✅ OMLX UP' if ok else '❌ OMLX DOWN')"
    @python3 scripts/recompute_decision_summary.py --check || { echo "  ❌ Decision summary drift — run scripts/recompute_decision_summary.py"; exit 1; }
    @python3 scripts/check_config_duplicate_keys.py || { echo "  ❌ A config key is being silently lost to a duplicate scope (BUG-822) — an instrument that is never called is not a guard (T-149)"; exit 1; }
    @python3 pipeline/subagent_fanout.py doctor || { echo "  ❌ The delegation guards cannot decide — a delegation would start unsound (BUG-809/BUG-826, D-3020)"; exit 1; }
    @python3 pipeline/research_run.py --check || [ $? -eq 2 ]   # T-154/BUG-828: every class bound is RECOMPUTED from its declared sources (the owner's per-turn knob, the measured decode rate, the class's longest measured turn). 2 = OWNER-OWED: the harness class ceiling is declared and NOT bound in the engine's own home, which is the owner's act and is therefore loud, not fatal
    @echo "  🔍 Dependency check..."
    @pip3 check 2>&1 || echo "    ⚠️  Dependency conflicts found (non-blocking — see above)"
    @echo "    📦 Outdated packages:"
    @pip3 list --outdated --format=columns 2>/dev/null | wc -l | xargs -I{} echo "      {} total (run 'pip3 list --outdated' for details)"
    @echo "  🖥️  Hardware-model fit..."
    @llmfit 2>&1 | head -5 || echo "    ⚠️  llmfit unavailable"
    {{just_executable()}} integrity-quick
    {{just_executable()}} stress

# ── Stress-test OMLX chat (catches the 'health endpoint lies' bug) ──
stress:
    @echo "=== Pre-flight: Memory ==="
    PYTHONPATH=. python3 pipeline/memory_guard.py || exit 1   # BUG-1248: NO --min-gb. The floor is ONE declared key (config/pipeline_config.yaml#resources.memory_floor_gb); the 6 that used to stand here was LOWER than the guard's own 8, so the two faces admitted different hosts and a reader got a different answer depending on which one they asked
    @echo "=== OMLX Chat Stress Test ==="
    PYTHONPATH=. python3 pipeline/stress_test.py

# ── G10: OMLX wired-memory leak stress test (D2020 Layer 1, pre-26h-run gate) ──
wired-stress:
    PYTHONPATH=. python3 pipeline/omlx_wired_stress.py

# ── Pipeline ──────────────────────────────────────────────────
status:
    python3 pipeline/status.py

# v3.0 cluster-before-extract pipeline (D2115: updated stage order)
triad:
    @echo "=== v3.0 Pipeline Run (cluster-before-extract) ==="
    python3 pipeline/stage0_convert.py
    python3 pipeline/stage0_5_extract_metadata.py
    python3 pipeline/stage1_chunk.py
    python3 pipeline/stage1_3_prefilter.py --in-place   # BUG-1426: without --in-place this stage is a DRY RUN (its default, right for a probe) and the whole pipeline has been skipping its own declared filter
    python3 scripts/check_ingest_identity_gate.py --gate || exit 1   # D-2997/BUG-781: the door's INGEST reading — rc 2 here REFUSES (identity unresolved: a run would mint the corroboration claim its own evidence contradicts), rc 1 = a BLIND door (C16). Release = the owner words (T-129/T-131)
    python3 pipeline/stage1_5_embed_cluster.py
    python3 pipeline/stage2_extract.py
    python3 pipeline/stage4_merge.py
    python3 scripts/dedup_fb_id.py
    python3 scripts/remap_emerging.py
    python3 scripts/gate_emerging_rate.py || exit 1
    python3 scripts/audit_s4_final.py || exit 1
    python3 pipeline/stage5_verify.py
    python3 pipeline/stage6_commit.py
    python3 pipeline/status.py

# ── Delegate Safety Check (DELEGATE-001) ──────────────────────────
delegate-check:
    python3 tools/delegate_safe.pydelegate-fix:
    python3 tools/delegate_safe.py --fix

# ── Delete Safety (BUG-1054/1057/1059) ───────────────────────────
# Refuses to delete model bytes that something still SERVES, SYMLINKS to (across all roots), SHARES an
# inode with, or still ADVERTISES. READ-ONLY: the delete itself stays an owner act via pipeline/safe_delete.py.
[no-exit-message]
delete-check *PATHS:
    #!/usr/bin/env bash
    # A REFUSE is the GATE working, not a crash. Without this block `just` printed "error: Recipe ... failed" for a
    # deliberate verdict, so a correct refusal was indistinguishable from a broken command (BUG-1061). `just` also
    # reports any failure as 101, so the verdict is printed here and the rail's own code is propagated unchanged.
    python3 scripts/check_delete_target.py {{PATHS}}
    rc=$?
    case $rc in
      0) echo "── delete-check VERDICT: SAFE_TO_DELETE (0). Nothing was deleted — the deletion stays an owner act (pipeline/safe_delete.py)." ;;
      2) echo "── delete-check VERDICT: REFUSED (2). This is the GATE, not a failure: the reasons above name what still needs the bytes. Nothing was deleted." ;;
      3) echo "── delete-check VERDICT: UNDETERMINED (3). The engine could not be reached, so the check FAILED CLOSED. Nothing was deleted." ;;
      4) echo "── delete-check VERDICT: USAGE or SETUP (4). See the message above. Nothing was deleted." ;;
      *) echo "── delete-check VERDICT: UNEXPECTED exit $rc. Read the output above before deleting anything." ;;
    esac
    exit $rc

# ── Standardized one-shot local-LLM delegation (BUG-220 / D2543) ──
# Qwen3-Coder single-shot code gen ONLY — never multi-turn (DELEGATE-002).
oneshot model prompt:
    python3 pipeline/omlx_delegate.py --model "{{model}}" --prompt "{{prompt}}"

# ── Two-tier Smoke Tests (D2120) ────────────────────────────────────────

# Tier 1: Plumbing smoke — no LLM, validates pipeline plumbing (<30s)
smoke-plumbing:
    @echo "=== Plumbing Smoke (no LLM, <30s) ==="
    MAXWELL_RUN_ID=smoke MAXWELL_SKIP_LLM=1 python3 pipeline/stage0_convert.py
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_chunk.py
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_3_prefilter.py --in-place   # BUG-1426: a smoke run must exercise the FILTER, not the dry run
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_5_embed_cluster.py
    @echo "✅ Plumbing smoke complete (LLM stages skipped)."

# Tier 2: Fast smoke — Phi-4-mini, skip Gemma deep check (<2min)
smoke-fast:
    @echo "=== Fast Smoke (Phi-4-mini, <2min) ==="
    MAXWELL_RUN_ID=smoke python3 pipeline/stage0_convert.py
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_chunk.py
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_3_prefilter.py --in-place   # BUG-1426: a smoke run must exercise the FILTER, not the dry run
    MAXWELL_RUN_ID=smoke python3 pipeline/stage1_5_embed_cluster.py
    MAXWELL_RUN_ID=smoke MAXWELL_FAST_MODEL=Phi-4-mini-instruct-8bit python3 pipeline/stage2_extract.py
    MAXWELL_RUN_ID=smoke MAXWELL_SKIP_GEMMA=1 python3 pipeline/stage5_verify.py
    MAXWELL_RUN_ID=smoke python3 pipeline/stage6_commit.py
    @echo "✅ Fast smoke complete. Check output in stage6_commit/smoke/"

# Full smoke: default models (Qwen3-Coder-30B + gpt-oss-20b, ~5min)
smoke: smoke-fast
    @echo "ℹ️  For plumbing-only (<30s no LLM): just smoke-plumbing"

# ── E2E test (P1.5) ───────────────────────────────────────────
e2e-test:
    python3 pipeline/e2e_test.py "$@"

e2e-test-fast:
    python3 pipeline/e2e_test.py --quality fast "$@"

e2e-test-dry:
    python3 pipeline/e2e_test.py --dry-run "$@"

# Alias: full pipeline evaluation (end-to-end validation)
eval: e2e-test

# ── MLX direct inference (2-3× faster, needs OMLX stopped) ─────
mlx-smoke:
    MAXWELL_INFERENCE_BACKEND=mlx {{just_executable()}} smoke-fast

mlx-e2e:
    MAXWELL_INFERENCE_BACKEND=mlx {{just_executable()}} e2e-test

# ── Individual stages ─────────────────────────────────────────
stage0:
    python3 pipeline/stage0_convert.py
stage0_5:
    python3 pipeline/stage0_5_extract_metadata.py
stage1:
    python3 pipeline/stage1_chunk.py
stage1_3:
    python3 pipeline/stage1_3_prefilter.py --in-place   # BUG-1426: `just stage1_3` filtered nothing while reporting success
stage1_5:
    python3 pipeline/stage1_5_embed_cluster.py
stage2:
    python3 pipeline/stage2_extract.py

# P2-1 / BUG-152 (2026-08-21): re-extract the t11 single-source clusters with the
# balanced golden + per-type body schemas, skipping the already-correct convergent
# FBs. S2 ONLY — stops before S4/S5/S6 so the single-source output can be visually
# inspected before any classification/verification/commit. Logs to
# knowledge pipeline/stage2_extract/t11/single_source_rerun.log AND stdout (tee).
s2-single-source-rerun:
    @echo "=== S2 single-source rerun (t11, P2-1/BUG-152) — convergent skipped ==="
    @mkdir -p "knowledge pipeline/stage2_extract/t11"
    MAXWELL_RUN_ID=t11 python3 -u pipeline/stage2_extract.py --only-single-source --reset-single-source 2>&1 | tee "knowledge pipeline/stage2_extract/t11/single_source_rerun.log"

# Tail the live S2 single-source rerun log (progress tracker).
s2-single-source-status:
    @tail -n 60 -f "knowledge pipeline/stage2_extract/t11/single_source_rerun.log"

# Resume the t11 single-source rerun from its checkpoint. NO --reset-single-source:
# keeps the already-extracted single-source FBs (incl. backfilled elaboration) and
# continues the remaining clusters with the FIXED elaboration-required prompt.
s2-single-source-resume:
    @echo "=== S2 single-source RESUME (t11) — continues from checkpoint, fixed prompt ==="
    @mkdir -p "knowledge pipeline/stage2_extract/t11"
    MAXWELL_RUN_ID=t11 python3 -u pipeline/stage2_extract.py --only-single-source 2>&1 | tee "knowledge pipeline/stage2_extract/t11/single_source_rerun_resume.log"

# Tail the elaboration-backfill log (BUG-155 post-hoc fix, ~1760 records).
s2-backfill-status:
    @tail -n 40 -f "knowledge pipeline/stage2_extract/t11/backfill_elaboration.log"

# D2437/D2452: deterministic pre-LLM singleton gate (EXTRACT/SKIP verdicts, model-free).
# Produces singletons.prefiltered.jsonl consumed by s2-singletons below. Re-run only
# when singletons.jsonl or config/filtering.yaml changes.
s2-singletons-prefilter:
    python3 scripts/prefilter_clusters.py \
        --clusters "knowledge pipeline/stage1_5_embed_cluster/t11/singletons.jsonl" \
        --chunks "knowledge pipeline/stage1_chunk/t11/checkpoint.jsonl" \
        --config config/filtering.yaml \
        --out "knowledge pipeline/stage1_5_embed_cluster/t11/singletons.prefiltered.jsonl"

# D2452/D2453: singleton extraction — gated by singletons.prefiltered.jsonl (EXTRACT only).
# --only-singletons skips run_stage2 (single-source/convergent already extracted +
# post-hoc filtered). Skips the 28,805 SKIP (noise/junk) singletons, extracts only the
# ~6,317 EXTRACT. Crash-safe + resumable (D2453 checkpoint/resume). Stops before S4/S5/S6.
s2-singletons:
    @echo "=== S2 singleton extraction (t11, prefilter-gated, resumable) ==="
    @python3 -c "from pipeline.omlx_call import assert_omlx_no_cache; assert_omlx_no_cache()"
    @mkdir -p "knowledge pipeline/stage2_extract/t11"
    MAXWELL_RUN_ID=t11 python3 -u pipeline/stage2_extract.py --only-singletons 2>&1 | tee "knowledge pipeline/stage2_extract/t11/singleton_run.log"

# D2177: stage3 removed (D2120) — redirects to runner
stage4:
    @python3 -c "from pipeline.omlx_call import assert_omlx_no_cache; assert_omlx_no_cache()"
    python3 pipeline/stage4_merge.py
stage5:
    @python3 -c "from pipeline.omlx_call import assert_omlx_no_cache; assert_omlx_no_cache()"
    python3 pipeline/stage5_verify.py
# D2505: pre-S6 commit gate — verify S5 checkpoint (count/uniqueness/contamination)
# before S6's INSERT OR REPLACE. Fail-closed; run before `just stage6`.
pre-s6:
    python3 scripts/pre_s6_gate.py

stage6:
    python3 pipeline/stage6_commit.py

# D2485 (D2491): post-S4 emerging-rate gate (BUG-150) — fail-closed between S4 and S5.
# Measures discipline/domain/unmapped emerging rates; exit 1 if any exceed config
# thresholds (config/pipeline_config.yaml → taxonomy.*). Never promote stale labels.
gate-emerging:
    python3 scripts/gate_emerging_rate.py

# BUG-150 recurrence guard: post-S4 fb_id collision dedup (D2350/D2069). Merges
# true duplicates that collided on fb_id so S6's INSERT OR REPLACE never silently
# drops rows. Runs before remap/gate/S5/S6.
dedup-fb-id:
    python3 scripts/dedup_fb_id.py

# BUG-150 recurrence guard: Phase 0a (Unicode fold) + Phase 0b (alias map) remap
# of emerging discipline/domains to existing canonicals. Reduces the raw emerging
# rate (36.2% → ~25%) so the gate passes without blind promotion. Alias-only: does
# NOT bump taxonomy_version; raw labels preserved verbatim.
remap-emerging:
    python3 scripts/remap_emerging.py

# Pre-S5 deterministic forensic audit (completeness / uniqueness / ontology /
# stamps / raw-preserve / provenance / drift). Fail-closed; no LLM. Default gate
# between S4 and S5 — do NOT advance to S5 on a non-zero exit.
audit-s4:
    python3 scripts/audit_s4_final.py

# BUG-150 recurrence guard: crash-safe, idempotent S4-completion handler.
# Waits for S4, validates, backs up, then runs dedup → remap → gate. Stops before
# S5/S6 (review the gate first). Unattended:
#   nohup python3 scripts/s4_post_finish.py --watch > logs/s4_post_finish.log 2>&1 &
post-s4:
    python3 scripts/s4_post_finish.py --watch

# ── Export & Backup ───────────────────────────────────────────
export:
    python3 pipeline/query.py --export > data/fbs_export.jsonl
    @echo "✅ Exported to data/fbs_export.jsonl"

backup:
    bash pipeline/backup_guardian.sh

# ── Integrity — 17 automated checks (D2203) ──────────────────
integrity:
    @echo "=== Maxwell OS Integrity Check (D2203) ==="
    python3 pipeline/integrity_check.py

integrity-quick:
    python3 pipeline/integrity_check.py --quick

# ── Full audit: config drift + integrity + lint + delegate safety ──
audit:
    @echo "=== Maxwell OS Full Audit ==="
    python3 pipeline/config_audit.py --check-unchecked --strict || { echo "  ❌ Config drift or hardcoded values — fix before continuing"; exit 1; }
    python3 pipeline/integrity_check.py --quick
    python3 scripts/lint_gate.py --selftest || { echo "  ❌ lint gate controls did not hold — a ceiling nothing runs is a comment (BUG-492)"; exit 1; }
    python3 scripts/lint_gate.py --check || { echo "  ❌ certified lint findings grew past the shrink-only ceiling — fix before continuing (BUG-1015)"; exit 1; }
    python3 tools/delegate_safe.py
    @echo "✅ Audit complete"

# ── D2205 Retrieval Tools ─────────────────────────────────────
# Graph-aware retrieval (FTS + vector + keyword + graph expansion)
retrieve-graph query:
    python3 pipeline/retrieve.py --graph-aware "{{query}}" --limit 15

# Agentic retrieval (iterative with critique loop)
retrieve-agentic query:
    python3 pipeline/retrieve.py --agentic "{{query}}" --limit 15

# Retrieval evaluator — test critique on current DB
retrieve-eval query fb_ids:
    python3 pipeline/retrieval_evaluator.py --critique-only --fb-ids "{{fb_ids}}"

# D2205 Migration — TOMBSTONED 2026-09-25 (BUG-503)
# The three recipes that used to live here (migrate-epistemic / -dry / -verify) were a REACHABLE
# write path into an ABANDONED ontology: they ALTER fbs with 8 D2205 columns, one of which is
# epistemic_state TEXT DEFAULT 'corroborated' - it would stamp "corroborated" on rows nobody
# corroborated. Removed deliberately: an abandoned ontology must not have a reachable write path.
# The script remains for the archaeology and now REFUSES (exit 2 = owner-owed) unless the owner
# passes --i-understand-D2205-is-abandoned. Reviving D2205 is an OWNER decision.

# MCP Server — start Maxwell knowledge server for agents
mcp-server:
    @echo "=== Maxwell MCP Knowledge Server ==="
    @echo "Starting... Register with Claude Desktop or Goose."
    @echo "Config: { 'mcpServers': { 'maxwell': {"
    @echo "  'command': 'python3',"
    @echo "  'args': ['maxwell_mcp_server.py'] } } }"
    python3 maxwell_mcp_server.py

mcp-test:
    python3 maxwell_mcp_server.py --test

# ── Vibecheck — Ruff + format on changed files (D2109) ───────
vibecheck:
    @echo "=== Vibecheck ==="
    @python3 -m ruff check --fix pipeline/ 2>&1 | tail -3
    @python3 -m ruff format --check pipeline/ 2>&1 | tail -1
    @echo "✅ Vibecheck complete"

vibecheck-full:
    @echo "=== Full Vibecheck (all checks) ==="
    python3 -m ruff check pipeline/
    python3 -m ruff format --check pipeline/
    @echo "=== Syntax check on all pipeline .py files ==="
    @for f in pipeline/*.py; do python3 -c "compile(open('$$f').read(), '$$f', 'exec')" && echo "✅ $$f" || echo "❌ $$f"; done
    @echo "✅ Full vibecheck complete"

# ── Deep rail (D-390) ─────────────────────────────────────────────
# WHY THIS EXISTS: `just health` runs RAILS, not the SUITE. A stale assertion in tests/ is
# invisible to every rail — BUG-470 (`test_depth_frugal_is_off` asserted a literal D2454 had
# refuted) sat undetected at HEAD for exactly that reason, and D-390 states the split.
# health-deep = the aggregate rail PLUS the full test suite in STRICT mode: the declared red
# ceiling must be EMPTY, i.e. the suite must be fully green.
# SAFE TO RUN since BUG-473/BUG-546: conftest.py fails the session if the suite moves a
# production artifact, and the smoke tests now resolve their stage dirs through pipeline_paths
# and REFUSE to delete an undeclared run id.
health-deep: health
    @echo "=== deep rail: full test suite, strict (D-390/D-2656) ==="
    python3 scripts/check_tests.py --check --strict

# ── Cleanup ───────────────────────────────────────────────────
clean:
    @echo "Use pipeline/safe_delete.py for safe deletion"
    @echo "  python3 pipeline/safe_delete.py data/checkpoints/ --reason 'reset pipeline'"

# -- Handoffs (D-403): a stage handoff is a RECEIPT, not a path -----------------
# WHY: a stage that declares an input PATH cannot prove which BYTES it consumed, and a producer that rewrites
# that path later invalidates every downstream claim while nothing fails (BUG-376; BUG-488 found the same
# defect inside the receipt itself: a quoted digest whose bytes no live path held). scripts/lib/handoff.py
# takes a receipt (digest, bytes, mutability, code_sha, stamp); scripts/verify_handoffs.py compares BYTES.
# This recipe is the rail's CALLER, so a verify_* script is not a declaration with no caller (BUG-482/486).
handoffs:
    @echo "=== handoffs (D-403): every claim re-derived from bytes ==="
    python3 scripts/lib/handoff.py --selftest
    python3 scripts/verify_handoffs.py --record

# -- Instrument controls (D-400): no instrument decides before a sealed control ---
# WHY: an instrument measured only on rows its own builder chose is not evidence (BUG-480). config/
# instrument_controls.yaml declares every instrument BEFORE it is measured, so the number cannot pick its own
# falsification; scripts/instrument_control.py scores it against a control whose answer was withheld.
# NOT in the health recipe: 2 of 3 declared instruments still hold NO sealed control - owner-owed, not fatal.
instruments:
    @echo "=== instrument controls (D-400): a confusion matrix before any decision ==="
    python3 scripts/instrument_control.py --selftest
    python3 scripts/instrument_control.py --report

# -- Engine batching: the control that may MOVE fanout.max_parallel (BUG-492) --
# WHY: engine.fanout.max_parallel=3 governed every local fan-out and nothing ever measured whether concurrency
# buys aggregate throughput or only queueing. engine.yaml#engine.batching now DECLARES the mode and
# scripts/check_engine_batching.py MEASURES it at the declared width and reds when the two disagree.
# NOT in the health recipe: it spends ~2 min of engine wall clock and writes a receipt, so it belongs where its
# reading is visible (like `criteria` and `instruments`), not in the fail-fast boot chain.
engine-batching:
    @echo "=== engine batching (BUG-492): does concurrency buy throughput, or only queue? ==="
    python3 scripts/check_engine_batching.py --selftest
    python3 scripts/check_engine_batching.py --record

# -- Disk reclaim (D-3406/BUG-1362) --------------------------------------------
# NOT in the health recipe, and for a different reason than engine-batching: the audit walks every entry of eight
# declared homes and reads five registers to find citations, so it belongs where its reading is visible, not in the
# fail-fast boot chain. It is READ-ONLY by construction - there is no --apply and no deletion path in the file - so
# the recipe that recommends a deletion can never perform one (D-3013).
reclaim-audit:
    @echo "=== reclaim audit (D-3406): what may leave the disk, and on whose word? ==="
    python3 scripts/reclaim_audit.py --selftest
    python3 scripts/reclaim_audit.py --receipt

# -- The gate oracle (BUG-1363 / T-366 / D-3410) --------------------------------
# WHY: a `gate` cell is the only place a task states what must be RUN and what it will COST, and nothing read
# either. Four instances in two sittings (a dead tool path, an inverted price, a denominator 5x wrong, a floor 10x
# wrong) were all caught by a human re-reading. This recipe is the reader. It is NOT in the boot chain because it
# indexes 6,300 command basenames and reads the whole register, and it is NOT inside gov_sync's oracle because
# that oracle is declared PURE and an existence test is I/O (D-3410). A NOTE (a path that exists nowhere) never
# fails the recipe: a row naming the file it is about to create must not be punished for saying so.
gate-oracle:
    @echo "=== gate oracle (BUG-1363): the commands a gate names, and the receipts its numbers come from ==="
    python3 scripts/check_gate_oracle.py --selftest
    python3 scripts/check_gate_oracle.py

# -- Bug lanes (D-3411/D-3413, T-369) ------------------------------------------
# WHY THIS IS A RECIPE AND NOT A HEALTH LINE: it reads the census and WRITES a dated receipt, and a receipt
# written on every boot is a receipt nobody reads. It is also the instrument that DECLARES L1_receipt not
# machine-assignable, so running it must be a deliberate reading rather than a boot side effect.
bug-lanes:
    @echo "=== bug lanes (D-3411/T-369): the four lanes as a READING, never an assertion ==="
    python3 scripts/check_bug_lanes.py --selftest
    python3 scripts/check_bug_lanes.py --receipt

# -- Criteria board (BUG-482/BUG-484) ------------------------------------------
# WHY: governance/p0_p1_criteria.yaml has declared 28 executable criteria since 2026-09-17 and
# scripts/drift_monitor.py evaluates every one of them - but NOTHING invoked the monitor, so 28 declarations
# (two of them check_*.py rails) were reachable only by hand. That is BUG-482 one level up: a declaration with
# no caller. This recipe is the caller, and scripts/reconcile.py derives reach through it, not from a filename.
# NOT in the health recipe: 3 of the 28 criteria are DRIFT (real, open findings - BUG-484). A rail known to be
# red does not belong in the fail-fast invariant chain; it belongs where its redness is visible and declared.
criteria:
    @echo "=== criteria board: governance/p0_p1_criteria.yaml (drift_monitor) ==="
    python3 scripts/drift_monitor.py
# --- 2026-10-15: durable research runs and engine lifecycle (T-137/T-138) ---
research-selftest:
    python3 pipeline/research_run.py --selftest

research-status:
    python3 pipeline/research_run.py status

#: THE RESEARCH REFERENCE DOOR (D-3324). `search` proposes URLs, `resolve` keeps the bytes, `verify` proves they are
#: still the bytes a claim was made against. A decision cites `ref:<16 hex>`, never a URL typed from memory.
research-ref *ARGS:
    python3 scripts/research_ref.py {{ARGS}}

#: THE RESEARCH CANARY - one fixed query per LANE (the unit of the claim, never the door). TWO questions per lane: did
#: a door answer, and does what it returned NAME the question (D-3332). 2 = at least one lane is SILENT or OFF-SUBJECT,
#: which is owner-owed and loud, never fatal: it means a market-research pass today would return rows under a confident
#: question that do not answer it. The `|| [ $? -eq 2 ]` is the tri-state, not a swallow - 2 is a DECISION this recipe
#: reports and does not take.
research-canary:
    @python3 scripts/research_ref.py --check || [ $? -eq 2 ]
    @python3 scripts/research_ref.py --canary || [ $? -eq 2 ]
    @python3 scripts/research_analyzer.py --check || exit 1   # BUG-1310's rail: every stored reading's DECLARED ref must be HELD or PRUNED-BUT-CITED. It reads the ledger the analyzer writes, so it is the writer's own check - and it is declared HERE because a rail no recipe runs is a comment (BUG-492). Fatal, not owner-owed: a reading that declares provenance nobody can answer is not a matter of taste
    @python3 scripts/research_recall.py --check || exit 1     # D-3349's rail: the evidence class is COMPLETE (served classes == declared), every citation is HELD or PRUNED-BUT-CITED, uncited rows are COUNTED not hidden, the declared canary answers, and a scan REFUSES if the module ever names a primitive. Fatal: a judgement nobody can retrieve is a judgement nobody can use

#: THE BRIEF (D-3330) - the JOIN that makes the three research roles real. Enumerate (rung A), resolve the top N
#: (rung C), append the candidate set, STOP with every candidate unjudged. No model is called, so it costs no tokens
#: and its output can be reviewed without trusting a generator. RC 2 = the doors returned nothing, which is a finding
#: about the DOORS and never an invitation to recollect.
research-brief *ARGS:
    python3 scripts/research_ref.py research-brief {{ARGS}}

#: THE JUDGEMENT (D-3331) - the third role's only writer. `--state` reads what the brief left unjudged; without
#: `--state` it APPENDS one verdict with a named judge, its clock, its commit and its refs. Nothing is judged by
#: this recipe: an inadmissible judgement (unknown candidate, undeclared word, a why under the floor, a proposal with
#: no resolvable ref) is REFUSED with every reason at once. RC 2 from `--state` is the evaluator's backlog, named.
research-verdict *ARGS:
    python3 scripts/research_ref.py research-verdict {{ARGS}}

#: THE EVIDENCE CLASS (D-3349) - what this lane ALREADY knows, with status and citation. DERIVED, read-only: every row is
#: rebuilt from the three ledgers on every call (no table, no cache, nothing written), so there is nothing to prune and
#: nothing that can fall stale. A `reject` is retrieved like any other verdict on purpose: the most expensive waste this
#: lane can commit is re-researching what it already refused. `--no-semantic` declares the embedder absent instead of
#: failing, and the score then says so.
research-recall *ARGS:
    python3 scripts/research_recall.py {{ARGS}}
model-loadability:
    python3 pipeline/model_loadability_probe.py || [ $? -eq 2 ]   # 2 = the engine refused a candidate; 1 = no oracle or an unreadable hub (fatal)

engine-guard:
    bash pipeline/omlx_engine_guard.sh   # 0 = the engine answers; it starts nothing when it already does (D-3007)

cache-dry:
    bash pipeline/omlx_cache_enable.sh   # apply with --confirm; --rollback is the A/B instrument (D-3008)
# --- 2026-10-15: fan-out delegation and model retirement (T-139/T-140) ---
fanout:
    @echo "fanout: plan --tasks TASKS.yaml --run ID | start --run ID | status --run ID | verify --run ID --model M --out S.md"
    python3 pipeline/subagent_fanout.py status --run $(RUN) || true

ask:
    python3 pipeline/oneshot_ask.py --model $(MODEL) --prompt "$(Q)" --out temp/ask.md

retire-dry:
    bash pipeline/omlx_retire_model.sh --model $(MODEL)   # --confirm parks it; the bytes need safe_delete (R-D410)

# T-168/BUG-844/D-3039: WHO IS RUNNING - the delegated-run journal, one word for the owner.
# 0 nothing is open | 1 a journal fault | 2 an OPEN run past its DECLARED budget (loud, not fatal, BUG-457).
delegates:
    @python3 scripts/delegate_journal.py status --all

# --- 2026-10-16: the SOURCE LIBRARY (T-176/D-3048) and the harness-home WRITER ---
# The writer's home MOVED in T-175/D-3046 (agent/adapters/goose/) and the ladder comment that taught the old
# path kept teaching it, so the owner's command failed with `No such file or directory` (BUG-861). A command a
# human is told to run belongs in an OPERATOR LANE, where scripts/resolve_route.py CHECKS it against the recipe
# so a stale path is a fault and never a surprise (T-164/BUG-837). Dry-run is the default: this writes nothing.
provider-flip:
    python3 agent/adapters/goose/apply_provider_flip.py --dry-run

# What the OWNER's library holds and costs: the name classes, the FREE/COUPLED split (T-176). READ-ONLY.
source-names:
    python3 scripts/census_source_names.py --census || [ $? -eq 2 ]   # BUG-863: rc 2 here is the DECLARED contract (name debt is OWNER-OWED, loud, never fatal - BUG-457), and just(1) was printing "error: Recipe ... failed" for it, so the owner read a working reading as a broken command. Same form as the harness-homes lane above

# ONE WORK, HOW MANY MATERIALISATIONS: the two homes, their drift and their one-sided counts (D-3048).
arrangement:
    python3 scripts/census_source_names.py --arrangement || [ $? -eq 2 ]   # BUG-863: drift WITHIN the declared shrink-only ceiling is owner-owed (loud), never a failed command

# The RENAME PLAN the owner's word asked for: writes governance/SOURCE_RENAME_PLAN_<date>.md (+ .json).
# It renames NOTHING; the act that applies it is separate and owner-worded (T-176).
rename-plan:
    python3 scripts/plan_source_rename.py --plan || [ $? -eq 2 ]   # BUG-863: a plan carrying refused rows is the OWNER-OWED outcome, not a failure - and it renames nothing
# THE ADMISSION PLAN the flow's fifth transition asks for: what the pipeline has never seen, by the door's own
# key, and where each candidate's corpus copy would land. It writes governance/ADMISSION_PLAN_<date>.md (+ .json)
# and admits NOTHING - the act that admits a work is separate and owner-worded (T-183).
recipes:                                             # the DECLARED sub-agent recipe vocabulary (config/engine.yaml#fanout.task_recipes): what to delegate, which AXIS model, and the DETERMINISTIC done-check that decides whether a human may be left out. Read-only.
    python3 pipeline/subagent_recipe.py --list
recipe-plan name *set:                               # render ONE declared recipe into a fan-out task file under temp/recipe_<name>_<ts>/ - STARTS NOTHING
    python3 pipeline/subagent_recipe.py --plan {{name}} {{set}}
subagent-loop-measure:                               # D-2549/T-131: the PER-MODEL sub-agent loop measurement - one fixed 3-call task, every SERVED model, one receipt per run
    python3 scripts/measure_subagent_loop.py
extensions:                                          # T-186/D-3056: what each declared extension COSTS while resident - schema bytes/tokens shipped PER REQUEST, measured by spawning it
    python3 scripts/measure_extension_cost.py

extension-profile name:                              # T-186/D-3056: the two realisations of ONE profile (config flips + the --no-profile command). Writes nothing.
    python3 scripts/goose_profile.py --render {{name}}

go:                                                  # D-3065: THE ONE DOOR - no profile is named; the policy RESOLVES one (MAXWELL_PROFILE overrides), so nobody has to remember a name
    python3 scripts/goose_profile.py --launch

session profile="":                                  # D-3064/D-3065: name a profile ONLY to override the resolution - the surface is EXPLICIT, never inherited, and a birth that would be dead is REFUSED
    python3 scripts/goose_profile.py --launch {{profile}}

born n="5":                                          # D-3064: what each of the last N sessions was GIVEN at birth, read from the harness's own store (never from a transcript)
    python3 scripts/goose_profile.py --born {{n}}

extensions-check:                                    # T-186/D-3056: residency policy vs live harness state - tri-state (0 agree | 1 fault | 2 owner-owed)
    python3 scripts/goose_profile.py --check

extensions-adopt:                                    # D-3060: register extensions that ARRIVED with no decision - into QUARANTINE, granting nothing
    python3 scripts/goose_profile.py --adopt

extensions-delegate profile:                         # D-3060: the smallest extension set a delegate of this class is born with
    python3 scripts/goose_profile.py --delegate {{profile}}

admit-plan:
    python3 scripts/plan_admission.py --plan || [ $? -eq 2 ]   # BUG-863: rows waiting for the owner's word ARE the OWNER-OWED outcome, not a failed command - and it moves nothing
admit-sign who *ARGS:                            # D-3072: THE OWNER'S WORD, AS ONE COMMAND. Declares the name ONCE (config/owner_identity.yaml) and pins the LIVE plan's ACTS (scope_sha256), not its bytes - so a re-derived plan with identical acts no longer voids it
    python3 scripts/apply_admission.py --sign --as "{{who}}" {{ARGS}}
admit-apply *ARGS:
    python3 scripts/apply_admission.py --apply {{ARGS}} || [ $? -eq 2 ]   # T-183/D-3068: THE ADMIT APPLIER'S ACT. Needs a SIGNED acceptance (governance/ADMISSION_ACCEPTED_<date>.yaml) that pins the plan's digest and names the rows in scope - without one it writes NOTHING and exits 2 (OWNER-OWED, loud, never fatal). PRINT the signature instead of typing it: `python3 scripts/apply_admission.py --template > governance/ADMISSION_ACCEPTED_<date>.yaml` (the LIVE digest is already in it), then `--dry-run` to price it, then `--limit N` for a first tranche. Crash-safe copy (C6), one receipt line per row, refuses an unexplained target, a changed source, a defective name and any path outside the corpus home. rc 2 = OWNER-OWED (no signature yet, OR rows the door DEFERRED that need YOUR word on identity - loud, never fatal; BUG-923/D-3090)
audit-evidence *ARGS:                             # D-3097/BUG-935: THE EVIDENCE AUDITED, NOT ONLY WRITTEN. Reads every receipt, plan and signature and re-proves them against the DECLARATIONS in config - state roles, authorities still on file, admitted objects still present, twins still living, one target never admitted with two digests, every signature still resolving. Unlike the controls (which are written AFTER a bug, so they can only prevent a recurrence) its inputs grow with every run, so it gets STRONGER with use. Read-only. rc 0 clean, rc 2 = FINDINGS (a reading is owed, never a batch failure), rc 1 = unreadable
    python3 scripts/audit_evidence.py {{ARGS}}
admit-alert *ARGS:                                # D-3075: which arrivals CANNOT BE READ, and which are still ARRIVING — every declared root AND pen probed with the door's own probe, each DAMAGED row named with its defect+remedy, each unfinished download named ARRIVING (never "re-download" a transfer that is still running). READ-ONLY: moves nothing, writes nothing
    python3 scripts/container_alert.py {{ARGS}}

# ─── D-3078/D-3079: THE ACQUISITION LANE — gap → manifest → bytes in the INBOX, and it STOPS at the pen ───
#: Every recipe here lands whatever it fetches in `education_inbox` (resolved from the ingest door's own
#: placement declaration, never from a path typed in the command). Nothing here writes the corpus, an .md, a
#: signature or a conversion. A shadow source needs the owner's word ON THE COMMAND, and the word is recorded.
acq-status:                                       # where the lane stands: the pen, the ladder, the index
    python3 scripts/acquire.py status

acq-gap:                                          # what the knowledge layer cannot back, in its three declared classes
    python3 scripts/acquire.py gap

acq-map *ARGS:                                    # a gap → a ranked manifest of RESOLVER-RETURNED works (--census | --gap "topic")
    python3 scripts/acquire.py map {{ARGS}}

acq-fetch *ARGS:                                  # execute a manifest into the INBOX (--manifest <json> [--limit N] [--dry-run] [--allow-shadow "<own word>"])
    python3 scripts/acquire.py fetch {{ARGS}}


placement:
    python3 scripts/census_source_names.py --placement || [ $? -eq 2 ]   # T-180/D-3049: WHERE things are, against where the declaration says they belong - the misplaced kinds, the loose files, the undeclared subfolders, and what is waiting in each declared ARRIVAL PEN (how old, and how much of it the pipeline has never seen). READ-ONLY; the repair is T-180, owner-worded

# A1/A3 (2026-11-01) — the seat table is only POLICY until something reads it. MEASURED at declaration time:
# `config/escalation_policy.yaml`'s `role_assignment` + `free_quota` had ZERO consumers, so seven seats with
# primaries and fallbacks executed nothing (the BUG-1148 shape: a generated face with zero readers).
# `route-check` resolves every seat to a model and audits that each link EXISTS — a declared provider with no
# goose registry entry is reported UNWIRED rather than assumed to work. Tri-state: 0 ok, 1 a seat no route can
# serve (a NEW dead seat), 2 cannot measure. A seat that cannot run is recorded with its reason under
# `role_assignment.unavailable` (D-3038) so it reports as DECLARED-UNAVAILABLE and not as a permanent red (D-3101).
route-check:
    python3 scripts/route_seat.py --check

# BUG-1172 + BUG-1176 — a $0 delegate is REFUSED until a context canary answers NONE. Run this BEFORE any
# delegate whose provider is free; pass the provider you are about to use.
free-delegate-gate provider:
    python3 scripts/check_free_tier_delegate.py --selftest
    python3 scripts/check_free_tier_delegate.py --provider {{provider}}

# BUG-1176's DOOR (2026-11-03) — ONE free-tier call, born OUTSIDE this repository, briefed by a file YOU authored
# out of tree and filed to governance/free_delegate_fanout.jsonl with the child's own session id read back from the
# harness store. It refuses unless the gate ALLOWs, so run `free-delegate-gate <provider>` first and expect a rung
# whose canary reads NONE for THAT provider (a clean reading on nvidia says nothing about groq).
#: ⚠️ THE EXIT CODE IS THE VERDICT (BUG-1228, MEASURED 2026-11-03): `|| [ $? -eq 2 ]` used to swallow
#: exactly the code that means CANNOT MEASURE, so `just free-fanout` returned 0 for a REFUSED gate, an
#: unreadable config AND a child that answered nothing. It now propagates the door's own tri-state.
free-fanout provider model brief task:
    @python3 scripts/check_free_tier_delegate.py --fanout --provider {{provider}} --model "{{model}}" --brief "{{brief}}" --task "{{task}}"

# SEVERAL VENDORS AT ONCE (2026-11-04). Same door per child — planned, refused/allowed, run and FILED by
# check_free_tier_delegate.py — plus a scheduler that decides how many are in flight and joins their exit codes.
# One child per VENDOR only: a second child on one rung spends the same quota for the same wall clock.
#: ⚠️ NO `|| true`, NO `|| [ $? -eq 2 ]` (BUG-1228/BUG-1232): the scheduler's verdict IS its exit code — 0 all
#: children answered, 1 all refused, 2 a MIXED or unmeasurable fan-out, which must never read as the majority.
free-parallel providers brief task:
    @python3 scripts/free_fanout_parallel.py --providers "{{providers}}" --brief "{{brief}}" --task "{{task}}"

#: the offline controls of the scheduler above: 11 known-answer checks, no network, no spend
free-parallel-selftest:
    @python3 scripts/free_fanout_parallel.py --selftest

# N DIFFERENT QUESTIONS IN ONE WALL CLOCK (D-3357/BUG-1319). The recipe above asks ONE question of every child, so
# its deliverable is the DISAGREEMENT between drafts — one unit of work, however many vendors answered. This asks a
# JOBS FILE with a DIFFERENT task per child, which is the only shape that buys wall time: three rungs, three vendor
# accounts, three findings. `--jobs` is a JSON list of {provider, brief, task, model?}; a wave whose children
# half-repeat a task is REFUSED by name, because it can be cited as neither shape.
#: ⚠️ NO `|| true`, NO `|| [ $? -eq 2 ]` (BUG-1228/BUG-1232): the scheduler's verdict IS its exit code.
free-wave jobs:
    @python3 scripts/free_fanout_parallel.py --jobs "{{jobs}}"

#: the offline controls of the wave-shape rule (the PURE side of the seam, so the mutation gate can measure it)
free-wave-selftest:
    @python3 scripts/free_wave_shape_selftest.py

# BUG-1220/BUG-1221: the SURFACE. Boots one child against a local endpoint that records the request it sends and
# scans the system prompt for declared markers. No model is asked anything, nothing leaves the machine, nothing
# costs anything — and it is the reading every free-rung verdict now rests on.
free-surface:
    @python3 scripts/check_free_tier_delegate.py --probe

# T-313 increment 1 / D-3305: THE SEAT -> RECEIPT mapping, standalone. `--check` is the rail (it also runs on the
# health ladder); `--stamp` appends the identity census to governance/bench_identity_stamp.jsonl (idempotent on
# receipt+model+ts); `--resolve` prints each seat's resolved cell as JSON for a reader that needs to cite one.
seat-receipts:
    @python3 scripts/check_seat_receipts.py --check || [ $? -eq 2 ]

seat-receipts-selftest:
    @python3 scripts/check_seat_receipts.py --selftest

# BUG-1240's RESIDUE: which temp names still share a DESTINATION because the destination is clock-built (BUG-1239's
# half of the class). A REPORT, never a rail - it always exits 0, because a report that turned RED would be a second
# rail with an unowned threshold, and an unowned threshold is one that gets waived.
temp-census:
    @python3 scripts/lib/write_guard.py --census-temp-sites

# BUG-1240's NULL BASELINE: 8 processes against ONE destination, one variable varied (the temp name). The fixed
# shape must collide (1 distinct path) and `temp_beside` must not (8/8); exit 2 CANNOT MEASURE when the control arm
# fails to collide, so a serialised run cannot be read as a pass (D-3273).
temp-race:
    @python3 scripts/audit_temp_publish_race.py

# BUG-1258/D-3318: THE RE-TEST DOOR FOR THE R5 WIDTH'S CAPABILITY CLAIM. ~10 minutes and 16 real reviewer calls, so it
# is an OPERATOR lane and never a ladder line - the ladder runs its `--selftest` instead. `--recompute <receipt>`
# re-derives a recorded reading without a model call, which is what a receipt is FOR (the first run of this
# instrument had to be re-measured because it recorded no per-row summary - its own receipt could not be read back).
r5-width-reading:
    @python3 scripts/r5_width_reading.py

# T-418/D-3573: THE ABSENT-ID ROUTE CENSUS. An OPERATOR lane and never a ladder line, BY MEASUREMENT: its two subjects
# are `knowledge pipeline/.../checkpoint.jsonl` (58 MB and 77 MB) and BOTH ARE UNTRACKED, so a fresh clone has no
# subject at all and a ladder line would turn green health red on a fact the tree cannot repair (D-3273: the remedy
# must be reachable from the red). Reachable, counted and shrink-only - the debt may only fall.
absent-id-routes:
    @python3 scripts/check_absent_id_routes.py

# BUG-1600/T-381: THE CORPUS LANDING CENSUS. An OPERATOR lane and never a ladder line, for the SAME measured reason as
# `absent-id-routes`: its subject is the S1.5 clustering (41 MB) plus 41,889 singletons, all UNTRACKED, so a fresh clone
# has no subject and a ladder line would turn green health red on a fact the tree cannot repair. Its `--selftest`
# (11/11 known-answer controls) is the part a ladder could run - it needs no corpus.
corpus-landing:
    @python3 scripts/check_corpus_landing.py

# T-392/T-413: THE GENERATION IDENTITY CENSUS. An OPERATOR lane, never a ladder line, for the measured reason the two
# rails above share: its subjects are the two S1 checkpoints (~1.2 GB, UNTRACKED), so a fresh clone has no joint to
# measure and a ladder line would turn green health red on a fact the tree cannot repair. `--record` re-records the
# measured chunk stability (D-2642) when the chunker moves, which is what changes HOW BATCHES JOIN.
generation-identity:
    @python3 scripts/check_generation_identity.py

# A later batch may write 14 of 79 columns; the other 65 are frozen, owed, or need adjudication.
# OPERATOR lane, never a ladder line: the subject is a LIVE store column census plus a cross-label
# population measured against a counted baseline (1 today), so the line would turn green health red
# on a fact no code path can repair until the candidate-raising instrument exists (BUG-1603).
cross-batch-updates:
    @python3 scripts/check_cross_batch_updates.py

# The index of failure SHAPES this repo has already suffered, one page per class, each naming the
# instrument that catches it (D-3575). The shape adapted from an offensive-security skill bundle:
# 58 `hunt-*` skills, ONE PER BUG CLASS, rather than one large skill.
defect-classes:
    @python3 scripts/check_defect_classes.py

# T-390: prove the SOURCE-QUALITY stamp is READ, not only written. The gate: a synthetic row carrying
# the declared HELD value must quarantine on the STAMP with the NLI NEVER CONSULTED - because a
# verifier that agrees with destroyed source text manufactures certification (BUG-1465 measured 758
# ALL-corrupt rows served as CLEAN/entail). Cheap ($0, no model: the probe patches the verifier's own
# model call), so it is a candidate for the ladder once its subject stops moving.
source-quality:
    @python3 scripts/check_source_quality_consumption.py

# The known-answer controls for that rail: a gate that ignores the stamp, one that quarantines
# EVERYTHING, and a second home for the same field must each be SEEN to fail.
source-quality-selftest:
    @python3 scripts/check_source_quality_consumption.py --selftest

# T-467: the OUTCOME limb's absence is measured, not assumed (BUG-1591/D-3557). Read-only sqlite census,
# no model, so it is cheap — but its subject is the gitignored store, so it is not a ladder line.
outcome-limb:
    @python3 scripts/check_outcome_limb.py

outcome-limb-selftest:
    @python3 scripts/check_outcome_limb.py --selftest

# T-398: the loss_origin census is COMPLETE or it is measured as incomplete, never assumed (BUG-1478/D-3488).
# Read-only JSONL census, no model — cheap; its subject is the tracked census but it measures an INCOMPLETE
# state only the repair act (re-convert + regenerate) can fix, so it is not a ladder line.
loss-origin:
    @python3 scripts/check_loss_origin.py

loss-origin-selftest:
    @python3 scripts/check_loss_origin.py --selftest

# T-394: the model call is bounded on the clock and the engine stops when the reader is gone (BUG-1469/D-3474).
# Read-only falsifier of the four wired remedies + the live-wedge receipt; no model, so it is cheap — but it
# measures an UNPROVEN state (the wedge has not run), so it is not a ladder line.
#
# D-3588/BUG-482: THE CLAUSE AND ITS INSTRUMENT ARE ONE COMMAND. `check_deadline_margin.py` owns clause 4 (the
# ledger read of the frozen fixture) and writes the evidence this reader takes, so leaving it reachable only by
# hand made the clause re-derivable in principle and frozen in practice — BUG-482's exact class, on a rail built
# after that bug was filed. Both lines run, cheapest first, and the second is the one that produces evidence.
call-deadline:
    @python3 scripts/check_deadline_margin.py
    @python3 scripts/check_call_deadline.py

call-deadline-selftest:
    @python3 scripts/check_call_deadline.py --selftest
    @python3 scripts/check_deadline_margin.py --selftest

# BUG-482/D-3591: the GATE BUG-482 NAMED HAD NO CALLER, and no ladder seat either. It refuses (exit 3) until 11 of
# its own rows carry a claim_shape_bit and a named elicitor — an owner data-entry fact — so it may not sit in `just
# health` without turning the ladder red on something the ladder cannot act on (D-3273). Its home is this recipe,
# which is exactly what `config/rail_registry.yaml#dormant` declares as its exerciser.
claim-shape:
    @python3 scripts/score_claim_shape_gate.py

# T-396: the S0 provenance stamp is READ, not written and forgotten (BUG-1476/BUG-1477/D-3487).
# Read-only: it reads the S0 checkpoint and three readers' source text — no model, no conversion. RED today by
# design (0 of 592 container rows are stamped); the stamps arrive with T-398's re-conversion.
s0-provenance:
    @python3 scripts/check_s0_provenance_stamp.py

s0-provenance-selftest:
    @python3 scripts/check_s0_provenance_stamp.py --selftest

# T-392: the supersede / content-identity merge layer, proved on FIXTURES before any real book is touched
# (D-3473/D-3476/D-3580). Read-only and model-free: it plans merges over in-memory rows and audits that the
# declared columns and the book-scope entry point actually exist. Prints the live store's column state as an OWED
# reading (the migration is deliberately deferred to the delta's S6, D-3576's reasoning one column set over).
supersede-merge:
    @python3 scripts/check_supersede_merge.py

supersede-merge-selftest:
    @python3 scripts/check_supersede_merge.py --selftest

# ── Progress (owner question, 2026-11-18): "how do I know we actually progress?"
# A DASHBOARD, not a gate — so it needs no controls, but it must never print a plausible number it
# could not read. Every figure below comes from an EXISTING reader; nothing here re-derives a metric
# (C21). The five counters are chosen because none of them can be moved by a declaration:
#   bugs        DISCOVERY rate.  Rising is healthy early and drift if it persists while closure is 0.
#   decidability SHRINK-ONLY debt. Only falls when an instrument is BUILT (D-3547).
#   suite       coverage. The red ceiling has been EMPTY since D-2666; a new failure is fatal.
#   instruments the surface that can PROVE something: ladder guards + defect classes with a live catcher.
#   refusals    irreversible acts the gates REFUSED. A number that only rises when the gates work.
progress:
    @echo "=== Maxwell OS progress ==="
    @echo "HEAD            `git log -1 --format='%h %s'`"
    @echo "commits today   `git log --since='today 00:00' --oneline | wc -l | tr -d ' '`"
    @python3 scripts/bug_status.py 2>&1 | head -1 | sed 's/^/bugs            /'
    @python3 scripts/check_task_decidability.py 2>&1 | grep -o "outstanding axis: [0-9]* = 0 undecidable + [0-9]* owed, against a shrink-only ceiling of [0-9]*" | sed 's/^/decidability    /'
    @python3 scripts/check_tests.py --check 2>&1 | grep -o "^ok tests: [0-9]* collected ([^)]*), [0-9]* passed, [0-9]* declared red" | sed 's/^/suite           /'
    @python3 -c "import yaml;g=len(yaml.safe_load(open('config/rail_registry.yaml'))['guards']);d=len(yaml.safe_load(open('config/defect_classes.yaml'))['classes']);print(f'instruments     {g} ladder guard(s) + {d} defect class(es), every class with a reachable catcher')"
    @echo "archive gate    python3 pipeline/safe_delete.py refuses any path with a LIVE reader"
