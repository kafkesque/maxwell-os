"""The APPEND route's GATE: --mint - does this record's OWN FIELDS join to reality before a byte is written
(D-2660, BUG-550, BUG-1184)?

WHY THE GATE IS ITS OWN MODULE. It is the inflow, and the inflow is the half that matters more: the register
could always be checked, but a record could be MINTED carrying prose the register's own fatal rail would
reject minutes later (BUG-1184). Each clause answers ONE question about the record itself - is the id the next
free one, do its bugs exist, does its payload NAME its own bugs, does every cited file exist, is it a clone of
a record already on disk, is its lineage well-formed, and does every D-token it cites resolve (asked of the
RAIL'S OWN READER, so gate and rail cannot disagree about what a citation is - C12). Validates only; the
append is the entry point's.
"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from .constants import (
    BUG_REGISTER,
    MINT_BUGS_KEY,
    MINT_CLONE_PREFIX,
    MINT_REQUIRED,
    POLICY_YAML,
    ROOT,
    SUPERSEDES_KEY,
    WRITER,
)
from .graph import (
    acknowledgement_field,
    acknowledgement_problems,
    acknowledgement_values,
    graph_rules,
)
from .registry import payload_text, top_level_ids
from .vocabulary import canonical_state, normalized_id


def bug_register_ids() -> set[str]:
    """Return every bug id the register carries, or FAIL CLOSED - a citation checked against nothing is unchecked."""
    if not BUG_REGISTER.exists():
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + BUG_REGISTER.relative_to(ROOT).as_posix()
                         + " is absent - a bug citation checked against nothing is a citation nobody checked (C16)")
    doc = json.loads(BUG_REGISTER.read_text(encoding="utf-8"))
    ids = {str(b.get("id")) for b in (doc.get("open") or []) if isinstance(b, dict)}
    ids |= {str(b) for b in (doc.get("closed") or [])}
    #: BUG-1283: the HELD bucket is a THIRD list, so a register read as open+closed silently lost every parked id -
    #: MEASURED the moment the bucket was introduced: a decision citing a just-parked bug was refused as "cites bug(s)
    #: that are NOT in the register", which is the worst shape a reader can take (a real bug reported as a fabrication).
    #: A parked bug is still a bug this repository carries; it is simply not owed.
    ids |= {str(b.get("id") if isinstance(b, dict) else b) for b in (doc.get("held") or [])}
    if not ids:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + BUG_REGISTER.relative_to(ROOT).as_posix()
                         + " carries no bug id - an EMPTY register would refuse every honest mint or, worse, "
                         "pass every dishonest one (D-2659: a store named by its CAUSE)")
    return ids


def next_free_decision_id(decisions: list) -> str:
    """Return D-<max+1>: an id is a POSITION in the namespace, so a mint may only extend it by one."""
    nums: list[int] = []
    for d in decisions:
        body = str(d.get("id") or "").strip()
        if body.startswith("D"):
            body = body[1:].lstrip("-")
            if body.isdigit():
                nums.append(int(body))
    if not nums:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): the registry carries no D-NNNN id - the next free id "
                         "cannot be derived from an empty namespace (C16)")
    return "D-" + str(max(nums) + 1)


def _file_list(record: dict) -> list[str]:
    """Return the cited files as a list of strings - anything else is NOT a list and is reported as such."""
    files = record.get("files")
    return [str(f) for f in files] if isinstance(files, list) else []


def _bug_list(record: dict) -> list[str]:
    """Return the cited bugs as a list of strings - anything else is NOT a list and is reported as such."""
    bugs = record.get(MINT_BUGS_KEY)
    return [str(b) for b in bugs] if isinstance(bugs, list) else []


def _supersedes_list(record: dict) -> list[str]:
    """The in-force owners this record EXPLICITLY supersedes - a scalar or a list (D2104 carries one key)."""
    val = record.get(SUPERSEDES_KEY)
    if val is None:
        return []
    return [str(v) for v in val] if isinstance(val, list) else [str(val)]


def cited_path_excluded_prefixes() -> list[str]:
    """The path prefixes a `files:` citation may NOT name, read from the policy's ONE home (D-3329/C12).

    Declared rather than asked of git: this module is a PURE planner (a control drives it on fixtures that have no
    repository), so a subprocess would be both a new failure mode and a rule the fixture cannot reproduce.
    """
    document = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    block = document.get("cited_path") or {}
    return [str(prefix) for prefix in (block.get("excluded_prefixes") or [])]


def in_force_states() -> list[str]:
    """The states a citing site may REST on, read from the policy's ONE home (C12/D-2682), never re-typed."""
    return [str(s).strip().upper() for s in (graph_rules().get("in_force_states") or [])]


def lineage_problems(record: dict, decisions: list) -> list[str]:
    """Every way a mint would SELF-SABOTAGE the lineage: cite a bug an in-force decision already owns, without
    explicitly superseding that owner (the anti-self-sabotage rail).

    WHY. MEASURED 2026-10-28: mint_validate checked that a cited bug EXISTS and that the payload NAMES it, but
    never asked whether some LIVE decision already owns it - so a second in-force owner for one bug could be
    minted with no notice, and the register would then disagree with itself about who owns the bug (D-3034: two
    owners is the same fact claimed twice). The measured register carries many such multi-owner bugs (e.g. BUG-630
    is cited by 11 RATIFIED records); the defect is not that they exist, it is that a NEW one can be ADDED silently.
    The ONLY escape is EXPLICIT supersession: the new record names the in-force owner(s) it replaces in a
    `supersedes:` field, and each name must RESOLVE to a record (a link to nothing is silence, D-3034/D-3216).
    This clause is FORWARD-ONLY: it refuses the new record, it never rewrites the measured past.

    THE SECOND ESCAPE, AND WHY IT IS BETTER THAN A WIDENING (T-325 limb b, D-3291). Supersession was the only exit,
    so a record that merely ADDRESSED the same bug had to claim it REPLACED the owner: MEASURED, that is exactly how
    D-3261 acquired `supersedes: D-3146` - an ACTIVE, load-bearing record it shares nothing with but a BUG-263
    citation - and the claim was UNFALSIFIABLE, so nothing could ask whether it was true. The bookkeeping need now
    has its own word, `does_not_supersede:` (#graph.acknowledgement_field), and unlike the lie it replaces it is
    CHECKED: acknowledgement_problems requires every id it names to resolve, to be in force, and to actually own one
    of the citing record's bugs. An escape that can be falsified is an escape; an escape that cannot be is a hole.
    """
    problems: list[str] = []
    bugs = [b for b in _bug_list(record) if b.strip()]
    supersedes = {normalized_id({"id": s}) for s in _supersedes_list(record)}
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    for s in _supersedes_list(record):
        if normalized_id({"id": s}) not in index:
            problems.append(SUPERSEDES_KEY + " " + s + " names no record in this registry - a supersession link "
                            "that resolves to nothing answers 'what it replaced' with silence (D-3034/D-3216)")
    #: The NON-EDGE is checked before it is used as an escape: an acknowledgement that does not describe the
    #: register is not an escape at all, and it must be refused as a CLAIM rather than accepted as a permission.
    problems += acknowledgement_problems(record, decisions)
    acknowledged = {normalized_id({"id": s}) for s in acknowledgement_values(record)}
    force = in_force_states()
    owners: dict[str, list[str]] = {b: [] for b in bugs}
    for d in decisions:
        if not isinstance(d, dict):
            continue
        if str(d.get("state") or "").strip().upper() not in force:
            continue
        for b in _bug_list(d):
            if b in owners:
                owners[b].append(str(d.get("id")))
    for b in bugs:
        still = sorted({o for o in owners[b]
                        if normalized_id({"id": o}) not in supersedes
                        and normalized_id({"id": o}) not in acknowledged})
        if still:
            problems.append(b + " is already OWNED by in-force decision(s) " + ", ".join(still)
                            + " - a second in-force owner is the register disagreeing with itself; name the "
                            "owner(s) it replaces in `" + SUPERSEDES_KEY + ":` or ACKNOWLEDGE them in `"
                            + acknowledgement_field() + ":` (same bug, no replacement) - or do not mint a new "
                            "owner (anti-self-sabotage)")
    return problems


def mint_validate(record: dict, decisions: list, allow_gap: bool = False) -> list[str]:
    """Every reason a record may NOT be inserted - checked BEFORE a byte is written (D-2648/D-2649).

    allow_gap (BUG-989, D-3141): True ONLY on the declared `--restore-ids` route, which restores ids the LOG already
    names but the registry never minted (D-3134..D-3137). It relaxes the NEXT-FREE clause alone - a known,
    DECLARED gap is not a silent hole - while every other check (canonical state, no duplicate, bugs exist, files
    exist, no whole-payload clone) still runs. The default path is unchanged: forward-only, next-free enforced.
    """
    problems: list[str] = []
    if not isinstance(record, dict):
        return ["the minted record is " + type(record).__name__ + ", not a mapping"]
    missing = [k for k in MINT_REQUIRED if not str(record.get(k) or "").strip()]
    if missing:
        problems.append("missing required key(s) " + str(missing) + " - the census and the id namespace depend on "
                        "them, so an incomplete record would be counted while saying nothing")
        return problems
    canonical_state(record)   # FAIL CLOSED on a non-canonical state (BUG-483) rather than miscount it
    norm = normalized_id(record)
    same = [str(d.get("id")) for d in decisions if normalized_id(d) == norm]
    if same:
        problems.append(record.get("id") + " is already minted as " + ", ".join(same)
                        + " - a registry that can hold one id twice cannot answer what is decided (C21)")
    if "status" in record:
        problems.append("carries a legacy `status:` key alongside `state:` - one fact in two places (BUG-483)")
    # D-2660 CLAUSE 1 - the id is the NEXT FREE id. A namespace is extended, never sampled: a skipped id is a hole
    # that cannot be told apart from a record somebody removed (C21), and BUG-550 was found by reading ids in order.
    # Relaxed ONLY on the declared --restore-ids route (BUG-989): the ids being restored are ALREADY named in the log,
    # so the gap is a KNOWN omission, not a silent hole - and the authorising decision (D-3141) records it as such.
    if not allow_gap:
        expected = next_free_decision_id(decisions)
        if normalized_id(record) != normalized_id({"id": expected}):
            problems.append("id " + str(record.get("id")) + " is not the next FREE id (" + expected + ") - the mint "
                            "APPENDS, so an id that skips one is a hole indistinguishable from a deleted record "
                            "(D-2660); use --restore-ids only to restore an id the log already names")
    # CLAUSE 2 - the bugs it names EXIST in the register, and its own payload NAMES at least one of them. A record
    # whose payload names a bug it does not cite IS the BUG-550 signature (D-2659 carried BUG-542's rationale).
    bugs = _bug_list(record)
    if not [b for b in bugs if b.strip()]:
        problems.append("names no `bugs:` list - a decision that fixes nothing cannot be joined to the register "
                        "(D-2660)")
    else:
        known = bug_register_ids()
        unknown = [b for b in bugs if b not in known]
        if unknown:
            problems.append("cites bug(s) that are NOT in the register: " + ", ".join(unknown)
                            + " - register the bug BEFORE the decision that cites it, or the citation names nothing "
                            "(D-2660)")
        payload = payload_text(record)
        if payload and not any(b in payload for b in bugs):
            problems.append("its payload names NONE of its own bugs " + str(bugs) + " - the tell of a CLONED record "
                            "(BUG-550); a decision must say what it fixes")
    # CLAUSE 3 - every cited FILE exists, and `files` is a LIST. A comma-joined blob is one path that exists
    # nowhere: MEASURED on 1 of the 790 records on disk, which is why the rule is forward-only.
    files = _file_list(record)
    if not files:
        problems.append("names no `files:` list - a decision with no artifact cannot be joined to the tree (D-2660)")
    else:
        absent = [f for f in files if not Path(f).expanduser().exists()]
        if absent:
            problems.append("cites file(s) that do NOT exist: " + ", ".join(absent)
                            + " - a citation is a claim about the tree at the MOMENT OF MINT (D-2660)")
        # CLAUSE 3b - and a cited path the repository's own ignore rules EXCLUDE is not a citation a later reader
        # can open (D-3329, BUG-1269). MEASURED 2026-11-05: a record cited two `temp/` paths, they existed at the
        # moment of mint, CLAUSE 3 passed, and every later reader would have found nothing. The exclusion list is
        # declared in the policy, never derived from git, because this is a PURE planner (C12/C21).
        shadowed = [f for f in files
                    if any(f.replace(chr(92), "/").startswith(prefix) for prefix in cited_path_excluded_prefixes())]
        if shadowed:
            problems.append("cites path(s) the repository does NOT carry (" + ", ".join(shadowed)
                            + ") - an ignored prefix is a citation nobody else can open: move the instrument and the "
                              "receipt to a permanent home (D-3329)")
    # CLAUSE 4 - a WHOLE-PAYLOAD CLONE of a record already on disk is REFUSED. Same files AND same bugs AND the
    # same payload opening is not a coincidence: it is BUG-550, where a cloned record named the wrong module and
    # the wrong bug while EVERY rail stayed green, because no rail read two fields of one record together.
    mine = (sorted(files), sorted(bugs), payload_text(record)[:MINT_CLONE_PREFIX])
    for other in decisions:
        theirs = (sorted(_file_list(other)), sorted(_bug_list(other)),
                  payload_text(other)[:MINT_CLONE_PREFIX])
        if mine[2] and mine == theirs:
            problems.append("is a WHOLE-PAYLOAD CLONE of " + str(other.get("id")) + " (same files, same bugs, same "
                            "payload opening) - that is the BUG-550 signature, not a coincidence (D-2660)")
            break
    # CLAUSE 5 - LINEAGE. A bug may be OWNED by at most ONE in-force decision at a time; a mint that cites a bug
    # an in-force decision already owns is the register disagreeing with itself, unless it EXPLICITLY supersedes
    # that owner (a `supersedes:` field naming it, which must resolve). Checked LAST so the other clauses' defects
    # are reported first and a lineage refusal is never masked by an earlier one.
    problems += lineage_problems(record, decisions)
    # CLAUSE 6 - ITS OWN CITATIONS RESOLVE. The register may not ACCEPT prose its own FATAL rail will reject:
    # MEASURED 2026-11-02, D-3285's payload typed a possessive without its apostrophe and the citation join read a
    # token naming no record, while #citation is owner-ruled fatal and no route could repair published prose
    # (BUG-1184/C27). Prevention belongs where the bytes enter, and the check is the RAIL'S OWN READER - never a
    # second copy of the grammar, which is the drift this clause would otherwise become (C12).
    problems += citation_self_problems(record, decisions)
    # CLAUSE 7 - THE RESEARCH REFERENCES IT RESTS ON RESOLVE (D-3324). A decision's prose may quote a web source only
    # by naming `ref:<16 hex>`, and `research_refs:` is the field that makes that checkable. The clause is
    # FORWARD-ONLY BY CONSTRUCTION (a record with no such field is untouched), and the reading is asked of the
    # DOOR'S OWN READER (`research_ref.ref_problems`) so the writer of a ref and the gate that accepts a citation of
    # it can never disagree - the C12 rule clause 6 already follows for citations.
    problems += research_ref_problems(record)
    return problems


def research_ref_problems(record: dict) -> list[str]:
    """Every `research_refs:` entry that does not resolve to stored bytes (D-3324).

    WHY THIS IS A CLAUSE AND NOT ADVICE. Every other register in this repository joins a claim to bytes: a cited
    file must exist at the moment of mint, a route must join an open item, a bug must be in the register before a
    decision may cite it. Market-research prose was the ONE place a URL could be typed from memory - and a typed URL
    is indistinguishable from an invented one, to the reader AND to the model that produced it. So a decision that
    rests on an external source names a ref, and a ref is 16 hex characters of the sha256 of bytes this repository
    HOLDS. Nothing else is checkable, which is the whole point: verifiability is not a property of a good citation,
    it is a property of the STORE the citation points at.
    """
    refs = record.get("research_refs")
    if refs is None:
        return []
    from lib.research_refs import (  # the PURE reader the door also imports (C12: one home)
        ref_problems,
    )
    return ["research_refs: " + problem for problem in ref_problems(refs)]


def amendment_ref_problems(pre_record: dict | None, post_record: dict | None) -> list[str]:
    """An AMENDMENT may not CREATE a citation that does not resolve (D-3326, the CLAUSE-7 mirror).

    WHY THIS EXISTS, and why it is DELTA-shaped rather than absolute. MEASURED 2026-11-05: CLAUSE 7 guards `--mint`
    only, so `--amend` - the one route that can rewrite a published record's `research_refs:` - could put any
    16-hex string there, and the sitting that closed the evidence hole USED THAT ROUTE to repair a record whose
    own citations had been orphaned (D-3324 amended under D-3325). A flat "every ref must resolve" clause would
    have REFUSED THE REPAIR, which is the dead end D-3273 clause 3 forbids: a fatal rail whose subject cannot be
    repaired. So the rule is the one the mint cannot state - an amendment may not introduce a citation that is
    wrong, and it MAY remove or replace one that already was. The pre-image is the licence for the post-image.
    """
    before = set(research_ref_problems(pre_record or {}))
    return [problem for problem in research_ref_problems(post_record or {}) if problem not in before]


def unresolved_decision_citations(payload: dict, allowed_ids: list[str]) -> list[str]:
    """Every D-token `payload` cites that resolves to NO minted record - asked of ANY payload (BUG-1184, BUG-1504).

    ONE READER, TWO INFLOWS. A decision record enters the register through this module's gate (CLAUSE 6); a task
    row enters the task register through `scripts/task_register.py`, which until BUG-1504 resolved NOTHING - so a
    row could be born citing a decision that named no record, in a cell (`source`) the task register can never
    amend. The grammar, the allowed ids and the subject are READ from config/decisions_policy.yaml#citation - the
    ONE home check_decision_membership.py reads - and the verdict is asked of `citation_problems` ITSELF, so no
    caller can hold a second opinion about what a citation is (C12/D-2646). The payload need not be a decision
    record: the walk is over its string values, so a task row is judged by exactly the same law.

    Args:
        payload: the mapping whose cited ids are resolved (a record or a task row).
        allowed_ids: ids that resolve BY DECLARATION - every already-minted id, plus the policy's sentinel class.

    Returns:
        One line per unresolved citation; empty when every D-token the payload carries names a record.
    """
    from check_decision_membership import citation_problems  # the rail's own reader (C12: one home)

    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    block = dict(policy.get("citation") or {})
    if not block.get("pattern"):
        return [POLICY_YAML.relative_to(ROOT).as_posix() + "#citation.pattern is not declared - the gate cannot "
                        "ask the rail's own question without its grammar (C12)"]
    #: EVERY already-minted id is an ALLOWED id for this one question: the gate asks "does THIS payload cite an id
    #: that resolves?", never "is the register clean?" - the second question is the rail's, and asking it here
    #: would make every write refuse while any earlier row carried a defect (two readers, two jobs - D-3518).
    block["allow_ids"] = [str(a) for a in (block.get("allow_ids") or [])]
    block["allow_ids"] += [str(i) for i in allowed_ids if str(i).strip()]
    return citation_problems([payload], block)


def citation_self_problems(record: dict, decisions: list) -> list[str]:
    """CLAUSE 6's verdict on ONE record: the D-tokens in its own payload, resolved against the minted ids.

    WHY THE GATE AND NOT ONLY THE RAIL. #citation is FATAL, so a record whose prose names an id that does not
    exist makes the repository red from the moment it is minted; before 2026-11-02 there was also no route to
    repair a published record's prose, so the fatal rail was a dead end (C27).

    NOT A SECOND RULE. The question is asked of `unresolved_decision_citations` (one reader, shared with the task
    register's birth gate since BUG-1504); this function only assembles the allow-list a DECISION record needs -
    the already-minted ids plus the record's own id, which a record may cite.
    """
    allowed = [str(r.get("id")) for r in decisions if isinstance(r, dict) and r.get("id")]
    allowed.append(str(record.get("id") or ""))
    return [p + " - minting it would make the register fail its own fatal citation rail from the FIRST byte "
                "(BUG-1184/C27): correct the token, or mint the record it names"
            for p in unresolved_decision_citations(record, allowed)]


def arrival_problems(total_before: int, decisions_after: list, minted_ids: list[str]) -> list[str]:
    """BUG-587 (D-2690): every minted id must be a TOP-LEVEL record, and the count must move by the mint size.

    WHY. MEASURED 2026-09-27: a hand-rolled append of ONE record to config/decisions.yaml added 32 lines and
    deleted none - and the census did NOT move (819 records, last D-2688). A record's files: items emit at indent
    2, the SAME column a record's own '- id:' marker takes when a writer re-indents the dumped block, so the new
    record parsed as ONE MORE ENTRY of the PREVIOUS record's files: list. The file LOADED, every rail stayed
    GREEN, and the decision was INVISIBLE. The write path validated the record BEFORE the write and re-derived
    the registry SHAPE after it - but nothing ever asked whether the mint ARRIVED. That is the BUG-492 class
    aimed at the registry: a write that cannot be SEEN to fail.

    Checked on the WOULD-BE bytes BEFORE the write, so a record that would be absorbed is REFUSED rather than
    landed invisibly, and again on the bytes ON DISK after it.
    """
    problems: list[str] = []
    expected = total_before + len(minted_ids)
    if len(decisions_after) != expected:
        problems.append("the registry holds " + str(len(decisions_after)) + " record(s) after the write, expected "
                        + str(expected) + " (" + str(total_before) + " before + " + str(len(minted_ids))
                        + " minted) - a mint that moves the count by anything else did NOT arrive (BUG-587)")
    top = top_level_ids(decisions_after)
    for minted in minted_ids:
        norm = normalized_id({"id": minted})
        hits = [t for t in top if t == norm]
        if not hits:
            problems.append(str(minted) + ": the minted id is NOT a TOP-LEVEL record after the write - the record "
                            "was ABSORBED into another record's list (its bytes are in the file, the file parses, "
                            "and the decision is invisible; MEASURED 2026-09-27, BUG-587)")
        elif len(hits) > 1:
            problems.append(str(minted) + ": appears " + str(len(hits)) + " time(s) as a TOP-LEVEL record, expected "
                            "exactly once - a registry that can hold one id twice cannot answer what is decided")
    return problems
