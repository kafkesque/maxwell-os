#!/usr/bin/env python3
"""Re-derive the fields that DESCRIBE config/decisions.yaml - in the census, never in the registry.

BUG-402 (owner-approved 2026-09-23) established that total_decisions, the summary block, the content stamp
(decisions_sha256_16) and written_by are REDUNDANT DERIVED DATA: they MUST equal values computed from the
decisions list, which is the single source of truth. D-2655 (2026-09-26) then moved them OUT of
config/decisions.yaml, because that file declares mutability: append_only and its handoff receipt is a PREFIX
rule: the receipted bytes must remain a prefix of the bytes on disk. Every field above changes on every mint,
so NO position inside an append-only file is compatible with that rule - the mint's mid-file insert was the
SYMPTOM (BUG-539), not the disease.

WHERE THEY LIVE NOW. config/decisions_summary.json (the census), declared in config/artifact_ownership.yaml and
registered in config/derivations.yaml. It is a PURE FUNCTION of the registry bytes: it carries no generation
timestamp, so re-running this script on an unchanged registry is a byte-identical no-op (a volatile field in a
compared document makes every comparison a false witness). config/decisions.yaml is now RECORDS ONLY and its
records list extends to end-of-file, so:

    --mint <file|-> [--apply]       APPENDS validated record(s). The append is CHECKED (the new text must have
                                    the old text as a prefix), which is exactly what the append-only receipt
                                    demands; the census is rewritten in the same invocation. D-2660: the record's
                                    OWN FIELDS are joined to reality FIRST - the id is the next free one, its bugs
                                    exist in governance/bug_status.json, its payload NAMES its own bugs, every cited
                                    file EXISTS, and a whole-payload clone of a record on disk is REFUSED.
    --selftest                      run the MINT gate's known-answer controls (BUG-492); a control that has never
                                    been seen to fire is a comment. Wired into just health.
    --strip-derived-head --because <D-id> [--apply]
                                    the ONE-SHOT migration that removed the derived head and the summary block
                                    by BYTE SPLICE, so the record bytes were never re-rendered. D-2972: an
                                    in-place route moves bytes INSIDE a receipted region, so it REFUSES without
                                    the decision that orders the edit and prints the act that discharges it.

BUG-402 design note: a timestamp alone is a DECLARATION, not a control - a human can edit it and no tool can
verify it. The stamp is therefore CONTENT-derived: decisions_sha256_16 is the sha256 (16 hex chars) of the
canonical JSON of the decisions list, so it proves WHAT was written, not just WHEN. A WHEN belongs in an
append-only journal (the handoff receipts, the write journal), which cannot lie about the past because it is
never rewritten. --check fails on a missing or mismatched stamp, which is what lets just health catch drift
loudly instead of silently (D-355).

Modes:
    (default)   re-derive the census and repair ONLY it; a registry that is not records-only is a NAMED refusal
    --check     exit 1 if the registry shape or the census has drifted (no write) - wired into just health
    --mint      see above
    --strip-derived-head    see above (one-shot; already applied 2026-09-26)

IMPORTANT - this is NOT tools/sync_decisions.py. That tool treats DECISION-LOG.md as the source
of truth, which is INVERTED: DECISION-LOG.md has ~154 heading blocks vs 736 decision records here,
so running it would corrupt hand-curated records via its "No heading in DECISION-LOG.md" fallback
and heuristic state/category detection. It is now a hard-fail stub (BUG-402).

WHY THIS FILE IS STILL THE ONLY WRITER (T-221, BUG-1185). This entry point was 148,972 bytes against the
deep-tier R5 source cap of 100,000, so `scripts/check_r5_verdicts.py --staged` refused every commit that
touched the register's ONLY writer - a file that must be edited and could not legally be committed. The ROUTES
and the CONTROLS now live in `scripts/lib/decisions/`, one module per declared route, each far under the cap
and therefore each reviewable. What did NOT move is the part that matters: `WRITER` is DERIVED from this
file's own path, and every `write_document` call site is still HERE. A module may read the world and return a
plan or a problem list; it may not write. That is why the split created no second writer identity - and it is
proved by a control in --selftest, not by this paragraph.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib import (  # noqa: E402 - D-2971/D-2972 + D-2648: the decision ids and the bytes-verify, both after the bootstrap
    handoff,  # noqa: E402 - D-2971/D-2972: the decision ids, the act and the obligation text
    yaml_guard,  # noqa: E402 - D-2648: verify the bytes before writing them
)

# ── the split package (T-221): plans and controls live here, the WRITES do not ──
from lib.decisions.constants import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    AMEND_FLAG,
    AMEND_NEW_FLAG,
    AMEND_OLD_FLAG,
    APPLY_FLAG,
    CANONICALISE_FLAG,
    CENSUS_JSON,
    CENSUS_REQUIRED_KEYS,
    DECISIONS_YAML,
    DECLARED_ROUTES_RAIL,
    DROP_FLAG,
    LICENCE_FLAG,
    NARRATIVE_FLAG,
    PINS_FLAG,
    POLICY_YAML,
    PRUNE_ACK_FLAG,
    REGISTRY_DERIVED_KEYS,
    REPAIR_ROUTE_FLAG,
    RERENDER_FLAG,
    SET_STATE_FLAG,
    STRIP_FLAG,
    SUPERSEDOR_FLAG,
)
from lib.decisions.controls import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    amend_controls,
    lineage_controls,
    mint_controls,
    pin_controls,
    prune_controls,
    rename_controls,
    rendering_controls,
    state_controls,
    writer_name_controls,
)
from lib.decisions.graph import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    acknowledgement_problems,
    acknowledgement_prune_plan,
    set_state_plan,
)
from lib.decisions.narrative import (  # noqa: E402 - R-29/D-3321: the narrative leg
    membership_grammar,
    narrative_leg,
)
from lib.decisions.registry import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    _diff,
    bug_licence_names_target,
    census_document,
    census_problems,
    census_text,
    licence_names,
    licence_names_target,
    recompute,
    record_problems,
    registry_shape_problems,
)
from lib.decisions.route_declared import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    entry_point_gated,
    repair_plan,
    vocabulary_flags,
)
from lib.decisions.route_mint import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    amendment_ref_problems,
    mint_validate,
)
from lib.decisions.route_pins import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    _dotted,
    pin_plan,
    pin_readers,
)
from lib.decisions.route_prose import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    amend_admit,
    amend_plan,
    amendment_rule,
    rendering_drift,
    rendering_plan,
    rendering_rule,
)
from lib.decisions.route_spelling import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    canonicalise_plan,  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
)
from lib.decisions.vocabulary import (  # noqa: E402 - D-401/I1: the package is importable only after sys.path names scripts/
    control_slug,
    legacy_spelling_ids,
    legacy_spelling_route,
    spelling_problems,
    vocabulary_problems,
)
from lib.write_guard import (  # noqa: E402 - D-401/I1 (C6) + C12: the declared emitter
    OWNED_ANY,
    append_lines,
    canonical_text,
    write_document,
)

#: The writer name declared in config/artifact_ownership.yaml - DERIVED, never typed twice.
WRITER = Path(__file__).resolve().relative_to(ROOT).as_posix()

# ── PUBLIC SURFACE (T-221). This file is the artifact's PUBLIC FACE: config/artifact_ownership.yaml names it
# as the `writer_of_record`, other rails import from it by this path, and every name that was readable from it
# before the split is still readable from it. These imports are for READERS, not for the shell below, which is
# why they carry F401. Private helpers (a leading underscore) are NOT re-exported: a helper is not a surface.
from lib.decisions.constants import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    AMEND_REFUSED_KEYS,
    BUG_REGISTER,
    CENSUS_COMPARED_KEYS,
    CENSUS_SCHEMA_VERSION,
    ID_LINE_RE,
    MINT_BUGS_KEY,
    MINT_CLONE_PREFIX,
    MINT_PAYLOAD_KEYS,
    MINT_REQUIRED,
    STAMP_KEYS,
    STATES,
    SUPERSEDES_KEY,
    TIMESTAMP_FORMAT,
)
from lib.decisions.graph import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    graph_rules,
    link_only_repair,
    state_target_problems,
    successor_field,
    successor_problems,
    supersession_state,
)
from lib.decisions.registry import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    decisions_digest,
    payload_text,
    top_level_ids,
)
from lib.decisions.route_mint import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    arrival_problems,
    bug_register_ids,
    citation_self_problems,
    in_force_states,
    lineage_problems,
    next_free_decision_id,
)
from lib.decisions.route_pins import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    pin_block,
    pin_lists,
)
from lib.decisions.route_prose import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    amend_block,
    amend_proof,
)
from lib.decisions.route_spelling import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    splice_problems,
    state_cell_problems,
)
from lib.decisions.vocabulary import (  # noqa: F401, E402 - public surface (T-221); importable only after sys.path names scripts/
    canonical_state,
    normalized_id,
    policy_states,
)


def in_place_licence(argv: list[str], flag: str) -> tuple[str, bool]:
    """Read and VALIDATE `FLAG --because <D-id> [--apply]` for an in-place route; return (because, apply).

    WHY A LICENCE AT THE DOOR (D-2972, the class D-2971 left OWED). An in-place edit of an append_only artifact
    moves bytes INSIDE a receipted region, so it leaves a receipt obligation behind - and MEASURED 2026-10-12 that
    obligation was discharged in PROSE ("NEXT (same sitting): re-baseline the receipt"), which is a favour, not a
    rule (C12/D-2655), so nobody paid it and the rail stayed RED for five days (BUG-376). The ordering is
    structural: the edit must be COMMITTED before the receipt can be re-cut over it (a receipt over a dirty
    worktree is UNREVISIONED, BUG-559), so no route can discharge the obligation itself. What a route CAN do is
    refuse to be ANONYMOUS: it will not move a receipted region unless the decision that orders the edit is named,
    and that name is what the printed act command carries. The refusal comes FIRST - before the no-op branches -
    so "there is nothing to do" can never be the door a licence is walked past.
    """
    args = list(argv[1:])
    if not args or args[0] != flag:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: " + flag + " " + LICENCE_FLAG + " <D-id> ["
                         + APPLY_FLAG + "]")
    because = ""
    apply_now = False
    tokens = args[1:]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == APPLY_FLAG and not apply_now:
            apply_now = True
        elif tok == LICENCE_FLAG and not because and i + 1 < len(tokens):
            because = tokens[i + 1]
            i += 1
        else:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: " + flag + " " + LICENCE_FLAG + " <D-id> ["
                             + APPLY_FLAG + "] - got " + repr(tok))
        i += 1
    if not because:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + flag + " requires " + LICENCE_FLAG + " <D-id>: it "
                         "moves bytes INSIDE the receipted region of an append_only artifact, and an act with no "
                         "owner is a favour (C12/D-2655/D-2972)")
    if because not in handoff.decision_ids():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + LICENCE_FLAG + " " + because + " names no record in "
                         + DECISIONS_YAML.relative_to(ROOT).as_posix() + " - the edit would be attributable to a "
                           "decision that does not exist")
    return because, apply_now


def print_obligation(because: str) -> None:
    """State the obligation a completed in-place edit leaves - from the receipt module's ONE home (D-2972).

    It prints TWO facts and no prose of its own: WHO the mutation journal says moved these bytes (joined by
    CONTENT, so an unrecorded write says UNATTRIBUTED instead of blaming the newest record), and the act the next
    reader owes, carrying the licence this run was given.
    """
    artifact = handoff.artifact_of(DECISIONS_YAML.relative_to(ROOT).as_posix())
    print("     " + handoff.attribution_line(DECISIONS_YAML.relative_to(ROOT).as_posix()))
    print("     " + handoff.rebaseline_next_steps(artifact, because))


def canonicalise_main(argv: list[str]) -> int:
    """`--canonicalise-states --because <D-id> [--apply]`: pay the spelling debt down by an in-place splice (BUG-583).

    THE DECLARED SEQUENCE (three obligations, all LOUD): the splice; then the pin shrinks to empty in the SAME
    sitting, because a pin over a canonical cell is a STALE declaration the spelling reader FAILS on; then the
    decisions_registry receipt is RE-CUT, because the splice moved bytes inside the receipted region by
    construction. D-2972 makes the first obligation refused (no `--because`, no edit), the second printed, and the
    third found by a HARD rail whose finding names the act - never by silence, and never in the receipt's own home.
    """
    because, apply_now = in_place_licence(argv, CANONICALISE_FLAG)
    route = legacy_spelling_route()
    if route is None or WRITER not in route:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): "
                         + POLICY_YAML.relative_to(ROOT).as_posix()
                         + "#state_vocabulary.canonicalisation_route is " + repr(route) + ", which does not name "
                         + WRITER + " - an in-place edit of an append_only artifact is a RULE, and a rule with no "
                         "home is a favour (C12/D-2655/BUG-583)")
    targets = legacy_spelling_ids() or []
    if not targets:
        print("ALREADY CANONICALISED - nothing to do: the pin is empty and every state on disk spells the "
              "canonical form (BUG-583)")
        return 0
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    new_text, problems = canonicalise_plan(text, targets)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to canonicalise: " + "; ".join(map(str, problems)))
    pre_data = yaml.safe_load(text) or {}
    post_data = yaml.safe_load(new_text) or {}
    pre_total, _pre_summary, pre_stamp = recompute(pre_data)
    post_total, _post_summary, post_stamp = recompute(post_data)
    if post_total != pre_total:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the splice moved the RECORD COUNT (" + str(pre_total)
                         + "->" + str(post_total) + ") - refusing")
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    # The postcondition is asked with the pin EMPTIED (pinned=[]), never with the live pin: the whole point of a
    # canonicalisation is that the pin SHRINKS to nothing, so asking the live pin would make this route refuse by
    # construction - MEASURED on the first run, which is how this clause came to read the pin it will leave
    # behind rather than the one it found (a check that cannot distinguish its two reasons proves neither).
    post_records = [r for r in (post_data.get("decisions") or []) if isinstance(r, dict)]
    shape = ["derived key " + repr(k) + " came back into the append_only registry (D-2655)"
             for k in REGISTRY_DERIVED_KEYS if k in post_data]
    shape += record_problems(post_records) + spelling_problems(post_records, pinned=[]) + vocabulary_problems()
    if shape:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the spliced registry does not re-derive cleanly: "
                         + "; ".join(map(str, shape)))
    print("PRE  " + str(len(text.encode("utf-8"))) + " B sha256 " + hashlib.sha256(text.encode("utf-8")).hexdigest())
    print("SPLICE " + str(len(targets)) + " pinned `state:` cell(s): " + ", ".join(targets))
    print("POST " + str(len(new_text.encode("utf-8"))) + " B sha256 "
          + hashlib.sha256(new_text.encode("utf-8")).hexdigest() + " - stamp " + pre_stamp + " -> " + post_stamp
          + " (it MOVES: a state is part of the content stamp, unlike the strip's unmoved stamp)")
    if "--apply" not in argv and not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("ok " + str(d_total) + " record(s), stamp " + d_digest + ", census re-derived from the bytes ON DISK")
    print("OWED (SAME sitting, the readers are LOUD otherwise): (1) shrink "
          + POLICY_YAML.relative_to(ROOT).as_posix() + "#state_vocabulary.legacy_non_canonical_ids to []")
    print_obligation(because)
    return 0


def amend_args(argv: list[str]) -> tuple[str, str, str, str, bool]:
    """Read the amendment route's arguments, or refuse: a route that guesses is not a governed route (C16).

    usage: --amend <D-id> --old <file> --new <file> --because <D-id> [--apply]
    """
    usage = (AMEND_FLAG + " <D-id> " + AMEND_OLD_FLAG + " <file> " + AMEND_NEW_FLAG + " <file> " + LICENCE_FLAG
             + " <D-id> [" + APPLY_FLAG + "]")
    tokens = list(argv[1:])
    if not tokens or tokens[0] != AMEND_FLAG:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: " + usage)
    target = old_path = new_path = because = ""
    apply_now = False
    i = 1
    while i < len(tokens):
        tok = str(tokens[i])
        if tok in (AMEND_OLD_FLAG, AMEND_NEW_FLAG, LICENCE_FLAG):
            if i + 1 >= len(tokens) or str(tokens[i + 1]).startswith("--"):
                raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + tok + " needs a value - usage: " + usage)
            value = str(tokens[i + 1])
            if tok == AMEND_OLD_FLAG:
                old_path = value
            elif tok == AMEND_NEW_FLAG:
                new_path = value
            else:
                because = value
            i += 2
            continue
        if tok == APPLY_FLAG and not apply_now:
            apply_now = True
        elif not target and not tok.startswith("--"):
            target = tok
        else:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: " + usage + " - got " + repr(tok))
        i += 1
    missing = [name for name, value in ((AMEND_FLAG, target), (AMEND_OLD_FLAG, old_path),
                                        (AMEND_NEW_FLAG, new_path), (LICENCE_FLAG, because)) if not value]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + ", ".join(missing) + " is required - usage: " + usage)
    return target, old_path, new_path, because, apply_now


def read_span_file(label: str, path: str) -> str:
    """The EXACT bytes of a span file as text; an absent or non-UTF-8 file is a NAMED refusal, never a guess.

    A span is READ from a file rather than typed on the command line: an apostrophe, a trailing space and a
    smart quote are exactly the differences this route exists to repair, and a shell argument cannot prove which
    of them it carried.
    """
    full = Path(path)
    if not full.is_absolute():
        full = ROOT / path
    if not full.exists():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + label + " " + path + " does not exist - the span is "
                         "read from a file, never retyped on a command line (C16)")
    try:
        return full.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + label + " " + path + " is not UTF-8 (" + str(exc)
                         + ") - the registry is text, and so must be every span of it") from exc


def _record_in(document: dict, wanted: str) -> dict | None:
    """The one top-level record whose id is `wanted`, or None. Reads BOTH shapes the registry has carried."""
    body = document.get("decisions") if isinstance(document, dict) else document
    for record in body or []:
        if isinstance(record, dict) and normalized_id(record) == normalized_id({"id": wanted}):
            return record
    return None


BUGLOG = ROOT / "governance" / "buglog.md"


def bug_record_section(bug_id: str) -> str | None:
    """Return ONE bug's section of `governance/buglog.md`, or None when the register does not carry it.

    A section is the text from its `## BUG-<n> (` heading to the next such heading. It is returned WHOLE rather than
    as a match, because the licence question is "does this bug speak about that record", and the answer has to be
    read in the bug's own words rather than inferred from a field.
    """
    if not BUGLOG.is_file():
        return None
    text = BUGLOG.read_text(encoding="utf-8")
    start = text.find("## " + bug_id + " (")
    if start < 0:
        return None
    end = text.find("\n## BUG-", start + 4)
    return text[start:] if end < 0 else text[start:end]


def amend_main(argv: list[str]) -> int:
    """`--amend <D-id> --old <file> --new <file> --because <D-id> [--apply]`: repair ONE span of ONE record.

    WHY THIS ROUTE EXISTS (BUG-1184, C27). MEASURED 2026-11-02, minutes after D-3285 was minted: its payload
    typed a possessive without its apostrophe, so `D-3284's` was written `D-3284s` and the citation join read a
    token naming no record - and #citation is OWNER-RULED FATAL. Every declared route writes a `state:` cell
    (--set-state, --canonicalise-states) or APPENDS (--mint); write_guard has no splice primitive at all, so a
    published record's PROSE had no repair path, and the only exits were a hand edit outside the guard (the
    bypass BUG-1183 names) or a junk superseding record minted to say "the previous one misspelled a possessive".
    A fatal rail whose subject cannot be repaired is a DEAD END (C27), and D-3273 clause 3 says the remedy must
    stay reachable - so the repair is a DECLARED route with a proved, minimal diff, not a capability that a
    willing writer grants itself.
    """
    target, old_path, new_path, because, apply_now = amend_args(argv)
    rule = amendment_rule()
    route = str(rule.get("route") or "")
    if WRITER not in route:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + POLICY_YAML.relative_to(ROOT).as_posix()
                         + "#amendment.route is " + repr(route) + ", which does not name " + WRITER + " - an "
                         "in-place edit of an append_only artifact is a RULE, and a rule with no home is a favour "
                         "(C12/D-2655/BUG-583)")
    #: BUG-1571: THE ORDER MAY BE A BUG. MEASURED 2026-11-17: D-3537 was minted by its own bugs, no record names it,
    #: and the in-place repair route therefore had NO licence that could reach it - a dead end (C27). The rule is
    #: unchanged (the order must speak its subject); the subject set of "order" now includes a bug RECORD, whose
    #: section must name the target exactly as a decision payload must. Nothing is relaxed: an unnamed order is
    #: refused at both grains, and the decision route below is untouched.
    if because.startswith("BUG-"):
        section = bug_record_section(because)
        if section is None:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + LICENCE_FLAG + " " + because + " names no record in "
                             + BUGLOG.relative_to(ROOT).as_posix() + " - the same rule at the bug grain: an order "
                             "that does not exist cannot carry an edit (D-2972)")
        if not bug_licence_names_target(section, target):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + because + " does not NAME " + target + " in its own "
                             "record - a bug that says nothing about the record it moves is a blanket licence at the "
                             "bug grain, which is the same defect this gate was built to refuse (D-2972 generalised)")
    else:
        if because not in handoff.decision_ids():
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + LICENCE_FLAG + " " + because + " names no record in "
                             + DECISIONS_YAML.relative_to(ROOT).as_posix() + " - the edit would be attributable to a "
                             "decision that does not exist (D-2972)")
        if not licence_names_target(because, target):
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + because + " does not NAME " + target + " in its own "
                             "payload - a licence proves the act is ATTRIBUTABLE, never that it is the act the "
                             "decision ordered (D-2972 generalised); an order that cannot speak its subject is a "
                             "blanket licence, and a blanket licence cannot cover the registry")
    old = read_span_file(AMEND_OLD_FLAG, old_path)
    new = read_span_file(AMEND_NEW_FLAG, new_path)
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    new_text, problems = amend_plan(text, target, old, new)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to amend " + target + ": "
                         + "; ".join(map(str, problems)))
    #: ADMISSION, NOT DETECTION (BUG-1188 limb e). A span is TEXT; the registry's bytes are its DECLARED RENDERING.
    #: MEASURED 2026-11-02: a span whose length moved by 9 B re-wrapped three lines, every parse-level proof in
    #: amend_proof passed, the write landed, and the drift was found one act later by a rail on the ladder - which
    #: cost a SECOND licensed act (--restore-rendering) to undo. The repair is the CONTENT; the rendering belongs to
    #: the emitter, so the spliced document is re-rendered here, proved to still parse to itself, proved to have
    #: moved nothing outside the named record, and only then written.
    new_text, admit_problems, admit_notes = amend_admit(text, new_text, target)
    if admit_problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to admit the amended span: "
                         + "; ".join(map(str, admit_problems)))
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    pre_data = yaml.safe_load(text) or {}
    post_data = yaml.safe_load(new_text) or {}
    #: CLAUSE 7's MIRROR (D-3326). The mint may not cite bytes this repository does not hold, and `--amend` was the
    #: remaining door onto that field: it can REWRITE `research_refs:`, and nothing asked the post-image. The rule is
    #: DELTA-shaped on purpose (see amendment_ref_problems): an amendment may REMOVE or REPLACE a citation that was
    #: already wrong - that is exactly what repairing D-3324 required - and may never INTRODUCE one. The refusal is
    #: raised before the APPLY gate, so a PREVIEW reports it too and no act is previewed as legal that is not.
    ref_problems = amendment_ref_problems(_record_in(pre_data, target), _record_in(post_data, target))
    if ref_problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to amend " + target + ": the amendment would leave "
                         + "a citation this repository cannot resolve - " + "; ".join(ref_problems))
    pre_total, _pre_summary, pre_stamp = recompute(pre_data)
    post_total, _post_summary, post_stamp = recompute(post_data)
    at = text.index(old)
    print("PRE  " + str(len(text.encode("utf-8"))) + " B sha256 " + hashlib.sha256(
        text.encode("utf-8")).hexdigest())
    print("SPLICE 1 span of " + str(len(old.encode("utf-8"))) + " B -> " + str(len(new.encode("utf-8")))
          + " B at byte " + str(len(text[:at].encode("utf-8"))) + " inside " + target + " (as authored)")
    for note in admit_notes:
        print("ADMIT " + note)
    print("POST " + str(len(new_text.encode("utf-8"))) + " B sha256 " + hashlib.sha256(
        new_text.encode("utf-8")).hexdigest() + " - stamp " + pre_stamp + " -> " + post_stamp
          + " (it MOVES: a payload is part of the content stamp; " + str(pre_total) + " record(s) either way)")
    if APPLY_FLAG not in argv and not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("ok " + str(d_total) + " record(s), stamp " + d_digest + ", census re-derived from the bytes ON DISK")
    print_obligation(because)
    return 0


def prune_ack_main(argv: list[str]) -> int:
    """`--prune-acknowledgements --because <D-id> [--apply]`: remove ONLY the acknowledgements R7 REFUSES.

    WHY A DERIVED TARGET SET (BUG-1371/D-3291). Every other in-place route asks the operator to NAME its subject,
    because a licence that cannot speak its subject is a blanket licence. This route is the exception, and the reason
    is structural rather than convenient: the operator names NO target at all. The victims are computed by
    `acknowledgement_prune_plan`, which asks the register's OWN reader (`acknowledgement_problems`, the same function
    the mint door and the R7 rail call) and removes a name only where that reader reports a problem for it. So the
    licence covers the ACT - "bring the acknowledgements back inside the rule" - and it cannot cover anything else,
    because no invocation exists that removes a legal acknowledgement.

    THE THREE OBLIGATIONS (D-2972), in the order the other routes carry them: the licence is checked FIRST, before
    any no-op branch, so "nothing to do" can never be the door a licence walks past; the splice is proved by the plan
    (ID set, count, untouched keys, read-back of the kept names); and the obligation is PRINTED, because the registry
    receipt must be re-cut in the same sitting.

    WHAT IT REFUSES. A document whose acknowledgement cell is INLINE, whose item count does not match the record's
    own values, or whose block cannot be located: a cell this route cannot read is a cell it will not rewrite (C16).
    """
    because, apply_now = in_place_licence([WRITER, PRUNE_ACK_FLAG] + list(argv[2:]), PRUNE_ACK_FLAG)
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    pre_data = yaml.safe_load(text) or {}
    decisions = [r for r in (pre_data.get("decisions") or []) if isinstance(r, dict)]
    new_text, removals, problems = acknowledgement_prune_plan(text, decisions)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to prune: " + "; ".join(map(str, problems)))
    if not removals:
        print("nothing to prune: every acknowledgement in the register is one R7 accepts (0 removed, 0 written)")
        return 0
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    pre_total, _pre_summary, pre_stamp = recompute(pre_data)
    post_data = yaml.safe_load(new_text) or {}
    post_total, _post_summary, post_stamp = recompute(post_data)
    if post_total != pre_total:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the splice moved the RECORD COUNT (" + str(pre_total) + "->"
                         + str(post_total) + ") - a prune edits cells and never membership")
    post_records = [r for r in (post_data.get("decisions") or []) if isinstance(r, dict)]
    shape = ["derived key " + repr(k) + " came back into the append_only registry (D-2655)"
             for k in REGISTRY_DERIVED_KEYS if k in post_data]
    shape += record_problems(post_records) + vocabulary_problems()
    if shape:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the spliced registry does not re-derive cleanly: "
                         + "; ".join(map(str, shape)))
    #: THE ORACLE THE ACT MUST RED TO ZERO (D-2676): after the write the register carries NO acknowledgement its own
    #: reader refuses. Proved on the POST-IMAGE and not on the plan, because a plan that removes the wrong names would
    #: still read back as "kept exactly what I kept".
    left = [str(r.get("id")) + ": " + problem for r in post_records
            for problem in acknowledgement_problems(r, post_records)]
    if left:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the post-image still carries " + str(len(left))
                         + " refused acknowledgement(s) - " + "; ".join(left[:3]))
    print("PRE  " + str(len(text.encode("utf-8"))) + " B sha256 " + hashlib.sha256(text.encode("utf-8")).hexdigest())
    for removal in removals:
        print("PRUNE " + removal)
    print("POST " + str(len(new_text.encode("utf-8"))) + " B sha256 "
          + hashlib.sha256(new_text.encode("utf-8")).hexdigest() + " - stamp " + pre_stamp + " -> " + post_stamp
          + " (it MOVES: a payload is part of the content stamp; " + str(pre_total) + " record(s) either way, "
          + str(len(removals)) + " acknowledgement(s) removed)")
    if not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("ok " + str(d_total) + " record(s), stamp " + d_digest + ", census re-derived from the bytes ON DISK")
    print_obligation(because)
    return 0


def _take_successor(rest: list) -> tuple:
    """Peel the supersession LINK out of a `--set-state` argument tail (BUG-1099/D-3216).

    The link is taken out BEFORE the licence is read, because that route refuses every token it does not declare -
    so a link left in the tail would be refused as a typo rather than read as a supersession. Arity and repetition
    are refused HERE, so a half-written link can never reach the splice that would write it.
    """
    extra = list(rest)
    if SUPERSEDOR_FLAG not in extra:
        return "", extra
    at = extra.index(SUPERSEDOR_FLAG)
    if at + 1 >= len(extra) or str(extra[at + 1]).startswith("--"):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + SUPERSEDOR_FLAG + " needs a <D-id> - a link with no "
                         "referent is the BUG-1099 defect wearing a flag (D-3216)")
    link = str(extra[at + 1])
    del extra[at:at + 2]
    if SUPERSEDOR_FLAG in extra:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + SUPERSEDOR_FLAG + " given twice - one supersession, one "
                         "successor, and a second link would make the first false without saying so (D-3216)")
    return link, extra


def restore_rendering_main(argv: list[str]) -> int:
    """`--restore-rendering --because <D-id> [--apply]`: put the registry back in its DECLARED form (BUG-1188).

    WHY THIS ROUTE EXISTS. MEASURED 2026-11-02, twice in ONE day: the mint rendered its appended block at a
    hardcoded `width=110` while #document_style declares 200, and then the amendment route - which splices TEXT,
    by design - carried a span whose cell was written in the author's quoting rather than the emitter's. Both left
    config/decisions.yaml unequal to its own declared rendering, and `write_guard --check-style` (plus the ladder
    line that runs it) reported it with an instruction: "re-write it through write_guard.canonical_text". NO ROUTE
    DID THAT. The two repairs that existed were a person with a text editor - BYTES with no receipt and no
    attributable act - and a script PASSING THE DECLARED WRITER'S NAME, which write_guard cannot distinguish from
    the module itself (its gate reads `writer == writer_of_record`, so identity there is a STRING). A repair that
    nobody can route is a dead end (C27), and the only on-route exit was to re-author the cells by hand, which is
    precisely how the drift was made.

    WHAT MAKES IT SAFE. It may move BYTES and never CONTENT (D-3273 clause 3), and it PROVES that before writing:
    the text is parsed, rendered by the one reader of the declared emitter settings, parsed BACK, and compared to
    the document it came from (rendering_plan). It is licensed (D-2972), it is quiet when there is nothing to
    restore - an unlicensed repair that rewrites a healthy artifact moves a receipt for free - and it is the
    declared writer, so the write carries the same journalled, backed-up, receipt-owing path as every other act.
    """
    because, apply_now = in_place_licence(argv, RERENDER_FLAG)
    route = str(rendering_rule().get("route") or "")
    if WRITER not in route:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + POLICY_YAML.relative_to(ROOT).as_posix()
                         + "#rendering.route is " + repr(route) + ", which does not name " + WRITER
                         + " - an in-place edit of an append_only artifact is a RULE, and a rule with no home is a "
                           "favour (C12/D-2655/BUG-583)")
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    rendered, problems = rendering_plan(text)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to restore the rendering: "
                         + "; ".join(map(str, problems)))
    if rendered == text:
        print("ALREADY CANONICAL - nothing to do: " + DECISIONS_YAML.relative_to(ROOT).as_posix()
              + " equals its own declared rendering (BUG-1188)")
        return 0
    print("DRIFT " + str(rendering_drift(text, rendered)) + " line(s) differ from the declared rendering: "
          + str(len(text.encode("utf-8"))) + " B on disk -> " + str(len(rendered.encode("utf-8")))
          + " B rendered (the CONTENT is identical by parse, or this route refuses above)")
    if APPLY_FLAG not in argv and not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, rendered, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("ok " + str(d_total) + " record(s), stamp " + d_digest + ", census re-derived from the bytes ON DISK")
    print_obligation(because)
    return 0


def set_state_main(argv: list) -> int:
    """`--set-state <D-id> <STATE> [--superseded-by <D-id>] --because <D-id> [--apply]`: ONE declared transition.

    THE DECLARED SEQUENCE (the three obligations the canonicalisation route carries, D-2972): the splice; the
    obligation PRINTED, because the registry receipt must be re-cut in the same sitting (the splice moved bytes
    INSIDE the receipted region by construction); and the act NAMED so a reader can join it. A transition to the
    supersession state CARRIES its successor in the same write (D-3216), so there is never a moment when the
    registry holds a retirement whose replacement cannot be named. The licence is checked FIRST - before any no-op
    branch - so nothing-to-do can never be the door a licence walks past.
    """
    tokens = list(argv[2:])   # argv[0] is this script and argv[1] is the flag (main reads sys.argv whole)
    if len(tokens) < 2:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: " + SET_STATE_FLAG + " <D-id> <STATE> ["
                         + SUPERSEDOR_FLAG + " <D-id>] --because <D-id> [--apply]")
    target, state, rest = tokens[0], tokens[1], tokens[2:]
    successor, rest = _take_successor(rest)
    # in_place_licence reads argv[1:], i.e. its caller's own argv with the script name at position 0, so the
    # licence is asked with a two-token head: [script-name slot, flag] - then the licence's own tokens.
    because, apply_now = in_place_licence([WRITER, SET_STATE_FLAG] + rest, SET_STATE_FLAG)
    if not licence_names_target(because, target):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + because + " does not NAME " + target + " in its own "
                         "payload - an ordering decision must speak the record it moves, or one order would "
                         "cover any record (D-2972/D-3035)")
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    new_text, problems = set_state_plan(text, target, state, successor)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to move " + target + ": " + "; ".join(problems))
    pre_data = yaml.safe_load(text) or {}
    post_data = yaml.safe_load(new_text) or {}
    pre_total, _pre_summary, pre_stamp = recompute(pre_data)
    post_total, _post_summary, post_stamp = recompute(post_data)
    if post_total != pre_total:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the splice moved the RECORD COUNT (" + str(pre_total)
                         + "->" + str(post_total) + ") - refusing")
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    post_records = [r for r in (post_data.get("decisions") or []) if isinstance(r, dict)]
    shape = ["derived key " + repr(k) + " came back into the append_only registry (D-2655)"
             for k in REGISTRY_DERIVED_KEYS if k in post_data]
    shape += record_problems(post_records) + vocabulary_problems()
    if shape:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the spliced registry does not re-derive cleanly: "
                         + "; ".join(map(str, shape)))
    print("PRE  " + str(len(text.encode("utf-8"))) + " B sha256 " + hashlib.sha256(text.encode("utf-8")).hexdigest())
    print("SPLICE " + target + " -> " + str(state).strip().upper()
          + (" (successor " + successor + ")" if str(successor or "").strip() else "")
          + " (licence " + because + ")")
    print("POST " + str(len(new_text.encode("utf-8"))) + " B sha256 "
          + hashlib.sha256(new_text.encode("utf-8")).hexdigest() + " - stamp " + pre_stamp + " -> " + post_stamp
          + " (it MOVES: a state is part of the content stamp)")
    if not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("ok " + str(d_total) + " record(s), stamp " + d_digest + ", census re-derived from the bytes ON DISK")
    print_obligation(because)
    return 0


def shrink_args(argv: list[str]) -> tuple[str, list[str], str, bool]:
    """Parse `--shrink-pins <dotted.key> (--drop <token>)+ --because <D-id> [--apply]`; refuse anything else.

    The licence is NOT optional and the refusal comes FIRST (the in_place_licence ordering, D-2972): "there is
    nothing to do" may never be the door a licence walks past, and an act with no owner is a favour.
    """
    usage = ("usage: " + PINS_FLAG + " <dotted.key> " + DROP_FLAG + " <token> [" + DROP_FLAG + " <token>]... "
             + LICENCE_FLAG + " <D-id> [" + APPLY_FLAG + "]")
    tokens = list(argv[2:])
    key = ""
    drops: list[str] = []
    because = ""
    apply_now = False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == DROP_FLAG and i + 1 < len(tokens):
            drops.append(tokens[i + 1])
            i += 2
            continue
        if tok == LICENCE_FLAG and i + 1 < len(tokens) and not because:
            because = tokens[i + 1]
            i += 2
            continue
        if tok == APPLY_FLAG and not apply_now:
            apply_now = True
            i += 1
            continue
        if tok.startswith("-") or key:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + usage + " - got " + repr(tok))
        key = tok
        i += 1
    if not key:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + usage + " - no subject key")
    if not because:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + PINS_FLAG + " requires " + LICENCE_FLAG + " <D-id>: it "
                         "moves bytes INSIDE a governed rules file, and an act with no owner is a favour "
                         "(C12/D-2972/D-3218)")
    return key, drops, because, apply_now


def shrink_main(argv: list[str]) -> int:
    """`--shrink-pins <dotted.key> --drop <token>... --because <D-id> [--apply]`: ONE proved pin shrink.

    THE THREE OBLIGATIONS every in-place route carries (D-2972), applied to the file that DECLARES them: the
    splice is PROVED (pin_plan), the licence must RESOLVE and must NAME each token it drops (a licence naming no
    subject would let one order cover any pin), and the obligation is PRINTED with the readers it comes from. The
    act is attributed by CONTENT from the mutation journal, so an unrecorded write downstream reads UNATTRIBUTED
    instead of borrowing this route's name.
    """
    key, drops, because, apply_now = shrink_args(argv)
    if because not in handoff.decision_ids():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + LICENCE_FLAG + " " + because + " names no record in "
                         + DECISIONS_YAML.relative_to(ROOT).as_posix() + " - the edit would be attributable to a "
                         "decision that does not exist")
    unnamed = licence_names(because, drops)
    if unnamed:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + because + " does not NAME " + ", ".join(unnamed)
                         + " in its own payload - an ordering decision must speak the pin it removes, or one "
                         "order would cover any pin (D-2972/D-3218)")
    text = POLICY_YAML.read_text(encoding="utf-8")
    new_text, problems = pin_plan(text, key, drops)
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to shrink " + key + ": " + "; ".join(problems))
    pre = _dotted(yaml.safe_load(text) or {}, key)
    post = _dotted(yaml.safe_load(new_text) or {}, key)
    print("PRE  " + POLICY_YAML.relative_to(ROOT).as_posix() + " " + str(len(text.encode("utf-8"))) + " B, " + key
          + " = " + str(len(pre)) + " pin(s)")
    print("SHRINK " + ", ".join(drops) + " (licence " + because + ")")
    print("POST " + str(len(new_text.encode("utf-8"))) + " B (" + str(len(new_text.encode("utf-8"))
          - len(text.encode("utf-8"))) + " B), " + key + " = " + str(len(post)) + " pin(s)")
    if not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    yaml_guard.assert_yaml(new_text, POLICY_YAML.relative_to(ROOT).as_posix(), WRITER)
    write_document(POLICY_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = POLICY_YAML.read_text(encoding="utf-8")
    if disk != new_text:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the bytes ON DISK are not the bytes this route proved - "
                         "the write is untrustworthy, so the pin list is not declared shrunk")
    readback = _dotted(yaml.safe_load(disk) or {}, key)
    if [str(x) for x in (readback or [])] != [str(x) for x in (post or [])]:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + key + " does not read back as planned from the bytes "
                         "ON DISK")
    print("ok " + key + " reads back " + str(len(readback or [])) + " pin(s) from the bytes ON DISK")
    print("     " + handoff.attribution_line(POLICY_YAML.relative_to(ROOT).as_posix()))
    readers = pin_readers()
    absent = [r for r in readers if not (ROOT / r).exists()]
    if absent:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + POLICY_YAML.relative_to(ROOT).as_posix()
                         + "#pin_lists.readers declares " + ", ".join(absent) + ", which does not EXIST - a reader "
                         "that resolves to nothing is a declaration with no referent (D-3034)")
    print("     OWED (same sitting): re-run every declared reader and commit - "
          + ", ".join("python3 " + r for r in readers)
          + " (nothing caches these bytes: the receipt of the write itself is the mutation journal row above)")
    return 0


def repair_route_args(argv: list[str]) -> tuple[str, str, str, bool]:
    """Read `--repair-route <dotted.key> --new <file> --because <D-id> [--apply]`, or refuse.

    The licence is NOT optional and the parsing never guesses (the shrink_args ordering, D-2972/D-3218): the
    refusal comes FIRST, so "there is nothing to do" can never be the door a licence walks past.
    """
    usage = ("usage: " + REPAIR_ROUTE_FLAG + " <dotted.key> " + AMEND_NEW_FLAG + " <file> " + LICENCE_FLAG
             + " <D-id> [" + APPLY_FLAG + "]")
    tokens = list(argv[2:])
    key = new_path = because = ""
    apply_now = False
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == AMEND_NEW_FLAG and i + 1 < len(tokens) and not new_path:
            new_path = tokens[i + 1]
            i += 2
            continue
        if tok == LICENCE_FLAG and i + 1 < len(tokens) and not because:
            because = tokens[i + 1]
            i += 2
            continue
        if tok == APPLY_FLAG and not apply_now:
            apply_now = True
            i += 1
            continue
        if tok.startswith("-") or key:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + usage + " - got " + repr(tok))
        key = tok
        i += 1
    if not key:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + usage + " - no subject key")
    missing = [name for name, value in ((AMEND_NEW_FLAG, new_path), (LICENCE_FLAG, because)) if not value]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + ", ".join(missing) + " is required - " + usage)
    return key, new_path, because, apply_now


def repair_route_main(argv: list[str]) -> int:
    """`--repair-route <dotted.key> --new <file> --because <D-id> [--apply]`: repair ONE declared ROUTE STRING.

    WHY THIS ROUTE EXISTS (BUG-1192, C27). The policy declares the acts that may edit it, and every one of them
    writes a `state:` cell, appends a record, shrinks a PIN LIST, or repairs a span of the REGISTER - none can
    move a route string. MEASURED 2026-11-02: its own canonicalisation route had lost `--because <D-id>`, the
    rail built that day refused it, and there was NO act that could put the flag back: a hand edit is the
    BUG-1183 bypass, and a scratch script in temp/ is the defect D-3218 exists to retire. A finding whose remedy
    has no route is a DEAD END, so the exit gets a route like every other governed cell in this repo.

    WHAT IT MAY DO, AND WHY THAT IS ALMOST NOTHING. It moves ONE dotted route key, to a value read from a FILE
    (a shell argument cannot prove which characters it carried - the --amend reasoning), it may not move the
    route's IDENTITY (the script and the act: re-pointing a grant is a NEW declaration, not a correction), and
    the replacement must PASS the declared-route predicate - so this route can never install a declaration the
    rail would refuse, which is what stops it being used to WIDEN a printed remedy. It then writes through
    write_guard, proves the bytes ON DISK are the bytes it planned, and reads the value back.
    """
    key, new_path, because, apply_now = repair_route_args(argv)
    if because not in handoff.decision_ids():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + LICENCE_FLAG + " " + because + " names no record in "
                         + DECISIONS_YAML.relative_to(ROOT).as_posix() + " - the edit would be attributable to a "
                         "decision that does not exist")
    unnamed = licence_names(because, [key])
    if unnamed:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + because + " does not NAME " + key + " in its own "
                         "payload - an ordering decision must speak the declaration it repairs, or one order "
                         "would cover any route (D-2972/D-3218)")
    text = POLICY_YAML.read_text(encoding="utf-8")
    raw = read_span_file(AMEND_NEW_FLAG, new_path)
    value = raw
    for ending in ("\r\n", "\n"):
        if value.endswith(ending):
            value = value[: -len(ending)]
            print("NOTE the file's single trailing line ending is not part of the value - a declared route is one "
                  "command line (" + repr(ending) + ")")
            break
    flags, flag_problems = vocabulary_flags()
    if flag_problems or not flags:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the flag vocabulary does not resolve ("
                         + "; ".join(flag_problems or ["it declares no flag"]) + ") - a repair judged against no "
                         "vocabulary would accept anything")
    new_text, problems = repair_plan(text, key, value, flags, entry_point_gated(flags))
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to repair " + key + ": " + "; ".join(problems))
    print("PRE  " + POLICY_YAML.relative_to(ROOT).as_posix() + " " + str(len(text.encode("utf-8"))) + " B, " + key
          + " = " + repr(_dotted(yaml.safe_load(text) or {}, key)))
    print("POST " + str(len(new_text.encode("utf-8"))) + " B (" + str(len(new_text.encode("utf-8"))
          - len(text.encode("utf-8"))) + " B), " + key + " = " + repr(value) + " (licence " + because + ")")
    if not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    yaml_guard.assert_yaml(new_text, POLICY_YAML.relative_to(ROOT).as_posix(), WRITER)
    write_document(POLICY_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = POLICY_YAML.read_text(encoding="utf-8")
    if disk != new_text:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the bytes ON DISK are not the bytes this route proved - "
                         "the write is untrustworthy, so the declaration is not repaired")
    if _dotted(yaml.safe_load(disk) or {}, key) != value:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + key + " does not read back as planned from the bytes "
                         "ON DISK")
    print("ok " + key + " reads back the repaired route from the bytes ON DISK")
    print("     " + handoff.attribution_line(POLICY_YAML.relative_to(ROOT).as_posix()))
    print("     OWED (same sitting): python3 " + DECLARED_ROUTES_RAIL + " - the declaration is not repaired until "
          "the rail that judges it is green (nothing caches these bytes: the receipt of the write itself is the "
          "mutation journal row above)")


def write_census(document: dict) -> None:
    """One crash-safe write of the census, verified against the bytes on disk (C6).

    `backup=False` is deliberate and declared: this artifact is derived_regenerable, so its pre-image is
    regenerable by its own contract (write_document's own words); the write still records the pre-image it
    replaced in the journal, which is what R-D410 requires of derived output - a pre-image is kept for a
    record, not for output that a deterministic re-run recreates byte for byte.
    """
    write_document(CENSUS_JSON, census_text(document), writer=WRITER, owned_keys={OWNED_ANY}, backup=False,
                   journal=True)
    #: THE DOCSTRING SAID "verified against the bytes on disk" AND THE CODE READ THE IN-MEMORY dict (D-3034: a
    #: declaration that does not resolve). MEASURED 2026-11-02 by the R5 reviewer, which read the whole file and
    #: named exactly this: an atomic write is not a faithful write, and a census that re-derives only in memory
    #: proves nothing about what landed. The read-back is parsed from the file, so a truncation, a re-render or a
    #: partially flushed page fails here rather than in the next reader.
    on_disk = yaml.safe_load(CENSUS_JSON.read_text(encoding="utf-8")) or {}
    post = census_problems(on_disk)
    if on_disk != document:
        post = list(post) + ["the bytes ON DISK are not the document handed to write_document - an atomic write "
                             "is not a faithful one"]
    if post:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the census does not re-derive after writing: "
                         + "; ".join(post))


def citation_problems_for(records: list[dict]) -> list[str]:
    """BUG-1399: every BUG-/T- id a record CITES must resolve in its own register, BEFORE the record is written.

    WHY THIS EXISTS. `mint_validate` proves a record's `files:` exist at the moment of mint (D-2660) and that its
    `bugs:` are not a silent second ownership (BUG-550); it proved nothing about the T-/BUG- ids the record's own
    PROSE cites. MEASURED 2026-11-11: a record cited two task ids that name no task, the mint accepted them, the
    register published a declaration that does not resolve (D-3034), and the membership rail reddened the ladder ONE
    COMMIT LATER - one 1,020.6 s ladder cycle plus one licensed amend (D-2972) for two tokens an admission check
    refuses in milliseconds. That is the asymmetry BUG-1188 limb (e) names for the rendering: the writer could have
    refused it before writing.

    THE JOIN IS THE RAIL'S, never a second implementation (C12/D-2646), and it is applied to the MINTED records only:
    the register's pre-existing dangling set is owner-gated debt (D-2949/D-2951), so a new record may not ADD to it
    and a mint may not be blocked by debt it did not create.

    Args:
        records: the record(s) this mint would insert.

    Returns:
        One sentence per unresolvable citation, in the rail's own words; empty when every id resolves.
    """
    block = (yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}).get("citation") or {}
    mine = [r for r in records if isinstance(r, dict)]
    if not block or not mine:
        return []
    #: LOADED AT CALL TIME, NOT AT MODULE LEVEL (BUG-1399). `scripts/check_decision_membership.py` imports THIS file
    #: for the ONE spelling rule (normalized_id) and the registry path, so a module-level import of the rail here is
    #: a CYCLE that fails on whichever of the two loads first - MEASURED 2026-11-11, ImportError on the rail's own
    #: `--selftest`. Deferring keeps ONE implementation of the join (the rail's) instead of a second copy in the
    #: writer, which is the drift C12/D-2646 forbids; the import runs at the only moment both modules are whole.
    from check_decision_membership import bug_citation_problems, task_citation_problems
    return bug_citation_problems(mine, block) + task_citation_problems(mine, block)


def citation_controls() -> list[tuple[str, bool]]:
    """BUG-1399's known answers: a resolvable citation is ADMITTED, a dangling one is REFUSED (BUG-492)."""
    from check_decision_membership import (  # BUG-1399: at call time
        bug_citation_problems,
        task_citation_problems,
    )

    #: HERMETIC BY CONSTRUCTION (D-2676). MEASURED 2026-11-11: the first version pointed these controls at the LIVE
    #: registers, so in `check_rail_mutations`'s sandbox - which copies the runner, not the whole tree - the join
    #: found no buglog, returned a problem, and the BASELINE came back rc=1 for FIVE declared mutations ("the runner
    #: is already red before any mutation"). A control that reads the world outside its fixture does not test the
    #: gate, it tests the weather. The registries are written here: one real heading, one real task id.
    block = (yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}).get("citation") or {}
    if not (block.get("bug_pattern") and block.get("task_pattern")):
        return [("the citation policy declares BOTH id grammars", False)]
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "buglog.md").write_text("### BUG-1108 (HIGH, FIXED 2026-01-01) - a real heading\n", encoding="utf-8")
        (base / "tasks.yaml").write_text("tasks:\n  - id: T-101\n", encoding="utf-8")
        fixture = dict(block, bug_register=str(base / "buglog.md"), task_register=str(base / "tasks.yaml"))
        good = [{"id": "D-9001", "decision": "cites BUG-1108, the citation rail's own bug"}]
        phantom_bug = [{"id": "D-9001", "decision": "cites BUG-9999, which names no bug heading"}]
        phantom_task = [{"id": "D-9001", "decision": "cites T-9999, which names no task id"}]
        rows = [
            ("a record citing a MINTED bug heading is ADMITTED", not bug_citation_problems(good, fixture)),
            ("a record citing a PHANTOM bug id is REFUSED", bool(bug_citation_problems(phantom_bug, fixture))),
            ("a record citing a PHANTOM task id is REFUSED", bool(task_citation_problems(phantom_task, fixture))),
        ]
    rows.append(("an EMPTY batch is quiet (a false RED spends the gate's authority)",
                 citation_problems_for([]) == []))
    return rows


def mint_selftest() -> int:
    """Run the mint gate's known-answer controls; return 1 if any control did NOT fire."""
    rows = (mint_controls() + lineage_controls() + state_controls() + pin_controls() + amend_controls()
            + prune_controls() + rename_controls() + rendering_controls() + writer_name_controls(WRITER)
            + citation_controls())
    for name, ok in rows:
        print(("  ok  " if ok else "  !!  ") + name)
    failed = [n for n, ok in rows if not ok]
    if failed:
        for name in failed:
            print("  FAIL selftest/" + control_slug(name))
        print("FAIL (" + WRITER + ") --selftest: " + str(len(failed)) + " of " + str(len(rows))
              + " known-answer control(s) did not fire - a mint gate nobody has seen refuse is a comment (BUG-492)")
        return 1
    print("ok (" + WRITER + ") --selftest: " + str(len(rows)) + "/" + str(len(rows))
          + " known-answer control(s) fire")
    return 0


def mint_main(argv: list[str]) -> int:
    """`--mint <file|-> [--apply]`: insert record(s) that were VALIDATED and RENDERED, never hand-typed.

    WHY (D-2648/D-2649). MEASURED 2026-09-26: two YAML artifacts were left unparseable inside one session by string
    surgery on YAML - one of them this registry, whose line 8667 carried a hand-written `decision:` value with an
    unquoted colon-space. The remedy for the WRITER is not a rule it must remember, it is a path where the failure
    cannot be authored: the record is dumped by the YAML emitter (which quotes what needs quoting), the resulting
    bytes are parsed back in full, and only then are they written through write_guard. A caller can still write a
    bad record BY HAND; it cannot make this path emit one. Preview is the default; --apply writes. The file is read
    as YAML, so the same path accepts JSON (JSON is a subset of YAML).
    """
    allow_gap = "--restore-ids" in argv
    #: R-29/D-3321: `--narrative <file>` is the mint's SECOND leg. It takes a VALUE, so it is lifted out of argv
    #: before the one-value parse below rather than special-cased inside it - the existing arity rule ("exactly one
    #: record file") stays intact, and a bare `--narrative` with no file is refused instead of read as the record.
    narrative_path = ""
    tokens = list(argv[1:])
    without: list[str] = []
    i = 0
    while i < len(tokens):
        if tokens[i] == NARRATIVE_FLAG:
            if i + 1 >= len(tokens):
                raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + NARRATIVE_FLAG + " names no file - the leg is a "
                                 "PATH to the DECISION-LOG block, never an inline argument (R-29/D-3321)")
            narrative_path = tokens[i + 1]
            i += 2
            continue
        without.append(tokens[i])
        i += 1
    args = [a for a in without if a not in ("--mint", "--apply", "--restore-ids")]
    unknown = [a for a in without if a.startswith("--") and a not in ("--mint", "--apply", "--restore-ids")]
    if unknown or len(args) != 1:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): usage: --mint <record.yaml|record.json|-> [--apply]"
                         + " [--restore-ids] [" + NARRATIVE_FLAG + " <block.md>]"
                         + (" - unknown flag(s) " + str(unknown) if unknown else "")
                         + " - one record file, refusing rather than guessing")
    if allow_gap and "--apply" not in argv:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): --restore-ids is a declared RESTORE route (BUG-989/D-3141) and "
                         "must be applied in the same invocation it is previewed - refuse rather than preview a gap "
                         "restoration that is not written")
    raw = sys.stdin.read() if args[0] == "-" else Path(args[0]).read_text(encoding="utf-8")
    doc = yaml.safe_load(raw)
    records = doc if isinstance(doc, list) else [doc]

    text = DECISIONS_YAML.read_text(encoding="utf-8")
    decisions = (yaml.safe_load(text) or {}).get("decisions") or []
    problems: list[str] = []
    for record in records:
        problems += [str(p) for p in mint_validate(record, decisions, allow_gap=allow_gap)]
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the record was NOT written: " + "; ".join(problems))

    #: BUG-1399: THE CITATIONS ARE ADMITTED HERE, before a byte is written - the same place the `files:` claim is
    #: checked, because both are claims about registers this route can read (D-2660's argument, one family over).
    cited = citation_problems_for(records)
    if cited:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the record was NOT written: " + "; ".join(cited))

    #: R-29/D-3321 - THE NARRATIVE LEG, validated BEFORE any byte is written. The grammar is the membership
    #: declaration's own (`config/decisions_policy.yaml#membership.id_patterns`, the same one the membership rail
    #: reads), so the gate and the rail cannot disagree about what naming an id means (C12/D-2646).
    patterns, log_rel, leg_problems = membership_grammar(yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {})
    if leg_problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + "; ".join(leg_problems))
    log_path = ROOT / log_rel
    block_text = ""
    if narrative_path:
        source = sys.stdin if narrative_path == "-" else None
        block_text = (source.read() if source is not None else
                      Path(narrative_path).read_text(encoding="utf-8"))
    leg, narrative_lines = narrative_leg(records, block_text, patterns=patterns,
                                         log_text=log_path.read_text(encoding="utf-8"),
                                         normalise=normalized_id, apply_now=APPLY_FLAG in argv,
                                         allow_gap=allow_gap, path_named=bool(narrative_path))
    if leg:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the record was NOT written: " + "; ".join(leg))

    #: THE RENDERING WIDTH IS READ, NEVER RESTATED (C12/C12c). MEASURED 2026-11-02 (BUG-1188): this line rendered
    #: the new record at a HARDCODED width=110 while config/artifact_ownership.yaml#document_style declares 200 -
    #: a second home for one value, in the ONE route that writes an append_only registry. Consequence: every
    #: hand-authored record that entered through this route carried the author's wrap width instead of the
    #: declared one (six records, D-3283..D-3288; 127 lines of published bytes off canonical), and the only
    #: instrument that could see it (`write_guard.py --check-style`) is not on any rail, so the ladder read green.
    #: canonical_text is the ONE reader of the declared emitter settings, so the appended block is now BY
    #: CONSTRUCTION the bytes a whole-document re-render would produce (D-3034: one value, one home).
    block = canonical_text(records).rstrip(chr(10))
    # D-2655 HALF B: a mint is an APPEND, and it is checked as one rather than asserted. The registry is
    # records-only and extends to EOF, so the new bytes have the old bytes as a PREFIX - which is exactly what the
    # decisions_registry receipt demands. MEASURED BEFORE: the mid-file insert moved bytes inside the receipted
    # region and the rail reported the registry as 'rewritten' (BUG-539); a record appended after a later
    # top-level key is what left config/derivations.yaml unparseable (BUG-505), and records-only removes both
    # failure modes at once (there is no later top-level key).
    new_text = (text if text.endswith(chr(10)) else text + chr(10)) + block + chr(10)
    if not new_text.startswith(text):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the minted text is not an APPEND of the registry on disk, "
                         "so the append-only receipt could not survive it - refusing by construction (D-2655)")
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    if "--apply" not in argv:
        print("PREVIEW (nothing written) - " + str(len(records)) + " record(s) would be inserted:")
        print(block)
        print("re-run with --apply to write, then the derived fields are recomputed in the same invocation.")
        return 0

    # ONE write (D-2648): the inserted record and the derived fields it invalidates go to disk TOGETHER.
    # MEASURED 2026-09-26 by this path's own first run: writing the record on its own left 784 records under a
    # 783 header, and the rail that caught it was the NEXT reader, not this writer.
    yaml_guard.assert_yaml(new_text, "config/decisions.yaml", WRITER)
    would_be = yaml.safe_load(new_text) or {}
    post = registry_shape_problems(would_be)
    if post:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the minted registry does not re-derive cleanly: "
                         + "; ".join(map(str, post)))
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    # R-29/D-3321: THE NARRATIVE IS STAGED IN THE SAME INVOCATION, and the ORDER is a decision. The two failure
    # directions are NOT symmetric: a narrative whose record never lands is an ORPHAN the membership rail reports
    # as a fault, while a record whose narrative never lands is a lag the tiered-face header DECLARES and therefore
    # tolerates in silence. This act may leave the loud failure and never the quiet one - the same asymmetry the
    # birth gate uses. A re-run is safe: `narrative_leg` refuses to append a block the log already names.
    if narrative_lines:
        append_lines(log_path, narrative_lines, writer=WRITER, backup=True)
        print("staged narrative: " + log_rel + " +" + str(len(narrative_lines)) + " line(s)")
    # D-2655: the census is derived from the registry, so a mint that moved the registry MUST carry the census
    # with it in the SAME invocation - otherwise the mint succeeds and leaves the second home describing bytes
    # that no longer exist, and the reader that catches it is the NEXT one (the D-2648 lesson).
    post_text = DECISIONS_YAML.read_text(encoding="utf-8")
    post_data = yaml.safe_load(post_text) or {}
    post_total, post_summary, post_digest = recompute(post_data)
    write_census(census_document(post_data, post_total, post_summary, post_digest, post_text))
    print("merged " + str(len(records)) + " record(s): " + ", ".join(str(r.get("id")) for r in records)
          + " - total=" + str(post_total) + ", stamp " + post_digest
          + ", census " + CENSUS_JSON.relative_to(ROOT).as_posix())
    return 0


def strip_main(argv: list[str]) -> int:
    """ONE-SHOT (D-2655 HALF B): take the derived fields OUT of the append-only registry, by BYTE SPLICE.

    WHY A SPLICE AND NOT A REWRITE. The records are never re-rendered: the new text is
    `version/ratified + registry[decisions: up to the summary block]`, so the record BYTES are the bytes that were
    already on disk. The proof is the content stamp, which must not move (asserted below, not assumed); a YAML
    re-dump would have produced a NEW document that merely happens to parse - the D-2655 HALF A lesson.

    IT REFUSES UNLESS THE REGISTRY IS ALREADY COHERENT (C16, fail closed): the derived fields must re-derive with
    zero drift AND the census on disk must already describe these exact bytes. Stripping a registry whose header is
    already wrong would delete the disagreement instead of reporting it. A second run refuses as ALREADY STRIPPED.

    THE ROUTE SHRINKS THE RECEIPTED REGION BY CONSTRUCTION (D-2972), which the re-baseline act deliberately REFUSES
    when it is UNLICENSED: a truncation loses every record after the cut, so it is RESTORED, never re-baselined
    (D-2971). Here the cut removes DERIVED bytes under a decision, not records (the record count and the content
    stamp are asserted UNMOVED below), so the obligation this route leaves is discharged by the act - and the
    route says so in the ACT's words, from the receipt module's one home, carrying the licence it was given.
    """
    because, apply_now = in_place_licence(argv, STRIP_FLAG)
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    if not [k for k in REGISTRY_DERIVED_KEYS if k in data]:
        print("ALREADY STRIPPED - nothing to do: the registry carries no derived key")
        return 0
    total, summary, digest = recompute(data)
    want = census_document(data, total, summary, digest, text)
    on_disk = json.loads(CENSUS_JSON.read_text(encoding="utf-8"))
    bad = [k for k in ("written_by", "source_sha256", "total_decisions", "summary", "decisions_sha256_16")
           if on_disk.get(k) != want[k]]
    problems = _diff(data, total, summary, digest) + (
        ["census " + str(bad) + ": the census on disk does not describe these bytes, so the strip would delete a "
         "disagreement instead of reporting it"] if bad else [])
    if problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): refusing to strip a registry that is not ALREADY coherent: "
                         + "; ".join(problems))
    head_end = text.index(chr(10), text.index(chr(10)) + 1) + 1
    body_at = text.index(chr(10) + "decisions:" + chr(10)) + 1
    cut_at = text.rindex(chr(10) + "summary:")
    new_text = text[:head_end] + text[body_at:cut_at] + chr(10)
    stripped = text[head_end:body_at]
    post = yaml.safe_load(new_text) or {}
    post_total, post_summary, post_digest = recompute(post)
    if post_total != total or post_digest != digest:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the splice MOVED the records (" + str(total) + "->"
                         + str(post_total) + ", stamp " + digest + "->" + post_digest + ") - refusing")
    if registry_shape_problems(post):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the spliced text is not records-only: "
                         + "; ".join(registry_shape_problems(post)))
    print("PRE  " + str(len(text)) + " B sha256 " + hashlib.sha256(text.encode("utf-8")).hexdigest())
    print("DROP " + str(len(stripped)) + " B of derived head: " + stripped.replace(chr(10), " | "))
    print("DROP " + str(len(text) - cut_at) + " B of summary block")
    if not apply_now:
        print("PREVIEW (nothing written): re-run with " + APPLY_FLAG)
        return 0
    write_document(DECISIONS_YAML, new_text, writer=WRITER, owned_keys={OWNED_ANY}, backup=True, journal=True)
    disk = DECISIONS_YAML.read_text(encoding="utf-8")
    disk_data = yaml.safe_load(disk) or {}
    d_total, d_summary, d_digest = recompute(disk_data)
    write_census(census_document(disk_data, d_total, d_summary, d_digest, disk))
    print("POST " + str(len(disk)) + " B sha256 " + hashlib.sha256(disk.encode("utf-8")).hexdigest())
    print("     records " + str(d_total) + ", stamp " + d_digest + " (stamp UNMOVED: " + str(d_digest == digest)
          + ") - census re-derived from the bytes ON DISK")
    print_obligation(because)
    return 0


def main(argv: list[str]) -> int:
    """Recompute, --check, --mint a validated record, or --strip-derived-head; keep the census in step.

    D-2655 HALF B: the registry is RECORDS ONLY, so the steady-state repair below touches the CENSUS
    ONLY. A drifted registry is repaired by --mint (an APPEND) or by a person, never by a convenience
    write. The HALF A paragraph that follows is kept for the record of that reasoning.

    SELF-HEALING PER ARTIFACT (and this matters for the receipt). The write branch fixes ONLY what is actually
    wrong: a drift-free registry is NEVER rewritten, so the registry bytes do not move and the
    `decisions_registry` prefix receipt is untouched. Writing the registry whenever the census is merely absent
    would move `last_sync` on a healthy registry and turn that receipt into 'rewritten' - a repair that breaks a
    guarantee is not a repair.
    """
    if "--selftest" in argv:
        return mint_selftest()
    if "--mint" in argv:
        return mint_main(argv)
    if STRIP_FLAG in argv:
        return strip_main(argv)
    if CANONICALISE_FLAG in argv:
        return canonicalise_main(argv)
    if RERENDER_FLAG in argv:
        return restore_rendering_main(argv)
    if SET_STATE_FLAG in argv:
        return set_state_main(argv)
    if PRUNE_ACK_FLAG in argv:
        return prune_ack_main(argv)
    if AMEND_FLAG in argv:
        return amend_main(argv)
    if PINS_FLAG in argv:
        return shrink_main(argv)
    if REPAIR_ROUTE_FLAG in argv:
        return repair_route_main(argv)
    check_only = "--check" in argv
    text = DECISIONS_YAML.read_text(encoding="utf-8")
    data = yaml.safe_load(text) or {}
    total, summary, digest = recompute(data)
    registry_problems = registry_shape_problems(data)
    census = census_document(data, total, summary, digest, text)
    problems = registry_problems + census_problems(census)

    if not problems:
        print(f"✅ {DECISIONS_YAML.relative_to(ROOT).as_posix()} is records-only (D-2655) — {total} decisions, stamp {digest}.")
        print(f"✅ {CENSUS_JSON.relative_to(ROOT).as_posix()} describes those exact bytes "
              f"({len(CENSUS_REQUIRED_KEYS)} key(s), source_sha256 {census['source_sha256'][:16]}).")
        return 0

    print(f"⚠️  {len(problems)} drift(s) detected:")
    for p in problems:
        print(f"   - {p}")

    if check_only:
        return 1

    # D-2655 HALF B: this branch repairs the CENSUS ONLY. It may never write the registry, because the registry
    # is append_only and the only write that preserves its prefix receipt is an APPEND - and the only sanctioned
    # append is --mint. A repair that breaks a guarantee is not a repair (BUG-539).
    if registry_problems:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the registry is not in its declared records-only shape, "
                         "and this branch may not rewrite an append_only artifact: " + "; ".join(registry_problems))
    write_census(census)
    print(f"✅ census written: {CENSUS_JSON.relative_to(ROOT).as_posix()} — {total} decisions, "
          f"stamp {digest}, source_sha256 {census['source_sha256'][:16]}")
    print("   (registry untouched: records-only and byte-identical, so its prefix receipt still holds)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
