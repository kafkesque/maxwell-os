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


#: WHAT THE REVIEWER HAD IN FRONT OF IT WHEN IT DECIDED (BUG-1712 limb b). A closed vocabulary, because a mode that
#: is not one of these four is a mode nobody can discount. The first TWO are ADMISSIBLE and the last two are REFUSED,
#: and the separation is declared here rather than implied by a comparison against the word "steered" (BUG-1713: a
#: refusal added later would otherwise have been read as an admissibility by every `== "steered"` test in the file).
#: `unprovenanced` is not a kind of steering - it is the state in which the rail CANNOT TELL, which is why it is
#: named after the missing evidence rather than after a conclusion about the author's intent.
CONTEXT_MODES = ("cold", "diff", "steered", "unprovenanced")
ADMISSIBLE_CONTEXTS = ("cold", "diff")


def context_reading(draws: list[dict], diff_digests: set[str]) -> tuple[str, list[str]]:
    """Classify the review CONTEXT an approving draw was reached under: 'cold' | 'diff' | 'steered' (+ faults).

    THE DISTINCTION, and why it is structural rather than a size threshold. `--context-file` puts text in front of
    the reviewer, and the gate's own note says an unrecorded context "can only make a verdict EASIER to reach" — so a
    context is a claim about the artefact and a reader must be able to discount it. MEASURED 2026-11-23 (BUG-1712):
    two 62 KB files ABSTAINED cold and were APPROVED on the SAME digests once handed their staged diff. That fixes a
    badly-posed question only if the text handed over CONTAINS NO CLAIM the reviewer could not check against the
    file itself:

      * `cold`    - nothing was supplied. The strongest instrument, and the only one that needs no clause.
      * `diff`    - every supplied context digest is the STAGED DIFF of this very file. The context POINTS at the
                    change; a reviewer can verify every line of it against the bytes it is judging, so the
                    specification adds no proposition to the review.
      * `steered` - anything else (a rationale, a design note, a spec, a diff of some OTHER path, or a diff taken
                    before the bytes changed). Refused: an APPROVE reached with an argument in front of the model is
                    an APPROVE of the argument.

    WHY A THRESHOLD WAS REFUSED: a size or token cut-off ("cold required below N bytes") can only be derived from the
    handful of draws available today, which is a ceiling chosen to fit a measurement - the thing D-3295 refuses one
    field over. Whether a context ARGUES is a property of the text, not of the file, and it is decidable exactly.

    THE KEY IT READS IS THE KEY THE JOURNAL WRITES (BUG-1713, measured on the first live use of this rule). The first
    version of this function read `context_files` - the name the GATE's own receipt uses - while the VERDICT JOURNAL
    is written by scripts/r5_code_review.py, which records `context_inputs`. No row in 1,554 carried the key this
    function asked for, so every draw, including three taken WITH a diff in front of the model, read `cold`: the rule
    was INERT and silent, and its eight controls passed because they synthesised the key the reader expected rather
    than the key the writer emits. A control that tests the function and not the WIRE is a control of nothing. The
    same row also carried no digest, so even the right name was undecidable; both are recorded now.

    ORIGIN, and its fail-closed default. A draw carries the harness's OWN inputs too (the rendered evidence, the
    derived contracts, and the whole file riding along at diff scope), and those are never arguments - if they were
    counted, every draw would read `steered` and the rule would refuse everything. So the reader takes the AUTHOR's
    inputs only, and reads an input that does not declare its origin as the AUTHOR's: a harness input misread costs a
    re-draw, while an argument misread as harness noise costs the guarantee.

    Args:
        draws: the journal rows for this file+digest, in draw order.
        diff_digests: the digest(s) of this file's STAGED DIFF, in the spellings a context file can legitimately
            have (raw, and with the trailing newline a shell redirection may or may not add).

    Returns:
        (mode, faults). The mode is the BEST context any APPROVING draw was reached under, because one cold APPROVE
        carries the file on its own; `steered` is returned only when EVERY approval was steered, which is the case the
        rail refuses.
    """
    faults: list[str] = []
    approvals: list[dict] = [d for d in draws if str(d.get("verdict")) == "APPROVE"]
    if not approvals:
        return "cold", faults  # no approval at all is `certify`'s finding, never this function's
    seen: list[str] = []
    for draw in approvals:
        supplied = [c for c in (draw.get("context_inputs") or []) if isinstance(c, dict)]
        files = [c for c in supplied if str(c.get("origin") or "") != "gate"]
        if not files:
            seen.append("cold")
            continue
        digests = {str(c.get("sha256_16") or "") for c in files}
        if "" in digests:  # a row written before the digest was recorded FOR THIS FIELD cannot be classified
            seen.append("unprovenanced")
            faults.append(
                str(draw.get("file") or "?") + "@" + str(draw.get("sha256_16") or "?") + ": the reviewer was given "
                + str(len(files)) + " context input(s) and the row records no digest for "
                + str(sum(1 for d in digests if not d)) + " of them (" + ", ".join(sorted(d for d in digests if d))
                + ") - what it was shown cannot be checked, so this approval cannot carry a commit"
            )
            continue
        if digests <= diff_digests:
            seen.append("diff")
            continue
        seen.append("steered")
        faults.append(
            str(draw.get("file") or "?") + "@" + str(draw.get("sha256_16") or "?") + ": the reviewer was given "
            + str(len(files)) + " context file(s) whose digest(s) are NOT this file's staged diff ("
            + ", ".join(sorted(digests)) + ") - a context may POINT at the change, never argue for it"
        )
    for mode in CONTEXT_MODES:  # the declared order is the preference order, so it cannot drift from the vocabulary
        if mode in seen:
            return mode, ([] if mode in ADMISSIBLE_CONTEXTS else faults)
    return "steered", faults


def staged_diff_digests(rel: str) -> set[str]:
    """The digest(s) of THIS path's staged diff - what a `diff` context must equal to the byte.

    Two spellings, one reason: a context file is usually produced by `git diff --cached -- <path> > ctx.patch`, and
    whether the saved bytes carry a final newline is a property of the shell, not of the claim. Offering both is the
    smallest tolerance that still refuses every context that is not the diff itself.
    """
    proc = subprocess.run(["git", "diff", "--cached", "--", rel], capture_output=True)
    if proc.returncode != 0:
        raise SystemExit("FAIL-CLOSED: git diff --cached -- " + rel + " failed: " + (proc.stderr or b"").decode("utf-8", "replace").strip())
    raw: bytes = proc.stdout
    return {digest16(raw), digest16(raw.rstrip())} if raw.strip() else set()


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


def sampling_contract(cfg: dict) -> tuple[float, str, str, str]:
    """The SEAT's declared sampling contract: (temperature, transport, function, reviewer_script).

    FAIL-CLOSED on every limb (BUG-1364/D-3571). A seat whose sampling contract is undeclared is a seat nobody can
    re-certify: the published accuracy, the abstention rate and the truncation budget were all measured under SOME
    sampling, and a boundary that samples differently from the bench is a boundary the bench does not describe. The
    declaration is refused rather than defaulted, because a defaulted 0.0 is indistinguishable from a deliberate one
    at exactly the moment the difference matters.
    """
    policy = cfg.get("draw_policy")
    if not isinstance(policy, dict):
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#draw_policy is not declared, so this rail cannot say what"
            " sampling the seat is certified under (BUG-1364)"
        )
    block = policy.get("sampling")
    if not isinstance(block, dict):
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#draw_policy.sampling is not declared. The seat is DEPLOYED at"
            " whatever its transport sends and CERTIFIED at whatever the bench sent; while that pair is undeclared"
            " nothing can compare them, and 0.0 is currently hardcoded inside the transport (BUG-1364/D-3571)"
        )
    value = block.get("temperature")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#draw_policy.sampling.temperature must be a number, read "
            + repr(value)
        )
    transport = str(block.get("transport") or "").strip()
    function = str(block.get("function") or "").strip()
    reviewer = str(block.get("reviewer") or "").strip()
    if not transport or not function or not reviewer:
        raise SystemExit(
            "FAIL-CLOSED: config/r5_review_gate.yaml#draw_policy.sampling must name a transport, a function and the"
            " reviewer script that imports it - a contract with no site is a comment (read transport="
            + repr(transport) + ", function=" + repr(function) + ", reviewer=" + repr(reviewer) + ")"
        )
    return float(value), transport, function, reviewer


def sampling_faults(cfg: dict, root: Path | None = None) -> list[str]:
    """The declared sampling contract vs the bytes that actually send it. Returns the faults, empty when agreed.

    THREE ASSERTIONS, and each closes a real way the two can drift apart:

      (1) the declared transport CONTAINS the declared value as a literal, so the deployment is the one the bench
          describes. A value that drifted inside the transport would leave every past accuracy reading describing a
          seat that no longer exists.
      (2) the reviewer IMPORTS its callable from the declared module, which is the C21 limb: a second copy of the
          request shape with its own temperature is one import line away, and nothing else in the tree would notice.
      (3) neither check may pass on an EMPTY subject - an unreadable transport or a reviewer with no import line is
          a broken census, not a green one (BUG-1596's class, caught here before it could repeat).

    Args:
        cfg: the parsed config (the declared contract lives in `draw_policy.sampling`).
        root: the tree to read; the live repo unless a control hands in a fixture tree.
    """
    base = REPO if root is None else Path(root)
    temperature, transport, function, reviewer = sampling_contract(cfg)
    faults: list[str] = []
    want = '"temperature": ' + repr(float(temperature))
    try:
        sent = (base / transport).read_text(encoding="utf-8")
    except OSError as exc:
        return [f"the declared transport {transport} is unreadable ({exc}), so the seat's sampling cannot be verified"]
    if want not in sent:
        faults.append(
            f"{transport} does not send the DECLARED sampling contract: expected the literal `{want}` and did not"
            " find it - the seat is deployed at a temperature the declaration does not name (BUG-1364)"
        )
    try:
        reviewer_text = (base / reviewer).read_text(encoding="utf-8")
    except OSError as exc:
        return faults + [f"the declared reviewer {reviewer} is unreadable ({exc})"]
    stem = Path(transport).stem
    imports = [
        line.strip()
        for line in reviewer_text.splitlines()
        if line.strip().startswith("from " + stem + " import") or line.strip().startswith("import " + stem)
    ]
    if not imports:
        faults.append(
            f"{reviewer} does not import from {stem}, so the transport this rail verifies is NOT the one the seat"
            f" calls - a second copy of the request shape would carry its own temperature (C21, BUG-1364)"
        )
    elif not any(function in line for line in imports):
        faults.append(
            f"{reviewer} imports from {stem} but not `{function}`: {imports[0]} - the declared callable is not the"
            " one the seat makes (BUG-1364)"
        )
    return faults


def report_sampling_contract(cfg: dict) -> int:
    """Print the sampling-contract verdict (BUG-1364/D-3571). Returns 0 or 1; reads two declared files, no model."""
    temperature, transport, function, reviewer = sampling_contract(cfg)
    faults = sampling_faults(cfg)
    if faults:
        print("FAIL sampling contract (BUG-1364/D-3571): the seat is not sampled the way it was certified:")
        for fault in faults:
            print("  - " + fault)
        return 1
    print(
        "  ok sampling contract: the seat is certified and deployed at temperature "
        + repr(float(temperature))
        + ", sent by " + transport + "#" + function + ", and " + reviewer + " imports THAT transport"
    )
    return 0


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
    #: BUG-1364/D-3571: a THIRD independent question with its own verdict - is the seat sampled the way it was
    #: CERTIFIED? Reported beside the other two so a caller cannot read one green line as an answer to all three,
    #: and folded into this rc because a boundary that samples differently from its bench is a boundary the bench
    #: does not describe (the seat's false_approve ceiling has ZERO margin).
    size_rc = report_sampling_contract(cfg) or size_rc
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
    #: BUG-1712 limb (b): the three modes, counted so the green line can state WHICH instrument certified the commit.
    context_tally: dict[str, int] = {mode: 0 for mode in CONTEXT_MODES}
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
        #: BUG-1712 limb (b): the receipt ALREADY records what the reviewer was shown and this rail read none of it, so
        #: a verdict reached with the author's own specification in front of the model counted exactly like a cold one.
        #: A steering field nobody consumes is a discount nobody can take.
        #: BUG-1713 (measured on the rule's FIRST live use): it read the key `context_files`, which is the GATE
        #: receipt's name; the verdict journal writes `context_inputs`. Every draw therefore read `cold` - the rule was
        #: inert - so the read now uses the journal's own key, takes only the AUTHOR's inputs (`origin`), and refuses
        #: an approval whose context carries no digest rather than treating "cannot tell" as "nothing was supplied".
        #: The question is asked only of an APPROVED file, because that is the only case where the context could have
        #: bought the verdict; and the git call is made only when a draw actually carries a context, so a cold commit
        #: pays nothing for the rule.
        if verdict == "ok":
            has_context: bool = any(
                c for d in counted for c in (d.get("context_inputs") or [])
                if isinstance(c, dict) and str(c.get("origin") or "") != "gate"
            )
            mode, ctx_faults = context_reading(counted, staged_diff_digests(rel) if has_context else set())
            context_tally[mode] += 1
            if mode not in ADMISSIBLE_CONTEXTS:
                problems.append((rel, digest, mode + "_context" if mode == "steered" else "context_unprovenanced",
                                 len(counted), " | ".join(ctx_faults)))
                continue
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
            elif verdict == "steered_context":
                print(
                    "  - " + rel + "  STEERED CONTEXT @sha256_16=" + digest + ": every APPROVE for these bytes was"
                    " reached with text in front of the reviewer that is NOT this file's staged diff"
                    + (("  -> " + declared_why) if declared_why else "")
                )
                print(
                    "    -> a context may POINT at the change and may never ARGUE for it (BUG-1712 limb b). Re-take"
                    " the review COLD (python3 scripts/r5_review_gate.py --file " + rel + "), or with the staged diff"
                    " itself as the only context: `git diff --cached -- " + rel + " > /tmp/ctx.patch` then add"
                    " `--context-file /tmp/ctx.patch`. A rationale, a spec or a design note cannot certify a commit."
                )
            elif verdict == "context_unprovenanced":
                print(
                    "  - " + rel + "  CONTEXT UNPROVENANCED @sha256_16=" + digest + ": the approving draw records"
                    " context input(s) and NO digest for at least one of them, so what the reviewer was shown cannot"
                    " be checked against the staged change (BUG-1713). Neither admissible nor refusable on the"
                    " evidence - so it is refused."
                )
                print(
                    "    -> re-take the review: python3 scripts/r5_review_gate.py --file " + rel + " --context-file"
                    " <the staged diff>. Rows written before 2026-11-23 cannot say what was in front of the model;"
                    " that is a reason to draw again, never to read silence as a clean instrument."
                )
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
        + " [shrink-only debt]"
        + (
            ""
            if context_tally["cold"] == checked
            else (
                "; review context: "
                + ", ".join(mode + "=" + str(context_tally[mode]) for mode in CONTEXT_MODES if context_tally[mode])
                + " (a diff-pointer context is recorded with its digests in the verdict journal)"
            )
        )
        + ")"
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
    """The rail's known-answer controls, which now live in their own module (T-463).

    Delegated rather than duplicated: the controls are 706 lines and 38% of this file, and this rail sits under a
    whole-file review cap it can never be diff-reviewed against (`diff_scope.never_self_review`), so its size is a
    correctness property. The flag stays HERE because the justfile, config/capability_registry.yaml and several
    decisions address it by this path and this name - moving the entry point would be a wider change than the move.
    The late import is deliberate: the controls module imports THIS module, so importing it at module level would be
    a cycle.
    """
    # Run as a script, sys.path[0] is scripts/, not the repo root, so the dotted import below needs REPO on the path.
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from scripts.check_r5_verdicts_controls import (
        selftest as _controls,  # noqa: PLC0415 - cycle, see above
    )

    #: HAND IN THIS MODULE, not its dotted name. Under `python3 scripts/check_r5_verdicts.py --selftest` this file IS
    #: `__main__`, so a dotted import inside the controls would build a SECOND, DISTINCT copy of the rail and certify
    #: that copy instead of the one running (MEASURED: two module objects, two ids). Passing `sys.modules[__name__]`
    #: makes the subject under test the object that actually executes, in both entry points.
    return _controls(rail_module=sys.modules[__name__])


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
