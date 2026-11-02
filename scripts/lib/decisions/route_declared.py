"""The DECLARED-ROUTE join: every command line this repo PRINTS must be an act the machine ACCEPTS (BUG-1192).

WHY (the class, not the instance). MEASURED 2026-11-02, on the policy that governs this register:
config/decisions_policy.yaml#state_vocabulary.canonicalisation_route declared

    'scripts/recompute_decision_summary.py --canonicalise-states [--apply]'

and running that string verbatim returns

    FAIL-CLOSED: --canonicalise-states requires --because <D-id>: it moves bytes INSIDE the receipted region of
    an append_only artifact, and an act with no owner is a favour (C12/D-2655/D-2972).

So the ONE remedy the policy printed for its own spelling debt was an act the machine refuses - and it printed
it under a heading that says "the ONLY sanctioned in-place edit". A reader who follows it gets a refusal; a
reader who does not follow it gets silence. BUG-1187 is the same defect one artifact over (a decision record
printed `rebaseline decisions` where the key is `decisions_registry`). The class is not a typo: it is that
NOTHING joined a printed command to the parser that must accept it. `audit_flag_consumers.py` audits config
FLAGS, `resolve_route.py` resolves capability commands, and the route strings in the policy - the commands a
human is actually told to run - had no reader at all.

WHAT THIS MODULE PROVES, for each declared route. Four arms, each decidable from the tree:

  DECLARED  every `--flag` token equals the VALUE of a constant in the declared vocabulary home. A flag typed
            into prose is a token with no home: rename the constant and the printed command rots silently, which
            is BUG-1187's mechanism with a different victim.
  READ      the script the route names must IMPORT that constant from the vocabulary home (AST). A constant that
            exists but is no longer read is the "declaration with no consumer" this repo already refuses
            elsewhere - and it is exactly the state a route reaches after the script drops an option.
  LICENCE   the requirement is DERIVED from the code, never declared a second time. For each route flag, the
            handler the script's own dispatch chain calls is found (AST), its TRANSITIVE closure inside the
            module is taken (cycle-safe, no depth limit), and if any function in that closure refuses for want
            of the licence - it calls the declared gate call, or names the licence constant - then the route
            MUST carry the licence flag and a subject. This is the arm that catches the live defect, and it
            catches it WITHOUT a table saying "these routes need a licence": a table would be a second home for
            a fact the script already states every time it refuses.
  SHAPE     brackets balance and are not nested, and every non-flag slot is a PLACEHOLDER. A route declares a
            FORM; a route carrying `D-3292` instead of `<D-id>` is a command that works exactly once and reads
            like a rule forever.

WHAT IS DELIBERATELY NOT PROVED, because a silent limitation is a lie. THE SUBJECT SET IS A KEY SUFFIX: a route
must be the value of a key whose LEAF ends in `route`. A PLURAL key (`routes:`) or a differently-named key holding a
command is therefore OUT OF SCOPE, so the file's idiom is `<subject>_route` / `route:`, and a future author who
invents a third spelling loses coverage silently - which is why the rule is stated here instead of implied. ARITY is
also not proved: `--canonicalise-states [--apply]`
is legal (its subject comes from the licence flag) and `--amend <D-id>` is legal (positional), so "a flag must
be followed by a value" is FALSE on this corpus and a rule that demanded it would refuse correct routes. Arity
would need a per-flag declaration, i.e. a second home for what each parser already knows (D-2646). The licence
arm covers the one arity fact that has teeth (a licence with no subject is refused).

THE REPAIR, AND WHY IT LIVES HERE. A rail whose finding has no route is a DEAD END (C27), and this rail's
subject is inside an artifact declared `mutability: append_only` whose ONLY declared exception is `--shrink-pins`
- which may only SHRINK a pin list, so a route string had no legal repair at all (the BUG-1183 bypass a hand
edit would be). `repair_plan` is that exit: ONE dotted route key, ONE value read from a FILE, an IDENTITY that
may not move (the script and the act), a whole-document comparison, and - the fixpoint that makes it safe - the
NEW value must pass `route_problems` itself, so the repair can never install a declaration the rail would
refuse. The exception is declared where exceptions belong, in config/artifact_ownership.yaml, and the command
is NOT declared in the policy: a route string that declares its own repairer would be a second home for the
repairer's command, whose ONE home is the constants plus the remedy the rail PRINTS (and one control proves the
printed remedy is itself an act the parser accepts).
"""

from __future__ import annotations

import ast
import copy

import yaml

from .constants import (
    AMEND_NEW_FLAG,
    APPLY_FLAG,
    ELLIPSIS_TOKEN,
    FLAG_VOCABULARY_MODULE,
    LICENCE_FLAG,
    LICENCE_GATE_CALLS,
    OPTIONAL_CLOSE,
    OPTIONAL_OPEN,
    PLACEHOLDER_CLOSE,
    PLACEHOLDER_OPEN,
    POLICY_YAML,
    REPAIR_ROUTE_FLAG,
    ROOT,
    ROUTE_IDENTITY_TOKENS,
    ROUTE_KEY_SUFFIX,
    ROUTE_SCRIPT_PREFIX,
    VOCABULARY_PATH,
    WRITER,
)

#: The dotted-resolution primitives of the policy routes are already ONE home (`route_pins` resolves the same
#: shaped keys for `--shrink-pins`). A second copy here would be a second home for "what a dotted key means"
#: (D-2646) - so they are imported, deliberately, from the sibling that owns them.
from .route_pins import _dotted, _set_dotted


def _rel(path) -> str:
    """A repo-relative label for a path, so a message never prints an absolute machine path (C11)."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def policy_text() -> str:
    """The policy's bytes, read from the ONE home the vocabulary declares (C12) - never a literal path."""
    return POLICY_YAML.read_text(encoding="utf-8")


def policy_document(text: str | None = None) -> dict:
    """The policy as a mapping; fail closed on anything else, because an empty subject set reads as green."""
    doc = yaml.safe_load(policy_text() if text is None else text)
    if not isinstance(doc, dict):
        raise SystemExit("FAIL-CLOSED (route_declared): " + _rel(POLICY_YAML) + " is not a mapping - a route "
                         "join with no subject decides nothing")
    return doc


def route_keys(doc: dict | None = None) -> list[str]:
    """Every dotted key whose LEAF name ends with the declared suffix - DERIVED, never declared again.

    WHY DERIVED AND NOT A LIST. A declared subject list (`#pin_lists.keys`) is right where the SUBJECTS must
    also be closed against a wider permission: a route could otherwise shrink a permission instead of a pin.
    Here the risk is the opposite one - a NEW route added to the file must be railed automatically, because a
    subject list that a session forgets to extend loses coverage SILENTLY, which is the defect the rail
    registry's own schema warns about (BUG-837). The suffix is the rule, so a route is either named like one or
    is not a route.
    """
    found: list[str] = []

    def walk(node: object, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                here = path + "." + str(key) if path else str(key)
                if str(key).lower().endswith(ROUTE_KEY_SUFFIX):
                    found.append(here)
                walk(value, here)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, path + "[" + str(index) + "]")

    walk(policy_document() if doc is None else doc, "")
    return sorted(found)


def route_strings(doc: dict | None = None) -> dict[str, str]:
    """The declared route commands, keyed by dotted path - one entry per route key the file carries."""
    document = policy_document() if doc is None else doc
    out: dict[str, str] = {}
    for key in route_keys(document):
        value = _dotted(document, key)
        if isinstance(value, str):
            out[key] = value
    return out


def _constant_flags(text: str) -> list[tuple[str, str]]:
    """Every module-level `NAME: str = "--value"` in the vocabulary home, as (name, value), in file order."""
    tree = ast.parse(text)
    out: list[tuple[str, str]] = []
    for node in tree.body:
        if not isinstance(node, ast.AnnAssign) or not isinstance(node.target, ast.Name):
            continue
        if not isinstance(node.value, ast.Constant) or not isinstance(node.value.value, str):
            continue
        if not str(node.value.value).startswith("--"):
            continue
        out.append((node.target.id, str(node.value.value)))
    return out


def flag_vocabulary(text: str) -> tuple[dict[str, str], list[str]]:
    """Return ({flag value: constant name}, problems).

    TWO CONSTANTS FOR ONE FLAG IS ONE FACT WITH TWO NAMES (D-2646) and it is also a SILENT trap for this module:
    a value-keyed map would keep whichever came last and the rail would then prove things about a name nobody
    reads. So a duplicate value is a FAULT here rather than a dict that quietly agrees with itself.
    """
    problems: list[str] = []
    values: dict[str, str] = {}
    for name, value in _constant_flags(text):
        if value in values and values[value] != name:
            problems.append(value + " is declared TWICE (" + values[value] + ", " + name + ") - one flag, one "
                            "constant: this map is keyed by the VALUE, so the second would silently win")
            continue
        values[value] = name
    return values, problems


def _defs(tree: ast.AST) -> dict[str, ast.AST]:
    """Module-level function definitions by name - the nodes the dispatch chain and the closures are read from."""
    return {n.name: n for n in getattr(tree, "body", []) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _names_in(node: ast.AST) -> set[str]:
    """Every identifier referenced anywhere inside `node` (names only; attributes are not the constant)."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _calls_in(node: ast.AST) -> set[str]:
    """Every function CALLED by bare name inside `node` - the edges the transitive closure walks."""
    return {n.func.id for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}


def dispatch_handlers(text: str) -> dict[str, str]:
    """{flag constant NAME: handler function name} from the script's own `if <FLAG> in argv: return <handler>`.

    Read from the source rather than from a table, because the dispatch chain IS the decision about which act a
    flag performs. A flag whose constant exists but is never dispatched is not a route at all - it is a name.
    """
    tree = ast.parse(text)
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        compare = node.test
        if not any(isinstance(op, ast.In) for op in compare.ops):
            continue
        left = compare.left
        if not isinstance(left, ast.Name):
            continue                       # a STRING literal is not a declared flag (--mint, --check, --selftest)
        if not any(isinstance(c, ast.Name) and c.id == "argv" for c in compare.comparators):
            continue
        for stmt in node.body:
            if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Call):
                func = stmt.value.func
                if isinstance(func, ast.Name):
                    out[left.id] = func.id
    return out


def closure_names(text: str, start: str) -> set[str]:
    """The TRANSITIVE set of functions reachable from `start` inside the module, cycle-safe and depth-free.

    NO DEPTH LIMIT, deliberately: a licence gate two calls below a handler is exactly as binding as one written
    in the handler, and a depth constant would make the rail's answer depend on how the author happened to factor
    the code - a rule that changes when nobody changed a rule. Recursion is bounded by the module's own function
    set, so this terminates.
    """
    defs = _defs(ast.parse(text))
    seen: set[str] = set()
    stack = [start] if start in defs else []
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        for called in _calls_in(defs[name]):
            if called in defs and called not in seen:
                stack.append(called)
    return seen


def gated_flag_names(text: str, flags: dict[str, str]) -> set[str]:
    """The flag CONSTANTS whose act refuses without the licence - DERIVED from the closure, not declared.

    A handler is licence-gated when anything reachable from it calls the declared gate call, or names the
    licence constant (the two shapes the entry point actually uses: `in_place_licence(argv, FLAG)` and a
    `missing = [...]` list that names LICENCE_FLAG). If the licence constant itself has no home in the
    vocabulary the set is EMPTY and the rail would be silently toothless, so that is raised, never returned.
    """
    licence_name = flags.get(LICENCE_FLAG, "")
    if not licence_name:
        raise SystemExit("FAIL-CLOSED (route_declared): the vocabulary home declares no constant for "
                         + LICENCE_FLAG + " - a licence rule with no constant is a rule with no subject")
    defs = _defs(ast.parse(text))
    gated: set[str] = set()
    for const, handler in dispatch_handlers(text).items():
        reachable = closure_names(text, handler)
        for name in reachable:
            node = defs.get(name)
            if node is None:
                continue
            if licence_name in _names_in(node) or _calls_in(node) & set(LICENCE_GATE_CALLS):
                gated.add(const)
                break
    return gated


def imported_names(text: str, module: str) -> set[str]:
    """The names a module imports FROM `module` - the join that makes "the script reads this constant" a proof."""
    out: set[str] = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.ImportFrom) and str(node.module or "") == module:
            out |= {alias.name for alias in node.names}
    return out


def route_tokens(route: str) -> list[str]:
    """Tokenise a declared route: brackets become their own tokens so an OPTIONAL GROUP is a shape, not a word."""
    return (str(route).replace(OPTIONAL_OPEN, " " + OPTIONAL_OPEN + " ")
            .replace(OPTIONAL_CLOSE, " " + OPTIONAL_CLOSE + " ").split())


def _is_placeholder(token: str) -> bool:
    """A value SLOT: `<D-id>`, `<file>`, `<dotted.key>` - a form, never an instance."""
    return (len(token) > len(PLACEHOLDER_OPEN) + len(PLACEHOLDER_CLOSE)
            and token.startswith(PLACEHOLDER_OPEN) and token.endswith(PLACEHOLDER_CLOSE))


def route_problems(route: str, flags: dict[str, str], gated: set[str],
                   script_text: str | None = None, declared: bool = True) -> list[str]:
    """Every way a route is not an act the machine accepts; `[]` when it is.

    TWO KINDS OF STRING, ONE PREDICATE (measured on the first control run, 2026-11-02). A DECLARATION states a
    FORM: its slots are placeholders, because a rule carrying `D-3292` works exactly once while reading like a
    rule forever. A REMEDY is an INSTANCE: it must be runnable, so it carries the real key or the real id - and
    refusing it for carrying one would forbid the only string a reader can paste. The two arms that demand
    placeholders are therefore gated on `declared`; every other arm (the script exists, each flag is declared and
    READ, the licence wherever the handler demands one, brackets balanced) applies to BOTH, which is what makes
    "the remedy this rail prints is an act the parser accepts" a checkable claim instead of a hope.

    The script is read ONCE by the caller (this runs in a loop over every declared route) and handed in; when it
    is omitted the script the route NAMES is read here, which is what the repair route wants (it must judge a
    candidate value against the code as it stands, not against a cached copy).
    """
    problems: list[str] = []
    tokens = route_tokens(route)
    if not tokens:
        return ["the route is EMPTY - a declaration with no command is prose wearing a command's key"]
    script = tokens[0]
    if not script.startswith(ROUTE_SCRIPT_PREFIX):
        return ["the route begins " + repr(script) + ", which is not a script path under " + ROUTE_SCRIPT_PREFIX
                + " - a route names the act that performs it"]
    path = ROOT / script
    if not path.is_file():
        return ["the route names " + script + ", which does not exist in this tree - a printed remedy that "
                "cannot be found is the BUG-1187 shape"]
    text = path.read_text(encoding="utf-8") if script_text is None else script_text
    imported = imported_names(text, FLAG_VOCABULARY_MODULE)
    present: list[str] = []
    depth = 0
    after_licence = False
    for token in tokens[1:]:
        if after_licence:
            after_licence = False
            if declared and not _is_placeholder(token):
                problems.append("the token after " + LICENCE_FLAG + " is " + repr(token) + ", which is not a "
                                "value SLOT (" + PLACEHOLDER_OPEN + "... " + PLACEHOLDER_CLOSE + ") - a licence "
                                "names a form, and a licence with no subject licenses nothing (D-2972)")
        if token == OPTIONAL_OPEN:
            depth += 1
            if depth > 1:
                problems.append("the route NESTS an optional group - a shape this rule cannot state")
            continue
        if token == OPTIONAL_CLOSE:
            depth -= 1
            if depth < 0:
                problems.append("the route closes an optional group it never opened - the printed shape is "
                                "unbalanced, so a reader cannot tell what is required")
                depth = 0
            continue
        if token == ELLIPSIS_TOKEN:
            continue
        if token.startswith("--"):
            name = flags.get(token)
            if name is None:
                problems.append(token + " is declared by NO constant in " + FLAG_VOCABULARY_MODULE + " - a flag "
                                "typed into prose is a token with no home, so renaming the real one leaves this "
                                "command pointing at nothing (the BUG-1187 mechanism)")
                continue
            if name not in imported:
                problems.append(token + " resolves to " + name + ", which " + script + " does NOT import from "
                                + FLAG_VOCABULARY_MODULE + " - a constant the route names and the script never "
                                "reads is a declaration with no consumer")
            present.append(name)
            if token == LICENCE_FLAG and not after_licence:
                after_licence = True
            continue
        if _is_placeholder(token) or not declared:
            continue
        problems.append(repr(token) + " is a VALUE in a declared route - a route states a SHAPE, and a rule that "
                        "carries an instance works exactly once while reading like a rule forever")
    if depth != 0:
        problems.append("the route leaves " + str(depth) + " optional group(s) OPEN - the printed shape is "
                        "unbalanced")
    #: TWO HOLES IN THE FIRST VERSION, both found by re-reading the predicate against what it CLAIMS (2026-11-02).
    #: (1) A route ENDING in the licence flag passed, because the subject check looks at the NEXT token and there
    #: was none - so `... --because` was a licence with no subject, the one shape D-2972 exists to refuse. (2) A
    #: route that is a BARE SCRIPT PATH passed with zero flags, so a key holding nothing but `scripts/x.py` read as
    #: an act; every act this file sanctions is a FLAG, and the identity rule in `repair_plan` already needed two
    #: tokens, so the rail was the weaker of the two. Both are now refused, and both are vacuous on the live corpus
    #: (5 of 5 declared routes carry a flag and a licensed subject), which is exactly when a hole is cheap to close.
    if after_licence:
        problems.append("the route ENDS with " + LICENCE_FLAG + " - a licence with no subject licenses nothing "
                        "(D-2972)")
    if not present:
        problems.append("the route names NO FLAG, so it names no ACT - every act this file sanctions is a flag, "
                        "and a bare script path is indistinguishable from a note about one")
    licence_present = flags.get(LICENCE_FLAG) in present
    for name in present:
        if name in gated and not licence_present:
            problems.append(name + " is LICENCE-GATED in " + script + " (its handler refuses without "
                            + LICENCE_FLAG + ") but the declared route does not carry " + LICENCE_FLAG
                            + " <D-id> - the remedy the file prints would fail closed, which is exactly the "
                            "defect this rule exists for (BUG-1192/D-2972)")
    return problems


def vocabulary_flags() -> tuple[dict[str, str], list[str]]:
    """The declared flag vocabulary, read from the module's own declared path - never a typed filename (C12)."""
    return flag_vocabulary(VOCABULARY_PATH.read_text(encoding="utf-8"))


def entry_point_gated(flags: dict[str, str]) -> set[str]:
    """The licence-gated flag constants of THIS entry point, derived from its own source (`WRITER`).

    The route that repairs a declaration must judge a candidate against the code AS IT STANDS, so it derives the
    gate rather than receiving a set from a caller who might not have derived it at all.
    """
    return gated_flag_names((ROOT / WRITER).read_text(encoding="utf-8"), flags)


def repair_command(key: str) -> str:
    """The remedy this rail PRINTS for a refused declaration - built from the declared vocabulary, never typed.

    A rail whose finding carries no act is a dead end (C27), and a remedy typed as a literal in a message is a
    second home for the route it names. One control feeds THIS string back through `route_problems`, so the
    rail's own remedy is subject to the rule it enforces.
    """
    return (WRITER + " " + REPAIR_ROUTE_FLAG + " " + key + " " + AMEND_NEW_FLAG
            + " <file> " + LICENCE_FLAG + " <D-id> [" + APPLY_FLAG + "]")


def repair_plan(text: str, key: str, new_value: str, flags: dict[str, str], gated: set[str],
                declared: list[str] | None = None) -> tuple:
    """Return (would-be policy text, problems): ONE declared route string REPAIRED, by BYTE SPLICE.

    THE FIVE THINGS IT PROVES, in the order it refuses:
      (1) the key is a DECLARED route key (`route_keys`) - a repair of a non-route cell is a different act;
      (2) the value it replaces occurs EXACTLY ONCE in the bytes - a span that appears twice cannot be repaired
          by intention (the --amend rule, C16: the writer would choose which one to move without being able to
          see it);
      (3) the route's IDENTITY does not move: the first `ROUTE_IDENTITY_TOKENS` tokens (script, act) are equal.
          A repair fixes the ARGUMENTS of an existing grant; re-pointing the grant at another script or another
          act is a NEW declaration, and a new declaration is not a correction of an old one;
      (4) the NEW value passes `route_problems` - the fixpoint that makes this route safe. A repair may not
          install a declaration the rail would refuse, so it can never be used to widen a printed remedy, and
          the wall it could otherwise walk through (removing a licence from a gated route) is closed by the
          same arm that catches the defect it was built to fix;
      (5) NO OTHER PATH MOVED: the parsed document is compared WHOLE against the document built by setting only
          that one dotted key, and a top-level key may not move - so a spliced byte that happened to be outside
          the value (a stray quote, a shifted comment) is refused rather than discovered later.
    Nothing is written here: the entry point proves these, prints, and writes on --apply.
    """
    document = policy_document(text)
    declared_keys = route_keys(document) if declared is None else list(declared)
    if key not in declared_keys:
        return text, [key + " is not a DECLARED route key in " + _rel(POLICY_YAML) + " (the route keys are "
                      + (", ".join(declared_keys) if declared_keys else "NONE") + ") - this route repairs a "
                      "declaration, it never makes one"]
    current = _dotted(document, key)
    if not isinstance(current, str):
        return text, [key + " does not resolve to a STRING in the bytes handed to this route"]
    value = str(new_value)
    if "\n" in value or "\r" in value:
        return text, ["the replacement is more than ONE line - a declared route is one command line, and a "
                      "multi-line value would be spliced into YAML the plan cannot prove"]
    if value == current:
        return text, [key + " already reads exactly that - a repair that changes nothing is a no-op act (D-405)"]
    count = text.count(current)
    if count != 1:
        return text, [key + " occurs " + str(count) + " time(s) in the file - this route needs EXACTLY one, "
                      "because a span that appears twice cannot be repaired by intention (C16)"]
    old_tokens, new_tokens = route_tokens(current), route_tokens(value)
    if len(old_tokens) < ROUTE_IDENTITY_TOKENS or len(new_tokens) < ROUTE_IDENTITY_TOKENS:
        return text, [key + " or its replacement is too short to carry an identity (script + act)"]
    if old_tokens[:ROUTE_IDENTITY_TOKENS] != new_tokens[:ROUTE_IDENTITY_TOKENS]:
        return text, ["the repair moves the route's IDENTITY: " + " ".join(old_tokens[:ROUTE_IDENTITY_TOKENS])
                      + " -> " + " ".join(new_tokens[:ROUTE_IDENTITY_TOKENS]) + ". A repair fixes the arguments "
                      "of an existing grant; pointing a grant at another script or another act is a NEW "
                      "declaration with its own licence (BUG-1192)"]
    candidate_problems = route_problems(value, flags, gated)
    if candidate_problems:
        return text, ["the replacement is not an act the machine accepts, so installing it would only move the "
                      "defect: " + "; ".join(candidate_problems)]
    at = text.index(current)
    new_text = text[:at] + value + text[at + len(current):]
    expected = copy.deepcopy(document)
    _set_dotted(expected, key, value)
    post = yaml.safe_load(new_text) or {}
    if post != expected:
        return text, ["the splice changed something OTHER than " + key + " - refusing"]
    if [str(k) for k in post] != [str(k) for k in document]:
        return text, ["a TOP-LEVEL key moved - refusing"]
    if _dotted(post, key) != value:
        return text, [key + " does not read back as the planned value from the spliced bytes"]
    return new_text, []
