"""The SPELLING route: --canonicalise-states - pay down a state spelling the policy no longer uses,
by an in-place splice of the pinned ids only (BUG-583, D-2645).

WHY THIS IS A ROUTE AND NOT A REPAIR. The vocabulary join (see `vocabulary`) can SEE that a record spells a
state the policy has retired, and a fatal rail may not be satisfied by a hand edit outside `write_guard` (the
bypass BUG-1183 names). So the act is a declared route with a PROVED minimal diff: `state_cell_problems` proves
every target names a real record before a byte moves, and `splice_problems` proves that AFTER the splice exactly
the declared cells moved and nothing else. THE DIFF IS THE PROOF. Returns a plan; the entry point writes.
"""

from __future__ import annotations

import yaml

from .constants import ID_LINE_RE
from .vocabulary import canonical_state, normalized_id


def state_cell_problems(decisions: list, targets: list[str]) -> list[str]:
    """Every reason a set of PINNED ids may NOT be canonicalised - asked of the record BEFORE a byte moves.

    The pin in config/decisions_policy.yaml#state_vocabulary is a DEBT declaration and SHRINK-ONLY: a target that
    no longer exists, or that is canonical already, must RED rather than be silently satisfied - a pin that can
    never be paid down is a permanent exemption wearing a debt's clothes (D-405/BUG-583).
    """
    problems: list[str] = []
    want = [str(t) for t in targets]
    if len(set(want)) != len(want):
        problems.append("the pin names an id twice: " + str(sorted(want)))
    index = {normalized_id(r): r for r in decisions if isinstance(r, dict)}
    for target in want:
        record = index.get(target)
        if record is None:
            problems.append(target + ": pinned as a legacy spelling, but no record carries that id - a pin that "
                            "names nothing cannot be canonicalised (D-405/BUG-583)")
            continue
        if str(record.get("state") or "").strip() == canonical_state(record):
            problems.append(target + ": is canonical ALREADY - the pin describes nothing now, so shrink the pin "
                            "rather than rewriting a canonical cell (D-405/BUG-583)")
    return problems


def splice_problems(pre_decls: list, post_decls: list, targets: list[str]) -> list[str]:
    """Prove a canonicalising splice touched the PINNED state cells and NOTHING else.

    WHY THIS FUNCTION IS THE WHOLE LICENCE. config/decisions.yaml is append_only with a PREFIX receipt and no
    writer may rewrite a key in place (D-2655). An in-place route therefore has to EARN the exception instead of
    being granted one, and it earns it by proving three things about the WOULD-BE bytes BEFORE the write: the id
    set is unmoved (a canonicalisation may touch a state, never a record); no cell moved that the pin did not name
    (a route that can move an unpinned cell is a licence to rewrite the registry); and the registry is canonical
    EVERYWHERE afterwards, which is what lets the pin shrink to empty and the reader's rule become universal.
    """
    problems: list[str] = []
    pin = {str(t) for t in targets}
    pre = {normalized_id(r): r for r in pre_decls if isinstance(r, dict)}
    post = {normalized_id(r): r for r in post_decls if isinstance(r, dict)}
    if set(pre) != set(post):
        return ["the splice moved the registry's ID SET (" + str(sorted(set(pre) ^ set(post))) + ") - a "
                "canonicalisation may touch a state, never a record (C21/BUG-583)"]
    moved = sorted(i for i in post if str(pre[i].get("state")) != str(post[i].get("state")))
    extra = [i for i in moved if i not in pin]
    if extra:
        problems.append("the splice moved the state of " + str(extra) + ", which the pin never named - an in-place "
                        "route that can move a cell nobody pinned is a licence to rewrite an append_only registry "
                        "(D-2655/BUG-583)")
    unpinned = [i for i in sorted(post) if str(post[i].get("state") or "").strip() != canonical_state(post[i])]
    if unpinned:
        problems.append("the would-be registry still spells " + str(unpinned) + " non-canonically, so the pin "
                        "could NOT shrink after this write - the only reason this route exists would not be met "
                        "(BUG-583)")
    for i in sorted(post):
        rest_pre = {k: v for k, v in pre[i].items() if k != "state"}
        rest_post = {k: v for k, v in post[i].items() if k != "state"}
        if rest_pre != rest_post:
            problems.append(i + ": the splice moved a key OTHER than `state:` - a canonicalisation edits ONE "
                            "governed value, never a record (D-2655/BUG-583)")
    return problems


def canonicalise_plan(text: str, targets: list[str]) -> tuple[str, list[str]]:
    """Return (would-be registry text, problems): the PINNED `state:` cells replaced by BYTE SPLICE.

    WHY A SPLICE AND NOT A RE-RENDER (the D-2655 HALF B lesson). Re-emitting the registry through the YAML
    emitter would produce a document that merely happens to parse: every line of 9,800 would be a new byte, the
    diff would be unreadable, and any hand-authored formatting or ordering would be lost. The splice rewrites the
    `state:` LINE of a pinned record and nothing else, so THE DIFF IS THE PROOF - which is exactly what a writer
    touching a cell of an append_only artifact has to show before it may write.
    """
    data = yaml.safe_load(text) or {}
    decisions = [r for r in (data.get("decisions") or []) if isinstance(r, dict)]
    problems = state_cell_problems(decisions, targets)
    if problems:
        return text, problems
    pin = {str(t) for t in targets}
    index = {normalized_id(r): r for r in decisions}
    lines = text.split(chr(10))
    starts = [i for i, ln in enumerate(lines) if ln.startswith("- id: ")]
    blocks: dict[str, tuple[int, int]] = {}
    for at, start in enumerate(starts):
        end = starts[at + 1] if at + 1 < len(starts) else len(lines)
        match = ID_LINE_RE.match(lines[start])
        if match:
            blocks[normalized_id({"id": match.group(1)})] = (start, end)
    missing = sorted(pin - set(blocks))
    if missing:
        problems.append(str(missing) + ": pinned id(s) whose bare `- id:` record block this route cannot locate - "
                        "refusing rather than rewriting a cell by guesswork (C16/BUG-583)")
        return text, problems
    moves: list[tuple[int, str]] = []
    for target in sorted(pin):
        start, end = blocks[target]
        cells = [i for i in range(start, end) if lines[i].startswith("  state: ")]
        if len(cells) != 1:
            problems.append(target + ": carries " + str(len(cells)) + " `  state: ` cell(s) at record indent - the "
                            "route replaces exactly one cell per pinned record (C16/BUG-583)")
            continue
        cell = cells[0]
        try:
            raw = yaml.safe_load(lines[cell][len("  state: "):].strip())
        except yaml.YAMLError as exc:
            problems.append(target + ": the `state:` cell does not parse (" + type(exc).__name__ + ") - a cell "
                            "this route cannot read is not a cell it may rewrite (C16)")
            continue
        if str(raw) != str(index[target].get("state")):
            problems.append(target + ": the `state:` line parses to " + repr(raw) + " but the record's state is "
                            + repr(index[target].get("state")) + " - refusing to rewrite a cell that does not "
                            "match the record (C16/BUG-583)")
            continue
        moves.append((cell, "  state: " + canonical_state(index[target])))
    if problems:
        return text, problems
    out = list(lines)
    for cell, new_line in moves:
        out[cell] = new_line
    touched = sum(1 for a, b in zip(lines, out, strict=False) if a != b)
    if len(out) != len(lines) or touched != len(moves):
        return text, ["the splice moved " + str(touched) + " line(s), not the " + str(len(moves)) + " pinned "
                      "cell(s) - an edit that changes a line it did not declare is not a canonicalisation (C16)"]
    new_text = chr(10).join(out)
    post = [r for r in ((yaml.safe_load(new_text) or {}).get("decisions") or []) if isinstance(r, dict)]
    return new_text, splice_problems(decisions, post, targets)
