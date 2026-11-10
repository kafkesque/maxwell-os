"""The SUPERSESSION GRAPH as the policy declares it, and the ONE route that moves a record along it
(--set-state, D-2645/D-2646).

WHY THE ROUTE AND THE GRAPH ARE ONE FILE. `--set-state` is the only act that moves a record along the graph, and
every rule it applies - which field names a successor, which state a superseded record carries, which
transitions are permitted - is declared in config/decisions_policy.yaml#graph and READ here, never restated
(C12). Two other readers consume the same rules: the mint gate's lineage clause refuses a lineage that does not
resolve (D-2660), and the controls ask the same functions. Splitting the route away from the graph was tried and
REFUSED by the deep reviewer (2026-11-02, INSUFFICIENT): an orchestrator whose helpers live in another file
cannot be judged from the file alone, and "the helpers are fine" is not a verdict. Keeping them together is what
makes the file SELF-CONTAINED, so a reviewer can see the whole claim at once - which is the entire point of the
T-221 split (BUG-1185).

WHAT IT DOES NOT DO. It returns a plan (the new registry text) and every reason the plan must be refused; it
never writes. The caller in `scripts/recompute_decision_summary.py` re-parses the plan, proves that exactly the
declared cells moved, and writes it through `write_guard` with the writer name DERIVED from that file's own path.
"""

from __future__ import annotations

import yaml

from .constants import ID_LINE_RE, POLICY_YAML, ROOT, STATES, SUPERSEDOR_FLAG
from .vocabulary import normalized_id, policy_states


def graph_rules() -> dict:
    """config/decisions_policy.yaml#graph - the ONE home of the supersession vocabulary (C12/D-2642).

    Read, never re-typed: this module already refuses to hold a second copy of a STATE vocabulary (policy_states),
    and BUG-1099 is what a writer and a reader holding two halves of one fact on their own terms costs - the writer
    moved a state, the reader demanded a link, and nothing joined the two.
    """
    return dict((yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}).get("graph") or {})


def successor_field() -> str:
    """The field a retirement names its replacement in, read from the policy (D-2642/D-3216)."""
    return str(graph_rules().get("successor_field") or "superseded_by")


def supersession_state() -> str:
    """The state word whose transitions MUST carry a successor, read from the policy (BUG-1099/D-3216)."""
    return str(graph_rules().get("supersession_state") or "SUPERSEDED").strip().upper()


def acknowledgement_field() -> str:
    """The field a record ACKNOWLEDGES an existing owner in - the NON-EDGE, read from the same one home (T-325).

    WHY IT EXISTS AT ALL (D-3291). A record citing a bug an in-force decision already owns must declare its
    relation to that owner. With `supersedes:` as the only exit, a record that merely ADDRESSED the same bug had to
    claim it REPLACED the owner - MEASURED: that is how D-3261 acquired a false edge to D-3146, an ACTIVE and
    load-bearing record it shares only a BUG-263 citation with. The escape was also UNFALSIFIABLE: no rule could ask
    whether the succession was true. This field says "same bug, no replacement", and it can be FALSIFIED - see
    acknowledgement_problems, which requires every id it names to RESOLVE, to be IN FORCE and to OWN one of the
    citing record's bugs.
    """
    return str(graph_rules().get("acknowledgement_field") or "does_not_supersede").strip()


def acknowledgement_values(record: dict) -> list[str]:
    """The ids a record ACKNOWLEDGES - a scalar or a list, like every other relational cell in this register."""
    value = record.get(acknowledgement_field())
    if value is None:
        return []
    return [str(v) for v in _as_list(value) if str(v).strip()]


def _as_list(value: object) -> list:
    """A relational cell as a list: a scalar is one entry, an absent cell is none (the register carries both)."""
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def bug_tokens(record: dict) -> set[str]:
    """The bug ids a record cites, normalised to a SET so two records can be asked what they have in common."""
    return {str(b).strip() for b in _as_list(record.get("bugs")) if str(b).strip()}


def acknowledgement_problems(record: dict, decisions: list) -> list[str]:
    """Every reason an acknowledgement does not describe the register - the rule that makes the escape FALSIFIABLE.

    AN ESCAPE THAT CANNOT BE CHECKED IS A LOOPHOLE. The field exists so a mint never has to claim a supersession it
    does not mean (T-325 limb b), and a field that accepts any name would be a worse escape than the lie it
    replaced: any record could neutralise the ownership rule by naming anything. Four facts are therefore required,
    each of them decidable from the register alone:
      (i)   the named id RESOLVES - an acknowledgement of nothing is a sentence (D-405/D-3216);
      (ii)  the named record is IN FORCE - acknowledging a retired record acknowledges no owner;
      (iii) it OWNS one of the citing record's bugs - this is the whole point: the two records must actually be
            connected by a shared bug, or the acknowledgement describes a relation the register does not carry;
      (iv)  it is NOT also named in `supersedes:` - one relation per pair. Replacing AND not-replacing the same
            record is the register contradicting itself in two cells, which is what D-3034 forbids.
    """
    problems: list[str] = []
    field = acknowledgement_field()
    names = acknowledgement_values(record)
    if not names:
        return problems
    mine = bug_tokens(record)
    force = {str(s).strip().upper() for s in (graph_rules().get("in_force_states") or [])}
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    own = normalized_id(record)
    replaced = {normalized_id({"id": str(s)}) for s in _as_list(record.get("supersedes"))}
    for name in names:
        token = normalized_id({"id": name})
        target = index.get(token)
        if target is None:
            problems.append(field + " " + str(name) + " names no record in this registry - an acknowledgement that "
                            "resolves to nothing answers 'who else owns this bug' with silence (D-405)")
            continue
        if token == own:
            problems.append(field + " " + str(name) + " names its OWN record - a record cannot acknowledge itself "
                            "as an owner of the bug it carries")
            continue
        if str(target.get("state") or "").strip().upper() not in force:
            problems.append(field + " " + str(name) + " is " + str(target.get("state") or "stateless") + ", which "
                            "is not an in-force state - acknowledging a retired record acknowledges no owner")
            continue
        theirs = bug_tokens(target)
        shared = sorted(mine & theirs)
        if not shared:
            problems.append(field + " " + str(name) + " shares NO bug with this record (it owns "
                            + (", ".join(sorted(theirs)) or "nothing") + ") - an acknowledgement of an unrelated "
                            "decision is the same bookkeeping claim it was invented to replace, in the other "
                            "direction (D-3291)")
            continue
        if token in replaced:
            problems.append(field + " " + str(name) + " is ALSO named in `supersedes:` - one relation per pair: "
                            "replacing and not-replacing the same record is the register contradicting itself in "
                            "two cells (D-3034)")
    return problems


def successor_problems(decisions: list, target: str, state: str, successor: str) -> list:
    """Every reason a supersession LINK may not be written - asked BEFORE the state cell moves (D-3216/BUG-1099).

    Five clauses, each one a way a retirement can lie: the state that carries a link must carry one (a SUPERSEDED
    record naming no successor IS BUG-1099, and no later act can supply it); no other state may carry a link (a
    field no reader consults is a declaration with no referent, D-3034); the successor must EXIST (a link to
    nothing answers "what replaced it" with silence); it must not be the record itself (a self-link is a chain that
    goes nowhere); and it must not silently REPLACE a link already written (one supersession, one successor - a
    second link makes the first false without saying so).
    """
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    key = normalized_id({"id": target})
    record = index.get(key) or {}
    field = successor_field()
    want = str(state).strip().upper()
    link = str(successor or "").strip()
    if want == supersession_state():
        if not link:
            return [target + ": a transition to " + want + " must CARRY its successor (" + SUPERSEDOR_FLAG
                    + " <D-id>) - a retirement that names no replacement is the BUG-1099 defect, and an "
                    "append_only registry has no later act that could supply one (D-3216)"]
    elif link:
        return [SUPERSEDOR_FLAG + " is the SUPERSESSION link and " + target + " moves to " + want + ", a state "
                "that reads no successor - a link no state consults is a declaration with no referent (D-3034)"]
    else:
        return []
    successor_key = normalized_id({"id": link})
    if successor_key not in index:
        return [target + ": the successor " + link + " names no record in this registry - a link that resolves to "
                "nothing answers 'what replaced it' with silence (D-3034/D-3216)"]
    if successor_key == key:
        return [target + ": the successor is the record itself - a supersession pointing at its own subject is a "
                "chain that goes nowhere (D-3216)"]
    current = str(record.get(field) or "").strip()
    if current and normalized_id({"id": current}) != successor_key:
        return [target + ": already carries " + field + " " + current + " and this transition would write "
                + str(index[successor_key].get("id")) + " - one supersession, one successor; a second link makes "
                "the first false without saying so (D-3216)"]
    return []


def link_only_repair(record: dict, state: str, successor: str) -> bool:
    """True when a transition moves NO state word but writes the MISSING successor (D-3216 legacy discharge).

    MEASURED 2026-10-28 while building this route: D-3170 and D-3171 already READ the supersession state, so the
    "a transition that moves nothing is a stale declaration (D-405)" clause would refuse the only two records this
    fix exists to repair - the defect would be prevented for the future and left unrepairable in the past. It is
    NOT a transition that moves nothing: the LINK is what moves, and it is the cell the reader was missing.
    """
    want = str(state).strip().upper()
    if want != supersession_state() or not str(successor or "").strip():
        return False
    return (str(record.get("state") or "").strip().upper() == want
            and not str(record.get(successor_field()) or "").strip())


def state_target_problems(decisions: list, target: str, state: str, successor: str = "") -> list:
    """Every reason a requested STATE TRANSITION may not be made - asked of the RECORD before a byte moves.

    Four clauses, each one a defect this registry has carried: the record must exist (a transition of nothing is
    a sentence); the requested state must be in the canonical vocabulary (an undeclared state word is the BUG-483
    defect); the state must actually CHANGE - unless the one cell being written is the missing successor link
    (D-3216, link_only_repair) - (a transition that moves nothing is a stale declaration, D-405); and the new value
    must be a state some reader CLASSIFIES, so it cannot enter the register silently (D-2645).
    """
    problems: list = []
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    record = index.get(normalized_id({"id": target}))
    if record is None:
        return [target + ": no record carries that id - a transition of nothing cannot be ordered (D-405)"]
    want = str(state).strip().upper()
    if want not in STATES:
        return [want + " is not in the declared state vocabulary - an undeclared state word would be counted "
                       "while saying nothing (BUG-483/C12)"]
    now = str(record.get("state") or "").strip()
    if now == want and not link_only_repair(record, want, successor):
        problems.append(target + ": already reads " + want + " - a transition that moves nothing is a stale "
                        "declaration, and a stale declaration is a fault (D-405)")
    classified = policy_states("graph") + policy_states("whole")
    if classified and want not in classified:
        problems.append(want + " is classified by neither graph.in_force_states nor not_in_force_states in "
                        + POLICY_YAML.relative_to(ROOT).as_posix() + " - a state no reader classifies cannot "
                        "enter the register silently (D-2645/BUG-483)")
    return problems


def set_state_plan(text: str, target: str, state: str, successor: str = "") -> tuple:
    """Return (would-be registry text, problems): ONE transition, its DECLARED cells, replaced by BYTE SPLICE.

    THE DIFF IS THE PROOF, the same reasoning as the canonicalisation route: re-emitting the registry would make
    every line a new byte, while the only write an append_only artifact tolerates is one whose touched cells can
    be COUNTED. A transition now moves TWO cells of ONE record when it carries a successor (D-3216/BUG-1099) and
    one when it does not, so this plan proves the same facts as before, plus one: exactly ONE line is REPLACED and
    at most ONE line is INSERTED; the registry ID SET did not move; NO other record changed by any key; NO key of
    the target moved outside the declared cells ({state} or {state, <successor field>}); and the record PARSES BACK
    carrying the successor it was given, and a SUPERSEDED record always reads one. A cell this route cannot read
    is still a cell it refuses to rewrite (C16).
    """
    data = yaml.safe_load(text) or {}
    decisions = [r for r in (data.get("decisions") or []) if isinstance(r, dict)]
    want = str(state).strip().upper()
    problems = state_target_problems(decisions, target, want, successor)
    if problems:
        return text, problems
    problems = successor_problems(decisions, target, want, successor)
    if problems:
        return text, problems
    field = successor_field()
    key = normalized_id({"id": target})
    index = {normalized_id(r): r for r in decisions}
    link = str(successor or "").strip()
    link_key = normalized_id({"id": link}) if link else ""
    link_id = str(index[link_key].get("id")).strip() if link_key in index else ""
    #: A record that ALREADY carries the very successor it is being given must not be handed a second copy of it:
    #: the state cell still moves, the link does not (C21 - one fact, one place, however often the act is replayed).
    insert = bool(link_key) and normalized_id({"id": str(index[key].get(field) or "")}) != link_key
    lines = text.split(chr(10))
    starts = [i for i, ln in enumerate(lines) if ln.startswith("- id: ")]
    block = None
    for at, start in enumerate(starts):
        end = starts[at + 1] if at + 1 < len(starts) else len(lines)
        match = ID_LINE_RE.match(lines[start])
        if match and normalized_id({"id": match.group(1)}) == key:
            block = (start, end)
            break
    if block is None:
        return text, [target + ": whose bare record block this route cannot locate - refusing rather than "
                               "rewriting a cell by guesswork (C16)"]
    cells = [i for i in range(block[0], block[1]) if lines[i].startswith("  state: ")]
    if len(cells) != 1:
        return text, [target + ": carries " + str(len(cells)) + " state cell(s) at record indent - this route "
                       "replaces exactly one cell (C16)"]
    cell = cells[0]
    try:
        raw = yaml.safe_load(lines[cell][len("  state: "):].strip())
    except yaml.YAMLError as exc:
        return text, [target + ": the state cell does not parse (" + type(exc).__name__ + ") (C16)"]
    if str(raw) != str(index[key].get("state")):
        return text, [target + ": the state line parses to " + repr(raw) + " but the record reads "
                      + repr(index[key].get("state")) + " - refusing to rewrite a cell that does not match the "
                      "record (C16)"]
    if insert:
        # ONE line REPLACED, ONE line INSERTED, and the two untouched regions compared as REGIONS rather than by a
        # zip that a shift would silently re-align (which is how a moved line hides from a diff). The state cell is
        # rewritten in every case and must CHANGE exactly when the transition declared a state change - so the
        # LINK-ONLY repair (an already-SUPERSEDED record given its missing successor, D-3216) is distinguishable
        # from a splice that quietly failed to move the state.
        out = lines[:cell] + ["  state: " + want, "  " + field + ": " + link_id] + lines[cell + 1:]
        state_changed = out[cell] != lines[cell]
        if (len(out) != len(lines) + 1 or out[:cell] != lines[:cell] or out[cell + 2:] != lines[cell + 1:]
                or state_changed != (str(raw).strip().upper() != want)):
            return text, ["the splice did not move exactly one REPLACED cell and one INSERTED link line, in the "
                          "one record it declared - an edit that changes a line it did not declare is not a "
                          "transition (C16)"]
    else:
        out = list(lines)
        out[cell] = "  state: " + want
        touched = sum(1 for a, b in zip(lines, out, strict=False) if a != b)
        if len(out) != len(lines) or touched != 1:
            return text, ["the splice moved " + str(touched) + " line(s), not the ONE named cell - an edit that "
                          "changes a line it did not declare is not a transition (C16)"]
    new_text = chr(10).join(out)
    post = [r for r in ((yaml.safe_load(new_text) or {}).get("decisions") or []) if isinstance(r, dict)]
    pre_index = {normalized_id(r): r for r in decisions}
    post_index = {normalized_id(r): r for r in post}
    if set(pre_index) != set(post_index):
        return text, ["the splice moved the registry ID SET - a transition may touch a state, never a record (C21)"]
    declared_cells = {"state", field} if insert else {"state"}
    for ident in sorted(post_index):
        if ident == key:
            before = {k: v for k, v in pre_index[ident].items() if k not in declared_cells}
            after = {k: v for k, v in post_index[ident].items() if k not in declared_cells}
            moved = ("the splice moved a key OTHER than the declared cells " + str(sorted(declared_cells))
                     + " - a transition edits its own governed values and nothing else (D-2655/D-3216)")
        else:
            before, after = pre_index[ident], post_index[ident]
            moved = ("the splice moved a key of a record it did NOT declare - a transition edits one record "
                     "(D-2655)")
        if before != after:
            return text, [ident + ": " + moved]
    if str(post_index[key].get("state")) != want:
        return text, [target + ": the splice did not produce " + want + " - a route that cannot reach its own "
                               "declared postcondition is not a route (C16)"]
    if want == supersession_state() and not str(post_index[key].get(field) or "").strip():
        return text, [target + ": the splice produced " + want + " with no " + field + " - the exact defect this "
                               "route exists to make impossible (BUG-1099/D-3216)"]
    if insert and normalized_id({"id": str(post_index[key].get(field) or "")}) != link_key:
        return text, [target + ": the record does not read back the successor this plan was given (" + link_id
                      + ") - a write that cannot be read back is not a write (C16)"]
    return new_text, []


def acknowledgement_prune_plan(text: str, decisions: list) -> tuple:
    """Return (would-be registry text, removals, problems): drop ONLY the acknowledgements the register calls illegal.

    WHY THIS EXISTS (BUG-1371). `does_not_supersede:` is a CHECKED claim (R7/D-3291): every id it names must resolve,
    be in force, and OWN one of the citing record's bugs. MEASURED 2026-11-10: 15 entries across 8 records violated
    that and could not be repaired by any route in the tree - `route_mint` refuses an existing id, `--set-state` moves
    a state and nothing else, `--amend` demands a licence that SPEAKS its target and no record speaks these - and the
    registry is append_only, so the defect could only be described and not removed. A rule whose remedy does not exist
    is a rule the register cannot obey, which is the shape D-3034 called a declaration without a consumer.

    WHAT IT WILL NOT DO. It never re-argues ownership and never edits a `bugs` or `supersedes` cell: an entry is
    removed ONLY when the register's own reader (`acknowledgement_problems`, the same function the mint door and the
    rail call) reports a problem for THAT name. A legal acknowledgement is preserved byte for byte, a cell that keeps
    some names keeps them in their original order, and a run with nothing illegal returns the text UNCHANGED - so a
    second run is silent, and a prune cannot churn the register it repairs.

    THE DIFF IS THE PROOF, exactly as in `set_state_plan` - but here the footprint is variable, so the proof is
    structural as well as positional: the record ID set does not move, the total is unchanged, NO record other than a
    declared one changes by ANY key, each declared record differs in the ONE field this route owns, and each surviving
    cell parses back as exactly the names that were kept.

    Args:
        text: the registry's full text.
        decisions: the parsed records, in file order (the caller reads them once, so this plan cannot disagree with
            the document it was handed).

    Returns:
        (new registry text or the input unchanged, removals as "<record>: <name>" strings, problems). A cell this route
        cannot read is a problem, never a silent skip (C16).
    """
    problems: list[str] = []
    field = acknowledgement_field()
    removals: list[str] = []
    plans: dict[str, list[str]] = {}
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    for record in decisions:
        if not isinstance(record, dict):
            continue
        names = acknowledgement_values(record)
        if not names:
            continue
        keep = [n for n in names if not acknowledgement_problems({**record, field: [n]}, decisions)]
        if len(keep) == len(names):
            continue
        ident = str(record.get("id"))
        plans[ident] = keep
        removals.extend(ident + ": " + n for n in names if n not in keep)
    if not plans:
        return text, [], problems

    lines = text.split(chr(10))
    starts = [i for i, ln in enumerate(lines) if ln.startswith("- id: ")]
    blocks = {}
    for at, start in enumerate(starts):
        end = starts[at + 1] if at + 1 < len(starts) else len(lines)
        match = ID_LINE_RE.match(lines[start])
        if match:
            blocks[normalized_id({"id": match.group(1)})] = (start, end)
    #: EVERY splice is computed against the ORIGINAL indices and applied BACK TO FRONT. Applying them in record order
    #: was tried first and it CORRUPTED the document: `out` shrinks as cells are removed, so the second record's
    #: indices addressed a line that had already moved, and the first live run failed to parse at the record it had
    #: just edited. Edits are (start, stop, replacement) against `lines`, so ordering cannot matter.
    edits: list[tuple[int, int, list[str]]] = []
    for ident, keep in plans.items():
        expected = acknowledgement_values(index[normalized_id({"id": ident})])
        block = blocks.get(normalized_id({"id": ident}))
        if block is None:
            problems.append(ident + ": whose bare record block this route cannot locate - refusing rather than "
                                   "rewriting a cell by guesswork (C16)")
            continue
        head = "  " + field + ":"
        cells = [i for i in range(block[0], block[1]) if lines[i].startswith(head)]
        if len(cells) != 1:
            problems.append(ident + ": carries " + str(len(cells)) + " " + field + " cell(s) at record indent - "
                                   "this route rewrites exactly one (C16)")
            continue
        cell = cells[0]
        inline = lines[cell][len(head):].strip()
        if inline:
            problems.append(ident + ": carries an INLINE " + field + " cell (" + inline + ") - this route rewrites "
                                   "the BLOCK form the register renders, and will not guess at a shape it has not "
                                   "measured (C16)")
            continue
        items: list[str] = []
        cursor = cell + 1
        while cursor < block[1] and lines[cursor].startswith("  - "):
            items.append(lines[cursor])
            cursor += 1
        if len(items) != len(expected):
            problems.append(ident + ": renders " + str(len(items)) + " acknowledgement item line(s) for "
                            + str(len(expected)) + " declared value(s) - refusing to rewrite a cell that does not "
                            "match the record (C16)")
            continue
        kept_lines = [ln for ln in items if str(yaml.safe_load(ln[len("  - "):].strip())) in keep]
        edits.append((cell, cursor, (["  " + field + ":"] + kept_lines) if keep else []))
    if problems:
        return text, [], problems
    out = list(lines)
    for start_at, stop_at, replacement in sorted(edits, reverse=True):
        out[start_at:stop_at] = replacement
    new_text = chr(10).join(out)

    post = [r for r in ((yaml.safe_load(new_text) or {}).get("decisions") or []) if isinstance(r, dict)]
    pre_index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    post_index = {normalized_id(r): r for r in post}
    if set(pre_index) != set(post_index):
        return text, [], ["the splice moved the record ID SET - a prune edits cells and never membership (C16)"]
    planned = {normalized_id({"id": k}) for k in plans}
    for ident in pre_index:
        before, after = pre_index[ident], post_index[ident]
        if ident in planned:
            name = str(before.get("id"))
            if after.get(field) != (plans[name] or None):
                return text, [], [name + ": the splice did not read back the acknowledgements it kept "
                                          + str(plans[name]) + " (C16)"]
            untouched = {k: v for k, v in before.items() if k != field}
            if untouched != {k: v for k, v in after.items() if k != field}:
                return text, [], [name + ": the splice moved a key OTHER than " + field + " - a prune edits its own "
                                         "governed field and nothing else (D-2655)"]
            continue
        if before != after:
            return text, [], [str(before.get("id")) + ": the splice moved a record it did NOT declare - a prune "
                                                      "edits exactly the records it reports (D-2655)"]
    return new_text, removals, []
