#!/usr/bin/env python3
"""Every command line this repo PRINTS must be an act the machine ACCEPTS - or this rail names the one that is not.

WHY (BUG-1192, the class; BUG-1187 is its first instance). MEASURED 2026-11-02, on the policy that governs the
register itself: config/decisions_policy.yaml#state_vocabulary.canonicalisation_route declared

    'scripts/recompute_decision_summary.py --canonicalise-states [--apply]'

and that string, run verbatim, returns

    FAIL-CLOSED: --canonicalise-states requires --because <D-id>: it moves bytes INSIDE the receipted region of an
    append_only artifact, and an act with no owner is a favour (C12/D-2655/D-2972).

The file printed that remedy under a heading reading "the ONLY sanctioned in-place edit", so ONE OF FIVE declared
remedies was an act the machine refuses - and no rail could see it, because nothing joined a printed command to
the parser that must accept it. `audit_flag_consumers.py` audits config FLAGS; `resolve_route.py` resolves
capability commands; the route STRINGS - the commands a human or an agent is actually told to run - had no reader
at all. BUG-1187 is the same defect in a decision record (`rebaseline decisions` where the key is
`decisions_registry`): a class, not a typo, and it survives every rail because a string that is never run is never
wrong.

WHAT IS CHECKED (four arms, each decidable - the reasoning lives in lib/decisions/route_declared.py):
  DECLARED  every `--flag` equals a constant declared in the vocabulary home (a flag typed into prose has no home,
            so renaming the real constant leaves the printed command pointing at nothing);
  READ      the script the route names IMPORTS that constant (a constant nobody reads is a declaration with no
            consumer - the state a route reaches the moment the script drops an option);
  LICENCE   the requirement is DERIVED, not declared: the handler the script dispatches for that flag, its whole
            transitive closure, and whether anything in it refuses for want of the licence. This is the arm that
            catches the live defect without a table saying which routes need a licence;
  SHAPE     brackets balance and do not nest, and every value slot is a PLACEHOLDER - a route states a FORM, so
            an instance pasted into a rule works once and reads like a rule forever.

DELIBERATELY NOT CHECKED, named rather than left silent: ARITY. `--canonicalise-states [--apply]` is legal (its
subject arrives via the licence flag) and `--amend <D-id>` is legal (positional), so "every flag takes a value"
is FALSE on this corpus; a per-flag arity table would be a second home for what each parser already knows
(D-2646). The licence arm covers the one arity fact with teeth.

ITS OWN REMEDY IS SUBJECT TO ITS OWN RULE. A rail whose finding carries no act is a dead end (C27), and the
repair has no declared route in the policy - so the remedy is PRINTED, built from the declared vocabulary, and one
control feeds that printed string back through the same predicate. If the remedy ever stops being an act this
rail accepts, the rail goes red on its own output.

THE CONTROLS DO NOT MEASURE THE FILE THEY JUDGE. Each fixture is derived from the LIVE declaration (so a rename
keeps it meaningful) and then SHAPED into the answer the control needs, so the "must refuse" rows keep firing
after the defect is repaired. A control that asserted on the live value would go quiet the moment the repair
landed, which is the one thing a known-answer control must never do (BUG-492).

Exit: 0 every declared route is an act | 1 fault(s) | 2 the policy or the vocabulary is unreadable (C16).
Usage: python3 scripts/check_declared_routes.py [--selftest]
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import yaml  # noqa: E402

#: The vocabulary home is resolved from the IMPORTED MODULE's own file, never typed as a path - and a control
#: below joins its __name__ to the declared FLAG_VOCABULARY_MODULE, so a package move fails loudly instead of this
#: rail silently finding an empty vocabulary and printing a true sentence about nothing.
from lib.decisions import constants as vocabulary  # noqa: E402
from lib.decisions.constants import (  # noqa: E402
    CANONICALISE_FLAG,
    DECLARED_ROUTES_RAIL,
    FLAG_VOCABULARY_MODULE,
    LICENCE_FLAG,
    LICENCE_GATE_CALLS,
    OPTIONAL_OPEN,
    POLICY_YAML,
    ROUTE_KEY_SUFFIX,
    ROUTE_SCRIPT_PREFIX,
)
from lib.decisions.route_declared import (  # noqa: E402
    _dotted,
    dispatch_handlers,
    flag_vocabulary,
    gated_flag_names,
    policy_document,
    repair_command,
    repair_plan,
    route_keys,
    route_problems,
    route_tokens,
)

VOCABULARY_PATH = Path(vocabulary.__file__)

#: The act whose declaration the live defect was found in, found by DERIVATION: the one declared route whose
#: tokens name the canonicalisation flag. A typed key ("state_vocabulary.canonicalisation_route") would break the
#: fixtures the day the declaration is moved or renamed, and a broken fixture is a control that silently stops
#: testing anything - so the address is derived from the vocabulary and the file, and its ABSENCE is raised.
def defect_key(document: dict) -> str:
    """The dotted key of the declaration that names the canonicalisation act; fail closed when it is gone."""
    for key in route_keys(document):
        value = _dotted(document, key)
        if isinstance(value, str) and CANONICALISE_FLAG in route_tokens(value):
            return key
    raise SystemExit("FAIL-CLOSED (" + Path(__file__).name + "): no declared route names " + CANONICALISE_FLAG
                     + " - the known-answer fixtures have no anchor, and a control that cannot find its subject "
                     "is a green line over nothing (C16)")


def _rel(path: Path) -> str:
    """A repo-relative label, so a message never prints an absolute machine path (C11)."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def read_script(script: str, cache: dict[str, str]) -> str:
    """The bytes of a script a route names, read once per run (a route may name the same script five times)."""
    if script not in cache:
        cache[script] = (ROOT / script).read_text(encoding="utf-8")
    return cache[script]


def default_script(document: dict) -> str:
    """The script the DECLARED routes name - derived from the declarations, so no path is typed in this file."""
    for key in route_keys(document):
        value = _dotted(document, key)
        tokens = route_tokens(value) if isinstance(value, str) else []
        if tokens and tokens[0].startswith(ROUTE_SCRIPT_PREFIX):
            return tokens[0]
    raise SystemExit("FAIL-CLOSED (" + Path(__file__).name + "): no declared route names a script under "
                     + ROUTE_SCRIPT_PREFIX + " - the gate derivation has no subject (C16)")


def route_faults(document: dict, flags: dict[str, str], gated: set[str],
                 cache: dict[str, str] | None = None) -> list[str]:
    """Every declared route that is not an act the machine accepts, each finding NAMING its key.

    The subject set is DERIVED (`route_keys`): a key whose leaf ends with the declared suffix. So a route added
    to the policy tomorrow is railed without anyone extending a list, and a key shaped like a route that holds
    something else is a FAULT rather than a key this rail quietly skipped over.
    """
    cache = {} if cache is None else cache
    faults: list[str] = []
    for key in route_keys(document):
        value = _dotted(document, key)
        if not isinstance(value, str):
            faults.append(key + " holds a " + type(value).__name__ + ", not a command - a key named like a route "
                          "must BE one, or a reader cannot tell a route from a note")
            continue
        tokens = route_tokens(value)
        script = tokens[0] if tokens else ""
        text = read_script(script, cache) if script.startswith(ROUTE_SCRIPT_PREFIX) else None
        for problem in route_problems(value, flags, gated, text):
            faults.append(key + ": " + problem)
    return faults


def load() -> tuple[dict, dict[str, str], set[str], list[str]]:
    """Read the policy and the vocabulary ONCE; return (document, flags, gated, vocabulary problems)."""
    if not VOCABULARY_PATH.is_file():
        raise SystemExit("FAIL-CLOSED (" + Path(__file__).name + "): the vocabulary home "
                         + _rel(VOCABULARY_PATH) + " does not exist - a flag join with no vocabulary would pass "
                         "every route by finding no subject (C16)")
    if not POLICY_YAML.is_file():
        raise SystemExit("FAIL-CLOSED (" + Path(__file__).name + "): " + _rel(POLICY_YAML) + " does not exist - a "
                         "route join with no declarations decides nothing (C16)")
    flags, problems = flag_vocabulary(VOCABULARY_PATH.read_text(encoding="utf-8"))
    if not flags:
        raise SystemExit("FAIL-CLOSED (" + Path(__file__).name + "): " + _rel(VOCABULARY_PATH) + " declares no "
                         "route flag at all - every route would then be refused for the wrong reason, so this is "
                         "an unreadable subject, never a green run (C16)")
    document = policy_document()
    gated = gated_flag_names(read_script(default_script(document), {}), flags)
    return document, flags, gated, problems


def check() -> int:
    """Report every declared route that is not an act the machine accepts."""
    document, flags, gated, vocabulary_problems = load()
    cache: dict[str, str] = {}
    script = read_script(default_script(document), cache)
    faults = list(vocabulary_problems) + route_faults(document, flags, gated, cache)
    keys = route_keys(document)
    print(_rel(POLICY_YAML) + ": " + str(len(keys)) + " declared route(s); vocabulary "
          + _rel(VOCABULARY_PATH) + " declares " + str(len(flags)) + " flag(s); " + str(len(gated)) + " of "
          + str(len(dispatch_handlers(script))) + " dispatched act(s) are LICENCE-GATED (derived from their "
          "handlers' closure, never declared)")
    if faults:
        print("FAIL (" + Path(__file__).name + "): " + str(len(faults)) + " declared route(s) are not an act the "
              "machine accepts - a printed remedy that fails closed reads as if the obligation were discharged "
              "(BUG-1192/BUG-1187)")
        for fault in faults:
            print("  !! " + fault)
        for key in sorted({f.split(":")[0] for f in faults if f.split(":")[0] in keys}):
            print("     remedy for " + key + ": " + repair_command(key))
        return 1
    print("ok (" + Path(__file__).name + "): every declared route names a script that exists, only flags the "
          "vocabulary declares and the script reads, the licence wherever its handler demands one, and a SHAPE "
          "rather than an instance")
    return 0


#: ── the known-answer controls ────────────────────────────────────────────────────────────────────────────────
#: A synthetic script whose gate sits ONE CALL BELOW the handler, so the closure is proved TRANSITIVE rather than
#: one level deep - the shape `amend_main -> amend_args` and `shrink_main -> shrink_args` actually have. It also
#: carries an act whose handler reaches NO gate, so the derivation can be seen to say NO as well as YES.
FIXTURE_SCRIPT = """
from lib.decisions.constants import DEEP_FLAG, FLAT_FLAG, LICENCE_FLAG, QUIET_FLAG


def gate(argv):
    raise SystemExit(LICENCE_FLAG + " required")


def helper(argv):
    return gate(argv)


def plain(argv):
    return 0


def open_usage(argv):
    if LICENCE_FLAG not in argv:
        raise SystemExit("licence required")
    return 0


def deep(argv):
    return helper(argv)


def flat(argv):
    return open_usage(argv)


def quiet(argv):
    return plain(argv)


def main(argv):
    if DEEP_FLAG in argv:
        return deep(argv)
    if FLAT_FLAG in argv:
        return flat(argv)
    if QUIET_FLAG in argv:
        return quiet(argv)
"""

FIXTURE_FLAGS = {"--deep": "DEEP_FLAG", "--flat": "FLAT_FLAG", "--quiet": "QUIET_FLAG", "--because": "LICENCE_FLAG"}

FIXTURE_GATED = {"DEEP_FLAG", "FLAT_FLAG"}


def with_licence(route: str) -> str:
    """The same route carrying the licence, inserted where a route's optional tail begins (from the constant)."""
    if LICENCE_FLAG in route_tokens(route):
        return route
    if OPTIONAL_OPEN in route:
        return route.replace(OPTIONAL_OPEN, LICENCE_FLAG + " <D-id> " + OPTIONAL_OPEN, 1)
    return route + " " + LICENCE_FLAG + " <D-id>"


def without_licence(route: str) -> str:
    """The same route with `--because <subject>` removed - the 2026-11-02 shape, rebuilt from the live form."""
    tokens = route_tokens(route)
    if LICENCE_FLAG not in tokens:
        return route
    at = tokens.index(LICENCE_FLAG)
    return " ".join(tokens[:at] + tokens[at + 2:])


def fixtures() -> list[tuple[str, bool]]:
    """Both directions for every arm: what this rail must REFUSE, and what it must PASS.

    Every "must pass" row exists to stop the rail from buying coverage with a rule that refuses correct input -
    the failure mode that gets a rail switched off instead of fixed.
    """
    document, flags, gated, vocabulary_problems = load()
    script_path = default_script(document)
    script = read_script(script_path, {})
    defect = defect_key(document)
    live_value = _dotted(document, defect)
    honest = with_licence(str(live_value))
    broken = without_licence(str(live_value))
    others = {k: _dotted(document, k) for k in route_keys(document) if k != defect}
    text = POLICY_YAML.read_text(encoding="utf-8")
    #: THE SUBJECT IS DEGRADED FIRST, NEVER MEASURED AS IT STANDS. A repair control that asked the live file for a
    #: repair went QUIET the moment the defect was repaired - the plan correctly refused a no-op, and the control
    #: read that as a failure (measured 2026-11-02, on the first run after the fix). So the fixture takes the live
    #: value, removes the licence from it, splices THAT into the live text, and repairs it back. Both directions
    #: then hold forever: whatever the file says today, the unlicensed form is refused and the licensed form is
    #: restored, and the control can never be satisfied by the state it is judging.
    subject_text = text.replace(str(live_value), broken, 1)
    repaired_text, repaired_problems = repair_plan(subject_text, defect, honest, flags, gated)
    return [
        # ── the measured defect, rebuilt from the live declaration, and its honest twin ──────────────────────
        ("the 2026-11-02 SHAPE fires: the declaration with its licence removed is refused for want of exactly "
         "that flag", any(LICENCE_FLAG in p for p in route_problems(broken, flags, gated, script))),
        ("its HONEST TWIN is quiet - the same act carrying " + LICENCE_FLAG + " <D-id>",
         route_problems(honest, flags, gated, script) == []),
        ("every OTHER declared route in " + _rel(POLICY_YAML) + " passes the same predicate (so the rule can say "
         "YES to a file it reads)", len(others) >= 4 and
         all(route_problems(v, flags, gated, script) == [] for v in others.values())),
        # ── the gate derivation: transitive, and NOT vacuous ─────────────────────────────────────────────────
        ("the gate is found through a HELPER one call below the handler, so the closure is TRANSITIVE (the "
         "amend_args / shrink_args shape)", gated_flag_names(FIXTURE_SCRIPT, FIXTURE_FLAGS) == FIXTURE_GATED),
        ("an act whose handler reaches NO gate is NOT gated - the derivation can say NO as well as YES",
         "QUIET_FLAG" not in gated_flag_names(FIXTURE_SCRIPT, FIXTURE_FLAGS)),
        ("the declared gate call IS a function the entry point DEFINES (the join that makes the rule a proof, "
         "not a promise)",
         any(isinstance(n, ast.FunctionDef) and n.name in LICENCE_GATE_CALLS for n in ast.parse(script).body)),
        ("the declared rail path IS this file (a typed path would be a declaration with no referent)",
         DECLARED_ROUTES_RAIL == Path(__file__).resolve().relative_to(ROOT).as_posix()),
        ("the declared vocabulary module name IS the imported module's own name",
         vocabulary.__name__ == FLAG_VOCABULARY_MODULE),
        # ── DECLARED / READ ──────────────────────────────────────────────────────────────────────────────────
        ("a flag NO constant declares FIRES (a token typed into prose has no home to be renamed)",
         any("declared by NO constant" in p for p in route_problems(
             honest.replace("[--apply]", "--frobnicate"), flags, gated, script))),
        ("a flag whose constant the script never IMPORTS fires as a declaration with no consumer",
         any("does NOT import" in p for p in route_problems(
             script_path + " --quiet " + LICENCE_FLAG + " <D-id>", FIXTURE_FLAGS, FIXTURE_GATED,
             FIXTURE_SCRIPT.replace(", QUIET_FLAG", "")))),
        ("two constants for ONE flag is a fault, not a dict that quietly agrees with itself",
         flag_vocabulary('A: str = "--x"\nB: str = "--x"\n')[1] != [] and not vocabulary_problems),
        # ── SHAPE ────────────────────────────────────────────────────────────────────────────────────────────
        ("an INSTANCE pasted into a rule FIRES - a route states a shape, not a value",
         any("is a VALUE" in p for p in route_problems(
             honest.replace("<D-id>", "D-3292"), flags, gated, script))),
        ("an UNBALANCED optional group fires",
         any("unbalanced" in p or "OPEN" in p for p in route_problems(
             honest.replace("[--apply]", "[--apply"), flags, gated, script))),
        ("a NESTED optional group fires",
         any("NESTS" in p for p in route_problems(
             honest.replace("[--apply]", "[[--apply]]"), flags, gated, script))),
        ("a route that ENDS with the licence flag fires - the subject check looks at the NEXT token, and a "
         "route ending there has none",
         any("ENDS with" in p for p in route_problems(
             script_path + " --canonicalise-states " + LICENCE_FLAG, flags, gated, script))),
        ("a route that names NO FLAG at all fires - a bare script path is a note about an act, not an act",
         any("names NO FLAG" in p for p in route_problems(
             script_path, flags, gated, script))),
        ("a licence with NO subject fires - a licence that names nothing licenses nothing",
         any("not a value SLOT" in p for p in route_problems(
             script_path + " --canonicalise-states " + LICENCE_FLAG + " [--apply]", flags, gated, script))),
        # ── DISCOVERY: the subject set is derived, so a new route cannot arrive unrailed ──────────────────────
        ("a route key nested in a NEW block is DISCOVERED without extending any list",
         "newblock." + ROUTE_KEY_SUFFIX in route_keys({"newblock": {ROUTE_KEY_SUFFIX: "scripts/x.py"}})),
        ("a key named like a route that holds a NON-command is a FAULT, not a key quietly skipped",
         route_faults({"a_block": {ROUTE_KEY_SUFFIX: ["not", "a", "command"]}}, flags, gated)
         != []),
        # ── THE REPAIR EXIT: one cell, an identity that cannot move, and a fixpoint on the predicate ─────────
        ("the repair plan is QUIET on the live declaration and moves EXACTLY one cell",
         repaired_problems == [] and _dotted(yaml.safe_load(repaired_text), defect) == honest),
        ("the repair REFUSES a non-route key - it repairs a declaration, it never makes one",
         repair_plan(subject_text, "amendment.occurrences", honest, flags, gated)[1] != []),
        ("the repair REFUSES an IDENTITY move: pointing the grant at another act is a NEW declaration",
         any("IDENTITY" in p for p in repair_plan(
             subject_text, defect, honest.replace(route_tokens(honest)[1], route_tokens(others[sorted(others)[0]])[1]),
             flags, gated)[1])),
        ("the repair REFUSES to install a route the rail would refuse - the fixpoint that keeps it from widening "
         "a remedy", any("not an act the machine accepts" in p for p in repair_plan(
             text, defect, without_licence(str(honest)) + " [--apply]", flags, gated)[1])),
        # ── THE RAIL'S OWN REMEDY IS AN ACT ──────────────────────────────────────────────────────────────────
        ("the remedy this rail PRINTS is an INVOCATION the parser accepts - real script, declared and READ "
         "flags, the licence present", route_problems(repair_command(defect), flags, gated, script,
                                                      declared=False) == []),
        ("and that same remedy is NOT a valid DECLARATION, because it carries an instance - the two kinds of "
         "string are distinguished, never conflated",
         route_problems(repair_command(defect), flags, gated, script) != []),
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
