"""brief_derive.py — the DERIVED-BRIEF channel: what a free child may be SENT, and the receipt that binds it.

WHY THIS EXISTS (D-3312, 2026-11-04). The law is already written and it is not silent:
`config/escalation_policy.yaml#free_cloud_ladder.sovereignty_rule` says a free tier is assumed to RETAIN and may
TRAIN on its inputs, so it "may therefore carry ONLY non-proprietary material: public documentation, market
research, technique comparisons, generic second opinions. It may NOT carry repo content, owner data, secrets, or a
full working-context dump." A derivative brief must obey that sentence, which means the widening this module
implements is NOT "send more of the repository": it is "send more of what may legally be sent, and make the claim
AUDITABLE afterwards".

MEASURED 2026-11-04 (governance/free_delegate_fanout.jsonl, 29 rows): the channel's briefs are 276 bytes and its
answers are 3 characters ("391"). The lane is PROVEN end-to-end and STARVED — a free rung cannot be useful on a
hand-typed paragraph, and the ledger could not tell an export of public documentation from an export of the
repository in the author's own words. Before this module the channel's only mechanical question was "does the
brief name a declared marker".

THE THREE FLOORS, EACH NAMING ITS OWN INSTRUMENT (D-3273 — a verdict may not claim more than it measured):
  1. LOCATION — a source or a destination inside this repository is refused. Necessary and NOT sufficient: the
     address is not the bytes (BUG-1170, measured).
  2. CONTENT — every source, the composed brief and the task are scanned against the DECLARED marker set with the
     SAME matcher the surface probe uses (one list, one matcher). This is a FLOOR: a paraphrase that names no
     declared marker passes, and this module may not claim otherwise.
  3. IDENTITY — a source whose git BLOB ID equals a tracked blob IS that tracked file under another address, and
     `git hash-object` compares CONTENT, so a copy of a repo file sitting in /tmp is caught EXACTLY rather than
     approximately. A MODIFIED copy is not caught by this floor; that residual is stated, not hidden.

WHAT THIS MODULE MAY NOT CLAIM: that a brief is non-proprietary. It can say which declared KIND the author
asserted, whether the three floors held, and exactly which bytes the claim was made about — and a
`hand_authored` kind is recorded as an ASSERTION, because that is what it is.

ONE HOME. The vocabulary (kinds, sections, caps, receipt suffix) is declared once at
`config/escalation_policy.yaml#free_delegate_gate.brief` and read here; nothing in this module restates a number.
The door imports this module for the fan-out decision, and `scripts/derive_brief.py` is the only CLI.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

#: The ladder's tri-state contract (BUG-457): 0 the claim holds, 1 it does not, 2 this instrument cannot decide.
#: The NAMES are local on purpose — the door's ALLOW is a word about a ROUTE, these are words about a BRIEF.
ALLOW, REFUSE, UNKNOWN = 0, 1, 2

ROOT = Path(__file__).resolve().parents[2]
GIT_TIMEOUT_S = 30
SHA16 = 16
REQUIRED_KEYS = ("kinds", "sections", "max_bytes", "max_source_bytes", "receipt_suffix", "receipts",
                 "require_receipt", "require_shape")


def declared_channel(block: dict[str, Any]) -> dict[str, Any]:
    """`free_delegate_gate.brief` as a dict, or {} when the channel is not declared. PURE.

    Written as a local reader rather than an import so the module stays import-free at module level (the door
    imports it; an import back would be a cycle). The DECLARATION still lives in exactly one place.
    """
    declared = block.get("brief")
    return declared if isinstance(declared, dict) else {}


def channel_faults(block: dict[str, Any]) -> list[str]:
    """Every reason the declaration cannot be read, or [] when every question below can be answered. PURE.

    FAIL-CLOSED AND WITHOUT A DEFAULT. A brief channel with no declaration is not "the old channel": an absent
    declaration would make every question here unanswerable while every run still left the machine, which is the
    control-that-cannot-fail shape (D-3283). So absence is a FAULT with a remedy printed, never a pass.
    """
    channel = declared_channel(block)
    if not channel:
        return ["free_delegate_gate.brief is not declared — the free-child brief has no declared channel, so this "
                "instrument cannot say what may be sent; declare it (config/escalation_policy.yaml) before a "
                "brief leaves the machine (D-3312)"]
    faults: list[str] = []
    missing = [key for key in REQUIRED_KEYS if key not in channel]
    if missing:
        faults.append("free_delegate_gate.brief declares no " + ", ".join(missing))
        return faults
    for key in ("kinds", "sections"):
        value = channel.get(key)
        if not isinstance(value, list) or not [str(item).strip() for item in value]:
            faults.append(f"free_delegate_gate.brief.{key} is not a non-empty list")
    for key in ("max_bytes", "max_source_bytes"):
        value = channel.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            faults.append(f"free_delegate_gate.brief.{key} is not a positive integer")
    for key in ("receipt_suffix", "receipts", "enforced_by", "instrument"):
        if not str(channel.get(key) or "").strip():
            faults.append(f"free_delegate_gate.brief.{key} is not a non-empty string")
    for key in ("require_receipt", "require_shape"):
        if not isinstance(channel.get(key), bool):
            faults.append(f"free_delegate_gate.brief.{key} is not a boolean — a missing switch is a guess")
    kinds = channel.get("kinds") or []
    for kind in channel.get("assertion_kinds") or []:
        if str(kind) not in [str(item) for item in kinds]:
            faults.append(f"free_delegate_gate.brief.assertion_kinds names {kind!r}, which is not a declared kind")
    return faults


def declared_kinds(block: dict[str, Any]) -> list[str]:
    """The declared provenance kinds, in declaration order, de-duplicated. PURE."""
    seen: list[str] = []
    for item in declared_channel(block).get("kinds") or []:
        name = str(item).strip()
        if name and name not in seen:
            seen.append(name)
    return seen


def declared_sections(block: dict[str, Any]) -> list[str]:
    """The declared brief sections, in declaration order, de-duplicated. PURE."""
    return [str(item).strip() for item in (declared_channel(block).get("sections") or []) if str(item).strip()]


def brief_shape(text: str, sections: list[str]) -> tuple[list[str], list[str]]:
    """(present, missing) for a brief's declared sections, matched on `# <name>` header lines. PURE.

    A READING, NOT A GATE: the caller decides whether a missing section is a refusal (`require_shape`) or a row on
    the receipt. The same function answers both, so the receipt and the refusal can never disagree about presence.
    """
    wanted = [section.strip().lower() for section in sections if section.strip()]
    heads: set[str] = set()
    for line in str(text or "").splitlines():
        stripped = line.strip()
        if not stripped.startswith("#"):
            continue
        heads.add(stripped.lstrip("#").strip().lower())
    return [name for name in wanted if name in heads], [name for name in wanted if name not in heads]


def receipt_path(brief: Path, suffix: str) -> Path:
    """The sidecar that binds a brief to its derivation; one derivation, one receipt. PURE."""
    return brief.with_name(brief.name + suffix)


def file_sha16(path: Path) -> str:
    """The first 16 hex characters of a file's sha256 — the width every receipt in this repository records."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:SHA16]


def inside_root(path: Path) -> bool:
    """True when `path` resolves INSIDE this repository. PURE (it reads the filesystem's names, not its bytes)."""
    try:
        return path.expanduser().resolve().is_relative_to(ROOT.resolve())
    except (OSError, RuntimeError):
        return True


def _git(root: Path, *args: str) -> str:
    """Run git in `root`, returning stdout. A git that cannot be read RAISES — an empty set is a pass (C16)."""
    try:
        done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                              timeout=GIT_TIMEOUT_S, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"git {args[0]} could not be run in {root}: {type(exc).__name__}: {exc}") from exc
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} exited {done.returncode} in {root}: {done.stderr.strip()[:200]}")
    return done.stdout


def tracked_blob_ids(root: Path = ROOT) -> set[str]:
    """Every blob id this repository tracks (index AND HEAD), so a COPY of a tracked file is identifiable.

    NOT PURE (it reads git), and deliberately not imported into any pure planner: `git hash-object` answers a
    question about CONTENT, which is the only question that matters here — a repo file copied to /tmp has a new
    address and the same blob id (BUG-1170's shape closed exactly instead of approximately).
    """
    ids: set[str] = set()
    for line in _git(root, "ls-files", "-s").splitlines():
        parts = line.split()
        if len(parts) >= 2:
            ids.add(parts[1])
    for line in _git(root, "ls-tree", "-r", "HEAD").splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] == "blob":
            ids.add(parts[2])
    return ids


def blob_id(path: Path, root: Path = ROOT) -> str:
    """`git hash-object` for `path` — content-addressed, so the answer does not depend on where the file sits."""
    return _git(root, "hash-object", str(path)).strip()


def source_faults(path: Path, block: dict[str, Any], markers: list[str], blobs: set[str] | None = None) -> list[str]:
    """Everything that forbids SENDING this file as material, or [] when the three floors hold.

    The floors are applied in the order that costs least: location, declaration, content, identity.
    """
    faults = channel_faults(block)
    if faults:
        return faults
    channel = declared_channel(block)
    if not path.is_file():
        return [f"CANNOT MEASURE: source {path} is not a readable file"]
    if inside_root(path):
        return [f"REFUSED: source {path} sits INSIDE this repository. A free tier is assumed to retain and may "
                f"train on its inputs, and the declared rule allows ONLY non-proprietary material — repo content is "
                f"named in that prohibition (C3). Copy a PUBLIC document here, or send this job to a LOCAL or PAID "
                f"route; the location rule is necessary and not sufficient, so the content floor runs next"]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"CANNOT MEASURE: source {path} cannot be read as UTF-8 text ({exc}) — an unread source cannot be "
                f"scanned, and an unscanned source is not a clean one (D-2957)"]
    found = sorted({marker.strip().lower() for marker in markers if marker.strip() and marker.strip().lower() in
                    text.lower()})
    if found:
        return [f"REFUSED: source {path} carries declared proprietary marker(s) {', '.join(found)}. The matched "
                f"text is NOT reprinted here: a refusal that quotes the leak is a second export"]
    if len(text.encode("utf-8")) > int(channel["max_source_bytes"]):
        return [f"REFUSED: source {path} is {len(text.encode('utf-8'))} B and the declared channel carries at most "
                f"free_delegate_gate.brief.max_source_bytes ({channel['max_source_bytes']}) per source"]
    if blobs is not None:
        try:
            identity = blob_id(path)
        except RuntimeError as exc:
            return [f"CANNOT MEASURE: the source's content identity cannot be read ({exc}) — the identity floor "
                    f"is the one that catches a repo file under another address"]
        if identity in blobs:
            return [f"REFUSED: source {path} is byte-for-byte the content of a file this repository TRACKS (blob "
                    f"{identity[:SHA16]}). Its address is outside the tree and its BYTES are the repository's — the "
                    f"location floor cannot see that, the identity floor can"]
    return []


def task_faults(task: str, markers: list[str]) -> list[str]:
    """The task travels on the child's command line, so it is scanned by the same matcher as the brief. PURE."""
    if not str(task or "").strip():
        return ["CANNOT MEASURE: the task is empty — a fan-out with no question asks nothing"]
    found = sorted({marker.strip().lower() for marker in markers if marker.strip() and marker.strip().lower()
                    in str(task).lower()})
    if found:
        return [f"REFUSED: the task carries declared proprietary marker(s) {', '.join(found)}. Rewrite the task so "
                f"it names no project, path or identifier (the matched text is not reprinted: a refusal that quotes "
                f"the leak is a second export)"]
    return []


def provenance(block: dict[str, Any], brief: Path, markers: list[str]) -> tuple[int, list[str], dict[str, Any]]:
    """(rc, reasons, record) for the receipt that must accompany a brief. Reads ONE sidecar; writes nothing.

    THE BIND IS THE CONTROL, and it is deliberately narrow so it cannot lie about itself: the receipt must name
    THIS brief as its destination, its recorded digest and byte count must equal the bytes on disk NOW, it may not
    admit a marker, its kind must be one this channel declares, and its sources may not claim a repo path. A
    receipt that describes different bytes is the BUG-1249 shape one layer up — a receipt vouching for another
    run's subject — so it is refused by name rather than repaired.
    """
    faults = channel_faults(block)
    if faults:
        return REFUSE, ["REFUSED: " + fault for fault in faults], {}
    channel = declared_channel(block)
    sidecar = receipt_path(brief, str(channel["receipt_suffix"]))
    if not sidecar.is_file():
        record: dict[str, Any] = {"state": "ABSENT"}
        if bool(channel["require_receipt"]):
            record["sidecar_expected"] = str(sidecar)
            return REFUSE, [f"REFUSED: the brief {brief.name} has no derivation receipt ({sidecar.name}). This is "
                            f"not a verdict on its CONTENT — the marker scan already answered that — but on its "
                            f"ACCOUNTABILITY: without a receipt nobody can say afterwards which bytes left, and "
                            f"free_delegate_gate.brief.require_receipt is declared true. Seal it in one command: "
                            f"python3 scripts/derive_brief.py --seal {brief} --kind <kind>"], record
        return ALLOW, [], record
    try:
        receipt = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return UNKNOWN, [f"CANNOT MEASURE: the receipt {sidecar.name} cannot be read as JSON ({type(exc).__name__}: "
                         f"{exc}) — an unread receipt is not an absent one, and neither is a clean one (D-2957)"], \
            {"state": "UNREADABLE"}
    if not isinstance(receipt, dict):
        return UNKNOWN, [f"CANNOT MEASURE: the receipt {sidecar.name} is not a JSON object"], {"state": "UNREADABLE"}
    destination = str(receipt.get("destination") or "")
    if destination != str(brief.resolve()):
        return REFUSE, [f"REFUSED: the receipt {sidecar.name} names destination {destination!r} and this brief is "
                        f"{brief.resolve()} — a receipt that describes another subject cannot vouch for this one "
                        f"(BUG-1249's shape, one layer up)"], {"state": "MISBOUND"}
    recorded_sha, recorded_bytes = str(receipt.get("destination_sha256_16") or ""), receipt.get("destination_bytes")
    if recorded_sha != file_sha16(brief) or recorded_bytes != brief.stat().st_size:
        return REFUSE, [f"REFUSED: the brief's bytes changed AFTER it was sealed (receipt says "
                        f"{recorded_bytes} B / {recorded_sha}, the file is {brief.stat().st_size} B / "
                        f"{file_sha16(brief)}). Re-derive it, or seal the bytes that actually exist — a receipt "
                        f"bound to the wrong bytes is an audit trail that points at a different file"], {"state": "STALE"}
    admitted = [str(item) for item in receipt.get("markers_found") or []]
    if admitted:
        return REFUSE, ["REFUSED: the receipt ADMITS declared marker(s) " + ", ".join(admitted) + " — a receipt "
                        "that files its own leak is a refusal, never a pass"], {"state": "ADMITTED"}
    kind = str(receipt.get("kind") or "")
    if kind not in declared_kinds(block):
        return REFUSE, [f"REFUSED: the receipt's kind {kind!r} is not declared at "
                        f"free_delegate_gate.brief.kinds ({', '.join(declared_kinds(block))}) — a provenance word "
                        f"this channel does not know is a class outside its vocabulary"], {"state": "UNDECLARED"}
    bytes_out = receipt.get("bytes_out")
    if not isinstance(bytes_out, int) or bytes_out > int(channel["max_bytes"]):
        return REFUSE, [f"REFUSED: the receipt reports {bytes_out!r} B against a declared channel width of "
                        f"{channel['max_bytes']} B"], {"state": "OVERSIZE"}
    sources = receipt.get("sources") or []
    if not isinstance(sources, list):
        return UNKNOWN, ["CANNOT MEASURE: the receipt's `sources` is not a list"], {"state": "UNREADABLE"}
    claimed: list[dict[str, Any]] = []
    for item in sources:
        if not isinstance(item, dict):
            return UNKNOWN, ["CANNOT MEASURE: a receipt source entry is not an object"], {"state": "UNREADABLE"}
        path_claim = str(item.get("path") or "")
        if path_claim and inside_root(Path(path_claim)):
            return REFUSE, [f"REFUSED: the receipt names source {path_claim!r}, which sits INSIDE this repository. "
                            f"The declared rule allows ONLY non-proprietary material, and repo content is named in "
                            f"that prohibition (C3) — a receipt that admits it is an export with a receipt"], \
                {"state": "REPO_SOURCE"}
        try:
            size_claim = int(item.get("bytes") or 0)
        except (TypeError, ValueError):
            return UNKNOWN, ["CANNOT MEASURE: a receipt source entry carries a non-numeric `bytes` — a receipt the "
                             "reader cannot add up is not a receipt this instrument can weigh"], {"state": "UNREADABLE"}
        claimed.append({"name": Path(path_claim).name if path_claim else "",
                        "sha256_16": str(item.get("sha256_16") or "")[:SHA16], "bytes": size_claim})
    try:
        # STRICT DECODE, ON PURPOSE: a repaired decode would report a shape over text nobody wrote, and the shape
        # is the one thing this receipt is asked to describe (the same reason the door's scan is strict).
        brief_text = brief.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return UNKNOWN, [f"CANNOT MEASURE: the brief {brief.name} cannot be read as UTF-8 text ({type(exc).__name__}"
                         f") — a receipt bound to bytes this instrument cannot read is not a pass (D-2957)"], \
            {"state": "UNREADABLE"}
    present, missing = brief_shape(brief_text, declared_sections(block))
    if missing and bool(channel["require_shape"]):
        return REFUSE, [f"REFUSED: the brief is missing declared section(s) {', '.join(missing)} and "
                        f"free_delegate_gate.brief.require_shape is declared true"], {"state": "SHAPELESS"}
    record = {"state": "SEALED", "kind": kind, "assertion": kind in [str(item) for item in
                                                                    channel.get("assertion_kinds") or []],
              "sources_n": len(claimed), "sources_bytes": sum(item["bytes"] for item in claimed),
              "bytes_out": bytes_out, "sections_present": present, "sections_missing": missing,
              "receipt_sha256_16": file_sha16(sidecar)}
    return ALLOW, [], record
