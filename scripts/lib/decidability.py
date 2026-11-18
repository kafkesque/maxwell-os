#!/usr/bin/env python3
"""decidability.py — THE ONE HOME OF "WHAT MAKES A CLOSE CONDITION READABLE".

T-359's finding was that 65 of 77 live task rows decide by prose: a `gate` that names no command cannot be
READ by an instrument, only re-derived by a person, so "is this done?" costs a re-reading of the repository. The
remedy has two halves and they must not become two vocabularies:

  * a PURE predicate any writer can ask before a row exists (`reason_faults`) — syntactic only, because
    `gov_sync.task_faults_coded` is declared pure and D-3410 already ruled that an existence test inside a pure
    oracle makes it impure AND false-faults every fixture;
  * an I/O rail that asks the tree whether the named command EXISTS (`scripts/check_task_decidability.py`).

So THIS module holds the vocabulary and the syntax. The reasons are three and there is no fourth: "no command" is
otherwise indistinguishable from "nobody looked", which is the whole defect.

SCOPE, CORRECTED 2026-11-18 because this very sentence was the reason an R5 reviewer returned INSUFFICIENT on the
module and it was RIGHT to. It used to read "nothing here touches the disk". That was true of the vocabulary and the
syntax and is NOT true of the module any more: since T-445/BUG-1582 it also owns the CEILING LICENCE, whose whole
point is that the pre-image must be a COMMIT rather than a deletable runtime file - so `_git_show` reads git
objects through the pinned index (BUG-574) and `ceiling_licence_faults` reads two config blobs, and
`licensed_axes_worktree` reads the working tree against HEAD so the runtime reader reaches the same verdict the
commit boundary does. The honest statement is therefore TWO halves with ONE boundary between them:
  * PURE - `reason_faults`, `names_command`, `command_targets`, `first_target`, `absent_targets`, `ceilings_of`,
    `raised_axes`, `licence_for`, `decision_ids`. These may be imported by a declared-pure oracle (D-3410).
  * I/O - `ceiling_licence_faults`, `licensed_axes_worktree`, `_git_show`. These read git and the tree, so a caller
    that must stay pure may NOT use them, and a caller that uses them is a RAIL and is where the tree is asked.
The rule that matters is unchanged and is why the boundary is written down instead of the old sentence being quietly
deleted: a module that claims purity it does not have makes every impure caller look pure, and "this predicate is
syntax-only" is a claim other code now relies on.

WHY THREE. `word_owed` — the close condition is a human's signature, so no instrument may invent one.
`third_party_owed` — the answer lives in a system this tree does not control (a provider, a vendor, a jurisdiction).
`instrument_missing` — an instrument SHOULD exist and does not yet, which is a task of its own rather than an
excuse. Each names WHO owes the missing command; a fourth reason would have to be vaguer than all three, and a
vocabulary that admits a vague member stops being a closure.

`instrument_missing` MUST NAME ITS INSTRUMENT (D-3544, BUG-1577). An instrument that is missing is a COMMAND, so it
has a PATH, and a declaration that names no path can be neither checked nor expired: the row says "something should
exist", forever, and the day it exists nobody can tell. The lawful form is therefore the SUBJECT-BEARING one - the
`gate` names the command that should exist and `no_command_reason: instrument_missing` declares it absent - and it
carries its own expiry, because the rail flips `declared.instrument_missing` to `decidable.command` by itself the
day the path appears. MEASURED 2026-11-17: T-378 was the only row in the tree declaring this reason with no subject,
and because a DECLARED row carries no fault code it could not be amended by any route - so the rule's first effect
was to make an unrepairable row repairable. The other two reasons are EXEMPT on purpose: a human signature and a
third party's release have no path to name, and demanding one would be decoration the rail could never check.
"""

from __future__ import annotations

import re
from collections.abc import Callable

#: The reason names, ONCE. Each has a home here so the vocabulary, the subject rule and every caller read the same
#: string; the rail's closed-vocabulary control deliberately keeps its own literals, because a control that reads
#: the constant it is controlling proves nothing.
WORD_OWED: str = "word_owed"
THIRD_PARTY_OWED: str = "third_party_owed"
INSTRUMENT_MISSING: str = "instrument_missing"

#: The CLOSED vocabulary. A reason outside this tuple is a fault, never an exemption (declared codes, never prose).
REASONS: tuple[str, ...] = (WORD_OWED, THIRD_PARTY_OWED, INSTRUMENT_MISSING)

#: The reasons whose subject is a COMMAND and must therefore be NAMED. The other two are exempt: their subject is a
#: person and a third party, and a path requirement there would be a rule no reader could ever check.
NEEDS_SUBJECT: tuple[str, ...] = (INSTRUMENT_MISSING,)

#: A command SHAPE, not a command: the existence question belongs to the rail that can ask the tree (D-3410).
#: Backticks are optional because a gate written without them is still a gate nobody can run.
CMD_RE = re.compile(
    r"(?:^|[\s`(])(?:python3|python|bash|sh)\s+(?!-)([A-Za-z0-9_.][A-Za-z0-9_./ -]*?\.(?:py|sh))"
)
JUST_RE = re.compile(r"(?:^|[\s`(])just\s+([a-z][a-z0-9-]+)")


def names_command(gate: object) -> bool:
    """True when the cell names a runnable target. SYNTAX ONLY - this says nothing about whether it exists."""
    text = str(gate or "")
    return bool(CMD_RE.search(text) or JUST_RE.search(text))


def command_targets(gate: object) -> tuple[list[str], list[str]]:
    """The script paths and just recipe names a gate names, in order. For the rail, never for the birth gate."""
    text = str(gate or "")
    return ([c.strip() for c in CMD_RE.findall(text)], JUST_RE.findall(text))


def first_target(gate: object) -> tuple[str, str] | None:
    """THE instrument the gate names FIRST - ("script"|"just", name) - or None when it names none (BUG-1581).

    MEASURED 2026-11-17, one act after 67 declarations were written: T-5's gate reads "python3
    scripts/check_boot_calibration.py - RUN the resolver at engine boot (or on `just health`) so a fresh install
    calibrates itself". The row's instrument is the script, which does not exist; the recipe is a SIDE MENTION, in
    brackets, describing where the answer would also be visible. `command_targets` returns both, the rail resolves
    ANY of them, and `just health` exists - so the row was read as DECIDABLE and the false green was invisible for
    exactly the reason every mute here is invisible: the number moved in the flattering direction and nothing
    contradicted it. A later mention cannot pay a row; the instrument is the one the gate names FIRST, which is the
    one an author wrote down to be run.

    The two shapes are the SAME regexes `command_targets` uses, because two spellings of "what counts as a command"
    is how a reader and a writer begin to disagree (C12). Ordering is by position in the text, across both kinds -
    a gate that names `just x` before `scripts/y.py` means `just x`.
    """
    text = str(gate or "")
    found: list[tuple[int, str, str]] = [
        (m.start(), "script", m.group(1).strip()) for m in CMD_RE.finditer(text)
    ]
    found.extend((m.start(), "just", m.group(1)) for m in JUST_RE.finditer(text))
    if not found:
        return None
    _, kind, name = min(found, key=lambda item: item[0])
    return kind, name


def absent_targets(gate: object, exists: Callable[[str], bool]) -> list[str]:
    """The command targets a gate NAMES that the tree does not hold - the rail's question, asked by a caller that can.

    INJECTED, not looked up (the pattern BUG-1575/D-3520 established for the index-presence question): the module
    stays I/O-free so a control can drive both answers without a repository, and the caller that HAS a tree passes
    one. D-3410 forbids an existence test inside the BIRTH oracle, and this keeps that promise while giving the
    REPAIR route - which is a writer, not an oracle, and may look - the same question.
    """
    scripts, justs = command_targets(gate)
    return [name for name in scripts + justs if not exists(name)]


def reason_faults(record: dict, reasons: tuple[str, ...] = REASONS) -> list[str]:
    """The PURE birth rule: a row must name a command or declare one of the three reasons. Never a guess.

    Returns an empty list for a decidable row AND for a row that DECLARES why it cannot be (BUG-492 both
    directions: refuse the undecidable row, stay quiet on the declared one). A reason outside the vocabulary is
    refused here, because an out-of-vocabulary reason is a free-text excuse wearing a declared code's clothes.
    """
    reason = record.get("no_command_reason")
    if reason in (None, ""):
        if names_command(record.get("gate")):
            return []
        return [
            "undecidable at birth: `gate` names no runnable command, so nothing can read this row closed - "
            "name one, or declare `no_command_reason` as one of " + " | ".join(reasons)
        ]
    if str(reason) not in reasons:
        return [
            "no_command_reason "
            + repr(reason)
            + " is not a declared reason ("
            + " | ".join(reasons)
            + ") - an out-of-vocabulary reason is an excuse, not a declaration"
        ]
    if str(reason) in NEEDS_SUBJECT and not names_command(record.get("gate")):
        return [
            "no_command_reason "
            + repr(reason)
            + " names no instrument: `gate` carries no command shape, so the row says an instrument is missing "
            "without saying WHICH - a declaration with no subject can be neither checked nor expired. Name the "
            "command that should exist (`python3 scripts/<name>.py` or `just <recipe>`); the rail then flips this "
            "row from declared to decidable by itself the day it does"
        ]
    return []


# ── T-445 / BUG-1582: A CEILING MAY RISE ONLY WITH A DECISION THIS COMMIT ADDS ───────────────────────────────────
#
# WHY THIS LIVES HERE AND NOT IN THE RAILS. The shrink-only rule has ONE home (check_gate_oracle.ceiling_fault) and
# it is fed `previous` from an ANCHOR FILE under temp/ - which is GITIGNORED. So the anti-mute mechanism has an
# anti-mute hole of its own: `rm temp/*` buys a fresh anchor, `previous` becomes None, and ceiling_fault returns ""
# for ANY raise. MEASURED 2026-11-18 (BUG-1582): the anchor is the only thing standing between a red rail and a
# one-line config edit, and it is a file anyone can delete.
#
# THE REPAIR IS THE SHAPE D-353/T-436 ALREADY PROVED FOR A DIFFERENT REGISTRY (check_r5_verdicts.widening_faults):
# do not compare against RUNTIME STATE at all. Compare the ceiling this commit STAGES against the ceiling at HEAD,
# and licence a rise ONLY with a decision id that this commit ADDS (present in the INDEX, absent at HEAD). A deleted
# anchor then buys nothing, because the pre-image is the COMMIT, not a temp file; and a legitimate raise stays
# possible, because a decision is exactly what a raise is supposed to cost.
#
# SCOPE, stated because an unstated scope reads as coverage: this function judges CEILINGS in a declared config. It
# does not judge the MEASURED counts, it does not replace the anchor (the anchor still drives the runtime trend), and
# it runs at the COMMIT BOUNDARY only, where INDEX and HEAD are both well defined. The ladder's reading is unchanged.

#: A decision id as the register writes it. SCANNED, never parsed: decisions.yaml is a 42k-line document and this
#: check has to stay cheap enough to run on every commit.
DECISION_ID = re.compile(r"^- id: (D-\d+)", re.M)


def _git_show(spec: str) -> str | None:
    """The bytes of one git object through the PINNED index (BUG-574); None when git refuses (absent, not empty)."""
    from lib.git_subject import run_git_raw

    rc, out = run_git_raw(["show", spec])
    return out.decode("utf-8", "replace") if rc == 0 else None


def decision_ids(text: str | None) -> set[str]:
    """Every decision id in a register rendered in the writer's own shape (`- id: D-NNNN`)."""
    return set(DECISION_ID.findall(text or ""))


def ceilings_of(doc: dict, keypaths: dict[str, str]) -> dict[str, int]:
    """Read the declared ceilings by dotted path. An absent or non-integer ceiling is OMITTED, never defaulted."""
    found: dict[str, int] = {}
    for axis, path in keypaths.items():
        node: object = doc
        for part in path.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if isinstance(node, int) and not isinstance(node, bool):
            found[axis] = node
    return found


def raised_axes(head: dict[str, int], staged: dict[str, int]) -> list[tuple[str, int, int]]:
    """(axis, at_head, staged) for every ceiling this commit RAISES. A fall is lawful and is not reported."""
    return [
        (axis, head[axis], staged[axis])
        for axis in sorted(staged)
        if axis in head and staged[axis] > head[axis]
    ]


def licence_for(axis: str, licence: dict, added: set[str]) -> tuple[bool, str]:
    """Whether ONE raise is licensed by a decision this commit ADDS. Two arms, both controlled (D-353).

    Args:
        axis: the ceiling's axis label as declared in the config.
        licence: the declared licence mapping (axis -> decision id), read from the same config as the ceiling.
        added: decision ids present in the staged register and ABSENT at HEAD.

    Returns:
        (licensed, explanation). An unlicensed raise is the fault this function exists to name.
    """
    named = str((licence or {}).get(axis) or "").strip()
    if not named:
        return False, "no licence is declared for this axis - a raise must name a decision in the config's own map"
    if named not in added:
        return False, (
            "the licence names "
            + named
            + ", which this commit does NOT add (a licence that already existed at HEAD licenses nothing: it would"
            " let any later edit raise the ceiling for free)"
        )
    return True, "licensed by " + named + ", a decision this commit ADDS"


def ceiling_licence_faults(
    rel: str,
    keypaths: dict[str, str],
    licence_path: str,
    decisions_rel: str = "config/decisions.yaml",
) -> list[str]:
    """Refuse a ceiling RAISE that no decision of THIS commit licenses (T-445, BUG-1582).

    Args:
        rel: the config that declares the ceilings, repo-relative.
        keypaths: axis label -> dotted path to its ceiling.
        licence_path: dotted path to the axis -> decision-id licence mapping.
        decisions_rel: the decisions register, scanned for ids on both sides.

    Returns:
        One fault per unlicensed raise, plus a fault when the pre-image cannot be read at all. Empty when no ceiling
        rises (quiet is the correct answer for a commit that does not move them).
    """
    import yaml

    staged_text = _git_show(":" + rel)
    if staged_text is None:
        return []  #: not in the INDEX: this commit cannot move these ceilings (BUG-1575's quiet arm)
    try:
        staged_doc = yaml.safe_load(staged_text) or {}
    except yaml.YAMLError as exc:
        return [rel + ": the STAGED copy did not parse (" + str(exc)[:160] + ") - unreadable is not clean (C16)"]
    staged = ceilings_of(staged_doc, keypaths)
    head_text = _git_show("HEAD:" + rel)
    if head_text is None:
        return [
            rel + ": the HEAD pre-image could not be read, so no rise can be ruled out - an unreadable pre-image is"
            " not a clean one (C16), and the anchor file this replaces was DELETABLE for exactly that reason (T-445)"
        ]
    try:
        head_doc = yaml.safe_load(head_text) or {}
    except yaml.YAMLError as exc:
        return [rel + ": the HEAD copy did not parse (" + str(exc)[:160] + ") - not inventing a comparison"]
    rises = raised_axes(ceilings_of(head_doc, keypaths), staged)
    if not rises:
        return []
    added = decision_ids(_git_show(":" + decisions_rel)) - decision_ids(_git_show("HEAD:" + decisions_rel))
    licence: object = staged_doc
    for part in licence_path.split("."):
        licence = licence.get(part) if isinstance(licence, dict) else {}
    faults: list[str] = []
    for axis, at_head, now in rises:
        ok, why = licence_for(axis, licence if isinstance(licence, dict) else {}, added)
        if not ok:
            faults.append(
                rel + "#" + keypaths[axis] + " RAISED " + str(at_head) + " -> " + str(now) + " on " + axis + ": "
                + why + ". A ceiling is the ONE move that mutes a rail born red, so it costs a DECISION, and that"
                " decision must be new in THIS commit (T-445/BUG-1582: the anchor it used to be compared against"
                " lived in a gitignored temp file and could simply be deleted)"
            )
    return faults


def licensed_axes_worktree(
    rel: str,
    keypaths: dict[str, str],
    licence_path: str,
    decisions_rel: str = "config/decisions.yaml",
) -> set[str]:
    """The axes whose RAISE the WORKING TREE is licensed to make — the RUNTIME twin of `ceiling_licence_faults`.

    WHY THIS HAD TO EXIST (measured 2026-11-18, the FIRST time the licence was ever exercised). D-3556 wired the
    licence into the COMMIT BOUNDARY only. The runtime reader (`check_task_decidability.main`) still compared every
    ceiling against an ANTI-MUTE ANCHOR that advances ONLY on a compliant run — which is correct for a mute and
    fatal for a lawful raise: a licensed rise is non-compliant by construction, so the anchor froze one below it and
    the rail stayed RED FOR EVER, on a move the tree had just authorised. The licence worked at the commit boundary
    and was refused by the reader that `just health` runs, so `D-3556`'s mechanism could not survive its own first
    use. That is the same one-sided-repair shape the licence was built to remove, one level down.

    THE PRE-IMAGE IS THE WORKING TREE, not the INDEX, and it is chosen rather than inherited: this function answers a
    question asked BEFORE anything is staged (`just health`, a ladder run, a session probe), so the honest comparison
    is "what this file says now" against "what HEAD says". A raise that is not yet staged is still a raise, and a
    reader that ignored it would be green on a value no commit has authorised.

    A DECISION IS STILL THE PRICE. `added` is the same rule as the commit arm: an id present in the register here
    and absent at HEAD. A licence naming an id that already existed licenses nothing, so this can never be used to
    let a stale entry raise a ceiling for free.

    Args:
        rel: the config that declares the ceilings, repo-relative.
        keypaths: axis label -> dotted path to its ceiling.
        licence_path: dotted path to the axis -> decision-id licence mapping.
        decisions_rel: the decisions register, scanned for ids on both sides.

    Returns:
        The set of axis labels a licensed raise may move. EMPTY is the correct answer for a tree that raises nothing,
        and an unreadable config yields EMPTY — the caller's raise then stays refused, which is the fail-closed side.
    """
    from pathlib import Path

    import yaml

    here = Path(__file__).resolve().parent.parent.parent
    try:
        now_doc = yaml.safe_load((here / rel).read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return set()
    if not isinstance(now_doc, dict):
        return set()
    head_text = _git_show("HEAD:" + rel)
    if head_text is None:
        return set()
    try:
        head_doc = yaml.safe_load(head_text) or {}
    except yaml.YAMLError:
        return set()
    rises = raised_axes(ceilings_of(head_doc, keypaths), ceilings_of(now_doc, keypaths))
    if not rises:
        return set()
    added = decision_ids((here / decisions_rel).read_text(encoding="utf-8")) - decision_ids(
        _git_show("HEAD:" + decisions_rel)
    )
    licence: object = now_doc
    for part in licence_path.split("."):
        licence = licence.get(part) if isinstance(licence, dict) else {}
    licensed: set[str] = set()
    if not isinstance(licence, dict):
        return licensed
    for axis, _at_head, _now in rises:
        ok, _why = licence_for(axis, licence, added)
        if ok:
            licensed.add(axis)
    return licensed
