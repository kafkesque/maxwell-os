#!/usr/bin/env python3
"""derive_brief.py — DERIVE or SEAL the brief a free child may see, and write the receipt that binds it.

THE LAW THIS INSTRUMENT OBEYS. `config/escalation_policy.yaml#free_cloud_ladder.sovereignty_rule`: a free tier is
assumed to retain and may train on its inputs, so it "may therefore carry ONLY non-proprietary material: public
documentation, market research, technique comparisons, generic second opinions. It may NOT carry repo content,
owner data, secrets, or a full working-context dump." This tool therefore NEVER exports the repository: it
composes a brief out of PUBLIC material (or seals a brief you authored), refuses a source inside the tree, refuses
a source that carries a declared marker, refuses a source whose CONTENT is a tracked file under another address,
and files a receipt that says exactly which bytes left and under which declared kind (D-3312).

USAGE
  # compose a brief from public material you captured OUTSIDE the tree
  python3 scripts/derive_brief.py --kind public_documentation --task '<the question>' \\
      --source /tmp/public/doc.md --out /tmp/briefs/doc-question.md

  # seal a brief you AUTHORED (its provenance is an assertion, and the receipt says so)
  python3 scripts/derive_brief.py --seal /tmp/briefs/mine.md --kind hand_authored

  # re-check a receipt against the bytes that exist now (the audit, not the gate)
  python3 scripts/derive_brief.py --verify /tmp/briefs/doc-question.md.receipt.json

  python3 scripts/derive_brief.py --selftest

THEN the door carries it, and the door's refusal vocabulary is the authority on whether it may leave:
  python3 scripts/check_free_tier_delegate.py --fanout --provider groq --brief /tmp/briefs/doc-question.md \\
      --task '<the question>'

WHAT THIS TOOL MAY NOT CLAIM. Not that a brief is non-proprietary: it names the KIND the author asserted and the
three floors that held (location, declared markers, content identity). A paraphrase that names no declared marker
passes the content floor — that residual is printed on every refusal path and registered in the decision, never
hidden behind a green word.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# C6: tempfile -> fsync -> os.replace, so an interrupted derivation cannot tear a brief
from pipeline.io_guard import safe_write  # noqa: E402
from scripts.lib.brief_derive import (  # noqa: E402
    ALLOW,
    REFUSE,
    ROOT,
    SHA16,
    UNKNOWN,
    blob_id,
    brief_shape,
    channel_faults,
    declared_channel,
    declared_kinds,
    declared_sections,
    file_sha16,
    inside_root,
    provenance,
    receipt_path,
    source_faults,
    task_faults,
    tracked_blob_ids,
)
from scripts.lib.free_fanout_plan import declared_sovereignty_markers  # noqa: E402

POLICY = ROOT / "config" / "escalation_policy.yaml"
WRITER = "derive_brief.py"

#: THE SELFTEST'S LEDGER, repo-relative because a DECLARED ledger must be (`confined_path` refuses an absolute
#: path — a receipt home outside the tree is not an audit trail), and under `temp/` because that directory is this
#: repository's untracked scratch (.gitignore:38). A control may not append a row to the ledger it is testing, so
#: the fixture index lands here and is removed at the end of the run.
INDEX_FIXTURE = "temp/brief_selftest_index.jsonl"

#: PROMPT TEXT, NOT POLICY VALUES. What may be sent (kinds, sections, caps) is declared in config and read from
#: there; these sentences are this instrument's own phrasing of the answer contract it asks a child to honour, and
#: they are the only strings here that a reviewer must read as prose rather than as a declaration.
ANSWER_CONTRACT = (
    "- answer first, in one sentence",
    "- then the reasoning, each step naming the part of the material it rests on",
    "- write UNKNOWN for anything the material does not settle; a guess must be labelled a guess",
)
BOUNDARY = ("The material above is all you have. You have no tools, no files and no network, so anything it does "
            "not contain is outside your view and must not be asserted.")
TRUNCATION = ("[material truncated at {kept} B by the derivation instrument; {dropped} B were NOT sent]")


def load_policy() -> dict[str, Any]:
    """Read the declared policy; rc 2 rather than a guess when it cannot be read."""
    import yaml

    try:
        data = yaml.safe_load(POLICY.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - C16: log AND refuse
        print(f"CANNOT MEASURE ({WRITER}): {POLICY} unreadable: {type(exc).__name__}: {exc}")
        raise SystemExit(UNKNOWN) from exc
    if not isinstance(data, dict):
        print(f"CANNOT MEASURE ({WRITER}): {POLICY} is not a mapping")
        raise SystemExit(UNKNOWN)
    return data


def gate_block(policy: dict[str, Any]) -> dict[str, Any]:
    """`free_delegate_gate` as a dict, or {} — the ONE read of that block in this file."""
    block = policy.get("free_delegate_gate")
    return block if isinstance(block, dict) else {}


def _fit(text: str, max_bytes: int) -> tuple[str, int, bool]:
    """Cut `text` on a LINE boundary to at most `max_bytes`; returns (text, bytes_dropped, truncated).

    A LINE BOUNDARY, NOT A CHARACTER OFFSET: a byte cut through a multi-byte character would be repaired into
    U+FFFD by the reader and the material would then carry a character nobody wrote (the silent-repair shape).
    """
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text, 0, False
    kept: list[str] = []
    used = 0
    for line in text.splitlines(keepends=True):
        size = len(line.encode("utf-8"))
        if used + size > max_bytes:
            break
        kept.append(line)
        used += size
    trimmed = "".join(kept)
    return trimmed, len(raw) - len(trimmed.encode("utf-8")), True


def _compose_text(block: dict[str, Any], task: str, material: str) -> tuple[str, int, str]:
    """The brief's bytes, built from the DECLARED sections; returns (text, bytes_dropped, notice).

    THE NOTICE IS RESERVED BEFORE THE MATERIAL IS CUT, and that ordering is the whole point: the first version cut
    the assembled body from the front, so the truncation notice — which sits AFTER a long material block — was the
    first thing thrown away, and a brief silently missing a third of its source looked complete (BUG-188's shape).
    The skeleton and the worst-case notice are measured first, the material gets what is left, and the assembled
    body is then asserted to fit rather than hoped to.
    """
    channel = declared_channel(block)
    goal, material_head, answer, cannot_know = declared_sections(block)
    width = int(channel["max_bytes"])
    head = f"# {goal}\n{task.strip()}\n\n# {material_head}\n"
    tail = f"\n\n# {answer}\n" + "\n".join(ANSWER_CONTRACT) + f"\n\n# {cannot_know}\n{BOUNDARY}\n"
    # worst case digits, so a large drop cannot push the notice past the width it was reserved for
    notice_room = len((TRUNCATION.format(kept=width, dropped=10 ** 12) + "\n").encode("utf-8"))
    budget = width - len(head.encode("utf-8")) - len(tail.encode("utf-8")) - notice_room
    if budget <= 0:
        return head + tail, len(material.encode("utf-8")), ""
    kept, dropped, truncated = _fit(material, budget)
    notice = TRUNCATION.format(kept=len((head + kept).encode("utf-8")), dropped=dropped) if truncated else ""
    body = head + kept + (("\n" + notice) if notice else "") + tail
    while len(body.encode("utf-8")) > width:  # DEFENSIVE: a body that overshoots is cut again, notice preserved
        extra = len(body.encode("utf-8")) - width
        kept, more, truncated = _fit(kept, len(kept.encode("utf-8")) - extra)
        dropped += more
        notice = TRUNCATION.format(kept=len((head + kept).encode("utf-8")), dropped=dropped) if truncated else ""
        body = head + kept + (("\n" + notice) if notice else "") + tail
    return body, dropped, notice


def compose(block: dict[str, Any], kind: str, task: str, out: Path, sources: list[Path],
            overwrite: bool) -> int:
    """Write a brief from public sources plus its receipt. Returns the tri-state; writes nothing on a refusal."""
    faults = channel_faults(block)
    if faults:
        print("\n".join(f"REFUSED ({WRITER}): {fault}" for fault in faults))
        return REFUSE
    channel = declared_channel(block)
    kinds = declared_kinds(block)
    if kind not in kinds:
        print(f"REFUSED ({WRITER}): --kind {kind!r} is not declared at free_delegate_gate.brief.kinds "
              f"({', '.join(kinds)}) — a provenance word this channel does not know is a class outside its "
              f"vocabulary, and this instrument may not invent one")
        return REFUSE
    assertions = [str(item) for item in channel.get("assertion_kinds") or []]
    if kind in assertions:
        print(f"REFUSED ({WRITER}): --kind {kind!r} is an ASSERTION kind — it names a brief whose provenance is "
              f"the author's word, so it cannot be COMPOSED here. Write the brief, then seal it: "
              f"python3 scripts/derive_brief.py --seal <brief> --kind {kind}")
        return REFUSE
    if not sources:
        print(f"REFUSED ({WRITER}): --kind {kind!r} names SOURCED material and no --source was given. A composed "
              f"brief whose material came from nowhere is the hand-authored case wearing a sourced kind's word, "
              f"which is the drift this channel exists to make impossible")
        return REFUSE
    problems = task_faults(task, declared_sovereignty_markers(block))
    if problems:
        print("\n".join(f"REFUSED ({WRITER}): {problem}" for problem in problems))
        return REFUSE
    destination = out.expanduser()
    if inside_root(destination):
        print(f"REFUSED ({WRITER}): --out {destination} sits INSIDE this repository. The brief is written OUTSIDE "
              f"the tree (the door refuses an in-tree brief anyway, and a brief in the tree is one commit away "
              f"from being read as repository material)")
        return REFUSE
    if destination.exists() and not overwrite:
        print(f"REFUSED ({WRITER}): --out {destination} already exists and --overwrite was not given. Overwriting "
              f"a sealed brief would silently invalidate the receipt that binds it — name a new file, or pass "
              f"--overwrite and re-seal deliberately")
        return REFUSE
    blobs = tracked_blob_ids()
    markers = declared_sovereignty_markers(block)
    texts: list[str] = []
    for source in sources:
        problems = source_faults(source.expanduser(), block, markers, blobs=blobs)
        if problems:
            print("\n".join(f"REFUSED ({WRITER}): {problem}" for problem in problems))
            return REFUSE
        texts.append(source.expanduser().read_text(encoding="utf-8"))
    material = "\n\n---\n\n".join(texts)
    text, dropped, _notice = _compose_text(block, task, material)
    if len(text.encode("utf-8")) > int(channel["max_bytes"]):
        # THE SKELETON ALONE IS WIDER THAN THE CHANNEL. Emitting it would hand the door a brief its own receipt
        # cannot carry (bytes_out > max_bytes is a refusal), so this refuses HERE and says which number is short
        # rather than writing a file that is already known to be rejected one step later.
        print(f"REFUSED ({WRITER}): the declared width ({channel['max_bytes']} B) cannot hold this brief's own "
              f"skeleton: goal, answer contract and boundary already measure {len(text.encode('utf-8'))} B. "
              f"Nothing was written — a brief wider than its channel is a receipt the door must refuse")
        return REFUSE
    leaked = sorted({marker for marker in markers if marker.strip() and marker.strip().lower() in text.lower()})
    if leaked:
        print(f"REFUSED ({WRITER}): the COMPOSED brief carries declared marker(s) {', '.join(leaked)} — the sources "
              f"passed and the composition did not, which is why the scan runs on what actually leaves. Nothing "
              f"was written. The matched text is not reprinted: a refusal that quotes the leak is a second export")
        return REFUSE
    present, missing = brief_shape(text, declared_sections(block))
    if missing and bool(channel["require_shape"]):
        print(f"REFUSED ({WRITER}): the composed brief is missing declared section(s) {', '.join(missing)}")
        return REFUSE
    safe_write(destination, text, shrink_guard=False)  # the caller named this destination; a derivation is not a
    #                                                   partial state, which is the only thing the guard protects
    receipt = _receipt(block, kind, task, sources, texts, text, destination, dropped, present, missing)
    safe_write(receipt_path(destination, str(channel["receipt_suffix"])),
               json.dumps(receipt, indent=2, sort_keys=True) + "\n", shrink_guard=False)
    ledger = _index(channel, receipt, "compose")
    print(f"SEALED ({WRITER}): kind={kind} bytes_out={len(text.encode('utf-8'))} of "
          f"{channel['max_bytes']} B, sources={len(sources)}, bytes_dropped={dropped}")
    print(f"  brief   {destination}")
    print(f"  receipt {receipt_path(destination, str(channel['receipt_suffix']))}")
    print(f"  index   {ledger}")
    print(f"  sha256_16 {receipt['destination_sha256_16']}")
    return ALLOW


def _index(channel: dict[str, Any], receipt: dict[str, Any], mode: str) -> Path:
    """Append ONE row to the declared receipts ledger and return its path. Crash-safe; suffix-only.

    WHY AN INDEX WHEN THERE IS ALREADY A RECEIPT (D-3312). The receipt is the SUBJECT — it binds the bytes and it
    wins any disagreement — but it lives beside a brief in a temporary directory, and /tmp does not survive a
    reboot. Without this row, a derivation that nobody fanned out would leave NO trace that repository-adjacent
    material had been composed and sealed, and the channel's own census (how much of it rests on an assertion?)
    would be unanswerable. The row is the INDEX: destination, digest, kind, sizes. It re-states nothing the receipt
    does not hold, and where they disagree the receipt is right.
    """
    from scripts.check_free_tier_delegate import (
        confined_path,  # lazy: the door is heavy, and this is a file append
    )
    from scripts.lib.write_guard import append_lines

    ledger = confined_path(str(channel["receipts"]), "free_delegate_gate.brief.receipts")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.touch(exist_ok=True)  # append_lines reads a pre-image; a zero-line ledger is the empty pre-image
    row = dict(receipt)
    row["mode"] = mode
    row["writer"] = WRITER
    append_lines(ledger, [json.dumps(row, sort_keys=True)], writer=WRITER, backup=False)
    return ledger


def _receipt(block: dict[str, Any], kind: str, task: str, sources: list[Path], texts: list[str], text: str,
             destination: Path, dropped: int, present: list[str], missing: list[str]) -> dict[str, Any]:
    """The receipt that binds this brief to this run. Lives BESIDE the brief and never leaves the machine.

    Every field answers a question a later audit asks: WHICH bytes left (destination digest+bytes), under WHICH
    declared kind, FROM WHICH sources (path, digest, size), SCANNED against how many markers and finding how many,
    and with which sections present. The receipt may name repo paths — it is local, and an audit needs the names.
    """
    return {
        "schema_version": "1.0",
        "tool": "scripts/derive_brief.py",
        "tool_sha256_16": file_sha16(Path(__file__)),
        "kind": kind,
        "assertion": kind in [str(item) for item in declared_channel(block).get("assertion_kinds") or []],
        "sources": [{"path": str(source.expanduser().resolve()),
                     "sha256_16": hashlib.sha256(payload.encode("utf-8")).hexdigest()[:SHA16],
                     "bytes": len(payload.encode("utf-8"))} for source, payload in zip(sources, texts, strict=True)],
        "markers_declared": len(declared_sovereignty_markers(block)),
        "markers_found": [],
        "task_sha256_16": hashlib.sha256(task.strip().encode("utf-8")).hexdigest()[:SHA16],
        "bytes_in": sum(len(payload.encode("utf-8")) for payload in texts),
        "bytes_out": len(text.encode("utf-8")),
        "bytes_dropped": dropped,
        "sections_present": present,
        "sections_missing": missing,
        "destination": str(destination.expanduser().resolve()),
        "destination_sha256_16": hashlib.sha256(text.encode("utf-8")).hexdigest()[:SHA16],
        "destination_bytes": len(text.encode("utf-8")),
        "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "writer": WRITER,
    }


def seal(block: dict[str, Any], brief: Path, kind: str) -> int:
    """Write the receipt for a brief that ALREADY exists (authored, or composed elsewhere). Writes only a receipt."""
    faults = channel_faults(block)
    if faults:
        print("\n".join(f"REFUSED ({WRITER}): {fault}" for fault in faults))
        return REFUSE
    channel = declared_channel(block)
    if kind not in declared_kinds(block):
        print(f"REFUSED ({WRITER}): --kind {kind!r} is not declared at free_delegate_gate.brief.kinds "
              f"({', '.join(declared_kinds(block))})")
        return REFUSE
    target = brief.expanduser()
    if not target.is_file():
        print(f"CANNOT MEASURE ({WRITER}): --seal {target} is not a readable file")
        return UNKNOWN
    if inside_root(target):
        print(f"REFUSED ({WRITER}): --seal {target} sits INSIDE this repository — the brief that leaves must live "
              f"outside the tree (the door refuses an in-tree brief by its address, and this refuses to seal one)")
        return REFUSE
    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        print(f"CANNOT MEASURE ({WRITER}): {target} cannot be read as UTF-8 text ({exc})")
        return UNKNOWN
    markers = declared_sovereignty_markers(block)
    leaked = sorted({marker for marker in markers if marker.strip() and marker.strip().lower() in text.lower()})
    if leaked:
        print(f"REFUSED ({WRITER}): the brief carries declared marker(s) {', '.join(leaked)}. Nothing was written; "
              f"the matched text is not reprinted (a refusal that quotes the leak is a second export)")
        return REFUSE
    size = len(text.encode("utf-8"))
    if size > int(channel["max_bytes"]):
        print(f"REFUSED ({WRITER}): the brief is {size} B against a declared channel width of "
              f"{channel['max_bytes']} B")
        return REFUSE
    present, missing = brief_shape(text, declared_sections(block))
    if missing and bool(channel["require_shape"]):
        print(f"REFUSED ({WRITER}): the brief is missing declared section(s) {', '.join(missing)}")
        return REFUSE
    receipt = _receipt(block, kind, "", [], [], text, target, 0, present, missing)
    # A SEALED BRIEF HAS NO COMPOSITION SOURCES, and saying so is the point: `sources: []` plus
    # `assertion: true` is a receipt that reads as "the author vouched for these bytes".
    safe_write(receipt_path(target, str(channel["receipt_suffix"])),
               json.dumps(receipt, indent=2, sort_keys=True) + "\n", shrink_guard=False)
    ledger = _index(channel, receipt, "seal")
    print(f"SEALED ({WRITER}): kind={kind} assertion={receipt['assertion']} bytes_out={size} sha256_16="
          f"{receipt['destination_sha256_16']}")
    print(f"  receipt {receipt_path(target, str(channel['receipt_suffix']))}")
    print(f"  index   {ledger}")
    return ALLOW


def verify(receipt_file: Path) -> int:
    """Re-check a receipt against the bytes that exist NOW, sources included. rc 0 all agree, 1 disagree, 2 unknown."""
    policy = load_policy()
    block = gate_block(policy)
    try:
        receipt = json.loads(receipt_file.expanduser().read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"CANNOT MEASURE ({WRITER}): {receipt_file} cannot be read as JSON ({type(exc).__name__}: {exc})")
        return UNKNOWN
    if not isinstance(receipt, dict):
        print(f"CANNOT MEASURE ({WRITER}): {receipt_file} is not a JSON object")
        return UNKNOWN
    faults = channel_faults(block)
    if faults:
        # WITHOUT THE DECLARATION THIS AUDIT CANNOT NAME THE MARKERS IT IS SCANNING FOR, and a scan with an empty
        # marker set reports every brief clean over text nobody checked (BUG-1170). CANNOT MEASURE, never AGREE.
        print("\n".join(f"CANNOT MEASURE ({WRITER}): {fault}" for fault in faults))
        return UNKNOWN
    destination = Path(str(receipt.get("destination") or ""))
    if not destination.is_file():
        print(f"DISAGREE ({WRITER}): the receipt names destination {destination}, which does not exist")
        return REFUSE
    problems: list[str] = []
    if str(receipt.get("destination_sha256_16") or "") != file_sha16(destination):
        problems.append(f"{destination} is not the file the receipt sealed (digest differs)")
    if receipt.get("destination_bytes") != destination.stat().st_size:
        problems.append(f"{destination} is {destination.stat().st_size} B and the receipt says "
                        f"{receipt.get('destination_bytes')} B")
    markers = declared_sovereignty_markers(block)
    text = destination.read_text(encoding="utf-8")
    leaked = sorted({marker for marker in markers if marker.strip() and marker.strip().lower() in text.lower()})
    if leaked:
        problems.append("the sealed brief now carries declared marker(s) " + ", ".join(leaked))
    for item in receipt.get("sources") or []:
        source = Path(str((item or {}).get("path") or ""))
        if not source.is_file():
            problems.append(f"source {source} no longer exists, so its half of the receipt cannot be re-checked")
            continue
        if file_sha16(source) != str((item or {}).get("sha256_16") or ""):
            problems.append(f"source {source} changed since the brief was derived")
        try:
            if blob_id(source) in tracked_blob_ids():
                problems.append(f"source {source} is now byte-for-byte the content of a tracked file")
        except RuntimeError as exc:
            problems.append(f"source {source} identity unreadable ({exc})")
    if problems:
        print("\n".join(f"DISAGREE ({WRITER}): {problem}" for problem in problems))
        return REFUSE
    print(f"AGREE ({WRITER}): {destination.name} and {len(receipt.get('sources') or [])} source(s) still match "
          f"their receipt (kind={receipt.get('kind')}, sha256_16={receipt.get('destination_sha256_16')})")
    return ALLOW


def selftest() -> int:
    """Known-answer controls over fixtures only. No network, no model, and no write inside the repository."""
    policy = load_policy()
    block = gate_block(policy)
    live_faults = channel_faults(block)
    channel = declared_channel(block)
    markers = declared_sovereignty_markers(block)
    stage = Path(tempfile.mkdtemp(prefix="maxwell_brief_selftest_"))
    #: A CONTROL MAY NOT WRITE INTO THE REPOSITORY. compose() and seal() append a row to the declared receipts
    #: ledger, and with the live channel that ledger is governance/free_delegate_brief.jsonl — so the whole fixture
    #: below is the LIVE declaration with its index pointed at the temp stage. Nothing else is overridden: the
    #: kinds, sections and caps under test are the ones that ship.
    block = {**block, "brief": {**channel, "receipts": str(INDEX_FIXTURE)}}
    channel = declared_channel(block)
    work = stage / "public"
    work.mkdir()
    controls: list[tuple[str, bool, str]] = []

    def control(name: str, ok: bool, detail: str = "") -> None:
        controls.append((name, bool(ok), detail))

    control("the LIVE declaration is readable (kinds, sections, caps, switch, instrument, library)",
            not live_faults, "; ".join(live_faults))
    control("an ABSENT declaration is a fault with a remedy, never a pass",
            channel_faults({}) != [] and "not declared" in channel_faults({})[0])
    control("a declaration missing a key is refused by name",
            any("max_bytes" in fault for fault in channel_faults({"brief": {k: v for k, v in channel.items()
                                                                           if k != "max_bytes"}})))
    clean = stage / "doc.md"
    clean.write_text("Colour spaces describe how a numeric triple maps to light. This note compares two of them.\n",
                     encoding="utf-8")
    dirty = stage / "dirty.md"
    dirty.write_text("A vendor note that happens to name " + markers[0] + " in passing.\n" if markers else "x\n",
                     encoding="utf-8")
    here = ROOT / "CONSTITUTION.md"
    out = stage / "briefs" / "one.md"
    out.parent.mkdir()
    control("a source INSIDE the tree is refused (the address floor)",
            source_faults(here, block, markers) != [])
    control("a source carrying a declared marker is refused, and the SOURCE TEXT is not reprinted",
            bool(markers) and source_faults(dirty, block, markers) != []
            and "vendor note" not in " ".join(source_faults(dirty, block, markers)))
    control("a clean out-of-tree source passes all three floors",
            bool(markers) and source_faults(clean, block, markers, blobs=tracked_blob_ids()) == [])
    control("rc ALLOW for the composed brief", compose(block, sorted(set(declared_kinds(block)) - set(
        str(item) for item in channel.get("assertion_kinds") or []))[0], "compare the two", out, [clean], False) == ALLOW)
    control("the brief on disk is the file the receipt sealed",
            out.is_file() and file_sha16(out) == json.loads(
                receipt_path(out, str(channel["receipt_suffix"])).read_text(encoding="utf-8"))["destination_sha256_16"])
    control("the composed brief carries every declared section",
            brief_shape(out.read_text(encoding="utf-8"), declared_sections(block))[1] == [])
    control("the door's provenance check AGREES with a well-formed receipt",
            provenance(block, out, markers)[0] == ALLOW and provenance(block, out, markers)[2].get("state") == "SEALED")
    stale = stage / "briefs" / "stale.md"
    stale.write_text(out.read_text(encoding="utf-8") + "\nedited after sealing\n", encoding="utf-8")
    safe_write(receipt_path(stale, str(channel["receipt_suffix"])),
               receipt_path(out, str(channel["receipt_suffix"])).read_text(encoding="utf-8"), shrink_guard=False)
    control("a brief edited AFTER sealing is refused (the receipt would point at other bytes)",
            provenance(block, stale, markers)[0] == REFUSE)
    absent = stage / "briefs" / "absent.md"
    absent.write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    control("an unsealed brief is refused while require_receipt is declared true",
            bool(channel["require_receipt"]) and provenance(block, absent, markers)[0] == REFUSE)
    relaxed = dict(channel)
    relaxed["require_receipt"] = False
    relaxed_rc, _, relaxed_record = provenance({"brief": relaxed}, absent, markers)
    control("an unsealed brief is ALLOWED but RECORDED as ABSENT when the switch is off",
            relaxed_rc == ALLOW and relaxed_record.get("state") == "ABSENT")
    big = stage / "big.md"
    big.write_text("".join(f"line {index} of a long public note\n" for index in range(20000)), encoding="utf-8")
    wide = dict(channel)
    wide["max_source_bytes"] = 10 ** 9
    wide_out = stage / "briefs" / "wide.md"
    rc_wide = compose({"brief": wide}, sorted(set(declared_kinds(block)) - set(
        str(item) for item in channel.get("assertion_kinds") or []))[0], "summarise", wide_out, [big], False)
    wide_receipt = json.loads(receipt_path(wide_out, str(wide["receipt_suffix"])).read_text(encoding="utf-8"))
    control("an oversized source is cut on a LINE boundary, stays inside the declared width, and the cut is NAMED",
            rc_wide == ALLOW and wide_receipt["bytes_out"] <= int(wide["max_bytes"])
            and wide_receipt["bytes_dropped"] > 0 and "truncated" in wide_out.read_text(encoding="utf-8"))
    copy_of_repo_file = stage / "copy.md"
    copy_of_repo_file.write_bytes(here.read_bytes())
    control("a repo file COPIED out of the tree is refused by CONTENT IDENTITY (its address obeys, its bytes do not)",
            source_faults(copy_of_repo_file, block, markers, blobs=tracked_blob_ids()) != [])
    control("an undeclared --kind is refused (a class outside the vocabulary)",
            compose(block, "public_documentation_v2", "x", stage / "briefs" / "k.md", [clean], False) == REFUSE)
    control("a SOURCED kind with no source is refused (it would be an assertion wearing a sourced word)",
            compose(block, "public_documentation", "x", stage / "briefs" / "k2.md", [], False) == REFUSE)
    control("an --out inside the tree is refused",
            compose(block, "public_documentation", "x", ROOT / "brief_selftest.md", [clean], False) == REFUSE)
    hand = stage / "authored.md"
    hand.write_text(out.read_text(encoding="utf-8"), encoding="utf-8")
    assertion_kinds = [str(item) for item in channel.get("assertion_kinds") or []]
    control("an ASSERTION kind cannot be COMPOSED (only sealed)",
            bool(assertion_kinds) and compose(block, assertion_kinds[0], "x", stage / "briefs" / "k3.md", [clean],
                                              False) == REFUSE)
    seal_rc = seal(block, hand, assertion_kinds[0]) if assertion_kinds else REFUSE
    seal_receipt = json.loads(receipt_path(hand, str(channel["receipt_suffix"])).read_text(encoding="utf-8"))
    control("a hand-authored brief SEALS with assertion=true and no composition sources",
            seal_rc == ALLOW and seal_receipt["assertion"] is True and seal_receipt["sources"] == [])
    control("--verify AGREES on an untouched pair and DISAGREES once the brief is edited",
            verify(receipt_path(out, str(channel["receipt_suffix"]))) == ALLOW
            and (stale.write_text(out.read_text(encoding="utf-8") + "\nedited\n", encoding="utf-8") or
                 verify(receipt_path(stale, str(channel["receipt_suffix"]))) == REFUSE))
    control("the composed brief names no source PATH (the paths live in the local receipt, not in what leaves)",
            str(work) not in out.read_text(encoding="utf-8"))
    failed = [item for item in controls if not item[1]]
    # THE FIXTURE INDEX IS THIS RUN'S OWN ARTIFACT: leaving it behind would make the next reader wonder which run
    # wrote a row, and a control that leaves state is a control that can pass because of the last run.
    (ROOT / INDEX_FIXTURE).unlink(missing_ok=True)
    shutil.rmtree(stage, ignore_errors=True)
    for name, ok, detail in controls:
        print(("  PASS  " if ok else "  FAIL  ") + name + (("\n        " + detail) if detail and not ok else ""))
    print(f"{WRITER} selftest: {len(controls) - len(failed)}/{len(controls)} controls held")
    return ALLOW if not failed else REFUSE


def main() -> int:
    """CLI: compose | seal | verify | selftest. Every mode prints what it measured and why it refused."""
    parser = argparse.ArgumentParser(description="derive or seal the brief a free child may see (D-3312)")
    parser.add_argument("--kind", default="", help="the declared provenance kind of this brief")
    parser.add_argument("--task", default="", help="the question the child is asked (scanned: it rides the command line)")
    parser.add_argument("--source", action="append", default=[], help="PUBLIC material, captured OUTSIDE the tree")
    parser.add_argument("--out", default="", help="where the brief is written; MUST be outside the repository")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing brief at --out")
    parser.add_argument("--seal", default="", help="write the receipt for a brief that already exists")
    parser.add_argument("--verify", default="", help="re-check a receipt against the bytes that exist now")
    parser.add_argument("--selftest", action="store_true", help="known-answer controls over fixtures only")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.verify:
        return verify(Path(args.verify))
    block = gate_block(load_policy())
    if args.seal:
        if not args.kind:
            print(f"CANNOT MEASURE ({WRITER}): --seal needs --kind (the provenance kind the brief is filed under)")
            return UNKNOWN
        return seal(block, Path(args.seal), args.kind)
    if not (args.kind and args.task and args.out):
        print(f"CANNOT MEASURE ({WRITER}): compose needs --kind, --task and --out (see --help)")
        return UNKNOWN
    return compose(block, args.kind, args.task, Path(args.out), [Path(item) for item in args.source], args.overwrite)


if __name__ == "__main__":
    raise SystemExit(main())
