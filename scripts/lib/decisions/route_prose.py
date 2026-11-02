"""The PROSE route: --amend - ONE span of ONE cell of ONE record, proved minimal (BUG-1184/D-3286).

WHY THIS ROUTE IS NEEDED AT ALL. config/decisions_policy.yaml#citation declares the D-token join FATAL
(`report_only: false`), so a record that misspells an id makes the repository red; and before this route every
declared byte-moving act wrote a `state:` cell, a policy pin or an APPEND, so the only way to repair prose was
a hand edit outside `write_guard` - the bypass BUG-1183 names. A fatal rail whose subject cannot be repaired is
a dead end (C27).

THE NARROWNESS IS THE RULE, and `amend_plan` enforces it rather than trusting intention: the span must occur
exactly the declared number of times (a writer may never choose between two identical spans it cannot see,
C16), it must lie inside the named record, it may not cover `id:` (an id is MINTED) and may not move `state:`
(that cell belongs to --set-state), and it may not exceed #amendment.max_bytes. `amend_proof` re-derives the
registry and proves exactly one record and exactly one cell moved. Returns a plan; the entry point writes.
"""

from __future__ import annotations

import re

import yaml

from .constants import (
    AMEND_REFUSED_KEYS,
    ID_LINE_RE,
    POLICY_YAML,
    ROOT,
    SET_STATE_FLAG,
)
from .registry import record_problems
from .vocabulary import normalized_id, spelling_problems, vocabulary_problems


def amendment_rule() -> dict:
    """The amendment route's DECLARED home and limits, read from config/decisions_policy.yaml#amendment (C12).

    WHY A POLICY BLOCK AND NOT A DOCSTRING. An in-place edit of an append_only artifact is a RULE, not a
    capability: it lives where a reader can FAIL on it, so a writer cannot grant itself the exception by being
    willing to take it (D-2655/BUG-583). Returning {} is therefore NOT "no limits": amend_plan REFUSES when the
    route is undeclared, because an undeclared route is exactly the favour this block exists to replace.
    """
    if not POLICY_YAML.exists():
        return {}
    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    return dict(policy.get("amendment") or {})


def rename_pairs(rule: dict | None = None) -> list[tuple[str, str]]:
    """The RENAMES this route may perform, read from config/decisions_policy.yaml#amendment.rename_pairs (C12).

    WHY A RENAME IS NOT AN AMENDMENT (BUG-1191 limb a, MEASURED 2026-11-02). `amend_proof` requires exactly ONE
    cell to move, and that rule is right: it is what stops a span from becoming a quiet rewrite of two
    assertions at once. But moving a value from one FIELD NAME to another moves TWO cells by construction - the
    old key disappears and the new one appears - so the rule refused the one act the policy had already
    ordered (`supersedes:` carries ids; a retired PRACTICE belongs in `supersedes_note:`). The pin counting that
    debt could therefore never reach zero, and a debt no act can discharge is not debt, it is a permanent
    declaration. Enlarging the capability is not the fix; TYPING it is: a rename is declared here as a PAIR, and
    the proof of a declared rename is STRONGER than the one-cell rule, because the value crosses at BYTE level
    (see rename_proved) rather than merely parsing equal.

    A pair is a PERMISSION, so it is deliberately NOT in #pin_lists.keys: no route may move this list, and adding
    a pair is a hand-authored declaration a reviewer sees in the diff.
    """
    rule = amendment_rule() if rule is None else rule
    out: list[tuple[str, str]] = []
    for row in rule.get("rename_pairs") or []:
        if not isinstance(row, dict):
            continue
        src, dst = str(row.get("from") or "").strip(), str(row.get("to") or "").strip()
        if src and dst and src != dst and (src, dst) not in out:
            out.append((src, dst))
    return out


def rename_proved(old_span: str | None, new_span: str | None,
                  declared: list[tuple[str, str]] | None = None) -> tuple[str, str] | None:
    """(from, to) when NEW is OLD with ONE declared key token renamed and every other byte identical; else None.

    THE PROOF IS BYTE IDENTITY, and that is the whole reason a rename may move two cells. `amend_proof` compares
    PARSED records, where `supersedes: a b` and `supersedes: 'a b'` are the same value - which is exactly the
    laundering that cost fourteen drifted cells when the amendment route re-spliced an author's quoting
    (BUG-1188). Here the span is rebuilt from the OLD bytes by substituting the key name at a line-initial
    `key:` marker and the result must EQUAL the new span character for character, so no value, no quote, no
    spacing and no line ending can move. Direction is enforced by construction: only `from -> to` can be
    reconstructed, so a declared pair cannot be run backwards into the typed field.
    """
    if old_span is None or new_span is None:
        return None
    pairs = rename_pairs() if declared is None else list(declared)
    for src, dst in pairs:
        if src not in AMEND_REFUSED_KEYS and dst in AMEND_REFUSED_KEYS:
            continue
        pattern = re.compile(r"(?m)^(\s*)" + re.escape(src) + r"(\s*):")
        match = pattern.search(old_span)
        if not match:
            continue
        candidate = (old_span[:match.start()] + match.group(1) + dst + match.group(2) + ":"
                     + old_span[match.end():])
        if candidate == new_span:
            return src, dst
    return None


def rename_cell_problems(old_rec: dict, new_rec: dict, cells: list, moved: tuple[str, str]) -> list[str]:
    """The record-level corroboration of a span-level rename: one cell out, one cell in, nothing overwritten.

    The span proof already fixes the bytes; these checks exist because a span that renames a key while the PARSED
    record says something else is a contradiction between the proof and the artifact, and the route's job at that
    point is to refuse rather than to publish whichever of the two it happened to read first.
    """
    src, dst = moved
    problems: list[str] = []
    if src not in old_rec:
        problems.append("the declared rename " + src + " -> " + dst + " found no `" + src + "` cell on the record "
                        "- a rename of something absent is a sentence (D-405)")
    elif dst in old_rec:
        problems.append("the record ALREADY carries `" + dst + "`, so this span would OVERWRITE an existing "
                        "declaration under the name of a rename - the two are indistinguishable in the parsed "
                        "diff and only one of them preserves an assertion (C16)")
    elif cells != sorted([src, dst]):
        problems.append("the span is a declared rename but the record moved " + str(len(cells)) + " cell(s) ("
                        + (", ".join(map(str, cells)) or "none") + ") - a rename moves the value out of ONE named "
                        "cell and into ONE named cell, and a third cell moving is a different act")
    elif old_rec.get(src) != new_rec.get(dst):
        problems.append("the rename " + src + " -> " + dst + " did not carry the value unchanged - the span "
                        "proof says the bytes crossed and the record says they did not, so neither may be "
                        "published (C16)")
    elif src in new_rec:
        problems.append("the rename left `" + src + "` behind as well - a rename moves a cell, it does not copy it")
    return problems


def amend_block(text: str, target: str) -> tuple[int, int, int] | None:
    """(block_start, block_end, id_line_end) CHARACTER offsets of ONE record's block; None when unlocatable (C16).

    Characters, not lines, because the unit of this route's proof is a SPAN: it must be able to say that the bytes
    it is about to replace lie INSIDE one record's block, and not merely on a line that happens to sit near it.
    """
    lines = text.split(chr(10))
    offsets: list[int] = []
    pos = 0
    for line in lines:
        offsets.append(pos)
        pos += len(line) + 1
    starts = [i for i, line in enumerate(lines) if line.startswith("- id: ")]
    key = normalized_id({"id": target})
    for at, start in enumerate(starts):
        match = ID_LINE_RE.match(lines[start])
        if not (match and normalized_id({"id": match.group(1)}) == key):
            continue
        end = starts[at + 1] if at + 1 < len(starts) else len(lines)
        block_end = offsets[end] - 1 if end < len(lines) else len(text)
        return offsets[start], block_end, offsets[start] + len(lines[start])
    return None


def amend_proof(text: str, new_text: str, target: str, old: str | None = None,
                new: str | None = None, rule: dict | None = None) -> list[str]:
    """THE DIFF IS THE PROOF, applied to prose: every way an amendment could be something other than a repair.

    Five facts are proved before a byte is written, and each one is a defect this registry could otherwise carry
    invisibly: the spliced text PARSES (a repair that breaks the registry is not a repair); the RECORD COUNT did
    not move (an append is --mint's act, never this route's); the ID SET did not move (a repair renames nothing,
    C21); EXACTLY ONE record changed and it is the named one (a second record moving is a different act); and of
    that record EXACTLY ONE cell moved, which may be neither `id` nor `state` (an id is minted and a state is
    SET_STATE_FLAG's cell - one act, one route, D-3035/M2). The result must also re-derive cleanly: no
    well-formedness fault, no non-canonical state spelling, no vocabulary fault.

    ONE EXEMPTION, AND IT IS NOT A LOOSENING (BUG-1191 limb a). A DECLARED rename in
    config/decisions_policy.yaml#amendment.rename_pairs may move TWO cells, because a value crossing from one field
    NAME to another removes one cell and adds one by construction. The exemption is narrower than the rule it sits
    inside: the span proof (rename_proved) requires every byte except the key token to be IDENTICAL, so a rename
    can move no value, no quoting and no whitespace, and the record-level check (rename_cell_problems) refuses an
    overwrite of an existing target cell. An ordinary repair still moves exactly one cell, and no exemption is
    available to it.
    """
    try:
        before = yaml.safe_load(text) or {}
        after = yaml.safe_load(new_text) or {}
    except yaml.YAMLError as exc:
        return ["the amended text does not parse as YAML (" + str(exc).splitlines()[0] + ") - a splice that "
                "breaks the registry is not a repair (C16)"]
    pre = [r for r in (before.get("decisions") or []) if isinstance(r, dict)]
    post = [r for r in (after.get("decisions") or []) if isinstance(r, dict)]
    if len(pre) != len(post):
        return ["the splice moved the RECORD COUNT (" + str(len(pre)) + "->" + str(len(post)) + ") - an "
                "amendment repairs a record and never adds or drops one (--mint is the append's route)"]
    pre_index = {normalized_id(r): r for r in pre}
    post_index = {normalized_id(r): r for r in post}
    if set(pre_index) != set(post_index):
        return ["the splice moved the REGISTRY ID SET - a repair renames nothing (C21)"]
    key = normalized_id({"id": target})
    if key not in pre_index:
        return [target + ": no record carries that id - a repair of nothing is a sentence (D-405)"]
    moved = sorted(k for k in pre_index if pre_index[k] != post_index[k])
    problems: list[str] = []
    if moved != [key]:
        problems.append("record(s) changed: " + (", ".join(moved) or "none") + " - this route amends EXACTLY ONE "
                        "record, the one it names (C16)")
        return problems
    old_rec, new_rec = pre_index[key], post_index[key]
    cells = sorted(k for k in set(old_rec) | set(new_rec) if old_rec.get(k) != new_rec.get(k))
    refused = [k for k in cells if k in AMEND_REFUSED_KEYS]
    moved = rename_proved(old, new, rename_pairs(rule)) if (old is not None and new is not None) else None
    if refused:
        problems.append(target + ": the span moved " + ", ".join(refused) + " - an id is MINTED and never amended "
                        "(D-2660/C21), and a state moves by " + SET_STATE_FLAG + " (one act, one route)")
    elif moved is not None:
        problems += rename_cell_problems(old_rec, new_rec, cells, moved)
    elif len(cells) != 1:
        problems.append(target + ": the span moved " + str(len(cells)) + " cell(s) (" + (", ".join(cells) or "none")
                        + ") - a repair moves exactly ONE cell of ONE record, so an amendment can never become a "
                        "quiet rewrite (C16)")
    problems += record_problems(post) + spelling_problems(post, pinned=[]) + vocabulary_problems()
    return problems


def amend_plan(text: str, target: str, old: str, new: str, rule: dict | None = None) -> tuple[str, list[str]]:
    """Return (would-be registry text, problems) for ONE repaired span of ONE record's prose.

    The order of refusal is deliberate and is a rule in itself: the ROUTE's declaration is checked first (a route
    with no home is a favour), then the span's SIZE, then its OCCURRENCES - because a writer must never be able to
    pick, by intention, between two identical spans it cannot see (C16) - and only then the span's PLACE, since a
    span found outside the named record is a different act wearing this one's name.

    A span is YAML TEXT, never prose: inside a single-quoted scalar an apostrophe is DOUBLED (`harness''s`), so a
    repair that inserts a bare `'` does not quietly change the wording - it ends the scalar, and amend_proof
    REFUSES the write because the amended registry no longer parses.
    """
    rule = amendment_rule() if rule is None else rule
    if not str(rule.get("route") or ""):
        return text, [POLICY_YAML.relative_to(ROOT).as_posix() + "#amendment.route is not declared - an in-place "
                      "edit of an append_only artifact is a RULE, and a rule with no home is a favour (C12/C27)"]
    problems: list[str] = []
    if not old:
        problems.append("the OLD span is empty - a repair replaces something, and nothing is nothing to prove")
    if old == new:
        problems.append("the OLD and NEW spans are identical - an amendment that moves nothing is a stale "
                        "declaration (D-405)")
    limit = int(rule.get("max_bytes") or 0)
    widest = max(len(old.encode("utf-8")), len(new.encode("utf-8")))
    if limit and widest > limit:
        problems.append("a span of " + str(widest) + " B exceeds the " + str(limit) + " B declared in #amendment."
                        "max_bytes - this route repairs a span, it never re-publishes a record (C12)")
    if problems:
        return text, problems
    want = int(rule.get("occurrences") or 1)
    seen = text.count(old)
    if seen != want:
        return text, ["the OLD span occurs " + str(seen) + " time(s) in the registry and #amendment.occurrences "
                      "declares " + str(want) + " - refusing to splice blind (C16): an occurrence the writer cannot "
                      "see is not one it may choose"]
    block = amend_block(text, target)
    if block is None:
        return text, [target + ": whose bare record block this route cannot locate - refusing rather than "
                              "rewriting a span by guesswork (C16)"]
    block_start, block_end, id_line_end = block
    at = text.index(old)
    if not (block_start <= at and at + len(old) <= block_end):
        return text, ["the OLD span lies OUTSIDE " + target + "'s record block - this route repairs ONE record, "
                      "and a span it found elsewhere is a different act (C16)"]
    if at < id_line_end:
        return text, [target + ": the OLD span covers the `id:` line - an id is MINTED, never amended "
                              "(D-2660/C21); mint the record you mean instead"]
    new_text = text[:at] + new + text[at + len(old):]
    problems = amend_proof(text, new_text, target, old=old, new=new, rule=rule)
    return (new_text, []) if not problems else (text, problems)


def rendering_rule() -> dict:
    """The re-rendering route's DECLARED home, read from config/decisions_policy.yaml#rendering (C12).

    Same reasoning as amendment_rule: an in-place edit of an append_only artifact is a RULE, so a MISSING block is
    a REFUSAL and never "no limits" - an undeclared route is the favour this exists to replace (D-2655/BUG-583).
    """
    if not POLICY_YAML.exists():
        return {}
    policy = yaml.safe_load(POLICY_YAML.read_text(encoding="utf-8")) or {}
    return dict(policy.get("rendering") or {})


def rendering_plan(text: str) -> tuple[str, list[str]]:
    """The registry's DECLARED rendering of its own content, or the named reason it may not be restored (BUG-1188).

    A re-render may move BYTES and never CONTENT (D-3273 clause 3): the text is parsed, rendered through the ONE
    reader of the declared emitter settings, and the RESULT IS PARSED BACK and compared to the document it came
    from. That comparison is the whole safety property - a "rendering repair" that quietly dropped a key would
    otherwise be indistinguishable from a correct one, and this route rewrites every byte of the largest governed
    artifact, so it would become the widest bypass in the repo. Imported lazily: this package holds PLANS, and
    canonical_text belongs to the guard, so the dependency is taken at the call and never at import.
    """
    from lib.write_guard import (
        canonical_text,  # noqa: PLC0415 - plans stay guard-free at import time
    )

    document = yaml.safe_load(text) or {}
    problems: list[str] = []
    if not isinstance(document.get("decisions"), list) or not document.get("decisions"):
        return text, ["the text carries no `decisions` list - this route serves the registry and nothing else"]
    rendered = canonical_text(document)
    if (yaml.safe_load(rendered) or {}) != document:
        problems.append("the re-render does not re-parse to the document it was made from - a rendering repair "
                        "may change bytes and never content (D-3273 clause 3)")
    return rendered, problems


def rendering_drift(text: str, rendered: str) -> int:
    """How many LINES the declared rendering moves; 0 means the registry already equals it (the no-op branch).

    MEASURED, and the reason this is not a zip: the first version compared the two line lists position by
    position, so ONE inserted line made every following line "differ" and the route reported 6,117 moved lines
    where 14 had moved. A count is a WITNESS - a repair that overstates its own diff trains the reader to ignore
    it (C16), so the count comes from the minimal edit script, not from position.
    """
    import difflib

    before, after = text.splitlines(), rendered.splitlines()
    moved = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
        if tag != "equal":
            moved += max(i2 - i1, j2 - j1)
    return moved
