#!/usr/bin/env python3
"""pipeline/stage6_leaf_gate_selftest.py - the D-2965 leaf-label gate's known-answer controls, OUTSIDE the writer.

WHY THIS LIVES IN ITS OWN MODULE (T-221/BUG-1492 method, the same one `stage6_supersede.py` records). The controls
below belong to `insert_fb`, and until 2026-11-19 they lived inside `pipeline/stage6_commit.py`. That file carries
99,856 bytes against the R5 deep tier's 100,000-byte cap - 144 bytes of headroom - and the BUG-1622 merge gate had to
be wired into it. Moving a SELF-TEST out is the only extraction in that file that cannot change what the writer does:
a test has no call path into a commit, so this move buys headroom at exactly zero behavioural risk, where extracting a
live function would buy the same bytes with a regression surface. The functions under test are imported, never copied
(C21), and the controls are unchanged byte for byte.

WHAT IT ASSERTS. That the leaf-label admission gate refuses every SILENT shape (blank, whitespace, None, a
disposition, an undeclared value), admits every declared ROLE, binds its verdict to the DECLARATION rather than to a
constant, fails closed when the declaration is malformed, and runs BEFORE any DB use.
"""
from __future__ import annotations


def selftest() -> int:
    """Known-answer controls for the D-2965 leaf-label admission gate (BOTH directions).

    A rail that accepts everything is not a rail (BUG-739's lesson), so these controls must SEE the
    gate refuse every silent shape AND admit every declared role, must SEE the verdict follow the
    DECLARATION rather than a constant, and must SEE a missing declaration fail closed at load.

    Returns:
        0 when every control held, 1 when any control failed (fail-closed, never an approval).
    """
    from pipeline import content_types as _ct

    #: The subjects are imported HERE, at call time, so this module holds no import edge into the writer at module
    #: load. `_LEAF_LABEL_REFUSALS` is bound to the writer's OWN list object, not a copy - the control asserts the
    #: refusal was RECORDED, and a copy would always be empty.
    from pipeline.stage6_commit import (
        _LEAF_LABEL_REFUSALS,
        insert_fb,
        leaf_label_fault,
        validate_fb_content_type,
    )

    failures: list[str] = []
    checks: list[tuple[str, object, object]] = []

    # (1) DIRECTION A — the refusal shapes.
    for _label, _value in (("blank string", ""), ("whitespace only", "   "), ("None", None)):
        checks.append((f"REFUSED as absent: {_label}", leaf_label_fault(_value), "absent"))
    for _disp in sorted(_ct.CONTENT_TYPE_DISPOSITIONS):
        checks.append(
            (f"REFUSED as disposition: {_disp}", leaf_label_fault(_disp), f"disposition:{_disp}")
        )
    checks.append(
        ("REFUSED as undeclared: 'fact' (the cemetery, dropped_content_types)",
         leaf_label_fault("fact"), "undeclared:fact")
    )

    # (2) DIRECTION B — every declared ROLE is admitted (the store's own 5 values).
    for _role in sorted(_ct.CONTENT_TYPES):
        checks.append((f"ADMITTED role: {_role}", leaf_label_fault(_role), None))

    # (3) THE SCOPE SPLIT IS ASSERTED, not assumed: the S2/pre-classification validator keeps the
    # FULL vocabulary by design, so the leaf gate is the ONLY narrowing — if someone narrows the
    # shared validator instead, this control fires and the reasoning must be re-decided.
    checks.append(("scope split: validate_fb_content_type('quarantine') stays ACCEPTED (S2 layer)",
                   validate_fb_content_type("quarantine"), "quarantine"))
    checks.append(("scope split: the leaf gate refuses the SAME value",
                   leaf_label_fault("quarantine"), "disposition:quarantine"))

    for _name, _got, _want in checks:
        if _got != _want:
            failures.append(f"{_name}: got {_got!r}, want {_want!r}")

    # (4) THE CONTROL BINDS CODE TO THE DECLARATION (D-2953's lesson): flipping the declared flags
    # must FLIP the verdict. A gate hardcoded to True would pass (1)-(2) and fail exactly here.
    _saved = _ct.LEAF_ADMISSION
    try:
        _ct.LEAF_ADMISSION = {"require_role": False, "refuse_dispositions": False}
        if leaf_label_fault("") is not None:
            failures.append("declaration not bound: require_role:false still refused a blank")
        if leaf_label_fault("quarantine") is not None:
            failures.append("declaration not bound: refuse_dispositions:false still refused a disposition")
        if leaf_label_fault("fact") != "undeclared:fact":
            failures.append("an UNDECLARED value must stay refused at ANY declaration (not switchable)")
    finally:
        _ct.LEAF_ADMISSION = _saved

    # (5) DIRECTION C — a MISSING declaration FAILS CLOSED AT LOAD (the "silently disabled control"
    # direction: the dangerous one, because it looks green).
    for _bad, _why in ((None, "missing block"), ({}, "empty block"),
                       ({"require_role": True}, "missing refuse_dispositions"),
                       ({"require_role": True, "refuse_dispositions": "yes"}, "non-bool")):
        try:
            _ct._validate_admission(_bad)
        except SystemExit:
            pass
        else:
            failures.append(f"a {_why!r} commit_gate must FAIL CLOSED at load, not default")

    # (6) THE ENFORCEMENT POINT: assert the gate is the FIRST thing insert_fb does. conn=None is
    # deliberately unusable — a refusal must return False WITHOUT touching the connection, so if the
    # gate ever moves below the DB use these raise instead of returning False.
    for _label, _fb in (("blank", {"fb_id": "selftest", "name": "selftest", "content_type": ""}),
                        ("disposition", {"fb_id": "selftest", "name": "selftest", "content_type": "quarantine"}),
                        ("undeclared", {"fb_id": "selftest", "name": "selftest", "content_type": "fact"})):
        _before = len(_LEAF_LABEL_REFUSALS)
        try:
            _verdict = insert_fb(None, _fb)  # type: ignore[arg-type]
        except Exception as exc:  # noqa: BLE001 — the point is that NOTHING may be touched
            failures.append(f"insert_fb({_label}) reached the DB before refusing: {type(exc).__name__}")
            continue
        if _verdict is not False:
            failures.append(f"insert_fb({_label}) returned {_verdict!r}, want False")
        if len(_LEAF_LABEL_REFUSALS) != _before + 1:
            failures.append(f"insert_fb({_label}) did not record a NAMED refusal")

    total = len(checks) + 4 + 3
    print(f"stage6 leaf-label gate (D-2965) selftest: {total} control(s)")
    if failures:
        for _f in failures:
            print(f"   ❌ {_f}")
        print(f"   {len(failures)} FAILED — the gate is NOT trustworthy (fail-closed)")
        return 1
    print("   ✅ all controls held — refusal shapes REFUSED, roles ADMITTED, verdict bound to the "
          "DECLARATION, missing declaration FAIL-CLOSED, refusals recorded before any DB use")
    return 0




if __name__ == "__main__":
    raise SystemExit(selftest())
