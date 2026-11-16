#!/usr/bin/env python3
"""write_guard_controls - the guard's SELF-TEST, moved out of write_guard.py by declared line range (T-462).

WHY the split exists: write_guard.py measured 104,112 bytes against the review gate's 100,000-character
whole-file cap, so no reviewer could APPROVE it in one pass (T-462). The split is by INDEX, not by rewrite:
`_selftest_counts` and `selftest` below are byte-identical to write_guard.py lines 1049-1413, because a
control that was retyped during a refactor is a control nobody has measured.

WHY the guard is imported here and not the other way round: `main()` stays in write_guard.py (no call site
is rewired), and it imports `selftest` LAZILY inside its branch - a module-level back-import would close the
import cycle and hand these controls a SECOND copy of the module under test (T-463).
"""

import contextlib
import io
import os
import stat
import tempfile
from pathlib import Path

from scripts.lib import write_guard as _guard
from scripts.lib.write_guard import (
    BACKUP_DIR,
    OWNED_ANY,
    REPO,
    WriteRefused,
    _receipt_path,
    append_lines,
    append_rows,
    canonical_text,
    checked_style_faults,
    document_prefix_faults,
    document_style,
    plan_append,
    pre_image_faults,
    read_rows,
    style_faults,
    suffix_faults,
    write_document,
    write_policy,
    write_rows,
)

# T-462/T-463: `selftest` reaches its patch target as `sys.modules[__name__]` (it swaps the append_only
# DECLARATION, never the rule, to prove a refused regeneration writes nothing). While the controls lived in
# write_guard.py that expression named the module under test; in this file it would name the CONTROLS, whose
# `_artifact_spec` attribute nothing reads, so the refusal would never fire and the control would fail on a
# rule it no longer touched. Rebinding the global to the guard's name is the one-line form of "hand
# sys.modules[__name__] in" - the T-463 remedy. `sys.modules` still keys THIS module by its real import name,
# so `from scripts.lib.write_guard_controls import selftest` in main() is unaffected.
__name__ = _guard.__name__


def _selftest_counts() -> tuple[int, int]:
    """The two counts the selftest's verdict PRINTS, DERIVED from the selftest that just ran (BUG-492 class).

    MEASURED 2026-09-27: the verdict claimed "13 invariants ... the 5 expected refusals" while the body held 10
    numbered invariants and 6 refusal sites, and HEAD claimed "10 ... the 5" before the append_lines work. A
    number in prose that nothing measures is the defect BUG-582 names, one level down: it drifts the moment an
    invariant is added, and the verdict is the one line a reader trusts. So both are READ off the source of the
    function that just ran - the numbered `# N.` invariants and the `except WriteRefused` refusal sites - and
    counting beats transcribing (the session_seed rule: a derived count is never restated).
    """
    import inspect as _inspect
    import re as _re

    src = _inspect.getsource(selftest)
    # a numbered comment may DECLARE A RANGE ("# 11-13." tells the reader three invariants), so the count is
    # the SIZE of the spans the author wrote, not the number of comments - and it is the author's own claim.
    spans = _re.findall(r"^\s+# (\d+)(?:-(\d+))?\.", src, _re.M)
    invariants = sum((int(hi) - int(lo) + 1) if hi else 1 for lo, hi in spans)
    return invariants, src.count("except WriteRefused")


def selftest() -> int:
    """Assert the refusals this module claims, on a throwaway artifact. A guard nobody tested is a hope.

    The EXPECTED refusals are asserted with their output captured: printing them with the same `!!` token a real
    offence carries made `just health` show FAIL-looking lines that were not failures (hygiene, 2026-09-25).
    """
    import sys as _sys
    import tempfile as _tf

    import yaml
    with _tf.TemporaryDirectory() as td:
        p = Path(td) / "a.csv"
        base = [{"item_id": "R001", "mine": "x", "owner": "KEEP"}]
        p.write_text("item_id,mine,owner\nR001,x,KEEP\n", encoding="utf-8")
        # 1. an owned edit lands and preserves the foreign cell
        rep = write_rows(p, [{"item_id": "R001", "mine": "y"}],
                         owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
        got = read_rows(p)[0]
        assert got["mine"] == "y" and got["owner"] == "KEEP", f"merge failed: {got}"
        assert rep.touched == ["mine"], f"touched={rep.touched}"
        # 2. an edit to a foreign cell is REFUSED, and nothing is written
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(p, [{"item_id": "R001", "mine": "y", "owner": "DESTROYED"}],
                           owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
            raise AssertionError("a foreign-cell edit was NOT refused")
        except WriteRefused:
            pass
        assert read_rows(p)[0]["owner"] == "KEEP", "a refused write still mutated the artifact"
        # 3. a row-count change is refused unless OWNED_ANY is declared
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(p, [], owned_keys={"mine"}, writer="selftest", backup=False, journal=False)
            raise AssertionError("a row-count change was NOT refused")
        except WriteRefused:
            pass
        # 4. OWNED_ANY is honoured (a declared regeneration)
        rep = write_rows(p, [{"item_id": "R001", "mine": "z", "owner": "REGEN"}],
                         owned_keys={OWNED_ANY}, writer="selftest", backup=False, journal=False)
        assert rep.touched and read_rows(p)[0]["owner"] == "REGEN"
        # 5. a DOCUMENT write without OWNED_ANY is REFUSED (a document has no cells to arbitrate)
        d = Path(td) / "d.json"
        d.write_text('{"a": 1}' + chr(10), encoding="utf-8")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_document(d, '{"a": 2}' + chr(10), writer="selftest", owned_keys={"a"},
                               backup=False, journal=False)
            raise AssertionError("a cell-scoped document write was NOT refused")
        except WriteRefused:
            pass
        assert d.read_text(encoding="utf-8") == '{"a": 1}' + chr(10), "a refused document write still mutated it"
        # 6. an OWNED_ANY document write lands, and its receipt carries the PRE-image it replaced
        rep = write_document(d, '{"a": 2}' + chr(10), writer="selftest", owned_keys={OWNED_ANY},
                             backup=False, journal=False)
        assert rep.kind == "document" and rep.pre_sha16 != rep.post_sha16, rep
        assert d.read_text(encoding="utf-8") == '{"a": 2}' + chr(10), "the document write did not land"
        # 7. a declared APPEND lands: the pre-image survives byte-for-byte and the lines keep their terminator
        a = Path(td) / "j.csv"
        a.write_text("item_id,mine,owner\nR001,x,KEEP\n", encoding="utf-8")
        rep = append_rows(a, [{"item_id": "R002", "mine": "new"}], owned_keys={"mine"}, writer="selftest",
                          backup=False, journal=False)
        assert rep.mode == "append" and rep.added == 1 and rep.touched == [], rep
        body = a.read_text(encoding="utf-8")
        assert body == "item_id,mine,owner\nR001,x,KEEP\nR002,new,\n", repr(body)
        assert "\r" not in body, "the append re-terminated lines it does not own (CRLF)"
        # 8. the append INVARIANT: an edited/blanked pre-image row is an offence (the BUG-478 class), and the API
        #    cannot be used to smuggle it, because an added row may not reuse an existing id
        off = plan_append([{"item_id": "R001", "mine": "x", "owner": "KEEP"}],
                          [{"item_id": "R001", "mine": "x", "owner": "BLANKED"}], {"mine"}, "item_id")
        assert off and "would CHANGE" in off[0], off
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_rows(a, [{"item_id": "R001", "mine": "smuggled"}], owned_keys={"mine"}, writer="selftest",
                            backup=False, journal=False)
            raise AssertionError("an id-reusing append was NOT refused")
        except WriteRefused:
            pass
        # 9. an added row may not populate a column the caller does not own
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_rows(a, [{"item_id": "R003", "mine": "y", "owner": "I/O"}], owned_keys={"mine"},
                            writer="selftest", backup=False, journal=False)
            raise AssertionError("an append writing a foreign column was NOT refused")
        except WriteRefused:
            pass
        # 10. truncation is an offence, and a refused append wrote nothing
        off = plan_append([{"item_id": "R001", "mine": "x"}], [], {"mine"}, "item_id")
        assert off and "truncation" in off[0], off
        assert a.read_text(encoding="utf-8") == body, "a refused append still mutated the artifact"
        # 11-13. the SUFFIX-ONLY append rule (BUG-560/D-2685): printed BY NAME, because a mutation is SEEN through
        #    its own marker (D-2676(iv)) and an assert names a line, not a control.
        _ctl = [("suffix_only_append_reports_a_changed_pre_image", bool(suffix_faults(b"a\n", b"z\n", b"")), True),
                ("suffix_only_append_reports_bytes_the_writer_did_not_declare",
                 bool(suffix_faults(b"a\n", b"a\nx\n", b"")), True),
                ("suffix_only_append_is_silent_for_the_declared_suffix",
                 bool(suffix_faults(b"a\n", b"a\nb\n", b"b\n")), False)]
        for _n, _got, _want in _ctl:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl):
            return 1
        led = Path(td) / "led.csv"
        led.write_text("a,b\r\nc,d\n", encoding="utf-8")   # a MIXED-terminator ledger (the MEASURED fixlog shape)
        _pre = led.read_bytes()
        _rep = append_lines(led, ["e,f"], writer="selftest", lineterminator="\n", journal=False)
        _post = led.read_bytes()
        assert _post[:_pre.__len__()] == _pre, "the append changed the pre-image bytes"
        assert _post[_pre.__len__():] == b"e,f\n", repr(_post[_pre.__len__():])
        assert _rep.added == 1 and _rep.mode == "append_lines", _rep
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                append_lines(led, ["g,h\n"], writer="selftest", journal=False)
            raise AssertionError("a line carrying its own terminator was NOT refused")
        except WriteRefused:
            pass
        assert led.read_bytes() == _post, "a refused append still mutated the ledger"
        # 14-16. the PRE-IMAGE STORE'S CONTAINMENT rule (BUG-560 class): the artifact whose pre-image a writer
        #    keeps must BE an artifact of the audited tree, or the store an auditor reads cannot be read.
        _outside = Path(td) / "a.csv"                       # a system-temp fixture: OUTSIDE the audited tree
        _deposits = sorted(q.name for q in BACKUP_DIR.iterdir()) if BACKUP_DIR.is_dir() else []
        _pre_rows = read_rows(_outside)
        _refused = False
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                write_rows(_outside, [{"item_id": "R001", "mine": "z2", "owner": "REGEN"}], owned_keys={OWNED_ANY},
                           writer="selftest", journal=False)   # backup=DEFAULT True on purpose: the leak's own call
        except WriteRefused:
            _refused = True
        _post = sorted(q.name for q in BACKUP_DIR.iterdir()) if BACKUP_DIR.is_dir() else []
        _ctl2 = [
            ("an_out_of_tree_artifact_is_reported_where_its_pre_image_would_land", bool(pre_image_faults(_outside)), True),
            ("an_artifact_of_the_tree_owns_its_pre_image",
             pre_image_faults(REPO / "config" / "artifact_ownership.yaml"), []),
            ("the_pre_image_store_refuses_an_out_of_tree_artifact", _refused, True),
            ("a_refused_pre_image_deposits_nothing_and_writes_nothing",
             _post == _deposits and read_rows(_outside) == _pre_rows, True),
        ]
        for _n, _got, _want in _ctl2:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl2):
            return 1
        # 17. A RECEIPT PATH IS RESOLVED BEFORE IT IS JOURNALLED (BUG-1026 instance 2). A relative path must
        #    join the live file; a journaled write outside the tree must be refused; a fixture (journal=False)
        #    may still live outside, because it leaves no receipt.
        _relative = _receipt_path(Path("config/decisions.yaml"), journal=True)
        _outside_refused = False
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                _receipt_path(_outside, journal=True)
        except WriteRefused:
            _outside_refused = True
        _ctl3 = [
            ("a_relative_receipt_path_resolves_to_the_live_file", _relative == REPO / "config" / "decisions.yaml", True),
            ("a_journaled_path_outside_the_tree_is_refused", _outside_refused, True),
            ("a_fixture_without_a_receipt_may_live_outside", _receipt_path(_outside, journal=False) == _outside.resolve(), True),
        ]
        for _n, _got, _want in _ctl3:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl3):
            return 1
        # 18-20. THE DOCUMENT RENDERING IS DECLARED, AND AN append_only DOCUMENT MAY ONLY BE EXTENDED
        #    (BUG-1149). The width is READ from config/artifact_ownership.yaml#document_style, so a candidate
        #    fault below proves the RESOLVED value is applied, not a value this test typed.
        _width = int(document_style()["yaml_width"])
        _doc = {"recs": [{"id": "A", "note": "x " * 120}, {"id": "B", "note": "y"}]}
        _canon = canonical_text(_doc)
        _tmpdir = Path(td)
        _good = _tmpdir / "canon.yaml"
        _good.write_text(_canon, encoding="utf-8")
        _bad = _tmpdir / "rewrapped.yaml"
        _bad.write_text(yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), encoding="utf-8")
        _pre = b"records:\n- id: A\n  note: " + b"z" * 10 + b"\n"   # a MAPPING: records is the list
        #: the route's NOTE is captured, not printed: a selftest that emits a line a reader has to classify is
        #: the hygiene defect this file's own docstring records (2026-09-25).
        with contextlib.redirect_stdout(io.StringIO()):
            _route = document_prefix_faults(b"records:\n- id: A\n  state: OLD\n",
                                            b"records:\n- id: A\n  state: NEW\n",
                                            {"mutability": "append_only",
                                             "writer_of_record": "scripts/recompute_decision_summary.py"},
                                            "scripts/recompute_decision_summary.py")
        _ctl4 = [
            ("canonical_text_applies_the_DECLARED_width", ("\n    " in _canon) and (max(len(q) for q in _canon.splitlines()) > 40), True),
            ("a_canonically_rendered_document_has_no_style_fault", style_faults(_good), []),
            ("a_re-wrapped_document_is_a_named_style_fault", bool(style_faults(_bad)), True),
            #: BUG-1203 controls: a CHECKED registry must be written as its own canonical rendering. A non-canonical
            #: text at a checked path is refused; the same text at an unchecked path is silent; a canonical text at
            #: a checked path is silent. The checked list is passed explicitly so the control never reads the real
            #: declaration (and never touches the real file - it only re-renders the given bytes).
            ("a_hand_authored_append_to_a_checked_registry_is_refused",
             bool(checked_style_faults(REPO / "config" / "decisions.yaml", yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), checked=["config/decisions.yaml"])), True),
            ("a_canonical_write_to_a_checked_registry_is_silent",
             checked_style_faults(REPO / "config" / "decisions.yaml", _canon, checked=["config/decisions.yaml"]), []),
            ("a_write_to_an_unchecked_path_is_not_style_gated",
             checked_style_faults(REPO / "config" / "decisions.yaml", yaml.safe_dump(_doc, sort_keys=False, allow_unicode=True, width=40), checked=["config/task_register.yaml"]), []),
            ("an_append_only_document_may_be_extended", document_prefix_faults(_pre, _pre + b"- id: B\n", {"mutability": "append_only"}), []),
            ("a_re-rendered_append_only_document_is_refused",
             bool(document_prefix_faults(_pre, b"- id: A\n  note: " + b"q" * 10 + b"\n", {"mutability": "append_only"})), True),
            #: the RECORD-level reading (D-3273): a pure re-render of the same records is legal - it is what lets
            #: canonical_text repair a mis-rendered registry - while a REWRITE of a record is an offence.
            ("a_data_preserving_re-render_of_an_append_only_document_is_legal",
             document_prefix_faults(b"records:\n- id: A\n  note: '" + b"z" * 40 + b"'\n",
                                    b"records:\n- id: A\n  note: >-\n    " + b"z" * 40 + b"\n",
                                    {"mutability": "append_only"}), []),
            ("a_rewritten_record_in_an_append_only_document_is_refused",
             bool(document_prefix_faults(b"records:\n- id: A\n  note: zzz\n",
                                         b"records:\n- id: A\n  note: qqq\n",
                                         {"mutability": "append_only"})), True),
            ("an_append_only_document_may_not_grow_a_new_top_level_key",
             bool(document_prefix_faults(b"records:\n- id: A\n", b"records:\n- id: A\nsummary:\n  total: 1\n",
                                         {"mutability": "append_only"})), True),
            #: D-2693's splice is a NAMED route exercised by the artifact's DECLARED writer; the permission is read
            #: from the declaration, so the rail is not a dead end - and a scratch script is still refused.
            ("a_rewrite_by_a_SCRATCH_writer_is_refused",
             bool(document_prefix_faults(b"records:\n- id: A\n  state: OLD\n", b"records:\n- id: A\n  state: NEW\n",
                                         {"mutability": "append_only",
                                          "writer_of_record": "scripts/recompute_decision_summary.py"},
                                         "temp/sync_t318.py")), True),
            ("a_rewrite_by_the_DECLARED_writer_of_record_is_the_route", _route, []),
            ("a_derived_document_may_be_regenerated_wholesale",
             document_prefix_faults(_pre, b"anything\n", {"mutability": "derived_regenerable"}), []),
        ]
        for _n, _got, _want in _ctl4:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n)
        if any(_got != _want for _n, _got, _want in _ctl4):
            return 1
        #: a REFUSAL must leave the file alone: the append_only branch of write_document is exercised for real,
        #: by patching the DECLARATION (never the rule), and the bytes on disk must be the bytes that were there
        #: before it was refused.
        from unittest import mock as _mock
        _owned = _tmpdir / "append_only.yaml"
        _owned.write_text(_canon, encoding="utf-8")
        _before = _owned.read_bytes()
        _was_refused = False
        try:
            with _mock.patch.object(_sys.modules[__name__], "_artifact_spec",
                                    return_value={"mutability": "append_only"}):
                #: the write must CHANGE a published record - a data-preserving re-render is LEGAL (it is how
                #: canonical_text repairs a registry), so the refusal is asserted on a REWRITE, not on a reformat.
                _mutated = {"recs": [dict(_doc["recs"][0], note="q "), _doc["recs"][1]]}
                with contextlib.redirect_stdout(io.StringIO()):
                    write_document(_owned, canonical_text(_mutated), writer="selftest", owned_keys={OWNED_ANY},
                                   journal=False)
        except WriteRefused:
            _was_refused = True
        assert _was_refused and _owned.read_bytes() == _before, \
            "a refused append_only regeneration still mutated the file"
        print("ok   selftest/a_refused_append_only_regeneration_writes_nothing")
        # 21. TWO PROCESSES APPENDING AT ONCE MUST BOTH LAND - and this control proves it can TELL (BUG-1234,
        #     MEASURED 2026-11-04). The same workload runs twice over one ledger: once through append_lines, once
        #     through a deliberate UNLOCKED reimplementation of read-compose-replace. The unlocked run is the NULL
        #     BASELINE (D-3273): if it loses NOTHING, the workload never entered the race and the locked pass
        #     certifies nothing - so the control answers UNMEASURED (2) instead of ok. Without the lock the locked
        #     run loses rows; that is the reading this control exists to keep honest.
        _race_src = _tmpdir / "race_worker.py"
        _race_src.write_text(
            "import os, sys\n"
            "sys.path.insert(0, " + repr(str(REPO)) + ")\n"
            "from pathlib import Path\n"
            "from scripts.lib.write_guard import append_lines\n"
            "p, tag, n, unlocked = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4] == '1'\n"
            "for i in range(n):\n"
            "    line = tag + '-' + str(i)\n"
            "    if unlocked:\n"
            "        tmp = p.with_name(p.name + '.race' + tag + str(i))\n"
            "        tmp.write_bytes(p.read_bytes() + (line + chr(10)).encode())\n"
            "        os.replace(tmp, p)\n"
            "    else:\n"
            "        append_lines(p, [line], writer='selftest-race', journal=False)\n",
            encoding="utf-8")
        _conc = _tmpdir / "concurrent.jsonl"
        _workers, _per_worker = 4, 25

        def _run_race(unlocked: bool) -> int:
            """Run the declared number of writer PROCESSES over one ledger; return the rows that survived."""
            import subprocess as _sp
            _conc.write_text("", encoding="utf-8")
            _procs = [_sp.Popen([_sys.executable, str(_race_src), str(_conc), "w" + str(k), str(_per_worker),
                                 "1" if unlocked else "0"], stdout=_sp.DEVNULL, stderr=_sp.PIPE, text=True)
                      for k in range(_workers)]
            _errs = [prc.communicate()[1] for prc in _procs]
            assert all(prc.returncode == 0 for prc in _procs), _errs
            return len([ln for ln in _conc.read_text(encoding="utf-8").splitlines() if ln.strip()])

        _rows_locked, _rows_unlocked = _run_race(False), _run_race(True)
        assert _rows_locked == _workers * _per_worker, \
            "the LOCKED append path lost rows: " + str(_rows_locked) + "/" + str(_workers * _per_worker)
        if _rows_unlocked == _workers * _per_worker:
            print("??   selftest/concurrent_append_is_mutually_exclusive: UNMEASURED - the UNLOCKED baseline lost "
                  "nothing, so this run never entered the race and the locked pass above proves nothing")
            return 2
        print("ok   selftest/concurrent_append_is_mutually_exclusive (locked " + str(_rows_locked) + "/"
              + str(_workers * _per_worker) + ", unlocked baseline " + str(_rows_unlocked) + "/"
              + str(_workers * _per_worker) + " - the baseline is what makes the pass mean something)")
        # 22-24. A GUARDED WRITE MUST NOT CHANGE WHAT THE ARTIFACT IS (BUG-1540, MEASURED 2026-11-16). mkstemp
        #    creates 0600 and os.replace carries the TEMP file's mode onto the destination, so a rewrite of a 0644
        #    artifact left it -rw------- and a rewrite of an EXECUTABLE dropped its exec bit - invisibly to git
        #    (which records ONE bit), to git status/diff, to the commit boundary, and to every rail that reads
        #    staged bytes. #22-#24 are read off the PRODUCED FILE, and #22a is the NULL BASELINE (D-3273): a raw
        #    mkstemp file is asserted 0600 in the same run, so a pass cannot come from a wide umask or from a
        #    control that never entered the code path it claims to test.
        _declared_mode = int(str(write_policy()["new_file_mode"]), 8)
        _um = os.umask(0o022)
        os.umask(_um)                          # READING the umask is the only way; it is restored immediately
        _raw_fd, _raw = tempfile.mkstemp(dir=str(_tmpdir), prefix=".baseline_")
        os.close(_raw_fd)
        _mode_ctl = [("mode_22a_baseline_mkstemp_is_owner_only",
                      oct(stat.S_IMODE(os.stat(_raw).st_mode)), oct(0o600))]
        #: 22. A REWRITE PRESERVES THE DESTINATION'S MODE. 0o640 is chosen because it is neither mkstemp's 0600
        #: nor the declared 0644: a pass cannot come from either default.
        _keep = _tmpdir / "keeps_mode.yaml"
        _keep.write_text("a: 1" + chr(10), encoding="utf-8")
        os.chmod(_keep, 0o640)
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_keep, "a: 2" + chr(10), writer="selftest", owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_22_replace_preserves_destination_mode",
                          oct(stat.S_IMODE(os.stat(_keep).st_mode)), oct(0o640)))
        #: 23. A NEW ARTIFACT IS THE DECLARED MODE MINUS THE UMASK - not owner-only, and not the umask alone.
        _new = _tmpdir / "brand_new.yaml"
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_new, "a: 1" + chr(10), writer="selftest", owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_23_new_artifact_is_declared_not_owner_only",
                          oct(stat.S_IMODE(os.stat(_new).st_mode)), oct(_declared_mode & ~_um)))
        #: 24. AN EXECUTABLE STAYS EXECUTABLE. This is the arm that bit: pipeline/omlx_engine_guard.sh went
        #: 100755 -> 100644 under a rewrite, and it is the file launchd runs at boot.
        _ex = _tmpdir / "boot_script.sh"
        _ex.write_text("#!/bin/sh" + chr(10), encoding="utf-8")
        os.chmod(_ex, 0o755)
        with contextlib.redirect_stdout(io.StringIO()):
            write_document(_ex, "#!/bin/sh" + chr(10) + "echo hi" + chr(10), writer="selftest",
                           owned_keys={OWNED_ANY}, journal=False)
        _mode_ctl.append(("mode_24_executable_stays_executable",
                          oct(stat.S_IMODE(os.stat(_ex).st_mode)), oct(0o755)))
        for _n, _got, _want in _mode_ctl:
            print(("ok   selftest/" if _got == _want else "FAIL selftest/") + _n + " (" + _got + ")")
        if any(g != w for _n, g, w in _mode_ctl):
            return 1
    _inv, _ref = _selftest_counts()
    print("ok write_guard selftest: " + str(_inv) + " invariants hold (own-cell edit lands, foreign-cell edit refused, row-count "
          "change refused, OWNED_ANY honoured, cell-scoped DOCUMENT write refused, document pre-image receipted, a "
          "declared APPEND lands without re-terminating lines, an edit to the pre-image is an offence, a foreign "
          "column in an added row is refused, truncation is refused and a refused append writes nothing, a SUFFIX-ONLY append to a mixed-terminator ledger leaves the pre-image bytes as a prefix of the post-image, and a terminator smuggled inside a line is refused); the " + str(_ref) + " "
          "expected refusals are asserted with their output captured, and a PRE-IMAGE IS KEPT ONLY FOR AN "
          "ARTIFACT OF THE AUDITED TREE (a fixture's pre-image would land in the ONE store "
          "an auditor reads, BUG-560)")
    return 0
