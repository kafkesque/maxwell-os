#!/usr/bin/env python3
"""research_refs.py - the RESEARCH REFERENCE store's PURE reader: an id, an index, and the join to bytes (D-3324).

WHY THIS MODULE IS SEPARATE FROM THE DOOR (`scripts/research_ref.py`). Three readers need to agree about what
"resolving a reference" means and NONE of them may fetch anything:
  * the door writes a ref and verifies one,
  * the MINT refuses a record whose `research_refs:` names bytes this repository does not hold (CLAUSE 7), and
  * a control drives the whole thing against a fixture store.
The mint is the reason the split is not cosmetic: importing the door would drag `pipeline.acquisition.net` (and the
whole transport) into every mint, and MEASURED 2026-11-05 the mutation gate's fixture copies `scripts/` and `config/`
but NOT `pipeline/` - so a mint that imported the door turned FOUR baselines red for a missing input and the gate
blamed the mutations (the BUG-589 shape exactly). A pure reader has no transport to miss.

WHAT IS HERE AND WHAT IS NOT. Here: the token spelling, the id derivation, the index reader, the row ⇄ bytes join,
and the store's own directory listing. NOT here: any socket, any write, any clock - those belong to the door, which
is why this module can be handed a temp store by a control and never knows the difference (C21/C12).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
ACQ_CONFIG = ROOT / "config" / "acquisition.yaml"

#: The token a decision uses to cite a stored reference. ONE spelling, exported so the door that WRITES a ref and
#: the gate that ACCEPTS a citation of it cannot disagree (C12, the BUG-1192 shape applied to a citation).
REF_PREFIX = "ref:"
REF_DIGEST_CHARS = 16

#: Every key an index row must carry for the join to be answerable. A row missing one is a row nobody can audit.
REQUIRED_ROW_KEYS = ("ref", "url", "http_status", "bytes", "sha256", "fetched_at", "source")


def settings() -> dict[str, Any]:
    """The store's declared home and ceilings; REFUSED rather than invented when the block is incomplete (C12)."""
    document = yaml.safe_load(ACQ_CONFIG.read_text(encoding="utf-8")) or {}
    block = document.get("research_ref")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (research_refs): config/acquisition.yaml#research_ref is not declared - a "
                         "store whose home is a code default is a store each caller invents (C12)")
    for key in ("store", "max_bytes", "extract_chars", "timeout_s", "canary_query"):
        if key not in block:
            raise SystemExit("FAIL-CLOSED (research_refs): config/acquisition.yaml#research_ref." + key
                             + " is absent - the store cannot run on a value it guessed (C12)")
    return block


def store_dir() -> Path:
    """The declared store root, resolved against the repository (never CWD-relative)."""
    return (ROOT / str(settings()["store"])).resolve()


def display(path: Path) -> str:
    """A path as the repository sees it, or absolute when it is a FIXTURE outside the tree.

    A control drives this reader against a temp store, where `.relative_to(ROOT)` raises. Rendering a path must
    never be the thing that makes a check crash: a diagnostic that throws is a diagnostic nobody can read.
    """
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def index_path() -> Path:
    """The append-only ledger of ref rows."""
    return store_dir() / "index.jsonl"


def ref_of(digest: str) -> str:
    """The ref id of a body: the FIRST 16 hex of its sha256. Content-addressed, so the id IS the evidence."""
    body = digest.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", body):
        raise ValueError("a ref id is derived from a 64-hex sha256, got " + repr(digest)[:40])
    return body[:REF_DIGEST_CHARS]


def load_index(path: Path | None = None) -> list[dict[str, Any]]:
    """Every index row, in file order. A malformed row is a FAULT, never a row to skip (C16)."""
    target = path or index_path()
    if not target.exists():
        return []
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(target.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit("FAIL-CLOSED (research_refs): " + target.name + " line " + str(number)
                             + " is not JSON (" + str(error)[:60] + ") - a store that skips a row cannot answer "
                               "whether a ref resolves (C16)") from error
        if not isinstance(row, dict):
            raise SystemExit("FAIL-CLOSED (research_refs): " + target.name + " line " + str(number)
                             + " is not a mapping - a ledger of scalars cannot be joined to a decision (C16)")
        rows.append(row)
    return rows


def problems_for_row(row: dict[str, Any]) -> list[str]:
    """Every declared key the row is missing AND the byte-identity of what it claims to hold.

    The two questions are asked together on purpose: a row that names a ref but whose body no longer hashes to the
    recorded digest is a claim whose evidence moved, which is exactly the state a citation must never be in.
    """
    problems = ["row " + str(row.get("ref") or "?") + " lacks " + key for key in REQUIRED_ROW_KEYS if key not in row]
    if problems:
        return problems
    ref = str(row["ref"])
    meta = store_dir() / ref / "meta.json"
    if not meta.exists():
        problems.append("ref:" + ref + " is INDEXED but has no store directory (" + display(meta)
                        + ") - an index row with no bytes is a citation nobody can read")
        return problems
    try:
        held = json.loads(meta.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        problems.append("ref:" + ref + " meta.json is not JSON")
        return problems
    if str(held.get("sha256") or "") != str(row.get("sha256") or ""):
        problems.append("ref:" + ref + " meta.json and the index disagree about sha256 - two homes, one fact")
    body = store_dir() / ref / "body"
    if not body.exists() and not held.get("raw_kept"):
        problems.append("ref:" + ref + " declares raw_kept=false but carries no extract either")
        return problems
    if body.exists():
        digest = hashlib.sha256(body.read_bytes()).hexdigest()
        if digest != str(row.get("sha256") or ""):
            problems.append("ref:" + ref + " body no longer hashes to its recorded sha256 - the evidence MOVED, so "
                            "the citation no longer resolves (re-resolve the URL)")
    return problems


def ref_problems(refs: list[str] | None, *, index: list[dict[str, Any]] | None = None) -> list[str]:
    """Resolve `ref:<id>` citations against the store - the PURE reader the mint imports (C12, one home).

    Asked by the mint's own gate (route_mint CLAUSE 7) rather than re-implemented there, so the door that WRITES a
    ref and the gate that ACCEPTS a citation of it can never disagree about what resolving means.
    """
    problems: list[str] = []
    if refs is None:
        return problems
    if not isinstance(refs, list):
        return ["`research_refs:` must be a LIST of ref ids - a scalar cannot be iterated, and a citation set that "
                "cannot be counted cannot be checked (D-3324)"]
    rows = index if index is not None else load_index()
    by_ref = {str(row.get("ref") or ""): row for row in rows}
    for value in refs:
        token = str(value).strip()
        if not token.startswith(REF_PREFIX):
            problems.append(str(value) + " is not a reference: a research citation is spelled " + REF_PREFIX
                            + "<16 hex>, the only form this repository can verify (D-3324)")
            continue
        ref = token[len(REF_PREFIX):]
        if not re.fullmatch(r"[0-9a-f]{" + str(REF_DIGEST_CHARS) + "}", ref):
            problems.append(token + " is not " + str(REF_DIGEST_CHARS) + " lowercase hex - a ref id is the PREFIX of "
                            "the body's sha256, so a mistyped one names bytes that do not exist (D-3324)")
            continue
        row = by_ref.get(ref)
        if row is None:
            problems.append(token + " resolves to NO row in " + display(index_path())
                            + " - a citation is a claim about the store at the moment of mint; resolve the URL "
                              "first (D-3324)")
            continue
        problems += problems_for_row(row)
    return problems


def held_bytes() -> dict[str, int]:
    """The body size actually on disk, per ref. ABSENT IS NOT ZERO (D-2957): a pruned body is not a 0-byte body, so
    it is simply not in this mapping and the caller says "pruned", never "empty"."""
    root = store_dir()
    sizes: dict[str, int] = {}
    if not root.exists():
        return sizes
    for child in root.iterdir():
        body = child / "body"
        if child.is_dir() and body.exists():
            sizes[child.name] = body.stat().st_size
    return sizes


def cited_refs(decisions_yaml: Path | None = None) -> set[str]:
    """Every ref ANY decision claims to rest on. A citation outranks a ceiling, so the pruner must see this set.

    This is the ONE reader of "which refs are cited" (C12). A prune that recomputed the join itself could disagree
    with the mint's CLAUSE 7 about what a citation is, and the disagreement would delete evidence.
    """
    path = decisions_yaml or (ROOT / "config" / "decisions.yaml")
    if not path.exists():
        return set()
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    body = document.get("decisions") if isinstance(document, dict) else document
    cited: set[str] = set()
    for record in body or []:
        if not isinstance(record, dict):
            continue
        for value in record.get("research_refs") or []:
            token = str(value).strip()
            if token.startswith(REF_PREFIX):
                cited.add(token[len(REF_PREFIX):])
    return cited


def index_by_url(rows: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """canonical url -> ref digest, from the store's own index: the THIRD leg of a candidate's body (D-3344).

    WHY THIS EXISTS AT ALL. A resolution writes a row here and may never write a judgement (the body was resolved,
    then found to be a wall, or the pass moved on), so `governance/evidence/research_candidates.jsonl` and
    `research_verdicts.jsonl` together cannot answer "where are this candidate's bytes". MEASURED 2026-11-05: 4 of
    the 54 candidates that have bytes are answered ONLY by this leg.

    BOTH SPELLINGS, ONE PAGE. `url` is the canonical address after redirects and `requested_url` is what was asked
    for; a candidate row carries the canonical one, and mapping both costs nothing and closes the case where a door
    handed the brief the requested form. A url fetched twice with DIFFERENT bytes is two refs, and the LATER index
    row wins - the newest resolution is the one a later act worked with, and the older ref stays reachable through the
    leg that cites it.
    """
    out: dict[str, str] = {}
    for row in load_index() if rows is None else rows:
        ref = str(row.get("ref") or "")
        if not ref:
            continue
        for key in ("url", "requested_url"):
            value = str(row.get(key) or "").rstrip("/")
            if value:
                out[value] = ref
    return out


def prune_plan(protected: Iterable[str]) -> dict[str, Any]:
    """The EXECUTABLE prune plan, structured - the one home of "which bodies may go, in what order" (D-3327/D-3347).

    `retention_state` renders this for the reading `--check` prints; the pruner executes it. Two consumers, ONE plan:
    a pruner that re-derived the ordering and the protection set itself would be a second answer to "what may be
    dropped", and the day the two disagreed the disagreement would be measured in deleted evidence.

    THE UNIT IS THE BODY, NEVER THE ROW (D-3327). A pruned ref is still a citation - its extract, its meta and its
    index row stay - so the loop stops on the BYTE ceiling only. Until D-3347 it also tested `len(rows) <= over_refs`,
    a condition that a body prune can never change, so a store over its REF ceiling would have planned every prunable
    body and still not satisfied it: a row-count breach has no prune remedy and must be REPORTED, never acted on.
    """
    block = settings()
    rows = load_index()
    sizes = held_bytes()
    max_bytes = int(block["max_body_bytes"])
    max_refs = int(block["max_refs"])
    total = sum(sizes.values())
    cited = {str(ref).strip().removeprefix(REF_PREFIX) for ref in protected}
    problems: list[str] = []
    if len(rows) > max_refs:
        problems.append("the store holds " + str(len(rows)) + " ref(s) against a declared ceiling of "
                        + str(max_refs) + " - and NO PRUNE CAN LOWER A ROW COUNT: rows are citations and only bodies "
                        "are droppable (D-3327), so this ceiling is an ALARM whose remedy is a raised budget or a new "
                        "store tier, an owner's decision, never a deletion")
    if total > max_bytes:
        problems.append("the store's bodies occupy " + str(total) + " B against a declared ceiling of "
                        + str(max_bytes) + " B (over by " + str(total - max_bytes) + " B)")
    order = str(block.get("prune_order") or "oldest_first")
    by_ref = {str(row.get("ref") or ""): row for row in rows}
    candidates = [ref for ref in sizes if ref not in cited]
    if order == "largest_first":
        candidates.sort(key=lambda ref: (-sizes[ref], str(by_ref.get(ref, {}).get("fetched_at") or "")))
    else:
        candidates.sort(key=lambda ref: str(by_ref.get(ref, {}).get("fetched_at") or ""))
    entries: list[dict[str, Any]] = []
    freed = 0
    for ref in candidates:
        if total - freed <= max_bytes:
            break
        row = by_ref.get(ref, {})
        entries.append({
            "ref": ref,
            "bytes": int(sizes[ref]),
            "fetched_at": str(row.get("fetched_at") or ""),
            "url": str(row.get("url") or ""),
        })
        freed += int(sizes[ref])
    return {
        "problems": problems,
        "entries": entries,
        "refs": len(rows),
        "bodies": len(sizes),
        "total_bytes": total,
        "max_refs": max_refs,
        "max_body_bytes": max_bytes,
        "freed_bytes": freed,
        "order": order,
        "protected": len(cited),
        #: HOW MANY OF THE PROTECTED REFS ARE ACTUALLY HERE. `protected` counts the SET a caller handed in, which may
        #: name refs this store never held (a citation of a foreign ref is still a citation), so a reader that printed
        #: `protected` as if it were a count of local bodies would overstate what the pruner may not touch - and the
        #: admission reading below reports `prunable` as `bodies - protected_present` for exactly that reason.
        "protected_present": sum(1 for ref in cited if ref in sizes),
        "refusal": ("NO PRUNABLE REF: every ref over the ceiling is cited by a decision or a standing verdict - the "
                    "ceiling and the citation rule disagree, and the citation rule wins (D-3324, D-3342 cl. 7)")
        if (total > max_bytes and not entries) else None,
    }


def admission_room(protected: Iterable[str], plan: dict[str, Any] | None = None) -> dict[str, Any]:
    """How much room the store still has for NEW evidence - the ADMISSION side of the ceiling `prune_plan` discharges.

    WHY THE CEILING NEEDED A SECOND SIDE AT ALL (T-342). Until this function existed, `max_body_bytes`, `max_refs` and
    `prune_order` were read by exactly two things: a reading that printed a plan, and a pruner that executed it. Both
    answer "what may LEAVE". Nothing answered "may this go IN", so the store could be filled past its budget by the one
    route a person types (`resolve`, `resolve-top`) while every reader still reported a lawful store - and the bodies
    that filled it were the protected ones, because a judgement on a ref PROTECTS it (D-3344). That is the ratchet: an
    act that spends headroom and an act that makes the spend unreclaimable were the same act, and neither asked.

    THE UNIT IS STILL THE BODY, AND A ROW IS STILL A CITATION (D-3327). `room_rows` is reported because the row
    ceiling is the one a prune can never move: at zero rows the store is FULL in a way no deletion can fix, and the
    only cures are a raised budget or a new tier - both capacity decisions that belong to the owner (C12/C1). A
    caller that only asked "is there byte room" would discover that at the moment it cannot act.

    `room_bodies` IS A MEAN, AND SAYS SO BY BEING NULLABLE. The bodies it would admit are not the size of the bodies
    already held, so an estimate is all it can be; `None` means "no body has ever been stored here, so no mean exists"
    and NEVER zero (D-2957: absent is not zero, and a zero would read as "no room" on an empty store).

    `plan` IS PASSED IN WHEN THE CALLER ALREADY HOLDS ONE, so the two readings of one ceiling are measurements of the
    SAME moment rather than two samples microseconds apart - the numbers a session reviews and the numbers that stop
    its write must not be able to differ.
    """
    plan = prune_plan(protected) if plan is None else plan
    sizes = held_bytes()
    total = int(plan["total_bytes"])
    max_bytes = int(plan["max_body_bytes"])
    room_bytes = max(0, max_bytes - total)
    room_rows = max(0, int(plan["max_refs"]) - int(plan["refs"]))
    mean_body = total // len(sizes) if sizes else 0
    return dict(plan) | {
        "room_bytes": room_bytes,
        "room_rows": room_rows,
        "mean_body_bytes": mean_body,
        "room_bodies": (room_bytes // mean_body) if mean_body else None,
        "prunable_refs": int(plan["bodies"]) - int(plan["protected_present"]),
        "admit": bool(room_rows >= 1 and room_bytes > 0),
    }


def retention_state(protected: Iterable[str]) -> tuple[list[str], list[str], dict[str, Any]]:
    """Is the store inside its DECLARED ceiling? (problems, prune_plan) - pure, no write, no clock (D-3327).

    The unit is the BODY, not the ref: a pruned ref is still a citation, so a store that is over its byte ceiling is
    fixed by dropping bodies and NEVER by dropping rows. The plan is ordered by the declared `prune_order`.

    `protected` IS REQUIRED AND HAS NO DEFAULT, on purpose (D-3344). Until this change the function read
    `cited_refs()` itself - decisions only - while the declaration says a ref cited by a decision OR by a standing
    verdict is never a prune candidate, so the narrow rule was the one the code implemented and the wide one was the
    one the config promised. A default here would let the next caller silently re-narrow it; instead the caller must
    hand in `research_judgement.protected_refs(...)`, which is the ONE reader of "which refs are load-bearing".

    The rendering lives HERE and the plan itself lives in `prune_plan` above, so the reading and the act cannot drift.

    THE PLAN COMES BACK WITH THE LINES (T-342). A caller that wants the ADMISSION reading of the same ceiling must not
    measure the store a second time to get it: two samples of a store taken microseconds apart are two facts, and the
    reading a session reviews has to be the one that stops its write. The tuple grew one element for that reason and
    has one caller, which is cheaper than either a second signature or a second measurement.
    """
    plan = prune_plan(protected)
    lines = [str(entry["ref"]) + " (" + str(entry["bytes"]) + " B, fetched " + (entry["fetched_at"] or "?") + ")"
             for entry in plan["entries"]]
    if not lines and plan["refusal"]:
        lines.append(str(plan["refusal"]))
    return list(plan["problems"]), lines, plan


def store_dirs() -> list[str]:
    """Every ref directory present, so a store can be read without trusting its index (the orphan direction)."""
    root = store_dir()
    if not root.exists():
        return []
    return sorted(child.name for child in root.iterdir() if child.is_dir() and not child.name.startswith("."))
