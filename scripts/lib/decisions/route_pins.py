"""The POLICY-PIN routes: --shrink-pins / --drop - which ids a policy pin list may no longer name.

WHY THIS IS NOT PART OF A REGISTRY ROUTE. Its SUBJECT is config/decisions_policy.yaml, not the register: the
pin lists are the declaration the vocabulary join reads, and `--canonicalise-states` can only pay a spelling
debt down once the pin protecting the old spelling is shrunk. `pin_readers` names who reads each pin, so a
shrink cannot silently orphan a reader (the BUG-542 class: a declaration that outlives its subject). Returns a
plan and a proved diff; the entry point writes.
"""

from __future__ import annotations

import re

import yaml

from .constants import DROP_FLAG, POLICY_YAML, ROOT


def pin_block() -> dict:
    """config/decisions_policy.yaml#pin_lists - the ONE home of "which lists may only SHRINK" (C12/D-2642).

    WHY A DECLARATION AND NOT A CONVENTION. Every pin list in that file is shrink-only in PROSE ("the list may
    only shrink") and MEASURED before D-3218 no machine could read the rule: a route that accepted ANY dotted key
    as its subject could shrink a PERMISSION instead of a PIN - `graph.in_force_states` is a list, and removing a
    member of it would make a citation rail accept less while every declaration still read as satisfied. So the
    subjects are DATA, the route reads them, and a key that is not in this block is refused rather than guessed.
    """
    return dict((yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}).get("pin_lists") or {})


def pin_lists() -> list[str]:
    """The dotted keys the policy DECLARES as shrink-only pin lists, read from its one home (C12/D-2642)."""
    return [str(k) for k in (pin_block().get("keys") or [])]


def pin_readers() -> list[str]:
    """The rails that READ these pins, read from the same block - so the route's obligation is not a literal.

    A route that printed a hand-typed list of readers would be a second home for the question "who consumes this
    file", and the printed obligation is exactly where BUG-376's unowned promise started (prose, and by nobody).
    """
    return [str(r) for r in (pin_block().get("readers") or [])]


def _dotted(doc: object, key: str) -> object:
    """Resolve a dotted key ('graph.pinned_supersession_ids') to its value, or None when it does not resolve."""
    node: object = doc
    for part in str(key).split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def _set_dotted(doc: dict, key: str, value: object) -> None:
    """Write a dotted key in place, so a plan can build the ONE document it expects to see afterwards."""
    parts = str(key).split(".")
    node: dict = doc
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def _unquote(value: str) -> str:
    """The scalar a YAML list item denotes, for the quoting styles a rules file actually uses."""
    out = str(value).strip()
    if len(out) >= 2 and out[0] == out[-1] and out[0] in ("'", '"'):
        out = out[1:-1]
    return out


def pin_plan(text: str, key: str, drops: list[str], declared: list[str] | None = None) -> tuple:
    """Return (would-be policy text, problems): ONE pin list SHRUNK by whole listed items, by BYTE SPLICE.

    THE DIFF IS THE PROOF, the same reasoning as --canonicalise-states and --set-state: the policy is 288 lines of
    comments, so re-emitting it would destroy the only explanation of WHY each rule exists - every value here has
    a paragraph saying what breaks without it. What this plan proves instead is (1) ONLY item lines of the NAMED
    list left the bytes, in EITHER list style the file uses (block and flow); (2) the list that remains is exactly
    the list minus the dropped tokens, in order; (3) the ARITHMETIC closes (n - drops == remaining); (4) no other
    key of the document moved by any value, and no top-level key moved at all.

    A token that is NOT in the list is a REFUSAL and never an addition (D-2645/D-3218): a route that could ADD a
    pin could declare debt to turn a rail green, which is the act the shrink-only direction exists to prevent. A
    list shape this route cannot PROVE (a quoted-vs-parsed mismatch, a multi-line item, a flow list carrying a
    comment) is also a refusal - a splice that guesses is the corruption this file's own notes keep naming.
    """
    lines = text.splitlines(keepends=True)
    declared_keys = pin_lists() if declared is None else list(declared)
    if key not in declared_keys:
        return text, [key + " is not a declared SHRINK-ONLY pin list in "
                      + POLICY_YAML.relative_to(ROOT).as_posix() + "#pin_lists.keys (" + ", ".join(declared_keys)
                      + ") - a route that could move ANY list could shrink a PERMISSION instead of a PIN"]
    if not drops:
        return text, ["no " + DROP_FLAG + " token - a shrink that removes nothing is a no-op declaration (D-405)"]
    dupes = sorted({d for d in drops if drops.count(d) > 1})
    if dupes:
        return text, ["dropped twice: " + ", ".join(dupes)]
    doc = yaml.safe_load(text) or {}
    current = _dotted(doc, key)
    if not isinstance(current, list):
        return text, [key + " does not resolve to a LIST in the bytes handed to this route"]
    drop_set = {str(d) for d in drops}
    absent = [d for d in drops if str(d) not in {str(v) for v in current}]
    if absent:
        return text, ["REFUSED as an ADDITION: " + ", ".join(absent) + " is not in " + key + " - this route may "
                      "only SHRINK a pin list (D-2645/D-3218), and declaring new debt is a decision, never a "
                      "repair"]
    leaf = key.split(".")[-1]
    pattern = re.compile(r"^(\s*)" + re.escape(leaf) + r":(\s*)(.*)$")
    hits = [i for i, line in enumerate(lines) if pattern.match(line)]
    if len(hits) != 1:
        return text, ["this route needs " + leaf + " to appear EXACTLY once in the file and it appears "
                      + str(len(hits)) + " time(s) - a shape it cannot prove is a shape it refuses"]
    at = hits[0]
    match = pattern.match(lines[at])
    lead, gap, tail = match.group(1), match.group(2), match.group(3)
    new_lines: list[str] = []
    if tail.strip().startswith("["):
        inner = tail.strip()
        if "#" in inner or not inner.endswith("]"):
            return text, ["the flow list on line " + str(at + 1) + " carries a comment or is unterminated - a "
                          "shape this route refuses rather than guesses"]
        raw_items = [x.strip() for x in inner[1:-1].split(",") if x.strip()]
        if [_unquote(x) for x in raw_items] != [str(v) for v in current]:
            return text, ["the items on line " + str(at + 1) + " do not equal the list YAML parses from them - "
                          "this route will not splice a shape it cannot prove"]
        kept = [x for x in raw_items if _unquote(x) not in drop_set]
        ending = lines[at][len(lines[at].rstrip("\r\n")):]
        new_lines = lines[:at] + [lead + leaf + ":" + gap + "[" + ", ".join(kept) + "]" + ending] + lines[at + 1:]
    elif not tail.strip() or tail.strip().startswith("#"):
        item_re = re.compile(r"^(\s*)-\s+(\S.*?)\s*$")
        base: str | None = None
        items: list[tuple[int, str]] = []
        i = at + 1
        while i < len(lines):
            item = item_re.match(lines[i])
            if not item:
                break
            if base is None:
                base = item.group(1)
            if item.group(1) != base:
                break
            items.append((i, _unquote(item.group(2))))
            i += 1
        if [v for _i, v in items] != [str(v) for v in current]:
            return text, ["the item LINES of " + key + " (" + str(len(items)) + ") do not equal the list YAML "
                          "parses from them (" + str(len(current)) + ") - a quoted or multi-line item is a shape "
                          "this route refuses rather than guesses"]
        removed = {i for i, v in items if v in drop_set}
        if len(removed) != len(drop_set):
            return text, ["internal: " + str(len(removed)) + " line(s) carry " + str(len(drop_set)) + " token(s)"]
        kept_lines = [line for j, line in enumerate(lines) if j not in removed]
        if len(removed) == len(items):
            #: THE LAST ITEM (BUG-1191 limb b, MEASURED 2026-11-02). A block list emptied by removing its final
            #: item leaves `leaf:` followed by no items, which PARSES AS None - so the plan refused its own last
            #: step ("the splice changed something OTHER than <key>") and NO block-style pin could reach zero.
            #: A pin that cannot reach zero is not debt, it is a permanent declaration - and every obligation this
            #: repo prints as "shrink <key> to []" was printing an act this route refused. The emptied list is
            #: therefore rendered as the EXPLICIT empty flow list, which parses to exactly the planned `[]`: the
            #: proof is unchanged, because the route still compares the whole document to the document it expects.
            ending = lines[at][len(lines[at].rstrip("\r\n")):]
            kept_lines[at] = lead + leaf + ": []" + ending
        new_lines = kept_lines
    else:
        return text, [key + " is neither a block list nor a flow list - this route only moves a list it can prove"]
    new_text = "".join(new_lines)
    expected = yaml.safe_load(text) or {}
    _set_dotted(expected, key, [v for v in current if str(v) not in drop_set])
    post = yaml.safe_load(new_text) or {}
    if post != expected:
        return text, ["the splice changed something OTHER than " + key + " - refusing"]
    if [str(k) for k in post] != [str(k) for k in doc]:
        return text, ["a TOP-LEVEL key moved - refusing"]
    remaining = _dotted(post, key)
    if not isinstance(remaining, list) or len(remaining) != len(current) - len(drops):
        return text, ["the arithmetic does not close: " + str(len(current)) + " - " + str(len(drops)) + " is not "
                      + str(len(remaining) if isinstance(remaining, list) else "a list")]
    return new_text, []
