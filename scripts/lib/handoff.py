#!/usr/bin/env python3
"""handoff.py - content-addressed stage handoffs: a receipt binds a claim to BYTES, never to a path (D-403).

WHY (RC-2/BUG-376). A stage that declares an input path cannot prove which bytes it consumed, so a producer
that rewrites that path later invalidates every downstream claim while nothing fails. A handoff is therefore a
RECEIPT: output digest, size, mutability, code_sha and stamp, taken at run time. verify compares bytes.

Sealing copies an immutable artifact's bytes into a content-addressed blob store, so a rewrite destroys the
claim but NOT the verified image (BUG-376's actual loss).

ONE FACT, ONE HOME (C12): mutability is READ from config/artifact_ownership.yaml when that config declares it.
This module never re-declares it.

CLI: --backfill (receipts + seals) | --rebaseline (the D-2971 act) | --seal-revisions (materialise declared
SUPERSEDED revisions) | --selftest (known-answer controls)
Exit: 0 ok | 1 DRIFT | 2 owner-owed (BUG-457 tri-state convention).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import yaml
from lib import write_guard  # noqa: E402 - the ONE home of governed-write receipts (C12)

from pipeline.io_guard import safe_write  # noqa: E402 - the repo's ONE atomic-write helper (C6)

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "config" / "handoffs.yaml"
OWNERSHIP = REPO / "config" / "artifact_ownership.yaml"
SCHEMA_VERSION = "1.0"


def sha256_file(path: Path) -> str:
    """Full sha256 of a file's bytes (no truncation: a receipt IS the whole claim)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_bytes(data: bytes) -> str:
    """sha256 of bytes in memory: a locator is verified by CONTENT, never by the name it was written under."""
    return hashlib.sha256(data).hexdigest()


def git_bytes(commit: str, path: str) -> bytes | None:
    """The bytes of one path at one commit, from the git object store; None when not retrievable.

    git is itself a content-addressed store, so a revision that was COMMITTED survives an in-place rewrite of
    the working tree. That is why a superseded revision is still verifiable rather than merely quotable: the
    digest is re-derived from bytes the store still holds (BUG-488).
    """
    try:
        r = subprocess.run(["git", "show", commit + ":" + path], cwd=REPO, capture_output=True)
    except OSError:
        return None
    if r.returncode != 0:
        return None
    return r.stdout


def code_sha() -> str:
    """Identify the CODE that took the receipt, not just the data (R14): HEAD plus a dirty flag."""
    try:
        head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True,
                              text=True).stdout.strip() or "unknown"
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True,
                               text=True).stdout.strip()
        return head + ("+dirty" if dirty else "")
    except OSError as exc:
        return "no-git (" + exc.__class__.__name__ + ")"


def stamp() -> str:
    """UTC timestamp, second resolution (a receipt must be orderable across machines)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config() -> dict:
    """Read config/handoffs.yaml. Fail closed: an unreadable declaration is never a silent empty set (C16)."""
    if not CONFIG.exists():
        raise SystemExit("FAIL-CLOSED: config/handoffs.yaml is absent - a handoff mechanism with no "
                         "declaration decides nothing")
    return yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}


#: BUG-491: a CONTROL may not write into the RULER it calibrates. While this is set, every path this module
#: would append to resolves INSIDE the sandbox, so --selftest cannot put fixture receipts into the production
#: journal. Measured before the fix: 14 of the first 20 receipts in governance/HANDOFFS.jsonl were this
#: fixture (2 per health run), which inflated the population its floor is counted over - so the floor could
#: never fail. A guard that cannot fail is not a guard.
SANDBOX: Path | None = None


def journal_path() -> Path:
    """The append-only receipt journal (R-D410: appended, never edited); SANDBOXED during a control run."""
    if SANDBOX is not None:
        return SANDBOX / "HANDOFFS.selftest.jsonl"
    return REPO / str(config().get("journal"))


def blob_dir() -> Path:
    """The content-addressed blob store directory; SANDBOXED during a control run (BUG-491)."""
    if SANDBOX is not None:
        return SANDBOX / "blobs"
    return REPO / str(config().get("blob_dir"))


def ownership_class(path: str) -> str | None:
    """The mutability class for a path, READ from artifact_ownership.yaml when declared there (C12)."""
    if not OWNERSHIP.exists():
        return None
    arts = (yaml.safe_load(OWNERSHIP.read_text(encoding="utf-8")) or {}).get("artifacts") or {}
    spec = arts.get(path) or {}
    return str(spec.get("mutability") or "") or None


def declared_class(spec: dict, path: str) -> tuple[str, str]:
    """Return (mutability, source) for one path: the ownership registry wins over a local copy (one home)."""
    if str(spec.get("ownership_ref") or ""):
        return (ownership_class(path) or "undeclared"), "config/artifact_ownership.yaml"
    return str(spec.get("mutability") or "undeclared"), "config/handoffs.yaml"


def paths_of(spec: dict) -> list[dict]:
    """Every declared path of an artifact, normalised to {path, seal} dicts."""
    out: list[dict] = []
    for p in spec.get("paths") or []:
        if isinstance(p, str):
            out.append({"path": p, "seal": False})
        else:
            out.append({"path": str(p.get("path")), "seal": bool(p.get("seal"))})
    return out


APPEND_STATES: tuple[str, ...] = ("unchanged", "appended", "shortened", "rewritten")


def prefix_state(cur: bytes, rec: dict) -> tuple[str, str]:
    """Decide the append_only rule from BYTES: unchanged / appended / shortened / rewritten (BUG-540).

    THE RULE'S HOME IS HERE (D-2971). A receipt is a claim about bytes, so the four states a receipted region
    can be in are THIS module's subject. The function was written inside the rail that first needed it, and it
    MOVED when the re-baseline act gave it a second caller: the act must ask the identical question before it
    may move a baseline, and two implementations of one rule drift (D-274a). One home, two callers - the rail
    measures with it, the act refuses with it.

    D-3273 (BUG-1135): a length comparison may never assert a content consequence. `len(cur) < n` proves only
    that the live file is SHORTER than the receipted region - NOT that records were lost (a re-serialisation at
    a different width also shortens while losing nothing). That is why the state is `shortened`, not `truncated`:
    the record-loss question belongs where it can be answered, by a record-set comparison against the receipted
    bytes, never by this meter.

    The receipt carries the OLD file's LENGTH and the OLD file's sha256, so "the receipted bytes are a byte-PREFIX
    of the current bytes" is decided by hashing current[:receipted_length] and comparing THAT digest to the
    receipted one. No copy of the old file is needed: a digest and a length are enough, and this is exactly what
    D-403 means by a claim about bytes.

    WHY THIS REPLACED A BLOB COMPARISON. The first implementation compared the current prefix against a blob in
    the content-addressed store, so it could only ever run for a SEALED artifact. config/decisions.yaml declares
    seal: false ("the registry is append_only and textual, so a prefix check detects a rewrite without a copy") -
    a FALSE PREMISE, because the digest+length pair was never used for the check. MEASURED 2026-09-26: appending
    ONE newline to config/decisions.yaml - a legal append - was reported as "a cell was edited or the file was
    truncated". The rule could not say YES (BUG-492: a rule never seen to succeed is a comment) and its verdict
    MISATTRIBUTED the cause, because it cannot tell tampering from "the old bytes were never retained".
    """
    n = int(rec.get("bytes") or 0)
    want = str(rec.get("sha256") or "")
    if not want or n <= 0:
        return "rewritten", "the receipt carries no (bytes, sha256) pair, so the prefix rule cannot be evaluated"
    if len(cur) < n:
        return "shortened", ("the file is now " + str(len(cur)) + " bytes, SHORTER than the receipted " + str(n)
                             + " - the receipted region is no longer a byte-prefix, and whether records were "
                               "LOST is UNDECIDABLE from length alone (a re-serialisation at a different width "
                               "also shortens; D-3273: a length comparison may not assert a content consequence)")
    got = sha256_bytes(cur[:n])
    if got != want:
        return "rewritten", ("the first " + str(n) + " bytes hash to " + got[:16] + ", not the receipted "
                             + want[:16] + " - a byte inside the receipted region was edited in place")
    if len(cur) == n:
        return "unchanged", ""
    return "appended", ""


#: The fields a receipt MEASURES. `extra` may not carry one (D-2971): a receipt that can be told what it
#: measured is not a receipt, so a caller-supplied collision is a refusal rather than a silent overwrite (C16).
RECEIPT_MEASURED_KEYS: tuple[str, ...] = ("schema_version", "decided", "artifact", "path", "mutability",
                                          "mutability_source", "origin", "code_sha", "stamp", "present",
                                          "sha256", "bytes")


def receipt(artifact_id: str, spec: dict, path: str, origin: str, extra: dict | None = None) -> dict:
    """Take ONE receipt for one declared path and append it to the journal (crash-safe, C6).

    A path that does not exist is RECORDED as absent: a missing artifact is a fact about the world and it is
    the fact a downstream claim is usually wrong about.

    `extra` (D-2971) carries the SUPERSESSION a re-baseline must publish - what it replaced, the commits that
    moved it and the decision that ordered it - so the journal is the permanent record of the rewrite instead of
    a journal from which the rewrite has been wiped. It may not carry a measured field (see above).
    """
    collisions = sorted(set(extra or {}) & set(RECEIPT_MEASURED_KEYS))
    if collisions:
        raise ValueError("FAIL-CLOSED (handoff): extra carries the receipt's OWN measured field(s) "
                         + str(collisions) + " - a receipt that can be told what it measured is not a receipt "
                         "(C16/D-2971)")
    full = REPO / path
    mutability, mut_source = declared_class(spec, path)
    rec: dict = {"schema_version": SCHEMA_VERSION, "decided": "D-403", "artifact": artifact_id, "path": path,
                 "mutability": mutability, "mutability_source": mut_source, "origin": origin,
                 "code_sha": code_sha(), "stamp": stamp(), "present": full.exists()}
    if full.exists():
        rec["sha256"] = sha256_file(full)
        rec["bytes"] = full.stat().st_size
    rec.update(extra or {})  # D-2971: the supersession a re-baseline publishes (measured keys already refused)
    jp = journal_path()
    jp.parent.mkdir(parents=True, exist_ok=True)
    # The append is a read-modify-write, but the WRITE itself goes through the repo's ONE atomic-write
    # helper (C6/BUG-188), which loops on partial writes, fsyncs and REFUSES a byte count that does not
    # match - so a receipt can never land as a silently truncated journal line (D-3273/BUG-1135: a write
    # that is not verified is a claim, not a receipt).
    content = (jp.read_text(encoding="utf-8") if jp.exists() else "") + json.dumps(rec, sort_keys=True) + "\n"
    safe_write(jp, content)
    return rec


def _write_blob(digest: str, data: bytes) -> str:
    """Write bytes into the content-addressed store under the digest they hash to (crash-safe, C6).

    Content-addressed: the blob is NAMED by its digest, so sealing twice is idempotent and cannot collide.
    """
    dest = blob_dir() / (digest + ".bin")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        safe_write(dest, data)
    try:
        return str(dest.relative_to(REPO))
    except ValueError:  # a sandboxed control run writes outside the repo BY DESIGN (BUG-491)
        return str(dest)


def seal(path: str) -> str:
    """Copy an artifact's bytes into the content-addressed blob store; return the blob path, or 'absent'."""
    full = REPO / path
    if not full.exists():
        return "absent"
    return _write_blob(sha256_file(full), full.read_bytes())


def seal_revision(locator: dict) -> str:
    """Materialise ONE declared SUPERSEDED revision from the store its locator names; '' if absent.

    The locator is NOT trusted. The bytes are read from the named store, the digest is RE-DERIVED from them,
    and a disagreement RAISES rather than writing a blob whose name lies - because every later verification
    would then inherit the lie.
    """
    kind, _, ref = str(locator.get("bytes_at") or "").partition(":")
    declared = str(locator.get("digest") or "")
    if kind != "git":
        raise SystemExit("FAIL-CLOSED: bytes_at store " + repr(kind) + " has no reader - a revision locator "
                         "naming a store nothing can read is not a locator")
    data = git_bytes(ref, str(locator.get("path")))
    if data is None:
        return ""
    got = sha256_bytes(data)
    if got != declared:
        raise SystemExit("FAIL-CLOSED: " + ref + ":" + str(locator.get("path")) + " hashes to " + got[:16]
                         + ", declared " + declared[:16] + " - the locator does not describe those bytes")
    return _write_blob(declared, data)


def seal_revisions() -> int:
    """Seal every declared revision locator, so a superseded revision's verified image also survives."""
    locs = config().get("revision_locators") or []
    if not locs:
        print("ok handoff revisions: no revision locator declared (nothing to seal)")
        return 0
    for loc in locs:
        blob = seal_revision(loc)
        print("  revision " + str(loc.get("digest"))[:16] + " (" + str(loc.get("state")) + ") via "
              + str(loc.get("bytes_at")) + ": " + (blob or "ABSENT - the store does not hold those bytes"))
    print("ok handoff revisions: " + str(len(locs)) + " declared revision(s) resolved by re-derived bytes")
    return 0


def read_receipts() -> list[dict]:
    """Read the journal. A malformed line is a DEFECT, so it raises rather than being skipped (C16)."""
    jp = journal_path()
    if not jp.exists():
        return []
    out: list[dict] = []
    for i, line in enumerate(jp.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise SystemExit("FAIL-CLOSED: " + jp.name + " line " + str(i) + " is not JSON: " + str(exc)) from exc
    return out


def latest() -> dict[tuple[str, str], dict]:
    """The most recent receipt per (artifact, path): later receipts supersede earlier ones by design."""
    out: dict[tuple[str, str], dict] = {}
    for rec in read_receipts():
        out[(str(rec.get("artifact")), str(rec.get("path")))] = rec
    return out


# ----------------------------------------------------------------------------------------------------------
# THE RE-BASELINE ACT (D-2971/BUG-376): a receipt whose region was rewritten is re-cut WITH THE REWRITE NAMED.
#
# WHY THE ACT EXISTS. MEASURED 2026-10-12: verify_handoffs refused - "decisions_registry: config/decisions.yaml
# is declared append_only but its receipted bytes are not a prefix of the current bytes (rewritten)". Byte-exact
# bisect: commit d149809 (2026-10-10) edited one `state:` cell at line 573 AND inserted 52 lines (D-2905/D-2907/
# D-2908) at line 15,585; commit 3db009e (2026-10-12) re-serialised the whole registry. The rail was RIGHT and
# had no remedy that was not a quiet re-hash: --backfill re-cuts EVERY declared path (moving baselines nobody
# measured as broken) and remembers nothing. This act is the missing remedy, and its two refusals are what make
# it unusable as a laundry: it cannot run where the measured state is a legal append or an unchanged file, and
# where it does run it must publish the commits that moved the bytes and the decision that ordered them.
# ----------------------------------------------------------------------------------------------------------

DECISIONS_REGISTRY: Path = REPO / "config" / "decisions.yaml"
REBASELINE_ORIGIN: str = "rebaseline"

#: The fields a re-baseline publishes BESIDE the measured ones. Declared once and read twice (the act builds
#: its `extra` from the same shape the control asserts), because a key set typed in two places is the drift this
#: repo keeps re-finding (C12/D-274a).
REBASELINE_META_FIELDS: tuple[str, ...] = ("because", "supersedes_bytes_at", "supersedes_bytes",
                                          "supersedes_sha256", "rewrite_named", "reason")


def rebaseline_extra(old_sha: str, old_bytes: int, because: str, commits: list[str], where: str) -> dict:
    """The supersession a re-baseline publishes, in ONE place: what it replaced, by whom, on whose order.

    A re-baseline that published only a new digest would be a quiet re-hash (D-382/BUG-535): the journal would
    carry the new bytes and lose the fact that the old claim was ever broken. These fields ARE that fact, and
    `supersedes_bytes_at` is empty only when NO store re-derives the superseded bytes - the limit named rather
    than left to read as "the old bytes are gone and nobody said so" (D-403/BUG-488).
    """
    return {
        "because": str(because),
        "supersedes_bytes_at": str(where),
        "supersedes_bytes": int(old_bytes),
        "supersedes_sha256": str(old_sha),
        "rewrite_named": [str(c) for c in commits],
        "reason": "the receipted region was REWRITTEN IN PLACE (" + str(old_bytes) + " B at " + str(old_sha)[:16]
                  + "); re-baselined by " + str(because) + " so the rail re-arms on the new bytes - BUG-376",
    }


#: The CANARY subjects for the printed-remedy controls (BUG-1187/D-3298). Declared once, never typed into a
#: control body: a canary is a subject the declarations cannot carry, and it must be obviously not one.
REMEDY_CANARY_ARTIFACT: str = "no_such_declared_artifact"
REMEDY_CANARY_LICENCE: str = "D-0000"
#: The two scripts the printed obligation names, so the control can prove they still exist (a command naming a
#: script that was renamed is the same defect as one naming an artifact that was renamed).
REMEDY_REBASELINE_SCRIPT: str = "scripts/lib/handoff.py"
REMEDY_SEAL_SCRIPT: str = "scripts/verify_handoffs.py"


def decision_ids() -> set[str]:
    """The decision ids config/decisions.yaml declares - read from the ONE home, never re-declared (C12).

    A `--because` licence that cannot be checked is not a licence: if the registry is unreadable the act refuses
    rather than accepting an attribution it cannot verify (C16).
    """
    if not DECISIONS_REGISTRY.exists():
        raise SystemExit("FAIL-CLOSED (handoff): " + str(DECISIONS_REGISTRY.relative_to(REPO)) + " is absent - "
                         "the re-baseline licence (--because) names a decision record, and a licence that cannot "
                         "be checked is not one")
    doc = yaml.safe_load(DECISIONS_REGISTRY.read_text(encoding="utf-8")) or {}
    rows = doc.get("decisions") or []
    if not rows:
        raise SystemExit("FAIL-CLOSED (handoff): " + str(DECISIONS_REGISTRY.relative_to(REPO)) + " declares no "
                         "record, so no --because could ever be checked (C16)")
    return {str(r.get("id")) for r in rows if isinstance(r, dict)}


def superseded_bytes_at(digest: str, path: str, n: int) -> str:
    """Where a superseded digest re-derives, as 'git:<sha>' (EXACT) or 'git:<sha>#prefix' (retained); '' if none.

    WHY THIS EXISTS. A re-baseline that published only a digest would move the claim onto bytes nobody can
    recover: the journal would say "de3acd30 was replaced" while de3acd30 became unverifiable prose. So the act
    asks git - the store that OUTLIVES an in-place rewrite - whether the superseded bytes are still a revision
    of this path, and records WHERE they re-derive (D-403: a claim about bytes points at bytes; BUG-488: a
    superseded revision is still verifiable rather than quotable).

    EXACT BEATS PREFIX, AND THE TWO ARE DISTINGUISHED (MEASURED 2026-10-12 on this very receipt). config/
    decisions.yaml at commit 98471a36 IS those 979,096 bytes (sha256 de3acd30…), while the NEWER b5ce8ae merely
    RETAINS them as a prefix (1,067,237 B, same first 979,096). A newest-first search returns the weaker witness
    first, so the whole history is scanned and the EXACT revision WINS; a prefix-only answer is marked '#prefix'
    rather than left to read as an exact revision - a field that cannot say which claim it is making is the kind
    of ambiguity this repo files bugs about (the first applied receipt named b5ce8ae, which is TRUE; the erratum
    in governance/buglog.md names both).
    """
    if not digest or n <= 0:
        return ""
    try:
        proc = subprocess.run(["git", "log", "--format=%H", "--", path], cwd=REPO, capture_output=True, text=True)
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    prefix_hit = ""
    for sha in proc.stdout.split():
        data = git_bytes(sha, path)
        if data is None or len(data) < n:
            continue
        if sha256_bytes(data) == digest:
            return "git:" + sha  # EXACT: the strongest anchor, and the only one that is the revision itself
        if not prefix_hit and sha256_bytes(data[:n]) == digest:
            prefix_hit = "git:" + sha + "#prefix"
    return prefix_hit


def rebaseline_problems(rec: dict | None, cur: bytes, head: bytes | None, because: str, commits: list[str],
                        decisions: set[str]) -> list[str]:
    """Every reason this re-baseline may NOT proceed; [] means the act is licensed (fail-closed, C16).

    THE ONE STATE THAT LICENSES IT. A re-baseline moves the bytes the receipt is taken over, so it may run ONLY
    where the receipt has ALREADY been measured `rewritten` - the state the rail reports as a BUG-376 fault.
    A legal append is what a prefix receipt is FOR, so re-baselining one would move a baseline nobody measured
    as broken (D-2642: a rail is repaired, never re-recorded quiet); a SHORTER file has an UNDECIDABLE loss
    (D-3273: a length comparison may not assert a content consequence), so it is RESTORED, never re-baselined.
    Both refusals are the act's licence to exist: it cannot be reached where no defect was measured, and where
    it is reached it must name the rewrite and its owner.
    """
    problems: list[str] = []
    if rec is None:
        problems.append("there is no prior receipt for this path: a re-baseline SUPERSEDES a receipt, so it "
                        "cannot invent one - run --backfill for a first receipt (origin=backfill is honest "
                        "labelling) and re-baseline only a MEASURED rewrite")
    else:
        state, why = prefix_state(cur, rec)
        if state in ("unchanged", "appended"):
            problems.append("the receipted bytes are still a " + state.upper() + " of the live file, so nothing "
                            "was rewritten and there is nothing to re-baseline (" + why + ") - a baseline moved "
                            "where nobody measured a break is a quiet re-record (D-2642)")
        elif state == "shortened":
            problems.append("the live file is SHORTER than the receipted region (" + why + ") - loss is "
                            "UNDECIDABLE from length alone (D-3273), so it is RESTORED (reinstate the receipted "
                            "bytes from git and re-append the records the receipt does not cover), never "
                            "re-baselined")
    if not str(because or "").strip():
        problems.append("--because <D-id> is required: an in-place edit of an append_only artifact is a RULE, "
                        "and a rule with no home is a favour (C12/D-2655) - the act must be owned by a decision")
    elif str(because) not in decisions:
        problems.append("--because " + str(because) + " names no record in " + str(DECISIONS_REGISTRY.name)
                        + " - an act attributed to a decision that does not exist is an unattributable act")
    if not commits:
        problems.append("at least one --commit <sha> is required: a rewrite that is INVISIBLE to the receipt is "
                        "the whole defect (BUG-376), so the act publishes the commits that made it")
    if head is None:
        problems.append("this path has no bytes at git HEAD, so the live bytes are not a revision of it - a "
                        "receipt over bytes no declared store holds is the BUG-559 shape")
    elif sha256_bytes(cur) != sha256_bytes(head):
        problems.append("the live bytes are NOT the bytes of this path at git HEAD (uncommitted): COMMIT the "
                        "declared in-place edit first, because a receipt taken over a dirty worktree is "
                        "UNREVISIONED by the rail's own join rule (BUG-559) - so the two steps cannot be fused "
                        "into one invocation")
    return problems


def rebaseline(artifact: str, because: str, commits: list[str], apply: bool = False) -> int:
    """`--rebaseline <artifact>`: re-cut the receipt over the live bytes, NAMING what it supersedes (D-2971).

    THE DECLARED SEQUENCE (three obligations, and the third is automatic): (1) the in-place edit is COMMITTED;
    (2) the receipt is re-cut over the committed bytes, carrying the superseded digest, the commits that moved
    it and the decision that ordered it; (3) the rail RE-ARMS on the new region, so the next in-place edit is a
    fault again - which is the only way a rail that has fired stays worth having. Preview is the default.
    """
    cfg = config()
    spec = next((s for s in (cfg.get("artifacts") or []) if str(s.get("id")) == str(artifact)), None)
    if spec is None:
        raise SystemExit("FAIL-CLOSED (handoff): " + str(artifact) + " is not declared in config/handoffs.yaml"
                         "#artifacts - the act re-cuts a DECLARED receipt, because an undeclared path has no "
                         "mutability rule to preserve")
    paths = paths_of(spec)
    if len(paths) != 1:
        raise SystemExit("FAIL-CLOSED (handoff): " + str(artifact) + " declares " + str(len(paths)) + " path(s); "
                         "the act re-baselines ONE path at a time so the receipt it writes names exactly what it "
                         "moved - re-baselining several paths in one act would hide which region was rewritten")
    path = paths[0]["path"]
    full = REPO / path
    if not full.exists():
        raise SystemExit("FAIL-CLOSED (handoff): " + path + " does not exist - re-baselining an absent artifact "
                         "would append a claim about nothing")
    cur = full.read_bytes()
    rec = latest().get((str(artifact), path))
    problems = rebaseline_problems(rec, cur, git_bytes("HEAD", path), str(because), list(commits), decision_ids())
    if problems:
        raise SystemExit("FAIL-CLOSED (handoff): refusing to re-baseline " + path + ": " + "; ".join(problems))
    old_sha = str((rec or {}).get("sha256") or "")
    old_bytes = int((rec or {}).get("bytes") or 0)
    where = superseded_bytes_at(old_sha, path, old_bytes)
    extra = rebaseline_extra(old_sha, old_bytes, str(because), list(commits), where)
    print("PRE  receipted " + str(old_bytes) + " B sha256 " + old_sha[:16])
    if where:
        print("     the superseded bytes still RE-DERIVE from " + where + " (a revision, not a quotation)")
    else:
        print("     LIMIT NAMED: no revision of " + path + " re-derives those bytes, so the superseded claim is "
              "QUOTED, not re-derivable (D-403) - the act does not pretend otherwise")
    if not apply:
        print("PREVIEW (nothing written): re-run with --apply to append the superseding receipt")
        return 0
    new = receipt(str(artifact), spec, path, REBASELINE_ORIGIN, extra=extra)
    # THE RECEIPT MUST BE SEEN TO ARRIVE (BUG-587 class, one level up): a receipt that landed in the journal but
    # does not read back is a write nobody can verify, so the act re-reads it through the SAME reader the rail uses.
    back = latest().get((str(artifact), path)) or {}
    if (str(back.get("sha256") or "") != str(new.get("sha256") or "")
            or str(back.get("origin") or "") != REBASELINE_ORIGIN
            or str(back.get("supersedes_sha256") or "") != old_sha
            or str(back.get("because") or "") != str(because)):
        raise SystemExit("FAIL-CLOSED (handoff): the superseding receipt did NOT read back as written (sha "
                         + str(back.get("sha256"))[:16] + ", origin " + str(back.get("origin")) + ") - refusing "
                         "to report a re-baseline the journal does not carry")
    print("POST receipt " + str(new.get("bytes")) + " B sha256 " + str(new.get("sha256"))[:16] + " origin="
          + REBASELINE_ORIGIN + " supersedes=" + old_sha[:16] + " because=" + str(because) + " commits="
          + str(commits))
    print("NEXT (read-only): python3 scripts/verify_handoffs.py --check")
    return 0


# ----------------------------------------------------------------------------------------------------------
# THE OBLIGATION'S ATTRIBUTION (D-2972): WHICH write moved a receipted region, joined BY CONTENT.
#
# WHY (the class D-2971 left OWED, LOUD). MEASURED 2026-10-12: the declared in-place routes threw their receipt
# obligation into PROSE - `--strip-derived-head --apply` printed "NEXT (same sitting): re-baseline the receipt"
# and `--canonicalise-states --apply` printed a three-part NEXT whose third part was the same re-baseline - and a
# rule that lives in a `print` is a favour (C12/D-2655), so nobody paid it and the rail stayed RED for five days
# (BUG-376).
#
# THE REMEDY IS NOT A SECOND LEDGER. The prefix rule (prefix_state) already DETECTS every rewritten region,
# exactly and totally, so a store of open obligations would add GROUNDING, not detection - while adding a journal,
# a floor, a resolution domain and a lifecycle that rails must keep in step (C28: bloat is opt-in). That grounding
# already EXISTS: every governed write appends a receipt to governance/MUTATION_JOURNAL.jsonl (write_guard is its
# ONE home), carrying the writer, the mode, the stamp and the PRE/POST image digests. So the rail JOINS the
# rewrite to the write that caused it - BY CONTENT (the record's post-image must BE the current bytes), never by
# recency: a record that merely happens to be newest attributes nothing, and the caller must SAY "unattributed"
# rather than blame it (D-403/BUG-488). What closes the class is that the obligation is now (a) REFUSED without an
# owner at the write, (b) ATTRIBUTED by the write itself, and (c) FOUND, with the act named, by a HARD rail.
# ----------------------------------------------------------------------------------------------------------

#: The only SYNTHETIC attribution subject: the branch it exercises is "no such bytes", so it must name
#: nothing that exists. It lives under a declared home rather than at the repository root.
ATTRIBUTION_ABSENT_SUBJECT: str = "governance/NO_SUCH_GOVERNED_ARTIFACT.jsonl"


def governed_subject() -> str:
    """The attribution control's POSITIVE subject: the registry whose receipt this module already owns (C12)."""
    return DECISIONS_REGISTRY.relative_to(REPO).as_posix()


def unrecorded_subject() -> str:
    """The NEGATIVE subject: the receipt journal's DECLARED path, read from its home (config/handoffs.yaml#journal).

    It is read from the DECLARATION rather than from journal_path(), which a control run SANDBOXES (BUG-491): the
    subject of a known answer must not move because the ruler was isolated for the run.

    MEASURED 2026-10-13: governance/MUTATION_JOURNAL.jsonl carries 212 record(s) for the registry and its newest
    post-image IS the live file, while the receipt journal is written by APPEND (never through write_guard), so no
    governed write owns its bytes. If a future rule ever routes it through write_guard, the control fails LOUDLY
    and names itself - which is information, not noise.
    """
    declared = str(config().get("journal") or "")
    if not declared:
        raise SystemExit("FAIL-CLOSED (handoff): config/handoffs.yaml declares no `journal`, so the attribution "
                         "control has no subject - a control that cannot name what it measures is a comment")
    return Path(declared).as_posix()


def mutation_journal() -> Path:
    """The ONE home of governed-write receipts, READ from its owner (write_guard) rather than re-declared (C12)."""
    return write_guard.JOURNAL


def last_governed_write(path: str) -> dict | None:
    """The most recent governed write whose POST-image IS the bytes now at `path`; None when none attributes them.

    The join is by CONTENT for the same reason a receipt is: a journal record is a claim about bytes and `writer`
    is only a name, so a record describes the CURRENT bytes only when its post-image digest IS theirs. A
    path whose bytes match no record is UNATTRIBUTED - a hand edit, or a writer outside write_guard - and that
    distinction is worth printing: it is precisely what the act's mandatory --commit names.
    """
    jp = mutation_journal()
    full = REPO / path
    if not jp.exists() or not full.exists():
        return None
    cur16 = sha256_file(full)[:16]
    hits: list[dict] = []
    for i, line in enumerate(jp.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit("FAIL-CLOSED: " + jp.name + " line " + str(i) + " is not JSON: " + str(exc)) from exc
        if not isinstance(rec, dict) or str(rec.get("post_sha16") or "") != cur16:
            continue
        declared = str(rec.get("path") or "")
        if declared and declared != str(full) and not declared.endswith("/" + path):
            continue
        if declared:
            hits.append(rec)
    return hits[-1] if hits else None


def attribution_line(path: str) -> str:
    """ONE home for the sentence that attributes a moved region: a second home for it is the drift D-274a forbids."""
    rec = last_governed_write(path)
    if rec is None:
        return ("NO governed write is recorded whose post-image is these bytes, so this rewrite is UNATTRIBUTED - "
                "a hand edit, or a writer outside write_guard (every governed write leaves a receipt in "
                + mutation_journal().name + ")")
    return ("the bytes now on disk ARE the post-image of a GOVERNED write: writer=" + str(rec.get("writer"))
            + " mode=" + str(rec.get("mode")) + " at " + str(rec.get("stamp")) + " ("
            + str(rec.get("pre_sha16")) + " -> " + str(rec.get("post_sha16")) + ")")


def declared_artifact(aid: str) -> str:
    """The id, PROVED to be one config/handoffs.yaml#artifacts declares - a printed command resolves or is refused.

    WHY A PRINTER VALIDATES ITS OWN SUBJECT (BUG-1187, measured 2026-11-02). A remedy is a COMMAND, and a command
    that names a subject no declaration carries fails closed in the reader's hands while the text that printed it
    reads as if the obligation were discharged. That is exactly how a decision record came to order
    `--rebaseline decisions` when the only declared id for that path is `decisions_registry`: the string was typed
    from a template, and nothing between the template and the reader could tell. The template is HERE, so the
    refusal is HERE - one resolver, used by every remedy this module prints, rather than a convention each caller
    remembers (C12/D-2655: a rule that lives in a `print` is a favour).
    """
    declared = [str(s.get("id")) for s in (config().get("artifacts") or [])]
    if str(aid) not in declared:
        raise SystemExit("FAIL-CLOSED (handoff): " + repr(str(aid)) + " is not a declared artifact id in "
                         "config/handoffs.yaml#artifacts (declared: " + ", ".join(sorted(declared)) + ") - the "
                         "remedy this module prints is a COMMAND, and a command that names a subject no "
                         "declaration carries is the BUG-1187 shape read as if it were discharged")
    return str(aid)


def declared_licence(because: str) -> str:
    """The licence id, PROVED to name a record - the same join the routes themselves enforce (D-2972)."""
    if str(because) not in decision_ids():
        raise SystemExit("FAIL-CLOSED (handoff): " + repr(str(because)) + " names no record in the decision "
                         "registry - the obligation this module prints carries a licence the re-baseline act "
                         "will READ, and an id that resolves to nothing turns the printed command into the "
                         "BUG-1187 shape")
    return str(because)


def unrepaired_region_finding(aid: str, path: str, state: str, why: str) -> str:
    """The finding for an append_only path whose receipted bytes are no longer a prefix, WITH its remedy (D-2971).

    ONE home for the text: the RAIL prints it and the CONTROLS assert on it, so the remedy cannot drift out of the
    rail while a test still believes it (BUG-746's lesson - the review unit is the claim, not the file).
    """
    aid = declared_artifact(aid)  # BUG-1187: the command below names this id, so the id must RESOLVE first
    if state == "shortened":
        remedy = ("RESTORE, not re-baseline (D-3273/BUG-1135): a SHORTER file's loss is UNDECIDABLE from length "
                  "alone, so reinstate the receipted bytes from git (git show <sha>:" + path + ") and re-append "
                  "the records the receipt does not cover, so the region reads `appended` again")
    else:
        remedy = ("COMMIT the declared in-place edit FIRST, then re-cut the receipt with the rewrite NAMED: "
                  "python3 scripts/lib/handoff.py --rebaseline " + aid + " --because <D-id> --commit <sha> --apply")
    return (aid + ": " + path + " is declared append_only but its receipted bytes are not a prefix of the current "
            "bytes (" + state + "): " + why + " (BUG-376 class). " + attribution_line(path)
            + ". Remedy (D-2971) - " + remedy)


def rebaseline_next_steps(artifact: str, because: str) -> str:
    """The obligation an in-place edit of a receipted region LEAVES, in ONE home: both routes print what they owe.

    A rule that lives in a `print` is a favour (C12/D-2655), so this text is not the rule - the rule is that the
    routes REFUSE to move a receipted region without an owner, the write ATTRIBUTES itself in the mutation journal,
    and scripts/verify_handoffs.py FINDS the stale receipt and prints this. The wording is declared once here so
    that "what is owed" cannot be said two different ways (D-274a).
    """
    artifact = declared_artifact(artifact)   # BUG-1187: the subject of the printed command must RESOLVE
    because = declared_licence(because)      # D-2972: so must the licence the printed command carries
    return ("NEXT (the receipt obligation, D-2971/D-2972): (1) COMMIT this edit; (2) re-cut the receipt over the "
            "COMMITTED bytes with the rewrite NAMED - python3 scripts/lib/handoff.py --rebaseline " + artifact
            + " --because " + because + " --commit <sha> --apply; (3) python3 scripts/verify_handoffs.py --check."
            " The two steps cannot be fused: a receipt taken over a dirty worktree is UNREVISIONED (BUG-559)."
            " AND IF STEP (2) ANSWERS 'the receipted bytes are still a APPENDED of the live file', THAT REFUSAL IS"
            " CORRECT and nothing is owed: the splice landed BEYOND the receipted prefix, so the claim the receipt"
            " makes - 'the bytes I vouched for are unchanged' - still holds, and the discharge is the ATTRIBUTION"
            " printed above, which is joined by CONTENT and never by recency (BUG-1250: this branch is named in the"
            " obligation because the guardian's refusal, correct as it is, reads exactly like a failure)")


def artifact_of(path: str) -> str:
    """The ONE declared artifact that owns `path`, from config/handoffs.yaml#artifacts (C12: never a typed name).

    An ambiguous path is REFUSED rather than guessed: config/handoffs.yaml carries an identity map precisely
    because one path can be declared by several artifacts, and the act re-cuts the receipt of ONE of them.
    """
    ids = [str(s.get("id")) for s in (config().get("artifacts") or [])
           if any(str(p.get("path")) == str(path) for p in paths_of(s))]
    if len(ids) != 1:
        raise SystemExit("FAIL-CLOSED (handoff): " + str(path) + " is declared by " + str(len(ids))
                         + " artifact(s) " + str(ids) + " in config/handoffs.yaml#artifacts - the obligation "
                           "names ONE artifact, and guessing is how a receipt gets re-cut over the wrong claim")
    return ids[0]


def attribution_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the attribution join (BUG-492): a probe never seen to answer is a comment."""
    governed = governed_subject()
    unrecorded = unrecorded_subject()
    cur16 = sha256_file(REPO / governed)[:16]
    rec = last_governed_write(governed)
    got16 = str((rec or {}).get("post_sha16") or "")
    return [
        ("a governed write that IS the current bytes is attributed, and the join is by CONTENT (its recorded "
         "post-image equals the live digest " + cur16 + ")", bool(rec) and got16 == cur16
         and bool(str((rec or {}).get("writer") or ""))),
        ("a path no governed write records answers None - the probe cannot fall back on RECENCY",
         last_governed_write(unrecorded) is None),
        ("an ABSENT path answers None: an attribution about bytes that do not exist is not an attribution",
         last_governed_write(ATTRIBUTION_ABSENT_SUBJECT) is None),
        ("an unattributed path yields the UNATTRIBUTED sentence and names no writer it cannot back",
         attribution_line(unrecorded).startswith("NO governed write is recorded")
         and "writer=" not in attribution_line(unrecorded)),
    ]


def remedy_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the PRINTED REMEDY (BUG-492): a printer never seen to refuse is a template.

    Every row is state-independent - it asserts on a printer fed a CANARY, not on the live registry - so it keeps
    firing after the live values change (the fixture-degradation principle: a control that measures the file it
    judges stops measuring anything the day the file is repaired).
    """
    declared = [str(s.get("id")) for s in (config().get("artifacts") or [])]
    honest = declared[0] if declared else ""

    def refused(fn) -> str:
        """The refusal text, or a marker proving no refusal happened - never an exception out of a control."""
        try:
            fn()
        except SystemExit as exc:
            return str(exc)
        return "NO REFUSAL"

    canary_art = refused(lambda: rebaseline_next_steps(REMEDY_CANARY_ARTIFACT, some_declared_licence()))
    canary_lic = refused(lambda: rebaseline_next_steps(honest, REMEDY_CANARY_LICENCE))
    good = rebaseline_next_steps(honest, some_declared_licence()) if honest else ""
    return [
        ("an UNDECLARED artifact id is REFUSED by the printer, and the refusal NAMES the declared ids",
         canary_art != "NO REFUSAL" and "config/handoffs.yaml#artifacts" in canary_art),
        ("a licence that names no record is REFUSED - the printed obligation carries a licence the act will READ",
         canary_lic != "NO REFUSAL" and "decision" in canary_lic),
        ("the HONEST call is quiet, and the command it prints names a DECLARED id and an EXISTING script",
         bool(good) and ("--rebaseline " + honest) in good
         and (REPO / REMEDY_REBASELINE_SCRIPT).exists()
         and (REPO / REMEDY_SEAL_SCRIPT).exists()),
        ("the unimplemented-condition probe answers - the sandbox refuses an id it could not have declared",
         refused(lambda: declared_artifact(REMEDY_CANARY_ARTIFACT)) != "NO REFUSAL"),
    ]


def some_declared_licence() -> str:
    """ONE real record id, chosen deterministically - a licence for a control, never a typed literal (C12).

    It is deliberately NOT described as "the newest": the registry is a list of dicts and the ids are strings, so
    the last in lexical order is `D339`, not `D-3298`. A helper whose docstring claims an ordering its code does
    not compute is the small kind of lie this repo's records exist to avoid, and the control only needs an id that
    RESOLVES - not one that is recent.
    """
    ids = sorted(decision_ids())
    return ids[0] if ids else ""


def backfill() -> int:
    """Take a receipt for every declared path, and seal every path declared seal: true.

    origin=backfill is honest labelling: these receipts claim what the bytes ARE now, not what a past run
    consumed. They are immediately useful - from now on a rewrite of any declared path is DETECTED.
    """
    n = 0
    for spec in config().get("artifacts") or []:
        aid = str(spec.get("id"))
        for p in paths_of(spec):
            rec = receipt(aid, spec, p["path"], "backfill")
            n += 1
            if p["seal"] and rec.get("present"):
                print("  sealed " + aid + ": " + seal(p["path"]))
            print("  receipt " + aid + ": " + str(rec.get("sha256", "ABSENT"))[:16] + " " + p["path"])
    print("ok handoff backfill: " + str(n) + " receipt(s) appended to " + journal_path().name)
    return 0


def rebaseline_controls() -> list[tuple[str, bool]]:
    """Known-answer controls for the re-baseline act (BUG-492: a gate nobody has seen refuse is a comment).

    Every control below is synthetic - a control that calibrates a ruler must not write into it (BUG-491) - and
    the act is exercised through its PURE decision function, so the controls cost no journal append and no git
    call. The first row is the positive: an act that only ever refuses could not repair BUG-376 at all.
    """
    old = b"- id: D-1\n  state: PROPOSED\n"
    # A REAL rewrite for the fixture: SAME length, a byte inside the receipted region moved. `old + <record>` is
    # an APPEND, not a rewrite - a fixture that cannot distinguish the two would make the positive control below
    # pass through the wrong door (the reason this file's own control was repaired before it was trusted).
    body = old.replace(b"PROPOSED", b"RESOLVED")
    rec = {"bytes": len(old), "sha256": sha256_bytes(old), "mutability": "append_only"}
    head = body  # "the bytes of this path at git HEAD" ARE the live bytes in a licensed act (D-2971)

    def fires(cur: bytes, h: bytes | None, because: str, commits: list[str], decisions: set[str]) -> bool:
        """True when the act REFUSES to run: a gate nobody has watched refuse is a comment (BUG-492)."""
        return bool(rebaseline_problems(rec, cur, h, because, commits, decisions))

    def publishes_supersession() -> bool:
        """True when the receipt the act would append NAMES its predecessor and touches no measured field."""
        extra = rebaseline_extra("ab" * 32, 5, "D-2971", ["d149809", "3db009e"], "git:98471a36")
        return (tuple(extra) == REBASELINE_META_FIELDS and extra["supersedes_sha256"] == "ab" * 32
                and extra["supersedes_bytes"] == 5 and extra["rewrite_named"] == ["d149809", "3db009e"]
                and extra["supersedes_bytes_at"] == "git:98471a36"
                and not (set(extra) & set(RECEIPT_MEASURED_KEYS)))

    def measured_field_refused() -> bool:
        """True when receipt() refuses an `extra` carrying a field it MEASURES - and refuses BEFORE the write.

        The refusal is the FIRST statement of receipt(), so nothing reaches the journal; the point of holding
        this control inside the sandbox (BUG-491) is that the claim is then MEASURED rather than argued: an
        append would move the sandbox journal and the byte-identity check below would fail.
        """
        try:
            receipt("selftest", {"id": "selftest", "mutability": "immutable", "paths": []}, "config/handoffs.yaml",
                    "selftest", extra={"sha256": "0" * 64})
        except ValueError:
            return True
        return False

    return [
        ("a MEASURED rewrite, named and owned, over the bytes at git HEAD is ACCEPTED - an act that refuses "
         "everything proves nothing", not fires(body, head, "D-2971", ["d149809"], {"D-2971"})),
        ("a legal APPEND is refused - nothing was rewritten, so there is no break to repair (D-2642)",
         fires(old + b"- id: D-2\n", head, "D-2971", ["d149809"], {"D-2971"})),
        ("an UNCHANGED file is refused", fires(old, head, "D-2971", ["d149809"], {"D-2971"})),
        ("a SHORTENING is refused - loss is UNDECIDABLE from length, so it is restored, never re-baselined "
         "(D-3273/BUG-1135)",
         fires(old[:-6], head, "D-2971", ["d149809"], {"D-2971"})),
        ("a --because that names no live decision is refused",
         fires(body, head, "D-9999", ["d149809"], {"D-2971"})),
        ("a MISSING --because is refused - an act with no owner is a favour (C12/D-2655)",
         fires(body, head, "", ["d149809"], {"D-2971"})),
        ("a MISSING --commit is refused - the rewrite would stay invisible, which is the whole defect (BUG-376)",
         fires(body, head, "D-2971", [], {"D-2971"})),
        ("bytes with NO revision at git HEAD are refused (the BUG-559 shape)",
         fires(body, None, "D-2971", ["d149809"], {"D-2971"})),
        ("bytes that DIFFER from git HEAD are refused - an uncommitted baseline is unrevisioned",
         fires(body, body + b"uncommitted", "D-2971", ["d149809"], {"D-2971"})),
        ("NO prior receipt is refused - a re-baseline supersedes one; it cannot invent one",
         bool(rebaseline_problems(None, body, head, "D-2971", ["d149809"], {"D-2971"}))),
        ("the supersession the act publishes carries what it REPLACED and touches no MEASURED field (a "
         "re-baseline that does not name its predecessor is the quiet re-hash D-382/BUG-535 forbids)",
         publishes_supersession()),
        ("an `extra` that would overwrite what the receipt MEASURED is refused BEFORE anything is written (C16)",
         measured_field_refused()),
    ]


def selftest() -> int:
    """Known-answer control for the METER itself (D-400/RC-5), run in a SANDBOX (BUG-491).

    A rail that has never been shown a positive is indistinguishable from a rail that always passes. But a
    control that writes into the JOURNAL it calibrates is worse than no control: the fixtures inflate the
    population the store's floor is measured over, so the floor can never fail (14 of 20 receipts were this
    fixture). So the control now asserts THREE things, and any of them can fail: the digest moves on a
    rewrite; the receipts landed in the SANDBOX (the redirect is proven, not assumed); and the PRODUCTION
    journal is byte-identical afterwards (the ruler was not touched).
    """
    global SANDBOX
    prod = journal_path()
    pre = sha256_file(prod) if prod.exists() else "absent"
    art = {"id": "selftest", "mutability": "immutable", "paths": []}
    first: dict = {}
    second: dict = {}
    measured = -1
    blob = "absent"
    with tempfile.TemporaryDirectory(prefix="handoff_selftest_") as td:
        SANDBOX = Path(td)
        try:
            fixture = SANDBOX / "fixture.bin"
            fixture.write_bytes(b"original")
            first = receipt("selftest", art, str(fixture), "selftest")
            fixture.write_bytes(b"REWRITTEN")
            second = receipt("selftest", art, str(fixture), "selftest")
            blob = seal(str(fixture))
            measured = len(read_receipts())
            # D-2971: the re-baseline act's known answers, run INSIDE the sandbox (BUG-491) - one of them
            # (`an extra that overwrites a measured field`) calls receipt() and must be refused before any
            # append, so if the guard ever stopped firing, the journal check below would SEE it grow.
            rebaseline_rows = rebaseline_controls()
            # D-2972: the attribution rows READ the production mutation journal (write_guard's home); they write
            # nothing, so the byte-identity check below still proves the control touched no ruler (BUG-491).
            attribution_rows = attribution_controls()
            # BUG-1187/D-3298: the PRINTED REMEDY is a command, so the printer's own refusals get
            # known answers too - and they are state-independent (each row feeds a CANARY), so they keep
            # firing after the live values are repaired.
            remedy_rows = remedy_controls()
        finally:
            SANDBOX = None
    post = sha256_file(prod) if prod.exists() else "absent"
    if not (first.get("sha256") and first.get("sha256") != second.get("sha256")):
        print("FAIL handoff selftest: a rewrite did not change the digest - the meter is broken")
        return 1
    if measured != 2 or blob == "absent":
        print("FAIL handoff selftest: the control's receipts did not land in the SANDBOX (" + str(measured)
              + " record(s), blob " + str(blob) + ") - the isolation is assumed, not proven")
        return 1
    if post != pre:
        print("FAIL handoff selftest: the control WROTE INTO THE RULER it calibrates (" + str(prod) + ": "
              + str(pre)[:16] + " -> " + str(post)[:16] + ") - BUG-491")
        return 1
    failed = [name for name, ok in rebaseline_rows if not ok]
    for name in failed:
        print("FAIL handoff selftest (re-baseline act): " + name + " - the act's gate did NOT fire")
    if failed:
        print("FAIL handoff selftest: " + str(len(failed)) + " of " + str(len(rebaseline_rows))
              + " re-baseline control(s) did not fire - the act that repairs BUG-376 is unvalidated (BUG-492)")
        return 1
    bad_remedy = [name for name, ok in remedy_rows if not ok]
    for name in bad_remedy:
        print("FAIL handoff selftest (printed remedy): " + name + " - the printer did not answer as declared")
    if bad_remedy:
        print("FAIL handoff selftest: " + str(len(bad_remedy)) + " of " + str(len(remedy_rows))
              + " printed-remedy control(s) did not fire - a printer never seen to refuse is a template "
                "(BUG-1187/BUG-492)")
        return 1
    bad_attr = [name for name, ok in attribution_rows if not ok]
    for name in bad_attr:
        print("FAIL handoff selftest (attribution): " + name + " - the probe did not answer as declared")
    if bad_attr:
        print("FAIL handoff selftest: " + str(len(bad_attr)) + " of " + str(len(attribution_rows))
              + " attribution control(s) did not fire - the probe that names WHO moved a receipted region is "
                "unvalidated (D-2972/BUG-492)")
        return 1
    print("ok handoff selftest: a rewrite changes the digest (the meter detects drift); SANDBOXED in a temp dir "
          "(2 receipt(s) + 1 blob), production journal byte-identical (" + str(pre)[:16] + ") - BUG-491; and the "
          "re-baseline act fires on all " + str(len(rebaseline_rows)) + " known answers (a MEASURED rewrite with "
          "an owner and named commits is accepted; an append, an unchanged file, a shortening, an unowned or "
          "uncommitted rewrite and a receiptless path are all refused); the attribution join answers on all "
          + str(len(attribution_rows)) + " declared subject(s) (a governance write IS attributed by CONTENT, and a "
          "path no governed write records is UNATTRIBUTED - never blamed on the newest record); and the "
          + "PRINTED REMEDY resolves on all " + str(len(remedy_rows)) + " control(s) (an undeclared artifact "
          "id and a licence naming no record are REFUSED by the printer itself - BUG-1187)")
    return 0


def main() -> int:
    """CLI: --backfill (receipts + seals), --rebaseline (the D-2971 act) or --selftest (the known-answer control)."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--backfill", action="store_true")
    ap.add_argument("--seal-revisions", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--rebaseline", metavar="ARTIFACT",
                    help="re-cut a receipt whose region was MEASURED rewritten, naming what it supersedes")
    ap.add_argument("--because", default="", help="the decision id that orders the re-baseline (required)")
    ap.add_argument("--commit", action="append", default=[], help="a commit that rewrote the region (repeatable)")
    ap.add_argument("--apply", action="store_true", help="append the superseding receipt (default: preview)")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if a.rebaseline:
        return rebaseline(a.rebaseline, a.because, a.commit, apply=a.apply)
    if a.seal_revisions:
        return seal_revisions()
    if a.backfill:
        return backfill()
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
