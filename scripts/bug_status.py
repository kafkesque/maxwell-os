#!/usr/bin/env python3
"""Derive a MACHINE-READABLE bug status index from governance/buglog.md (C15 enforcement).

WHY: C15 ("5+ unresolved -> append to every handoff") was unenforceable because the register is prose.
Session 9 found the hand-maintained C15 count wrong: it claimed 17 unresolved while BUG-311/313 carried
RESOLVED headers, and BUG-311 has since REGRESSED. A count nobody can recompute is a count nobody should
quote (BUG-342). This script re-derives it from the file itself, in file order.

Status rule: a "## or ### BUG-<id>" header is a status EVENT and the LAST one wins, except that a later CLOSED
event cannot un-close a REOPEN. Keywords: RESOLVED/CLOSED/FIXED/INVALID/RETRACTED -> closed;
REOPEN/REGRESS/RECURRED -> open; anything else -> open (no closure claim is not a closure).

THE STATUS SLOT IS A POSITION AT A HEADER BOUNDARY, NEVER PROSE (BUG-572, MEASURED 2026-09-27). Only four
positions may decide a bug's status - the LEADING parenthetical, the FIRST segment before the first colon, the
FIRST WORD after that colon, and the TRAILING parenthetical - and a status word in the TITLE may not. The
substring fallback ("read the whole header") is GONE: it read a bug's status off a word in a sentence about the
bug, which is how the duplicate BUG-493 block read CLOSED and how BUG-419/BUG-570 were misread. Alternatives
were measured over 422 heading events and REFUSED: a blanket "everything before the first colon" slot flips 8
events (it destroys the legal trailing slot) and a paren-only slot flips 3 (it ignores a real post-colon FIXED).

Usage:  python3 scripts/bug_status.py            (re-derive the register)
        python3 scripts/bug_status.py --selftest (the known-answer controls, touching nothing else)
        python3 scripts/bug_status.py --retake-gate    (D-3600: the birth gate and the shrink-only legacy ceiling)
        python3 scripts/bug_status.py --retake-buckets (FT-2 move 1: WHICH population the no-re-take ids are in)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
BUGLOG = REPO / "governance" / "buglog.md"
OWNERSHIP = REPO / "config" / "artifact_ownership.yaml"
RETAKE_CFG = REPO / "config" / "buglog_retake.yaml"
#: This script's identity as a declared writer_of_record (config/artifact_ownership.yaml, D-401).
WRITER = "scripts/bug_status.py"

# D-401/I1 (BUG-530): write_guard.write_document is the ONLY legal whole-document writer, so BOTH outputs of this
# generator are routed through it. The path insert is needed because this script runs as a direct invocation AND
# as a subprocess of scripts/check_bug_status.py, whose cwd and sys.path are its own.
sys.path.insert(0, str(REPO / "scripts"))
# D-3613 clause 2 (owner word 2026-11-21): FIX | WAIVED. The waiver file is JOINED here rather than written into
# buglog.md, so the register keeps one shape (5.5 MB, append-only, D824) and a decided-not-to-fix bug stops
# inflating the list a reader uses to judge progress. Absent file = no waivers; a MALFORMED file is a fault.
from lib import repair_waivers, write_guard  # noqa: E402

# D-3212: ONE definition of an artifact token, D-2642.
from lib.artifact_tokens import tokens  # noqa: E402

C15_THRESHOLD = 5
CLOSE_WORDS = ("RESOLVED", "CLOSED", "FIXED", "INVALID", "RETRACTED", "TOMBSTONED")
# BUG-1031 (2026-10-26): TOMBSTONED is a TERMINAL verdict (a dead/abandoned bug is not open), unlike LANDED
# ("a fix landed" != "the bug is closed" — BUG-773/731 declare both). LANDED stays OUT of CLOSE_WORDS.
# BUG-1032 (2026-10-26): "REGRESS" was matched by SUBSTRING, so the NOUN "regression" (as in
# "not a regression" — a type of defect, NOT a reopened event) read as `reopened`. The reopen signal is the
# past-participle VERB "REGRESSED" ("FIXED, REGRESSED 2026-09-21"); the noun "regression"/"regressions" names a
# defect class and may never un-close a bug. The old token would have read a genuinely-CLOSED heading that
# mentions "regression" (e.g. "FIXED - not a regression") as reopened -> open.
REOPEN_WORDS = ("REOPEN", "REGRESSED", "RECURRED")
# BUG-347 (2026-09-21): "PARTIALLY FIXED" contains the substring FIXED and was classified CLOSED,
# silently retiring a LIVE bug (BUG-333). A partial fix is an OPEN bug with progress attached.
PARTIAL_WORDS = ("PARTIAL", "MITIGATED", "IN PROGRESS")
# BUG-1283 (2026-11-05): `HELD` was a DECLARED state token (`config/gov_sync.yaml#state_tokens`) with NO readable
# meaning here and NO producer in the log: MEASURED before the fix, 0 of 1124 ids read `held` across 1549 header
# events, and the single header that ever carried the word (BUG-585, 2026-09-27, "HELD behind the META-LANE
# FREEZE") was later FIXED, so HELD never once decided a state. Two consequences, both bad: `open_n` could not
# fall when the owner decided not to do something, and "we decided not to" had no legal spelling at all - the
# only ways to record a park were a FALSE `FIXED` or a permanent OPEN. HELD is therefore a THIRD state, and its
# OWN BUCKET rather than a synonym for closed: a held bug is not repaired and must stay visible.
# WORD-BOUNDED, because "WITHHELD"/"HOUSEHOLD" are prose and a substring rule would retire a live bug (the
# BUG-429/1032 degeneracy class, third occurrence). Declared before STATUS_WORDS because a state token this
# parser cannot see in a SLOT is the same defect one line earlier.
#: BOUNDED ON EVERY SIDE, including the hyphen and the underscore. MEASURED after the first attempt used
#: `(?<![A-Z])HELD(?![A-Z])`: the live register already writes "declared HELD-OUT from future content_type training",
#: and `(MED, HELD-OUT ...)`, `(LOW, FREE-HELD)` and `(MED, HELD_OUT)` all read as a PARK under that pattern. A
#: compound word is prose in the same way WITHHELD is, so the boundary excludes `-` and `_` as well as letters -
#: the BUG-429/1032 degeneracy class, and the third time this file has had to widen what "a word" means.
HELD_RE = re.compile(r"(?<![A-Za-z_-])HELD(?![A-Za-z_-])")
HELD_WORD = "HELD"
STATUS_WORDS = CLOSE_WORDS + REOPEN_WORDS + PARTIAL_WORDS + (HELD_WORD,)
# BUG-633 (2026-10-04): "OPEN" is deliberately NOT a close word (an absent close-claim is OPEN, C16
# fail-safe), but it IS a recognised claim in the LEADING-parenthetical slot: "(OPEN, ...)" is a
# declaration that the bug is open and must bind before prose fall-through.
OPEN_WORDS = ("OPEN",)
# BUG-429 (2026-09-24): "UNRESOLVED" CONTAINS "RESOLVED", so `### BUG-426 (HIGH, OPEN - UNRESOLVED)` was
# classified CLOSED - a HIGH, explicitly-unresolved bug auto-retired by substring. Same degeneracy class as
# BUG-347 (PARTIAL FIXED), second occurrence. A negated status word is checked FIRST and forces OPEN, which is
# the fail-safe direction: an open bug that is really closed costs a look; a closed bug that is really open
# costs the work being silently abandoned.
NEGATED_WORDS = ("UNRESOLVED", "UNFIXED", "NOT RESOLVED", "NOT FIXED", "STILL OPEN", "NOT CLOSED")
QQ = chr(34) + chr(8220) + chr(8221) + chr(39)
QUOTE_RE = re.compile("[" + QQ + "][^" + QQ + "]*[" + QQ + "]")
PAREN_RE = re.compile("[(]([^)]*)[)]")
#: BUG-1466: the tokens a parenthetical is measured in, for the TRAILING slot's length budget. `-` and `_` stay
#: INSIDE a token so `HELD-OUT`, `FREE-HELD` and `2026-11-05` are single words.
STATUS_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.\-]*")
_TRAILING_BUDGET: int | None = None


def trailing_budget() -> int:
    """
    Return the DECLARED word budget for a TRAILING parenthetical to be a status slot (config#status_slot, BUG-1466).

    Read from `config/gov_sync.yaml` and cached, because `status_slot` runs once per heading and the number may not
    live in code (C12). MEASURED 2026-11-18 on the live register: 19 trailing parentheticals decide a state today
    and the LONGEST is 9 words (`(7/11 unambiguous resolved; 4 ambiguous + 2 misplacements -> batch)`); the false
    park that BUG-1466 records is 22. The declared 12 therefore sits above every legitimate use and 10 words below
    the defect. A LOWERING IS FREE; a RAISING RE-OPENS THE DEFECT, so the sweep 4..22 was run and every value in
    it produced 0 state changes on the live register, which is why the number is safe to move but not free to move.
    """
    global _TRAILING_BUDGET
    if _TRAILING_BUDGET is not None:
        return _TRAILING_BUDGET
    import yaml  # lazy, the idiom this module already uses for config/artifact_ownership.yaml (keeps imports minimal)
    path = REPO / "config" / "gov_sync.yaml"
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:  # C16: log AND raise, never swallow
        raise SystemExit("FAIL-CLOSED (BUG-1466): config/gov_sync.yaml is unreadable: " + str(exc)) from exc
    block = doc.get("status_slot") or {}
    value = block.get("trailing_max_words")
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise SystemExit("FAIL-CLOSED (BUG-1466): config/gov_sync.yaml#status_slot.trailing_max_words must be a "
                         "positive int, read " + repr(value))
    _TRAILING_BUDGET = value
    return value


def trailing_decides(text: str) -> bool:
    """
    True when this TRAILING parenthetical is short enough to be a status slot rather than prose (BUG-1466).

    WHY LENGTH MEANS OPPOSITE THINGS IN THE TWO SLOTS, which is the whole finding. MEASURED 2026-11-18: the register
    writes a STATE TUPLE into the LEADING parenthetical - `(HIGH, HELD 2026-11-05 - PARKED BY DECISION, NOT
    REPAIRED: ...)` is 14 words and is a REAL park - and a NOTE into the TRAILING one, whose longest legitimate use
    is 9 words. So a long leading parenthetical is legitimate and a long trailing one is prose wearing brackets.
    Gating BOTH by length, or by clause position alone, was measured to RETIRE 15 genuinely CLOSED bugs
    (`(MED -> FIXED 2026-09-21)`, `(HIGH, code-side FIXED 2026-09-23)`, `(LOW, half-FIXED 2026-09-23)`,
    `(HIGH, FIXED-DOCUMENTED 2026-09-23)` and 11 more) - a false RED, which spends the register's authority just as
    surely as a false green does. The gate is therefore TRAILING-ONLY.

    DISCLOSED LIMITATION, not hidden: a sentence-length LEADING parenthetical still decides, because the leading
    slot is authoritative by the register's own convention and every legal park lives there. BUG-1466's defect
    arrived through the trailing slot; a recurrence through the leading one would be a NEW shape to measure, and
    the control set would not fire on it. Nothing here claims otherwise.
    """
    return len(STATUS_TOKEN_RE.findall(text)) <= trailing_budget()
# BUG-634 (2026-10-04): a fenced code block delimiter at column 0. A header QUOTED inside a repro fence is
# documentation, not a status event, so scan() masks fenced regions instead of parsing them.
FENCE_RE = re.compile(r"^(`{3,}|~{3,})")


#: The census title's length cap. A FIXED SLICE severs a token: MEASURED 2026-10-17, BUG-878's heading was cut at
#: `` `mcp_do `` - so the route graph, which reads artifacts out of this title, saw NO artifact in a heading that named
#: one, and the item was counted as `no_artifact_named`. A cap is a display budget; it may not invent a different fact.
TITLE_MAX = 140


def _title(rest: str, limit: int = TITLE_MAX) -> str:
    """Cut a heading to the census budget at a WORD boundary, never inside a token.

    Args:
        rest: the heading text after the bug id.
        limit: the maximum length.

    Returns:
        The heading, truncated at the last whitespace at or below the limit.
    """
    if len(rest) <= limit:
        return rest
    cut = rest[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > 0 else cut).rstrip()


def status_slot(rest: str) -> str:
    """
    Return only the header STATUS SLOT (BUG-350/BUG-572), never the prose title.

    The slot is a POSITION AT A HEADER BOUNDARY and prose in between may NOT decide. The candidates, in order:

      1. the LEADING parenthetical, directly after the bug id - "(MED, FIXED 2026-09-21) ..." - and it is
         AUTHORITATIVE: an explicit "(OPEN, ...)" binds as OPEN here and blocks prose fall-through (BUG-633);
      2. the FIRST segment, before the first colon - "MED - FIXED 2026-09-21: ...";
      3. the FIRST WORD after that colon - how a header writes "UPDATE 2026-09-23: FIXED code-side ...";
      4. the TRAILING parenthetical - "... (HIGH, fixed 2026-09-21)".

    Quoted spans are dropped, so a title that merely quotes a status word cannot decide it. When NO candidate
    names a status word the slot is EMPTY and the event is OPEN: an unlabelled header makes no closure claim, and
    no closure claim is not a closure (C16 fail-safe - an open bug that is really closed costs a look; a closed
    bug that is really open costs the work being silently abandoned).
    """
    m = PAREN_RE.match(rest)
    pre, sep, post = rest.partition(chr(58))
    # BUG-633: the LEADING parenthetical is the authoritative slot. It may carry an explicit OPEN claim,
    # which must bind HERE and block the candidate-2 fall-through that let trailing prose
    # ("... fixed for S2 only") retire a live bug whose slot read "(OPEN, ...)".
    if m:
        lead = QUOTE_RE.sub(chr(32), m.group(1)).strip()
        if any(w in lead.upper() for w in STATUS_WORDS + OPEN_WORDS):
            return lead
    cands: list[str] = [pre]
    if sep and post.strip():
        cands.append(post.split()[0])
    trailing = PAREN_RE.findall(rest)
    #: BUG-1466: the TRAILING parenthetical is a slot only while it is SHORT enough to be a status tuple. See
    #: trailing_decides for the measurement (the longest legitimate trailing slot is 9 words; the false park is 22)
    #: and for why the LEADING parenthetical above is deliberately NOT gated.
    if trailing and trailing_decides(trailing[-1]):
        cands.append(trailing[-1])
    for index, cand in enumerate(cands):
        clean = QUOTE_RE.sub(chr(32), cand).strip()
        #: BUG-1283: HELD binds in a STRUCTURAL slot - a parenthetical, or the segment a colon delimits - and never in
        #: the free-prose fallback. MEASURED on the live log: `### BUG-456 (MED) - OPEN - the S4 "rolling" backup HELD 6
        #: byte-identical ...` carries no status word in its leading paren, so the fall-through candidate is the WHOLE
        #: title, and a HELD matching anywhere in it retired a live OPEN bug into a park (a title word may not decide a
        #: state - BUG-350). The FIRST candidate is that wide fallback exactly when no colon delimits the header; a
        #: parenthetical reaches this loop only after the BUG-1466 position test, and so does the pre-colon segment
        #: when a colon exists.
        words = (STATUS_WORDS if (sep or index > 0)
                 else tuple(word for word in STATUS_WORDS if word != HELD_WORD))
        if any(w in clean.upper() for w in words):
            return clean
    return ""


# BUG-350: status is read from status_slot(); a title that QUOTES a status word cannot decide.

HEADER_RE = re.compile(r"^#{2,3}\s+(BUG-\d+)\b[\s:—‑-]*(.*)$")
# BUG-428 (2026-09-24): the pattern was `^##\s+` - EXACTLY two hashes - so the two OPEN bugs written
# with three hashes (BUG-426 HIGH/UNRESOLVED, BUG-427 LOW) were silently absent from the machine
# register and therefore from the C15 count and every handoff. A parser must not be able to lose a bug.

# The PRE-TIERED buglog: the LIVE buglog's own header declares it the "Archive (full history)" home
# (governance/buglog.md line ~3, and MASTER-TASK-REGISTER.md line ~3). A bug consolidated OUT of the live
# tiered log during 2026-09-03 tiering is NOT absent - it is a HISTORICAL record whose home is this archive.
# The citation-resolution rail (scripts/check_id_resolution.py) joins BOTH, so a surface that cites a
# pre-consolidation number (BUG-149, BUG-083 ...) resolves instead of reading as a fabrication (D-405).
ARCHIVE_BUGLOG = REPO / "archive" / "governance_pre_tiered_2026-09-03" / "buglog.md"
# The archive's heading grammar differs from the live one: it prefixes severity with an EMOJI token
# (`## 🟢 BUG-109 — ...`, `## 🔴 BUG-188 — ...`) and writes sub-100 ids with LEADING ZEROS (`### BUG-001:`,
# `### BUG-055:`, `## 🟢 BUG-095 — ...`). HEADER_RE above requires BUG- right after the hashes+whitespace, so
# it cannot see `## 🟢 BUG-109` (the emoji sits in between). The optional `(?:[^\s]+\s+)?` swallows ONE
# severity/emoji token; `_normalize` in the citation rail then strips the leading zeros. A decision heading
# (`## 📌 D2438 — ...`) is excluded because the captured token must be `BUG-` (D-2978/D-2986, measured 2026-11-26).
ARCHIVE_BUG_HEADER_RE = re.compile(r"^#{2,3}\s+(?:[^\s]+\s+)?(BUG-\d+)\b")

# ── BUG-481: THE DIVERGENCE PROBE ────────────────────────────────────────────────────────────────────
# MEASURED 2026-09-25 (the bug's own audit): a status event is a HEADER, so a closure written as a BODY
# paragraph is invisible and the register OVER-REPORTS open. MEASURED AGAIN 2026-10-25: the eight ids BUG-481
# named (254/276/283/284/285/286/379/380) were all reconciled by later headers, but SEVEN NEW ones had
# accumulated (299/300/301/302/305/394/628) - so the class was never closed, only its instances were. The
# consequence is not cosmetic: the register's severity axis (the one T-104/D-2985 exists to make orderable)
# ranked THREE ids CRITICAL, and two of those three (299, 305) had provably landed remedies recorded in their
# own bodies - i.e. the TOP of the queue was phantom.
#
# THE SHAPE THIS MATCHES IS NARROW ON PURPOSE. A divergence is claimed only by a line that LEADS with the
# verdict and immediately carries its evidence: a date, a parenthetical (the decision id), or a colon. Two
# LIVE false positives the narrow shape must keep out, both measured in the same log:
#   "CLOSED, so any consumer that hash-checks the sheet before scoring aborts"   (BUG-314 - prose, keyword+comma)
#   "CLOSED probe vocabulary (`zip` = an end-of-directory must resolve; ...)"     (BUG-773 - a grep catalogue)
# A looser probe (any closure word in the body) matched 19 ids where the honest figure was 8 - the difference
# was entirely prose about another bug, `FAILS CLOSED`, and partial fixes. So: lead position AND evidence.
DIVERGENCE_RE = re.compile(r"^\s*(?:[-*+]\s+)?\**\s*(?:RESOLVED|CLOSED|FIXED)(?![\w-])\s*\**\s*"
                           r"(?:\(|:|\d{4}-|[.\u2014\u2013-])"
                           r"|^\s*(?:[-*+]\s+)?\**\s*[Ss]tatus\**\s*:?\s*\**\s*[\u2014\u2013:-]?\s*"
                           r"(?:RESOLVED|CLOSED|FIXED)(?![\w-])")
# A PARTIAL verdict is not a closure (classify() already reads PARTIALLY FIXED as open) and a fix that REGRESSED
# is open again by the parser's own rule. NEGATION is handled as a SUPPRESSOR rather than an exclusion, because a
# whole-line substring test suppressed a genuine claim whenever the line mentioned the old state
# ("RESOLVED (was UNRESOLVED for 3 days)") - the R5 review's FINDING-extra, accepted.
DIVERGENCE_EXCLUDE = ("PARTIAL",) + REOPEN_WORDS
# The line that takes a claim BACK: a later one outranks an earlier claim (the same LAST-WINS rule the header fold
# applies, applied to the prose inside one record's body).
DIVERGENCE_NEGATION_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?\**\s*(?:NOT\s+(?:RESOLVED|FIXED|CLOSED|DONE)|UNRESOLVED|UNFIXED|STILL\s+OPEN|"
    r"NOT\s+CLOSED|PARTIAL|REOPEN|REGRESS|RECURRED)")


def divergent_statement(body_lines: list[str]) -> tuple[int, str] | None:
    """Return (1-based offset, statement) for the bug's LAST closure claim that no later line takes back.

    This decides NOTHING about the bug's state: the header is the event (D-2642) and this function must never be
    used to close a bug. It exists so the register can say "counted OPEN, and a paragraph here says otherwise"
    instead of silently picking one of the two (BUG-481's fix direction: make the divergence loud).
    LAST-WINS, measured: the first version returned the FIRST match, so a body that says "FIXED (mitigated)" and
    then ends "...still open" was falsely reported - a divergence must be the bug's LAST word, and a later
    negation (or PARTIAL, or a REGRESS) withdraws an earlier claim. R5 FINDING-3, accepted.
    Fence handling is COPIED from scan() on purpose, not improved here: a quoted verdict and a quoted header must
    not disagree about what counts as code, and one fence rule for one file is worth more than two refined ones
    (R5 FINDING-5 refused for that reason - FENCE_RE forbids leading whitespace, so an indented block cannot
    toggle state, and an info string is consumed exactly as scan() consumes it).
    """
    fence_char: str | None = None
    fence_width = 0
    claim: tuple[int, str] | None = None
    withdrawn_at = 0
    for offset, line in enumerate(body_lines, start=1):
        fm = FENCE_RE.match(line)
        if fm:
            marker = fm.group(1)
            ch, w = marker[0], len(marker)
            if fence_char is None:
                fence_char, fence_width = ch, w
            elif ch == fence_char and w >= fence_width:
                fence_char, fence_width = None, 0
            continue
        if fence_char is not None:
            continue
        if DIVERGENCE_RE.match(line):
            if any(w in line.upper() for w in DIVERGENCE_EXCLUDE):
                withdrawn_at = offset
                continue
            claim = (offset, line.strip()[:160])
            continue
        if DIVERGENCE_NEGATION_RE.match(line):
            withdrawn_at = offset
    if claim is None or withdrawn_at > claim[0]:
        return None
    return claim


# BUG-1224 (2026-11-03): A PART'S CLOSURE IS NOT THE BUG'S CLOSURE. MEASURED: a note headed
# `### BUG-1222 LIMB (b) — CLOSED 2026-11-03: ...` closed the WHOLE bug — the third appearance of the class
# BUG-347 ("PARTIALLY FIXED" read as FIXED) and BUG-429 ("UNRESOLVED" read as RESOLVED) belong to: a status word
# ANYWHERE in a header decides, so a note ABOUT one part retires the parent. The slot rule (BUG-572) cannot help,
# because the slot legitimately reads "LIMB (b) — CLOSED 2026-11-03" — the words sit in the position a status
# belongs.
#
# THE SCOPE OF THE FIX IS THE PART OF THE FINDING THAT IS TRUE, and it was narrowed by MEASUREMENT, not by taste.
# The first draft made every note-KIND word (LIMB, FOLLOW-UP, ROUTE, DISPOSITION, ADDENDUM) a non-event, and the
# register immediately reported THREE bugs where it had reported one: BUG-308 and BUG-497 came back OPEN, both of
# them genuinely CLOSED by a header of the form
#   "## BUG-308 — follow-up (second instance found + fixed 2026-09-20)"
#   "## BUG-497 follow-up - FIXED 2026-09-25 (D-2640) - ..."
# Those are claims about the BUG: a follow-up instance of the same defect, fixed, completes it. A PART is a
# different thing — a proper subset of the bug's scope — so its closure cannot exhaust the bug, and this parser
# already says so in its own vocabulary: "a partial fix is an OPEN bug with progress attached" (BUG-347).
# Therefore only PART-naming words are non-events. Nothing else was widened.
PART_PREFIXES = ("LIMB", "PART", "PHASE", "ITEM", "SUB-ITEM")


def names_only_a_part(rest: str) -> bool:
    """True when a header REST begins by naming a PART of the bug, so it makes no claim about the whole (BUG-1224)."""
    head = QUOTE_RE.sub(" ", rest).strip().lstrip("\u2014\u2013-: ").upper()
    return any(head.startswith(word) and
               (len(head) == len(word) or not head[len(word)].isalnum())
               for word in PART_PREFIXES)


def classify(text: str) -> str:
    """Classify one header event. Precedence: negated(open) > reopened > partial(open) > closed > held > open.

    A caller that passes a REST naming only a PART gets "noop": a limb note may describe a closure without
    claiming one (BUG-1224).

    HELD sits AFTER closed on purpose (BUG-1283): a header that claims both — "(CLOSED 2026-11-05, held since
    March)" — is describing a closure, and a park may never outrank a repair. It sits BEFORE the fall-through
    to open because a park is a DECISION and an absent claim is not.
    """
    up = text.upper()
    if any(w in up for w in NEGATED_WORDS):
        return "open"
    if any(w in up for w in REOPEN_WORDS):
        return "reopened"
    if any(w in up for w in PARTIAL_WORDS):
        return "open"
    if any(w in up for w in CLOSE_WORDS):
        return "closed"
    #: BUG-1283: HELD binds only when it is the FIRST status claim in the slot. A header's slot carries ONE claim and
    #: then describes it - `(MED) - OPEN - the S4 "rolling" backup HELD 6 byte-identical slots: ...` is an OPEN bug
    #: whose title happens to use the verb, and reading the later word as the claim parked a live bug (measured on the
    #: live log, which is what makes this a rule and not a precaution). Any other status token appearing EARLIER owns
    #: the claim, and since every other token is handled above, an earlier token means the answer is OPEN.
    found = HELD_RE.search(up)
    if found:
        earlier = [up.find(word) for word in STATUS_WORDS + OPEN_WORDS if 0 <= up.find(word) < found.start()]
        if not earlier:
            return "held"
    return "open"


# BUG-572 (D-2689): the slot rule's KNOWN-ANSWER CONTROLS. Each case is a LIVE header (or the exact shape of
# one) and the status it must read. The FIRST three are the defect itself - a status word in a TITLE that the
# header is merely describing - and each of them read CLOSED before this rule: a closed bug whose fix nobody
# had done. The rest are the SHAPES THAT MUST NOT MOVE (a fix that tightens one direction must not lose the
# legal slot in another); the alternatives measured on 2026-09-27 broke exactly these.
SLOT_CASES: tuple[tuple[str, str, str], ...] = (
    ("the_title_may_not_decide",
     "(OPEN, LOW): the duplicate BUG-493 CLOSED block is NOT byte-identical (the earlier claim was FALSE)", "open"),
    ("a_noun_in_the_title_may_not_decide",
     "(LOW, OPEN 2026-09-23) - bug_status.json is schema-ASYMMETRIC: open is a list of objects, closed is a list "
     "of plain id strings", "open"),
    ("a_clause_about_the_incident_may_not_decide",
     "UPDATE (2026-09-26): the INCIDENT is closed by construction; the RAIL is still OWED", "open"),
    ("a_filename_in_the_title_may_not_decide",
     "\u2014 R2 verification provenance gap: r5 override set is unstamped; closed_menu.py has a dead constant "
     "(HIGH, 2026-09-20)", "open"),
    ("the_trailing_slot_still_decides",
     "No degenerate-arm guard: a collapsed arm could be read as a tie (HIGH, fixed 2026-09-21)", "closed"),
    ("the_trailing_slot_still_decides_a_quote",
     "Name collision: two different human instruments both called \"ANCHOR-1\" (MED, FIXED 2026-09-21)", "closed"),
    ("the_trailing_slot_still_decides_a_path",
     "decision numbering collision: DECISION-LOG.md leads config/decisions.yaml by 3 (FIXED, 2026-09-23)", "closed"),
    ("a_status_named_after_the_colon_still_decides",
     "(MED) - UPDATE 2026-09-23: FIXED code-side (the export re-run is an owner gate)", "closed"),
    ("the_leading_slot_outranks_the_title",
     "(MED \u2014 FIXED 2026-09-21): the C15 classifier treated \"PARTIALLY FIXED\" as CLOSED", "closed"),
    ("an_explicit_open_leading_slot_outranks_trailing_prose",
     "(OPEN, 2026-10-04) \u2014 the D2496 gate CANNOT DISTINGUISH a declared failure "
     "(the BUG-609 class, fixed for S2 only)", "open"),
    #: ORDER IS PART OF THE CONTRACT (D-2676 iv). These BUG-1466 controls are LAST on purpose: the mutation
    #: `status_slot_is_a_boundary_not_prose` declares `a_clause_about_the_incident_may_not_decide` as the control
    #: it expects to see fire, and the selftest is fail-fast, so a control placed above that declaration would
    #: pre-empt it and make a reviewed mutation unreadable. MEASURED 2026-11-18: with these first, the whole-set
    #: scan reported 'the runner DID go red, but not through the declared control'.
    #: BUG-1466 (2026-11-18): A TRAILING PARENTHETICAL IS A SLOT ONLY WHILE IT IS SHORT. The first case below
    #: reproduced LIVE on 2026-11-14 and silently parked a bug with an open remedy; the second is the same shape on
    #: a header that carries a colon, where the free-prose fallback cannot rescue it. The last two are the legal
    #: shapes the fix must not lose, and they are here because the remedy BUG-1466 first proposed (accept only
    #: tokens drawn from the status vocabulary) would have RETIRED BOTH REAL PARKS: `PARKED` and `DECISION` are
    #: prose that no status vocabulary can hold. The existing case
    #: `(LOW - filed 2026-09-27, D-2686 audit, HELD behind the META-LANE FREEZE)` is the third direction: a real
    #: park whose status word is the SIXTH word of its parenthetical, which is why a token-index window could not
    #: be used - the control fired on that case at every budget wide enough to admit it.
    ("a_sentence_in_brackets_may_not_park_a_bug",
     "AMENDMENT 2026-11-14 (SECOND \u2014 I OVERSTATED THE HELD POPULATION BY ~2.3x AND THE BUG'S OWN HEADLINE "
     "NUMBERS BY ~9x, BECAUSE TWO MEASUREMENTS WERE SHARING ONE WORD)", "open"),
    ("a_long_trailing_parenthetical_after_a_colon_may_not_close_a_bug",
     "UPDATE: the note is long (MED, and the re-run FIXED nothing at all and the lane is still wedged exactly as it was before)", "open"),
    ("a_declared_park_still_binds_however_long_its_parenthetical",
     "(HIGH, HELD 2026-11-05 - PARKED BY DECISION, NOT REPAIRED: NO PARSER REACHES A CLIENT-RENDERED SERP) - "
     "RUNG B IS HOLLOW", "held"),
    ("a_short_trailing_slot_still_decides_after_the_gate",
     "No degenerate-arm guard: a collapsed arm could be read as a tie (HIGH, fixed 2026-09-21)", "closed"),
)

#: BUG-1224's controls: the note-kind words that make no status claim, and the header shapes that must STILL
#: decide (a status word is legitimate in these positions, and losing them would be worse than the defect).
NO_EVENT_CASES: tuple[tuple[str, str, bool], ...] = (
    ("limb_is_a_part", "LIMB (b) - CLOSED 2026-11-03: the anthropic wire", True),
    ("a_dashed_limb_is_a_part", "\u2014 LIMB 2 (CLOSED 2026-11-03): the wire", True),
    ("part_is_a_part", "PART (b) - FIXED 2026-11-03: one half landed", True),
    ("a_status_slot_is_NOT_a_part", "(HIGH, OPEN 2026-11-03) - LIMB (b) is closed; limb (a) is owed", False),
    ("a_bare_status_is_NOT_a_part", "HIGH, FIXED 2026-09-21", False),
    ("a_title_that_merely_mentions_a_limb_is_NOT_a_part", "the LIMB parser misread a note", False),
    ("a_FOLLOW_UP_still_decides_MEASURED_BUG-308", "follow-up (second instance found + fixed 2026-09-20)", False),
    ("a_FOLLOW_UP_still_decides_MEASURED_BUG-497", "follow-up - FIXED 2026-09-25 (D-2640)", False),
)


# BUG-481: the divergence probe's KNOWN-ANSWER CONTROLS. Half of them are the two LIVE false positives a
# looser probe produced (BUG-314, BUG-773), because the rule is only worth having if it refuses them: a probe
# that reports 19 divergences where the honest figure is 8 is a probe nobody can act on.
DIVERGENCE_CASES: tuple[tuple[str, list[str], bool], ...] = (
    ("a_body_verdict_with_a_date_is_a_divergence",
     ["**RESOLVED 2026-09-19 (0a / G17):** `scripts/apply_serving_gate.py` is now the single writer"], True),
    ("a_body_verdict_with_a_decision_paren_is_a_divergence",
     ["**RESOLVED (2026-09-20, D-283 + D-284):** the universal-contra was NOT fundamental"], True),
    ("a_body_verdict_with_a_colon_is_a_divergence",
     ["FIXED (D-357 + code): config/vec_integrity.yaml now declares a PER-TABLE contract"], True),
    ("prose_that_STARTS_with_the_word_is_not_a_verdict",
     ["CLOSED, so any consumer that hash-checks the sheet before scoring aborts"], False),
    ("a_catalogue_entry_is_not_a_verdict",
     ["CLOSED probe vocabulary (`zip` = an end-of-central-directory must resolve"], False),
    ("a_partial_verdict_is_not_a_closure",
     ["RESOLVED (D-283 + D-284) - but PARTIALLY: the adoption step is still owed"], False),
    ("a_negated_verdict_is_not_a_closure",
     ["NOT RESOLVED 2026-10-25: the same shape reproduces"], False),
    ("a_fenced_verdict_is_documentation",
     ["```", "RESOLVED 2026-01-01: quoted in a repro", "```"], False),
    # MEASURED 2026-10-25: the two forms above were the ones I probed for, and the probe then MISSED a LIVE
    # closure at buglog line 454 (`**Status: FIXED** (code) - max_tokens 64 -> ...`) - the very shape BUG-481's
    # own strict probe used. A detector that reports 0 while the log holds 1 is the defect class it exists to
    # remove, so the explicit Status field is now a control in both directions.
    ("an_explicit_Status_field_is_a_divergence",
     ["- **status**: FIXED"], True),
    ("a_Status_field_naming_a_bold_colon_form_is_a_divergence",
     ["**Status:** FIXED - the mint path is a pure append"], True),
    ("a_Status_field_naming_OPEN_is_not_a_closure",
     ["- **Status**: OPEN"], False),
    ("a_fix_that_REGRESSED_is_not_a_closure",
     ["**Status:** FIXED, then REGRESSED 2026-10-01"], False),
    # R5 FINDING-1 (accepted in part): the four natural verdict forms a bullet, a full stop, an em dash and a
    # bold keyword followed by its colon are all CLAIMS and were missed. The lowercase prose form
    # ("Resolved in commit abc") is REFUSED - see the decision's accepted negatives: the log's own convention is
    # an uppercase verdict token, and the loose probe is exactly the 19-vs-8 regression this rule was narrowed for.
    ("a_bulleted_verdict_is_a_claim", ["- RESOLVED (BUG-123)"], True),
    ("a_full_stop_terminated_verdict_is_a_claim", ["CLOSED."], True),
    ("an_emdash_terminated_verdict_is_a_claim", ["RESOLVED \u2014 done"], True),
    ("a_bold_keyword_with_a_trailing_colon_is_a_claim", ["**RESOLVED**: the fix landed"], True),
    ("a_claim_that_MENTIONS_the_old_state_is_still_a_claim",
     ["RESOLVED (was UNRESOLVED for 3 days)"], True),
    # R5 FINDING-2 (accepted): a compound word after the field is prose, not a verdict.
    ("a_compound_word_after_the_Status_field_is_not_a_claim",
     ["- **Status**: FIXED-LENGTH columns overflow"], False),
    # R5 FINDING-3 (accepted): the bug's LAST word decides - a later negation withdraws an earlier claim.
    ("a_later_negation_WITHDRAWS_an_earlier_claim",
     ["**RESOLVED 2026-09-19:** landed", "", "STILL OPEN 2026-10-25: it came back"], False),
)


def divergence_faults() -> list[str]:
    """Every shape the divergence probe must read a given way, named on the first fault (BUG-481)."""
    faults: list[str] = []
    for name, body, want in DIVERGENCE_CASES:
        got = divergent_statement(body) is not None
        if got != want:
            faults.append("FAIL selftest/" + name + ": reads divergent=" + str(got) + ", expected " + str(want))
    # A divergence must NOT change the state: the header is the event (D-2642). This is the control that stops
    # a future author from "simplifying" the probe into a second status decider.
    folded = scan(["## BUG-901 (MED - OPEN) - live", "", "**RESOLVED 2026-10-01:** the fix landed"])
    if folded["BUG-901"]["status"] != "open" or folded["BUG-901"]["divergent"] is None:
        faults.append("FAIL selftest/a_divergence_must_not_close_the_bug: the body verdict changed the state")
    later = scan(["## BUG-902 (MED - OPEN) - live", "", "**RESOLVED 2026-10-01:** the fix landed",
                  "## BUG-902 (MED - RESOLVED 2026-10-02) - the event"])
    if later["BUG-902"]["status"] != "closed" or later["BUG-902"]["divergent"] is not None:
        faults.append("FAIL selftest/a_later_header_event_settles_the_divergence: the register kept it open")
    return faults


def slot_faults() -> list[str]:
    """Every live header shape the slot rule must read a given way; the first fault names itself (BUG-572)."""
    faults: list[str] = []
    for name, text, want in SLOT_CASES:
        got = classify(status_slot(text))
        if got != want:
            faults.append("FAIL selftest/" + name + ": " + repr(text[:52]) + " reads " + got + ", expected " + want)
    return faults


def no_event_faults() -> list[str]:
    """BUG-1224: a PART decides nothing about the whole; a status word in a status slot still decides everything."""
    faults: list[str] = []
    for name, rest, want in NO_EVENT_CASES:
        got = names_only_a_part(rest)
        if got != want:
            faults.append("FAIL selftest/" + name + ": " + repr(rest[:52]) + " reads " + str(got)
                          + ", expected " + str(want))
    return faults


def self_test() -> int:
    """Assert the classifier's registered edge cases before its output is trusted (BUG-347/BUG-572).

    Returns how many KNOWN-ANSWER CONTROLS fired (C20: a count is REPORTED, never hardcoded), so a caller can see
    that the controls RAN and not merely that nothing was printed.
    """
    cases = {
        "MED - FIXED 2026-09-21": "closed",
        "HIGH - OPEN 2026-09-21": "open",
        "MED - PARTIALLY FIXED 2026-09-21": "open",
        "MED - FIXED, REGRESSED 2026-09-21": "reopened",
        # BUG-1032: "regression" is a noun, not a reopen event; only the verb "REGRESSED" re-opens.
        "MED - OPEN (not a regression)": "open",
        "LOW - CLOSED INVALID": "closed",
        "MED - RESOLVED (cleaned up)": "closed",
        # BUG-1031: a TOMBSTONED verdict in a slot position is terminal (closed), not open.
        "MED - TOMBSTONED 2026-09-25": "closed",
        # BUG-1283: a park is a THIRD state, and it may never outrank a repair ("CLOSED, held since March"
        # is a closure being described). The live header that produced this control is BUG-585's.
        "(LOW - filed 2026-09-27, D-2686 audit, HELD behind the META-LANE FREEZE)": "held",
        "(HIGH, HELD 2026-11-05 - rung B is parked by decision) - the title": "held",
        "(MED, CLOSED 2026-11-05, held since March)": "closed",
        # ...and a word CONTAINING "held" is prose: a substring rule would retire a live bug (BUG-429 class).
        "(MED, OPEN 2026-11-05 - the assumption was WITHHELD from the model)": "open",
        # THE LIVE HEADER THAT BROKE THE FIRST ATTEMPT AT THIS RULE, kept verbatim: its leading paren carries no
        # status word, the colon is inside the title, and "held" sits after an "OPEN" claim - so the verb in the
        # sentence parked a live bug twice before this control existed. A park must be the FIRST claim in a
        # structural slot, never a word in a sentence (BUG-350/BUG-1283).
        "(MED) - OPEN - the S4 \"rolling\" backup held 6 byte-identical slots: one recovery point": "open",
        # ...and the compound forms the register already writes: a hyphen or an underscore makes it prose too.
        "(MED, HELD-OUT 2026-09-09) - 150 example ids": "open",
        "(LOW, FREE-HELD)": "open",
        # the colon-delimited segment IS a structural slot, so the register's dominant style must park correctly.
        "MED \u2014 HELD: the vendor has not shipped": "held",
        # BUG-429 shapes, taken from live headers:
        "HIGH, OPEN - UNRESOLVED": "open",
        "MED - UNFIXED 2026-09-24": "open",
        "LOW - NOT CLOSED, FIXED PENDING REVIEW": "open",
        # BUG-350 shapes, taken from live headers:
        "MED FIXED 2026-09-21): the C15 classifier treated PARTIALLY FIXED as CLOSED": "closed",
        "No degenerate-arm guard: a collapsed arm could be read as a tie (HIGH, fixed 2026-09-21)": "closed",
    }
    for text, want in cases.items():
        got = classify(status_slot(text))
        if got != want:
            raise SystemExit(f"FAIL-CLOSED: bug_status self-test {text!r} -> {got}, expected {want}")
    faults = slot_faults()
    if faults:
        raise SystemExit("FAIL-CLOSED (C16): " + faults[0] + " (BUG-572: a status word in a header's TITLE may "
                         "not decide a bug's status)")
    notes = no_event_faults()
    if notes:
        raise SystemExit("FAIL-CLOSED (C16): " + notes[0] + " (BUG-1224: a note ABOUT one limb may not decide "
                         "the parent bug's status)")
    div = divergence_faults()
    if div:
        raise SystemExit("FAIL-CLOSED (C16): " + div[0] + " (BUG-481: a body paragraph that claims a closure "
                         "must be REPORTED as divergent, never silently picked as the bug's state)")
    # BUG-634: a header QUOTED inside a fenced repro block is documentation, not a status event.
    fence_fixture = [
        "## BUG-900 (CLOSED, 2026-10-04) — the real header",
        "```",
        "## BUG-900 (REOPEN, 2026-10-04) — quoted in a repro, must not re-open",
        "```",
    ]
    fence_scanned = scan(fence_fixture)
    if len(fence_scanned["BUG-900"]["events"]) != 1 or fence_scanned["BUG-900"]["status"] != "closed":
        raise SystemExit("FAIL-CLOSED (BUG-634): a fenced header quoted in a repro was parsed as a status event")
    #: D-3600 re-take PAIRED CONTROLS. The detector is the weakest link (a prefix match, not a reading of intent), so
    #: both directions are pinned: a body with a runnable line must be YES, and the same body without one must be NO.
    _p = ("python3 ", "just ")
    if not carries_retake("blah\n    python3 scripts/x.py --check\nblah", _p):
        raise SystemExit("FAIL-CLOSED (D-3600): a body whose line starts with a command was not detected")
    if carries_retake("blah\n the number was 47 last week \nblah", _p):
        raise SystemExit("FAIL-CLOSED (D-3600): prose mentioning a number was taken for a re-take command")
    if carries_retake("", _p):
        raise SystemExit("FAIL-CLOSED (D-3600): an EMPTY evidence body was taken for a re-take command")
    #: FOUR ids, so the boundary is tested in BOTH directions and not merely in the quiet one: 1619 (legacy, no
    #: command) must land in LEGACY, 1620 (exactly AT the boundary, with a command) must land nowhere, 1621 (NEW, no
    #: command) must FIRE, and 1622 (NEW, with a command) must land nowhere.
    _fx = {"BUG-1619": {"id": "BUG-1619", "status": "open", "evidence": "no command here"},
           "BUG-1620": {"id": "BUG-1620", "status": "open", "evidence": "python3 scripts/x.py"},
           "BUG-1621": {"id": "BUG-1621", "status": "open", "evidence": "no command here either"},
           "BUG-1622": {"id": "BUG-1622", "status": "open", "evidence": "just health"}}
    _nb, _nm, _lb, _lm = retake_gate(_fx, {"gate_after_id": "BUG-1620", "command_prefixes": list(_p),
                                           "max_missing_new": 0, "max_missing_legacy": 9,
                                           "seeded_max_missing_legacy": 9})
    if (_nb, _nm, _lb, _lm) != (1, ["BUG-1621"], 1, ["BUG-1619"]):
        raise SystemExit("FAIL-CLOSED (D-3600): the birth boundary is wrong - got new=" + repr(_nm)
                         + " legacy=" + repr(_lm) + "; expected new=['BUG-1621'] (above the boundary, no command) "
                         "and legacy=['BUG-1619'] (at or below it, no command)")
    return len(cases) + len(SLOT_CASES) + len(DIVERGENCE_CASES) + len(NO_EVENT_CASES) + 6 + bucket_controls()


def scan(text_lines: list[str]) -> dict[str, dict]:
    """Fold header events, in file order, into one status per bug id.

    BUG-634: fenced code blocks are masked. A header QUOTED inside a repro fence is documentation,
    not a status event, so fence-delimited lines never match HEADER_RE.
    """
    bugs: dict[str, dict] = {}
    fence_char: str | None = None
    fence_width: int = 0
    hdr_lines: list[int] = []      # BUG-481: every header LINE, so a bug's LAST body can be delimited exactly
    for i, line in enumerate(text_lines, start=1):
        fm = FENCE_RE.match(line)
        if fm:
            marker = fm.group(1)
            ch, w = marker[0], len(marker)
            if fence_char is None:
                fence_char, fence_width = ch, w
            elif ch == fence_char and w >= fence_width:
                fence_char, fence_width = None, 0
            continue
        if fence_char is not None:
            continue  # inside a fenced block — a quoted header here is not an event
        m = HEADER_RE.match(line)
        if not m:
            continue
        bid, rest = m.group(1), m.group(2).strip()
        hdr_lines.append(i)
        rec = bugs.setdefault(bid, {"id": bid, "status": "open", "events": [], "title": _title(rest), "line": i})
        rec["last_event_line"] = i
        #: The FIRST header names the bug (a title is its identity) and the LAST one states its condition. Both are
        #: carried because the HELD face printed the FIRST under a column labelled "last header" and so asserted the
        #: very status the register had just denied (MEASURED: BUG-1275's held row read "(HIGH, OPEN 2026-11-05)").
        rec["last_title"] = _title(rest)
        event = "noop" if names_only_a_part(rest) else classify(status_slot(rest))
        rec["events"].append({"line": i, "event": event, "text": rest[:140]})
        if event == "closed" and rec["status"] in ("open", "held"):
            rec["status"] = "closed"
        elif event == "reopened":
            rec["status"] = "open"
        elif event == "held" and rec["status"] == "open":
            #: BUG-1283: the FOLD needs the third state as much as the classifier does. Without this branch a header
            #: reading HELD was classified correctly and then DISCARDED - the bug stayed open, so the fix would have
            #: been a token nobody could observe, which is the defect one layer down from the one it repairs.
            rec["status"] = "held"
    # BUG-481: a bug counted OPEN whose own last paragraph CLAIMS a closure is DIVERGENT. The state is NOT
    # changed - the header remains the event (D-2642) - so the register cannot silently release a bug that
    # another paragraph calls fixed, and it cannot silently call fixed what no event closed either.
    for rec in bugs.values():
        rec["divergent"] = None
        #: BUG-1283: the probe runs for HELD as well as OPEN. A park is a decision not to WORK, and it may never hide a
        #: closure claim: a parked bug whose own body says "FIXED" is exactly the disagreement this probe exists to
        #: surface, and skipping it would have made parking the cheapest way to silence a divergence.
        if rec["status"] not in ("open", "held"):
            continue
        last = int(rec["last_event_line"])
        nxt = next((h for h in hdr_lines if h > last), len(text_lines) + 1)
        hit = divergent_statement(text_lines[last:nxt - 1])
        if hit is not None:
            rec["divergent"] = {"line": last + hit[0], "statement": hit[1]}
    # D-3212 (2026-10-28): a bug's EVIDENCE is the body under EVERY header event of that id, and this census is
    # the ONE parser of that file (C12) - so it, and only it, may publish what the evidence NAMES. It publishes
    # the artifact TOKENS, not the prose: the prose stays in the append-only register, and a derived index that
    # carried 266 bodies would grow by megabytes on every re-derivation. A bug's route lives in its evidence
    # body; a reader that saw only `id + title` reported 231 open bugs as unrouted when 83 of them name the very
    # artifact an owning capability already holds (D-3212, measured).
    for rec in bugs.values():
        spans = []
        for start in sorted(e["line"] for e in rec["events"]):
            nxt = next((h for h in hdr_lines if h > start), len(text_lines) + 1)
            spans.append("\n".join(text_lines[start:nxt - 1]))
        rec["evidence"] = "\n".join(spans)
    return bugs


def retake_config() -> dict[str, Any]:
    """The re-take gate's declaration (C12), read fail-closed.

    WHY A CONFIG AND NOT CONSTANTS: the command prefixes, the birth boundary and the ceilings are POLICY, and policy
    that lives in code is a second home that goes stale while the rail that reads it stays green (C12/D-2646).
    """
    import yaml

    if not RETAKE_CFG.exists():
        raise SystemExit("FAIL-CLOSED (D-3600): " + str(RETAKE_CFG) + " is absent - the gate has no declaration, so it "
                         "cannot tell a NEW entry from a legacy one and must not guess")
    doc = yaml.safe_load(RETAKE_CFG.read_text(encoding="utf-8")) or {}
    block = doc.get("retake") or {}
    for key in ("gate_after_id", "command_prefixes", "max_missing_new", "max_missing_legacy",
                "seeded_max_missing_legacy"):
        if key not in block:
            raise SystemExit("FAIL-CLOSED (D-3600): config/buglog_retake.yaml#retake declares no " + key)
    return block


def carries_retake(evidence: str, prefixes: tuple[str, ...]) -> bool:
    """True when the bug's OWN evidence contains a line a reader can RUN (D-3273: this is what the instrument says).

    It does NOT claim the command re-takes the headline number - a regex cannot read intent. That is the next layer,
    and it is named as un-mechanised in the config rather than implied here.
    """
    for line in evidence.splitlines():
        if line.strip().startswith(prefixes):
            return True
    return False


#: FT-2 MOVE 1 (2026-11-23): the THREE populations a no-re-take id can be in. A re-take command is a property of
#: the ENTRY; whether the surface that entry reports on still EXISTS is a property of the TREE. Conflating the two
#: is what turned "352 memory" into a policy question, and the measurement splits it: over the live register, 296 of
#: the 352 name an artifact that is in the tree today, 8 name only artifacts that are gone, and 48 name none at all.
#: So one act that archives the 352 would declare 296 live defects to be history - D-3547's mute, at register scale.
BUCKET_PRESENT = "artifact present"
BUCKET_ABSENT = "artifact absent"
BUCKET_OUTSIDE = "named outside the tree"
BUCKET_NO_ARTIFACT = "no artifact named"
BUCKET_ORDER = (BUCKET_PRESENT, BUCKET_ABSENT, BUCKET_OUTSIDE, BUCKET_NO_ARTIFACT)
#: A path this repository cannot see. MEASURED 2026-11-24, the correction that stopped a wrong retire: of the 8 ids
#: the first cut called ABSENT, FIVE name `~/.../oMLX/config.json`, `/Applications/...` or `/tmp/x.sh` - real paths
#: in the operator's HOME, which the tree cannot read. "I cannot see it" is not "it expired", and the first cut's
#: print called that population "candidates for a TOMBSTONED event": a phrasing that invited exactly the wrong act.
OUTSIDE_PATH_RE = re.compile(r"(?<![\w.])/(?:Users|Volumes|Applications|private|tmp|opt|usr|etc|var)/|(?<![\w.])~/")
_artifact_roots: list[Path] | None = None


def artifact_roots() -> list[Path]:
    """The repo root and every TOP-LEVEL directory under it, DISCOVERED - no declared root list to go stale (C12).

    Memoized per process. A declared list of search roots would be a second home for the repo's layout (D-2642)
    that nothing re-takes when the layout moves; discovery cannot disagree with the tree it is asking about.
    """
    global _artifact_roots
    if _artifact_roots is None:
        _artifact_roots = [REPO] + sorted(p for p in REPO.iterdir() if p.is_dir() and not p.name.startswith("."))
    return _artifact_roots


def artifact_exists(token: str, roots: list[Path] | None = None) -> bool:
    """Does the artifact this token NAMES exist where the tree keeps it?

    Evidence prose cites a bare basename as often as a repo-relative path (`lib/artifact_tokens.py` says so in the
    pattern's own comment), so both shapes are asked rather than the stricter one only.
    """
    return any((r / token).exists() for r in (roots if roots is not None else artifact_roots()))


def retake_bucket(title: str, evidence: str, exists=artifact_exists) -> str:
    """Which population a no-re-take id belongs to (FT-2 move 1): PRESENT | ABSENT | OUTSIDE | NO_ARTIFACT.

    It is a READING, never a verdict. ABSENT says every artifact-shaped token in the entry's OWN text is gone from
    the tree AND the entry names no path outside it - not that the defect was imaginary, because a bug may name its
    surface in prose the tokenizer cannot see. OUTSIDE is the bucket that keeps ABSENT honest: a home-directory or
    /Applications path is a real subject this tree cannot read, so it can neither confirm nor retire it. That is why
    a retire drawn from ABSENT is still confirmed by a reader before it is written - and why the first cut of this
    instrument (8 "candidates", 5 of them naming `~/.../oMLX/config.json`) retired nothing.
    """
    text = " ".join([str(title or ""), str(evidence or "")])
    toks = tokens(text)
    if toks and any(exists(t) for t in toks):
        return BUCKET_PRESENT
    if OUTSIDE_PATH_RE.search(text):
        return BUCKET_OUTSIDE
    return BUCKET_ABSENT if toks else BUCKET_NO_ARTIFACT


def bucket_controls() -> int:
    """FT-2 move 1 PAIRED controls: every bucket reachable, and PRESENT/NOTHING never swappable.

    Each case is pinned in both directions the detector could fail: an artifact that exists must read PRESENT, the
    SAME token made absent must read ABSENT, prose with no artifact must read NO_ARTIFACT, and an EMPTY body must
    not be silently treated as "a subject was named" (the 8 empty-body ids in the live register are real).
    """
    on = {"scripts/bug_status.py": True}
    exists = lambda t: bool(on.get(t))  # noqa: E731 - a one-line injection, not a second implementation
    cases = (
        ("see scripts/bug_status.py", BUCKET_PRESENT, "an artifact that exists was not read as PRESENT"),
        ("see scripts/no_such_artifact.py", BUCKET_ABSENT, "an artifact that is gone was not read as ABSENT"),
        ("no path at all, only prose", BUCKET_NO_ARTIFACT, "prose naming no artifact was not read as NO_ARTIFACT"),
        ("", BUCKET_NO_ARTIFACT, "an EMPTY body was taken for a named subject"),
        #: the correction of 2026-11-24: a HOME path is unreadable here, never "expired" - and a token that DOES
        #: resolve still wins, so the bucket cannot hide a live subject behind an unrelated out-of-tree path.
        ("see scripts/no_such_artifact.py and ~/.omlx/config.json", BUCKET_OUTSIDE,
         "an out-of-tree subject was read as ABSENT (the retire that measurement refused)"),
        ("see scripts/bug_status.py and ~/.omlx/config.json", BUCKET_PRESENT,
         "a resolving artifact was overridden by an unrelated out-of-tree path"),
    )
    for body, want, why in cases:
        got = retake_bucket("a title", body, exists)
        if got != want:
            raise SystemExit("FAIL-CLOSED (FT-2 move 1): " + why + " - got " + repr(got) + ", expected " + repr(want))
    return len(cases)


def retake_gate(bugs: dict[str, dict], block: dict[str, Any]) -> tuple[int, list[str], int, list[str]]:
    """Split OPEN ids into NEW (held to zero) and LEGACY (counted, never rewritten). D-3597/D-3600.

    Returns (new_missing, new_ids, legacy_missing, legacy_ids). An id that is not `BUG-<digits>` is a fault, not a
    default: a malformed id would silently join the legacy bucket, which is the one place a lazy parse could hide.
    """
    prefixes = tuple(str(x) for x in block["command_prefixes"])
    boundary = int(str(block["gate_after_id"]).replace("BUG-", ""))
    new_missing: list[str] = []
    legacy_missing: list[str] = []
    for rec in bugs.values():
        if rec["status"] != "open":
            continue
        try:
            num = int(str(rec["id"]).replace("BUG-", ""))
        except ValueError as exc:
            raise SystemExit("FAIL-CLOSED (D-3600): unparseable bug id " + repr(rec["id"]) + " - " + str(exc)) from exc
        if carries_retake(rec.get("evidence", ""), prefixes):
            continue
        (new_missing if num > boundary else legacy_missing).append(rec["id"])
    key = lambda i: int(str(i).replace("BUG-", ""))  # noqa: E731
    return len(new_missing), sorted(new_missing, key=key), len(legacy_missing), sorted(legacy_missing, key=key)


def declared_outputs() -> dict[str, str]:
    """
    This generator's outputs, read from the ONE ownership declaration (D-2646/C12) - never restated here.

    WHY NOT A LITERAL: "which files does this script write" is a DECLARED fact (config/artifact_ownership.yaml,
    D-401); a second copy of it inside this file would be the two-homes defect (D-2646), and the copy is the one
    that goes stale. Fail closed (C16): a generator that cannot read its own declaration cannot tell a GOVERNED
    write from a FOREIGN one, and that distinction is the whole of BUG-530.
    """
    import yaml  # lazy, matching scripts/lib/write_guard.py's own idiom (keeps this module's imports minimal)
    if not OWNERSHIP.exists():
        raise SystemExit("FAIL-CLOSED (BUG-530/D-401): " + str(OWNERSHIP) + " is absent - the declaration is the "
                         "only source for which files this generator owns, so its outputs cannot be classified")
    doc = yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}
    mine = [str(p) for p, spec in (doc.get("artifacts") or {}).items()
            if str((spec or {}).get("writer_of_record") or "") == WRITER]
    by_suffix = {Path(p).suffix: p for p in mine}
    missing = [s for s in (".json", ".md") if s not in by_suffix]
    if missing:
        raise SystemExit("FAIL-CLOSED (BUG-530): config/artifact_ownership.yaml declares no " + " / ".join(missing)
                         + " output for writer_of_record " + WRITER + " (declared: " + str(mine) + ")")
    return by_suffix


def emit(target: Path, text: str) -> None:
    """
    Write one output crash-safely (C6), routed through the guard when the target IS a declared artifact.

    THE ROUTING IS BY IDENTITY, NOT BY NAME (the BUG-528/BUG-531 class): the target is RESOLVED - symlinks and
    '..' collapsed - before it is compared with the resolved declared artifacts, so the dotted form
    './governance/../governance/bug_status.json' is the governed write it looks like. A string compare would let
    that form bypass the guard, which is the same defect shape as a rename bypassing a lock (BUG-528).
    A FOREIGN target (scripts/check_bug_status.py re-derives into a TEMP dir and byte-compares) goes through the
    SAME guard call: it is the only legal whole-document writer (D-401/I1), and using it keeps crash-safety as ONE
    implementation instead of a second local copy. Such a target is written with journal=False, because a mutation
    receipt for a file that is not an artifact would make the ledger read as if a declaration had been rewritten.
    """
    governed = {str((REPO / p).resolve()) for p in declared_outputs().values()}
    resolved = str(Path(target).resolve())
    write_guard.write_document(Path(target), text, writer=WRITER, owned_keys={write_guard.OWNED_ANY},
                               backup=False, journal=resolved in governed)
    #: R5 2026-11-23 (the reviewer's one concern, answered by making the claim THIS writer's own): the callee already
    #: reads its write back and refuses on a mismatch (scripts/lib/write_guard.py#write_document, C6), so this second
    #: read is deliberately REDUNDANT - one line, one read of at most the artifact's own size. It is here because the
    #: census is the face other rails compare against, and "the helper promised" is not a receipt of THIS write.
    if Path(target).read_text(encoding="utf-8") != text:
        raise SystemExit("FAIL-CLOSED (C6): " + str(target) + " does not hold the bytes this census just wrote")


def main() -> int:
    """Re-derive the status index, write it, and state the C15 consequence."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true",
                    help="the known-answer controls only: no log is read and no artifact is written")
    ap.add_argument("--retake-gate", action="store_true",
                    help="D-3597/D-3600: refuse when a NEW bug carries no re-take command, or when a legacy ceiling rose")
    ap.add_argument("--retake-buckets", action="store_true",
                    help="FT-2 move 1: split the no-re-take ids by whether the artifact they NAME still exists "
                         "(PRESENT | ABSENT | NO_ARTIFACT). PRINT-ONLY on purpose: a derived face that read the tree "
                         "would go stale the moment a file moved, so this reading is asked for, never committed")
    ap.add_argument("--json-out")
    ap.add_argument("--md-out")
    args = ap.parse_args()
    controls = self_test()
    if args.selftest:
        print("ok selftest: bug_status " + str(controls) + " known-answer control(s) fire (BUG-347/429/572)")
        return 0
    outs = declared_outputs()   # the defaults ARE the declared artifact paths - one home (D-2646)
    json_out = args.json_out or outs[".json"]
    md_out = args.md_out or outs[".md"]
    bugs = scan(BUGLOG.read_text(encoding="utf-8").splitlines())
    open_ids = sorted((b for b in bugs.values() if b["status"] == "open"), key=lambda b: int(b["id"][4:]))
    closed_ids = sorted((b for b in bugs.values() if b["status"] == "closed"), key=lambda b: int(b["id"][4:]))
    # BUG-1283: a THIRD bucket, never folded into either of the other two. `open` + `closed` + `held` == total,
    # which is the arithmetic a reader can check in one line and the reason the account is auditable at all.
    held_ids = sorted((b for b in bugs.values() if b["status"] == "held"), key=lambda b: int(b["id"][4:]))
    # D-3597 clause 2: the READ PATH carries the re-take question, so a reader sees it without a search over prose.
    rblock = retake_config()
    retake_prefixes = tuple(str(x) for x in rblock["command_prefixes"])
    for _rec in bugs.values():
        _rec["retake"] = carries_retake(_rec.get("evidence", ""), retake_prefixes)
    new_missing_n, new_missing_ids, legacy_missing_n, legacy_ids = retake_gate(bugs, rblock)
    if args.retake_gate:
        faults = 0
        if int(rblock["max_missing_legacy"]) > int(rblock["seeded_max_missing_legacy"]):
            print("FAIL-CLOSED (D-3600): retake.max_missing_legacy " + str(rblock["max_missing_legacy"])
                  + " is ABOVE its seeded value " + str(rblock["seeded_max_missing_legacy"])
                  + " - a ceiling declared shrink-only may not be RAISED to make a gate quiet (T-359's rule, "
                    "applied to this register)")
            faults += 1
        if new_missing_n > int(rblock["max_missing_new"]):
            print("FAIL (D-3600): " + str(new_missing_n) + " NEW open bug(s) above " + str(rblock["gate_after_id"])
                  + " carry no re-take command (ceiling " + str(rblock["max_missing_new"]) + "): "
                  + ", ".join(new_missing_ids))
            print("   a claim that carries no way to re-take it is not a finding, it is a memory (D-3597). Add the one")
            print("   line that re-measures the headline number, or declare why it cannot be re-taken.")
            faults += 1
        if legacy_missing_n > int(rblock["max_missing_legacy"]):
            print("FAIL (D-3600): legacy open bugs without a re-take command ROSE to " + str(legacy_missing_n)
                  + " (ceiling " + str(rblock["max_missing_legacy"]) + ") - the legacy ceiling is shrink-only")
            faults += 1
        if faults:
            return 1
        print("ok retake gate: " + str(new_missing_n) + " new / " + str(legacy_missing_n) + " legacy open bug(s) carry no "
              "re-take command (ceilings " + str(rblock["max_missing_new"]) + " / "
              + str(rblock["max_missing_legacy"]) + ", legacy shrink-only) of " + str(len(open_ids)) + " open")
        return 0
    if args.retake_buckets:
        # FT-2 move 1: a PRINTED reading, never a written face - a committed derived file that reads the tree would
        # go stale the moment a file moved, which is the cascade this deliberately does not create.
        buckets: dict[str, list[str]] = {b: [] for b in BUCKET_ORDER}
        empty_by_bucket: dict[str, int] = {b: 0 for b in BUCKET_ORDER}
        for tid in legacy_ids:
            rec = bugs[tid]
            body = str(rec.get("evidence") or "")
            bucket = retake_bucket(rec.get("title", ""), body)
            buckets[bucket].append(tid)
            if not body.strip():
                empty_by_bucket[bucket] += 1
        print("re-take buckets over " + str(legacy_missing_n) + " legacy open id(s) with no runnable re-take command "
              "(boundary " + str(rblock["gate_after_id"]) + "):")
        print("  " + BUCKET_PRESENT.ljust(18) + str(len(buckets[BUCKET_PRESENT])).rjust(4)
              + "  the surface the entry reports on EXISTS in the tree today - real work, not memory")
        print("  " + BUCKET_ABSENT.ljust(18) + str(len(buckets[BUCKET_ABSENT])).rjust(4)
              + "  EVERY named artifact is gone from the tree AND no path outside it is named: the population expired"
              + " by itself (D-3547). A REVIEW list, never a retire list - a reader confirms each first")
        print("  " + BUCKET_OUTSIDE.ljust(18) + str(len(buckets[BUCKET_OUTSIDE])).rjust(4)
              + "  names a path this tree CANNOT see (~/, /Applications/, /tmp/): neither confirmed nor retirable here")
        print("  " + BUCKET_NO_ARTIFACT.ljust(18) + str(len(buckets[BUCKET_NO_ARTIFACT])).rjust(4)
              + "  prose only, of which " + str(empty_by_bucket[BUCKET_NO_ARTIFACT])
              + " carry an EMPTY body: a re-take needs a subject first")
        if buckets[BUCKET_ABSENT]:
            print("  REVIEW list for the ABSENT set (confirm each before any retire): " + ", ".join(buckets[BUCKET_ABSENT]))
        return 0
    divergent = [b for b in bugs.values() if b["status"] in ("open", "held") and b.get("divergent")]
    # D-3613 clause 2: the FIX | WAIVED split. MUST_FIX is the register's open population MINUS the waivers that
    # are valid today; WAIVED is a NAMED population with its scope and its expiry, never a silent subtraction.
    try:
        waiver_doc = repair_waivers.load()
        waived_rows, waiver_faults, waiver_expired = repair_waivers.join(bugs, waiver_doc)
    except Exception as exc:  # a malformed waiver file is a FAULT, never read as "no waivers" (C16)
        waiver_doc, waived_rows, waiver_expired = {}, [], []
        waiver_faults = [f"config/repair_waivers.yaml could not be read: {exc}"]
    must_fix_ids, waived_ids = repair_waivers.split_populations([b["id"] for b in open_ids], waived_rows)
    payload = {"schema_version": "1.2", "source": "governance/buglog.md",
               "parser": "scripts/bug_status.py", "total_ids": len(bugs), "open_n": len(open_ids),
               "closed_n": len(closed_ids), "held_n": len(held_ids), "c15_threshold": C15_THRESHOLD,
               "c15_must_append_to_handoffs": len(open_ids) >= C15_THRESHOLD,
               "divergent_n": len(divergent),
               # D-3613 clause 2: the disposition split, with expired and INVALID declarations named so a waiver
               # can never be a rubber stamp and a broken one can never pass as "no waivers".
               "must_fix_n": len(must_fix_ids),
               "waived_n": len(waived_ids),
               "waived": waived_rows,
               "waiver_expired": waiver_expired,
               "waiver_faults": waiver_faults,
               "waiver_decision": str(waiver_doc.get("decision") or ""),
               # D-3597 clause 2: the re-take question on the read path, with BOTH populations named - a single count
               # would let a shrinking legacy bucket hide a new entry that carries no command.
               "retake_n": {"new_missing": new_missing_n, "legacy_missing": legacy_missing_n},
               "retake_gate_after_id": str(rblock["gate_after_id"]),
               "divergent": [{"id": b["id"], "line": b["divergent"]["line"],
                              "statement": b["divergent"]["statement"]} for b in divergent],
               "open": [{"id": b["id"], "title": b["title"], "events": len(b["events"]), "retake": b["retake"],
                         # D-3212: the artifacts this bug's OWN evidence names, so the route graph can ask the
                         # same question of a bug that it already asks of a task (whose six evidence fields it
                         # reads). Absent on purpose for CLOSED ids, which carry no route question.
                         "artifacts": tokens(b.get("evidence", ""))} for b in open_ids],
               "closed": [b["id"] for b in closed_ids],
               "held": [{"id": b["id"], "title": b["last_title"], "first_title": b["title"]} for b in held_ids]}
    emit(REPO / json_out, json.dumps(payload, indent=2) + "\n")
    rows = ["| id | title (last header) | events | re-take |", "|---|---|---|---|"]
    rows += ["| " + b["id"] + " | " + str(b["title"]) + " | " + str(len(b["events"])) + " | "
             + ("yes" if b["retake"] else "no") + " |" for b in open_ids]
    div_rows = ["", "**DIVERGENT " + str(payload["divergent_n"]) + "** open id(s) whose OWN last paragraph claims a",
                "closure that no header event records (BUG-481). They stay counted OPEN - the header is the event",
                "(D-2642) - so nothing is closed by a paragraph and nothing is hidden by one either.", ""]
    if divergent:
        div_rows += ["| id | body line | the claim |", "|---|---|---|"]
        div_rows += ["| " + b["id"] + " | " + str(b["divergent"]["line"]) + " | "
                     + str(b["divergent"]["statement"]).replace("|", "\\|") + " |" for b in divergent]
    held_rows = []
    if held_ids:
        held_rows = ["", "**HELD " + str(payload["held_n"]) + "** id(s) the owner has DECIDED not to work now. They are",
                     "not repaired and not hidden: they leave `open` so the burndown means what it says, and they",
                     "are listed here so a park is a decision on the record rather than a silence (BUG-1283).", "",
                     "| id | title (LAST header - the condition it is parked on) |", "|---|---|"]
        held_rows += ["| " + b["id"] + " | " + str(b["last_title"]) + " |" for b in held_ids]
    # D-3613 clause 2: the WAIVED population gets its own block for the same reason HELD does — a decision on the
    # record, in the place a reader looks, with the scope and the expiry visible so a waiver cannot become folklore.
    waived_md: list[str] = []
    if waived_rows or waiver_expired or waiver_faults:
        waived_md = ["", "**WAIVED " + str(len(waived_rows)) + "** open id(s) the owner has DECIDED not to repair before "
                     "the date shown. They stay OPEN in the register (the header is the event, D-2642) and leave",
                     "MUST_FIX only while their waiver is valid.", "",
                     "| id | scope | expires | owner word |", "|---|---|---|---|"]
        waived_md += ["| " + w["bug_id"] + " | " + str(w["scope"]).replace("|", "\\|") + " | " + w["expires"]
                      + " | " + str(w["owner_word"]).replace("|", "\\|") + " |" for w in waived_rows]
        waived_md += [""] + ["**EXPIRED** " + e["bug_id"] + " (" + e["expires"] + ") — back in MUST_FIX with no other "
                              "act; re-declare it or repair it." for e in waiver_expired]
        waived_md += [""] + ["**WAIVER FAULT** " + str(f).replace("|", "\\|") for f in waiver_faults]
    head = ["# Bug status index (mechanical, re-derived)", "",
            "Re-derive with `python3 scripts/bug_status.py` (source: `governance/buglog.md`).", "",
            "**" + str(payload["open_n"]) + " open** / " + str(payload["closed_n"]) + " closed / " + str(payload["held_n"])
            + " held of " + str(payload["total_ids"]) + " ids.",
            "**MUST_FIX " + str(payload["must_fix_n"]) + " / WAIVED " + str(payload["waived_n"]) + "** (D-3613: a decided "
            + "not-to-fix bug leaves MUST_FIX by a scoped, dated, owner-signed waiver in `config/repair_waivers.yaml`; "
            + "it stays OPEN in the register, because the register records what happened, not what was decided about it).",
            "C15 append-to-handoffs required: **" + str(payload["c15_must_append_to_handoffs"]) + "** (threshold " + str(C15_THRESHOLD) + ").",
            "Re-take gate (D-3600): **" + str(new_missing_n) + " new / " + str(legacy_missing_n) + " legacy** open id(s) carry no runnable re-take command",
            "(boundary " + str(rblock["gate_after_id"]) + "; the legacy ceiling is shrink-only, so this number may fall and may not rise)."]
    emit(REPO / md_out, "\n".join(head + div_rows + rows + held_rows + waived_md) + "\n")
    print("OPEN " + str(payload["open_n"]) + " / CLOSED " + str(payload["closed_n"]) + " / HELD "
          + str(payload["held_n"]) + " of " + str(payload["total_ids"])
          + " | DIVERGENT " + str(payload["divergent_n"]))
    # D-3613 clause 2: the disposition split, and an EXPIRED or invalid waiver named in the same breath as the
    # count it changes — a waiver that stops waiving must be as loud as one that starts.
    print("MUST_FIX " + str(payload["must_fix_n"]) + " / WAIVED " + str(payload["waived_n"])
          + " (of the " + str(payload["open_n"]) + " open; waivers in " + str(repair_waivers.WAIVERS_PATH.relative_to(REPO)) + ")")
    for e in waiver_expired:
        print("EXPIRED waiver " + e["bug_id"] + " (" + e["expires"] + ") — MUST_FIX again: " + e["title"][:70])
    for f in waiver_faults:
        print("WAIVER FAULT " + f)
    print("open ids: " + ", ".join(b["id"] for b in open_ids))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
