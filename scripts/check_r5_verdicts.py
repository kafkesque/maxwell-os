#!/usr/bin/env python3
"""scripts/check_r5_verdicts.py - THE R5 COMMIT RAIL (BUG-1106, option a).

WHY (what was RATIFIED vs what actually FIRED). config/r5_review_gate.yaml declares the DEEP reviewer
(gpt-oss-20b-MXFP4-Q8, PROMOTED_20261027 by D-3168) and maps `scripts/*`, `pipeline/*`, `tools/*` to the deep
tier. R5 is an IRON RULE ("Generator != Verifier - different model family for each"). Yet the ONLY live
per-file invocation was config/engine.yaml's `draft-then-verify` done_check `--no-llm` (deterministic layers
ONLY, and its own note says the LLM verdict is "never the decider"), and
config/rail_registry.yaml#commit_boundary.must_contain named only the four deterministic rails. A generated
deep-tier file could therefore land with NO verifier: the iron rule had zero mechanical teeth (BUG-1106).

WHAT THIS IS. A COMMIT-BOUNDARY rail (deterministic, ZERO LLM calls in the commit path): for every STAGED
file whose declared tier is DEEP it computes the file's sha256 (first 16 hex chars - the identity a verdict and
a receipt share, D-2962) over the STAGED blob, and refuses the commit unless governance/r5_reviews.jsonl
already holds an APPROVE verdict from the DECLARED deep reviewer for that exact file+digest. The LLM call stays
a PRE-STEP the agent runs (`python3 scripts/r5_review_gate.py --file <file>`); this rail only VERIFIES the
verdict exists, so a commit never blocks on a model being served - it blocks on the verdict's ABSENCE, which is
the agreement. The tier rule and the config are imported from scripts/r5_review_gate.py (ONE home), never
restated (D-2646/C12).

OVERSIZED FILES. A deep-tier file whose size exceeds the declared tier cap (max_source_chars) can never carry a
whole-file APPROVE (the gate refuses to send it, BUG-746), so it is REFUSED with a message naming the declared
remedy (T-221: split it into R5-reviewable modules), never silently passed.

A VERDICT IS ONE DRAW, AND THIS RAIL NOW KNOWS IT (D-3352; BUG-1199, BUG-1264, BUG-1311). It used to collect APPROVEs
into a SET, which answered "did this file ever pass" and could not answer "how many times was it asked" - and the
difference is the whole of BUG-1199. Because the journal is append-only and nothing counted draws, ONE APPROVE
certified those bytes for ever, however many REJECTs preceded it, and an abstention (INSUFFICIENT/UNPARSED) left no
trace in the decision at all: the rule in force was "any APPROVE ever" = best-of-k, while `bench.false_approve_ceiling`
is a PER-DRAW rate. That is the silent loosening this rail now refuses. It reads `#draw_policy` from the same config
and applies three readings the declaration always implied:
  contested    - a TERMINAL verdict (REJECT) and an APPROVE on IDENTICAL bytes, with no declared acknowledgement. This
                 is the shopping BUG-1199 forbids; MEASURED once in 576 draws (5 REJECTs then 1 APPROVE).
  under_budget - an APPROVE drawn under a SMALLER budget than its tier declares. Truncation is what produced every
                 UNPARSED row, and until D-3352 the budget was on no artifact, so the fast tier (2000) and the deep
                 tier (2600) shared one reviewer name and one indistinguishable row (BUG-1311). A sub-budget APPROVE
                 refuses ONLY when no at/above-budget APPROVE exists for the same bytes: a later full-budget verdict
                 is the one that certifies, and an earlier truncated one must not poison it (else one careless early
                 draw deadlocks a file forever).
  abstention   - NOT a verdict class here at all: it is the ground of the reading. An abstention is not a judgement,
                 so re-drawing one cannot shop for approval, and the run PRINTS how many it saw (`abstentions=`) on the
                 success line. It never refuses, because refusing it would deadlock every file the reviewer dislikes
                 (that deadlock is BUG-1264, and its remedy is a DIFF-SCOPED review, not a narrower rail).
A row with NO budget recorded is PRE-D-3352 debt: admitted and printed as a SHRINK-ONLY count, because a rail cannot
go red on history it inherits and a cutover date would be one more thing to enforce.

THE CENSUS (T-320, BUG-1185). `--staged` judges only what it is GIVEN: an uncommittable writer stays green for as
long as nobody stages it. `--census` closes that gap with ZERO model calls - it reads EVERY declared writer (the
`writer_of_record` set in config/artifact_ownership.yaml plus the script named by every route in
config/decisions_policy.yaml), keeps the DEEP-tier ones, and compares each file's TRACKED blob size (at HEAD) to the
SAME declared cap. The already-open over-cap writers are declared as SHRINK-ONLY debt in
config/r5_review_gate.yaml#writer_census, so the rail is GREEN on history nobody changed and RED the moment a NEW
writer crosses the cap - the exact shape BUG-1185 took for five days (`scripts/recompute_decision_summary.py` read
125,592 B at HEAD against the 100,000 cap while 133 commits landed around it). The remedy it names is the ONE the
dissolution test proved (T-221: split, never a cap raise). It belongs in `just health`, not the commit boundary,
because it costs a `git cat-file` per writer.

EXIT: 0 every reviewable deep-tier staged file carries an APPROVE from the deep reviewer (--staged), or no
undeclared writer exceeds the cap (--census) | 1 at least one lacks the APPROVE, is oversized, is an UNDECLARED
over-cap writer, or the config/git state is unreadable (fail closed, C16).
--selftest: known-answer controls, no git, no LLM, no network (BUG-492).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from fnmatch import fnmatch
from pathlib import Path

import yaml

# ONE home for the tier rule and the config (D-2646/C12): never re-implement the tier decision here.
from r5_review_gate import (  # noqa: E402
    DIFF_SCOPE_KEY,
    load_config,
    staged_diff_digest,
    tier_for,
)

REPO = Path(__file__).resolve().parents[1]

#: THE REFUSAL'S OWN VOCABULARY, in the rail that prints it (C12, BUG-1322). A refusal's marker is a FACT ABOUT
#: THIS RAIL, so it has ONE home: the message below is COMPOSED from this constant, and any other artifact that
#: needs to recognise this refusal READS it from here rather than copying the sentence. MEASURED 2026-11-07: the
#: boundary rehearsal carried a COPY of this sentence in config/boundary_rehearsal.yaml#temp.bootstrap.refusal,
#: D-3352 rewrote the sentence, the copy went stale, and the rehearsal then reported "refused but not for the
#: declared reason" about a refusal that WAS this rail's - a gate blaming its subject for its own stale copy.
REFUSAL_MARKER = "carry no usable deep-reviewer APPROVE"


def digest16(data: bytes) -> str:
    """First 16 hex chars of the sha256 - the identity a verdict and a receipt share (D-2962).

    Must equal scripts/r5_review_gate.py#digest for the same bytes: that function hashes a Path's bytes, this
    hashes bytes directly, and for identical bytes the two produce the identical 16-char prefix.
    """
    return hashlib.sha256(data).hexdigest()[:16]


def journal_draws(journal: Path, deep_reviewer: str) -> dict[tuple[str, str], list[dict]]:
    """{(file, sha256_16): [draw, ...]} - every DRAW the DECLARED deep reviewer recorded, in journal order.

    A drain of the same journal the old `approve_keys` read, un-collapsed: the set it built answered "did this file
    ever pass", and D-3352's whole question is how many times it was asked. A malformed line is not a draw and must
    not stop the scan (C16). A verdict from any OTHER reviewer (gemma fast-tier, or the retired Qwen3.8 advisory
    auditor) is deliberately not a deep draw.
    """
    out: dict[tuple[str, str], list[dict]] = {}
    if not journal.exists():
        return out
    for line in journal.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            entry: dict = json.loads(line)
        except Exception:  # noqa: BLE001 - a malformed line is not a draw, and must not stop the scan
            continue
        if str(entry.get("reviewer")) != deep_reviewer:
            continue
        out.setdefault((str(entry.get("file")), str(entry.get("sha256_16"))), []).append(entry)
    return out


def draw_policy(cfg: dict) -> dict:
    """The declared draw policy, read from config and NEVER defaulted (C12/D-2957). Fails closed with a name.

    A rail that guesses a retry rule is a rail a missing key can argue with, and an absent declaration is not "the
    permissive one". `abstention` is validated as well as `terminal` and `budget_field`: the pair is what makes the
    distinction between a judgement and a silence, so a policy holding only one half cannot answer the question.
    """
    block = cfg.get("draw_policy")
    if not isinstance(block, dict):
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml declares no #draw_policy block, so this rail cannot "
            "tell an abstention from a judgement and would certify best-of-k as if it were one draw "
            "(D-3352). Declare abstention, terminal, budget_field and acknowledgements."
        )
    for key in ("abstention", "terminal", "budget_field"):
        if not block.get(key):
            raise SystemExit(
                "FAIL-CLOSED: config/r5_review_gate.yaml#draw_policy." + key + " is not declared "
                "(D-2957: absent is not empty, and it is not permissive either)"
            )
    return block


def ack_keys(policy: dict) -> set[tuple[str, str]]:
    """{(file, sha256_16)} the draw policy DECLARES as contested-yet-acknowledged.

    An acknowledgement is a declared act, so it must name the file, the exact digest AND the reason: a reader has to
    be able to tell an examined collision from a waved-through one (D-3273). An entry missing any of the three is
    REFUSED rather than skipped - an acknowledgement that resolves to nothing answers "who examined this" with
    silence (D-405).
    """
    out: set[tuple[str, str]] = set()
    for item in policy.get("acknowledgements") or []:
        if (
            not isinstance(item, dict)
            or not item.get("reason")
            or not item.get("file")
            or not item.get("sha256_16")
        ):
            raise SystemExit(
                "FAIL-CLOSED: an entry in config/r5_review_gate.yaml#draw_policy.acknowledgements names "
                "no file, digest or reason (D-405/D-3273) - an acknowledgement without a reason is a "
                "silent pass with a comment attached"
            )
        out.add((str(item["file"]), str(item["sha256_16"])))
    return out


def stale_acks(policy: dict) -> list[str]:
    """Acknowledgements whose named file no longer hashes to the named digest - the ones that can never fire.

    An acknowledgement is a claim about BYTES: certify() matches on (file, digest), so an entry whose digest has
    been superseded by an edit is inert - it authorises nothing and, worse, answers "was this collision examined?"
    with a record about a file that no longer exists (D-405: the reason outlived the item). Refusing it BY NAME
    turns the silent orphan into the finding, exactly as ack_keys() refuses one with no reason (D-3034/D-3273).
    A file that is gone reads ABSENT rather than being skipped, because an acknowledgement may not outlive its file.
    """
    stale: list[str] = []
    for item in policy.get("acknowledgements") or []:
        if not isinstance(item, dict) or not item.get("file") or not item.get("sha256_16"):
            continue  # ack_keys() already refused this shape; refuse once, not twice
        rel: str = str(item["file"])
        want: str = str(item["sha256_16"])
        try:
            got: str = digest16((REPO / rel).read_bytes())
        except OSError:
            got = "ABSENT"
        if got != want:
            stale.append(rel)
    return stale


def _budget_reading(draws: list[dict], policy: dict, budget: int, *, contested: bool) -> str:
    """'ok' | 'no_approve' | 'contested' | 'under_budget' - everything about the DRAWS, nothing about size.

    This was inline in certify() until D-3512. It moved so a DIFF draw is read by the SAME clauses as a FILE draw
    rather than by a copy - the whole point of the diff route is that a verdict about the change is not a weaker
    verdict in POLICY, only in what it can see. One function, two callers (C12/D-2646).
    """
    approves: list[dict] = [d for d in draws if str(d.get("verdict")) == "APPROVE"]
    if not approves:
        return "no_approve"
    if contested:
        return "contested"
    field: str = str(policy.get("budget_field"))
    # BUG-1311 (fixed): an APPROVE drawn at or above the declared budget certifies, and it does so even when an
    # EARLIER sub-budget APPROVE exists on the same bytes. A truncated verdict is a verdict that may not have seen
    # the whole source, so it must never itself certify; but it also must not POISON a later at-budget verdict, or
    # one careless early draw would deadlock a file forever (the exact failure this rail's first live refusal made).
    sub_budget: bool = False
    for draw in approves:
        raw = draw.get(field)
        if raw is None:
            continue  # PRE-D-3352 debt: admitted, and counted apart as shrink-only (D-2957: absent is not zero)
        try:
            drawn: int = int(raw)
        except (TypeError, ValueError):
            sub_budget = True
            continue
        if drawn < budget:
            sub_budget = True
            continue
        return "ok"  # an at/above-budget APPROVE exists: the file is certified.
    return "under_budget" if sub_budget else "ok"


def certify(
    rel: str,
    digest: str,
    size: int,
    cap: int,
    draws: list[dict],
    policy: dict,
    acked: set[tuple[str, str]],
    budget: int,
    scope: dict | None = None,
) -> str:
    """'ok' | 'oversized' | 'diff_forbidden' | 'diff_oversized' | 'no_approve' | 'contested' | 'under_budget'.

    The ONE decision, pure (D-3036). Both modes share it and so do the controls, so a control can hold it to account
    without git and without a model. The ORDER is the argument: size (mechanical) before draws (whether a verdict
    exists) before contested (whether the verdicts disagree about the artefact) before budget (whether the verdict
    could even fit). A contested digest is reported as contested even when its budget is also wrong, because the
    collision is the finding a human must read.

    D-3512: `scope` is built ONLY for a file the config declares diff-reviewable, and only by the reader
    (`check_staged`), never inferred. `scope=None` reproduces the pre-D-3512 behaviour exactly, which is what every
    existing control and every existing row depends on.

    D-3514/BUG-1498 — WHY THE BRANCH IS `size > cap OR the scope object is present` AND NOT `size > cap` ALONE.
    The diff route used to exist only while a file was OVER the cap, so bringing a module UNDER the cap disabled the
    one route that could review it (measured: `stage6_commit.py` 100,687 -> 97,585 drew INSUFFICIENT 3/3 whole-file
    and could not be certified at all). The condition now reads "the reviewer must be able to judge SOMETHING", which
    the reader decides by handing in a scope object; size is merely the oldest reason a scope object can exist.
    A declared file whose staged diff is EMPTY hands in `present=False`, so it falls through to the whole-file
    branch and refuses there — fail-closed, because no diff means no verdict.
    """
    terminal: set[str] = {str(v) for v in policy.get("terminal") or []}
    d: dict = scope or {}
    if size > cap or bool(d.get("present")):
        if not d.get("present"):
            return "oversized"           # no diff was derivable, so nothing new is claimed
        if d.get("forbidden"):
            return "diff_forbidden"      # D-3512 clause A: the route may never review its own loosening
        if int(d["size"]) > int(d["diff_cap"]):
            return "diff_oversized"      # the DIFF's own cap, not the file's
        diff_draws: list[dict] = [
            x for x in draws
            if str(x.get("scope") or "file") == "diff"                      # D-2957: absent is `file`, never `diff`
            and str(x.get("diff_sha256_16") or x.get("sha256_16") or "") == str(d["digest"])
        ]
        if not diff_draws:
            return "oversized"           # nothing was drawn ABOUT this change
        contested: bool = bool(terminal & {str(x.get("verdict")) for x in diff_draws}) \
            and (rel, str(d["digest"])) not in acked
        return _budget_reading(diff_draws, policy, budget, contested=contested)
    contested_file: bool = bool(terminal & {str(d.get("verdict")) for d in draws}) \
        and (rel, digest) not in acked
    #: D-3514 HARDENING, and it is not cosmetic: now that a DECLARED under-cap file can also carry diff draws, the
    #: whole-file branch must exclude them or a verdict about the CHANGE would certify the FILE. The diff branch has
    #: always filtered to `scope == "diff"`; this makes the two branches symmetric, and D-2957 keeps an absent scope
    #: meaning `file` forever. A control (case 11) holds this: declared + empty diff + diff-only draws must NOT pass.
    file_draws: list[dict] = [x for x in draws if str(x.get("scope") or "file") != "diff"]
    return _budget_reading(file_draws, policy, budget, contested=contested_file)


def staged_paths() -> list[str]:
    """The STAGED added/copied/modified/renamed paths (never deletions), read from git's own answer."""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise SystemExit("FAIL-CLOSED: git diff --cached failed: " + (proc.stderr or "").strip())
    return [p for p in proc.stdout.splitlines() if p.strip()]


def staged_blob(rel: str) -> bytes:
    """The STAGED content of a path (the blob that would be committed), from the index, never the worktree."""
    proc = subprocess.run(["git", "cat-file", "blob", ":" + rel], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(
            "FAIL-CLOSED: git cat-file blob :"
            + rel
            + " failed: "
            + (proc.stderr or b"").decode(errors="replace").strip()
        )
    return proc.stdout


def tracked_size(rel: str) -> int | None:
    """The TRACKED blob size of a path at HEAD (git cat-file -s), or None when the path is not tracked.

    The census reads the COMMITTED size, never the worktree: the defect BUG-1185 measured is a writer already over
    the cap AT HEAD, so every future edit is blocked no matter how small - a fact about HEAD, not about the edit. A
    staged, not-yet-committed growth is `--staged`'s job; the two modes cover both ends.
    """
    proc = subprocess.run(["git", "cat-file", "-s", "HEAD:" + rel], capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    try:
        return int(proc.stdout.strip())
    except ValueError:
        return None


def _route_scripts(node: object, out: set[str]) -> None:
    """Collect the `.py` writer a route names, walking every `*route:` value in a parsed policy document tree."""
    if isinstance(node, dict):
        for key, val in node.items():
            if isinstance(val, str) and str(key).endswith("route"):
                m = re.search(r"[A-Za-z0-9_./-]+\.py", val)
                if m:
                    out.add(m.group(0))
            else:
                _route_scripts(val, out)
    elif isinstance(node, list):
        for val in node:
            _route_scripts(val, out)


def declared_writers() -> list[str]:
    """Every repo path a registry names as a writer: artifact_ownership#writer_of_record + decisions_policy routes.

    Read from the declarations, never restated (C12): a writer added to either registry is railed tomorrow with NO
    edit here. A value that is not a real file (e.g. `manual-blinded-coder-run`) is skipped, never guessed at.
    """
    import yaml  # noqa: PLC0415 - a repo requirement, imported where it is used

    paths: set[str] = set()
    ao = REPO / "config" / "artifact_ownership.yaml"
    if ao.is_file():
        doc: dict = yaml.safe_load(ao.read_text(encoding="utf-8")) or {}
        for spec in (doc.get("artifacts") or {}).values():
            rel = str((spec or {}).get("writer_of_record") or "").strip()
            if rel and (REPO / rel).is_file():
                paths.add(rel)
    dp = REPO / "config" / "decisions_policy.yaml"
    if dp.is_file():
        doc = yaml.safe_load(dp.read_text(encoding="utf-8")) or {}
        _route_scripts(doc, paths)
    return sorted(p for p in paths if (REPO / p).is_file())


def census_verdict(over: set[str], debt: set[str]) -> tuple[int, list[str], list[str]]:
    """Pure decision shared by the live census and its controls: (rc, grew, shrank) from over-cap set vs debt.

    Debt that GREW is fatal (a NEW uncommittable writer); debt that SHRANK is loud but NOT fatal (the pin may be
    tightened, and a rail never punishes a repair).
    """
    grew = sorted(over - debt)
    shrank = sorted(debt - over)
    return (1 if grew else 0), grew, shrank


#: T-425/BUG-1502: the fields a sized row states and the prompt-contract level they became mandatory at are DECLARED
#: in config/r5_review_gate.yaml#data_region, never restated here - the writer reads the same two cells, so a writer
#: that dropped a field and a rail that stopped asking for it cannot both be green (BUG-588/D-2692).
DATA_REGION_KEY: str = "data_region"


def size_contract(cfg: dict) -> tuple[list[str], int]:
    """(fields, min_version) - what a sized row must state, and from which prompt contract.

    Fails closed on an absent or empty declaration (C16/D-2957): a rail that defaults to "ask for nothing" would go
    green over exactly the journal BUG-1502 records, which is a check with no population.
    """
    block = cfg.get(DATA_REGION_KEY)
    if not isinstance(block, dict):
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#" + DATA_REGION_KEY + " is not declared, so this rail cannot"
            " say what a sized row must state (BUG-1502)"
        )
    fields = [str(field).strip() for field in (block.get("row_fields") or []) if str(field).strip()]
    if not fields:
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#" + DATA_REGION_KEY + ".row_fields names no field, so every"
            " draw would pass this check by stating nothing (BUG-1502)"
        )
    try:
        level = int(block.get("sized_from_version") or 0)
    except (TypeError, ValueError) as exc:
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#" + DATA_REGION_KEY + ".sized_from_version is not an integer"
        ) from exc
    if level < 1:
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#" + DATA_REGION_KEY + ".sized_from_version is below 1, so no"
            " draw would ever be asked (BUG-1502)"
        )
    return fields, level


def undeclared_sizes(draws: dict[tuple[str, str], list[dict]], fields: list[str],
                     min_version: int) -> tuple[list[str], int]:
    """T-425/BUG-1502: (faults, sized_row_count) over the draws that were made under the data-region contract.

    THE POPULATION IS A DECLARED SPLIT, and this is the only honest way to ask the question (D-3509). A row drawn
    before T-425 carries no `review_prompt_version` and no size: the fields did not exist when it was drawn, so
    asking it for one would demand provenance it could only get by being rewritten - the D-3516 defect at the
    journal layer. A row that DECLARES the contract is asked, and a missing field is RED: without this rule the
    writer could quietly drop the fields again and the rail would go on certifying (§BUG-492: a control nothing runs
    is a comment).

    Returns:
        The fault lines, and how many rows were actually asked (so a green run can state its own population).
    """
    faults: list[str] = []
    sized: int = 0
    for (rel, dig), rows in draws.items():
        for row in rows:
            version = row.get("review_prompt_version")
            if version is None:
                #: The declared PRE-FIX split. Not asked, and counted nowhere: a pooled average over the two halves
                #: would be a number about neither.
                continue
            try:
                level = int(version)
            except (TypeError, ValueError):
                faults.append(rel + " @" + dig + ": review_prompt_version is not an integer (" + str(version) + ")")
                continue
            if level < min_version:
                continue
            sized += 1
            missing = [field for field in fields if field not in row]
            if missing:
                faults.append(rel + " @" + dig + " (prompt v" + str(level) + "): states no " + ", ".join(missing))
    return faults, sized


def report_draw_sizes(cfg: dict) -> int:
    """Print the draw-size verdict (T-425/BUG-1502). Returns 0 or 1; reads the journal the verdicts live in."""
    fields, min_version = size_contract(cfg)
    draws = journal_draws(REPO / str(cfg["verdict_journal"]), str(cfg["tiers"]["deep"]["reviewer"]))
    faults, sized = undeclared_sizes(draws, fields, min_version)
    if faults:
        print(
            "FAIL draw sizes (T-425/BUG-1502): "
            + str(len(faults))
            + " row(s) drawn under the data-region contract do NOT state the size they judged, so the rail's cost"
            " cannot be priced from its own journal:"
        )
        for fault in faults[:10]:
            print("  - " + fault)
        return 1
    print(
        "  ok draw sizes: "
        + str(sized)
        + " row(s) declare the size they judged (prompt v"
        + str(min_version)
        + "+); rows drawn before the contract carry no such field and are the declared pre-fix split (D-3509)"
    )
    #: T-437/R-41: THE INSTRUMENT CLASS, printed rather than assumed. Two independent talks on 2026-11-15 describe the
    #: same defect - a number reported without saying whether a DETERMINISTIC reader or a MODEL produced it - and this
    #: rail is the one place both kinds meet. A system-1 instrument answers offline, costs zero model calls, and cannot
    #: drift; a system-2 instrument is the seat. Printed on every census so that a future reader cannot mistake a
    #: model-scored verdict for a mechanical fact.
    boundary = boundary_commands()
    print(
        "  ok instrument classes: "
        + str(len(boundary))
        + " system-1 instrument(s) in the commit boundary (deterministic, zero model calls, answers offline) + 1 "
        "system-2 instrument (" + str(cfg["tiers"]["deep"]["reviewer"]) + ", model-scored, cannot answer offline)"
    )
    return 0


def check_census() -> int:
    """T-320: every declared DEEP-tier writer's TRACKED size must be <= the cap, except declared shrink-only debt."""
    cfg = load_config()
    cap: int = int(cfg["tiers"]["deep"]["max_source_chars"])
    block: dict = cfg.get("writer_census") or {}
    debt: set[str] = {str(x) for x in (block.get("debt") or [])}
    remedy: str = str(
        block.get("remedy") or "split it into R5-reviewable modules (T-221); never raise the cap"
    )
    sizes: dict[str, int] = {}
    over: set[str] = set()
    for rel in declared_writers():
        if tier_for(rel, cfg) != "deep":
            continue
        n = tracked_size(rel)
        if n is None:
            continue
        sizes[rel] = n
        if n > cap:
            over.add(rel)
    rc, grew, shrank = census_verdict(over, debt)
    #: T-425/BUG-1502: an INDEPENDENT question with its own verdict - does every draw made under the data-region
    #: contract state the size it judged? It is reported even when the writer census passes, so a caller cannot read
    #: one green line as an answer to both.
    size_rc: int = report_draw_sizes(cfg)
    if rc != 0:
        print(
            "FAIL writer census (T-320): "
            + str(len(grew))
            + " declared writer(s) are OVER the "
            + str(cap)
            + "-byte cap and are NOT declared debt - a file that MUST be edited is not legal to commit:"
        )
        for rel in grew:
            print(
                "  - "
                + rel
                + "  "
                + str(sizes.get(rel, 0))
                + " bytes > "
                + str(cap)
                + "  -> "
                + remedy
            )
        return 1
    if shrank:
        print(
            "  NOTE writer census: the declared debt SHRANK (shrink-only pin may be tightened): "
            + ", ".join(shrank)
        )
    print(
        "ok writer census: "
        + str(len(over))
        + " over-cap declared writer(s), all declared debt"
        + ((" (" + ", ".join(sorted(over)) + ")") if over else "")
    )
    return size_rc


def is_material(rel: str, cfg: dict) -> bool:
    """True when rel is declared NOT SOURCE (D-3416): material a competent reviewer must refuse.

    Read from config/r5_review_gate.yaml#material_paths, which is extension-bounded on purpose. This answers the
    RAIL question only - "does this artifact owe a whole-file APPROVE?" - and never suppresses a verdict a human
    asks for with scripts/r5_review_gate.py --file, which still reports what it sees.
    """
    return any(fnmatch(rel, str(pattern)) for pattern in (cfg.get("material_paths") or []))


CERTIFICATION_KEY = "certification"
SEAT_INSTRUMENT = "r5_seat"
RAIL_REGISTRY = REPO / "config" / "rail_registry.yaml"


def certifier_for(rel: str, cfg: dict) -> str:
    """WHICH INSTRUMENT certifies rel: the seat own name, or the instrument a DECLARED KIND names (BUG-1503/T-430).

    THE POPULATION SPLIT THIS IMPLEMENTS, and it is a measurement, not a preference. MEASURED 2026-11-15: the R5 seat
    abstained SIX times on the 62,843 B policy artifact that declares its own law - 19,709/19,784 prompt tokens at the
    shipped question, 17,636 at a declaration-shaped question, 17,592 with a declaration-shaped LAW - and the sixth draw
    named the reason: diff_scope.task IS a question addressed to the reviewer, so the seat own law obliges it to report
    the file as an INSTRUCTION ATTEMPT. The seat cannot certify a declaration that carries its own questions, and an
    abstention is not a certification (D-3273). So the population is split by KIND and every member of the split is
    NAMED on the green line rather than skipped (D-3416/D-3518 clause 4).

    AN UNKNOWN KIND FALLS BACK TO THE SEAT (fail closed): the fallback is the STRICTER route, so a pattern this file
    cannot read can only cost a verdict, never buy an exemption.
    """
    block = cfg.get(CERTIFICATION_KEY) or {}
    kinds = block.get("kinds") if isinstance(block, dict) else None
    if not isinstance(kinds, dict):
        return SEAT_INSTRUMENT
    for kind, spec in kinds.items():
        if str(kind) == "code" or not isinstance(spec, dict):
            continue
        for pattern in [str(x) for x in (spec.get("paths") or [])]:
            if fnmatch(rel, pattern):
                return str(spec.get("instrument") or "").strip() or SEAT_INSTRUMENT
    return SEAT_INSTRUMENT


def certification_faults(cfg: dict, boundary: list) -> list[str]:
    """Every reason a DECLARED CERTIFIER may not stand: the exemption must be an INSTRUMENT the boundary runs.

    WHY THIS EXISTS AT ALL (D-3514/D-3518 clause 4). An exemption is the one change that can turn a coverage claim into
    a hole, and it does so silently: the rail would print a shorter green line and nothing would say what stopped being
    asked. So a declared instrument must (a) name at least one rail command, (b) name at least one path pattern for its
    kind (a kind that certifies nothing is a NAME, not an instrument - BUG-540), and (c) every rail it names must be a
    command the commit boundary ACTUALLY RUNS (config/rail_registry.yaml#commit_boundary.must_contain, read here rather
    than restated - C12). A declaration whose instrument is not in the boundary is REFUSED, not printed.
    """
    block = cfg.get(CERTIFICATION_KEY)
    if block is None:
        return []
    if not isinstance(block, dict):
        return ["config/r5_review_gate.yaml#" + CERTIFICATION_KEY + " is not a mapping - a split nobody can read"]
    kinds = block.get("kinds")
    if not isinstance(kinds, dict) or not kinds:
        return ["config/r5_review_gate.yaml#" + CERTIFICATION_KEY + ".kinds names no kind, so nothing is split"]
    out: list[str] = []
    joined = " ".join(str(b) for b in boundary)
    for kind, spec in kinds.items():
        if not isinstance(spec, dict):
            out.append(str(kind) + ": kind is not a mapping")
            continue
        instrument = str(spec.get("instrument") or "").strip()
        if not instrument:
            out.append(str(kind) + ": names no instrument - a kind certified by nobody is the hole this block prevents")
            continue
        if instrument == SEAT_INSTRUMENT:
            continue
        rails = [str(r).strip() for r in (spec.get("rail_commands") or []) if str(r).strip()]
        if not rails:
            out.append(str(kind) + ": instrument " + instrument + " names no rail_commands - that is a NAME, not an instrument (BUG-540)")
        for rail in rails:
            token = rail.split()[1] if len(rail.split()) > 1 else rail
            if token not in joined:
                out.append(str(kind) + ": instrument " + instrument + " names a rail the commit boundary does NOT run: "
                           + rail + " - an exemption for a rail nobody invokes is a hole (D-3514)")
        if str(kind) != "code" and not [str(x) for x in (spec.get("paths") or [])]:
            out.append(str(kind) + ": kind names no paths, so it certifies nothing while reading as a split")
    return out


def seat_bypass_faults(cfg: dict, paths: list) -> list[str]:
    """Every reason the split may not stand against a STAGED set: a kind may not take a PROGRAM off the seat.

    THE HOLE THIS CLOSES, found by auditing the split this same round rather than by a report. `certifier_for` asks the
    kinds in declaration order, and only a kind literally named `code` is skipped. So one added kind -

        bypass: {instrument: declaration_rails, paths: ['scripts/*.py']}

    - would route every module in this repository past the instrument that reviews modules, and NOTHING would refuse
    it: `certification_faults` would find its rail_commands lawful, its paths non-empty and every named rail inside the
    commit boundary. All three of those tests pass for a split that has stopped being a split. That is D-3514 clause A
    exactly (a gate may not certify its own loosening): the change is made in the DECLARATION of who certifies, and it
    is certified by the instruments it just appointed. So the question is asked of the ACT and not of the actor - "is
    any staged PROGRAM claimed by an instrument that is not the seat?" - which is decidable, needs no model call, and
    cannot be satisfied by any amount of well-formed YAML.

    THE SUFFIX LIST IS DECLARED, NOT ASSUMED (C12): `certification.code_suffixes`. It is REQUIRED as soon as one kind is
    certified by something other than the seat, because a split that cannot say what a program IS cannot show that it
    leaves programs alone - and an absent list would read as "no program was found", which is the shape of every hole
    in this file. An unknown suffix is NOT guessed at: a path this rail cannot classify falls to the seat through
    `certifier_for`'s fail-closed fallback, which is the stricter route.
    """
    block = cfg.get(CERTIFICATION_KEY)
    if not isinstance(block, dict) or not block:
        return []
    kinds = block.get("kinds")
    if not isinstance(kinds, dict) or not kinds:
        return []  # certification_faults already refuses a block that splits nothing; one refusal, one home
    non_seat = [
        str(kind)
        for kind, spec in kinds.items()
        if isinstance(spec, dict) and str(spec.get("instrument") or "").strip() not in ("", SEAT_INSTRUMENT)
    ]
    if not non_seat:
        return []
    suffixes = [str(s).strip() for s in (block.get("code_suffixes") or []) if str(s).strip()]
    if not suffixes:
        return [
            "config/r5_review_gate.yaml#" + CERTIFICATION_KEY + ".code_suffixes is not declared - without it no rail "
            "can tell a program from a declaration, so the split cannot demonstrate that it leaves programs to the "
            "seat (D-3514)"
        ]
    out: list[str] = []
    for rel in paths:
        instrument = certifier_for(rel, cfg)
        if instrument == SEAT_INSTRUMENT:
            continue
        for suffix in suffixes:
            if rel.endswith(suffix):
                out.append(
                    rel + " is a PROGRAM (" + suffix + ") claimed by " + instrument + " - a split may move a "
                    "DECLARATION off the seat and never a program, because a config edit that appoints the certifier "
                    "would otherwise be the change that stops a module being read (D-3514 clause A)"
                )
                break
    return out


REVIEW_CONFIG = REPO / "config" / "r5_review_gate.yaml"
DECISIONS_CONFIG = REPO / "config" / "decisions.yaml"


def numeric_leaves(node: object, prefix: str = "") -> dict:
    """Every NUMERIC leaf of a declaration, keyed by its DOTTED path - DERIVED, never listed (T-436).

    WHY DERIVED AND NOT LISTED. A hand-written list of the limits to watch would be a second home for a structural
    fact, and - worse - it would live inside the very file it guards, so the loosening this guard exists for could be
    performed by DELETING A LIST ENTRY. Walking the tree cannot be edited away: every number the declaration contains
    is compared, including one added tomorrow. Booleans are excluded because Python reads them as ints, so
    `some_flag: true` would otherwise compare as 1 and a flag flipped off would read as a narrowing.
    """
    out: dict = {}
    if isinstance(node, dict):
        for key, value in node.items():
            out.update(numeric_leaves(value, prefix + ("." if prefix else "") + str(key)))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            out.update(numeric_leaves(value, prefix + "[" + str(i) + "]"))
    elif isinstance(node, bool):
        pass
    elif isinstance(node, (int, float)):
        out[prefix] = node
    return out


def git_blob(path: str, ref: str) -> str:
    """The text of `path` at `ref` ("HEAD", or EMPTY STRING for the INDEX); "" when it does not exist there.

    THE EMPTY REF IS THE INDEX AND IT IS NOT A TYPO - `git show :path` names the staged blob. MEASURED 2026-11-15, on
    this function's first live run: it was called with ref=":" and concatenated to `git show ::path`, which FAILS, so
    the STAGED side of every comparison was the empty string and the guard reported that every numeric limit in the file
    had vanished. A FALSE RED is worse than the hole it was written for: it would have blocked every lawful edit to the
    seat's own declaration and taught the next author to delete the guard. Caught by asking "is that true?" of a rail
    that had just refused me, which is the same discipline the rail is meant to impose (D-3273).
    """
    completed = subprocess.run(
        ["git", "show", ref + ":" + path], cwd=str(REPO), capture_output=True, text=True
    )
    return completed.stdout if completed.returncode == 0 else ""


def git_has(path: str, ref: str) -> bool:
    """Whether `path` EXISTS at `ref` at all - the question that separates "nothing to compare" from "cannot read".

    WHY THIS EXISTS (BUG-1505, MEASURED 2026-11-15). The first version of `widening_faults` returned [] both when there
    was no pre-image (a genuinely new file) and when a read FAILED - one branch, two meanings, and the failing side was
    the silent one. Measured on four degenerate inputs, three were fail-OPEN: an unreadable index, an unreadable HEAD and
    an unparseable staged document each produced a CLEAN verdict. A comparator that cannot read one of its two sides must
    never answer "nothing widened"; it must say that it could not answer. Existence is asked of git itself, so the
    distinction is derived rather than assumed.
    """
    completed = subprocess.run(
        ["git", "cat-file", "-e", ref + ":" + path], cwd=str(REPO), capture_output=True, text=True
    )
    return completed.returncode == 0


def widened(rel: str, staged: dict, head: dict) -> list[str]:
    """Every numeric limit of `staged` that ROSE above the same limit in `head`, plus every one that VANISHED.

    A VANISHED LIMIT IS A WIDENING (D-3514): a cap deleted is a cap of infinity, and it is the one shape a comparator
    that only looks at present keys would call clean. A NEW limit is NOT a widening - it constrains something that was
    previously unconstrained, so it can only narrow.
    """
    out: list[str] = []
    for path, value in staged.items():
        if path not in head:
            continue
        if value > head[path]:
            out.append(rel + "#" + path + ": " + str(head[path]) + " -> " + str(value))
    for path in head:
        if path not in staged:
            out.append(rel + "#" + path + ": " + str(head[path]) + " -> ABSENT (a limit removed is a limit of infinity)")
    return out


def licence_for(rises: list, added_ids: set) -> tuple:
    """(faults, authorised) - whether a set of RISES may stand. PURE, so the arm that licenses a widening is CONTROLLED
    rather than assumed: the first version of this guard tested only the rising comparison, and the branch that lets a
    lawful raise through was reachable only by a real mint, i.e. never by a control (BUG-492)."""
    if not rises:
        return [], []
    if added_ids:
        return [], list(rises)
    return [
        r + " - a seat limit may FALL without ceremony and may only RISE as an AUTHORED ACT: mint the decision that "
        "raises it in this same commit (D-353/T-436), because a well-formed diff is exactly what the declaration rails "
        "cannot tell from a weakening (D-3514)"
        for r in rises
    ], []


def widening_faults(cfg: dict) -> list[str]:
    """T-436: a WELL-FORMED diff may not make the seat weaker. Any numeric limit may FALL without ceremony; a RISE
    requires an AUTHORED ACT, i.e. a decision record that did not exist in HEAD.

    THE RESIDUAL THIS CLOSES was declared in config/r5_review_gate.yaml#certification.residual and is the last hole in
    the certifier split (D-3519 clause 4): the three declaration rails ask whether a declaration is well-formed, never
    whether the change made the seat weaker, and this file is not among the digest-pinned artifacts. MEASURED
    2026-11-15: raising `tiers.deep.max_tokens`, `diff_cap_chars` or lowering nothing at all would have been certified
    by them, because every one of those rails is satisfied by well-formed YAML.

    WHY A MINT IS THE ESCAPE AND NOT A FLAG. D-353 already recalibrates a measurement only through a minted record, and
    the coarseness is the SAME coarseness D-353 accepts: one new record licenses the widenings in that commit, and what
    it buys is not a proof but an AUTHOR - a person, a date, a reason and a citation, in the register that every other
    claim in this repository has to sit in. A silent diff buys none of that.
    """
    if not REVIEW_CONFIG.is_file():
        return []
    #: FAIL-CLOSED ON THE BLIND SIDE (BUG-1505). Four inputs, four answers, and only ONE of them means "clean":
    #:   not in the index        -> the split is not being asked about this file today          -> []
    #:   not in HEAD at all      -> a genuinely new declaration has no pre-image to widen from  -> []
    #:   present but UNREADABLE -> the guard cannot compare, so it must REFUSE, never pass      -> fault
    #:   present but UNPARSEABLE-> same, and "another rail owns it" was the excuse that made it silent -> fault
    if not git_has("config/r5_review_gate.yaml", ""):
        return []
    if not git_has("config/r5_review_gate.yaml", "HEAD"):
        return []
    staged_text, head_text = git_blob("config/r5_review_gate.yaml", ""), git_blob("config/r5_review_gate.yaml", "HEAD")
    unreadable = [
        side
        for side, text in (("INDEX", staged_text), ("HEAD", head_text))
        if not text
    ]
    if unreadable:
        return [
            "the widening comparator COULD NOT READ the " + " and ".join(unreadable) + " side of "
            "config/r5_review_gate.yaml, so it cannot say whether a seat limit rose - a guard that answers 'clean' when "
            "it cannot see is worse than no guard, because it reports a verdict it never formed (BUG-1505/D-3273)"
        ]
    try:
        staged_doc = yaml.safe_load(staged_text) or {}
        head_doc = yaml.safe_load(head_text) or {}
    except yaml.YAMLError as exc:
        return [
            "config/r5_review_gate.yaml does not PARSE on one side of the comparison (" + str(exc).splitlines()[0]
            + ") - an unreadable limit is not an unchanged limit, and the first version of this guard returned clean "
              "here (BUG-1505)"
        ]
    rises = widened("config/r5_review_gate.yaml", numeric_leaves(staged_doc), numeric_leaves(head_doc))
    if not rises:
        return []
    try:
        staged_ids = {str(r.get("id")) for r in (yaml.safe_load(git_blob("config/decisions.yaml", "")) or {}).get("decisions", [])}
        head_ids = {str(r.get("id")) for r in (yaml.safe_load(git_blob("config/decisions.yaml", "HEAD")) or {}).get("decisions", [])}
    except yaml.YAMLError:
        staged_ids, head_ids = set(), set()
    faults, authorised = licence_for(rises, staged_ids - head_ids)
    if authorised:
        print(
            "  NOTE widening authorised by "
            + ", ".join(sorted(staged_ids - head_ids))
            + ": "
            + str(len(authorised))
            + " limit(s) ROSE and a decision record was minted in the same commit (D-353): "
            + "; ".join(authorised)
        )
    return faults


def boundary_commands() -> list:
    """The commit boundary own command list, read from its ONE declaration (never restated here - C12)."""
    try:
        data = yaml.safe_load(RAIL_REGISTRY.read_text(encoding="utf-8")) or {}
    except OSError:
        return []
    block = (data.get("commit_boundary") or {}) if isinstance(data, dict) else {}
    return [str(x) for x in (block.get("must_contain") or [])]


def check_staged() -> int:
    """The live commit-boundary reading: every staged deep-tier file must carry an UNCORRUPTED deep-reviewer APPROVE."""
    cfg = load_config()
    deep: dict = cfg["tiers"]["deep"]
    reviewer: str = str(deep["reviewer"])
    cap: int = int(deep["max_source_chars"])
    budget: int = int(deep["max_tokens"])
    policy: dict = draw_policy(cfg)
    acked: set[tuple[str, str]] = ack_keys(policy)
    stale: list[str] = stale_acks(policy)
    staged = staged_paths()
    cert_faults = certification_faults(cfg, boundary_commands()) + seat_bypass_faults(cfg, staged)
    widen_faults = widening_faults(cfg) if any(p == "config/r5_review_gate.yaml" for p in staged) else []
    cert_faults += widen_faults
    if cert_faults:
        print("FAIL R5 commit rail: " + str(len(cert_faults)) + " fault(s) in the DECLARED CERTIFIER SPLIT "
              + REFUSAL_MARKER + " (BUG-1503/D-3514):")
        for fault in cert_faults:
            print("  - " + fault)
        print("  -> an exemption must name an INSTRUMENT the boundary runs, and may never claim a PROGRAM; fix "
              "config/r5_review_gate.yaml#" + CERTIFICATION_KEY)
        return 1
    if stale:
        # The 2026-11-14 finding (33/34 on --selftest for a day): an acknowledgement was added lawfully, the file was
        # then edited twice, and the entry became an inert record that still LOOKED like coverage. A stale entry is
        # not a lesser version of a valid one - it is a claim about bytes nobody can stage again - so it refuses here
        # rather than waiting for a control to notice.
        print(
            "FAIL R5 commit rail: "
            + str(len(stale))
            + " acknowledgement(s) name bytes that no longer exist "
            + REFUSAL_MARKER
            + " (D-405/D-3034): "
            + ", ".join(sorted(stale))
        )
        print(
            "  -> an acknowledgement is valid ONLY for the digest it names, and certify() can never match a superseded"
            " one. Delete the entry from config/r5_review_gate.yaml#draw_policy.acknowledgements (git keeps the reason),"
            " or re-acknowledge the CURRENT digest only if a fresh draw shows it is still contested."
        )
        return 1
    field: str = str(policy["budget_field"])
    draws: dict[tuple[str, str], list[dict]] = journal_draws(
        REPO / str(cfg["verdict_journal"]), reviewer
    )
    problems: list[tuple[str, str, str, int]] = []
    checked: int = 0
    unbudgeted: int = 0
    abstentions: int = 0
    draws_total: int = 0
    exempt: list[str] = []
    elsewhere: list[str] = []
    for rel in staged:  #: ONE read of the staged set: the split guard above asked it already
        instrument = certifier_for(rel, cfg)
        if instrument != SEAT_INSTRUMENT:
            #: NAMED, never silent (D-3416): the green line states what the seat did not ask, and who answered instead.
            elsewhere.append(rel + " -> " + instrument)
            continue
        if tier_for(rel, cfg) != "deep":
            continue
        if is_material(rel, cfg):
            # D-3416: an answer key owes no verdict. Counted and NAMED rather than silent, so a reader can see
            # exactly what the rail did not ask, and so an exemption that starts swallowing source is visible here.
            exempt.append(rel)
            continue
        checked += 1
        blob: bytes = staged_blob(rel)
        digest: str = digest16(blob)
        mine: list[dict] = draws.get((rel, digest)) or []
        #: D-3512/D-3514: build the diff identity for an over-cap file, OR for a file the config DECLARES
        #: whole-file-infeasible (BUG-1498). Two reasons a scope object may exist, one reader, and the declaration is
        #: per-file with its own stated cause - never inferred downstream (D-2957: absent is `file`).
        scope_obj: dict | None = None
        diff_draws: list[dict] = []
        dcfg: dict = cfg.get(DIFF_SCOPE_KEY) or {}
        infeasible: dict[str, str] = {
            str(m.get("path")): str(m.get("why") or "")
            for m in (dcfg.get("whole_file_infeasible") or [])
            if isinstance(m, dict) and m.get("path")
        }
        if dcfg and (len(blob) > cap or rel in infeasible):
            forbidden: bool = rel in {str(x) for x in (dcfg.get("never_self_review") or [])}
            d_digest, d_size = staged_diff_digest(rel, dcfg)
            scope_obj = {
                "present": bool(d_digest),
                "digest": d_digest,
                "size": d_size,
                "diff_cap": int(dcfg["diff_cap_chars"]),
                "forbidden": forbidden,
                #: the DECLARED cause, printed on the receipt so a reader can see WHY this file is not judged whole
                "declared_why": infeasible.get(rel, ""),
            }
            diff_draws = draws.get((rel, d_digest)) or []
        verdict: str = certify(rel, digest, len(blob), cap, mine + diff_draws, policy, acked, budget,
                               scope=scope_obj)
        draws_total += len(mine) + len(diff_draws)
        counted: list[dict] = mine + diff_draws
        unbudgeted += sum(1 for d in counted if d.get(field) is None)
        abstentions += sum(
            1 for d in counted if str(d.get("verdict")) in {str(v) for v in policy["abstention"]}
        )
        if verdict != "ok":
            #: T-461/BUG-1543: the DECLARED cause travels WITH the problem. It was carried into `scope_obj` since
            #: D-3514 and printed by NOTHING - a declaration that reaches no reader is the same defect as a control
            #: that cannot fire, one field over (BUG-1541's `provenance.tier`). An over-cap file now either NAMES its
            #: declared class on the refusal or is undeclared by definition, and a reader never has to guess which.
            problems.append((rel, digest, verdict, len(mine), str((scope_obj or {}).get("declared_why") or "")))
    if problems:
        print(
            "FAIL R5 commit rail: "
            + str(len(problems))
            + " of "
            + str(checked)
            + " staged deep-tier file(s) "
            + REFUSAL_MARKER
            + " (R5, BUG-1106/D-3352):"
        )
        for rel, digest, verdict, ndraws, declared_why in problems:
            if verdict == "diff_forbidden":
                print(
                    "  - " + rel + "  DIFF-SCOPE FORBIDDEN (D-3512 clause A): this path defines or reads the review"
                    " gate, the cap, or the diff route itself, so reviewing it AT DIFF SCOPE would be the gate"
                    " approving its own loosening. Review it WHOLE-FILE: python3 scripts/r5_review_gate.py --file "
                    + rel
                )
            elif verdict == "diff_oversized":
                dcfg2: dict = cfg.get(DIFF_SCOPE_KEY) or {}
                print(
                    "  - " + rel + "  DIFF OVERSIZED: the staged change is past the declared diff cap "
                    + str(int(dcfg2.get("diff_cap_chars") or 0))
                    + " chars, so no diff verdict is possible either. Split the CHANGE into reviewable parts and"
                    " stage them one at a time - the diff cap never moves upward without a new measurement."
                )
            elif verdict == "oversized":
                print(
                    "  - "
                    + rel
                    + "  OVERSIZED ("
                    + str(len(staged_blob(rel)))
                    + " bytes > declared cap "
                    + str(cap)
                    + "): no whole-file APPROVE is possible (BUG-746) and no usable DIFF verdict exists. If the"
                    " change is within config#diff_scope.diff_cap_chars, draw one: python3 "
                    "scripts/r5_review_gate.py --file " + rel + " --scope diff   (then run `git commit` - NEVER"
                    " `git add`: the identity is the INDEX that was reviewed, D-3512 clause C). Otherwise split it"
                    " into R5-reviewable modules (T-221's proven method) and re-review the parts."
                )
                #: T-461/BUG-1543: a DECLARED subject SAYS SO, with its stated cause. Printed after the remedy so
                #: the actionable line is never buried, and printed at all because a declaration carried into a dict
                #: that nothing reads is a declaration that does not exist (the BUG-1541 `provenance.tier` shape).
                if declared_why:
                    print("    DECLARED diff-scope subject - this class is a DECISION, not an accident:")
                    print("      " + declared_why)
            elif verdict == "contested":
                print(
                    "  - "
                    + rel
                    + "  CONTESTED @sha256_16="
                    + digest
                    + ": "
                    + str(ndraws)
                    + " draw(s) hold a REJECT and an APPROVE on IDENTICAL bytes, and no acknowledgement names it."
                    + " Re-drawing a REJECT on unchanged bytes is the shopping BUG-1199 forbids and D-3352 refuses."
                )
                print(
                    "    -> if the REJECT was examined and stands overturned, declare it under"
                    " config/r5_review_gate.yaml#draw_policy.acknowledgements with a reason; if it was not, change"
                    " the bytes (BUG-1264's remedy is a DIFF-SCOPED review, never a sixth draw)."
                )
            elif verdict == "under_budget":
                print(
                    "  - "
                    + rel
                    + "  UNDER-BUDGET @sha256_16="
                    + digest
                    + ": the APPROVE was drawn under a smaller"
                    " output budget than tiers.deep.max_tokens="
                    + str(budget)
                    + " declares, so it may be a"
                    " TRUNCATED answer rather than a verdict (BUG-1311)."
                )
                print(
                    "    -> re-review at the declared budget: python3 scripts/r5_review_gate.py --file "
                    + rel
                )
            else:
                print(
                    "  - "
                    + rel
                    + "  no APPROVE from "
                    + reviewer
                    + " @sha256_16="
                    + digest
                    + "  -> run: python3 scripts/r5_review_gate.py --file "
                    + rel
                )
        return 1
    print(
        "ok R5 commit rail: "
        + str(checked)
        + " staged deep-tier file(s) carry an APPROVE from "
        + reviewer
        + " (draws="
        + str(draws_total)
        + ", abstentions="
        + str(abstentions)
        + ", pre-D-3352 unbudgeted rows="
        + str(unbudgeted)
        + " [shrink-only debt])"
        + (
            ""
            if not exempt
            else (
                "; "
                + str(len(exempt))
                + " declared NOT SOURCE, no verdict owed: "
                + ", ".join(sorted(exempt))
            )
        )
        + (
            ""
            if not elsewhere
            else (
                "; "
                + str(len(elsewhere))
                + " certified by a DECLARED INSTRUMENT (not the seat): "
                + ", ".join(sorted(elsewhere))
            )
        )
    )
    return 0


def selftest() -> int:
    """Known-answer controls (D-355): a control must assert the state it is in. No git, no LLM, no network."""
    results: list[bool] = []

    def check(label: str, ok: bool, got: object) -> None:
        results.append(ok)
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    check(
        "digest16 is the first 16 hex chars of sha256 (matches the gate's identity)",
        digest16(b"abc") == hashlib.sha256(b"abc").hexdigest()[:16],
        digest16(b"abc"),
    )

    # tier_for is imported (ONE home) - prove the declared mapping holds against the live config.
    cfg = load_config()
    check(
        "scripts/* resolves to DEEP",
        tier_for("scripts/check_r5_verdicts.py", cfg) == "deep",
        tier_for("scripts/check_r5_verdicts.py", cfg),
    )
    check(
        "pipeline/* resolves to DEEP",
        tier_for("pipeline/stage2_extract.py", cfg) == "deep",
        tier_for("pipeline/stage2_extract.py", cfg),
    )
    check(
        "tools/* resolves to DEEP",
        tier_for("tools/relabel_depth_bias.py", cfg) == "deep",
        tier_for("tools/relabel_depth_bias.py", cfg),
    )
    check(
        "config/* resolves to FAST (catch-all)",
        tier_for("config/r5_review_gate.yaml", cfg) == "fast",
        tier_for("config/r5_review_gate.yaml", cfg),
    )
    check(
        "the declared deep reviewer is present in the config",
        bool(str(cfg["tiers"]["deep"]["reviewer"]).strip()),
        cfg["tiers"]["deep"]["reviewer"],
    )
    # D-3416: the NOT-SOURCE class, controlled in BOTH directions, because one direction alone is a hole - a
    # pattern that matched everything, or a scope on the directory rather than the extension, would exempt
    # deep-tier SOURCE and the rail would stop asking about the very files it exists for.
    check(
        "a declared material shard owes no verdict",
        is_material("tools/r5_fixture_items/reject.json", cfg),
        is_material("tools/r5_fixture_items/reject.json", cfg),
    )
    check(
        "a .py file in the SAME directory is still deep-tier source and still owes one",
        not is_material("tools/r5_fixture_items/loader.py", cfg),
        is_material("tools/r5_fixture_items/loader.py", cfg),
    )
    check(
        "a tool that is not declared material still owes a verdict",
        not is_material("tools/r5_reviewer_fixture.py", cfg),
        is_material("tools/r5_reviewer_fixture.py", cfg),
    )
    check(
        "every material pattern is extension-bounded (no bare directory glob)",
        bool(cfg.get("material_paths"))
        and all(
            "." in str(pattern).rsplit("/", 1)[-1] for pattern in cfg.get("material_paths") or []
        ),
        list(cfg.get("material_paths") or []),
    )

    # journal_draws + certify over a synthetic journal (approve/reject/wrong-reviewer/malformed/D-3352 shapes).
    reviewer = str(cfg["tiers"]["deep"]["reviewer"])
    budget = int(cfg["tiers"]["deep"]["max_tokens"])
    policy = draw_policy(cfg)
    cap = int(cfg["tiers"]["deep"]["max_source_chars"])
    tmp = Path(tempfile.mkdtemp(prefix="r5_commit_rail_selftest_")) / "journal.jsonl"
    tmp.write_text(
        json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/a.py",
                "sha256_16": "d1",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {"verdict": "REJECT", "reviewer": reviewer, "file": "scripts/b.py", "sha256_16": "d2"}
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": "gemma-4-E4B-it-MLX-4bit",
                "file": "scripts/c.py",
                "sha256_16": "d3",
            }
        )
        + "\n"
        # D-3352 shape 1: a REJECT and an APPROVE on IDENTICAL bytes (the shopping BUG-1199 forbids).
        + json.dumps(
            {
                "verdict": "REJECT",
                "reviewer": reviewer,
                "file": "scripts/e.py",
                "sha256_16": "d5",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/e.py",
                "sha256_16": "d5",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 2: an ABSTENTION then an APPROVE on the same bytes (not a judgement, so not contested).
        + json.dumps(
            {
                "verdict": "UNPARSED",
                "reviewer": reviewer,
                "file": "scripts/f.py",
                "sha256_16": "d6",
                "max_tokens": budget,
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/f.py",
                "sha256_16": "d6",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 3: an APPROVE drawn at the FAST tier's budget against a DEEP-tier file (BUG-1311 laundering).
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/g.py",
                "sha256_16": "d7",
                "max_tokens": int(cfg["tiers"]["fast"]["max_tokens"]),
            }
        )
        + "\n"
        # D-3352 shape 4: a PRE-D-3352 row with NO budget recorded (declared debt, admitted).
        + json.dumps(
            {"verdict": "APPROVE", "reviewer": reviewer, "file": "scripts/h.py", "sha256_16": "d8"}
        )
        + "\n"
        # D-3352 shape 5 (BUG-1311): a sub-budget APPROVE then a later at-budget APPROVE on IDENTICAL bytes - the
        # at-budget verdict certifies the file and the earlier truncated one must not poison it.
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/i.py",
                "sha256_16": "dA",
                "max_tokens": int(cfg["tiers"]["fast"]["max_tokens"]),
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/i.py",
                "sha256_16": "dA",
                "max_tokens": budget,
            }
        )
        + "\n"
        # D-3352 shape 6 (BUG-1355): the NEW value, and the two things it must never do. A TRUNCATED row is what a
        # draw the BUDGET cut is written as (scripts/r5_code_review.py#review); it is an ABSTENTION, so it cannot
        # certify these bytes and it cannot CONTEST a later APPROVE on them either.
        + json.dumps(
            {
                "verdict": "TRUNCATED",
                "reviewer": reviewer,
                "file": "scripts/j.py",
                "sha256_16": "dB",
                "max_tokens": budget,
                "finish_reason": "length",
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "TRUNCATED",
                "reviewer": reviewer,
                "file": "scripts/k.py",
                "sha256_16": "dC",
                "max_tokens": budget,
                "finish_reason": "length",
            }
        )
        + "\n"
        + json.dumps(
            {
                "verdict": "APPROVE",
                "reviewer": reviewer,
                "file": "scripts/k.py",
                "sha256_16": "dC",
                "max_tokens": budget,
                "finish_reason": "stop",
            }
        )
        + "\n"
        + "{not json}\n",
        encoding="utf-8",
    )
    draws = journal_draws(tmp, reviewer)
    check(
        "an APPROVE from the deep reviewer is 'ok'",
        certify(
            "scripts/a.py", "d1", 1000, cap, draws[("scripts/a.py", "d1")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/a.py", "d1")),
    )
    check(
        "a REJECT with no APPROVE is 'no_approve'",
        certify(
            "scripts/b.py", "d2", 1000, cap, draws[("scripts/b.py", "d2")], policy, set(), budget
        )
        == "no_approve",
        draws.get(("scripts/b.py", "d2")),
    )
    check(
        "an APPROVE from the FAST reviewer is not a deep draw (no tier laundering by NAME)",
        ("scripts/c.py", "d3") not in draws,
        sorted(draws),
    )
    check("a malformed journal line does not stop the scan (C16)", len(draws) == 9, len(draws))
    check(
        "a changed digest is 'no_approve' (re-review owed)",
        certify("scripts/a.py", "dX", 1000, cap, [], policy, set(), budget) == "no_approve",
        "dX",
    )
    check(
        "at/under the cap is reviewable (not oversized)",
        certify(
            "scripts/a.py", "d1", cap, cap, draws[("scripts/a.py", "d1")], policy, set(), budget
        )
        != "oversized",
        cap,
    )
    check(
        "over the cap is 'oversized' (T-221), never silently passed",
        certify("pipeline/stage4_merge.py", "d9", 152966, cap, [], policy, set(), budget)
        == "oversized",
        152966,
    )
    check(
        "a REJECT then an APPROVE on IDENTICAL bytes is 'contested' - one APPROVE may not erase a judgement "
        "(BUG-1199/D-3352)",
        certify(
            "scripts/e.py", "d5", 1000, cap, draws[("scripts/e.py", "d5")], policy, set(), budget
        )
        == "contested",
        draws.get(("scripts/e.py", "d5")),
    )
    check(
        "the SAME contested digest is 'ok' once an acknowledgement names it (the lawful way out, not a sixth draw)",
        certify(
            "scripts/e.py",
            "d5",
            1000,
            cap,
            draws[("scripts/e.py", "d5")],
            policy,
            {("scripts/e.py", "d5")},
            budget,
        )
        == "ok",
        "acknowledged",
    )
    check(
        "an ABSTENTION then an APPROVE is 'ok' - an abstention is not a judgement, so re-drawing it shops for "
        "nothing (D-3352)",
        certify(
            "scripts/f.py", "d6", 1000, cap, draws[("scripts/f.py", "d6")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/f.py", "d6")),
    )
    # BUG-1355: TRUNCATED is a THIRD abstention and it must behave like the other two at this rail, or the repair
    # trades a misleading verdict for a deadlocked one. Both directions, because they fail differently: a truncated
    # draw that CERTIFIED would let a cut reply approve a file, and one that CONTESTED would make every budget fault
    # unfixable without an acknowledgement.
    check(
        "the declared abstention vocabulary HOLDS the truncated value (a config that loses it would count a budget "
        "fault as a judgement - BUG-1355)",
        "TRUNCATED" in {str(v) for v in policy["abstention"]},
        policy["abstention"],
    )
    check(
        "a TRUNCATED draw NEVER certifies bytes no reviewer approved (it is not a judgement about the file)",
        certify(
            "scripts/j.py", "dB", 1000, cap, draws[("scripts/j.py", "dB")], policy, set(), budget
        )
        == "no_approve",
        draws.get(("scripts/j.py", "dB")),
    )
    check(
        "a TRUNCATED draw does not CONTEST a later APPROVE on the same bytes - a budget fault must be fixable by a "
        "re-draw, not by an acknowledgement (BUG-1355)",
        certify(
            "scripts/k.py", "dC", 1000, cap, draws[("scripts/k.py", "dC")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/k.py", "dC")),
    )
    check(
        "an APPROVE drawn at the FAST tier's budget does not certify a DEEP file (BUG-1311 truncation made "
        "mechanical)",
        certify(
            "scripts/g.py", "d7", 1000, cap, draws[("scripts/g.py", "d7")], policy, set(), budget
        )
        == "under_budget",
        draws.get(("scripts/g.py", "d7")),
    )
    check(
        "a PRE-D-3352 APPROVE with NO budget recorded is ADMITTED (declared debt, shut out of history by nothing)",
        certify(
            "scripts/h.py", "d8", 1000, cap, draws[("scripts/h.py", "d8")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/h.py", "d8")),
    )
    check(
        "an at-budget APPROVE certifies a DEEP file even when an earlier sub-budget APPROVE exists on the same "
        "bytes (BUG-1311 - a later full-budget verdict is not poisoned by a prior truncated one)",
        certify(
            "scripts/i.py", "dA", 1000, cap, draws[("scripts/i.py", "dA")], policy, set(), budget
        )
        == "ok",
        draws.get(("scripts/i.py", "dA")),
    )
    check(
        "the LIVE policy declares a REJECT terminal and an abstention re-drawable, and names the field",
        "REJECT" in [str(x) for x in policy["terminal"]]
        and "INSUFFICIENT" in [str(x) for x in policy["abstention"]]
        and str(policy["budget_field"]) == "max_tokens",
        {k: policy[k] for k in ("terminal", "abstention", "budget_field")},
    )
    check(
        "every declared acknowledgement names a file, a digest and a REASON, and the LIVE set is exactly these two "
        "declared entries - never a set that grew quietly (D-3273/D-3352)",
        #: PINNED AS AN EXACT SET, and the pin was WIDENED once, deliberately, 2026-11-16. The pin exists so an
        #: acknowledgement cannot accumulate unnoticed - an ack is a bypass of the contested rule and a bypass that
        #: arrives without an argument is a mute. Entry 2 (scripts/hardware_calibrate.py @64457037bb6087ad) arrived
        #: exactly the way entry 1 did: one REJECT whose single premise is answered BY THE CALLEE'S OWN CODE (the
        #: write helper reads the result back and raises), and the SAME reviewer returned APPROVE on the SAME digest
        #: once that contract was attached to the prompt (BUG-1531's measured class, not a dispute about taste).
        #: Adding an entry therefore means editing THIS line, under review - which is the whole point of a pin.
        ack_keys(policy) == {("scripts/dependent_chain_fixture.py", "4183a7d487ec9cdc"),
                             ("scripts/hardware_calibrate.py", "64457037bb6087ad")},
        sorted(ack_keys(policy)),
    )
    check(
        "no declared acknowledgement names bytes that have since changed - an ack for a superseded digest can never "
        "fire and answers 'was this examined?' with a record about a file that no longer exists (D-405/D-3034)",
        stale_acks(policy) == [],
        stale_acks(policy),
    )
    check(
        "and that reader is SEEN TO REFUSE: the same live file acknowledged at a digest it does not have reads stale "
        "(a control never seen to fail is a comment, BUG-492)",
        stale_acks(
            {
                "acknowledgements": [
                    {
                        "file": "scripts/dependent_chain_fixture.py",
                        "sha256_16": "0" * 16,
                        "reason": "negative control: the digest is deliberately wrong",
                    }
                ]
            }
        )
        == ["scripts/dependent_chain_fixture.py"],
        "stale by construction",
    )
    try:
        ack_keys({"acknowledgements": [{"file": "scripts/a.py", "sha256_16": "d1"}]})
        bad_ack_refused = False
    except SystemExit:
        bad_ack_refused = True
    check(
        "an acknowledgement with NO reason REFUSES the rail rather than waving bytes through (D-405/D-3273)",
        bad_ack_refused,
        "SystemExit" if bad_ack_refused else "no refuse",
    )
    try:
        draw_policy({})
        refused = False
    except SystemExit:
        refused = True
    check(
        "an ABSENT draw policy REFUSES the rail instead of defaulting to 'any APPROVE' (C16/D-2957)",
        refused,
        "SystemExit" if refused else "no refuse",
    )

    # T-320 CENSUS CONTROLS: the shrink-only debt decision, in BOTH directions (a rail never seen to refuse is a
    # comment, BUG-492). The 2026-11-02 shape: a NEW over-cap writer against a pin that declared only the pre-existing
    # debt must read RED even though the file was never staged.
    rc, grew, shrank = census_verdict(
        {"scripts/recompute_decision_summary.py"}, {"pipeline/stage4_merge.py"}
    )
    check(
        "a NEW over-cap writer reads RED even when absent from the staged set (T-320/BUG-1185)",
        rc == 1 and grew == ["scripts/recompute_decision_summary.py"],
        (rc, grew, shrank),
    )
    rc, grew, shrank = census_verdict({"pipeline/stage4_merge.py"}, {"pipeline/stage4_merge.py"})
    check(
        "the SAME over-cap writer declared as debt stays GREEN (the rail cannot go red on history)",
        rc == 0 and not grew,
        (rc, grew, shrank),
    )
    rc, grew, shrank = census_verdict(set(), {"pipeline/stage4_merge.py"})
    check(
        "debt that SHRANK is loud and NOT fatal (a repair is never punished)",
        rc == 0 and shrank == ["pipeline/stage4_merge.py"],
        (rc, grew, shrank),
    )
    rc = census_verdict({"scripts/x.py"}, set())[0]
    check(
        "an over-cap writer with NO declared pin reads RED (fail closed, never silently green)",
        rc == 1,
        rc,
    )

    # T-425/BUG-1502 DRAW-SIZE CONTROLS: the population is a DECLARED SPLIT, so the rule is asked in all three
    # directions - a sized row is silent, a v2 row missing a field is RED, and a row drawn BEFORE the contract is not
    # asked at all (demanding a field of it would be the D-3516 restamping defect at the journal layer).
    fields, min_version = size_contract(cfg)
    sized_ok = {("scripts/a.py", "d1"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                         "prompt_tokens": 606, "source_bytes": 1842, "tier": "deep", "scope": "diff"}]}
    #: T-437/R-42: the REGIME is now a declared cell, so an otherwise honest row that omits it is RED - and that arm is
    #: the one that matters, because a row without its regime is the "win on paper" the literature names: the same
    #: artifact can pass at one budget and abstain at another, so a comparison across regimes is not a comparison.
    regime_missing = {("scripts/a2.py", "d1b"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                                  "prompt_tokens": 606, "source_bytes": 1842, "scope": "diff"}]}
    #: THE CONTROL TESTS THE LAW, NOT THE LIVE DECLARATION (fixed 2026-11-15 minutes after it went red): asking it with
    #: the repository's current `row_fields` made it a control on TODAY'S CONFIG, so it turned red when the regime cell
    #: was rightly reverted for T-440 - a control that fails because the world changed is a control that will be edited
    #: rather than obeyed. It now drives the list explicitly: when the regime IS required, a row without it is RED.
    check("a sized row that omits its REGIME reads RED once the regime is required (a win without its regime is a win on paper)",
          undeclared_sizes(regime_missing, [*fields, "tier"], min_version)[0] != [], True)
    check(
        "a row drawn under the data-region contract that states its size is SILENT (the rule refuses no honest row)",
        undeclared_sizes(sized_ok, fields, min_version) == ([], 1),
        undeclared_sizes(sized_ok, fields, min_version),
    )
    sized_bad = {("scripts/b.py", "d2"): [{"verdict": "APPROVE", "review_prompt_version": min_version,
                                           "prompt_tokens": 606, "tier": "deep", "scope": "file"}]}
    check(
        "a sized row that OMITS a declared field reads RED - the writer cannot quietly drop the size again (BUG-492)",
        undeclared_sizes(sized_bad, fields, min_version)[0] != []
        and undeclared_sizes(sized_bad, fields, min_version)[1] == 1,
        undeclared_sizes(sized_bad, fields, min_version),
    )
    pre_fix = {("scripts/c.py", "d3"): [{"verdict": "APPROVE", "max_tokens": 4000}]}
    check(
        "a row drawn BEFORE the contract is the declared pre-fix split and is NOT asked for a field invented later "
        "(D-3509/D-3516)",
        undeclared_sizes(pre_fix, fields, min_version) == ([], 0),
        undeclared_sizes(pre_fix, fields, min_version),
    )
    try:
        size_contract({k: v for k, v in cfg.items() if k != DATA_REGION_KEY})
        size_refused = False
    except SystemExit:
        size_refused = True
    check(
        "an ABSENT data_region declaration REFUSES the rail instead of asking every row for nothing "
        "(a population of zero is the defect, not a pass)",
        size_refused,
        "SystemExit" if size_refused else "no refuse",
    )

    # ── D-3512 CONTROL MATRIX (6 cases, deterministic, no model, no network) ────────────────────────────────────
    #: Cases 1 and 3 are the two that matter: 1 proves the route cannot LOOSEN the rail for a file nobody diffed,
    #: and 3 proves a verdict cannot MIGRATE to different bytes. Without them this change is a loosening with a
    #: design document; with them it is a control.
    over = 152966
    cap = 100000
    pol = {"terminal": ["REJECT"], "budget_field": "max_tokens", "abstention": ["INSUFFICIENT", "TRUNCATED"]}
    acked_none: set = set()
    file_approve = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "aaaa"}]
    scope_ok = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": False}
    div_approve = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]

    # 1 - an over-cap file with a FILE approve but NO diff declared is still refused (today's behaviour, preserved)
    check("D-3512 case 1: an over-cap file with only a whole-file APPROVE stays 'oversized'",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, file_approve, pol, acked_none, 4000) == "oversized",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, file_approve, pol, acked_none, 4000))

    # 2 - the same file with a MATCHING diff APPROVE certifies
    check("D-3512 case 2: a matching diff APPROVE on an over-cap file certifies 'ok'",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=scope_ok) == "ok",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=scope_ok))

    # 3 - a verdict about OTHER bytes must not migrate (simulated restage)
    stale = {"present": True, "digest": "cccc", "size": 4529, "diff_cap": 60000, "forbidden": False}
    check("D-3512 case 3: a diff APPROVE on a STALE digest is 'oversized' (a verdict cannot migrate)",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=stale) == "oversized",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=stale))

    # 4 - a diff REJECT is terminal on those bytes: contested, exactly as a file REJECT would be (BUG-1199 intact)
    both = [{"verdict": "REJECT", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"},
            {"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3512 case 4: a diff REJECT plus a diff APPROVE is 'contested' (BUG-1199 unchanged)",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, both, pol, acked_none, 4000,
                  scope=scope_ok) == "contested",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, both, pol, acked_none, 4000, scope=scope_ok))

    # 5 - a diff APPROVE under the declared budget is refused by the SAME clause as a file one (not a weaker rule)
    cheap = [{"verdict": "APPROVE", "max_tokens": 2000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3512 case 5: a diff APPROVE at 2000 under budget 4000 is 'under_budget' (same clause as a file draw)",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, cheap, pol, acked_none, 4000,
                  scope=scope_ok) == "under_budget",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, cheap, pol, acked_none, 4000, scope=scope_ok))

    # 6 - the diff's OWN cap, which is a property of the reviewer and not of the file
    big = {"present": True, "digest": "bbbb", "size": 61000, "diff_cap": 60000, "forbidden": False}
    check("D-3512 case 6: a 61,000-char diff is 'diff_oversized' (the diff carries its own cap)",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000,
                  scope=big) == "diff_oversized",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=big))

    # 7 - CLAUSE A AS A CONTROL, not a comment: the route may not review its own loosening
    for self_path in (cfg.get(DIFF_SCOPE_KEY) or {}).get("never_self_review") or []:
        forb = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": True}
        check("D-3512 clause A fires for " + self_path + " (diff scope refused on the gate's own files)",
              certify(self_path, "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=forb) == "diff_forbidden",
              certify(self_path, "aaaa", over, cap, div_approve, pol, acked_none, 4000, scope=forb))

    # 8 - an absent scope reproduces the pre-D-3512 answer exactly (the change cannot alter the old path)
    check("D-3512: scope=None on an over-cap file is still 'oversized' (the old path is untouched)",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000) == "oversized",
          certify("pipeline/stage4_merge.py", "aaaa", over, cap, div_approve, pol, acked_none, 4000))

    # 9-12 - D-3514/BUG-1498: a DECLARED file UNDER the cap is reviewed by its change, and the declaration is what
    # licenses it. Control 10 is the load-bearing one: identical size, identical draws, no declaration -> refused.
    # Without it, control 9 would only prove that an under-cap file can be certified at all.
    small = cap - 1000
    declared_ok = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": False,
                   "declared_why": "BUG-1498: control fixture"}
    check("D-3514 case 9: an UNDER-cap DECLARED file with a matching diff APPROVE is 'ok'",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=declared_ok) == "ok",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=declared_ok))
    no_decl = [{"verdict": "APPROVE", "max_tokens": 4000, "sha256_16": "bbbb", "scope": "diff"}]
    check("D-3514 case 10: the SAME under-cap file with the SAME diff APPROVE but NO declaration refuses "
          "(the declaration licenses the route, not the size)",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, no_decl, pol, acked_none, 4000) != "ok",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, no_decl, pol, acked_none, 4000))
    empty_diff = {"present": False, "digest": "", "size": 0, "diff_cap": 60000, "forbidden": False,
                  "declared_why": "BUG-1498: control fixture"}
    check("D-3514 case 11: a DECLARED file with an EMPTY staged diff refuses (no diff means no verdict)",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=empty_diff) != "ok",
          certify("pipeline/stage6_commit.py", "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                  scope=empty_diff))
    for self_path in (cfg.get(DIFF_SCOPE_KEY) or {}).get("never_self_review") or []:
        forb_small = {"present": True, "digest": "bbbb", "size": 4529, "diff_cap": 60000, "forbidden": True,
                      "declared_why": "control"}
        check("D-3514 case 12: clause A still fires on the gate's own files at ANY size (" + self_path + ")",
              certify(self_path, "aaaa", small, cap, div_approve, pol, acked_none, 4000,
                      scope=forb_small) == "diff_forbidden",
              certify(self_path, "aaaa", small, cap, div_approve, pol, acked_none, 4000, scope=forb_small))

    #: BUG-1503/T-430 — THE KIND SPLIT, in BOTH directions plus the hole that would make it an exemption rather than a
    #: certification. Fixtures are PURE (a hand-built config), so the refusal can be SEEN rather than assumed.
    split_cfg = {
        CERTIFICATION_KEY: {
            "kinds": {
                "declaration": {
                    "instrument": "declaration_rails",
                    "paths": ["config/*.yaml"],
                    "rail_commands": ["python3 scripts/check_declaration_consumers.py --staged"],
                },
                "code": {"instrument": SEAT_INSTRUMENT, "paths": []},
            }
        }
    }
    boundary_ok = ["python3 scripts/check_declaration_consumers.py --staged"]
    check("SPLIT: a declaration is certified by the declaration rails, not the seat",
          certifier_for("config/domain_anchors.yaml", split_cfg) == "declaration_rails", "declaration_rails")
    check("SPLIT: a module is still the SEAT question (the split did not touch code)",
          certifier_for("scripts/task_register.py", split_cfg) == SEAT_INSTRUMENT, SEAT_INSTRUMENT)
    check("SPLIT: an UNKNOWN kind falls back to the seat (fail closed, never a free exemption)",
          certifier_for("pipeline/weird.bin", {"nonesuch": True}) == SEAT_INSTRUMENT, SEAT_INSTRUMENT)
    check("SPLIT: a well-formed split raises no fault",
          certification_faults(split_cfg, boundary_ok) == [], [])
    hole_cfg = {
        CERTIFICATION_KEY: {
            "kinds": {
                "declaration": {
                    "instrument": "declaration_rails",
                    "paths": ["config/*.yaml"],
                    "rail_commands": ["python3 scripts/check_nobody_invokes_this.py --staged"],
                }
            }
        }
    }
    check("SPLIT: an instrument the commit boundary does NOT run is REFUSED (the exemption-as-hole test)",
          bool(certification_faults(hole_cfg, boundary_ok)), True)
    nameless_cfg = {CERTIFICATION_KEY: {"kinds": {"declaration": {"instrument": "declaration_rails",
                                                                  "paths": ["config/*.yaml"]}}}}
    check("SPLIT: an instrument that names no rail is a NAME, not an instrument (BUG-540)",
          bool(certification_faults(nameless_cfg, boundary_ok)), True)
    pathless_cfg = {CERTIFICATION_KEY: {"kinds": {"declaration": {"instrument": "declaration_rails",
                                                                  "paths": [],
                                                                  "rail_commands": boundary_ok}}}}
    check("SPLIT: a kind that names no paths certifies nothing while reading as a split",
          bool(certification_faults(pathless_cfg, boundary_ok)), True)

    #: THE BYPASS (D-3514 clause A), in BOTH directions. A split that can take a PROGRAM off the seat is not a split,
    #: it is an exemption - and the fixture is the exact YAML that would have done it, which every other test in this
    #: block passes. The quiet arm matters as much as the loud one: a guard that reds on the lawful split would be a
    #: rail nobody can satisfy (BUG-540), and this repository has refused two of those in one day.
    bypass_cfg = {
        CERTIFICATION_KEY: {
            "code_suffixes": [".py"],
            "kinds": {
                "bypass": {
                    "instrument": "declaration_rails",
                    "paths": ["scripts/*.py"],
                    "rail_commands": ["python3 scripts/check_declaration_consumers.py --staged"],
                },
                "code": {"instrument": SEAT_INSTRUMENT, "paths": []},
            },
        }
    }
    check("SPLIT: a kind that claims a PROGRAM is REFUSED (a config edit may not stop a module being read)",
          bool(seat_bypass_faults(bypass_cfg, ["scripts/task_register.py"])), True)
    check("SPLIT: the lawful split raises no bypass fault on the same module (the quiet arm)",
          seat_bypass_faults({CERTIFICATION_KEY: {"code_suffixes": [".py"], "kinds": split_cfg[CERTIFICATION_KEY]["kinds"]}},
                             ["scripts/task_register.py", "config/domain_anchors.yaml"]) == [], [])
    check("SPLIT: a split that never says what a PROGRAM is cannot show it leaves programs alone",
          bool(seat_bypass_faults(split_cfg, ["config/domain_anchors.yaml"])), True)

    #: T-436 — THE WIDENING COMPARATOR, asked of the PURE core only: the I/O wrapper reads the repository, so a fixture
    #: cannot stand in for it and pretending otherwise would be a control that tests nothing. Three arms: a rise is
    #: seen, a FALL is quiet (a repair must never be punished - BUG-540), and a DELETED limit is a rise to infinity.
    staged_limits = {"tiers": {"deep": {"max_tokens": 8000, "max_source_chars": 100000}}, "diff_scope": {"diff_cap_chars": 60000}}
    head_limits = {"tiers": {"deep": {"max_tokens": 4000, "max_source_chars": 100000}}, "diff_scope": {"diff_cap_chars": 60000}}
    rises = widened("cfg", numeric_leaves(staged_limits), numeric_leaves(head_limits))
    check("WIDEN: a limit that ROSE is a fault", len(rises) == 1 and "max_tokens: 4000 -> 8000" in rises[0], True)
    check("WIDEN: a limit that FELL is quiet (a repair is never punished)",
          widened("cfg", numeric_leaves(head_limits), numeric_leaves(staged_limits)) == [], [])
    check("WIDEN: a limit that VANISHED is a rise to infinity, not a clean diff",
          any("ABSENT" in r for r in widened("cfg", numeric_leaves({"a": 1}), numeric_leaves({"a": 1, "b": 2}))), True)
    check("WIDEN: a BOOLEAN is not a number (a flag flipped off is not a narrowing)",
          numeric_leaves({"flag": True, "n": 3}) == {"n": 3}, True)
    check("WIDEN: a rise with NO minted record is REFUSED (the silent-diff arm)",
          len(licence_for(rises, set())[0]) == 1, True)
    check("WIDEN: a rise WITH a newly minted record is AUTHORISED (the authored-act arm)",
          licence_for(rises, {"D-9999"}) == ([], list(rises)), True)
    check("WIDEN: nothing rising is never a licence question", licence_for([], {"D-9999"}) == ([], []), True)

    #: BUG-1505 — THE BLIND SIDE. Measured on four degenerate inputs before the fix: 3 of 4 answered CLEAN. The four are
    #: now controls, because a guard's degenerate branch is where it quietly becomes a comment, and the only defence is
    #: a control that watches the branch itself. The two "no subject" arms stay LOUD-FREE on purpose: they are the only
    #: two inputs where "clean" is TRUE, and refusing them would make the rail answer a question nobody asked.
    real_blob, real_has = git_blob, git_has
    head_ok = "tiers:\n  deep:\n    max_tokens: 4000\n"
    staged_big = "tiers:\n  deep:\n    max_tokens: 99000\n"
    cases = {
        "INDEX unreadable": (lambda p_, r: "" if r == "" else head_ok, True, True),
        "HEAD unreadable": (lambda p_, r: "" if r != "" else head_ok, True, True),
        "staged UNPARSEABLE": (lambda p_, r: "tiers: [oops\n" if r == "" else head_ok, True, True),
        "raise, both readable": (lambda p_, r: staged_big if r == "" else head_ok, True, True),
        "not in the INDEX at all": (None, False, False),
        "not in HEAD at all (new file)": (None, True, False),
    }
    for label, (blob, has_index, has_head) in cases.items():
        if blob is not None:
            globals()["git_blob"] = blob
        globals()["git_has"] = lambda p_, r, hi=has_index, hh=has_head: (hi if r == "" else hh)
        out = widening_faults({})
        quiet_expected = label.startswith("not in")
        check(
            "BLIND: " + label + (" is QUIET (nothing to compare)" if quiet_expected else " is LOUD, never clean"),
            (out == []) if quiet_expected else bool(out),
            out,
        )
    globals()["git_blob"], globals()["git_has"] = real_blob, real_has

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--staged", action="store_true", help="the commit-boundary reading (staged deep-tier files)"
    )
    ap.add_argument(
        "--census",
        action="store_true",
        help="T-320: the WHOLE declared-writer set vs the cap (catches an uncommittable writer nobody staged)",
    )
    ap.add_argument("--selftest", action="store_true", help="known-answer controls, no git, no LLM")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if args.census:
        return check_census()
    if not args.staged:
        ap.error("one of --staged, --census or --selftest is required")
    return check_staged()


if __name__ == "__main__":
    sys.exit(main())
