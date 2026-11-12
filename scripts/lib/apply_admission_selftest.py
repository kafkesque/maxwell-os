"""THE APPLIER'S KNOWN-ANSWER CONTROLS - moved VERBATIM out of `scripts/apply_admission.py` (T-221/BUG-746).

WHY THEY LIVE HERE. The applier passed the deep reviewer's 100,000-char cap and a file that cannot be reviewed cannot
be committed, so the test moved out and the writer stayed. The body runs in the NAMESPACE OF THE MODULE IT CONTROLS:
`selftest()` binds every name the applier exposes into this module's globals when it is called, so the controls keep
calling the real `apply_run`, `apply_row`, `decided_acts`, ... instead of a copy of them. That binding is the whole
trick, and it is stated here rather than hidden: a test that ran against an import-time copy would keep passing while
the writer changed underneath it.

ONE LINE IN THE MOVED BODY IS NOT VERBATIM, and it is the interesting one: the BUG-881 control read
`Path(__file__)`, which in this module is THIS file. A control that silently begins checking a different file is the
exact failure that control exists to catch, so it now names its subject (`_app.__file__`).
"""
from __future__ import annotations

import ast
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # the body's names: BOUND AT CALL TIME by `selftest()`, NAMED HERE so the module is
    # statically readable (a module whose 49 bindings are invisible to every analyser is a module no rail
    # can check). The runtime binding is the loop in `selftest()` below; this is its declaration.
    from apply_admission import (  # noqa: F401
        _PROJECT_ROOT,
        POLICY,
        RC_FATAL,
        RC_OK,
        RC_OWNER_OWED,
        UTC,
        ApplierError,
        _app,
        acceptance_plan,
        acceptance_template,
        admitted_bytes,
        append_receipt,
        applier_policy,
        applier_rc,
        apply_row,
        asking_line,
        ast,
        batch_rc,
        census,
        conversion_argv,
        datetime,
        decided_acts,
        declared_identity,
        declared_state,
        json,
        load_acceptance,
        name_held_policy,
        newest,
        plan_admission,
        quarantine_copy,
        read_receipts,
        receipt_index,
        receipt_path,
        resolve_root,
        s0_outcome_tokens,
        same_bytes_policy,
        scope_digest,
        selected_rows,
        sha256_bytes,
        sign,
        signature_path,
        split_decided,
        stamp,
        standing_policy,
        standing_refusals,
        target_paths,
        tempfile,
        text_probe_identity,
        verdict_lines,
        verify_rows,
        verify_scope,
    )


def shadowed_module_names(source: str) -> list[str]:
    """Local bindings that shadow a module-level callable of the SAME file — the defect class of BUG-881.

    WHY a class and not the instance: `stamp = datetime.now(...)` inside `run()` made the module's own
    `stamp(...)` call a `TypeError: 'str' object is not callable` at the moment the operator ran the ACT.
    No control caught it because the controls called `stamp()` directly — they tested the UNIT, the crash lived
    in the COMPOSITION. A name bound locally over a module-level callable is unreachable from that point on, and
    Python reports it only when that line finally executes. So the check is static, whole-file, and reads the
    file's own bytes: it names every function/class of module scope that some function binds over.
    """
    tree = ast.parse(source)
    module_level = {node.name for node in tree.body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    findings: list[str] = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        bound: set[str] = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Assign):
                targets: list[ast.expr] = list(node.targets)
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For)):
                targets = [node.target]
            else:
                continue
            bound.update(t.id for t in targets if isinstance(t, ast.Name))
        findings += [f"{fn.name}:{name}" for name in sorted((bound & module_level) - {fn.name})]
    return findings


# ---------------------------------------------------------------------------------------------------------------------
# THE RUN
# ---------------------------------------------------------------------------------------------------------------------


def selftest() -> int:
    """Run the applier's own controls against the applier (T-221/BUG-746: the test moved, the subject did not)."""
    import apply_admission as _app  # late: the applier imports THIS module for its `--selftest` dispatch
    _g = globals()
    _g["_app"] = _app  # the body names its subject through `_app` (see the BUG-881 control)
    for _name in dir(_app):
        if not _name.startswith("__"):
            _g.setdefault(_name, getattr(_app, _name))
    return _selftest_body()


def _selftest_body() -> int:
    """Known-answer controls over a FIXTURE tree: no library file and no receipt of the owner's is touched."""
    checks: list[tuple[str, bool]] = []

    def expect(label: str, condition: bool, detail: str = "") -> None:
        checks.append((label, bool(condition)))
        if not condition:
            print(f"FAIL {label} {detail}")

    def _refuses(call) -> bool:
        """Did this governed act REFUSE? A refusal is the evidence; a return value is not (C16)."""
        try:
            call()
        except ApplierError:
            return True
        return False

    def _refusal(call) -> str:
        """The SENTENCE a governed act refused with — a refusal that does not RESOLVE cannot be acted on (D-3034)."""
        try:
            call()
        except ApplierError as exc:
            return str(exc)
        return ""

    import yaml

    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = Path(tmp)
        corpus = tmp_root / "corpus"
        library = tmp_root / "library"
        (corpus / "DOMAIN 1 Test").mkdir(parents=True)
        (library / "epub" / "DOMAIN 1 Test").mkdir(parents=True)
        source = library / "epub" / "DOMAIN 1 Test" / "A Work.epub"
        #: BUG-886: a fixture container must be OPENABLE — the ACT now asks the bytes before it copies, so a fake
        #: `.epub` would make every control below read as a corruption refusal instead of whatever it tests.
        import zipfile
        with zipfile.ZipFile(source, "w") as book:
            book.writestr("mimetype", "application/epub+zip")
            book.writestr("META-INF/container.xml", "<container/>")
        md_source = library / "epub" / "DOMAIN 1 Test" / "A Note.md"
        md_source.write_text("# a note\n" + "text " * 200, encoding="utf-8")

        rows = [
            {"path": str(source), "rel": "books/epub/DOMAIN 1 Test/A Work.epub", "root": "books", "kind": "epub",
             "key": "a work", "bytes": source.stat().st_size,
             "target": str(corpus / "DOMAIN 1 Test" / "A Work.md")},
            {"path": str(md_source), "rel": "books/epub/DOMAIN 1 Test/A Note.md", "root": "books", "kind": "md",
             "key": "a note", "bytes": md_source.stat().st_size,
             "target": str(corpus / "DOMAIN 1 Test" / "A Note.md")},
        ]
        plan_file = tmp_root / "ADMISSION_PLAN_TEST.json"
        plan_file.write_text(json.dumps({"rows": rows}), encoding="utf-8")
        digest = sha256_bytes(plan_file)
        decl = {"accept_modes": ["all", "listed"],
                "accept_required": ["schema_version", "plan", "plan_sha256", "scope_sha256", "accepted_by",
                                    "accepted_on", "mode"],
                "accept_by_identity": str(tmp_root / "owner_identity.yaml"),
                "accept_extension": ".yaml", "receipt_prefix": str(tmp_root / "receipts" / "ADMISSION_APPLIED_"),
                "receipt_extension": ".jsonl", "command": "python3 scripts/apply_admission.py",
                "authority": "D-3068", "accept_prefix": str(tmp_root / "ADMISSION_ACCEPTED_"),
                #: BUG-923: the fixture declares the state vocabulary, the S0 outcome tokens and the exit-code
                #: mapping the way the gate does — they are REQUIRED by the writer, so a fixture that omitted them
                #: would test a writer nobody runs.
                "states": ["run", "would_apply", "applied", "already_applied", "duplicate_of_admitted", "refused",
                           "failed", "skipped", "deferred", "summary"],
                "same_bytes": {"state": "duplicate_of_admitted", "evidence": "source_sha256",
                               "meaning": "these exact bytes are already admitted under another corpus path",
                               "absent_target_means": "the receipt names an output that is NOT on disk: convert it "
                                                       "again rather than write it off (BUG-920)"},
                "name_held": {"state": "deferred", "indexes": ["corpus_index", "ingest_records"],
                              "meaning": "the corpus already holds this NAME with other bytes: the owner's word",
                              "bytes_win": "a row whose bytes are admitted is a duplicate, whatever its name",
                              "absent_means": "no index holds it: unreadable, which is a per-row refusal"},
                "s0_outcome_tokens": {
                    "skipped": {"token": "S0_SKIPPED_IMAGE_HEAVY", "meaning": "no text layer (owner policy)"},
                    "deferred": {"token": "deferred_for_identity", "meaning": "the door deferred it: owner word owed"},
                },
                "exit_codes": {"fatal_states": ["refused", "failed"], "owner_owed_states": ["deferred"]},
                "accept_by_placeholder": "<your name>",
                #: BUG-886/D-3071: the declared probes and the declared quarantine. Both are REQUIRED by the
                #: writer (an absent one is FATAL), so the fixture declares them the way the gate does.
                "container_integrity": {"probes": {".epub": "zip", ".pdf": "pdf", ".md": "none"}},
                "quarantine_prefix": str(tmp_root / "quarantine"),
                #: BUG-973 limb 2: a deterministic S0 refusal is recorded in the DECLARED disposition record, so the
                #: fixture declares the same two keys the gate's `admission` block does (an absent one is FATAL).
                "admission_disposition_prefix": str(tmp_root / "ADMISSION_DISPOSITION_"),
                "disposition_reasons": ["out_of_scope_by_kind", "not_a_work", "conversion_refused_permanently"],
                #: D-3452: the door's plan prefix and the CLASS authorisation, both fixture-scoped for the same
                #: reason as every other path here — the controls must never touch the live governance tree.
                "plan_prefix": str(tmp_root / "ADMISSION_PLAN_"),
                #: BUG-1420: the fixture hands down the patterns the way `applier_policy` does — read ONCE from the
                #: live policy, never re-read per row. A fixture that omitted them would test a writer nobody runs.
                "name_patterns": plan_admission.name_patterns(census.policy(POLICY)),
                "standing_acceptance": {
                    "authority": "D-3452",
                    "owner_word": "2026-11-12 (verbatim): \"7. ok I approve\"",
                    "enabled": True,
                    "command": "python3 scripts/apply_admission.py --sign --standing",
                    "scope": "every row on the door's CURRENT plan, and nothing else",
                    "signs_as": "the declared owner identity, never a name typed on the command line",
                    "modes": ["all"],
                    "never": ["a row the door did not emit", "a refusal, a deferral or a disposition"],
                    "revoke": "set `enabled: false`",
                }}

        accept_file = tmp_root / "ADMISSION_ACCEPTED_TEST.yaml"
        base_accept = {"schema_version": "1.0", "plan": str(plan_file), "plan_sha256": digest,
                       "scope_sha256": scope_digest(rows), "accepted_by": "selftest", "accepted_on": "2026-10-17",
                       "mode": "all", "rows": [row["rel"] for row in rows]}
        accept_file.write_text(yaml.safe_dump(base_accept), encoding="utf-8")

        # 1. D-3072: THE WORD PINS THE ACTS. MEASURED 2026-10-17, twice in one sitting: a signature pinned to the
        #    plan FILE was voided by ANY re-derivation (a probe added, a class count that moved, a timestamp), and
        #    re-printing the signature reset `accepted_by` to the placeholder the applier then refused. Two-sided by
        #    construction: a plan whose ACTS moved must still be REFUSED (naming the row), and a plan re-derived
        #    with identical acts must PASS, or "fixed" becomes "authorised anything".
        moved = dict(base_accept, scope_sha256="0" * 64)
        moved_file = tmp_root / "MOVED.yaml"
        moved_file.write_text(yaml.safe_dump(moved), encoding="utf-8")
        refused, told = False, ""
        try:
            verify_scope(load_acceptance(moved_file, plan_file, digest, decl), plan_file, digest, rows, rows, decl)
        except ApplierError as exc:
            refused, told = True, str(exc)
        expect("a_signature_whose_ACTOR_SCOPE_moved_is_FATAL_and_NAMES_the_change",
               refused and "authorises a DIFFERENT set of acts" in told, told)

        rederived = tmp_root / "ADMISSION_PLAN_REDERIVED.json"
        rederived.write_text(json.dumps({"rows": rows, "generated": "2026-10-17T15:00:00Z",
                                         "counts": {"admit_candidate": 2}}), encoding="utf-8")
        expect("a_re_derived_plan_with_the_SAME_acts_STILL_MATCHES_the_word",
               verify_scope(base_accept, rederived, sha256_bytes(rederived), rows, rows, decl) == "scope")
        expect("a_plan_whose_BYTES_are_the_signed_ones_is_proved_by_its_DIGEST",
               verify_scope(base_accept, plan_file, digest, rows, rows, decl) == "digest")

        shrunk = [rows[0]]
        refused, told = False, ""
        try:
            verify_scope(base_accept, plan_file, digest, rows, shrunk, decl)
        except ApplierError as exc:
            refused, told = True, str(exc)
        expect("a_plan_that_LOST_an_authorised_row_is_FATAL_and_names_it",
               refused and "authorised row(s) the plan no longer holds" in told, told)
        expect("a_signature_that_pins_NO_scope_is_REFUSED",
               _refuses(lambda: verify_scope(dict(base_accept, scope_sha256=""), plan_file, digest, rows, rows, decl)))

        # 1b. BUG-888: a signature that carries the TEMPLATE'S OWN PLACEHOLDER resolved to nothing and was applied
        #     (MEASURED 2026-10-17: the owner's first acceptance held `accepted_by: <your name>`). The name is the
        #     whole authorisation, so an unresolvable one is refused - and a real name still passes (two-sided: a
        #     check that refused every signature would refuse the owner's own act).
        unsigned = dict(base_accept, accepted_by="  <your name>  ")
        unsigned_file = tmp_root / "UNSIGNED.yaml"
        unsigned_file.write_text(yaml.safe_dump(unsigned), encoding="utf-8")
        refused = False
        try:
            load_acceptance(unsigned_file, plan_file, digest, decl)
        except ApplierError:
            refused = True
        expect("a_signature_carrying_the_TEMPLATE_PLACEHOLDER_is_REFUSED", refused)
        expect("a_signature_with_a_REAL_name_still_passes",
               load_acceptance(accept_file, plan_file, digest, decl)["accepted_by"] == "selftest")

        # 2. a row the signature names but the plan does not hold is FATAL
        listed = dict(base_accept, mode="listed", rows=["books/epub/DOMAIN 1 Test/GHOST.epub"])
        listed_file = tmp_root / "LISTED.yaml"
        listed_file.write_text(yaml.safe_dump(listed), encoding="utf-8")
        acc = load_acceptance(listed_file, plan_file, digest, decl)
        refused = False
        try:
            selected_rows({"rows": rows}, acc)
        except ApplierError:
            refused = True
        expect("a_row_absent_from_a_LISTED_acceptance_is_FATAL", refused)

        # 3. dry run writes nothing
        before = sorted(str(p) for p in tmp_root.rglob("*"))
        index = receipt_index(decl)
        dry = apply_row(rows[0], corpus, decl, index, apply=False, convert=False)
        after = sorted(str(p) for p in tmp_root.rglob("*"))
        expect("a_dry_run_writes_no_file_and_no_receipt", before == after and dry["state"] == "would_apply",
               dry["state"])

        # 3b. BUG-882: the DRY RUN prices the work — it does not READ it. A source rewritten to the SAME size with
        #     different bytes stays invisible to the dry run (empty digest) and is caught by the ACT, which takes
        #     the digest because the digest is EVIDENCE of the act. This is the control that a hash cannot creep
        #     back in front of `apply`: on this Dropbox-backed library it read 8.0 GiB and STALLED a pricing run.
        twin = library / "epub" / "DOMAIN 1 Test" / "A Twin.md"
        twin.write_text("AAAA" * 100, encoding="utf-8")
        twin_row = dict(rows[0], path=str(twin), rel="books/epub/DOMAIN 1 Test/A Twin.md", key="a twin", kind="md",
                        bytes=twin.stat().st_size, target=str(corpus / "DOMAIN 1 Test" / "A Twin.md"))
        twin.write_text("BBBB" * 100, encoding="utf-8")  # same size, different bytes
        index = receipt_index(decl)
        priced = apply_row(twin_row, corpus, decl, index, apply=False, convert=False)
        expect("a_dry_run_does_NOT_read_the_source_bytes",
               priced["state"] == "would_apply" and priced["source_sha256"] == "",
               (priced["state"], priced["source_sha256"]))
        index = receipt_index(decl)
        acted = apply_row(twin_row, corpus, decl, index, apply=True, convert=False)
        expect("the_ACT_takes_the_source_digest", acted["state"] == "applied"
               and acted["source_sha256"] == sha256_bytes(twin), (acted["state"], acted["source_sha256"][:12]))

        # 4. a defective name is refused even when the plan carries it — through the WRITER, not a lookup
        bad_source = library / "epub" / "DOMAIN 1 Test" / "A Work (z-lib.org).epub"
        bad_source.write_bytes(b"EPUB-BYTES" * 100)
        bad_row = dict(rows[0], path=str(bad_source), rel="books/epub/DOMAIN 1 Test/A Work (z-lib.org).epub",
                       key="a work (z-lib.org)", bytes=bad_source.stat().st_size,
                       target=str(corpus / "DOMAIN 1 Test" / "A Work (z-lib.org).md"))
        patterns = plan_admission.name_patterns(census.policy(POLICY))
        expect("the_declared_pattern_set_matches_a_marker_name", bool(census.classify(bad_source.name, patterns)))
        expect("a_clean_name_is_not_refused_by_the_pattern_set", not census.classify("A Work.epub", patterns))
        index = receipt_index(decl)
        defective = apply_row(bad_row, corpus, decl, index, apply=True, convert=False)
        expect("a_defective_name_is_REFUSED_even_if_the_plan_carries_it",
               defective["state"] == "refused" and "repair first" in defective["reason"], defective["state"])

        # 5. apply copies the bytes and KEEPS the source
        index = receipt_index(decl)
        done = apply_row(rows[1], corpus, decl, index, apply=True, convert=False)  # native markdown: no S0
        md_target = corpus / "DOMAIN 1 Test" / "A Note.md"
        expect("an_applied_row_copies_the_bytes_and_KEEPS_the_source",
               done["state"] == "applied" and md_target.read_bytes() == md_source.read_bytes()
               and md_source.is_file(), done["state"])

        # 6. the receipt accounts for it, so a rerun is already_applied, not a refusal
        tmp_receipt = receipt_path(decl, "TEST")
        append_receipt(tmp_receipt, done)
        index = receipt_index(decl)
        again = apply_row(rows[1], corpus, decl, index, apply=False, convert=False)
        expect("a_target_a_receipt_accounts_for_is_already_applied", again["state"] == "already_applied",
               again["state"])

        # 7. an unexplained target is REFUSED and its bytes survive
        unexplained = corpus / "DOMAIN 1 Test" / "A Work.md"
        unexplained.write_text("SOMEONE ELSE WROTE THIS", encoding="utf-8")
        index = receipt_index(decl)
        blocked = apply_row(rows[0], corpus, decl, index, apply=True, convert=False)
        expect("an_existing_target_with_no_receipt_is_REFUSED_and_its_bytes_survive",
               blocked["state"] == "refused" and unexplained.read_text(encoding="utf-8") == "SOMEONE ELSE WROTE THIS",
               blocked["state"])

        # 8. a source whose bytes changed is refused
        changed = dict(rows[1], bytes=1)
        index = receipt_index(decl)
        stale = apply_row(changed, corpus, decl, index, apply=False, convert=False)
        expect("a_source_whose_bytes_changed_is_REFUSED", stale["state"] == "refused", stale["state"])

        # 9. an escape from the corpus home is FATAL
        escaped = False
        try:
            target_paths(dict(rows[0], target=str(tmp_root / "elsewhere" / "x.md")), corpus)
        except ApplierError:
            escaped = True
        expect("a_target_outside_the_declared_corpus_home_is_FATAL", escaped)

        # 10. the conversion command names S0 and the row's OWN path below the corpus home
        argv = conversion_argv(corpus / "DOMAIN 1 Test" / "A Work.epub", corpus)
        expect("the_conversion_command_names_S0_and_the_row_own_path",
               argv[-1] == str(Path("DOMAIN 1 Test") / "A Work.epub") and argv[1].endswith("stage0_convert.py"),
               argv)

        # 11. the receipt carries what a later reader needs — including the RUN's identity, via stamp()
        stamped = stamp(done, {"plan": str(plan_file), "plan_sha256": digest, "accept": str(accept_file),
                               "pipeline_commit": "selftest"})
        expect("the_receipt_carries_source_target_key_and_digests",
               all(key in stamped for key in ("source", "container_target", "md_target", "key", "md_sha256",
                                              "pipeline_commit", "plan_sha256", "schema_version", "gen_model")),
               sorted(stamped))

        # 12. the writer owns no prefix of its own: both come from the declaration it was handed
        expect("the_accept_and_receipt_prefixes_come_from_the_declaration",
               str(resolve_root(decl["receipt_prefix"])).startswith(str(tmp_root))
               and str(resolve_root(decl["accept_prefix"])).startswith(str(tmp_root)))

        # 13. the printed template is a VALID signature for THIS plan, pinned to the live digest
        rendered = yaml.safe_load(acceptance_template(plan_file, digest, rows))
        expect("the_acceptance_template_parses_and_pins_the_live_digest",
               rendered["plan_sha256"] == digest and rendered["mode"] == "all"
               and rendered["plan"] == str(plan_file)
               and rendered["scope_sha256"] == scope_digest(rows)
               and rendered["rows"] == [row["rel"] for row in rows], rendered)

        # 14. BUG-881: no local binding shadows a module-level callable of THIS file (the class, not the instance).
        #     The instance was `stamp = <str>` inside run(), which made the module's own stamp() uncallable — and
        #     control 11 below WOULD NOT SEE IT, because it called stamp() directly: the unit, not the composition.
        planted = ("def stamp(r, h):\n    return r\n\n\ndef run():\n    stamp = 'a string'\n"
                   "    return stamp({}, {})\n")
        expect("the_shadow_detector_FINDS_a_planted_shadow",
               shadowed_module_names(planted) == ["run:stamp"], shadowed_module_names(planted))
        expect("a_clean_module_reports_no_shadow", shadowed_module_names("def f():\n    return 1\n") == [])
        #: T-221: the control names its SUBJECT now that it lives in its own module - `__file__` here is the test,
        #: and a control that quietly checked the test instead of the writer is the failure it exists to catch.
        own = Path(_app.__file__).read_text(encoding="utf-8")
        expect("THIS_file_binds_no_local_that_shadows_a_module_callable",
               shadowed_module_names(own) == [], shadowed_module_names(own))

        # 16. BUG-886/D-3071: a container whose BYTES do not open is REFUSED BEFORE A BYTE IS COPIED. The plan may be
        #     OLDER than the bytes it priced, and this ACT is where trusting a suffix is actually paid for (MEASURED
        #     2026-10-17: 137 MB copied into the corpus, then S0 failed). TWO-SIDED by construction: control 3 above
        #     drives the SAME row through the SAME probe on a VALID epub and must still read `would_apply`, so a
        #     probe that refused every container would turn that control red.
        truncated = library / "epub" / "DOMAIN 1 Test" / "A Truncated Download.epub"
        truncated.write_bytes(b"PK\x03\x04\x14\x00\x00\x00\x08\x00" + b"\x00" * 512)
        broken_row = dict(rows[0], path=str(truncated), rel="books/epub/DOMAIN 1 Test/A Truncated Download.epub",
                          key="a truncated download", bytes=truncated.stat().st_size,
                          target=str(corpus / "DOMAIN 1 Test" / "A Truncated Download.md"))
        index = receipt_index(decl)
        corrupt = apply_row(broken_row, corpus, decl, index, apply=True, convert=True)
        expect("a_source_whose_bytes_do_not_OPEN_is_REFUSED_before_a_byte_is_copied",
               corrupt["state"] == "refused" and "cannot OPEN" in corrupt["reason"]
               and not (corpus / "DOMAIN 1 Test" / "A Truncated Download.epub").exists(),
               corrupt["state"])

        # 17. BUG-887/D-3071: a row whose S0 run produces NO work leaves NOTHING in the corpus — the copy is MOVED to
        #     the declared quarantine, never deleted (R-D410) and never left where the next plan would read its key
        #     as `already_in_the_corpus`. MEASURED: the owner's first tranche left a 137 MB container that then made
        #     `Stage 0 FAILED: 1/941 ... > max_failed_ratio=0.0` true for every later run.
        doomed = dict(rows[0], rel="books/epub/DOMAIN 1 Test/A Work.epub", key="a doomed work",
                      target=str(corpus / "DOMAIN 1 Test" / "A Doomed Work.md"))
        index = receipt_index(decl)
        failed = apply_row(doomed, corpus, decl, index, apply=True, convert=True, run_stamp="TESTSTAMP")
        quarantine = tmp_root / "quarantine" / "TESTSTAMP"
        expect("a_row_whose_S0_run_produced_no_work_leaves_NO_container_in_the_corpus",
               failed["state"] == "failed"
               and not Path(failed["container_target"]).exists()
               #: BUG-936: asserted as a PROPERTY, never as a path SHAPE — the first version required the flat
               #: `quarantine/<stamp>/<name>` and went red the moment the folder dimension was restored, which is
               #: a control measuring the bug instead of the rule. What must hold: the corpus holds no attempt, and
               #: the bytes still exist somewhere under the run's own quarantine home.
               and any(Path(p).is_file() for p in failed.get("quarantine") or [])
               and all(str(quarantine) in p for p in failed.get("quarantine") or []),
               (failed["state"], failed.get("quarantine")))

        # 17b. BUG-973 limb 2: the SAME deterministic failure is ALSO a PERMANENT disposition, so the next plan reads
        #      it `disposed` instead of re-proposing the row. The record carries the reason from the DECLARED
        #      vocabulary and the row's ABSOLUTE source path (the string `plan_admission.disposed_sets()` joins on).
        disp_file = tmp_root / "ADMISSION_DISPOSITION_TESTSTAMP.jsonl"
        disp_lines = disp_file.read_text(encoding="utf-8").splitlines() if disp_file.is_file() else []
        expect("a_deterministic_conversion_failure_is_ALSO_recorded_as_a_PERMANENT_disposition",
               len(disp_lines) == 1
               and json.loads(disp_lines[0]).get("reason") == "conversion_refused_permanently"
               and json.loads(disp_lines[0]).get("source") == doomed["path"],
               (disp_lines, doomed["path"]))

        # 18. D-3072/BUG-892: THE OWNER'S WORD IS ONE COMMAND, AND IT IS GIVEN ONCE. MEASURED 2026-10-17: the name
        #     lived inside a file the tool PRINTS, so every re-derivation reset it to the placeholder and the applier
        #     refused a word already given — the owner ran the same command twice and got the same refusal. Four
        #     sides: a placeholder is refused, a real name is written ONCE and reused, the identity cannot be
        #     silently swapped, and the file the command writes is accepted by the applier that reads it.
        import contextlib
        import io

        def quiet_sign(who: str) -> int:
            with contextlib.redirect_stdout(io.StringIO()):
                return sign(plan_file, decl, who, "all", None)

        identity = resolve_root(str(decl["accept_by_identity"]))
        signed_file = resolve_root(
            f"{decl['accept_prefix']}{datetime.now(UTC).strftime('%Y%m%d')}{decl['accept_extension']}")
        expect("a_signed_word_refuses_a_PLACEHOLDER_or_an_empty_name",
               _refuses(lambda: sign(plan_file, decl, "<your name>", "all", None))
               and _refuses(lambda: sign(plan_file, decl, "   ", "all", None)))
        expect("ONE_command_writes_the_IDENTITY_and_pins_the_LIVE_ACTS",
               quiet_sign("A Human") == RC_OK
               and identity.is_file() and declared_identity(decl) == "A Human"
               and signed_file.is_file()
               and yaml.safe_load(signed_file.read_text(encoding="utf-8"))["scope_sha256"] == scope_digest(rows))
        expect("the_word_that_command_writes_is_ACCEPTED_by_the_applier_that_reads_it",
               verify_scope(load_acceptance(signed_file, plan_file, digest, decl), plan_file, digest, rows, rows,
                            decl) == "digest")
        expect("a_DIFFERENT_name_CANNOT_silently_replace_the_declared_identity",
               _refuses(lambda: sign(plan_file, decl, "Somebody Else", "all", None))
               and declared_identity(decl) == "A Human")
        expect("re_signing_the_SAME_name_is_IDEMPOTENT_and_never_a_second_identity",
               quiet_sign("A Human") == RC_OK and declared_identity(decl) == "A Human")

        # 19. D-3452 (2026-11-12): THE OWNER'S WORD, GIVEN ONCE TO A CLASS INSTEAD OF AGAIN TO EVERY BATCH. The
        #     owner's question was not "admit these 194" but "will this happen automatically in the future?". Five
        #     sides are asserted, each one a way the delegation could become WIDER than the class it names: it is
        #     refused when the declaration is off (and the refusal says REVOKED, so a switched-off delegation cannot
        #     read as an absent one), it may never select rows, it may only speak for the door's CURRENT plan, it
        #     may never invent an identity, and the word it writes is ACCEPTED by the same loader and scope check
        #     the human word goes through — carrying WHICH authority spoke, so a later audit can tell them apart.
        def quiet_standing(path: Path = plan_file, d: dict = None) -> int:  # type: ignore[assignment]
            with contextlib.redirect_stdout(io.StringIO()):
                return sign(path, d or decl, "", "all", None, standing=True)

        off = dict(decl, standing_acceptance=dict(decl["standing_acceptance"], enabled=False))
        expect("a_STANDING_word_is_REFUSED_while_the_class_is_DISABLED_and_the_refusal_says_REVOKED",
               "REVOKED" in _refusal(lambda: sign(plan_file, off, "", "all", None, standing=True)),
               _refusal(lambda: sign(plan_file, off, "", "all", None, standing=True)))
        expect("a_STANDING_word_ENABLED_is_accepted_and_writes_a_real_signature",
               quiet_standing() == RC_OK)
        expect("a_STANDING_word_may_never_SELECT_rows",
               "may not select rows" in _refusal(lambda: sign(plan_file, decl, "", "listed", None, standing=True)))
        expect("an_ENABLED_value_that_is_not_a_BOOLEAN_is_REFUSED_and_never_delegates_by_accident",
               _refuses(lambda: standing_policy(dict(decl, standing_acceptance=dict(
                   decl["standing_acceptance"], enabled="yes"))))
               and standing_policy(decl)["enabled"] is True)
        #: THE STALE-PLAN CONTROL IS TWO-SIDED: a NEWER plan on disk makes the older one a BATCH (refused), and the
        #: removal of that newer plan restores the positive reading — so "current" is a measurement, not a claim.
        newer = tmp_root / "ADMISSION_PLAN_TEST2.json"
        newer.write_text(plan_file.read_text(encoding="utf-8"), encoding="utf-8")
        stale_refusal = _refusal(lambda: sign(plan_file, decl, "", "all", None, standing=True))
        newer.unlink()
        expect("a_STANDING_word_authorises_the_DOORs_CURRENT_plan_and_REFUSES_a_historical_one",
               "CURRENT answer" in stale_refusal and quiet_standing() == RC_OK, stale_refusal)
        nameless = dict(decl, accept_by_identity=str(tmp_root / "absent_identity.yaml"))
        nameless_refusal = _refusal(lambda: sign(plan_file, nameless, "", "all", None, standing=True))
        expect("a_STANDING_word_NEVER_invents_an_identity_and_REFUSES_when_none_is_declared",
               "invents a signer" in nameless_refusal
               and standing_policy(decl)["signs_as"].startswith("the declared owner identity"),
               nameless_refusal)
        #: THE WORD IS THE SAME KIND OF DOCUMENT AS A HUMAN'S: the loader reads it, the scope check proves it, and
        #: the only difference is that it NAMES its authority — so "who admitted this" stays answerable. The NEWEST
        #: standing file is the one read: a re-signing is append-only (BUG-925), so a repeat is a new file, never
        #: an overwrite of the one a running batch's receipt already pins.
        standing_files = [p for p in sorted((tmp_root).glob("ADMISSION_ACCEPTED_*.yaml"))
                          if yaml.safe_load(p.read_text(encoding="utf-8")).get("standing")]
        newest_standing = yaml.safe_load(standing_files[-1].read_text(encoding="utf-8")) if standing_files else {}
        expect("the_standing_word_it_writes_names_its_AUTHORITY_and_is_accepted_by_the_APPLIER",
               len(standing_files) >= 1
               and newest_standing.get("authority") == "D-3452"
               and newest_standing.get("scope_sha256") == scope_digest(rows)
               and verify_scope(load_acceptance(standing_files[-1], plan_file, digest, decl), plan_file, digest,
                                rows, rows, decl) == "digest",
               [p.name for p in standing_files])
        # 19b. BUG-1418 (2026-11-12): S0's TEXT-LAYER QUESTION IS ASKED BEFORE THE COPY IS SPENT. MEASURED over the
        #      last three receipts: 44 of 135 rows were `skipped` for "no extractable text layer" and EVERY ONE had
        #      already been copied into the corpus and moved out to the quarantine — the copy was paid to learn a
        #      fact ~1 s of reading answers. The probe is monkeypatched, so this control tests THIS decision and not
        #      whether poppler happens to be installed on the machine; four sides are asserted: a scan is refused
        #      BEFORE the copy (no container on disk, nothing in the quarantine), a book with text is untouched,
        #      a probe that cannot run (None) never drops a book, and a policy other than `skip` is not second-guessed.
        import pipeline.stage0_convert as _s0
        pdf_source = library / "pdf" / "DOMAIN 1 Test" / "A Scan.pdf"
        pdf_source.parent.mkdir(parents=True, exist_ok=True)
        #: a MINIMAL real PDF: the precheck is patched, but the row must still pass every earlier question (bytes,
        #: size, name, targets), so the fixture has to be a file the applier will actually walk.
        pdf_source.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
        pdf_row = {"path": str(pdf_source), "rel": "books/pdf/DOMAIN 1 Test/A Scan.pdf", "root": "books",
                   "kind": "pdf", "key": "a scan", "bytes": pdf_source.stat().st_size,
                   "target": str(corpus / "DOMAIN 1 Test" / "A Scan.md")}
        real_probe = _s0.probe_text_layer
        try:
            _s0.probe_text_layer = lambda _p: (3, 12)
            scan_row = apply_row(pdf_row, corpus, decl, {}, apply=True, convert=True, run_stamp="T1418a")
            scan_target = target_paths(pdf_row, corpus)[0]
            expect("a_SCAN_is_decided_BEFORE_the_copy_and_NOTHING_is_copied_or_quarantined",
                   scan_row["state"] == "skipped" and "BEFORE the copy" in scan_row["reason"]
                   and not scan_target.exists() and not scan_row.get("quarantine")
                   and scan_row.get("probe") == text_probe_identity(),
                   (scan_row["state"], scan_row["reason"][:120], scan_target.exists()))
            _s0.probe_text_layer = lambda _p: (5000, 2)
            text_row = apply_row(pdf_row, corpus, decl, {}, apply=True, convert=False, run_stamp="T1418b")
            expect("a_BOOK_THAT_READS_TEXT_is_untouched_by_the_precheck_and_still_copies",
                   text_row["state"] != "skipped" and target_paths(pdf_row, corpus)[0].exists(),
                   (text_row["state"], text_row["reason"][:120]))
            target_paths(pdf_row, corpus)[0].unlink()
            _s0.probe_text_layer = lambda _p: None
            unknown_row = apply_row(pdf_row, corpus, decl, {}, apply=True, convert=False, run_stamp="T1418c")
            expect("a_probe_that_CANNOT_RUN_never_drops_a_book_and_the_row_proceeds_as_before",
                   unknown_row["state"] != "skipped", unknown_row["state"])
            target_paths(pdf_row, corpus)[0].unlink()
        finally:
            _s0.probe_text_layer = real_probe
        #: THE POLICY DECIDES, NOT THIS MODULE (C12): with `scan_policy: ocr` the same 3-char reading must NOT be
        #: turned into a skip here, because OCR is a stage decision and a precheck may never pre-empt it.
        import lib.admission_precheck as _pre
        real_policy = _pre.S0_TEXT_SCAN_POLICY
        try:
            _pre.S0_TEXT_SCAN_POLICY = "ocr"
            _s0.probe_text_layer = lambda _p: (3, 12)
            expect("a_DECLARED_POLICY_other_than_skip_is_NEVER_second_guessed_by_the_precheck",
                   _pre.precopy_text_refusal(pdf_source, "pdf") is None)
        finally:
            _pre.S0_TEXT_SCAN_POLICY = real_policy
            _s0.probe_text_layer = real_probe

        # 19c. BUG-1420 (2026-11-12): THE GATE IS READ ONCE PER RUN, NEVER PER ROW. MEASURED while a 143-row batch
        #      ran and a declaration could not land: `apply_row` re-derived the name patterns with
        #      `census.policy(POLICY)`, i.e. it re-read the declaration FILE on every act. Two defects in one line —
        #      a batch froze every declaration for hours, and one signed run could be decided by two policies. The
        #      control reads the SOURCE (like BUG-895's label control), because the defect is a call site and no
        #      fixture can prove the ABSENCE of one; it is two-sided: `run()` must still read the gate, or "read
        #      once" would be satisfied by reading nowhere.
        _src = Path(_app.__file__).read_text(encoding="utf-8")
        _apply = _src[_src.index("def apply_row("):]
        _apply = _apply[:_apply.index("\ndef ")] if "\ndef " in _apply else _apply
        expect("apply_row_NEVER_re_reads_the_gate_and_the_RUN_still_reads_it_ONCE",
               "census.policy(" not in _apply
               and _src.count("census.policy(POLICY)") >= 1
               and _refuses(lambda: apply_row(rows[0], corpus, {"container_integrity": {}}, {}, apply=False,
                                              convert=False)),
               "a per-row read of the declaration returned, or the gate is read nowhere")

        # 20. BUG-923 (2026-10-18): THE VOCABULARY IS A GATE AND A DEFERRAL IS NOT A FAILURE. MEASURED: a tranche
        #     that applied 182 works, skipped 85 and DEFERRED 7 exited 1, so `just` printed "Recipe `admit-apply`
        #     failed" at an owner whose batch had done exactly what the door said. Three sides are asserted: the
        #     declared mapping decides the code, a deferral is OWNER-OWED (never fatal, never silent), and a state
        #     outside `states` is refused — the closed list was a caption for as long as nothing enforced it.
        expect("a_batch_that_only_DEFERRED_is_OWNER_OWED_and_never_a_failure",
               batch_rc({"applied": 182, "skipped": 85, "deferred": 7}, decl) == RC_OWNER_OWED
               and batch_rc({"skipped": 85}, decl) == RC_OK
               and batch_rc({"applied": 10}, decl) == RC_OK
               and batch_rc({"deferred": 1, "failed": 1}, decl) == RC_FATAL
               and batch_rc({"refused": 1}, decl) == RC_FATAL,
               batch_rc({"applied": 182, "skipped": 85, "deferred": 7}, decl))
        expect("an_UNDECLARED_state_is_REFUSED_by_the_vocabulary",
               declared_state("deferred", decl) == "deferred"
               and _refuses(lambda: declared_state("nonsense", decl)))
        #: THE TOKEN IS A CONTRACT BETWEEN TWO PROGRAMS, so the control reads the PRODUCER's own bytes: a renamed
        #: token must break a control, not silently turn every skip back into a failure (BUG-492).
        producer = (_PROJECT_ROOT / "pipeline" / "stage0_convert.py").read_text(encoding="utf-8")
        expect("every_declared_S0_outcome_token_EXISTS_in_the_producer_that_prints_it",
               all(spec["token"] in producer for spec in s0_outcome_tokens(decl).values()))

        # 21. BUG-924 (2026-10-18): A TRANCHE COUNTS WORK, NOT POSITIONS. MEASURED on the day's own receipts: 20 rows
        #     were attempted in more than one tranche and one failed row was copied, converted and quarantined THREE
        #     times, because `--limit N` always took the FIRST N signed rows. An act a prior receipt DECIDED is
        #     reported and never re-performed; an act whose target CHANGED is a different act and is attempted.
        decided_probe = {("books/epub/DOMAIN 1 Test/A Work.epub", rows[0]["target"]): {"state": "deferred"}}
        outstanding, already_decided = split_decided(rows, decided_probe)
        expect("a_DECIDED_act_is_not_re_attempted_and_does_not_consume_the_tranche",
               already_decided == 1 and outstanding == rows[1:]
               and split_decided(rows, {})[0] == rows)
        expect("the_SAME_label_with_a_DIFFERENT_target_is_a_DIFFERENT_act",
               len(split_decided(rows, {("books/epub/DOMAIN 1 Test/A Work.epub", "elsewhere.md"): {}})[0]) == 2)

        # 23. D-3092/BUG-921 (2026-10-18): TWO ROWS, ONE WORK — AND THE PROOF IS THE DIGEST, NOT THE NAME. MEASURED
        #     on the day's own receipt: of 37 rows recorded `failed`, 34 were door deferrals and 28 of those carried
        #     bytes a receipt of the SAME RUN had already admitted from another library path (the work held twice:
        #     `business-notes/pdf/...` admitted, `business-pdf/...` then deferred against its twin's own output), so
        #     the owner was asked to adjudicate an identity the receipts had already resolved. Four sides are
        #     asserted: the duplicate is NAMED and NOT copied, it owes no word and is not a failure, and the rule
        #     CANNOT be declared on a name or a size. The fifth side is the mirror (BUG-920): a receipt naming an
        #     output that is NOT on disk proves nothing, so the row is converted rather than written off.
        twin_a = library / "epub" / "DOMAIN 1 Test" / "Twin.epub"
        twin_b = library / "epub" / "DOMAIN 1 Test" / "Twin Copy.epub"
        twin_a.write_bytes(source.read_bytes())
        twin_b.write_bytes(source.read_bytes())  # the same work under two paths: identical bytes, different names
        twin_md = corpus / "DOMAIN 1 Test" / "Twin.md"
        twin_md.write_text("# the admitted twin\n" + "text " * 60, encoding="utf-8")
        receipts_dir = tmp_root / "receipts"
        receipts_dir.mkdir(parents=True, exist_ok=True)
        (receipts_dir / "ADMISSION_APPLIED_TEST.jsonl").write_text(json.dumps(
            {"state": "applied", "plan_row": "books/epub/DOMAIN 1 Test/Twin.epub", "key": "twin",
             "source": str(twin_a), "source_sha256": sha256_bytes(twin_a), "md_target": str(twin_md),
             "md_sha256": sha256_bytes(twin_md)}) + "\n", encoding="utf-8")
        #: BUG-927: A TORN TAIL IS NOT A CORRUPT RECEIPT — AN INTERIOR GAP IS. This reader parses the receipt a
        #: RUNNING batch is still appending to (the day's file grew 276 -> 422 records while tranches ran), so the
        #: LAST line can be half-written at the instant of reading; the old rule made that a FATAL "line that is not
        #: JSON", i.e. a false fault of exactly the shape that sends the owner round the loop again. Two-sided: the
        #: tail is skipped LOUDLY and the records before it still read, while an interior bad line stays FATAL.
        tail_file = receipts_dir / "ADMISSION_APPLIED_TORN.jsonl"
        readable = json.dumps({"state": "skipped", "plan_row": "torn", "md_target": str(twin_md)})
        tail_file.write_text(readable + "\n" + '{"state": "applied", "plan_ro', encoding="utf-8")
        read_after_tail = [] if _refuses(lambda: read_receipts(decl)) else read_receipts(decl)
        expect("a_TORN_TAIL_line_is_skipped_and_the_records_before_it_still_read",
               any(rec.get("plan_row") == "torn" for rec in read_after_tail), f"{len(read_after_tail)} record(s)")
        tail_file.write_text(readable + "\n" + "oops\n" + readable + "\n", encoding="utf-8")
        expect("an_INTERIOR_gap_in_a_receipt_stays_FATAL", _refuses(lambda: read_receipts(decl)))
        tail_file.unlink()
        copy_row = {"path": str(twin_b), "rel": "books/epub/DOMAIN 1 Test/Twin Copy.epub", "root": "books",
                    "kind": "epub", "key": "twin copy", "bytes": twin_b.stat().st_size,
                    "target": str(corpus / "DOMAIN 1 Test" / "Twin Copy.md")}
        admitted_idx = admitted_bytes(decl)
        dup = apply_row(copy_row, corpus, decl, receipt_index(decl), apply=True, convert=False,
                        admitted=admitted_idx)
        expect("bytes_a_receipt_already_ADMITTED_are_NAMED_as_a_duplicate_and_NEVER_copied",
               dup["state"] == "duplicate_of_admitted"
               and dup.get("duplicate_of") == str(twin_md)
               and not (corpus / "DOMAIN 1 Test" / "Twin Copy.epub").exists()
               and batch_rc({"duplicate_of_admitted": 1}, decl) == RC_OK, dup.get("reason", ""))
        twin_md.unlink()  # BUG-920's mirror: the receipt names an output that is NOT on disk
        mirror = apply_row(copy_row, corpus, decl, receipt_index(decl), apply=True, convert=False,
                           admitted=admitted_bytes(decl))
        expect("a_receipt_with_NO_BYTES_behind_it_is_CONVERTED_never_written_off_as_a_duplicate",
               mirror["state"] != "duplicate_of_admitted"
               and mirror.get("twin_without_bytes") == str(twin_md), mirror.get("reason", ""))
        expect("a_same_bytes_rule_declared_on_a_NAME_or_a_SIZE_is_REFUSED",
               _refuses(lambda: same_bytes_policy(dict(decl, same_bytes=dict(decl["same_bytes"], evidence="key"))))
               and _refuses(lambda: same_bytes_policy({k: v for k, v in decl.items() if k != "same_bytes"})))
        #: THE BANKED INDEX MUST LIVE FOR THE WHOLE BATCH, not only for the receipts that existed when it started:
        #: two copies of one work inside the SAME tranche would otherwise defer against the first's fresh output.
        #: No control executes run() (it reads the live POLICY and the real corpus), so this reads the file's own
        #: bytes and requires the refresh to sit after the count it follows — the same idiom as control 19.
        batch_text = own[own.index("def run("):]
        batch_text = batch_text[:batch_text.index("\ndef ")] if "\ndef " in batch_text else batch_text
        expect("the_run_KEeps_its_bytes_index_current_after_every_admitted_row",
               'counts[record["state"]]' in batch_text
               and batch_text.index('counts[record["state"]]') < batch_text.index("admitted.setdefault(")
               and "admitted = admitted_bytes(decl)" in batch_text,
               "run() does not refresh the byte index after an admission")
        #: BUG-928: THE TARGET INDEX IS THE SAME MEMORY, and it was stale in the same way. MEASURED 2026-10-18 on the
        #: FINAL receipt: two rows of one work recorded `refused — the markdown target already exists and NO receipt
        #: accounts for it`, because the accounting receipt was written by that same run after `receipt_index()` had
        #: been built. A refusal naming a fault where the record exists is a false fault, so both are refreshed.
        expect("the_run_ALSO_keeps_its_TARGET_index_current_after_every_admitted_row",
               "index.setdefault(" in batch_text
               and batch_text.index('counts[record["state"]]') < batch_text.index("index.setdefault(")
               and '("md_target", "container_target")' in batch_text,
               "run() does not refresh the target index after an admission")

        # 24. BUG-930/D-3095 (2026-10-18): A ROW THE CORPUS HOLDS BY NAME IS A QUESTION, NOT A FAULT. MEASURED on the
        #     owner's own 237-row plan: the gate asked one boolean and aborted 109 outstanding acts over 12 rows — 9
        #     redundant by BYTES, 3 the owner's format-duplicate questions. Six sides are asserted: the gate
        #     CLASSIFIES instead of faulting, a collision owes a word and copies NOTHING, BYTES BEAT THE NAME, a dry
        #     run still answers it (the digest is the only answer), a fault is per-row and named, and a deferral is
        #     REOPENED once its collision is gone (a decision whose grounds vanished may not hold forever).
        held_source = library / "epub" / "DOMAIN 1 Test" / "A Held Name.epub"
        held_source.write_bytes(b"NOT-THE-ADMITTED-BYTES" * 10)
        held_row = {"path": str(held_source), "rel": "books/epub/DOMAIN 1 Test/A Held Name.epub", "root": "books",
                    "kind": "epub", "key": "a held name", "bytes": held_source.stat().st_size,
                    "target": str(corpus / "DOMAIN 1 Test" / "A Held Name.md")}
        collision = ["the corpus holds DOMAIN 1 Test/A Held Name.md"]
        gate_faults, gate_holds = verify_rows([held_row], {}, {"a held name": collision})
        expect("a_signed_row_the_corpus_holds_BY_NAME_is_a_QUESTION_and_NOT_a_batch_FATAL",
               gate_faults == [] and gate_holds.get(held_row["rel"]) == collision, (gate_faults, gate_holds))
        asked = apply_row(held_row, corpus, decl, receipt_index(decl), apply=True, convert=True, held=collision)
        expect("a_held_name_owes_the_owner_A_WORD_and_copies_converts_and_quarantines_NOTHING",
               asked["state"] == "deferred" and "the corpus holds" in asked["reason"]
               and not (corpus / "DOMAIN 1 Test" / "A Held Name.epub").exists()
               and not (corpus / "DOMAIN 1 Test" / "A Held Name.md").exists()
               and batch_rc({"deferred": 1}, decl) == RC_OWNER_OWED, asked.get("reason", ""))
        admitted_md = corpus / "DOMAIN 1 Test" / "A Held Twin.md"
        admitted_md.write_text("# the twin work\n" + "text " * 40, encoding="utf-8")
        twin_src = library / "epub" / "DOMAIN 1 Test" / "A Held Twin.epub"
        twin_src.write_bytes(b"ADMITTED-BYTES" * 20)
        (receipts_dir / "ADMISSION_APPLIED_HELD.jsonl").write_text(json.dumps(
            {"state": "applied", "plan_row": "books/epub/DOMAIN 1 Test/A Held Twin.epub", "key": "a held twin",
             "source": str(twin_src), "source_sha256": sha256_bytes(twin_src), "md_target": str(admitted_md),
             "md_sha256": sha256_bytes(admitted_md)}) + "\n", encoding="utf-8")
        held_dup_row = {"path": str(twin_src), "rel": "books/epub/DOMAIN 1 Test/Held Twin Copy.epub", "root": "books",
                        "kind": "epub", "key": "a held name", "bytes": twin_src.stat().st_size,
                        "target": str(corpus / "DOMAIN 1 Test" / "Held Twin Copy.md")}
        both = apply_row(held_dup_row, corpus, decl, receipt_index(decl), apply=True, convert=False,
                         admitted=admitted_bytes(decl), held=collision)
        expect("BYTES_win_over_the_NAME_a_held_row_whose_bytes_are_ADMITTED_is_a_DUPLICATE",
               both["state"] == "duplicate_of_admitted"
               and batch_rc({"duplicate_of_admitted": 1}, decl) == RC_OK, both.get("state", ""))
        dry_held = apply_row(held_row, corpus, decl, receipt_index(decl), apply=False, convert=False, held=collision)
        expect("a_dry_run_STILL_answers_a_held_row_because_the_digest_is_the_only_ANSWER",
               dry_held["state"] == "deferred" and dry_held.get("source_sha256") == sha256_bytes(held_source),
               (dry_held["state"], str(dry_held.get("source_sha256"))[:12]))
        lonely_faults, lonely_holds = verify_rows([held_row], {}, {})
        expect("a_row_NO_index_holds_and_the_door_no_longer_reads_is_REFUSED_BY_NAME",
               len(lonely_faults) == 1 and lonely_faults[0][0] == held_row["rel"] and lonely_holds == {},
               lonely_faults)
        refused_only = apply_row(held_row, corpus, decl, receipt_index(decl), apply=True, convert=True,
                                 refusal="no index holds this name and the door no longer reads it")
        expect("a_gate_fault_reaches_the_receipt_as_a_REFUSAL_with_NOTHING_copied",
               refused_only["state"] == "refused"
               and not (corpus / "DOMAIN 1 Test" / "A Held Name.epub").exists(), refused_only["state"])
        dec_file = receipts_dir / "ADMISSION_APPLIED_DECIDE.jsonl"
        dec_file.write_text(json.dumps({"state": "deferred", "plan_row": held_row["rel"], "key": "a held name",
                                        "md_target": held_row["target"]}) + "\n", encoding="utf-8")
        expect("a_DEFERRAL_is_DECIDED_while_its_COLLISION_holds_and_REOPENED_when_it_is_GONE",
               len(split_decided([held_row], decided_acts(decl, {"a held name": collision}))[0]) == 0
               and len(split_decided([held_row], decided_acts(decl, {}))[0]) == 1)
        dec_file.unlink()
        #: BUG-1409: a SKIP is a reading, so its verdict holds only while the reader that produced it is in force.
        #: Three sides, and the third is the one that reopens the 90 recorded rows: a receipt with NO grounds cannot
        #: be distinguished from one that was wrong, so it is re-attempted (a probe, never a paid conversion).
        skip_file = receipts_dir / "ADMISSION_APPLIED_SKIP.jsonl"
        skip_file.write_text(json.dumps({"state": "skipped", "plan_row": held_row["rel"],
                                         "md_target": held_row["target"],
                                         "probe": text_probe_identity()}) + "\n", encoding="utf-8")
        expect("a_SKIP_is_DECIDED_while_the_PROBE_that_produced_it_is_in_force",
               len(split_decided([held_row], decided_acts(decl, {}))[0]) == 0)
        skip_file.write_text(json.dumps({"state": "skipped", "plan_row": held_row["rel"],
                                         "md_target": held_row["target"],
                                         "probe": dict(text_probe_identity(), window_pages=99)}) + "\n",
                             encoding="utf-8")
        expect("a_SKIP_whose_GROUNDS_have_MOVED_is_REOPENED",
               len(split_decided([held_row], decided_acts(decl, {}))[0]) == 1)
        skip_file.write_text(json.dumps({"state": "skipped", "plan_row": held_row["rel"],
                                         "md_target": held_row["target"]}) + "\n", encoding="utf-8")
        expect("a_SKIP_with_NO_recorded_grounds_is_REOPENED_rather_than_trusted",
               len(split_decided([held_row], decided_acts(decl, {}))[0]) == 1)
        skip_file.unlink()
        dup_file = receipts_dir / "ADMISSION_APPLIED_DUP.jsonl"
        dup_file.write_text(json.dumps({"state": "duplicate_of_admitted", "plan_row": held_row["rel"],
                                        "md_target": held_row["target"]}) + "\n", encoding="utf-8")
        expect("a_DUPLICATE_OF_ADMITTED_is_DECIDED_while_its_TWIN_holds_and_REOPENED_when_the_TWIN_is_GONE",
               len(split_decided([held_row], decided_acts(decl, {}))[0]) == 0)
        dup_file.write_text(json.dumps({"state": "duplicate_of_admitted", "plan_row": held_row["rel"],
                                        "md_target": held_row["target"],
                                        "twin_without_bytes": "/missing/twin.md"}) + "\n", encoding="utf-8")
        expect("a_DUPLICATE_OF_ADMITTED_whose_TWIN_is_GONE_is_REOPENED",
               len(split_decided([held_row], decided_acts(decl, {}))[0]) == 1)
        dup_file.unlink()
        expect("the_name_held_rule_is_DECLARED_and_a_rule_whose_INDEX_no_reader_builds_is_REFUSED",
               name_held_policy(decl)["state"] == "deferred"
               and _refuses(lambda: name_held_policy({k: v for k, v in decl.items() if k != "name_held"}))
               and _refuses(lambda: name_held_policy(dict(decl, name_held=dict(decl["name_held"],
                                                                             indexes=["some_other_index"]))))
               and _refuses(lambda: name_held_policy(dict(decl, name_held=dict(decl["name_held"],
                                                                              state="nonsense")))))

        # 25. BUG-931 (2026-10-18): THE WORD NAMES THE PLAN, NOT THE CLOCK. MEASURED: `run()` resolved the plan with
        #     `newest()`, so a re-derivation left a newer stamped plan beside the SIGNED one and every `admit-apply`
        #     refused a signature whose scope still matched the signed plan exactly — the owner's only remedy was to
        #     re-derive and re-sign, which produced another newer plan and re-armed the same trap. Three sides: the
        #     signature's plan wins over a newer one, a signature NAMING NO PLAN resolves to nothing (its own refusal
        #     lives in load_acceptance), and a signature naming a plan that no longer exists is FATAL and says so.
        plans_dir = tmp_root / "plans"
        plans_dir.mkdir(parents=True, exist_ok=True)
        older_plan = plans_dir / "ADMISSION_PLAN_20260101.json"
        newer_plan = plans_dir / "ADMISSION_PLAN_20260101T235959ZZ.json"
        older_plan.write_text(json.dumps({"rows": rows}), encoding="utf-8")
        newer_plan.write_text(json.dumps({"rows": rows}), encoding="utf-8")
        naming_older = dict(base_accept, plan=str(older_plan))
        naming_older_file = tmp_root / "NAMES_OLDER.yaml"
        naming_older_file.write_text(yaml.safe_dump(naming_older), encoding="utf-8")
        expect("the_signature_s_PLAN_wins_over_a_NEWER_plan_on_disk",
               acceptance_plan(naming_older_file, decl) == older_plan
               and newest(str(plans_dir / "ADMISSION_PLAN_"), ".json") == newer_plan,
               (acceptance_plan(naming_older_file, decl), newest(str(plans_dir / "ADMISSION_PLAN_"), ".json")))
        names_nothing = tmp_root / "NAMES_NOTHING.yaml"
        names_nothing.write_text(yaml.safe_dump({"accepted_by": "selftest"}), encoding="utf-8")
        expect("a_signature_that_names_NO_PLAN_resolves_to_nothing_here_and_is_refused_there",
               acceptance_plan(names_nothing, decl) is None)
        ghost_file = tmp_root / "NAMES_GHOST.yaml"
        ghost_file.write_text(yaml.safe_dump(dict(base_accept, plan=str(tmp_root / "GONE.json"))),
                              encoding="utf-8")
        expect("a_signature_naming_a_plan_that_is_GONE_is_FATAL_and_names_it",
               _refuses(lambda: acceptance_plan(ghost_file, decl)))

        # 26. BUG-932 (2026-10-18): A LATER REFUSAL MAY NOT ERASE AN EARLIER ADMISSION. MEASURED on the day's own
        #     receipt: `applied …-January-2013.docx` (md_sha256 e7ad6ab1…) followed by `refused …-January-2013.md`
        #     (no digest) for the SAME markdown target — the library holds that work twice, as a container that was
        #     converted and as a .md that is already a work — and the last-wins index kept only the refusal, so every
        #     later run reported "the markdown target already exists and NO receipt accounts for it" about a work
        #     whose admission was recorded twice over. The rank is the EVIDENCE; the second side keeps the refusal
        #     honest: a target whose ONLY record is a refusal still refuses.
        rank_dir = tmp_root / "ranked"
        rank_dir.mkdir(parents=True, exist_ok=True)
        target_md = corpus / "DOMAIN 1 Test" / "Ranked Work.md"
        target_md.write_text("# a ranked work\n" + "text " * 40, encoding="utf-8")
        rank_decl = {"receipt_prefix": str(rank_dir / "ADMISSION_APPLIED_"), "receipt_extension": ".jsonl"}
        rank_receipt = receipt_path(rank_decl, "RANK")
        append_receipt(rank_receipt, {"state": "applied", "plan_row": "books/epub/DOMAIN 1 Test/Ranked Work.epub",
                                      "source_sha256": "a" * 64, "md_target": str(target_md),
                                      "md_sha256": sha256_bytes(target_md)})
        append_receipt(rank_receipt, {"state": "refused", "plan_row": "books/epub/DOMAIN 1 Test/Ranked Work.md",
                                      "md_target": str(target_md), "md_sha256": None})
        unaccounted_md = corpus / "DOMAIN 1 Test" / "Unexplained Again.md"
        unaccounted_md.write_text("# nobody admitted this\n" + "text " * 40, encoding="utf-8")
        append_receipt(rank_receipt, {"state": "refused", "plan_row": "books/epub/DOMAIN 1 Test/Unexplained Again.md",
                                      "md_target": str(unaccounted_md), "md_sha256": None})
        ranked = receipt_index(rank_decl)
        expect("an_EARLIER_ADMISSION_outranks_a_LATER_REFUSAL_for_the_same_target",
               str(ranked.get(str(target_md), {}).get("state")) == "applied",
               ranked.get(str(target_md), {}).get("state"))
        ranked_row = {"path": str(md_source), "rel": "books/epub/DOMAIN 1 Test/Ranked Work.md", "root": "books",
                      "kind": "md", "key": "ranked work", "bytes": md_source.stat().st_size,
                      "target": str(target_md)}
        reread = apply_row(ranked_row, corpus, decl, ranked, apply=True, convert=False)
        expect("a_target_an_earlier_ADMISSION_accounts_for_is_ALREADY_APPLIED_not_a_false_fault",
               reread["state"] == "already_applied", reread.get("reason", "")[:120])
        expect("a_target_whose_ONLY_record_is_a_REFUSAL_still_REFUSES",
               str(ranked.get(str(unaccounted_md), {}).get("state")) == "refused"
               and apply_row(dict(ranked_row, target=str(unaccounted_md)), corpus, decl, ranked, apply=False,
                             convert=False)["state"] == "refused")

        # 22. BUG-925 (2026-10-18): A SIGNATURE IS AN APPEND-ONLY ACT. MEASURED: the second `--sign` of the day
        #     REPLACED the first file, and the running batch's receipt — which names its authority by path AND
        #     digest — then pointed at bytes that no longer existed (receipt pinned 94c3c308…, disk hashed
        #     941f3a6c…). The same words must stay ONE signature with a stable digest; different words must land in
        #     a NEW file and must never overwrite the one a receipt already names.
        day_words = signed_file.read_text(encoding="utf-8")
        other_path = signature_path(decl, day_words.replace("accepted_on", "accepted_on ") + "# a different word\n")
        expect("a_second_word_is_APPENDED_and_an_IDENTICAL_word_is_NOT_written_twice",
               signature_path(decl, day_words) == signed_file
               and other_path != signed_file and not other_path.exists()
               and signed_file.read_text(encoding="utf-8") == day_words)

        # 19. D-3072/BUG-881: THE RECEIPT'S WORD-PROOF KEYS ARE BOUND BEFORE THE HEADER THAT CARRIES THEM. The header
        #     is built inside run(), which no control executes (it reads the live POLICY and the real corpus), and the
        #     composition is exactly where BUG-881 lived: the controls had tested the UNIT, never the composition, so
        #     a shadowed name only failed on the operator's command. This reads the file's own text and requires the
        #     definition to precede the use - cheap, and it fails on the day the header is refactored above its proof.
        run_text = own[own.index("def run("):]
        run_text = run_text[:run_text.index("\ndef ")] if "\ndef " in run_text else run_text
        expect("the_receipts_word_proof_keys_are_BOUND_before_the_header_that_carries_them",
               all(token in run_text for token in ('"signed_by": signed_by', '"scope_sha256": scope_digest(signed)',
                                                  '"accepted_by": acc["accepted_by"]'))
               and run_text.index("signed_by = verify_scope(") < run_text.index('"signed_by": signed_by'),
               "the header references a value run() has not bound yet")

        # 15. BUG-884: a REFUSAL prints its message and exits RC_FATAL — never a traceback. A message string handed
        #     to SystemExit lands in `.code`, so `int(exc.code)` turned the digest-mismatch refusal into a
        #     ValueError. Both branches are asserted: a message string AND a declared integer code.
        expect("a_refusal_exits_RC_FATAL_when_its_code_is_a_message",
               applier_rc(ApplierError("FATAL: the acceptance pins a different digest")) == RC_FATAL)
        expect("a_refusal_keeps_a_declared_INTEGER_code", applier_rc(ApplierError(RC_OWNER_OWED)) == RC_OWNER_OWED)

        # 27. BUG-934 — THE REPORT MAY NOT DISAGREE WITH ITS OWN EXIT CODE. MEASURED 2026-10-18 on the live signed
        #     plan: 9 rows were held BY NAME, the digest then resolved all 9 as `duplicate_of_admitted` (D-3092),
        #     the batch exited 0 — and the run printed "rc 2 says so" AND "no word is owed" about the same nine
        #     rows. Nothing caught it because every control asserted a COUNT, and the lie was a RELATION between a
        #     printed claim and the exit code. The fix is structural (the pre-verdict line is handed no counts and
        #     cannot name an rc; the verdict lines are handed the SAME dict `batch_rc` reads), so the control is ONE
        #     INVARIANT OVER EVERY DECLARED STATE rather than one example per bug — the shape that spans a class.
        real_decl = applier_policy(census.policy(POLICY))
        for state_ in real_decl["states"]:
            only = {str(state_): 1}
            claim = "OWNER-OWED" in " ".join(verdict_lines(only, 0, real_decl))
            expect(f"the_owner_owed_claim_agrees_with_the_exit_code_for_{state_}",
                   claim == (batch_rc(only, real_decl) == RC_OWNER_OWED),
                   f"claim={claim} rc={batch_rc(only, real_decl)}")
        pre = asking_line({"a rel": ["held by: an ingest record"]})
        expect("a_pre_verdict_question_never_names_an_exit_code",
               all(token not in pre for token in ("rc ", "OWNER-OWED", "no word is owed")), pre)
        dup = {same_bytes_policy(real_decl)["state"]: 9}
        expect("a_name_held_row_the_digest_ANSWERED_owes_the_owner_nothing",
               "ANSWERED" in " ".join(verdict_lines(dup, 9, real_decl))
               and "OWNER-OWED" not in " ".join(verdict_lines(dup, 9, real_decl)))

        # 28. BUG-936 — THE QUARANTINE MUST NOT DESTROY EVIDENCE. MEASURED 2026-10-18 on the owner's own receipts:
        #     the destination was `base / path.name`, so FOUR distinct works called `*GYST_README!.rtf` (four GYST
        #     folders) were moved onto ONE path — each `shutil.move` replacing the last — and the survivor is gone
        #     altogether; across every receipt, 398 destinations and 3 are claimed by MORE THAN ONE different source.
        #     The fix restores the row's folder (`rel`) and disambiguates a residual collision by the digest of the
        #     source path instead of replacing. Both halves are asserted: distinct works KEEP BOTH, and the same work
        #     quarantined twice does not overwrite its own earlier evidence.
        q_decl = dict(decl, quarantine_prefix=str(tmp_root / "quarantine"))
        first = tmp_root / "one" / "GYST by A" / "README.rtf"
        second = tmp_root / "two" / "GYST by B" / "README.rtf"
        for path_ in (first, second):
            path_.parent.mkdir(parents=True, exist_ok=True)
            path_.write_text(f"bytes of {path_.parent.parent.name}", encoding="utf-8")
        moved = (quarantine_copy([first], q_decl, "T936", "why", rel="books/a/GYST by A/README.rtf")
                 + quarantine_copy([second], q_decl, "T936", "why", rel="books/b/GYST by B/README.rtf"))
        expect("two_works_of_one_NAME_keep_BOTH_bytes_in_quarantine",
               len(moved) == 2 and len(set(moved)) == 2 and all(Path(p).is_file() for p in moved), str(moved))
        expect("a_quarantined_work_keeps_its_FOLDER_dimension",
               all("GYST by" in Path(p).parent.name for p in moved), str(moved))
        again = tmp_root / "three" / "GYST by A" / "README.rtf"
        again.parent.mkdir(parents=True, exist_ok=True)
        again.write_text("a different work, same folder and name", encoding="utf-8")
        moved_again = quarantine_copy([again], q_decl, "T936", "why", rel="books/a/GYST by A/README.rtf")
        expect("a_second_work_on_the_SAME_rel_path_does_not_REPLACE_the_first",
               len(moved_again) == 1 and moved_again[0] not in moved and Path(moved_again[0]).is_file()
               and Path(moved[0]).is_file(), f"{moved_again} vs {moved}")

    passed = sum(1 for _label, ok in checks if ok)
    for label, ok in checks:
        print(f"{'ok  ' if ok else 'FAIL'} {label}")
    print(f"\n{passed}/{len(checks)} controls")
    return RC_OK if passed == len(checks) else RC_FATAL
