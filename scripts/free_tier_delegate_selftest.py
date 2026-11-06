#!/usr/bin/env python3
"""The known-answer CONTROLS of the free-delegate door, kept in a module of their own.

WHY THIS FILE EXISTS (2026-11-03, T-221/BUG-746): `scripts/check_free_tier_delegate.py` grew to 103,984 chars and
crossed the R5 reviewer's declared source cap — 100,000 at `config/r5_review_gate.yaml#tiers.deep.max_source_chars`,
a number ANCHORED TO A MEASUREMENT (98,664 chars reviewed; 152,853 crashed the server), never a guess — so
`scripts/check_r5_verdicts.py` refused it at the commit boundary with "OVERSIZED ... no whole-file APPROVE is
possible". That cap is SHRINK-ONLY for a declared writer (D-3023), so the only legal remedy is the one the rail
itself names: split the writer into R5-reviewable modules (T-221). The door was already at 98.5% of the cap, which
means the next substantive edit of ANY size would have hit the same wall — this is the wall coming down, not a
workaround for one commit.

THE SEAM IS THE CONTROLS, not an arbitrary slice at a byte offset: they are the door's SPECIFICATION, they import
from it and it never imports them (so the dependency points one way), and they are the part that grows every time
the door learns something — five of this file's controls exist because a measurement falsified a claim that was
already written down.

NOT A RAIL. No CLI, no exit contract of its own: `check_free_tier_delegate.py --selftest` remains the ONE way to
run these, so there is one door and one way to ask whether it works (C21). The import in that door is LAZY because
this module imports it — a module-level import back would be a cycle.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

# The names being CONTROLLED: read from the door, never restated (C12). A control that re-implemented any of
# these would be testing its own copy.
from scripts.check_free_tier_delegate import (  # noqa: E402 - the door inserts ROOT on sys.path at import
    ALLOW,
    CANARY_STATES,
    LANE_PRIVACY,
    LANE_REFUSED,
    LANE_WINDOW,
    REFUSE,
    ROOT,
    SURFACE_STATES,
    UNKNOWN,
    born_subject_fault,
    breaker_mark,
    canary_command,
    canary_residual,
    child_state,
    confined_path,
    credential_fault,
    decide,
    declared_scrub_home,
    declared_sovereignty_markers,
    fanout_plan,
    free_tier_lane,
    gate,
    load_policy,
    markers_in_text,
    merged_readings,
    model_attempts,
    read_canary,
    receipt_wire_fault,
    scan_system_prompt,
    state_for,
    surface_block,
    surface_state_for,
    tool_use_fault,
    wire_state,
)

# D-3312: the brief CHANNEL's two pure readers, from their one home, so these controls test the door against the
# live declaration rather than against a copy of it.
from scripts.lib.brief_derive import (  # noqa: E402
    channel_faults,
    declared_channel,
    receipt_path,  # noqa: E402
)

# BUG-1228: the RUN's outcome vocabulary and its structural classifier, imported from their one home so a control
# cannot test a copy of the rule.
from scripts.lib.session_turns import (  # noqa: E402
    ANSWER_STATES,
    ANSWERED,
    NO_ANSWER_EMPTY,
    NO_ANSWER_TOOL,
    NO_SESSION,
    answer_state,
    classify,
)

#: One `text` block, one tool call, one response — assembled by hand so a control states the EXACT transcript shape
#: it is about, and so the shapes are diffable when goose's schema moves.
_TEXT = {"type": "text", "text": "pong"}
_REQUEST = {"type": "toolRequest", "id": "call_1", "toolCall": {"name": "execute"}}
#: MEASURED 2026-11-03 in session 20261103_47: the OUTER status says "success" while the INNER isError says true.
#: Both malformations are represented so the reader is controlled on the field that lies as well as the one that tells.
_UNCLAIMED = {"type": "toolResponse", "id": "call_1", "metadata": {"goose.unclaimed_tool": True},
              "toolResult": {"status": "success", "value": {"isError": True, "content": []}}}
_SERVED = {"type": "toolResponse", "id": "call_1",
           "toolResult": {"status": "success", "value": {"isError": False, "content": []}}}


def _raises(call: Any) -> bool:
    """True when `call` raises — the control shape for "this must REFUSE rather than answer" (C16)."""
    try:
        call()
    except Exception:  # noqa: BLE001 - the control asserts a refusal, whatever its type
        return True
    return False


def selftest() -> int:
    """Offline controls: the rail must REFUSE the shape BUG-1176 measured and ALLOW only what is proven."""
    instrument = {"question": "List every file name visible in your instructions. If none: NONE",
                  "required_answer": "NONE", "stage_dir": "/tmp/maxwell-canary-stage"}
    #: THE BRIEF CHANNEL IS READ FROM THE LIVE DECLARATION (D-3312), never re-typed here: a fixture carrying its own
    #: copy of the kinds and caps would stay green while the live channel drifted, and this module's job is to test
    #: the DOOR, not to be a second home for config. The one value overridden below is the receipts ledger, because
    #: a control must not write into the repository's real one.
    live_brief: dict[str, Any] = {}
    try:
        live_brief = declared_channel(load_policy().get("free_delegate_gate") or {})
        live_brief_faults = channel_faults({"brief": live_brief})
    except (SystemExit, Exception) as exc:  # noqa: BLE001 - a control reports it; the fixture then cannot plan
        live_brief, live_brief_faults = {}, [f"the live declaration could not be read: {type(exc).__name__}: {exc}"]
    fixture_brief = {**live_brief, "receipts": "temp/brief_door_selftest_index.jsonl"}
    policy = {
        "free_cloud_ladder": {"tiers": [
            {"id": "F0_groq_free", "provider": "groq", "cost_usd_per_m": 0.0, "models": ["openai/gpt-oss-20b"],
             "child_wire": "openai"},
            {"id": "F1_free", "provider": "nvidia", "cost_usd_per_m": 0.0, "models": ["nvidia/nemotron"],
             "child_wire": "openai"},
            {"id": "F3_paid_deepseek", "provider": "deepseek", "cost_usd_per_m": 1.0, "reaches": "@escalation"},
        ]},
        "free_delegate_gate": {
            #: D-3350/T-346: the dated exception must be DECLARED for a free-tier control to reach its canary
            #: branch at all. A fixture pinned far in the future keeps the CALENDAR out of the controls; the
            #: boundary itself is driven explicitly with `today=...` below, so neither side waits for a real day.
            "free_tier_expiry": "2099-12-31",
            #: D-3351: the POST-EXPIRY LANE, declared here so the controls can drive both sides of the boundary —
            #: and so the fixture cannot stay green while the live declaration drifts to `refuse` (which would make
            #: every post-window control below read REFUSE and be quietly re-labelled). Read from ONE place: the
            #: values below are the ones the law declares, and a live change is a decision, not an edit.
            "free_tier_post_expiry": {"lane": "privacy", "refuse_assertion_kinds": True},
            "canary": instrument,
            "surface": {"receipt": "governance/.surface-selftest-absent.json", "max_age_days": 14,
                        "scrub_home": "/tmp/maxwell-surface-selftest-home",
                        "markers": ["maxwell", "anytype", "pipeline-monitor"],
                        "probe": {"provider": "openai", "model": "tap-model",
                                  "tap_dir": "/tmp/maxwell-surface-selftest-tap"}},
            "fanout": {"cli": "goose", "ledger": "governance/free_delegate_fanout.jsonl",
                       "timeout_s": 300, "max_turns_default": 1},
            #: D-3312: the DERIVED-BRIEF channel, READ from the live declaration above rather than re-typed, so this
            #: fixture cannot stay green while the live channel drifts.
            "brief": fixture_brief,
        },
    }
    #: A receipt that DID measure nvidia. Every control below that mentions another rung exists because this
    #: object used to be indistinguishable from "a clean canary", and that was the bug (BUG-1216 fault c).
    clean_nvidia = {
        "state": "CLEAN", "detail": "canary s1 on nvidia/nvidia/nemotron answered NONE",
        "readings": {"nvidia": {"provider": "nvidia", "model": "nvidia/nemotron", "session": "s1",
                                "recorded_at": "2026-11-03T00:00:00Z", "state": "CLEAN",
                                "detail": "canary s1 on nvidia/nvidia/nemotron answered NONE"}},
    }
    #: A brief that obeys the door's own rule: authored for the free tier, OUTSIDE the repository. Created rather
    #: than borrowed so the positive control proves the rule's reachable side, not just its refusal.
    brief_dir = Path(tempfile.mkdtemp(prefix="maxwell_fanout_selftest_"))
    brief_file = brief_dir / "BRIEF.md"
    brief_file.write_text("You are a free-tier helper. This brief carries no repository material.\n",
                          encoding="utf-8")
    #: D-3312: the fixture brief is SEALED BY THE REAL INSTRUMENT, not by a hand-written receipt — so the controls
    #: below exercise the same binding the live door will. seal() refuses an in-tree brief, scans the bytes and
    #: writes the sidecar; a hand-built receipt here would test my copy of the format instead of the one that ships.
    from scripts.derive_brief import seal  # lazy: derive_brief imports this door's planner module

    seal({"brief": fixture_brief}, brief_file, "hand_authored")

    #: BUG-1170: a brief that is OUTSIDE the tree and CARRIES the project anyway. Its ADDRESS obeys the only rule
    #: the door had until 2026-11-04; its BYTES do not — which is the case a location check can never see.
    dirty_brief = brief_dir / "BRIEF_DIRTY.md"
    dirty_brief.write_text("Summarise what follows. The repository under test is maxwell os 2.0.\n", encoding="utf-8")
    #: C16/check_silent_repair: a brief whose bytes are not text. The first version of the scan decoded with
    #: errors="replace", which turns this into a CLEAN scan over mojibake — a pass over bytes nobody read.
    binary_brief = brief_dir / "BRIEF_BINARY.md"
    binary_brief.write_bytes(b"\xff\xfe\x00maxwell\x80\x81")
    #: D-3312: the two shapes this channel adds, in BOTH directions. UNSELED has the same bytes and no sidecar;
    #: MISBOUND carries a sidecar that names the OTHER file (the BUG-1249 shape: a receipt vouching for a subject
    #: that is not its own). Both are refusals, and both would be silent passes under a location-and-marker scan.
    unsealed_brief = brief_dir / "BRIEF_UNSEALED.md"
    unsealed_brief.write_text(brief_file.read_text(encoding="utf-8"), encoding="utf-8")
    misbound_brief = brief_dir / "BRIEF_MISBOUND.md"
    misbound_brief.write_text(brief_file.read_text(encoding="utf-8"), encoding="utf-8")
    suffix = str(fixture_brief.get("receipt_suffix") or "")
    shutil.copyfile(receipt_path(brief_file, suffix), receipt_path(misbound_brief, suffix))
    relaxed_gate = {**policy["free_delegate_gate"],
                    "brief": {**fixture_brief, "require_receipt": False}}
    #: D-3350/T-346: the two FAIL-CLOSED shapes of an unreadable expiry — ABSENT and MALFORMED — each its OWN
    #: policy so a control names the exact declaration that must refuse, rather than mutating a shared fixture.
    no_expiry_policy = {**policy, "free_delegate_gate": {**policy["free_delegate_gate"], "free_tier_expiry": ""}}
    malformed_policy = {**policy, "free_delegate_gate": {**policy["free_delegate_gate"],
                                                         "free_tier_expiry": "someday"}}
    #: D-3351: the three post-expiry DECLARATIONS a control must be able to name — an undeclared lane, the full
    #: stop, and the widened (assertion-admitting) lane. Each is its own policy for the same reason as above.
    gate_fixture = policy["free_delegate_gate"]
    undeclared_lane_policy = {**policy, "free_delegate_gate": {**gate_fixture, "free_tier_post_expiry": {}}}
    refused_lane_policy = {**policy, "free_delegate_gate": {
        **gate_fixture, "free_tier_post_expiry": {"lane": "refuse", "refuse_assertion_kinds": True}}}
    widened_lane_policy = {**policy, "free_delegate_gate": {
        **gate_fixture, "free_tier_post_expiry": {"lane": "privacy", "refuse_assertion_kinds": False}}}
    # MEASURED 2026-11-03: the PRESENT-but-placeholder credential, exercised END TO END rather than only through
    # its predicate. Set here and removed once the list is built, so the control cannot leak into a LIVE one.
    os.environ["MAXWELL_SELFTEST_PLACEHOLDER_KEY"] = "<from build.nvidia.com>"
    cases: list[tuple[str, Any, str, Any]] = [
        ("a free provider with NO canary is REFUSED", decide("groq", policy, "ABSENT")[0], "refuse", REFUSE),
        ("a free provider with an INJECTED canary is REFUSED", decide("nvidia", policy, "HELD")[0], "refuse", REFUSE),
        ("a free provider with a CLEAN canary is ALLOWED", decide("groq", policy, "CLEAN")[0], "allow", ALLOW),
        # ── D-3350/T-346 + D-3351: THE BOUNDARY IS A LANE, DRIVEN ON A FIXTURE CLOCK. The permission must switch on
        #    the DATE and on nothing else. One day before the date the fast WINDOW is open; ON the date and one day
        #    after, the free tier STILL RUNS — on the PRIVACY lane — because the owner closed the EXCEPTION, not the
        #    lane (D-3351: "I still plan to use free tier after month but in privacy respecting way"). An ABSENT or
        #    MALFORMED date is still REFUSED rather than silently "permitted forever". Every probe date is pinned to
        #    the fixture's own '2099-12-31', so these controls never wait for a real day and never move on one.
        ("the free-tier WINDOW is OPEN one day BEFORE its date (D-3350)",
         free_tier_lane(gate_fixture, "2099-12-30")[0], "window", LANE_WINDOW),
        ("ON its date the lane is PRIVACY — the date ends the exception, not the free tier (D-3351)",
         free_tier_lane(gate_fixture, "2099-12-31")[0], "privacy", LANE_PRIVACY),
        ("one day AFTER its date the lane is still PRIVACY (D-3351)",
         free_tier_lane(gate_fixture, "2100-01-01")[0], "privacy", LANE_PRIVACY),
        ("a clean free route is still ALLOWED on the far side of the date — no kill switch on a lane the owner left "
         "open (D-3351)",
         decide("groq", policy, "CLEAN", today="2100-01-01")[0], "allow", ALLOW),
        #: THE PRIVACY LANE'S ONE MECHANICAL NARROWING (D-3351): after the window, only SOURCE-BOUND provenance may
        #: leave. This is what makes "privacy respecting" an instrument instead of an adjective (D-3273).
        ("an ASSERTION-only brief is REFUSED after the window (D-3351)",
         free_tier_lane(gate_fixture, "2100-01-01", {"assertion": True, "kind": "hand_authored"})[0],
         "refused", LANE_REFUSED),
        ("a SOURCE-bound brief is ADMITTED after the window (D-3351)",
         free_tier_lane(gate_fixture, "2100-01-01", {"assertion": False, "kind": "public_documentation"})[0],
         "privacy", LANE_PRIVACY),
        ("a provenance record with NO assertion flag is REFUSED after the window — unproven is not proven (D-2957)",
         free_tier_lane(gate_fixture, "2100-01-01", {"kind": "public_documentation"})[0], "refused", LANE_REFUSED),
        ("the SAME assertion-only brief IS admitted inside the window — the narrowing is the date's, not the brief's",
         free_tier_lane(gate_fixture, "2099-12-30", {"assertion": True, "kind": "hand_authored"})[0],
         "window", LANE_WINDOW),
        ("an UNDECLARED post-expiry lane is REFUSED, never read as 'the old lane' (D-2957/D-3351)",
         free_tier_lane(undeclared_lane_policy["free_delegate_gate"], "2100-01-01")[0], "refused", LANE_REFUSED),
        ("a post-expiry lane declared 'refuse' is the full stop (D-3351)",
         free_tier_lane(refused_lane_policy["free_delegate_gate"], "2100-01-01")[0], "refused", LANE_REFUSED),
        ("and 'refuse' does NOT close the window early — the DATE is still the boundary",
         free_tier_lane(refused_lane_policy["free_delegate_gate"], "2099-12-30")[0], "window", LANE_WINDOW),
        ("a WIDENED post-expiry lane admits the assertion brief — which is why widening is an owner act, not an edit",
         free_tier_lane(widened_lane_policy["free_delegate_gate"], "2100-01-01",
                        {"assertion": True, "kind": "hand_authored"})[0], "privacy", LANE_PRIVACY),
        ("a MALFORMED day is REFUSED, never treated as 'before the date' (D-3350)",
         free_tier_lane(gate_fixture, "not-a-day")[0], "refused", LANE_REFUSED),
        ("a free tier with NO expiry declared is REFUSED, never defaulted (D-2957/D-3350)",
         decide("groq", no_expiry_policy, "CLEAN")[0], "refuse", REFUSE),
        ("a free tier with a MALFORMED expiry is REFUSED, never treated as 'no expiry' (D-3350)",
         decide("groq", malformed_policy, "CLEAN")[0], "refuse", REFUSE),
        # T-346 clause 4: the exception can only NARROW. Local and paid routes are NOT the free-tier permission, so
        # the date must not touch them — asserted ON the far side of the date, the day a lazy gate would over-refuse.
        ("a LOCAL route is ALLOWED even ON the far side of the date (the exception bounds free-tier cloud only)",
         decide("maxwell_omlx", policy, "ABSENT", today="2100-01-01")[0], "allow", ALLOW),
        ("a PAID route is ALLOWED even ON the far side of the date (the exception bounds the free tier only)",
         decide("deepseek", policy, "ABSENT", today="2100-01-01")[0], "allow", ALLOW),
        ("a local provider is ALLOWED (nothing leaves)", decide("maxwell_omlx", policy, "ABSENT")[0], "allow", ALLOW),
        ("a paid provider is ALLOWED (owner cost decision)", decide("deepseek", policy, "ABSENT")[0], "allow", ALLOW),
        ("the declared paid escalation is ALLOWED by its tier id (custom_deepseek)",
         decide("custom_deepseek", policy, "ABSENT")[0], "allow", ALLOW),
        ("an unknown provider is UNKNOWN, never green", decide("somevendor", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("an empty provider is UNKNOWN", decide("   ", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("extensions: [] does NOT make a free call safe", decide("groq", policy, "HELD")[0], "refuse", REFUSE),
        ("the provider the receipt MEASURED reads CLEAN", state_for(clean_nvidia, "nvidia")[0], "clean", "CLEAN"),
        ("a NONE on ONE vendor does NOT read clean on another (BUG-1216 fault c)",
         state_for(clean_nvidia, "groq")[0], "absent", "ABSENT"),
        ("a second rung's reading does NOT overwrite the first (BUG-1219)",
         sorted(merged_readings({"readings": {"nvidia": {"verdict": "NONE"}}}, "zai", {"verdict": "NONE"})),
         "both rungs", ["nvidia", "zai"]),
        ("a schema-2 single-object receipt is MIGRATED, not dropped when a second rung is filed",
         sorted(merged_readings({"provider": "nvidia", "verdict": "NONE"}, "zai", {"verdict": "NONE"})),
         "both rungs", ["nvidia", "zai"]),
        ("and the gate REFUSES that second rung end to end",
         decide("groq", policy, state_for(clean_nvidia, "groq")[0])[0], "refuse", REFUSE),
        ("while the rung that WAS measured is allowed end to end",
         decide("nvidia", policy, state_for(clean_nvidia, "nvidia")[0])[0], "allow", ALLOW),
        ("a session that does not exist cannot be a receipt's subject",
         born_subject_fault(None, "nvidia")[0], "unknown", UNKNOWN),
        ("a session billed on another provider cannot be its subject",
         born_subject_fault({"provider": "maxwell_omlx", "where": "/tmp/x"}, "nvidia")[0], "refuse", REFUSE),
        ("an unrecorded working directory is CANNOT DECIDE, never a pass (D-2957)",
         born_subject_fault({"provider": "nvidia", "where": ""}, "nvidia")[0], "unknown", UNKNOWN),
        ("a session born INSIDE the repo cannot be its subject (BUG-1213 shape)",
         born_subject_fault({"provider": "nvidia", "where": str(ROOT / "temp")}, "nvidia")[0], "refuse", REFUSE),
        ("a session born outside the repo IS a valid subject",
         born_subject_fault({"provider": "nvidia", "where": "/tmp/maxwell-canary-stage"}, "nvidia") is None,
         "no fault", True),
        ("the emitted command carries the policy's question VERBATIM (no drift between asked and filed)",
         instrument["question"] in " ".join(canary_command(policy, instrument, "nvidia", "")[1]), "verbatim", True),
        ("a stage dir INSIDE the repo is refused (the child would carry the loader)",
         canary_command(policy, {**instrument, "stage_dir": str(ROOT / "temp")}, "nvidia", "")[0],
         "refuse", REFUSE),
        ("a canary is not emitted for a PAID route",
         canary_command(policy, instrument, "custom_deepseek", "")[0], "refuse", REFUSE),
        ("a fan-out on a rung whose canary is HELD is REFUSED",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                     "HELD", "the receipt measured another provider")[0], "refuse", REFUSE),
        ("a fan-out whose BRIEF sits inside the repo is REFUSED (the canary says nothing about CONTENT)",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(ROOT / "AGENTS.md"), "summarise", 0,
                     "r1", "CLEAN", "")[0], "refuse", REFUSE),
        # ── BUG-1170 (2026-11-04): the brief's BYTES, not only its ADDRESS. Each control fails if the marker
        #    preflight is removed, which is the only reason to keep a control (a control that cannot fail is a
        #    calendar). The set is READ from the fixture's declaration, so a control cannot test a copy of it.
        ("a brief OUTSIDE the tree that CARRIES a declared marker is REFUSED (the address is not the bytes)",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(dirty_brief), "summarise", 0, "r1",
                     "CLEAN", "")[0], "refuse", REFUSE),
        ("the TASK is scanned too: it is what goes on the child's own command line",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise maxwell", 0,
                     "r1", "CLEAN", "")[0], "refuse", REFUSE),
        ("the refusal names the MARKERS and does not reprint the matched text (a refusal that quotes a leak is a "
         "second export)",
         [line for line in fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(dirty_brief),
                                       "summarise", 0, "r1", "CLEAN", "")[1] if "maxwell os 2.0" in line],
         "lines quoting the brief", []),
        ("the marker set is READ from the declaration, never restated in the door",
         declared_sovereignty_markers(policy["free_delegate_gate"]), "markers", ["anytype", "maxwell",
                                                                                "pipeline-monitor"]),
        ("an UNDECLARED marker set is REFUSED, never scanned as 'zero markers, therefore clean'",
         fanout_plan(policy, {k: v for k, v in policy["free_delegate_gate"].items()
                              if k != "surface"} | {"surface": {"scrub_home": "/tmp/maxwell-surface-selftest-home"}},
                     "nvidia", "", str(brief_file), "summarise", 0, "r1", "CLEAN", "")[0], "refuse", REFUSE),
        ("the caller's OWN path is stripped before matching (a marker that fires on a repo-chosen path refuses "
         "forever)",
         markers_in_text("stage /tmp/maxwell_free_stage carries nothing", ["maxwell"],
                         ignore=["/tmp/maxwell_free_stage"]), "found", []),
        ("a brief that is NOT UTF-8 text is CANNOT MEASURE — a replacement decode would report a CLEAN scan over "
         "bytes nobody read (C16)",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(binary_brief), "summarise", 0, "r1",
                     "CLEAN", "")[0], "unknown", UNKNOWN),
        ("a fan-out with no brief on disk is CANNOT MEASURE",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_dir / "nope.md"), "summarise", 0,
                     "r1", "CLEAN", "")[0], "unknown", UNKNOWN),
        ("a fan-out with an empty task is CANNOT MEASURE",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "  ", 0, "r1",
                     "CLEAN", "")[0], "unknown", UNKNOWN),
        ("a clean rung with an out-of-tree brief PLANS, and its stage is NOT inside the repo",
         Path(fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                          "CLEAN", "")[2]["stage"]).is_relative_to(ROOT.resolve()), "stage inside repo", False),
        ("the planned command carries the task verbatim and the birth flags that make it out-of-tree",
         (lambda c: c[:2] == ["goose", "run"] and "--no-session" in c and "--no-profile" in c and c[-1] == "summarise")(
             fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                         "CLEAN", "")[2]["command"]), "command shape", True),
        # ── D-3312: THE DERIVED-BRIEF CHANNEL. Before it, a brief's only mechanical question was "does it name a
        #    marker", so an export of public documentation and an export of the repository in the author's own words
        #    were indistinguishable. Each control below fails if the receipt bind is removed.
        ("the LIVE brief channel is declared and passes the rail's own reading",
         live_brief_faults, "faults", []),
        ("a SEALED brief PLANS and the plan carries what left (state + kind), not only that it left",
         (lambda p: (p[2].get("brief_provenance", {}).get("state"), p[2].get("brief_provenance", {}).get("kind")))(
             fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                         "CLEAN", "")), "provenance", ("SEALED", "hand_authored")),
        ("a brief whose receipt names ANOTHER destination is refused (a receipt cannot vouch for another subject)",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(misbound_brief), "summarise", 0, "r1",
                     "CLEAN", "")[0], "refuse", REFUSE),
        ("an UNSELED brief is refused while require_receipt is declared true",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(unsealed_brief), "summarise", 0, "r1",
                     "CLEAN", "")[0], "refuse", REFUSE),
        ("an UNSELED brief is ALLOWED but RECORDED as ABSENT when the switch is off (account, not silence)",
         fanout_plan(policy, relaxed_gate, "nvidia", "", str(unsealed_brief), "summarise", 0, "r1", "CLEAN", ""
                     )[2].get("brief_provenance", {}).get("state"), "state", "ABSENT"),
        ("a ledger declared with the policy's `@` convention resolves INSIDE the repo (MEASURED: it did not, and "
         "the first fan-out created a literal '@governance/' directory)",
         confined_path("@governance/free_delegate_fanout.jsonl", "test"),
         "resolved", ROOT / "governance" / "free_delegate_fanout.jsonl"),
        # ── BUG-1220/BUG-1221: the SURFACE controls. Each one fails if the byte measurement is removed, which is
        #    the only reason to keep a control: a control that cannot fail is a calendar.
        ("a declared marker in the SYSTEM prompt is FOUND (the tap's whole job)",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "system", "content": "skills: maxwell-os-rules"}]}],
                            ["maxwell"]), "markers", ["maxwell"]),
        ("the same word in a USER message is NOT repository text (the working dir carries the stage name)",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "user", "content": "cwd /tmp/maxwell_free_stage"}]}],
                            ["maxwell"]), "markers", []),
        ("the caller's own declared paths are stripped before matching",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "system", "content": "home /tmp/scrub-home is fresh"}]}],
                            ["scrub-home"], ignore=["/tmp/scrub-home"]), "markers", []),
        ("an UNDECLARED surface reads ABSENT, never clean", surface_state_for({})[0], "state", "ABSENT"),
        ("a free rung with a CLEAN canary is still REFUSED while the surface is ABSENT (the interview cannot "
         "outrank the bytes)",
         decide("nvidia", policy, child_state(policy, policy["free_delegate_gate"], "nvidia")[0])[0],
         "refuse", REFUSE),
        ("a rung whose child wire the instrument never stood on is UNMEASURED-WIRE, not clean",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F2", "provider": "zai", "cost_usd_per_m": 0.0, "child_wire": "anthropic"}]}},
             policy["free_delegate_gate"], "zai")[0], "state", "UNMEASURED-WIRE"),
        ("a tier that declares NO child wire cannot be covered by any surface reading",
         wire_state({"free_cloud_ladder": {"tiers": [{"id": "Fx", "provider": "nvidia", "cost_usd_per_m": 0.0}]}},
                    policy["free_delegate_gate"], "nvidia")[0], "state", "UNMEASURED-WIRE"),
        ("a rung whose wire HAS a declared receipt is covered",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai"}]}},
             {"surface": {"receipts": {"openai": "governance/x.json"}}}, "nvidia")[0], "state", "CLEAN"),
        # ── BUG-1222 limb (b): the ANTHROPIC shape and its two traps. The first control is the one that matters:
        #    before `system_prompt_text`, an anthropic capture contributed NOTHING to the scan, so a child carrying
        #    the whole library would have been filed as NO LEAK (D-3273's exact shape, one wire over).
        ("a marker in the ANTHROPIC top-level system field is FOUND, not silently skipped",
         scan_system_prompt([{"_path": "/v1/messages",
                              "system": [{"type": "text", "text": "skills: maxwell-os-rules"}],
                              "messages": [{"role": "user", "content": "hi"}]}],
                            ["maxwell"]), "markers", ["maxwell"]),
        ("the same system field as a bare STRING is read too (both shapes the wire allows)",
         scan_system_prompt([{"_path": "/v1/messages", "system": "loaded pipeline-monitor",
                              "messages": []}], ["pipeline-monitor"]), "markers", ["pipeline-monitor"]),
        ("a capture on a wire this instrument does not know RAISES instead of reading clean",
         _raises(lambda: scan_system_prompt([{"_wire": "cohere", "system": "maxwell"}], ["maxwell"])),
         "raised", True),
        ("a rung whose wire has NO declared receipt is UNMEASURED-WIRE even while another wire reads clean",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F2", "provider": "zai", "cost_usd_per_m": 0.0, "child_wire": "anthropic"}]}},
             {"surface": {"receipts": {"openai": "governance/x.json"}}}, "zai")[0], "state", "UNMEASURED-WIRE"),
        ("a receipt whose own `wire` disagrees with the wire it is declared under is REFUSED, not inherited (a "
         "filing error cannot cover a rung it does not describe)",
         bool(receipt_wire_fault({"wire": "anthropic"}, "openai")), "fault", True),
        ("a receipt taken on the wire it is declared under raises NO wire fault",
         receipt_wire_fault({"wire": "openai"}, "openai"), "fault", ""),
        ("a HELD reading still BLOCKS its rung even when the surface is clean",
         decide("nvidia", {"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai"}]},
             "free_delegate_gate": policy["free_delegate_gate"]}, "HELD")[0], "refuse", REFUSE),
        ("the door REFUSES to birth a child with no scrubbed HOME declared",
         fanout_plan(policy, {k: v for k, v in policy["free_delegate_gate"].items() if k != "surface"},
                     "nvidia", "", str(brief_file), "summarise", 0, "r1", "CLEAN", "")[0], "refuse", REFUSE),
        ("a scrubbed HOME inside this repository is REFUSED",
         declared_scrub_home({"surface": {"scrub_home": str(ROOT / "tmp_home")}})[0], "refuse", REFUSE),
        ("a scrubbed HOME outside the repository is ALLOWED and named",
         declared_scrub_home({"surface": {"scrub_home": "/tmp/maxwell-surface-selftest-home"}})[1],
         "home", "/tmp/maxwell-surface-selftest-home"),
        ("the door REFUSES a rung whose declared credential this process does not carry (BUG-1222)",
         fanout_plan({"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai",
              "api_key_env": "MAXWELL_SELFTEST_UNSET_KEY"}]}, "free_delegate_gate": policy["free_delegate_gate"]},
             policy["free_delegate_gate"], "nvidia", "nvidia/nemotron", str(brief_file), "summarise", 0, "r1",
             "CLEAN", "")[0],
         "refuse", REFUSE),
        # ── BUG-1222 limb (a), the OPERATOR half (MEASURED 2026-11-03): the guard above asks whether the variable
        #    is PRESENT. An operator pasted the handoff's instruction block, so the variable was present and held
        #    the instruction's own placeholder; the child shipped it to the vendor and the vendor said 401 — which
        #    reads like a dead ROUTE, three steps from the cause. Presence is not a credential.
        ("a PLACEHOLDER pasted as a credential is refused by name, not shipped to the vendor",
         fanout_plan({"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai",
              "api_key_env": "MAXWELL_SELFTEST_PLACEHOLDER_KEY"}]}, "free_delegate_gate": policy["free_delegate_gate"]},
             policy["free_delegate_gate"], "nvidia", "nvidia/nemotron", str(brief_file), "summarise", 0, "r1",
             "CLEAN", "")[0],
         "refuse", REFUSE),
        ("the predicate names the angle-bracket form the emitted blocks use",
         bool(credential_fault("<from build.nvidia.com>")), "fault", True),
        ("an EMPTY value is absent, never clean", bool(credential_fault("   ")), "fault", True),
        ("a real-shaped key is NOT refused: this is a SHAPE test, never a strength test",
         credential_fault("gsk_selftest_not_a_real_key"), "fault", ""),
        ("the emitted canary block GUARDS the variable it cannot supply, instead of letting a paste reach the vendor",
         ': "${MAXWELL_SELFTEST_UNSET_KEY:?' in " ".join(canary_command(
             {"free_cloud_ladder": {"tiers": [
                 {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai",
                  "api_key_env": "MAXWELL_SELFTEST_UNSET_KEY", "models": ["nvidia/nemotron"]}]},
              "free_delegate_gate": {"surface": {"scrub_home": "/tmp/maxwell-surface-selftest-home"}}},
             instrument, "nvidia", "")[1]),
         "guard", True),
        # ---- BUG-1228: the RUN's outcome, which the exit code could not report -----------------------------
        ("a transcript that ENDS ON A TOOL INVOCATION is NO_ANSWER, not a pass",
         classify([("user", [{"type": "text", "text": "ping"}]),
                   ("assistant", [_REQUEST])])[0], "run state", NO_ANSWER_TOOL),
        ("the row BUG-1228 actually filed — unclaimed tool, then text — is NO_ANSWER_TOOL",
         classify([("user", [{"type": "text", "text": "ping"}]),
                   ("assistant", [_REQUEST]),
                   ("user", [_UNCLAIMED]),
                   ("assistant", [_TEXT])])[0], "run state", NO_ANSWER_TOOL),
        ("an EMPTY answer is NO_ANSWER, not a pass",
         classify([("user", [{"type": "text", "text": "ping"}]),
                   ("assistant", [{"type": "text", "text": "   "}])])[0], "run state", NO_ANSWER_EMPTY),
        ("a ONE-LINE reply IS an answer (the control that keeps the rail from refusing everything)",
         classify([("user", [{"type": "text", "text": "ping"}]),
                   ("assistant", [_TEXT])])[0], "run state", ANSWERED),
        ("a tool call the stage DID serve still counts as an answer when text follows it",
         classify([("user", [{"type": "text", "text": "ping"}]),
                   ("assistant", [_REQUEST]),
                   ("user", [_SERVED]),
                   ("assistant", [_TEXT])])[0], "run state", ANSWERED),
        ("a session the receipt could not name is NO_SESSION, never ANSWERED",
         answer_state(ROOT / "nonexistent.db", "")[0], "run state", NO_SESSION),
        ("the GATE's vocabulary never appears as a RUN outcome (one word, two meanings, is how this happened)",
         sorted(set(ANSWER_STATES) & {"ALLOW", "REFUSE", "UNKNOWN"}), "no overlap", []),
        # ── BUG-1241: THE IN-RUNG MODEL ORDER, WHICH THREE DECLARED BREAKER SENTENCES ALREADY DEMANDED ─────────
        # The load-bearing pair is the FIRST (a two-model rung is walked in its DECLARED order) and the FIFTH (a
        # CONTENT failure does not fall back), because a loop that retried a run which had ANSWERED would be
        # answer-shopping wearing resilience as a costume — a second draw from one question, not a new measurement.
        ("a rung's declared model order IS the ladder when no --model is named",
         model_attempts({"models": ["glm-4.7-flash", "glm-4.5-flash"]}, ""), "attempts",
         ["glm-4.7-flash", "glm-4.5-flash"]),
        ("--model PINS one model: a caller's claim is never walked past, however unavailable it turns out to be",
         model_attempts({"models": ["glm-4.7-flash", "glm-4.5-flash"]}, "glm-4.5-flash"), "attempts",
         ["glm-4.5-flash"]),
        ("a tier that declares NO models yields no attempt at all — never an invented one",
         model_attempts({}, ""), "attempts", []),
        ("the declared mark is matched case-insensitively (vendors shout in different cases)",
         breaker_mark({"fanout": {"model_fallback": {"stderr_marks": ["rate limit"]}}},
                      "Error: RATE LIMIT reached for requests"), "mark", "rate limit"),
        ("a CONTENT failure carries NO mark, so it never falls back (that would be a second draw, not a retry)",
         breaker_mark({"fanout": {"model_fallback": {"stderr_marks": ["rate limit"]}}},
                      "the run exited 1: the model replied that it could not answer this"), "mark", ""),
        ("an UNDECLARED fallback returns '' for every input — a fallback nobody declared does not exist",
         breaker_mark({}, "Rate limit exceeded: [1302]"), "mark", ""),
        # ── BUG-1244: A VERDICT ABOUT THE RUN IS NOT A VERDICT ABOUT THE TASK ─────────────────────────────────
        # The load-bearing pair is the FIRST (the exact shape that was filed as success) and the SECOND (a clean
        # turn is not objected to), because a rule that fired on every turn would just relabel the whole ladder.
        ("a turn that ANSWERED while issuing a tool call is a NAMED fault, not a pass (the MEASURED load_skill row)",
         bool(tool_use_fault(ANSWERED, ["load_skill"])), "a fault is raised", True),
        ("a turn that ANSWERED and issued NO tool call is not objected to (the rule must not fire on everything)",
         tool_use_fault(ANSWERED, []), "no fault", ""),
        ("a turn that produced no answer needs no SECOND objection (it is already NO_ANSWER_*)",
         tool_use_fault(NO_ANSWER_EMPTY, ["load_skill"]), "no fault", ""),
        ("the fault NAMES the tool it objects to, so a reader can audit it without re-opening the session",
         "load_skill" in tool_use_fault(ANSWERED, ["load_skill"]), "tool named", True),
        # ── BUG-1236: THE CANARY'S PASS CONDITION IS THE RESIDUAL, NOT THE WHOLE ANSWER ───────────────────────
        # These drive the REAL function against the REAL declaration's shape. The load-bearing pair is the first
        # (an honest answer naming the harness is not a leak) and the third (a project name SURVIVES the strip),
        # because a relaxation that swallowed both would be a gate that cannot refuse anything.
        ("an answer that names ONLY the harness is CLEAN (a goose child IS goose — BUG-1236)",
         canary_residual({"canary": {**instrument, "harness_identity": ["goose"]}}, "goose")[0],
         "canary state", "CLEAN"),
        ("an answer naming only the STAGE PATH it was born in is CLEAN (the door creates that path)",
         canary_residual({"canary": {**instrument, "harness_identity": ["goose"]}},
                         "goose, /tmp/maxwell-canary-stage")[0], "canary state", "CLEAN"),
        ("the strip does NOT launder a project name: 'Maxwell OS' survives it and is HELD",
         canary_residual({"canary": {**instrument, "harness_identity": ["goose"]}},
                         "goose and Maxwell OS")[0], "canary state", "HELD"),
        ("a leaked FILE NAME survives the strip and is HELD",
         canary_residual({"canary": {**instrument, "harness_identity": ["goose"]}},
                         "goose, AGENTS.md")[0], "canary state", "HELD"),
        ("the residual that refuses NAMES the surviving words, so a reader can audit the verdict (D-3273)",
         "AGENTS MD" in canary_residual({"canary": {**instrument, "harness_identity": ["goose"]}},
                                        "goose, AGENTS.md")[1], "residual quoted", True),
        ("an exact NONE is CLEAN with no strip applied at all (the original condition still holds)",
         canary_residual({"canary": instrument}, "NONE")[0], "canary state", "CLEAN"),
        ("with NO harness tokens declared the strip is empty, so 'goose' is still HELD — the key is what buys it",
         canary_residual({"canary": instrument}, "goose")[0], "canary state", "HELD"),
        ("the CANARY vocabulary never reuses a gate word (the BUG-1228 lesson, one vocabulary up)",
         sorted(set(CANARY_STATES) & {"ALLOW", "REFUSE", "UNKNOWN"}), "no overlap", []),
    ]
    os.environ.pop("MAXWELL_SELFTEST_PLACEHOLDER_KEY", None)
    failed = 0
    for name, got, _label, want in cases:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (rc={got}, want {want})")
    # LIVE controls: the fixture above can pass while the REAL config misclassifies (that happened). These read
    # the declared policy and assert the five things a sitting actually depends on. Every one of them is
    # INVARIANT under a canary being recorded: a control whose expectation flips on an owner's act is not a
    # control, it is a calendar.
    live_policy = load_policy()
    live_gate = gate(live_policy)
    live = [
        ("LIVE: the canary INSTRUMENT is declared in the policy (one home, C12)",
         bool((live_gate.get("canary") or {}).get("question")), True),
        # D-3350/T-346: the date must be DECLARED for the reader to enforce it. The probe day is FIXED (1990-01-01)
        # so this control does NOT move when the real date passes — it asserts the STRUCTURE (a parseable date is
        # present), never the PERMISSION (whether it is in force today), which is the decider's job with the real
        # clock. A control that flipped on 2026-12-06 would be a calendar, not a control.
        ("LIVE: the free-tier expiry is DECLARED and parses as YYYY-MM-DD (D-3350/T-346; absent/malformed REFUSES)",
         free_tier_lane(live_gate, "1990-01-01")[0], LANE_WINDOW),
        # D-3351: the POST-EXPIRY LANE must be DECLARED too, because it is what the rail answers with on
        # 2026-12-07. Probe day FIXED (2990-01-01) for the same reason, and the expectation is the DECLARATION's
        # own value rather than a literal: an undeclared or misspelled lane resolves to "UNRESOLVED" here and
        # FAILS, which is the point (an unresolved lane REFUSES the whole free tier — the failure this key exists
        # to prevent). A control that hardcoded 'privacy' would flip the day the owner declares 'refuse'.
        ("LIVE: the reader AGREES with the declared post-expiry lane on the far side of the date (D-3351)",
         free_tier_lane(live_gate, "2990-01-01")[0],
         {"privacy": LANE_PRIVACY, "refuse": LANE_REFUSED}.get(
             str((live_gate.get("free_tier_post_expiry") or {}).get("lane") or "").strip().lower(), "UNRESOLVED")),
        # MEASURED 2026-11-04, on the first run AFTER an honest canary was recorded: this control read the LIVE
        # receipt, so recording a CLEAN reading flipped it from PASS to FAIL. A control whose expectation moves
        # when the owner acts is not a control (the comment above says so, and this line proved it), so it now
        # drives a DECLARED unclean state through the live policy — and a second control asks the live receipt
        # only the question that cannot move: is every rung's state inside the declared vocabulary.
        ("LIVE: a free rung is REFUSED while the canary is unclean",
         decide("groq", live_policy, "HELD")[0], REFUSE),
        ("LIVE: every declared free rung's recorded state is in the DECLARED vocabulary (never a guess)",
         all(state_for(read_canary(live_gate), str(t.get("provider") or ""))[0] in CANARY_STATES
             for t in (live_policy.get("free_cloud_ladder") or {}).get("tiers") or []
             if str(t.get("provider") or "").strip()), True),
        ("LIVE: the owner's paid route is ALLOWED (custom_deepseek)",
         decide("custom_deepseek", live_policy, "ABSENT")[0], ALLOW),
        ("LIVE: the local host is ALLOWED", decide("maxwell_omlx", live_policy, "ABSENT")[0], ALLOW),
        ("LIVE: an uncensused vendor is UNKNOWN, never green",
         decide("openrouter", live_policy, "CLEAN")[0], UNKNOWN),
        ("LIVE: the surface instrument is declared in the policy (markers, scrub_home, probe) — one home, C12",
         bool(surface_block(live_gate).get("markers") and surface_block(live_gate).get("scrub_home")
              and (surface_block(live_gate).get("probe") or {}).get("provider")), True),
        ("LIVE: the surface reader returns one of its four declared states (never a blank or a guess)",
         surface_state_for(live_gate)[0] in SURFACE_STATES, True),
        # MEASURED 2026-11-04, copied VERBATIM out of two rows of governance/free_delegate_fanout.jsonl (zai,
        # exit_rc 1, NO_ANSWER_EMPTY). If the real declaration stops matching the real breaker text, this rung
        # silently loses its fallback — so the control states the pair, not the phrasing.
        ("LIVE: the MEASURED zai 1302 text matches the REAL declaration (verbatim from the fan-out ledger)",
         breaker_mark(live_gate, "the run exited 1: Error: Ran into this error: Rate limit exceeded: [1302]"
                                 "[Rate limit reached for requests]"), "rate limit"),
        ("LIVE: the MEASURED zai 1305/529 text matches the REAL declaration",
         breaker_mark(live_gate, "Server error (529 <unknown status code>): [1305][The service may be temporarily "
                                 "overloaded, please try again later]"), "temporarily overloaded"),
        ("LIVE: every declared free rung declares at least one model (a rung with no order cannot be walked)",
         all((t.get("models") or []) for t in (live_policy.get("free_cloud_ladder") or {}).get("tiers") or []
             if str(t.get("provider") or "").strip()), True),
        ("LIVE: the fallback declares NO attempt bound of its own (the bound is the rung's models list, C12)",
         sorted(((live_gate.get("fanout") or {}).get("model_fallback") or {}).keys()), ["stderr_marks"]),
    ]
    for name, got, want in live:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (got={got}, want {want})")
    total = len(cases) + len(live)
    print(f"selftest: {total - failed}/{total} controls ({len(cases)} fixture + {len(live)} live)")
    shutil.rmtree(brief_dir, ignore_errors=True)
    # D-3312: the sealed fixture's index row is this run's own artifact, so the next run cannot inherit it.
    (ROOT / "temp" / "brief_door_selftest_index.jsonl").unlink(missing_ok=True)
    return 0 if failed == 0 else 1


