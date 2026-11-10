"""The DECLARED vocabulary of the decisions register: artifact paths, route flags, schema keys, the
canonical state list and the mint gate's field names. Nothing here computes and nothing here writes: every
value is a DECLARATION that a route, a control or a rail reads, so a value that changes must change HERE and
nowhere else (C12: no magic values; D-2646: one home per fact).

WHAT IS DELIBERATELY ABSENT. The writer NAME is not DERIVED here. `scripts/recompute_decision_summary.py`
derives its own name from its own path - that derivation is what makes `writer_of_record` a proof rather than
a promise - and this file DECLARES the expected value so the routes' refusal messages have one home. The two
are JOINED by a known-answer control in the entry point's --selftest: if the entry point is ever renamed, the
control fails loudly instead of the messages quietly naming a file that no longer exists.
"""

from __future__ import annotations

import re
from pathlib import Path

#: The repository root, DERIVED from this file's own path (scripts/lib/decisions/constants.py -> three parents up)
#: so no absolute path is ever typed (C11/C12). The entry point derives its own ROOT the same way, from ITS own
#: path; the two cannot drift because neither is a literal, and every artifact path below is built from this one.
ROOT = Path(__file__).resolve().parents[3]

#: The `--because <D-id>` licence an in-place route must name BEFORE it may move bytes inside a receipted region.
LICENCE_FLAG: str = "--because"


#: The route argument whose presence means "write" (preview is the default everywhere in this repo).
APPLY_FLAG: str = "--apply"

#: R-29/D-3321: the mint's SECOND leg - the path to the DECISION-LOG block that is staged in the same act. One
#: spelling for the flag, shared by the route and its refusals, so the remedy a reader is handed is a command the
#: parser accepts (BUG-1192).
NARRATIVE_FLAG: str = "--narrative"


DECISIONS_YAML = ROOT / "config" / "decisions.yaml"


# Canonical state keys (lowercased in the summary block), in stable order so the
# summary renders consistently and future diffs are minimal.
STATES: list[str] = [
    "PROPOSED",
    "DRAFT",
    "ACTIVE",
    "STALE",
    "SUPERSEDED",
    "ARCHIVED",
    "REJECTED",
    "DEFERRED",
    "RESOLVED",
    "OPEN",   # in use by 17 record(s) but UNDECLARED until 2026-09-25 (BUG-483)
    "RATIFIED",   # in use by 15 record(s) but UNDECLARED until 2026-09-25 (BUG-483)
    "PLANNED",
    # D-2645 (2026-09-25): the WHOLESALE states of the revocation ontology. A whole-record withdrawal is a
    # STATE (counted here); revoking ONE SCOPE of a live decision is a SUB-FACT on the record, never a state -
    # D2205's roadmap stays ACTIVE while ONE of its migrations is revoked. Declared here because
    # config/decisions_policy.yaml#revocation.whole_record_states names them, and two declarations of one fact
    # is the defect D-2646 forbids: vocabulary_problems() joins the two and fails on a mismatch.
    "REVOKED",
    "ABANDONED",
]


STAMP_KEYS: tuple[str, ...] = ("decisions_sha256_16", "written_by")


TIMESTAMP_FORMAT: str = "%Y-%m-%d %H:%M:%S"


#: D-2655: the census LEAVES the append-only registry and lives here (config/*.json is inside may_touch;
#: governance/*.json is NOT - a plan may not be widened so an assistant may write it, BUG-528/BUG-445).
CENSUS_JSON = ROOT / "config" / "decisions_summary.json"


CENSUS_SCHEMA_VERSION: str = "1.0"


#: Every key a reader MUST be able to find: an absent one is an error, never a default (D-2644/BUG-487).
CENSUS_REQUIRED_KEYS: tuple[str, ...] = (
    "schema_version",
    "source_path",
    "source_sha256",
    "written_by",
    "decisions_sha256_16",
    "total_decisions",
    "summary",
)


POLICY_YAML = ROOT / "config" / "decisions_policy.yaml"


CANONICALISE_FLAG: str = "--canonicalise-states"


#: The route a STATE TRANSITION takes (D-3035/M2, 2026-10-16). A state is a governed value inside a receipted
#: region, so changing one is an in-place edit like any other: it needs the decision that ORDERS it (--because),
#: it splices exactly ONE cell, and it prints the act and the obligation it leaves. Declared in
#: config/decisions_policy.yaml#state_vocabulary.transition_route, read by this module, never remembered (C12).
SET_STATE_FLAG: str = "--set-state"


#: The SUPERSESSION LINK, and the reason it is a FLAG on the transition rather than a second act (BUG-1099/D-3216):
#: MEASURED 2026-10-28 that `--set-state <D> SUPERSEDED` spliced the state ALONE while reconcile demanded a
#: RESOLVABLE `superseded_by` and the only escape - the pin list - may only SHRINK (D-2645). The two obligations
#: were jointly unsatisfiable for any record retired after the 2026-09-27 pin measurement, and an append_only
#: registry cannot be repaired by a later act. So the link moves in the SAME governed write as the state.
SUPERSEDOR_FLAG: str = "--superseded-by"


#: The ONE route that may move a SHRINK-ONLY pin list in config/decisions_policy.yaml, and the flag naming each
#: token it drops (D-3218/BUG-1100). MEASURED before it existed: that file declared its pins and its own edit
#: routes in PROSE, carried NO artifact_ownership entry and NO writer of record, and the one act that had to move
#: a pin (24 -> 20, D-3217) was performed by a scratch script in temp/ - a governed rules file written by a tool
#: nobody can re-run, and a printed obligation (`--canonicalise-states` asks for a pin shrink) with no hand.
#: The SUBJECTS stay declared in the policy (#pin_lists.keys), never re-typed here (C12/D-2642).
PINS_FLAG: str = "--shrink-pins"


DROP_FLAG: str = "--drop"


#: The ONE route that may repair a published SPAN of ONE record's PROSE (BUG-1184/C27), declared in
#: config/decisions_policy.yaml#amendment.route and read by this module (C12). MEASURED 2026-11-02: D-3285's
#: payload typed a possessive without its apostrophe, #citation is owner-ruled FATAL, and EVERY declared route
#: writes a `state:` cell or APPENDS - so a published record's prose had no repair path and the register's own
#: rail had become a DEAD END (C27). The narrowest act that closes it is one span, one record, one cell.
AMEND_FLAG: str = "--amend"


#: The ONE route that may REMOVE an acknowledgement the register itself calls ILLEGAL (BUG-1371/D-3291). MEASURED
#: 2026-11-10: 15 `does_not_supersede:` entries across 8 records named a record that owns none of the citing record's
#: bugs, and NO route could remove them - `--mint` APPENDS and refuses an existing id, `--set-state` moves a state,
#: `--amend` replaces one span but demands a licence that SPEAKS its target (and no record speaks these), so the
#: registry carried a defect its own rail could only describe. A rule whose remedy does not exist is a rule the
#: register cannot obey (D-3034). The route takes ONE licence for the ACT because its target set is DERIVED from the
#: register by the same reader the rail uses - the operator cannot name a victim, so a blanket licence can only ever
#: cover what the register itself refuses.
PRUNE_ACK_FLAG: str = "--prune-acknowledgements"


AMEND_OLD_FLAG: str = "--old"


AMEND_NEW_FLAG: str = "--new"


#: The ONE route that may restore a registry to its DECLARED RENDERING (BUG-1188): every writer emits through
#: `write_guard.canonical_text`, and #document_style is the single source of the emitter settings - so a drifted
#: registry has a correct form that is COMPUTED, not chosen. MEASURED 2026-11-02, twice in one day: the mint
#: hardcoded `width=110` and the amendment route splices TEXT, so an authored span carrying quotes the emitter
#: does not emit left 14 cells non-canonical. The rail's own failure message says "re-write it through
#: write_guard.canonical_text" and NO ROUTE DID IT - the only two repairs available were a person with a text
#: editor and a script passing the declared writer's NAME, i.e. impersonation. A repair with no route is the
#: same disease as a register with no writer (T-321), so the repair gets a route of its own: it may change BYTES
#: and never CONTENT, and it PROVES that before it writes.
RERENDER_FLAG: str = "--restore-rendering"


#: ── THE DECLARED-ROUTE JOIN (BUG-1192) ─────────────────────────────────────────────────────────────────────
#: The vocabulary the DECLARED-ROUTE rail and the route that repairs a declaration both read, so neither carries
#: a literal (C12). MEASURED 2026-11-02: config/decisions_policy.yaml#state_vocabulary.canonicalisation_route
#: declared `--canonicalise-states [--apply]`, which the script REFUSES for want of `--because <D-id>` - so the
#: one remedy the policy printed for its own spelling debt was an act that does not exist, and NOTHING compared a
#: printed command to the parser that must accept it. These names close that gap at the vocabulary level; the
#: proof lives in lib/decisions/route_declared.py and its arms in scripts/check_declared_routes.py.
#:
#: A route string DECLARES A SHAPE, never a value: every slot is a placeholder, so a reader can tell the form
#: (`<D-id>`) from an instance (`D-3292`) and a concrete id pasted into a rule fails instead of working once.
ROUTE_KEY_SUFFIX: str = "route"

ROUTE_SCRIPT_PREFIX: str = "scripts/"

PLACEHOLDER_OPEN: str = "<"

PLACEHOLDER_CLOSE: str = ">"

ELLIPSIS_TOKEN: str = "..."

OPTIONAL_OPEN: str = "["

OPTIONAL_CLOSE: str = "]"


#: The call that implements the LICENCE GATE, DECLARED here and JOINED to the entry point by a known-answer
#: control ("the declared gate call is a function that the entry point DEFINES"). Without the join a rename would
#: make the rail quietly report every record route as ungated - a green line over a vanished rule (BUG-492 class).
LICENCE_GATE_CALLS: tuple[str, ...] = ("in_place_licence",)


#: This module's OWN file, so a reader of the vocabulary derives its path and never types one (C12). Joined to
#: `Path(constants.__file__)` by a control in scripts/check_declared_routes.py, so a package move fails loudly
#: instead of a rail silently reading nothing and reporting a true sentence about it.
VOCABULARY_PATH: Path = Path(__file__)


#: The module whose constants ARE the flag vocabulary. Declared rather than typed so a route naming a DIFFERENT
#: script resolves its flags by the same rule: the script must import its flags from here, or the route is
#: refused as unresolvable. A control joins this value to this module's own __name__, so a package move fails
#: loudly instead of the rail silently finding no vocabulary.
FLAG_VOCABULARY_MODULE: str = "lib.decisions.constants"


#: The first N tokens of a route are its IDENTITY (the script, then the act) - the cell a REPAIR may never move.
#: A repair fixes the ARGUMENTS of an existing grant; re-pointing a grant at another script or another act is a
#: new declaration, which is a different act with a different licence (BUG-1192).
ROUTE_IDENTITY_TOKENS: int = 2


#: The ONE route that may rewrite a DECLARED ROUTE STRING (BUG-1192). It exists because the file that declares
#: the routes declares its own edit routes, and NONE of them can move a route string - so a broken declaration
#: was a dead end (C27). Its command is NOT declared in the policy: a route string that declares its own repairer
#: would be a second home for the repairer's command, while the ONE home is this constant plus the remedy the
#: rail PRINTS (and a control proves that printed remedy is itself an act the parser accepts).
REPAIR_ROUTE_FLAG: str = "--repair-route"


#: The rail whose subject is "every declared route is an act that exists". Declared here so the repair route's
#: printed obligation is not a typed path, and joined by a control in the rail ("this declared path IS me").
DECLARED_ROUTES_RAIL: str = "scripts/check_declared_routes.py"


#: The two cells this route may NEVER move: a record's IDENTITY (an id is minted, never amended - D-2660/C21) and
#: its STATE (that cell belongs to SET_STATE_FLAG: one act, one route - D-3035/M2). Everything else it moves must
#: be exactly ONE cell, so a "repair" can never become a quiet rewrite of a record.
AMEND_REFUSED_KEYS: tuple[str, ...] = ("id", "state")


ID_LINE_RE = re.compile(r"^- id: (D-?\d+[a-z]?)$")


CENSUS_COMPARED_KEYS: tuple[str, ...] = tuple(k for k in CENSUS_REQUIRED_KEYS if k != "source_path")


REGISTRY_DERIVED_KEYS: tuple[str, ...] = (
    "total_decisions", "summary", "last_sync", "decisions_sha256_16", "written_by",
)


MINT_REQUIRED: tuple[str, ...] = ("id", "state", "category", "title", "decision")


# D-2660 - THE MINT GATE JOINS A RECORD'S OWN FIELDS TO REALITY. BUG-550 was a record that named the wrong
# module and the wrong bug and stayed invisible: every rail read a record's VERDICT, no rail read two of its
# FIELDS together. MEASURED 2026-09-26 on the 790 records already on disk: 559 carry no `title`, 128 name no
# payload key at all, 26 file citations do not resolve and one `files:` value is a comma-joined BLOB - so this
# rule is FORWARD-ONLY, applied at the MOMENT OF MINT. It never rewrites history (the registry is append_only
# and its receipt is a PREFIX rule, BUG-539) and it never counts it. Existence of a cited FILE is checked on
# the machine that mints: a citation is a claim about the tree NOW, and the mint is the moment it is authored.
MINT_BUGS_KEY: str = "bugs"


#: The FORWARD supersession pointer a mint may carry (the reverse of `superseded_by`, which a SUPERSEDED record
#: carries to name its replacement). D2104 already carries one `supersedes:` key, so the field is an ESTABLISHED
#: shape, not a new one - the lineage rail below reads it as the ONLY escape from "one bug, one in-force owner".
SUPERSEDES_KEY: str = "supersedes"


MINT_PAYLOAD_KEYS: tuple[str, ...] = ("title", "decision", "rationale", "measured", "description", "verification")


MINT_CLONE_PREFIX: int = 200


BUG_REGISTER: Path = ROOT / "governance" / "bug_status.json"


STRIP_FLAG: str = "--strip-derived-head"


# ── the writer's name: DECLARED here for the routes' messages, DERIVED in the entry point ───────────────
#: The `writer_of_record` this package serves (config/artifact_ownership.yaml). The entry point derives its own
#: name from its own path - that derivation is what makes the declaration a PROOF - and this value is joined to
#: it by the known-answer control "the declared writer name IS the entry point's own path". A second derivation
#: inside a module would be a second identity; a typed name with no join would be a promise (D-2693/BUG-583).
WRITER: str = "scripts/recompute_decision_summary.py"
