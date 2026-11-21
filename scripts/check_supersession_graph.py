#!/usr/bin/env python3
"""The SUPERSESSION GRAPH is TOTAL, TYPED and ACYCLIC - or this rail names the edge that is not.

WHY (BUG-1189, D-3289, T-324's fourth line). The register was append-only in the only sense that mattered least:
records could be buried and the burial left unrecorded for as long as the register existed, and the field that is
supposed to say "this replaced that" was doing TWO jobs with FIVE different meanings. MEASURED 2026-11-02: of the
nine `supersedes:` uses, four carried decision ids and FIVE carried English prose describing a PRACTICE; of the
twenty SUPERSEDED records, eleven named no successor and said nothing about it. Nothing failed, because no rail
read the graph for CLOSURE - `gov_sync` reports the partials as notes, and `lineage_problems` validates the field
only at MINT time, so a prose entry or a dead end that predates the gate is invisible forever.

WHY THIS IS CHECKABLE AND A CONFLICT DETECTOR IS NOT. "Does this decision conflict with that one" is undecidable
from the register (a post-hoc join on `files:` yields 37,574 unlinked in-force pairs across 397 files). Every rule
below is a PROPERTY OF THE EDGE - it either resolves, or it does not; it either forms a cycle, or it does not. That
is why the prevention can live in a rail instead of in a reviewer's attention (D-3289).

THE RULES, each one decidable:
  R1 TYPED      every `supersedes:` value is a decision ID. Prose belongs in `supersedes_note:`, because a field
                that accepts both cannot be read by a machine and a reader cannot tell which they are looking at.
  R2 RESOLVES   every target of `supersedes:`/`superseded_by:`/`clause_superseded_by:` names a record, under
                EITHER spelling (`D-331` and `D331` are one token, C21).
  R3 NO SELF-EDGE  a record cannot supersede itself.
  R4 ACYCLIC    the succession edges form no cycle - a cycle means two records each claim to replace the other,
                which is the shape that manufactures "conflicting decisions" out of bookkeeping.
  R5 COMPLETE   every record in the supersession state NAMES a successor, or DECLARES that none is recorded
                (`superseded_by_note:`), or is PINNED as declared legacy debt in
                config/decisions_policy.yaml#graph.pinned_supersession_ids (SHRINK-ONLY).
  R7 ACKNOWLEDGEMENT IS FALSIFIABLE  every id in `does_not_supersede:` resolves, is IN FORCE, and OWNS one
                of the citing record's bugs - and is not also named in `supersedes:`. This is the NON-EDGE: the
                field exists so a mint never has to claim a succession it does not mean (T-325 limb b, D-3291),
                and it contributes to NO edge rule, because "I do not replace you" is the absence of an edge.
  R6 NOT EMPTY  a note that says nothing does not discharge R5 - `superseded_by_note:` must carry at least
                `#graph.note_min_chars` characters of actual statement. MEASURED: the escape this rail adds is
                read by `gov_sync` to QUIET a partial-supersession alarm, so an empty note would be a loud rail
                silenced by a keystroke.
  R8 ESCAPE IS FALSIFIABLE  a record that declares its successor unrecorded must not be NAMED by any other
                record's edge field - the register answers that question one hop away, and an escape that
                contradicts the register is a declaration with a false referent (D-3300). The PROSE half of the
                same question is NOT railed: a register cannot tell a supersession from a reference to one.

DEBT IS DECLARED, NEVER TOLERATED SILENTLY (the same idiom as pinned_supersession_ids): the prose class and the
two unnameable records are PINNED, and a pin whose subject no longer offends FAILS - so the debt can only shrink,
and its completion is measured by the pin reaching zero rather than by anyone's recollection.
MEASURED 2026-11-02 (D-3291/BUG-1191), AFTER the five retypes: `pinned_prose_supersedes` is EMPTY and the register
carries ZERO prose `supersedes:` values, so the class this docstring describes is HISTORY - the text above is kept
because it is the reasoning that made the pin exist, and the empty pin is kept because a deleted key is
indistinguishable from one an author forgot (D-2643). The TWO unnameable records remain pinned: their bodies are
byte-identical (136 B each), so no in-block span of either is unique in the register and `#amendment.occurrences: 1`
refuses every candidate by construction.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import yaml  # noqa: E402
from lib.decisions.graph import acknowledgement_problems  # noqa: E402
from lib.decisions.vocabulary import normalized_id  # noqa: E402

REGISTRY = ROOT / "config" / "decisions.yaml"
POLICY = ROOT / "config" / "decisions_policy.yaml"
#: The edge keys this rail reads. `supersedes` points BACKWARD (this record replaced that one); the other two point
#: FORWARD. All three are edges in one graph, which is why a cycle can be built out of either direction.
EDGE_KEYS = ("supersedes", "superseded_by", "clause_superseded_by")
NOTE_FIELD = "superseded_by_note"


def is_id(value: object) -> bool:
    """Is this token a decision id (either spelling), rather than prose that happens to mention one?"""
    text = str(value).strip()
    if not text or any(ch.isspace() for ch in text):
        return False
    return normalized_id({"id": text}).startswith("D") and normalized_id({"id": text})[1:].isdigit()


def targets(record: dict, key: str) -> list[str]:
    """The ids one edge key names, normalised: a list and a scalar are the same declaration (D-3289 measured both)."""
    raw = record.get(key)
    if not raw:
        return []
    return [normalized_id({"id": str(item).strip()}) for item in (raw if isinstance(raw, list) else [raw])]


def graph_faults(records: list, graph: dict) -> tuple[list[str], dict]:
    """Every fault the six rules find, plus the census they were found from. Pure: no I/O, no writes."""
    index = {normalized_id(r): r for r in records if isinstance(r, dict)}
    state_word = str(graph.get("supersession_state") or "SUPERSEDED").strip().upper()
    pinned = {str(i).strip() for i in (graph.get("pinned_supersession_ids") or [])}
    pinned_prose = {str(i).strip() for i in (graph.get("pinned_prose_supersedes") or [])}
    min_chars = int(graph.get("note_min_chars") or 40)
    faults: list[str] = []
    census = {"records": len(records), "edges": 0, "with_successor": 0, "declared_unknown": 0,
              "pinned_dead_ends": 0, "prose_pinned": 0, "prose_unpinned": 0, "acknowledged": 0}
    seen_pins: set[str] = set()
    seen_prose_pins: set[str] = set()

    for record in records:
        if not isinstance(record, dict):
            continue
        rid = str(record.get("id") or "")
        token = normalized_id(record)
        # R1: the field is TYPED. Prose is a declared debt with a shrinking pin, never a quiet exception.
        for key in EDGE_KEYS:
            raw = record.get(key)
            if not raw:
                continue
            values = raw if isinstance(raw, list) else [raw]
            for value in values:
                if is_id(value):
                    continue
                if key == "supersedes" and rid in pinned_prose:
                    census["prose_pinned"] += 1
                    seen_prose_pins.add(rid)
                    continue
                census["prose_unpinned"] += 1
                faults.append(f"R1 {rid} carries PROSE in `{key}:` ({str(value)[:60]!r}) - the field is an ID LIST; "
                              f"a practice belongs in `supersedes_note:`, because a field that accepts both cannot "
                              f"be joined by a machine (D-3289)")
        # R2/R3: every edge resolves, and none points at its own record. A PROSE value is R1's subject and is not
        # re-reported here: one defect, one fault (a rail that names the same defect three times teaches the reader
        # to skim, C16).
        for key in EDGE_KEYS:
            for target in targets(record, key):
                if not is_id(target):
                    continue
                census["edges"] += 1
                if target == token:
                    faults.append(f"R3 {rid} names ITSELF in `{key}:` - a record cannot replace itself (R4 would "
                                  f"also be unreachable, since a self-edge is a one-node cycle)")
                    continue
                if target not in index:
                    faults.append(f"R2 {rid} `{key}:` names {target} which no record carries under EITHER spelling "
                                  f"- a citation whose subject is absent is an assertion (D-405)")
        # R5/R6: a retired record must say what replaced it, or say that nothing did.
        if str(record.get("state") or "").strip().upper() == state_word:
            successor = [t for t in targets(record, "superseded_by") if t in index]
            note = str(record.get(NOTE_FIELD) or "").strip()
            if successor:
                census["with_successor"] += 1
            elif note:
                if len(note) < min_chars:
                    faults.append(f"R6 {rid} declares {NOTE_FIELD} of {len(note)} chars, under the declared "
                                  f"minimum {min_chars} - a note that says nothing does not discharge R5, and this "
                                  f"cell is READ to quiet a partial-supersession alarm (gov_sync)")
                else:
                    census["declared_unknown"] += 1
                    #: A pinned id that DECLARES its successor unknown still names none, so the pin remains TRUE
                    #: and must not be reported stale (the pin says "no successor", not "no note").
                    if rid in pinned:
                        seen_pins.add(rid)
            elif rid in pinned:
                census["pinned_dead_ends"] += 1
                seen_pins.add(rid)
            else:
                faults.append(f"R5 {rid} is {state_word} and names NO successor and NO declared unknown - name the "
                              f"record that replaced it, or set {NOTE_FIELD} saying none is recorded, or pin it as "
                              f"declared debt (config/decisions_policy.yaml#graph.pinned_supersession_ids)")
    # R9: A SCOPED EDGE (D-3613 clause 3). `supersedes:` cannot say WHICH field moved, so an edge onto a record
    # that is still IN FORCE used to be an owner question on every sync (MEASURED 2026-11-21: 3 such edges; the
    # one with no declaration, D-3607 -> D-2863, printed every run). The successor now declares the scope, and the
    # rule is decidable in BOTH directions: an unscoped edge onto an in-force target, and an orphan scope entry.
    scope_field = str(graph.get("scope_field") or "supersedes_scope").strip()
    in_force = {str(s).strip().upper() for s in (graph.get("in_force_states") or [])}
    if in_force:
        for record in records:
            if not isinstance(record, dict):
                continue
            rid = str(record.get("id") or "")
            scopes = record.get(scope_field) or {}
            if scopes and not isinstance(scopes, dict):
                faults.append(f"R9 {rid} carries `{scope_field}:` as {type(scopes).__name__} - the field is a "
                              f"MAPPING of target id -> scope list, or a machine cannot join it to the edge it scopes")
                scopes = {}
            named = {t for t in targets(record, "supersedes") if t in index}
            for target in sorted(named):
                target_state = str(index[target].get("state") or "").strip().upper()
                if target_state not in in_force:
                    continue
                tokens = scopes.get(target) or scopes.get(str(index[target].get("id")))
                tokens = tokens if isinstance(tokens, list) else ([tokens] if tokens else [])
                if not [t for t in tokens if str(t).strip()]:
                    faults.append(
                        f"R9 {rid} names {target} in `supersedes:` while {target} is still {target_state} - that is a "
                        f"PARTIAL supersession, so it must declare WHICH fields it moves in `{scope_field}: "
                        f"{{{target}: [field, ...]}}` (D-3613). Retiring the whole record to make the graph quiet "
                        f"would delete a live rule, and saying nothing asks the owner the same question every run"
                    )
            for target in sorted(scopes or {}):
                token = normalized_id({"id": str(target)})
                if token not in named:
                    faults.append(
                        f"R9 {rid} declares a scope for {target} but does not name it in `supersedes:` - an orphan "
                        f"scope describes an edge that does not exist (D-3034: a citation whose subject is absent "
                        f"is an assertion)"
                    )
        census["scoped_edges"] = sum(
            len([t for t in (r.get(scope_field) or {}) if isinstance(r.get(scope_field), dict)])
            for r in records if isinstance(r, dict) and isinstance(r.get(scope_field), dict)
        )
    # R8: THE GRAPH ANSWERS ONE HOP AWAY (D-3300/BUG-1189). R5 lets a retired record discharge itself by DECLARING
    # that no successor is recorded - an escape, and every escape is a place where a claim replaces a fact. MEASURED
    # 2026-11-02: TWO of the nine notes written under D-3289 declared "successor not recorded anywhere in this
    # register" while the register answered both questions from the OTHER SIDE of an edge - D2085 is named by
    # D2104's `supersedes:` field, a machine-readable edge present since 2026-07-25, and the pin paragraph's own
    # measurement had DISMISSED it in one sentence ("D2104 ... is not a successor claim for any of these ids").
    # A declaration that contradicts its referent is the same defect as a declaration with no referent (D-3034),
    # and this half of it is DECIDABLE: one record's escape is refuted by another record's field. The PROSE half -
    # a successor named only in a sentence - is not decidable here and is not claimed: the register cannot tell a
    # supersession from a REFERENCE to one (use-vs-mention, BUG-1196), which is why the note wording is scoped to
    # the EDGE FIELDS rather than to the whole file (D-3300 clause 5).
    inbound: dict[str, list[str]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        namer = str(record.get("id") or "")
        for key in ("supersedes", "clause_superseded_by"):
            for target in targets(record, key):
                if target != normalized_id(record):
                    inbound.setdefault(target, []).append(namer + " `" + key + ":`")
    for record in records:
        if not isinstance(record, dict):
            continue
        if str(record.get("state") or "").strip().upper() != state_word:
            continue
        if [t for t in targets(record, "superseded_by") if t in index]:
            continue
        namers = inbound.get(normalized_id(record)) or []
        if namers:
            faults.append(f"R8 {record.get('id')} declares its successor UNRECORDED while "
                          f"{', '.join(sorted(set(namers)))} names it - the graph answers one hop away, so the "
                          f"declaration is a claim this register REFUTES: name the successor, or the escape is the "
                          f"defect (D-3300)")
    # R4: a cycle in the succession relation. THE DIRECTION IS THE WHOLE RULE: the relation is
    # REPLACER -> REPLACED, so `supersedes: X` is this->X, while `superseded_by: Y` and
    # `clause_superseded_by: Z` are Y->this and Z->this. A union of the three keys WITHOUT the direction inverts
    # one of them and reports every properly reciprocated pair as a two-node cycle - MEASURED on the first run
    # (D3048 <-> D3087, which is one clause-supersession recorded from both ends, not a contradiction).
    edges: dict[str, list[str]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        token = normalized_id(record)
        out: list[str] = []
        for target in targets(record, "supersedes"):
            if target in index and target != token and is_id(target):
                out.append(target)
        for key in ("superseded_by", "clause_superseded_by"):
            for replacer in targets(record, key):
                if replacer in index and replacer != token and is_id(replacer):
                    edges.setdefault(replacer, []).append(token)
        if out:
            edges.setdefault(token, []).extend(out)
    state: dict[str, int] = {}

    def walk(node: str, path: list[str]) -> None:
        state[node] = 1
        for nxt in edges.get(node, []):
            if state.get(nxt) == 1:
                cycle = " -> ".join(path + [node, nxt])
                faults.append(f"R4 the succession edges form a CYCLE: {cycle} - two records claim to replace each "
                              f"other, which is how bookkeeping manufactures a conflict (D-3289)")
            elif state.get(nxt) is None:
                walk(nxt, path + [node])
        state[node] = 2

    for node in sorted(edges):
        if state.get(node) is None:
            walk(node, [])
    # A pin whose subject no longer offends is a declaration that outlived it (BUG-542/D-405) - the list may SHRINK.
    for rid in sorted(pinned - seen_pins):
        faults.append(f"R5-PIN {rid} is pinned as a dead end but now names a successor or declares one - a "
                      f"declaration that outlives its subject fails this rail (BUG-542); SHRINK the pin")
    for rid in sorted(pinned_prose - seen_prose_pins):
        faults.append(f"R1-PIN {rid} is pinned as a prose `supersedes:` but carries ids now - SHRINK the pin "
                      f"(BUG-542): a pin that outlives its subject is the same defect as a stale declaration")
    # R7: the NON-EDGE is CHECKED, not merely tolerated (T-325 limb b/D-3291). The admission gate refuses a bad
    # acknowledgement when it is MINTED; this rule asks the same question of the whole register, so the audit and
    # the door speak from ONE reader (acknowledgement_problems) and a record that predates the gate cannot sit
    # outside the rule. It is NOT an edge: nothing here contributes to R2/R4, because "I do not replace you" is the
    # absence of an edge, and reading it as one is the exact mistake the field exists to end.
    ack_field = str(graph.get("acknowledgement_field") or "does_not_supersede").strip()
    for record in records:
        if not isinstance(record, dict) or not record.get(ack_field):
            continue
        census["acknowledged"] += 1
        for problem in acknowledgement_problems(record, records):
            faults.append(f"R7 {record.get('id')}: {problem}")
    return faults, census


def load() -> tuple[list, dict]:
    """The register's records and the graph declaration this rail obeys (C12: every threshold has ONE home)."""
    doc = yaml.safe_load(REGISTRY.read_text(encoding="utf-8")) or {}
    policy = yaml.safe_load(POLICY.read_text(encoding="utf-8")) or {}
    return list(doc.get("decisions") or []), dict(policy.get("graph") or {})


def check() -> int:
    records, graph = load()
    faults, census = graph_faults(records, graph)
    print("supersession graph: " + str(census["records"]) + " record(s), " + str(census["edges"])
          + " edge(s); " + str(census["with_successor"]) + " retired record(s) name a successor, "
          + str(census["declared_unknown"]) + " declare none recorded, " + str(census["pinned_dead_ends"])
          + " are pinned legacy debt; " + str(census["prose_pinned"]) + " prose `supersedes:` pinned; "
          + str(census["acknowledged"]) + " declared NON-EDGE(s)")
    for fault in faults:
        print("  !! " + fault)
    if faults:
        print("FAIL supersession-graph: " + str(len(faults)) + " fault(s) - the graph is not TOTAL, TYPED and "
              "ACYCLIC (BUG-1189/D-3289)")
        return 1
    print("ok supersession-graph: every edge resolves, no self-edge, no cycle, every retired record names a "
          "successor or declares none, and every pin still has a subject")
    return 0


def fixtures() -> list[tuple[str, bool]]:
    """Known-answer controls, in BOTH directions: each defective shape must fire and its honest twin must not."""
    graph = {"supersession_state": "SUPERSEDED", "pinned_supersession_ids": [], "note_min_chars": 20}
    #: R9's fixture (D-3613): the SAME graph plus the declared in-force vocabulary, because "still in force" has one
    #: home (config/decisions_policy.yaml#graph.in_force_states) and R9 is inert without it by design.
    scoped_graph = {**graph, "in_force_states": ["ACTIVE", "RATIFIED", "RESOLVED"], "scope_field": "supersedes_scope"}
    note = "none recorded - the burial predates the field"
    ok = [{"id": "D-1", "state": "SUPERSEDED", "superseded_by": "D-2"}, {"id": "D-2", "state": "ACTIVE"}]
    cleared = [{"id": "D-1", "state": "SUPERSEDED", "superseded_by_note": note}, {"id": "D-2", "state": "ACTIVE"}]
    return [
        ("the honest shape (a successor) is QUIET", graph_faults(ok, graph)[0] == []),
        ("a retired record that DECLARES none recorded is quiet (R5 accepts a declared unknown)",
         graph_faults(cleared, graph)[0] == []),
        ("R5 fires when a retired record says NOTHING",
         any("R5 D-1" in f for f in graph_faults([{"id": "D-1", "state": "SUPERSEDED"}], graph)[0])),
        ("R6 fires on a note too short to be a statement, so a keystroke cannot silence R5",
         any("R6" in f for f in graph_faults(
             [{"id": "D-1", "state": "SUPERSEDED", "superseded_by_note": "n/a"}], graph)[0])),
        ("R1 fires on PROSE in `supersedes:`", any("R1 D-1" in f for f in graph_faults(
            [{"id": "D-1", "state": "ACTIVE", "supersedes": "the practice of doing it by hand"}], graph)[0])),
        #: The target is ACTIVE on purpose: a SUPERSEDED fixture with no successor would fire R5, and this control
        #: would then be answering two questions at once - the mistake the first version made.
        ("R1 is quiet on an ID, in either spelling", graph_faults(
            [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2"}, {"id": "D-2", "state": "ACTIVE"}],
            graph)[0] == [] and graph_faults(
            [{"id": "D-1", "state": "ACTIVE", "supersedes": "D2"}, {"id": "D-2", "state": "ACTIVE"}],
            graph)[0] == []),
        ("R2 fires on an edge that resolves to NO record (under either spelling)", any("R2 D-1" in f for f in
         graph_faults([{"id": "D-1", "state": "ACTIVE", "supersedes": "D-99"}], graph)[0])),
        ("R3 fires on a SELF-edge", any("R3 D-1" in f for f in graph_faults(
            [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-1"}], graph)[0])),
        # R9 (D-3613 clause 3): the SCOPED EDGE, three controls in both directions. The graph fixture carries
        # `in_force_states` because that is the ONE home of "still in force" (C12) and R9 is inert without it — the
        # other controls above deliberately use the graph WITHOUT it, so each control answers one question.
        ("R9 fires on an edge onto an IN-FORCE record that declares no scope (the D-3607/D-2863 shape)",
         any("R9 D-1" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2"}, {"id": "D-2", "state": "ACTIVE"}],
             scoped_graph)[0])),
        ("R9 is QUIET on the same edge once the successor declares WHICH field it moves",
         graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2",
               "supersedes_scope": {"D-2": ["stage5.threshold"]}}, {"id": "D-2", "state": "ACTIVE"}],
             scoped_graph)[0] == []),
        ("R9 fires on an ORPHAN scope entry (a scope for an edge that does not exist)",
         any("orphan" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes_scope": {"D-2": ["x"]}}, {"id": "D-2", "state": "ACTIVE"}],
             scoped_graph)[0])),
        ("R9 is QUIET on an edge onto a RETIRED record with no scope (a whole-record retirement needs none)",
         graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2"}, {"id": "D-2", "state": "SUPERSEDED",
               "superseded_by": "D-1"}], scoped_graph)[0] == []),
        ("R9 refuses an EMPTY token list, which would be a scope cell that scopes nothing",
         any("R9 D-1" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2", "supersedes_scope": {"D-2": ["  "]}},
              {"id": "D-2", "state": "ACTIVE"}], scoped_graph)[0])),
        ("R4 fires on a CYCLE built out of two different keys (the shape a one-direction reader cannot see)",
         any("R4" in f for f in graph_faults(
             [{"id": "D-1", "state": "SUPERSEDED", "superseded_by": "D-2"},
              {"id": "D-2", "state": "SUPERSEDED", "superseded_by": "D-1"}], graph)[0])),
        ("a PIN whose subject now names a successor FIRES, so the debt list can only shrink (BUG-542)",
         any("R5-PIN" in f for f in graph_faults(ok, dict(graph, pinned_supersession_ids=["D-1"]))[0])),
        ("a PIN is quiet while its subject is still a dead end",
         graph_faults([{"id": "D-1", "state": "SUPERSEDED"}],
                      dict(graph, pinned_supersession_ids=["D-1"]))[0] == []),
        #: R8 (D-3300): the escape R5 offers is a CLAIM, and half of that claim is decidable from the other side of
        #: an edge. Both directions, because a rule that only ever fires is as untested as one that never does.
        ("R8 FIRES when a record declares its successor UNRECORDED while ANOTHER record's edge field names it "
         "(D-3300: the graph answers one hop away, so the escape is refuted by the register itself)",
         any("R8 D-1" in f for f in graph_faults(
             [{"id": "D-1", "state": "SUPERSEDED", "superseded_by_note": note},
              {"id": "D-2", "state": "ACTIVE", "supersedes": "D-1"}], graph)[0])),
        ("R8 is QUIET when the same record NAMES that successor instead of declaring it unknown - the honest twin "
         "of the shape above, differing in exactly one cell",
         graph_faults([{"id": "D-1", "state": "SUPERSEDED", "superseded_by": "D-2",
                        "superseded_by_note": note},
                       {"id": "D-2", "state": "ACTIVE", "supersedes": "D-1"}], graph)[0] == []),
        ("R8 is QUIET on a declared unknown that NOTHING in the register names - the escape still has to be "
         "available, or every burial this register never recorded would have to be invented (D-3300 clause 5)",
         graph_faults([{"id": "D-1", "state": "SUPERSEDED", "superseded_by_note": note},
                       {"id": "D-2", "state": "ACTIVE"}], graph)[0] == []),
        #: R1-PIN had NO control, and after D-3291 emptied the pin it could not fire on the live register at all -
        #: a rule that can never be seen to refuse is a comment (BUG-492). Both directions, on the PROSE pin: the
        #: stale direction must fire, and the honest direction must fire R1 while staying silent on R1-PIN, so the
        #: two rules cannot be confused for each other.
        ("R1-PIN fires when a record pinned as PROSE now carries ids - the pin may only shrink (BUG-542)",
         any("R1-PIN" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "supersedes": "D-2"}, {"id": "D-2", "state": "ACTIVE"}],
             dict(graph, pinned_prose_supersedes=["D-1"]))[0])),
        #: R7 (T-325 limb b/D-3291): the NON-EDGE must be FALSIFIABLE, so the control set is the same four
        #: questions the mint asks - does it resolve, is it in force, does it share a bug, and is it NOT an edge.
        ("R7 is QUIET on an acknowledgement that names an in-force owner of a bug BOTH records carry",
         graph_faults([{"id": "D-1", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-2"},
                       {"id": "D-2", "state": "ACTIVE", "bugs": ["BUG-9"]}], graph)[0] == []),
        ("R7 FIRES on an acknowledgement of an in-force record that shares NO bug - the same bookkeeping claim "
         "the field was invented to replace, in the other direction",
         any("R7" in f and "shares NO bug" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-2"},
              {"id": "D-2", "state": "ACTIVE", "bugs": ["BUG-8"]}], graph)[0])),
        ("R7 FIRES on an acknowledgement that resolves to NOTHING (an acknowledgement of nothing is a sentence)",
         any("R7" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-99"}], graph)[0])),
        #: A fault must NAME its record: MEASURED 2026-11-10, the live register's 15 R7 faults were unattributable, so
        #: the only route from a red count to the offending cell was a grep over 1,517 records. The known answer is
        #: exact - the id appears after the rule number and before the colon, the same shape every other rule uses.
        ("R7 NAMES the record it is about - an unattributable fault is a grep, not a finding",
         any(f.startswith("R7 D-1: ") and "shares NO bug" in f for f in graph_faults(
             [{"id": "D-1", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-2"},
              {"id": "D-2", "state": "ACTIVE", "bugs": ["BUG-8"]}], graph)[0])),
        ("the NON-EDGE contributes to NO edge rule: the same two records acknowledging each other form NO cycle",
         graph_faults([{"id": "D-1", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-2"},
                       {"id": "D-2", "state": "ACTIVE", "bugs": ["BUG-9"], "does_not_supersede": "D-1"}],
                      graph)[0] == []),
        ("R1-PIN is QUIET while its subject is still prose, and the pin is what buys that quiet - the SAME record "
         "UNPINNED is red under R1, so the exemption is the pin and not a hole in the rule",
         (lambda pinned, unpinned: pinned == []
          and any("R1 D-1" in f for f in unpinned))(
             graph_faults([{"id": "D-1", "state": "ACTIVE", "supersedes": "the practice of doing it by hand"}],
                          dict(graph, pinned_prose_supersedes=["D-1"]))[0],
             graph_faults([{"id": "D-1", "state": "ACTIVE", "supersedes": "the practice of doing it by hand"}],
                          graph)[0])),
    ]


def selftest() -> int:
    rows = fixtures()
    for name, ok in rows:
        print(("  ok  " if ok else "  !!  ") + name)
    failed = [n for n, ok in rows if not ok]
    for name in failed:
        print("  FAIL selftest/" + name)
    if failed:
        print("FAIL (" + Path(__file__).name + ") --selftest: " + str(len(failed)) + " of " + str(len(rows))
              + " known-answer control(s) did not fire - a rail never seen to refuse is a comment (BUG-492)")
        return 1
    print("ok (" + Path(__file__).name + ") --selftest: " + str(len(rows)) + "/" + str(len(rows))
          + " known-answer control(s) fire")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    return check()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
