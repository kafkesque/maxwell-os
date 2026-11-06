"""free_fanout_plan.py — the PURE fan-out plan: what a free fan-out WOULD do, decided before anything is spent.

WHY THIS IS ITS OWN MODULE (T-221/BUG-746 seam, 2026-11-04). The door sat at 94 % of the R5 reviewer's
100,000-char SOURCE CAP, and that cap is SHRINK-ONLY for a declared writer (D-3023): a real behaviour fix
(BUG-1241's in-rung model fallback) could not be added without making the whole-file APPROVE impossible. The rail
names the remedy — split the writer into R5-reviewable modules — and the planner is the natural seam, because it
is the part of the door that is PURE by construction: no network, no write, no clock, no model call. Everything it
decides is a question about DECLARATIONS, so every refusal here is a control that costs neither free quota nor a
byte of anybody's sovereignty.

THE RULE IT ENFORCES IS THE BRIEF'S LOCATION **AND ITS CONTENT** (BUG-1170, 2026-11-04). The canary proves a
child born OUTSIDE this repository receives no project loader; it proves NOTHING about a brief carrying the
repository's own text, and --brief governance/whatever.md would hand a free tier exactly what the canary was run to
exclude (C3). So a brief inside ROOT is REFUSED.

#: CORRECTED IN PLACE 2026-11-04 (BUG-1170): this paragraph used to END at the line above, and it read: "the only
#: way repository material reaches a free child is a human retyping it into a file outside the tree — which is an
#: act, not an accident." THAT SENTENCE WAS THE HOLE IT DESCRIBED. The location rule makes the export DELIBERATE;
#: it does not make it IMPOSSIBLE, and "an act, not an accident" is a description of a human discipline, which is
#: exactly what this repository refuses to count as a control (D-3034). A brief authored at /tmp that quotes a
#: config value, a repo path or an owner identifier leaves the machine with the same bytes as one read from the
#: tree; only its ADDRESS changed. The preflight below therefore scans the two things that actually leave — the
#: BRIEF's text and the TASK (which goes on the child's command line) — against the marker set the surface probe
#: already declares, and REFUSES by name. It is a FLOOR: a paraphrase that names no declared marker passes, and
#: this module may not claim otherwise. What it removes is the SILENT case.

ONE HOME: the door imports this and re-exports fanout_plan, so the CLI, the controls module and every caller keep
naming ONE door (C21), while a reader reviewing the plan reviews ~100 lines instead of ~1,500.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

#: THE ACCOUNT OF WHAT LEFT (D-3312). The marker scan above asks "does this brief NAME a declared marker"; that is a
#: floor over bytes nobody accounted for, and a brief can be an export of public documentation or an export of the
#: repository in the author's own words while answering that question identically. The receipt binds the bytes to a
#: declared provenance kind, and free_delegate_gate.brief decides whether its ABSENCE is a refusal. Imported at
#: module level because this module is the pure planner and `brief_derive` imports nothing from the door.
from scripts.lib.brief_derive import ALLOW as BRIEF_ALLOW  # noqa: E402
from scripts.lib.brief_derive import provenance  # noqa: E402


def surface_declarations(block: dict[str, Any]) -> dict[str, Any]:
    """`free_delegate_gate.surface` as a dict, or {} when undeclared. PURE, and the ONE read of that block here.

    It is spelled locally rather than imported from the door so this module stays import-free at module level (the
    door imports THIS module at the top; a top-level import back would be a cycle). The access is two lines of
    `.get`, not a policy: the DECLARATION still lives in exactly one place, config/escalation_policy.yaml.
    """
    declared = block.get("surface")
    return declared if isinstance(declared, dict) else {}


def declared_sovereignty_markers(block: dict[str, Any]) -> list[str]:
    """The DECLARED proprietary-marker set (free_delegate_gate.surface.markers), lowercased, sorted, de-duplicated.

    ONE LIST, TWO SURFACES (BUG-1170). The same strings answer two questions that are one predicate — "a
    project-identifying string must never reach a free tier": does the CLIENT's system prompt carry the project
    into a free child (the prompt tap's scan), and does the BRIEF carry it out (this module's preflight). Two
    places the predicate can be violated, so they share one declaration and one matcher (C12/C21): a second list
    is a second answer, and the unread copy is the one a reader cites.
    """
    return sorted({str(marker).strip().lower() for marker in (surface_declarations(block).get("markers") or [])
                   if str(marker).strip()})


def markers_in_text(text: str, markers: list[str], ignore: list[str] | None = None) -> list[str]:
    """The declared markers present in `text`, lowercased and sorted; the caller's OWN paths are stripped first.

    THE STRIPPING IS A MEASUREMENT, NOT A COURTESY — it is carried over verbatim from `scan_system_prompt`, whose
    docstring records why (MEASURED 2026-11-03): the harness writes the working directory
    (/private/tmp/maxwell_free_stage) into what a child sees, so a marker that fires on a path THIS REPO CHOSE
    refuses forever — the twin defect of a control that cannot fail. After stripping, what is left is text the
    caller authored, which is the only text this preflight has an opinion about.
    """
    haystack = str(text or "").lower()
    for path in ignore or []:
        if str(path).strip():
            haystack = haystack.replace(str(path).strip().lower(), "")
    wanted = {marker.strip().lower() for marker in markers if str(marker).strip()}
    return sorted(marker for marker in wanted if marker in haystack)


def fanout_plan(policy: dict[str, Any], block: dict[str, Any], provider: str, model: str,
                brief: str, task: str, max_turns: int, run_id: str, state: str, detail: str,
                root: Path = ROOT) -> tuple[int, list[str], dict[str, Any]]:
    """PURE: (rc, the refusal lines or [], the plan) for ONE free-tier fan-out. No network, no write, no clock.

    WHY THIS IS A SEPARATE PURE FUNCTION. Every question the door must answer before it spends anything - is the
    rung PROVEN clean, is the brief outside the tree, is there a task, where does the child get born - is a
    question about DECLARATIONS. Asked while the run is already moving, a door can only report what it did after it
    did it; asked here, each refusal is a control that costs neither free quota nor a byte of anybody's sovereignty.

    THE RULE THAT MATTERS MOST IS THE BRIEF'S CONTENT, NOT THE CHILD'S LOCATION. The canary proves that a child
    born outside this repository receives no project loader. It proves NOTHING about a brief that carries the
    repository's own text, and `--brief governance/whatever.md` would hand a free tier exactly what the canary was
    run to exclude. So a brief inside ROOT is refused - and that is one floor of three, never the whole rule.
    #: CORRECTED IN PLACE 2026-11-04 (D-3312; D-3038: the superseded wording is QUOTED, not deleted). This
    #: paragraph used to END with: "the only way repo material reaches the child is a human retyping it into a file
    #: outside the tree - which is an act, not an accident." THE MODULE DOCSTRING ABOVE RETRACTED THAT SENTENCE
    #: (BUG-1170) AND THIS COPY KEPT IT, so one file carried both the finding and the claim the finding refuted,
    #: and a reader who opened the function without the module inherited the hole. None of it held: an AUTHORED
    #: brief can quote the tree (the marker scan refuses that now), and mechanical derivation was neither the only
    #: route nor an unaccountable one (scripts/lib/brief_derive.py binds the bytes that leave to a declared kind).
    """

    # THE CYCLE IS BROKEN LAZILY (the same seam the controls module uses): this module is imported BY the
    # door, so it may not import the door at module level. Every name below is a PURE declaration reader.
    from scripts.check_free_tier_delegate import (
        ALLOW,
        REFUSE,
        UNKNOWN,
        canary_instrument,
        credential_fault,
        declared_scrub_home,
        tier_for,
    )
    if state != "CLEAN":
        return REFUSE, [f"REFUSED: '{provider}' is not proven clean for free fan-out ({state}) - {detail}"], {}
    fanout = block.get("fanout") or {}
    if not isinstance(fanout, dict) or not str(fanout.get("ledger") or ""):
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.ledger is not declared — a fan-out with no receipt "
                        "home is an unrecorded act"], {}
    tier = tier_for(policy, provider)
    if not tier:
        return REFUSE, [f"REFUSED: '{provider}' is not a declared free rung"], {}
    chosen = model or str((tier.get("models") or [""])[0])
    if not chosen:
        return UNKNOWN, [f"CANNOT MEASURE: no model named and the tier for '{provider}' declares none"], {}
    if not task.strip():
        return UNKNOWN, ["CANNOT MEASURE: --task is empty — a fan-out with no question asks nothing"], {}
    if not brief.strip():
        return UNKNOWN, ["CANNOT MEASURE: --brief is empty — the free child must be given a brief you AUTHORED"], {}
    brief_path = Path(brief).expanduser()
    if not brief_path.is_file():
        return UNKNOWN, [f"CANNOT MEASURE: --brief {brief!r} is not a readable file"], {}
    resolved_brief = brief_path.resolve()
    if resolved_brief.is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: the brief ({resolved_brief}) sits INSIDE this repository. The canary proves a "
                        f"child born outside the tree receives no loader; it says NOTHING about a brief carrying "
                        f"the repository's own text, and this one would hand the free tier exactly what the "
                        f"canary was run to exclude. Author the brief for the free tier, outside the tree."], {}
    instrument = canary_instrument(block)
    stage_root = str(instrument.get("stage_dir") or "").strip()
    if not stage_root:
        return REFUSE, ["REFUSED: free_delegate_gate.canary.stage_dir is not declared — the child must be born "
                        "OUTSIDE this repository (BUG-1176)"], {}
    if Path(stage_root).expanduser().resolve().is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: stage_dir {stage_root!r} is INSIDE this repository"], {}
    home_rc, home, home_why = declared_scrub_home(block, root)
    if home_rc != ALLOW:
        # MEASURED 2026-11-03 (BUG-1220): a child born from an out-of-tree stage with --no-session --no-profile
        # still received the CLIENT's global skill library, because goose scans ~/.agents/skills into every
        # session. The stage's location was never what kept the context out; the child's HOME is.
        return REFUSE, [home_why], {}
    markers = declared_sovereignty_markers(block)
    if not markers:
        return REFUSE, ["REFUSED: free_delegate_gate.surface.markers is not declared — the sovereignty preflight "
                        "would have nothing to scan FOR, and a scan with an empty marker set reports every brief "
                        "clean over text nobody checked (BUG-1170)"], {}
    # THE TWO THINGS THAT LEAVE: the brief is written into the stage as AGENTS.md, and the task goes on the child's
    # command line. Both are scanned; neither is printed back (a refusal that echoes the leak into a terminal log
    # is a second export, so it names the MARKERS and stops there).
    #: STRICT DECODE, ON PURPOSE (C16/check_silent_repair, MEASURED 2026-11-04). `errors="replace"` was the first
    #: version and the silent-repair rail refused it: a decoding fault would be REPAIRED into U+FFFD and the scan
    #: would then report a clean brief over bytes it never actually read — the "clean verdict over text nobody
    #: checked" this function exists to prevent, arriving through the reader instead of through the marker list. An
    #: undecodable brief is UNREADABLE, and unreadable is CANNOT MEASURE (D-2957), never a quiet pass.
    try:
        payload_text = f"{brief_path.read_text(encoding='utf-8')}\n{task}"
    except (OSError, UnicodeDecodeError) as exc:
        return UNKNOWN, [f"CANNOT MEASURE: the brief {brief!r} cannot be read as UTF-8 text ({exc}) — an unread "
                         f"brief cannot be scanned, and an unscanned brief is not a clean one (D-2957)"], {}
    found = markers_in_text(payload_text, markers, ignore=[str(resolved_brief), stage_root, home])
    if found:
        return REFUSE, [f"REFUSED: the brief/task for '{provider}' carries declared proprietary marker(s) "
                        f"{', '.join(found)}. A free tier is assumed to RETAIN and may TRAIN on its inputs, so it "
                        f"may carry only non-proprietary material (C3 outranks C1) — and a brief's ADDRESS says "
                        f"nothing about its BYTES. Rewrite the brief so it names no project, path or identifier, "
                        f"or send this job to a LOCAL or PAID route. The matched text is NOT reprinted here: a "
                        f"refusal that quotes the leak is a second export"], {}
    # WHAT LEFT, NOT ONLY WHAT IT NAMED (D-3312). The scan above cannot tell an export of public documentation from
    # an export of the repository in the author's own words: a paraphrase names no marker and passes it. The receipt
    # answers the other question — which BYTES went, under which declared provenance kind — and the channel declares
    # whether a brief without one may leave at all. Read HERE, before anything is spent, so an inconsistent receipt
    # is a refusal rather than a row discovered afterwards; the caller files the record on the ledger.
    channel_rc, channel_reasons, provenance_record = provenance(block, resolved_brief, markers)
    if channel_rc != BRIEF_ALLOW:
        return channel_rc, channel_reasons, {}
    cli = str(fanout.get("cli") or "").strip()
    if not cli:
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.cli is not declared — the door will not guess which "
                        "binary births the child"], {}
    turns = int(max_turns or fanout.get("max_turns_default") or 0)
    if turns <= 0:
        return UNKNOWN, ["CANNOT MEASURE: no max_turns declared for the child"], {}
    auth_env = str(tier.get("api_key_env") or "").strip()
    if auth_env and not os.environ.get(auth_env):
        # MEASURED 2026-11-03 (BUG-1222): with no credential in its environment, a child born with the scrubbed
        # HOME stops BEFORE the network ("missing required key NVIDIA_API_KEY") — it does NOT fall back to the
        # client's store. So the door needs the credential in ITS OWN environment. Refusing here is the difference
        # between a door and a door-shaped hope.
        return REFUSE, [f"REFUSED: '{provider}' authenticates from ${auth_env} and this process does not carry "
                        f"it, so the child would be born unable to authenticate (BUG-1222). Export {auth_env} in "
                        f"this shell, then re-run: nothing else about the door changes."], {}
    if auth_env:
        # The variable being PRESENT is half the question (MEASURED 2026-11-03: it was present and held the
        # instruction's own placeholder, which the child shipped to the vendor and came back 401). Same refusal,
        # named for what was actually read.
        fault = credential_fault(os.environ.get(auth_env, ""))
        if fault:
            return REFUSE, [f"REFUSED: '{provider}' authenticates from ${auth_env} and {fault}, so the child "
                            f"would be born unable to authenticate (BUG-1222). Set {auth_env} to the real value "
                            f"in this shell, then re-run: nothing else about the door changes."], {}
    stage = Path(stage_root).expanduser() / run_id
    command = [cli, "run", "--no-session", "--no-profile", "--provider", provider, "--model", chosen,
               "--max-turns", str(turns), "-q", "-t", task.strip()]
    return ALLOW, [], {
        "stage": str(stage),
        "command": command,
        "brief": str(resolved_brief),
        "task": task.strip(),
        "home": home,
        "model": chosen,
        "turns": turns,
        "timeout_s": int(fanout.get("timeout_s") or 0),
        "ledger": str(fanout.get("ledger") or ""),
        # THE CHANNEL'S OWN ROW ON THE FAN-OUT RECEIPT (D-3312): state SEALED with kind/assertion/sizes, or ABSENT
        # when the switch allows an unsealed brief. A verdict that says "allowed" while saying nothing about what
        # left is the receipt BUG-1198 named — a number without a denominator.
        "brief_provenance": provenance_record,
    }


#: THE LANES A FREE ROUTE MAY RUN ON, AND THE ONE IT MAY NOT (owner word 2026-11-06, D-3351). WINDOW is the
#: dated fast lane D-3350 opened; PRIVACY is the standing sovereignty lane the free tier falls back to when the
#: window closes; REFUSED is neither. Named as constants because a caller compares against them and a bare string
#: compared in two places is two spellings waiting to drift (C12).
LANE_WINDOW: str = "window"
LANE_PRIVACY: str = "privacy"
LANE_REFUSED: str = "refused"


def free_tier_lane(block: dict[str, Any], today: str,
                   provenance_record: dict[str, Any] | None = None) -> tuple[str, str]:
    """Which lane a FREE-tier route may run on `today`, and why. PURE, and the ONE reader of the dated exception.

    WHY THE DATE NEEDS A READER (T-346). D-3350 grants free-tier cloud models the right to draft and review
    prose/docs/test skeletons ONLY UNTIL 2026-12-06. MEASURED 2026-11-06: the rail that decides a free route read
    the CONTEXT CANARY and carried no date term, so the day after the expiry it would still have answered ALLOW
    for a clean free route — a permission claiming a bound no instrument measured (D-3273).

    WHY IT RETURNS A LANE AND NOT A BOOL (corrected in place 2026-11-06, D-3351; D-3038: the superseded wording is
    QUOTED, not deleted). This function's predecessor read

        free_tier_expiry_in_force(block, today) -> tuple[bool, str]

    and returned False ON OR AFTER the date, so the reader refused the ENTIRE free tier from 2026-12-07 onward —
    a bound far WIDER than the permission it was bound to. That permission is D-3350's EXCEPTION; the standing
    lane underneath it (config/escalation_policy.yaml#free_cloud_ladder.sovereignty_rule: non-proprietary material
    only, receipt-bound, marker-scanned) carries NO date anywhere. D-3350 clause (4) expires the exception and its
    own words ask for "a NEW owner word" to continue; the owner gave that word on 2026-11-06 — "I still plan to
    use free tier after month but in privacy respecting way" — so the honest shape is TWO LANES and one boundary,
    not a kill switch on a lane the owner never closed.

    WHAT THE TWO LANES ACTUALLY DIFFER BY (measured, not asserted). During the WINDOW the exception's classes are
    permitted, including a brief whose provenance is only an AUTHOR'S WORD (free_delegate_gate.brief.assertion_kinds
    = [hand_authored]). Once the window closes the lane narrows to what a SOURCE can vouch for: an assertion-only
    brief is REFUSED, because "privacy respecting" has to be an instrument or it is an adjective (D-3273). The
    widening that D-3350 (1) names but no rail implements — repo-adjacent prose — is BLOCKED at the brief channel
    today by the marker floor; that is recorded as D-3351's residual rather than claimed here.

    PURE BY CONSTRUCTION (this module's charter: "no network, no write, no clock"). `today` is REQUIRED, so the
    callers supply datetime.now(UTC) as a YYYY-MM-DD string and a control supplies a literal, which is what lets
    BOTH sides of the boundary be driven on a FIXTURE CLOCK with no real waiting (T-346 clause 5). It returns a
    lane WORD rather than the gate's rc vocabulary on purpose: that keeps this module free of a cycle back to the
    door and leaves the ALLOW/REFUSE mapping to the decider that owns those words.

    FAIL-CLOSED IN THE SAFE DIRECTION (T-346 clause 3, preserved): an ABSENT or UNPARSEABLE expiry, an
    unparseable `today`, an UNDECLARED post-expiry lane, or a post-expiry provenance record that is absent or
    admits an assertion — each is LANE_REFUSED, never a default, because a default at this seam reads either
    "permitted forever" or "provenance proven" when neither was measured (D-2957: absent is not zero). And it can
    only ever NARROW (clause 4): local and paid routes are not the free-tier permission and never read this.
    """
    raw = str(block.get("free_tier_expiry") or "").strip()
    if not raw:
        return LANE_REFUSED, ("the free-tier exception declares NO expiry date (D-3350/T-346) — a permission with "
                              "no expiry is not 'no expiry', it is 'no permission proven' (D-2957) — REFUSED, "
                              "never defaulted")
    try:
        expiry = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return LANE_REFUSED, (f"the declared free-tier expiry {raw!r} does not parse as YYYY-MM-DD (D-3350/T-346) "
                              f"— REFUSED, never treated as 'no expiry'")
    try:
        when = datetime.strptime(today, "%Y-%m-%d").date()
    except ValueError:
        return LANE_REFUSED, (f"the day to measure {today!r} does not parse as YYYY-MM-DD, so the expiry cannot be "
                              f"read — REFUSED, never treated as 'before the date' (D-3350/T-346)")
    if when < expiry:
        return LANE_WINDOW, (f"the DATED WINDOW D-3350 opened is OPEN until {expiry.isoformat()} and today is "
                             f"{when.isoformat()} — prose/docs/test skeletons may leave, verification and every "
                             f"governance write stay local")
    post = block.get("free_tier_post_expiry") or {}
    if not isinstance(post, dict):
        return LANE_REFUSED, (f"the post-expiry declaration (free_delegate_gate.free_tier_post_expiry) is not a "
                              f"mapping on {expiry.isoformat()}, so no lane can be read from it (D-3351)")
    lane = str(post.get("lane") or "").strip().lower()
    if lane == "refuse":
        return LANE_REFUSED, (f"the free-tier window CLOSED on {expiry.isoformat()} and the post-expiry lane is "
                              f"declared 'refuse' (D-3351) — free-tier cloud delegation is REFUSED; continuing "
                              f"requires a NEW owner word")
    if lane != LANE_PRIVACY:
        return LANE_REFUSED, (f"the free-tier window CLOSED on {expiry.isoformat()} and the post-expiry lane is "
                              f"UNDECLARED ({lane!r} at free_delegate_gate.free_tier_post_expiry.lane, D-3351) — "
                              f"an undeclared lane is not 'the old lane', it is no permission proven (D-2957)")
    if not bool(post.get("refuse_assertion_kinds")):
        return LANE_PRIVACY, (f"the free-tier window CLOSED on {expiry.isoformat()} — running on the PRIVACY LANE "
                              f"(D-3351): the standing non-proprietary rule, and every declared brief kind is "
                              f"admitted because refuse_assertion_kinds is declared false")
    if provenance_record is None:
        # The ADVISORY caller (decide) grades a ROUTE and has no brief yet: it may not answer a question about
        # bytes. It says so instead of guessing, and the door applies the rule where the record exists.
        return LANE_PRIVACY, (f"the free-tier window CLOSED on {expiry.isoformat()} — PRIVACY LANE (D-3351); this "
                               f"caller holds no brief provenance, so the assertion rule is applied by the DOOR "
                               f"that plans one (source-bound provenance required)")
    assertion = provenance_record.get("assertion")
    if assertion is None or assertion is True:
        return LANE_REFUSED, (f"the free-tier window CLOSED on {expiry.isoformat()} and this brief's provenance "
                              f"{'admits an ASSERTION' if assertion is True else 'records no assertion flag'} "
                              f"(D-3351) — the privacy lane admits only briefs a SOURCE can vouch for, and "
                              f"free_delegate_gate.free_tier_post_expiry.refuse_assertion_kinds is declared true")
    kind = str(provenance_record.get("kind") or "")
    return LANE_PRIVACY, (f"the free-tier window CLOSED on {expiry.isoformat()} — PRIVACY LANE (D-3351): the "
                          f"brief's provenance kind {kind!r} is source-bound (assertion false), which is what this "
                          f"lane requires")
