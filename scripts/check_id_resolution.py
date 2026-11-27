#!/usr/bin/env python3
"""check_id_resolution.py — the FULL-TREE cited-ID-resolution rail (D-2978/D-2986, BUG-761).

WHY THIS FILE EXISTS (D-405). The ID-slop audit that surfaced "26 D-numbers cited-but-nowhere" was measured with a
regex that required the dash spelling (`\\bD-\\d+\\b`), while config/decisions.yaml carries 691 records whose `id:`
is written WITHOUT the dash (659 numeric `D2000` + 32 letter-suffixed `D271a`). The dash-requiring regex reads only
1,045 of 1,736 records, so the audit reported 26 dangling D-ids of which only 5 were real — a MEASUREMENT defect,
not a governance defect.

The two rails that already exist cover two surfaces only: `scripts/check_decision_membership.py` joins
DECISION-LOG.md's ENTRY forms to the register (0 faults) and the register's OWN internal citations (BUG-1108). No
rail joins every D-/BUG-/T- token cited in the OTHER claim surfaces (MASTER-TASK-REGISTER.md,
aggregated_remaining_tasks.md, CONTEXT_INDEX.md, AGENT_RULES.md, the atlas, DESIGN_PRINCIPLES.md,
COMMITTED_PLAN.yaml) against the canonical registers. A citation whose subject is absent is an assertion (D-405),
and a working file may not rest on one. That is the gap this rail closes.

DIRECTION OF AUTHORITY. `config/id_resolution.yaml` owns WHICH surfaces are claim surfaces, WHICH token grammars
match, WHICH tokens are pinned known-non-records (`allow_ids`), and whether a dangling citation is a REPORT or a
REFUSAL (`report_only`). Code owns neither. Register PATHS are NOT re-declared here: they are imported from their
one homes — `DECISIONS_YAML` (config/decisions.yaml), `BUGLOG`+`HEADER_RE` (bug_status.py over buglog.md), and
`REGISTER` (task_register.py over task_register.yaml) — so a path cannot drift between this rail and the rails that
already read them (D-2646/C12).

REPORT-ONLY FIRST (D-2949/D-2951). A regex cannot separate a decision citation from an iron-rule reference
(R-D410), a config value (the "D150 cap"), or a list label (D1/D2/D3). So the rail REPORTS every dangling token
WITH its citing file and line, for owner/classifier resolution, and flips to FATAL only after the owner rules each
class. The BUG- side is genuine debt to REPOINT (35 pre-consolidation dead numbers), never a class to ratify.

usage: python3 scripts/check_id_resolution.py [--selftest]
exit:  0 no dangling citation (or report_only over known debt) | 1 a config fault or (report_only: false) a dangling
       citation not in allow_ids | 2 a known-answer control did not fire
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# one spelling rule, one home (D-2646/C21)
from lib.decisions.vocabulary import normalized_id  # noqa: E402
# one register path, one home (C12/D-2646)
from lib.decisions.constants import DECISIONS_YAML  # noqa: E402
# one bug-heading grammar and one buglog path, one home (BUG-428); the pre-tiered archive is the declared
# "full history" home for pre-consolidation bug numbers (D-2978/D-2986, measured 2026-11-26)
from bug_status import (  # noqa: E402
    HEADER_RE as BUG_HEADER_RE,
    BUGLOG,
    ARCHIVE_BUGLOG,
    ARCHIVE_BUG_HEADER_RE,
)
# one task register path, one home (T-321)
from task_register import REGISTER  # noqa: E402

CONFIG_YAML = ROOT / "config" / "id_resolution.yaml"
NAME = "id-resolution"

#: A bug record in buglog.md is EITHER a `##`/`###` heading (the status slot, BUG-572) OR a compact bullet entry
#: `- **BUG-NNN** — ...` for older CLOSED bugs recorded without their own heading. BUG-225 is the measured example:
#: it is a real bug (FIXED by D2589) written as a bullet on buglog.md line 164, so the heading-only grammar in
#: bug_status.HEADER_RE cannot see it. Existence for the citation join is the union; STATUS (open/closed) is
#: heading-only and stays bug_status.py's domain. A bullet entry names a record a citation may resolve to.
BUG_BULLET_RE = re.compile(r"^\s*[-*]\s+\*\*(BUG-\d+)\*\*")

#: The families this rail joins, and the register-set key each one resolves against.
FAMILIES: tuple[str, ...] = ("decision", "bug", "task")


def _normalize(token: str) -> str:
    """Normalise a D-/BUG-/T- token to its CANONICAL register spelling.

    D: collapse the dash spelling and upper-case — `D-2978` and `D2978` are ONE token (C21), because the register
    carries BOTH spellings (659 numeric records are written `id: D2000` without the dash, plus 32 letter-suffixed
    `D271a`..`D275c`/`D2177a`/`D2190a` written LOWERCASE and uppercased here).
    BUG/T: ensure the dash AND strip leading zeros — bug/task ids are INTEGERS, so `BUG-083`, `BUG-083` and `BUG-83`
    are ONE token. The buglog pads bug numbers under 100 to three digits (`## BUG-005`, `## BUG-099`) while the
    surfaces cite both spellings (`BUG-083` in MASTER-TASK-REGISTER.md, `BUG-83` nowhere) — a join that compares
    raw strings would report the same dead number twice and miss that it is one id. T ids carry an optional trailing
    letter (`T-007b`) which is preserved.
    """
    t = str(token).strip().upper()
    if t.startswith("D"):
        return normalized_id({"id": t})
    if t.startswith("BUG"):
        rest = t[3:]
        if rest.startswith("-"):
            rest = rest[1:]
        return "BUG-" + (rest.lstrip("0") or "0")
    if t.startswith("T"):
        rest = t[1:]
        if rest.startswith("-"):
            rest = rest[1:]
        m = re.match(r"^(\d+)([A-Z]*)$", rest)
        if m:
            return "T-" + (m.group(1).lstrip("0") or "0") + m.group(2)
        return "T-" + rest
    return t


def build_registers() -> dict[str, set[str]]:
    """Build the canonical register sets from their ONE homes; fail-closed on an absent register (C16)."""
    registers: dict[str, set[str]] = {}

    data = yaml.safe_load(DECISIONS_YAML.read_text(encoding="utf-8")) or {}
    records = data.get("decisions") or []
    registers["decision"] = {
        normalized_id(r) for r in records if isinstance(r, dict) and r.get("id")
    }

    bug_text = BUGLOG.read_text(encoding="utf-8")
    registers["bug"] = {
        _normalize(m.group(1))
        for line in bug_text.splitlines()
        if (m := BUG_HEADER_RE.match(line) or BUG_BULLET_RE.match(line))
    }

    # The pre-tiered archive is the LIVE log's declared "full history" home (its own header). A bug
    # consolidated out of the tiered log on 2026-09-03 is a HISTORICAL record there, not an absence, so a
    # surface that cites its pre-consolidation number must resolve. The archive's headings carry a severity
    # emoji before BUG- and leading zeros on sub-100 ids, neither of which the live grammar handles, hence
    # its own ARCHIVE_BUG_HEADER_RE (D-2978/D-2986, measured 2026-11-26: all 35 pre-consolidation citations
    # resolve against it; 208 archive heading ids captured).
    if ARCHIVE_BUGLOG.exists():
        archive_text = ARCHIVE_BUGLOG.read_text(encoding="utf-8")
        registers["bug"] |= {
            _normalize(m.group(1))
            for line in archive_text.splitlines()
            if (m := ARCHIVE_BUG_HEADER_RE.match(line))
        }

    task_doc = yaml.safe_load(REGISTER.read_text(encoding="utf-8")) or {}
    registers["task"] = {
        _normalize(str(t.get("id"))) for t in (task_doc.get("tasks") or [])
        if isinstance(t, dict) and t.get("id")
    }

    return registers


def config_problems(cfg: dict) -> list[str]:
    """Every reason the rail's RULES cannot be read — NAMED, never defaulted (D-2644/BUG-487)."""
    problems: list[str] = []
    surfaces = cfg.get("surfaces")
    if not isinstance(surfaces, list) or not [s for s in surfaces if str(s).strip()]:
        problems.append("surfaces: absent or empty — a full-tree scan with no subject set reads nothing (D-405)")
    patterns = cfg.get("patterns")
    if not isinstance(patterns, dict):
        problems.append("patterns: absent or not a mapping — a citation join with no grammar reads nothing")
    else:
        for family in FAMILIES:
            if not str(patterns.get(family) or "").strip():
                problems.append(f"patterns.{family}: absent — every family the join resolves must declare its grammar")
    if not isinstance(cfg.get("allow_ids"), list):
        problems.append("allow_ids: absent or not a list — the pinned known-non-records must be declared BY IDENTITY, "
                        "so an empty list must be written, never omitted (D-2682)")
    if not isinstance(cfg.get("report_only"), bool):
        problems.append("report_only: absent or not a bool — whether a dangling citation is a REPORT or a REFUSAL is "
                        "a rule, and an undeclared rule is a default (D-2644)")
    return problems


GOV_HISTORY_SENTINEL = "GOV-HISTORY:START"


def live_claim_text(text: str) -> str:
    """Return only the LIVE-CLAIM region of a face, for the citation join.

    A DERIVED face carries a `<!-- GOV-HISTORY:START ... -->` sentinel that declares everything below it
    "DATED HISTORY (append-only)" that "makes NO LIVE CLAIM" (D-2981/D-2986, the gov_sync sentinel). A citation
    there is a historical remnant of a record that may already be amended in the register — measured 2026-11-26:
    D-3442 DROPPED T-297/T-298 from config/decisions.yaml while DECISION-LOG.md's append-only history still shows
    the pre-amend text — so it is not a claim this rail enforces. A file without the sentinel is scanned whole.
    Slicing to the region ABOVE the sentinel preserves the original line numbers, because the region starts at
    line 1 of the slice just as it does in the file (D-405: a dangling token must carry its citing line).
    """
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if GOV_HISTORY_SENTINEL in line:
            return "".join(lines[:i])
    return text


def dangling_tokens(text: str, patterns: dict[str, str], registers: dict[str, set[str]],
                    allow: set[str]) -> list[tuple[int, str, str]]:
    """Return `(line_no, canonical_token, family)` for every token in `text` that resolves nowhere.

    A token is dangling when it is not in its family's canonical register AND not pinned in `allow`. The negative
    lookbehind in the D- grammar (`(?<!R-)`) keeps an iron-rule reference (R-D410) from being read as a citation,
    and the `{3,4}` width keeps a list label (D1/D2/D3) from firing (BUG-540: a rail nobody can satisfy is not a
    rail).
    """
    out: list[tuple[int, str, str]] = []
    for family in FAMILIES:
        pattern = patterns.get(family)
        if not pattern:
            continue
        register = registers.get(family, set())
        compiled = re.compile(str(pattern))
        for m in compiled.finditer(text):
            token = m.group(0)
            canonical = _normalize(token)
            if canonical in register or canonical in allow:
                continue
            line_no = text.count("\n", 0, m.start()) + 1
            out.append((line_no, canonical, family))
    return out


def control_slug(name: str) -> str:
    """The control's name as a marker a mutation can be SEEN to red through (D-2676 iv)."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def controls() -> list[tuple[str, bool]]:
    """Known-answer controls (BUG-492): a join nobody has seen fire is a comment. Synthetic, never the live tree."""
    registers: dict[str, set[str]] = {
        "decision": {"D9001", "D9002", "D9003"},
        "bug": {"BUG-9001"},
        "task": {"T-9001"},
    }
    allow: set[str] = {"D637"}  # a pinned legacy orphan
    patterns: dict[str, str] = {
        "decision": r"\b(?<!R-)D-?\d{3,4}[A-Za-z]?\b",
        "bug": r"\bBUG-?\d+\b",
        "task": r"\bT-\d+[A-Z]?\b",
    }
    return [
        ("a surface citing only canonical ids is quiet",
         not dangling_tokens("D-9001 and BUG-9001 and T-9001", patterns, registers, allow)),
        ("a surface citing a phantom decision id fires",
         bool(dangling_tokens("D-9005 does not exist", patterns, registers, allow))),
        ("a surface citing a phantom bug id fires",
         bool(dangling_tokens("BUG-9999 does not exist", patterns, registers, allow))),
        ("a surface citing a phantom task id fires",
         bool(dangling_tokens("T-9999 does not exist", patterns, registers, allow))),
        ("a pinned allow id is quiet, not a false positive",
         not dangling_tokens("D637 is a pinned legacy orphan", patterns, registers, allow)),
        ("an iron-rule reference R-D410 is NOT read as a citation (the negative lookbehind)",
         not dangling_tokens("NEVER delete (R-D410)", patterns, registers, allow)),
        ("a hyphenless D-9001 is ONE token with the dash spelling and resolves (C21)",
         not dangling_tokens("D9001 is hyphenless", patterns, registers, allow)),
        ("a list label D1 is NOT matched by the 3+ digit grammar (BUG-540)",
         not dangling_tokens("D1 — a list label", patterns, registers, allow)),
        ("a BUG-083 citation with a leading zero is ONE token with BUG-83 (the buglog pads under 100)",
         not dangling_tokens("BUG-083", patterns, {"decision": set(), "bug": {"BUG-83"}, "task": set()},
                             set())),
        ("a T-015 citation strips the leading zero (the T- grammar requires the dash, task ids are integers)",
         not dangling_tokens("T-015", patterns, {"decision": set(), "bug": set(), "task": {"T-15"}}, set())),
        ("a lowercase-suffixed record D-274f resolves (the register's 32 lettered ids are LOWERCASE raw, D271a..D275c)",
         not dangling_tokens("D-274f", patterns,
                             {"decision": {"D274F"}, "bug": set(), "task": set()}, set())),
        ("a phantom lowercase-suffixed id D-274z fires (the grammar must not skip lowercase suffixes)",
         bool(dangling_tokens("D-274z", patterns,
                              {"decision": {"D274F"}, "bug": set(), "task": set()}, set()))),
        ("a possessive D-327s is read as D327S and pinned (a possessive 's' is prose, pin BY IDENTITY, D-405)",
         not dangling_tokens("D-327s stands for D-327", patterns,
                             {"decision": {"D327"}, "bug": set(), "task": set()}, {"D327S"})),
        ("a subsection D-339b is read as D339B and pinned (a subsection letter is prose, pin BY IDENTITY, D-405)",
         not dangling_tokens("see D-339b", patterns,
                             {"decision": {"D339"}, "bug": set(), "task": set()}, {"D339B"})),
        ("a tier label T0 is NOT read as a task citation (the T- grammar requires the dash)",
         not dangling_tokens("T0 is a tier, T2 is another", patterns, registers, set())),
        ("a frozen-snapshot name FROZEN-S5-T11 is NOT read as a task citation (no dash)",
         not dangling_tokens("FROZEN-S5-T11-20260922", patterns, registers, set())),
        ("a bullet entry '- **BUG-225**' is a bug record the join reads (heading-vs-bullet, BUG-225)",
         bool(BUG_BULLET_RE.match("- **BUG-225** — FIXED D2589"))),
        ("a pre-consolidation heading '## 🟢 BUG-109 —' is a bug record the ARCHIVE join reads (emoji severity prefix)",
         bool(ARCHIVE_BUG_HEADER_RE.match("## 🟢 BUG-109 — 2026-08-14 — depth_max_tokens"))),
        ("a sub-100 archive heading '### BUG-001:' normalises to BUG-1 (leading zero, D-2978)",
         _normalize(ARCHIVE_BUG_HEADER_RE.match("### BUG-001: Empty Pass Loop").group(1)) == "BUG-1"),
        ("a dangling token carries its citing LINE number (D-405 actionability)",
         dangling_tokens("line one\nD-9005 phantom\n", patterns, registers, allow)
         == [(2, "D9005", "decision")]),
        ("the GOV-HISTORY sentinel cuts a face to its live-claim region (D-2981/D-3442)",
         live_claim_text("live line\n<!-- GOV-HISTORY:START dated history -->\nhistory line\n")
         == "live line\n"),
        ("a phantom id BELOW the GOV-HISTORY sentinel is dated history, not a live claim (D-2981/D-3442)",
         not dangling_tokens(live_claim_text("D-9001 ok\n<!-- GOV-HISTORY:START ... -->\nT-9999 phantom\n"),
                             patterns, registers, allow)),
        ("a phantom id ABOVE the sentinel still fires (scoping must not hide a live claim)",
         bool(dangling_tokens(live_claim_text("T-9999 phantom above\n<!-- GOV-HISTORY:START ... -->\n"),
                              patterns, registers, allow))),
    ]


def selftest() -> int:
    """Run the rail's known-answer controls; return 1 if any control did NOT fire."""
    rows = controls()
    for name, ok in rows:
        print(("  ok  " if ok else "  !!  ") + name)
    failed = [n for n, ok in rows if not ok]
    if failed:
        for name in failed:
            print("  FAIL selftest/" + control_slug(name))
        print("FAIL selftest:" + str(len(failed)) + " of " + str(len(rows)) + " known-answer control(s) did not "
              "fire — a citation join nobody has seen refuse is a comment (BUG-492)")
        return 1
    print("ok " + NAME + ": " + str(len(rows)) + "/" + str(len(rows)) + " known-answer control(s) fire")
    return 0


def load_config() -> tuple[dict, list[str]]:
    """Read the ONE home of the rules; return (cfg, named faults). An absent file is a fault, not a crash."""
    if not CONFIG_YAML.exists():
        return {}, [CONFIG_YAML.relative_to(ROOT).as_posix() + ": ABSENT — the citation-resolution rules have no "
                    "home on disk (D-405)"]
    try:
        cfg = yaml.safe_load(CONFIG_YAML.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        return {}, [CONFIG_YAML.relative_to(ROOT).as_posix() + ": does not parse as YAML (" + str(exc) + ")"]
    return cfg, config_problems(cfg)


def main(argv: list[str]) -> int:
    """Live check: every D-/BUG-/T- token cited in a declared surface must resolve in its canonical register."""
    if "--selftest" in argv:
        return selftest()

    cfg, problems = load_config()
    if problems:
        print("FAIL " + NAME + ": " + "; ".join(problems))
        return 1

    try:
        registers = build_registers()
    except (OSError, yaml.YAMLError) as exc:
        print("FAIL " + NAME + ": a canonical register could not be read (" + str(exc) + ") — a join with no "
              "subject reads nothing (C16)")
        return 1

    allow = {_normalize(a) for a in (cfg.get("allow_ids") or [])}
    patterns = {family: str(cfg.get("patterns", {}).get(family) or "") for family in FAMILIES}
    report_only = bool(cfg.get("report_only", True))

    dangling_by_surface: dict[str, list[tuple[int, str, str]]] = {}
    missing: list[str] = []
    for surface in (cfg.get("surfaces") or []):
        path = ROOT / str(surface)
        if not path.exists():
            missing.append(str(surface))
            continue
        text = live_claim_text(path.read_text(encoding="utf-8"))
        found = dangling_tokens(text, patterns, registers, allow)
        if found:
            dangling_by_surface[str(surface)] = found

    if missing:
        print("FAIL " + NAME + ": " + str(len(missing)) + " declared claim surface(s) are absent from the tree "
              "(D-405 — a surface a reader is told to scan that is not on disk is a config defect):")
        for m in missing:
            print("  - " + m)
        return 1

    total = sum(len(v) for v in dangling_by_surface.values())
    # A ZERO-dangling census is green regardless of report_only: "FAIL: 0 dangling" is a lie (BUG-761/D-405).
    label = "ok" if total == 0 else ("REPORT" if report_only else "FAIL")
    mode = ("REPORT-ONLY: config/id_resolution.yaml#report_only is true — the owner has not yet ruled these classes"
            if report_only else
            "FATAL: config/id_resolution.yaml#report_only is false")
    print(label + " " + NAME + ": " + str(total) + " dangling citation(s) across " + str(len(dangling_by_surface))
          + " surface(s) (" + mode + ")")
    for surface in sorted(dangling_by_surface):
        for line_no, token, family in dangling_by_surface[surface]:
            print("  - " + surface + ":" + str(line_no) + " cites " + token + " (" + family + ") — no canonical "
                  "record and not in allow_ids; owner decides MINT / DROP / REPOINT (D-3034)")
    if not dangling_by_surface:
        print("ok " + NAME + ": every D-/BUG-/T- token in " + str(len(cfg.get("surfaces") or [])) + " surface(s) "
              "resolves in its canonical register (" + str(len(registers["decision"])) + " D records, "
              + str(len(registers["bug"])) + " bug headings, " + str(len(registers["task"])) + " task ids)")
    return 0 if (report_only or total == 0) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
