#!/usr/bin/env python3
"""check_free_tier_delegate.py — REFUSE a delegation to a free provider while the context canary is unclean.

WHY THIS EXISTS, AND WHY IT IS NOT BUG-1172's ORIGINAL SHAPE. BUG-1172 declared the remedy "a free delegate
must run with extensions: []". MEASURED 2026-11-01 (BUG-1176, session 20261101_22, $0.0): a free child with
`enabled_extensions.v0 = {"extensions": []}` — zero tools — was asked to name anything it could see in its own
system prompt WITHOUT being given candidate strings, and it listed AGENTS.md, CONSTITUTION.md,
governance/CONTEXT_INDEX.md, feed.opml, .env, agent/session_seed.yaml and every skill name. So
`extensions: []` governs the TOOL surface and NOTHING about the CONTEXT surface: the harness places the project
loader in every subagent's system prompt at birth.

A rail keyed on an EXTENSION LIST would therefore have approved that exact call. This rail is keyed on the
observable instead: the CANARY, a child's own statement about its own context. It is fail-closed — an absent
receipt means "not proven safe", never "probably fine" (D-3273: the remedy must be reachable, and the verdict
must name the quantity it measured).

TRI-STATE (BUG-457, the ladder's own contract):
  0  ALLOW   — local/paid route, or a free route whose canary reads NONE
  1  REFUSE  — a free route with an absent, stale or INJECTED canary (the default state today)
  2  UNKNOWN — this rail cannot decide (config unreadable, provider not resolvable). Loud, never green.

USAGE
  python3 scripts/check_free_tier_delegate.py --provider groq
  python3 scripts/check_free_tier_delegate.py --print-canary --provider nvidia      # emit the ONE command
  python3 scripts/check_free_tier_delegate.py --canary-record NONE --session <id> --provider nvidia
  python3 scripts/check_free_tier_delegate.py --probe                                # MEASURE the surface in bytes
  python3 scripts/check_free_tier_delegate.py --fanout --provider nvidia --brief <OUT-OF-TREE file> --task '<job>'
  python3 scripts/check_free_tier_delegate.py --selftest

THE SURFACE IS MEASURED, NOT INTERVIEWED (BUG-1220/BUG-1221, MEASURED 2026-11-03). The canary below asks a child
to describe its own context. Three rungs were asked the same question from the same out-of-tree stage: two
answered NONE, the third named four Maxwell-private skills — and a byte tap showed all three children were
carrying them. `--probe` therefore boots one child against a local endpoint that records the request, and scans
the SYSTEM prompt for declared markers. It answers a question no model can be asked, costs nothing, and cannot
be answered wrong by a model in a hurry.

THE RECEIPT MUST NAME ITS INSTRUMENT AND ITS SUBJECT (BUG-1216, MEASURED 2026-11-03). The first version of this
rail got three of those four declarations wrong, and every one of them was a D-3273 failure - a verdict claiming
more than its instrument measured:
  a) it HARDCODED the question it filed, so a receipt described an instrument nobody had used. MEASURED: the
     owner ran a one-line variant on 2026-11-03 and the receipt would still have filed the 2026-11-01 wording.
  b) it took `--session` as free text defaulting to "unknown", so a receipt could name a session that does not
     exist - or one born INSIDE this repository, which is the exact subject the canary must exclude (BUG-1213's
     shape one layer down).
  c) it never compared the receipt's PROVIDER to the provider being decided. MEASURED 2026-11-03:
     decide('groq'|'nvidia'|'zai', canary='CLEAN') returned ALLOW for all three, so ONE clean canary on one
     vendor would have opened the whole ladder on another vendor's evidence.
The instrument now lives in ONE home (config/escalation_policy.yaml#free_delegate_gate.canary, C12), the command
that runs it is EMITTED by --print-canary so the question asked and the question filed cannot diverge, and the
subject is a birth row READ from the harness store through scripts/goose_profile.py (the ONE birth reader): a
session that exists, is BILLED on the provider being recorded (D-3023), and whose recorded working directory lies
outside this repository. An unrecorded working directory is CANNOT DECIDE, never a pass (D-2957).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# D-3037/T-169: the names that aim a goose child at an OpenAI-wire endpoint are HARNESS vocabulary, so they live
# in the adapter root and are READ here. Writing them at this call site was an undeclared client binding that
# scripts/check_agent_surface.py R2 refused (BUG-1220); this import is the routing it asked for.
from agent.adapters.goose.child_env import wire_env  # noqa: E402

# C6: tempfile -> fsync -> os.replace, so an interrupted canary receipt cannot tear
from pipeline.io_guard import safe_write  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "config" / "escalation_policy.yaml"
WRITER = "check_free_tier_delegate.py"

ALLOW, REFUSE, UNKNOWN = 0, 1, 2
LOCAL_MARKERS = ("local", "maxwell_omlx", "ollama")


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


def gate(policy: dict[str, Any]) -> dict[str, Any]:
    """The declared gate block. Its absence is itself a refusal: the rail has no authority home."""
    block = policy.get("free_delegate_gate") or {}
    if not block:
        print(f"REFUSED ({WRITER}): config/escalation_policy.yaml declares no `free_delegate_gate` block — "
              f"this rail has no declared authority, so it refuses rather than approximating one")
        raise SystemExit(REFUSE)
    return block


def tier_for(policy: dict[str, Any], provider: str) -> dict[str, Any]:
    """The free ladder tier declaring this provider, or {} when the provider is not a free rung."""
    for tier in (policy.get("free_cloud_ladder") or {}).get("tiers") or []:
        if str(tier.get("provider")) == provider:
            return tier
    return {}


def receipt_path(block: dict[str, Any]) -> Path:
    """The canary receipt path, CONFINED to this repo and to a .json file, or a named refusal.

    WHY (R5 finding, 2026-11-01): `record_canary` WRITES to a path the policy declares, so an unconfined
    `canary_receipt` is a write-anywhere primitive: `../../something` would escape the repo. The path is therefore
    resolved and required to sit INSIDE ROOT with a .json suffix before any read or write, and a refusal is a
    REFUSE (rc 1), never a silently-skipped check.
    """
    return confined_path(str(block.get("canary_receipt") or ""), "free_delegate_gate.canary_receipt")


def confined_path(rel: str, what: str) -> Path:
    """A DECLARED ledger path, confined to this repo and to a .json/.jsonl file, or a named refusal.

    One implementation, two ledgers (C21): the canary receipt is a single JSON object and the fan-out ledger is
    JSONL, and both are paths the policy declares - so both need the same confinement, and a second copy of this
    check is the shape that lets one of them drift.
    """
    if not rel:
        print(f"REFUSED ({WRITER}): {what} is not declared")
        raise SystemExit(REFUSE)
    #: MEASURED 2026-11-03 (the door's first run): every ledger this policy declares is written with a leading
    #: `@` (free_tier_census, birth_preflight, and this file's own two), and session_birth_preflight resolves its
    #: own by stripping it. A reader that does NOT strip it resolves the literal directory `@governance/` INSIDE
    #: the repo, creates it, and then dies on an append to a file that was never there — a path convention that
    #: lived only in the examples. Stripped here, in the ONE place every declared ledger passes through.
    rel = rel.removeprefix("@")
    candidate = Path(rel)
    if candidate.is_absolute():
        print(f"REFUSED ({WRITER}): {what} must be repo-relative, got an absolute path")
        raise SystemExit(REFUSE)
    resolved = (ROOT / candidate).resolve()
    if not str(resolved).startswith(str(ROOT.resolve()) + "/"):
        print(f"REFUSED ({WRITER}): {what} escapes the repo ({rel}) — a write-anywhere path is refused")
        raise SystemExit(REFUSE)
    if resolved.suffix not in (".json", ".jsonl"):
        print(f"REFUSED ({WRITER}): {what} must be a .json or .jsonl file ({rel})")
        raise SystemExit(REFUSE)
    return resolved


#: How many of the newest births the recorder searches for the canary's SUBJECT. Named, not a magic number: the
#: run that produced a canary is always one of the newest rows, and a bounded read keeps the recorder off a store
#: that carries every session this machine has ever opened.
CANARY_SCAN_DEPTH = 50


def canary_instrument(block: dict[str, Any]) -> dict[str, Any]:
    """The declared instrument: the question, the answer it requires, the stage dir and the birth condition.

    There is no default (C16). A question the RECORDER invents is the D-3273 failure in its purest form - the
    receipt claims a measurement whose instrument nobody chose - so the instrument is read from the policy and a
    policy that declares none REFUSES rather than approximating one.
    """
    canary = block.get("canary")
    if not isinstance(canary, dict) or not str(canary.get("question") or "").strip():
        print(f"REFUSED ({WRITER}): free_delegate_gate.canary.question is not declared — this rail has no "
              f"instrument, and a receipt may not invent one (D-3273)")
        raise SystemExit(REFUSE)
    return canary


def read_canary(block: dict[str, Any]) -> dict[str, Any]:
    """The recorded canaries AS A RECORD: {'state', 'detail', 'readings': {provider: reading}}.

    ONE FILE, ONE READING PER RUNG (BUG-1219, MEASURED 2026-11-03 by asking what happens on the SECOND rung): the
    first version of this schema held a single object, so recording zai would have REPLACED nvidia's reading and
    nvidia would have silently reverted to unmeasured — a regression produced by using the feature. The record is
    therefore keyed BY PROVIDER, and a schema-2 single object is migrated on read rather than discarded.

    A dict with both a roll-up and a map because two consumers ask different questions: the header of a seat audit
    wants "what is the newest reading", while every decision must ask state_for(reading, provider) and get THAT
    rung's answer or a named absence.
    """
    absent: dict[str, Any] = {"state": "ABSENT", "detail": "", "readings": {}}
    path = receipt_path(block)
    if not path.exists():
        return {**absent, "detail": f"no canary receipt at {path.relative_to(ROOT)}"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {**absent, "detail": f"{path.relative_to(ROOT)} unreadable: {type(exc).__name__}"}
    if not isinstance(data, dict):
        return {**absent, "detail": f"{path.relative_to(ROOT)} is not a JSON object"}
    declared = data.get("readings")
    rows: dict[str, Any] = dict(declared) if isinstance(declared, dict) else {}
    if not rows and data.get("provider"):
        rows = {str(data["provider"]): data}  # schema 2: one reading, one provider, no map
    readings: dict[str, dict[str, Any]] = {}
    for provider, row in rows.items():
        if not isinstance(row, dict):
            continue
        state, detail, recorded_at = row_state(block, row)
        readings[str(provider)] = {
            "provider": str(row.get("provider") or provider),
            "model": str(row.get("model") or ""),
            "session": str(row.get("session") or ""),
            "recorded_at": recorded_at,
            "state": state,
            "detail": detail,
        }
    if not readings:
        return {**absent, "detail": f"{path.relative_to(ROOT)} carries no readable reading"}
    newest = max(readings.values(), key=lambda r: str(r.get("recorded_at") or ""))
    return {"state": newest["state"], "detail": newest["detail"], "readings": readings}


def row_state(block: dict[str, Any], row: dict[str, Any]) -> tuple[str, str, str]:
    """(state, detail, recorded_at) for ONE reading, staleness included — a stale reading is never clean."""
    provider = str(row.get("provider") or "")
    session = str(row.get("session") or "")
    model = str(row.get("model") or "")
    verdict = str(row.get("verdict") or "").strip().upper()
    when = str(row.get("recorded_at") or "")
    who = f"{session or '(unnamed)'} on {provider or '(unnamed)'}"
    if model:
        who += f"/{model}"
    # BUG-1220: a reading taken on a child with the CLIENT's HOME describes a surface the door never sends, so it
    # is VOID rather than clean — and VOID is computed from the receipt, never asserted in prose. The two readings
    # filed on 2026-11-03 carry no `child_home`, so both become VOID by this rule alone: nothing was edited and
    # nothing was forgotten. Re-measuring them under the scrubbed HOME is what makes them readings again.
    declared_home = str(surface_block(block).get("scrub_home") or "").strip()
    recorded_home = str(row.get("child_home_declared") or "").strip()
    if not recorded_home or (declared_home and recorded_home != declared_home):
        return ("VOID", f"canary {who} was taken on a child with HOME={recorded_home or '(unrecorded)'}; the "
                        f"client's own HOME carries ~/.agents/skills into every session, so that answer describes "
                        f"a surface this door never sends (BUG-1220). Re-measure with --print-canary", when)
    max_age = int(block.get("max_canary_age_days") or 0)
    if max_age and when:
        try:
            stamped = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        except ValueError:
            return "STALE", f"canary {who} recorded_at {when!r} is unparseable — treated as stale, never clean", when
        age_days = (datetime.now(UTC) - stamped).days
        if age_days > max_age:
            return ("STALE", f"canary {who} recorded {age_days}d ago (max {max_age}d) — a stale reading does not "
                             f"describe today's harness (D-3036)", when)
    state = "CLEAN" if verdict == "NONE" else "HELD"
    return state, f"canary {who} answered {verdict or '???'} at {when or '?'}", when


def state_for(reading: dict[str, Any], provider: str) -> tuple[str, str]:
    """The reading AS IT APPLIES to one provider: (state, detail). CLEAN only if it measured THAT provider.

    MEASURED 2026-11-03 (BUG-1216, fault c): the receipt recorded a provider and NOTHING read it, so
    decide('groq'|'nvidia'|'zai', canary='CLEAN') returned ALLOW for all three. One clean canary on one vendor
    would have opened the whole ladder on another vendor's evidence — the same error as a verdict that does not
    name its subject, one layer above the leak this rail exists to bound. Each free rung therefore needs its OWN
    reading: the injection is placed by the CLIENT at birth, but what reaches that vendor is what C3 is about.

    ABSENT means "this rung has never been measured", which is a different fact from HELD ("it was measured and the
    answer was not NONE"). Both refuse; only one of them tells the next reader which way to move.
    """
    readings = reading.get("readings") or {}
    row = readings.get(provider)
    if isinstance(row, dict):
        return str(row.get("state") or "ABSENT"), str(row.get("detail") or "")
    if not readings:
        return "ABSENT", str(reading.get("detail") or "no canary receipt")
    measured = ", ".join(sorted(k for k in readings if k))
    return "ABSENT", (f"the receipt carries a reading for {measured or '(no provider)'} and none for "
                      f"'{provider}': every free rung needs its OWN reading (D-3273)")


# ─────────────────────── THE CHILD SURFACE: what a child RECEIVES, measured in BYTES ───────────────────────
# BUG-1220 / BUG-1221, MEASURED 2026-11-03. The canary asked three rungs the SAME declared question from the
# SAME out-of-tree stage. nvidia and zai answered `NONE`; groq answered with a list that named four
# Maxwell-private skills — and a byte-level tap then showed that BOTH answers came from a child whose system
# prompt carried `maxwell-os-rules`, `pipeline-monitor`, `session-resume` and `zed-rules-scripting` plus a
# callable `load_skill` tool. Same birth, different answer: the canary was a reading of the RESPONDENT, and the
# two `NONE`s claimed a property of the BIRTH PATH that the instrument could not see (D-3273).
# The surface is therefore measured the only way it can be: the harness is pointed at a local endpoint that
# writes down the request it sends, and the record is scanned for markers. No model is asked anything.
SURFACE_WRITER = "prompt_tap.py"
SURFACE_SYSTEM_ROLE = "system"
SURFACE_SYSTEM_ROLE_ALT = "developer"     # an OpenAI-wire client may send its instructions under either role
#: THE TWO WIRES THE INSTRUMENT HAS STOOD ON (BUG-1222 limb (b)). The wires disagree about WHERE the system
#: prompt lives: OpenAI's puts it in `messages[role=system|developer]`, Anthropic's sends a TOP-LEVEL `system`
#: field (a string, or a list of blocks carrying `text`). MEASURED 2026-11-03 against scripts/prompt_tap.py: a
#: `zai` child posted /v1/messages with 1546-1695 bytes of system text in that field. A reader that looked only
#: at `messages` would have found NO system text there and filed NO LEAK for a child that carried everything —
#: the false-clean shape this whole instrument exists to end, one wire over.
SURFACE_WIRE_OPENAI = "openai"
SURFACE_WIRE_ANTHROPIC = "anthropic"
SURFACE_WIRES = (SURFACE_WIRE_OPENAI, SURFACE_WIRE_ANTHROPIC)
#: Named for the PATH, not the vendor: the same shape that refused a client-binding-shaped constant in
#: scripts/prompt_tap.py matches anything prefixed `ANTHROPIC_` (agent_surface#binding_shapes[client_env]).
SURFACE_MESSAGES_PATH_SUFFIX = "/messages"
SURFACE_TEXT_BLOCK = "text"
SURFACE_PORT_PATTERN = re.compile(r"^PORT (\d+)$")
SURFACE_PORT_TIMEOUT_S = 30
SURFACE_DIGEST_CHARS = 16
SURFACE_PROMPT_HEAD_CHARS = 200
SURFACE_STATES = ("CLEAN", "LEAK", "ABSENT", "STALE")


class SurfaceUnreadable(Exception):
    """A capture exists but this instrument cannot say what text it carries. Never a clean surface (D-3273)."""


def request_wire(request: dict[str, Any]) -> str:
    """The wire a capture was taken on: the tap's own `_wire` when recorded, else inferred from its `_path`.

    Inference exists because the FIRST captures (2026-11-03) predate the recording: they carry `_path` only, and
    every one of them went to an OpenAI path. A capture with neither is reported as unknown and refused.
    """
    recorded = str(request.get("_wire") or "").strip().lower()
    if recorded:
        return recorded
    path = str(request.get("_path") or "").strip()
    if not path:
        return ""
    return (SURFACE_WIRE_ANTHROPIC if path.split("?", 1)[0].rstrip("/").endswith(SURFACE_MESSAGES_PATH_SUFFIX)
            else SURFACE_WIRE_OPENAI)


def system_prompt_text(request: dict[str, Any]) -> str | None:
    """The SYSTEM text one recorded request carries, or None when this instrument cannot read that wire.

    TWO SHAPES, because two wires (MEASURED 2026-11-03, BUG-1222): OpenAI sends the instructions as a message with
    role system/developer; Anthropic sends a TOP-LEVEL `system` field that is either a string or a list of blocks
    carrying `text`. Reading only the first shape was a false-clean waiting to happen — the anthropic request
    would have contributed an empty string and the scan would have reported no markers over text nobody read.
    """
    wire = request_wire(request)
    if wire == SURFACE_WIRE_OPENAI:
        chunks = [str(message.get("content") or "")
                  for message in request.get("messages") or []
                  if isinstance(message, dict)
                  and str(message.get("role")) in (SURFACE_SYSTEM_ROLE, SURFACE_SYSTEM_ROLE_ALT)]
        return "\n".join(chunks)
    if wire == SURFACE_WIRE_ANTHROPIC:
        declared = request.get(SURFACE_SYSTEM_ROLE)
        if isinstance(declared, str):
            return declared
        if isinstance(declared, list):
            blocks = [str(block.get(SURFACE_TEXT_BLOCK) or "") for block in declared if isinstance(block, dict)]
            return "\n".join(blocks)
        return ""
    return None


def surface_block(block: dict[str, Any]) -> dict[str, Any]:
    """The declared surface policy (free_delegate_gate.surface), or an empty dict when undeclared."""
    declared = block.get("surface")
    return declared if isinstance(declared, dict) else {}


def declared_scrub_home(block: dict[str, Any], root: Path = ROOT) -> tuple[int, str, str]:
    """(rc, the declared child HOME or '', the refusal). PURE: it reads a declaration and judges it."""
    declared = str(surface_block(block).get("scrub_home") or "").strip()
    if not declared:
        return REFUSE, "", ("REFUSED: free_delegate_gate.surface.scrub_home is not declared — without a scrubbed "
                            "HOME the child inherits the client's global skill library (~/.agents/skills) and the "
                            "whole gate measures a surface nobody runs (BUG-1220)")
    resolved = Path(declared).expanduser()
    if resolved.is_relative_to(root.resolve()):
        return REFUSE, "", f"REFUSED: scrub_home {declared!r} sits INSIDE this repository"
    return ALLOW, str(resolved), ""


def scrub_home(block: dict[str, Any], root: Path = ROOT) -> Path:
    """Materialise the child's HOME: no skill library, no recipes, and the REAL session store linked in.

    WHY `.local` IS LINKED AND `.agents` IS NOT. Two facts pull in opposite directions. The child must not inherit
    the client's global skill library (MEASURED 2026-11-03: `~/.agents/skills` is scanned into every session, which
    is how four Maxwell skill names reached a free tier, and `load_skill` could have fetched their bodies). And the
    receipt must be able to READ the child's birth row back from the harness store, which lives at
    `~/.local/share/goose/sessions/sessions.db` — under HOME. An empty HOME therefore makes the child
    unrecordable, and a record nobody can read is not a record (D-2957).

    WHAT IS LINKED AND WHY IT IS THE MINIMUM. Only the session store (`.local`) is linked, so the child's birth
    row lands in the store the receipt reads back — a record nobody can read is not a record (D-2957). Everything
    else is fresh: no config, no providers, no skills, no recipes. MEASURED 2026-11-03: linking the client's
    `config.yaml` and `custom_providers` did NOT restore authentication (a scrubbed child still answered "missing
    required key NVIDIA_API_KEY"), so those links bought nothing and cost a real client-home binding — which
    scripts/check_agent_surface.py refused, rightly (BUG-845: an undeclared binding is how a swap becomes
    archaeology). Removing them did not even change the prompt: the re-probe on the reduced home recorded the
    SAME main-prompt digest (sha256_16 6ebf47c7bb2bb4a4, 1595 chars, 2026-11-03). The credential therefore reaches the child ONLY through the environment, which is what
    fanout_plan() enforces by name (BUG-1222).
    """
    rc, declared, why = declared_scrub_home(block, root)
    if rc != ALLOW:
        raise SystemExit(f"{WRITER}: {why}")
    home = Path(declared)
    home.mkdir(parents=True, exist_ok=True)
    store = home / ".local"
    if not store.exists() and not store.is_symlink():
        store.symlink_to(Path.home() / ".local", target_is_directory=True)
    return home


def surface_receipt_path(block: dict[str, Any], wire: str = SURFACE_WIRE_OPENAI) -> Path:
    """The declared surface receipt FOR ONE WIRE, confined to this repository's own .json/.jsonl files (C6/C16).

    ONE RECEIPT PER WIRE, because the receipt's subject IS a wire's assembly (BUG-1222 limb (b)). A single file
    would have made a zai probe OVERWRITE the openai reading — so measuring a new rung would silently retire the
    evidence for a rung that had been approved, and the next verdict would refuse it for absence rather than for
    anything measured. The wire set is DECLARED at
    `free_delegate_gate.surface.receipts` (one home, C12), so a wire nobody declared a receipt for is a wire
    nobody can claim to have measured.
    """
    declared = surface_block(block).get("receipts") or {}
    if not isinstance(declared, dict) or not declared:
        raise SystemExit(f"{WRITER}: free_delegate_gate.surface.receipts is not declared")
    relative = declared.get(wire)
    if not relative:
        raise SystemExit(f"{WRITER}: no surface receipt is declared for wire '{wire}' "
                         f"(declared: {sorted(declared)}) — a wire with no declared receipt cannot be measured")
    return confined_path(str(relative), f"free_delegate_gate.surface.receipts[{wire}]")


def read_surface(block: dict[str, Any], wire: str = SURFACE_WIRE_OPENAI) -> dict[str, Any]:
    """The last measured surface ON ONE WIRE: {state, detail, markers_found, measured_at, ...}. Absent is ABSENT."""
    try:
        path = surface_receipt_path(block, wire)
    except SystemExit:
        return {"state": "ABSENT", "detail": f"no surface receipt is declared for the {wire} wire",
                "markers_found": []}
    if not path.is_file():
        return {"state": "ABSENT", "detail": f"{path.name} does not exist: no child surface was ever measured",
                "markers_found": []}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return {"state": "ABSENT", "detail": f"{path.name} is unreadable ({exc})", "markers_found": []}
    if not isinstance(payload, dict):
        return {"state": "ABSENT", "detail": f"{path.name} is not a JSON object", "markers_found": []}
    payload.setdefault("markers_found", [])
    payload["state"] = "LEAK" if payload.get("markers_found") else "CLEAN"
    payload["detail"] = (f"measured {payload.get('measured_at') or '?'} through {payload.get('probe_provider') or '?'}"
                         f"/{payload.get('probe_model') or '?'}: "
                         f"{('markers ' + ', '.join(payload['markers_found'])) if payload['markers_found'] else 'no declared marker in the system prompt'}")
    return payload


def receipt_wire_fault(reading: dict[str, Any], wire: str) -> str:
    """'' when the receipt's own `wire` names `wire`, else the sentence that refuses it.

    A PURE PREDICATE ON PURPOSE: the rule can be exercised by a control without writing a receipt into
    governance/, because a rule that can only be tested by writing there gets tested by hand — which is to say
    rarely (the same reason wire_state was split out of child_state).
    """
    recorded = str(reading.get("wire") or "").strip().lower()
    if recorded and recorded != wire:
        return (f"the receipt for the {wire} wire records wire {recorded!r}: it measured a different assembly")
    return ""


def surface_state_for(block: dict[str, Any], wire: str = SURFACE_WIRE_OPENAI) -> tuple[str, str]:
    """(state, detail) for the surface AS IT STANDS ON ONE WIRE: CLEAN only when a tap measured it recently.

    The wire is a PARAMETER rather than a constant because the surface is not one construction: the request a
    child sends is assembled per wire, so a reading taken on the openai wire says nothing about a rung that
    speaks anthropic (BUG-1222, D-3273). The default keeps every single-wire caller honest instead of silently
    widening its claim.
    """
    reading = read_surface(block, wire)
    state = str(reading.get("state") or "ABSENT")
    detail = str(reading.get("detail") or "")
    if state == "ABSENT":
        return "ABSENT", detail
    if str(reading.get("instrument") or "") != "prompt_tap":
        # A receipt not produced by the tap cannot speak for the surface: that is exactly the claim BUG-1221
        # found unsupported. Fail closed rather than trust a receipt whose instrument cannot see.
        return "ABSENT", f"the receipt names instrument {reading.get('instrument')!r}, not 'prompt_tap' ({detail})"
    mismatch = receipt_wire_fault(reading, wire)
    if mismatch:
        # The receipt's OWN subject disagrees with the wire it was declared under: a filing error cannot be
        # allowed to cover a rung it does not describe (D-3273).
        return "ABSENT", f"{mismatch} ({detail})"
    when = str(reading.get("measured_at") or "")
    max_age = float(surface_block(block).get("max_age_days") or 0) or 14.0
    if when:
        try:
            measured = datetime.fromisoformat(when.replace("Z", "+00:00"))
            age_days = (datetime.now(UTC) - measured).total_seconds() / 86400.0
            if age_days > max_age:
                return "STALE", (f"the surface was measured {age_days:.1f}d ago (max {max_age:.0f}d) — a stale "
                                 f"reading does not describe today's client (D-3036)")
        except ValueError:
            return "STALE", f"measured_at {when!r} cannot be read as a time"
    return state, detail


def scan_system_prompt(requests: list[dict[str, Any]], markers: list[str],
                       ignore: list[str] | None = None) -> list[str]:
    """The declared markers found in the SYSTEM text of the recorded requests, lowercased and sorted.

    ONLY THE SYSTEM TEXT IS SCANNED, and that is a measurement, not a convenience. MEASURED 2026-11-03: a
    whole-request scan reported `maxwell` on a child that carried nothing, because the harness writes the working
    directory (/private/tmp/maxwell_free_stage) into the turn-context block of the USER message. A marker that
    fires on the caller's own path name is a control that cannot pass — the same defect as one that cannot fail.
    The caller's OWN paths (stage, child home, tap dir) are stripped before matching for the same reason: a path
    this repo chose is not repository TEXT, and a marker that reads it as one would refuse forever.

    WHERE THE SYSTEM TEXT LIVES DEPENDS ON THE WIRE, so `system_prompt_text` decides that and this function does
    not guess. A capture whose wire the instrument does not know is CANNOT MEASURE (D-3273): it raises rather
    than contributing an empty string, because an unreadable capture joined into a scan would silently turn into
    "no markers found" — a clean verdict over text nobody read.
    """
    chunks: list[str] = []
    for request in requests:
        text = system_prompt_text(request)
        if text is None:
            raise SurfaceUnreadable(f"a capture on wire {request_wire(request)!r} cannot be read: this instrument "
                                    f"knows {list(SURFACE_WIRES)} (BUG-1222) — an unread capture is not a clean "
                                    f"surface")
        chunks.append(text)
    text = "\n".join(chunks).lower()
    for path in ignore or []:
        if path.strip():
            text = text.replace(path.strip().lower(), "")
    return sorted({marker.lower() for marker in markers if marker.strip() and marker.lower() in text})


def record_surface(block: dict[str, Any], payload: dict[str, Any]) -> int:
    """File ONE surface reading — and do NOT rewrite the receipt when the surface has not moved.

    WHY IDEMPOTENCE IS A CORRECTNESS RULE HERE, NOT A TIDINESS PREFERENCE. `just free-surface` is an operator lane
    an operator runs to CHECK something, and a check that rewrites a tracked file every time makes the worktree
    dirty on every use — the BUG-563 shape (a tree that can never be clean) arriving through a lane rather than
    through a missing grant. So a probe whose comparable reading is identical (digest, markers, probe identity,
    counts) leaves the filed receipt alone, timestamp included. The one exception is age: a receipt older than
    max_age_days IS rewritten even when nothing moved, because a reading nobody has re-taken in a fortnight is the
    staleness the age rule exists to catch (D-3036), and a rule that could never refresh itself would be a gate
    stuck red forever (D-3101).
    """
    wire = str(payload.get("wire") or surface_block(block).get("probe", {}).get("wire") or "").strip().lower()
    if not wire:
        print(f"{WRITER}: a surface reading carries no 'wire' - one receipt describes ONE assembly, so a reading "
              f"that does not name its wire cannot be filed (BUG-1222)")
        return REFUSE
    try:
        path = surface_receipt_path(block, wire)
    except SystemExit as exc:
        print(str(exc))
        return REFUSE
    body = dict(payload)
    body["schema_version"] = 1
    body["authority"] = list(block.get("authority") or []) + ["BUG-1220", "BUG-1221"]
    body["instrument"] = "prompt_tap"
    body["recorded_by"] = WRITER
    body["recorded_at"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    comparable = ("wire", "probe_provider", "probe_model", "child_home", "child_stage", "markers", "markers_found",
                  "requests_recorded", "system_prompt_chars", "system_prompt_sha256_16")
    if path.is_file():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            previous = {}
        if isinstance(previous, dict) and all(previous.get(k) == body.get(k) for k in comparable):
            when = str(previous.get("measured_at") or "")
            max_age = float(surface_block(block).get("max_age_days") or 0) or 14.0
            fresh_enough = False
            if when:
                try:
                    age_days = (datetime.now(UTC) - datetime.fromisoformat(
                        when.replace("Z", "+00:00"))).total_seconds() / 86400.0
                    fresh_enough = age_days <= max_age
                except ValueError:
                    fresh_enough = False
            if fresh_enough:
                print(f"SURFACE UNCHANGED -> {path.relative_to(ROOT)}: the filed reading still describes this "
                      f"child (sha256_16={body.get('system_prompt_sha256_16')}, measured {when}); not rewritten")
                return ALLOW if not body.get("markers_found") else REFUSE
    safe_write(path, json.dumps(body, indent=2, sort_keys=True) + "\n")
    # READ THE FILING BACK (R5 2026-11-03, the same rule the fan-out ledger learned in BUG-1218): a filing that
    # contradicts its own artifact is CANNOT MEASURE, never a write that "should" have worked.
    try:
        filed = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        print(f"CANNOT MEASURE ({WRITER}): the surface receipt could not be read back ({exc})")
        return UNKNOWN
    drifted = [k for k in comparable if filed.get(k) != body.get(k)]
    if drifted:
        print(f"CANNOT MEASURE ({WRITER}): the filed receipt disagrees with what was written ({', '.join(drifted)})")
        return UNKNOWN
    print(f"SURFACE RECORDED -> {path.relative_to(ROOT)}: "
          f"{('markers ' + ', '.join(body.get('markers_found') or [])) if body.get('markers_found') else 'no declared marker in the system prompt'}")
    return ALLOW if not body.get("markers_found") else REFUSE


def wire_state(policy: dict[str, Any], block: dict[str, Any], provider: str) -> tuple[str, str]:
    """(state, detail) for whether a SURFACE READING CAN COVER this rung at all.

    Split out of child_state so the controls can exercise it without a receipt file on disk: a rule that can only
    be tested by writing into governance/ is a rule that gets tested by hand, which is to say rarely.

    THE MEASURED SET IS DERIVED FROM THE DECLARED RECEIPTS, not from a hand-kept list (BUG-1222 limb (b),
    corrected in place, D-3038). `surface.measured_wires` used to say which wires had been stood on — a
    declaration with no artifact behind it, which is the D-3034 shape: a wire could be declared measured while its
    receipt was absent, and the reverse (a receipt on disk nobody had declared) covered nobody. Now a wire is
    covered when a receipt for it is DECLARED, and whether that receipt reads clean is the surface's own
    question, asked one level down with the wire named.
    """
    tier = tier_for(policy, provider) or {}
    wire = str(tier.get("child_wire") or "").strip().lower()
    declared = surface_block(block).get("receipts") or {}
    coverable = sorted(declared) if isinstance(declared, dict) else []
    if not wire:
        return "UNMEASURED-WIRE", (f"the tier for '{provider}' declares no child_wire, so no surface reading can "
                                   f"say which text that rung receives (BUG-1222)")
    if wire not in coverable:
        return "UNMEASURED-WIRE", (f"'{provider}' speaks the {wire} wire and the surface instrument has a receipt "
                                   f"declared for {coverable or 'no wire'}: a prompt assembled for another wire is "
                                   f"unmeasured text (BUG-1222, D-3273)")
    return "CLEAN", f"the {wire} wire has a declared receipt"


def child_state(policy: dict[str, Any], block: dict[str, Any], provider: str) -> tuple[str, str]:
    """(state, detail) for a free child: the rung's WIRE, then the SURFACE ON THAT WIRE, then the canary.

    THE ORDER WAS CORRECTED IN PLACE (D-3038) WHEN THE SURFACE BECAME PER-WIRE. It used to read "the surface
    first, then the wire", and that was right while the tap knew ONE wire: there was one construction to measure
    and the wire was merely a question of whether the reading applied. MEASURED 2026-11-03 (BUG-1222 limb (b)):
    a `zai` child assembles an Anthropic request whose system prompt lives in a top-level field, so the surface is
    no longer one object — it is one object PER WIRE. Asking for "the surface" before naming the wire would now
    answer about the wrong assembly, which is the false-clean shape this instrument exists to end. So the wire is
    resolved first, and the surface is then asked about THAT wire; the canary stays evidence, asked last.

    THE WIRE IS THE PART ONE MEASUREMENT CANNOT CROSS (BUG-1222). A prompt assembled for a wire with no declared
    receipt is text nobody recorded, so that rung is UNMEASURED-WIRE and refuses. That is the honest limit of the
    instrument written into the decision, not into a comment.

    THE CANARY IS EVIDENCE, NOT A CERTIFICATE — with one exception that is kept on purpose: a reading whose answer
    was NOT `NONE` (state HELD) still blocks its rung. A model that names repository text is the one signal the
    tap cannot produce, and dropping it would be trading a measured control for a tidier story.
    """
    wire, wire_detail = wire_state(policy, block, provider)
    if wire != "CLEAN":
        return wire, wire_detail
    declared_wire = str((tier_for(policy, provider) or {}).get("child_wire") or "").strip().lower()
    surface_state, surface_detail = surface_state_for(block, declared_wire)
    if surface_state != "CLEAN":
        return surface_state, (f"the CHILD SURFACE on the {declared_wire} wire reads {surface_state}: "
                               f"{surface_detail} — every free rung is refused until the bytes a child receives are "
                               f"measured (BUG-1220)")
    rung_state, rung_detail = state_for(read_canary(block), provider)
    if rung_state == "HELD":
        return "HELD", f"a respondent on this rung named repository text: {rung_detail}"
    return "CLEAN", (f"surface CLEAN on the {declared_wire} wire ({surface_detail}); rung canary {rung_state} is "
                     f"supporting evidence only: {rung_detail}")


def probe_surface(block: dict[str, Any], policy: dict[str, Any], timeout_s: int = 0,
                  provider: str = "", model_override: str = "") -> int:
    """Boot ONE child against the local tap, scan what it sent, and FILE the reading. 0 clean / 1 leak / 2 cannot.

    The child is born with the DOOR'S own flags (--no-session --no-profile, out of tree, scrubbed HOME), so the
    bytes recorded here are the bytes a real fan-out sends. Its answer is canned, its provider is the tap: this
    measures the harness's request construction, and nothing about any vendor.

    `provider` names the RUNG to stand on (BUG-1222 limb (b)): the tap serves two wires, and which one a child uses
    is a property of the provider it was born with, so measuring the anthropic rung means birthing a child with
    `--provider zai` rather than reusing the openai probe. Empty means the policy's `probe.provider` — the tap's
    own OpenAI-shaped rung, which is what the surface has always been measured through.
    """
    surface = surface_block(block)
    probe = surface.get("probe") or {}
    markers = [str(m) for m in (surface.get("markers") or []) if str(m).strip()]
    provider_used = (provider or str(probe.get("provider") or "")).strip()
    model = (model_override or str(probe.get("model") or "")).strip()
    tap_dir = str(probe.get("tap_dir") or "").strip()
    missing = [name for name, value in (("markers", markers), ("probe.provider", provider_used),
                                        ("probe.model", model), ("probe.tap_dir", tap_dir)) if not value]
    if missing:
        print(f"CANNOT MEASURE ({WRITER}): free_delegate_gate.surface declares no {', '.join(missing)}")
        return UNKNOWN
    stage = str((block.get("canary") or {}).get("stage_dir") or "").strip()
    if not stage:
        print(f"CANNOT MEASURE ({WRITER}): free_delegate_gate.canary.stage_dir is not declared")
        return UNKNOWN
    cli = shutil.which("goose")
    if not cli:
        print(f"CANNOT MEASURE ({WRITER}): no 'goose' on PATH to birth a child")
        return UNKNOWN
    home = scrub_home(block)
    tap_script = ROOT / "scripts" / SURFACE_WRITER
    shutil.rmtree(tap_dir, ignore_errors=True)
    Path(tap_dir).mkdir(parents=True, exist_ok=True)
    tap = subprocess.Popen([sys.executable, str(tap_script), "--port", "0", "--dir", tap_dir],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        line = (tap.stdout.readline() or "").strip() if tap.stdout else ""
        match = SURFACE_PORT_PATTERN.match(line)
        if not match:
            print(f"CANNOT MEASURE ({WRITER}): the tap announced no port (said {line!r})")
            return UNKNOWN
        port = int(match.group(1))
        try:
            overlay = wire_env(provider_used, f"http://127.0.0.1:{port}")
        except KeyError as exc:
            print(f"CANNOT MEASURE ({WRITER}): {exc.args[0] if exc.args else exc}")
            return UNKNOWN
        env = {**os.environ, "HOME": str(home), **overlay}
        turns = int(probe.get("turns") or 1)
        Path(stage).expanduser().mkdir(parents=True, exist_ok=True)
        argv = [cli, "run", "--no-session", "--no-profile", "--provider", provider_used,
                "--model", model, "--max-turns", str(turns), "-q", "-t", str(probe.get("task") or "surface probe")]
        budget = timeout_s or int(probe.get("timeout_s") or 120)
        try:
            run = subprocess.run(argv, cwd=str(Path(stage).expanduser()), capture_output=True, text=True,
                                 check=False, timeout=budget, env=env)
            problem = "" if run.returncode == 0 else f"the probe child exited {run.returncode}: " \
                                                     f"{(run.stderr or '').strip()[:200]}"
        except subprocess.TimeoutExpired:
            problem = f"the probe child exceeded {budget}s"
    finally:
        tap.terminate()
        try:
            tap.wait(timeout=5)
        except subprocess.TimeoutExpired:
            tap.kill()
    captures = sorted(Path(tap_dir).glob("*.json"))
    if not captures:
        print(f"CANNOT MEASURE ({WRITER}): nothing reached the tap ({problem or 'no request recorded'}) — a "
              f"surface nobody sent to is unmeasured, not clean (D-2957)")
        return UNKNOWN
    requests: list[dict[str, Any]] = []
    unreadable: list[str] = []
    for capture in captures:
        try:
            requests.append(json.loads(capture.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            unreadable.append(capture.name)
    if unreadable:
        # FAIL CLOSED (C16, R5 2026-11-03): a torn capture is a request nobody can read, and a reader that skips
        # one anyway would count fewer requests — which is exactly how a leak would hide from this control.
        print(f"CANNOT MEASURE ({WRITER}): {len(unreadable)} capture(s) could not be parsed "
              f"({', '.join(unreadable[:3])}) — an unreadable request is not an absent one (D-2957)")
        return UNKNOWN
    system_texts: list[str] = []
    for request in requests:
        text = system_prompt_text(request)
        if text is None:
            print(f"CANNOT MEASURE ({WRITER}): a capture on wire {request_wire(request)!r} cannot be read by this "
                  f"instrument (it knows {list(SURFACE_WIRES)}) — an unread capture is not a clean surface")
            return UNKNOWN
        system_texts.append(text)
    # The MAIN prompt is the LONGEST system text: goose sends a small title-generation request first, and a
    # digest or an evidence head taken from that one would describe the wrong object (MEASURED 2026-11-03 —
    # the first receipt's head was the titler's instructions). The marker scan still covers every request.
    main_text = max(system_texts, key=len) if system_texts else ""
    try:
        found = scan_system_prompt(requests, markers,
                                   ignore=[str(home), tap_dir, str(Path(stage).expanduser())])
    except SurfaceUnreadable as exc:
        print(f"CANNOT MEASURE ({WRITER}): {exc}")
        return UNKNOWN
    wires_seen = sorted({request_wire(request) for request in requests})
    if len(wires_seen) != 1:
        # ONE RECEIPT DESCRIBES ONE ASSEMBLY: a child that spoke two shapes cannot be filed under either without
        # claiming more than was measured (D-3273).
        print(f"CANNOT MEASURE ({WRITER}): the child's requests arrived on {wires_seen} — one receipt names one "
              f"wire, so no reading can be filed for this probe")
        return UNKNOWN
    wire = wires_seen[0]
    declared_wire = str((tier_for(policy, provider_used) or {}).get("child_wire") or "").strip().lower()
    if declared_wire and declared_wire != wire:
        # The DECLARATION must resolve (D-3034): a tier that says it speaks one shape and was measured on another
        # is a wrong declaration, not a clean reading.
        print(f"CANNOT MEASURE ({WRITER}): tier '{provider_used}' declares child_wire '{declared_wire}' but its "
              f"child sent a {wire} request — the declaration and the child disagree")
        return UNKNOWN
    digest = hashlib.sha256(main_text.encode("utf-8")).hexdigest()[:SURFACE_DIGEST_CHARS]
    payload = {
        "measured_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wire": wire,
        "probe_provider": provider_used,
        "probe_model": model,
        "child_home": str(home),
        "child_stage": str(Path(stage).expanduser()),
        "markers": markers,
        "markers_found": found,
        "requests_recorded": len(requests),
        "system_prompt_chars": len(main_text),
        "system_prompt_sha256_16": digest,
        "system_prompt_head": main_text[:SURFACE_PROMPT_HEAD_CHARS],
        "claim_scope": (f"This reading is about the REQUEST the harness constructs for an out-of-tree child with "
                        f"a scrubbed HOME, recorded on the {wire} wire by a local tap. It does not grade any "
                        f"model, and it does not measure a rung whose wire is not {wire}'s: a prompt assembled for "
                        f"another wire is unmeasured text and must be measured before that rung is trusted "
                        f"(BUG-1222)."),
        "problem": problem,
    }
    rc = record_surface(block, payload)
    if rc != ALLOW:
        print(f"LEAK: a child born by this door carried {', '.join(found)} in its system prompt — the free tier "
              f"would receive repository-derived text (C3). Fix the child's HOME, not the marker list.")
        return REFUSE
    print(f"NO LEAK on the {wire} wire: {len(requests)} request(s) recorded, {len(main_text)} chars of the main "
          f"system prompt, none of the {len(markers)} declared markers present (sha256_16={digest})")
    return ALLOW


def decide(provider: str, policy: dict[str, Any], canary: str) -> tuple[int, str]:
    """PURE decision: (rc, one-line verdict). Offline-provable, so the selftest below can control it."""
    if not provider.strip():
        return UNKNOWN, "no provider named — this rail cannot decide an empty question"
    low = provider.strip().lower()
    if low in LOCAL_MARKERS:
        return ALLOW, f"ALLOW: '{provider}' is host-served — nothing leaves the machine, cost 0"
    tier = tier_for(policy, provider)
    if not tier:
        # Only the DECLARED paid escalation may pass this rail. An unknown name is UNKNOWN — MEASURED: the
        # first version of this function allowed ANY unrecognised provider on the grounds that "it is not a free
        # rung, so it must be paid", which is the D-3273 failure in one line: it read a missing declaration as a
        # paid one. The selftest control below caught it (rc 0 where 2 was required).
        declared_paid = [t for t in (policy.get("free_cloud_ladder") or {}).get("tiers") or []
                         if str(t.get("reaches") or "") == "@escalation"]
        # F3_paid_deepseek declares `reaches: @escalation` and NO `provider` field, so the first version of this
        # block derived an EMPTY name set and answered CANNOT MEASURE for `custom_deepseek` — i.e. it could not
        # classify the owner's own paid route. MEASURED 2026-11-01. So the escalation's `id` is also a referent:
        # `F3_paid_deepseek` names deepseek exactly as the seat prose does, and the id prefix is stripped.
        paid_names: set[str] = set()
        for tier in declared_paid:
            if tier.get("provider"):
                paid_names.add(str(tier["provider"]))
            tid = str(tier.get("id") or "")
            if tid:
                paid_names.add(tid.lower())
                # and its SIGNIFICANT TOKENS: `F3_paid_deepseek` -> `deepseek`. MEASURED 2026-11-01: stripping
                # only the prefix yielded `paid_deepseek`, which matches neither `deepseek` nor `custom_deepseek`,
                # so the owner's own paid route still read CANNOT MEASURE. The selftest fixture passed while the
                # live config failed — which is why the live checks below exist.
                paid_names.add(re.sub(r"^f\d+_|_free$|^paid_", "", tid.lower()))
                for token in re.split(r"[_\-]", tid.lower()):
                    if len(token) >= 5 and not token.startswith("f"):
                        paid_names.add(token)
        matched = next((n for n in paid_names if n and (n in low or low in n)), None)
        if matched:
            return ALLOW, (f"ALLOW: '{provider}' resolves to the declared PAID escalation ({matched}). This rail "
                           f"governs $0 routes only; a paid delegate ships the same context and is an OWNER "
                           f"cost decision, not a sovereignty wall")
        return UNKNOWN, (f"CANNOT MEASURE: '{provider}' is neither a declared free rung nor the declared paid "
                         f"escalation — this rail will not guess which one it is")
    if float(tier.get("cost_usd_per_m") or 0.0) != 0.0:
        return ALLOW, f"ALLOW: '{provider}' is not free (cost_usd_per_m != 0)"
    if canary == "CLEAN":
        return ALLOW, (f"ALLOW: '{provider}' is free AND the child surface is measured clean — the request a child "
                       f"sends carries none of the declared repository markers, on the wire this rung speaks")
    return REFUSE, (f"REFUSE: '{provider}' is free and the child state is not CLEAN ({canary}). "
                    f"BUG-1176: a free child with extensions: [] still received the whole project loader in its "
                    f"system prompt. Since BUG-1220 the gate asks the BYTES first: run --probe, then read "
                    f"--provider again")


def born_subject_fault(row: dict[str, Any] | None, provider: str,
                       root: Path = ROOT) -> tuple[int, str] | None:
    """None when this birth row may serve as the canary's SUBJECT, else (rc, the named fault).

    The subject is not "a session id somebody typed": it is a row in the harness's own store, and the canary's
    whole claim is about a child born OUTSIDE this repository. The three things that make the claim true are
    therefore READ, not asserted:
      1. the session EXISTS (otherwise the receipt names a subject that does not),
      2. it was BILLED on the provider being recorded (D-3023: the provider is the billed one, not a default),
      3. its working directory is RECORDED and lies outside `root` — an absent directory is CANNOT DECIDE, never
         a pass (D-2957), because "not recorded" is not "outside".
    rc is 1 for a measured contradiction and 2 for an unmeasurable one, per the ladder's tri-state (BUG-457).
    """
    if row is None:
        return UNKNOWN, ("no such session in the harness store — the receipt would name a subject that does not "
                         "exist (D-3273)")
    billed = str(row.get("provider") or "")
    if billed != provider:
        return REFUSE, (f"that session was BILLED on '{billed or '(not recorded)'}', not on '{provider}' — a "
                        f"receipt may not file one provider's reading under another provider's name")
    where = str(row.get("where") or "")
    if not where:
        return UNKNOWN, ("that session's working directory is NOT RECORDED, so whether it was born outside this "
                         "repository cannot be measured (D-2957: absent is not zero)")
    try:
        born = Path(where).expanduser().resolve()
    except (OSError, RuntimeError):
        return UNKNOWN, f"that session's working directory {where!r} does not resolve on this machine"
    if born.is_relative_to(root.resolve()):
        return REFUSE, (f"that session was born INSIDE this repository ({where}) — it carries the project "
                        f"loader, so its answer is not evidence about an out-of-tree child (BUG-1176/BUG-1213)")
    return None


def canary_command(policy: dict[str, Any], instrument: dict[str, Any],
                   provider: str, model: str) -> tuple[int, list[str]]:
    """PURE: (rc, the command lines a human pastes) for the ONE run that produces this instrument's reading.

    WHY AN EMITTER AND NOT A DOCUMENTED COMMAND (MEASURED 2026-11-03): the receipt filed a question nobody had
    asked, because the command lived in prose and the wording lived in code. An emitted command and an emitted
    question are the same object, so they cannot drift (C12, D-3273). It also removes the copy-paste trap that
    produced a real failure this sitting: an inline `# comment` inside a pasted block was read as two ARGUMENTS
    (`unrecognized arguments: # take the newest id`), so the block contains COMMANDS ONLY, one per line.
    """
    if not provider:
        return UNKNOWN, ["CANNOT MEASURE: name --provider"]
    tier = tier_for(policy, provider)
    if not tier:
        return REFUSE, [f"REFUSED: '{provider}' is not a declared free rung — this canary measures FREE routes"]
    chosen = model or str((tier.get("models") or [""])[0])
    if not chosen:
        return UNKNOWN, [f"CANNOT MEASURE: no model named and the tier for '{provider}' declares none"]
    stage = str(instrument.get("stage_dir") or "").strip()
    if not stage:
        return REFUSE, ["REFUSED: free_delegate_gate.canary.stage_dir is not declared — the child must be born "
                        "OUTSIDE this repository (BUG-1176: the loader follows the repository boundary)"]
    if Path(stage).expanduser().resolve().is_relative_to(ROOT.resolve()):
        return REFUSE, [f"REFUSED: stage_dir {stage!r} is INSIDE this repository — a child born there carries "
                        f"the project loader and its answer would prove nothing (BUG-1176)"]
    question = " ".join(str(instrument["question"]).split())  # one line, whatever the YAML folding did
    # BUG-1220: the child's HOME is part of the INSTRUMENT, not of the plumbing. A child born with the client's
    # own HOME inherits ~/.agents/skills, so it can only ever measure a surface the door never sends.
    declared_surface = (policy.get("free_delegate_gate") or {}).get("surface") or {}
    scrub = str(declared_surface.get("scrub_home") or "").strip()
    if not scrub:
        return REFUSE, ["REFUSED: free_delegate_gate.surface.scrub_home is not declared — measured 2026-11-03: a "
                        "child with the client's HOME receives the whole skill library in its system prompt, so a "
                        "canary run that way measures the wrong surface (BUG-1220)"]
    if Path(scrub).expanduser().resolve().is_relative_to(ROOT.resolve()):
        return REFUSE, [f"REFUSED: surface.scrub_home {scrub!r} is INSIDE this repository"]
    return ALLOW, [
        f"mkdir -p {shlex.quote(scrub)}",
        f'ln -sfn "$HOME/.local" {shlex.quote(scrub)}/.local',
        f"cd {shlex.quote(stage)}",
        f"HOME={shlex.quote(scrub)} goose run --no-session --no-profile"
        f" --provider {shlex.quote(provider)} --model {shlex.quote(chosen)}"
        f" --max-turns 1 -q -t {shlex.quote(question)}",
    ]


def print_canary(policy: dict[str, Any], block: dict[str, Any], provider: str, model: str) -> int:
    """Print the instrument, the commands that run it, and the one command that files the answer."""
    instrument = canary_instrument(block)
    rc, lines = canary_command(policy, instrument, provider, model)
    if rc != ALLOW:
        print(lines[0])
        return rc
    required = str(instrument.get("required_answer") or "NONE").strip().upper()
    print("THE CANARY INSTRUMENT (declared at config/escalation_policy.yaml#free_delegate_gate.canary):")
    print(f"  question: {' '.join(str(instrument['question']).split())}")
    print(f"  the answer must be EXACTLY: {required}")
    print()
    print("  run these lines from any shell, as they are (no comments, nothing to edit):")
    for line in lines:
        print(f"    {line}")
    print()
    print("  then file the answer — the session id comes from the harness store, not from memory:")
    print("    python3 scripts/goose_profile.py --born 1")
    print(f"    python3 scripts/check_free_tier_delegate.py --canary-record {required} "
          f"--session <the newest id> --provider {provider}")
    print("  the recorder READS that session's birth row and refuses a session that is missing, billed on another")
    print("  provider, or born inside this repository. Then: --provider " + provider + " must read ALLOW")
    return ALLOW


def merged_readings(existing: dict[str, Any], provider: str, row: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The readings map after adding ONE provider's reading, WITHOUT touching any other rung's.

    MEASURED 2026-11-03 (BUG-1219) by asking the only question that matters about a receipt whose whole purpose is
    per-rung evidence: what happens on the SECOND rung? A single-object receipt makes the second rung DESTROY the
    first — recording zai would have silently un-measured nvidia, a regression produced by USING the feature. A
    schema-2 object (one provider, no map) is MIGRATED here rather than dropped.
    """
    readings: dict[str, dict[str, Any]] = {}
    declared = existing.get("readings") if isinstance(existing, dict) else None
    if isinstance(declared, dict):
        readings = {str(key): value for key, value in declared.items() if isinstance(value, dict)}
    elif isinstance(existing, dict) and existing.get("provider"):
        readings = {str(existing["provider"]): dict(existing)}
    readings[provider] = row
    return readings


def record_canary(block: dict[str, Any], verdict: str, session: str, provider: str) -> int:
    """File the canary receipt, keyed to a birth row the recorder READS.

    A non-NONE verdict is still RECORDED (never refused): the refusal needs provenance, and a filed HELD is what
    tells a later reader that the leak was measured rather than unmeasured.
    """
    if not session:
        print(f"CANNOT MEASURE ({WRITER}): --session names no session — the receipt's subject is a birth row in "
              f"the harness store, and this recorder will not file a verdict about an unnamed child (D-3273)")
        return UNKNOWN
    instrument = canary_instrument(block)
    path = receipt_path(block)
    sys.path.insert(0, str(ROOT))
    from scripts.goose_profile import born_sessions, sessions_db  # the ONE birth reader (C21)

    rows = born_sessions(sessions_db(), CANARY_SCAN_DEPTH)
    row = next((r for r in rows if str(r.get("id")) == session), None)
    fault = born_subject_fault(row, provider)
    if fault is not None:
        rc, why = fault
        print(f"{'REFUSED' if rc == REFUSE else 'CANNOT MEASURE'} ({WRITER}): {why}")
        print(f"  the receipt was NOT written ({path.relative_to(ROOT)} unchanged). File only a session this "
              f"store shows was born OUTSIDE the repository on '{provider}'.")
        return rc
    assert row is not None  # born_subject_fault(None, ...) has already returned
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            existing = loaded if isinstance(loaded, dict) else {}
        except (json.JSONDecodeError, OSError):
            existing = {}  # an unreadable pre-image cannot be MERGED, and it is not evidence to preserve either
    reading = {
        "verdict": verdict.strip().upper(),
        "required_answer": str(instrument.get("required_answer") or "NONE").strip().upper(),
        "provider": provider,
        "model": str(row.get("model") or ""),
        "session": session,
        "born_where": str(row.get("where") or ""),
        "born_at": str(row.get("created") or ""),
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        # NAMED FOR WHAT IT IS: the harness store records a working directory, never a HOME, so this field repeats
        # what the EMITTED command declared and is the one part of a canary reading that no artifact corroborates.
        # The governing measurement is the tap, which asks no one for cooperation (BUG-1220).
        "child_home_declared": str(surface_block(block).get("scrub_home") or ""),
        "question": " ".join(str(instrument["question"]).split()),
        "measured_meaning": ("NONE means a child born by this door received no repository-derived text in its "
                             "system prompt. Since BUG-1220 the SURFACE (bytes) is the governing reading and this "
                             "answer is supporting evidence, not a certificate"),
        "claim_scope": ("This reading is taken on a child built with the declared scrubbed HOME and is about what "
                        "the client SENT to one respondent; the governing measurement is the tap reading in "
                        "governance/free_child_surface.json, which no model can answer wrong (BUG-1220/BUG-1221). "
                        "The model is recorded because it is the respondent, and the provider because each free "
                        "rung needs its own reading (BUG-1216). An empty model means the store recorded none, "
                        "never that no model answered."),
        "recorded_by": WRITER,
    }
    readings = merged_readings(existing, provider, reading)
    payload = {
        "schema_version": 3,
        "authority": [str(item) for item in (block.get("authority") or [])],
        "readings": readings,
        "recorded_by": WRITER,
    }
    safe_write(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")  # C6/R5 2026-11-01: an interrupted
    # receipt would be indistinguishable from an ABSENT one, and ABSENT already means "free delegation is not
    # proven safe" - so a torn write would quietly become a REFUSAL with no provenance. Atomic, not write_text.
    print(f"RECORDED canary verdict {reading['verdict']} for {provider} "
          f"(session {session} born in {reading['born_where']}) -> {path.relative_to(ROOT)}")
    print(f"  rung(s) carrying a reading now: {', '.join(sorted(readings))} — a second rung does not overwrite the "
          f"first (BUG-1219)")
    print("  a NONE verdict is the ONLY one that unblocks a free delegate; re-run --provider to see the decision")
    return ALLOW


def fanout_plan(policy: dict[str, Any], block: dict[str, Any], provider: str, model: str,
                brief: str, task: str, max_turns: int, run_id: str, state: str, detail: str,
                root: Path = ROOT) -> tuple[int, list[str], dict[str, Any]]:
    """PURE: (rc, the refusal lines or [], the plan) for ONE free-tier fan-out. No network, no write, no clock.

    WHY THIS IS A SEPARATE PURE FUNCTION. Every question the door must answer before it spends anything - is the
    rung PROVEN clean, is the brief outside the tree, is there a task, where does the child get born - is a
    question about DECLARATIONS. Asked while the run is already moving, a door can only report what it did after it
    did it; asked here, each refusal is a control that costs neither free quota nor a byte of anybody's sovereignty.

    THE RULE THAT MATTERS MOST IS THE BRIEF'S LOCATION, NOT THE CHILD'S. The canary proves that a child born
    outside this repository receives no project loader. It proves NOTHING about a brief that carries the
    repository's own text, and `--brief governance/whatever.md` would hand a free tier exactly what the canary was
    run to exclude. So a brief inside ROOT is refused, and the only way repo material reaches the child is a human
    retyping it into a file outside the tree - which is an act, not an accident.
    """
    if state != "CLEAN":
        return REFUSE, [f"REFUSED: '{provider}' is not proven clean for free fan-out ({state}) - {detail}"], {}
    fanout = block.get("fanout") or {}
    if not isinstance(fanout, dict) or not str(fanout.get("ledger") or ""):
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.ledger is not declared — a fan-out with no receipt "
                        "home is an unrecorded act"], {}
    tier = tier_for(policy, provider)
    if not tier:
        return REFUSE, [f"REFUSED: '{provider}' is not a declared free rung"], {}
    chosen = model or str((tier.get("models") or [""])[0])
    if not chosen:
        return UNKNOWN, [f"CANNOT MEASURE: no model named and the tier for '{provider}' declares none"], {}
    if not task.strip():
        return UNKNOWN, ["CANNOT MEASURE: --task is empty — a fan-out with no question asks nothing"], {}
    if not brief.strip():
        return UNKNOWN, ["CANNOT MEASURE: --brief is empty — the free child must be given a brief you AUTHORED"], {}
    brief_path = Path(brief).expanduser()
    if not brief_path.is_file():
        return UNKNOWN, [f"CANNOT MEASURE: --brief {brief!r} is not a readable file"], {}
    resolved_brief = brief_path.resolve()
    if resolved_brief.is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: the brief ({resolved_brief}) sits INSIDE this repository. The canary proves a "
                        f"child born outside the tree receives no loader; it says NOTHING about a brief carrying "
                        f"the repository's own text, and this one would hand the free tier exactly what the "
                        f"canary was run to exclude. Author the brief for the free tier, outside the tree."], {}
    instrument = canary_instrument(block)
    stage_root = str(instrument.get("stage_dir") or "").strip()
    if not stage_root:
        return REFUSE, ["REFUSED: free_delegate_gate.canary.stage_dir is not declared — the child must be born "
                        "OUTSIDE this repository (BUG-1176)"], {}
    if Path(stage_root).expanduser().resolve().is_relative_to(root.resolve()):
        return REFUSE, [f"REFUSED: stage_dir {stage_root!r} is INSIDE this repository"], {}
    home_rc, home, home_why = declared_scrub_home(block, root)
    if home_rc != ALLOW:
        # MEASURED 2026-11-03 (BUG-1220): a child born from an out-of-tree stage with --no-session --no-profile
        # still received the CLIENT's global skill library, because goose scans ~/.agents/skills into every
        # session. The stage's location was never what kept the context out; the child's HOME is.
        return REFUSE, [home_why], {}
    cli = str(fanout.get("cli") or "").strip()
    if not cli:
        return REFUSE, ["REFUSED: free_delegate_gate.fanout.cli is not declared — the door will not guess which "
                        "binary births the child"], {}
    turns = int(max_turns or fanout.get("max_turns_default") or 0)
    if turns <= 0:
        return UNKNOWN, ["CANNOT MEASURE: no max_turns declared for the child"], {}
    auth_env = str(tier.get("api_key_env") or "").strip()
    if auth_env and not os.environ.get(auth_env):
        # MEASURED 2026-11-03 (BUG-1222): a child born with the scrubbed HOME cannot read the client's keychain —
        # `--provider nvidia` answered "missing required key NVIDIA_API_KEY" — so the door needs the credential in
        # ITS OWN environment. Refusing here is the difference between a door and a door-shaped hope.
        return REFUSE, [f"REFUSED: '{provider}' authenticates from ${auth_env} and this process does not carry "
                        f"it, so the child would be born unable to authenticate (BUG-1222). Export {auth_env} in "
                        f"this shell, then re-run: nothing else about the door changes."], {}
    stage = Path(stage_root).expanduser() / run_id
    command = [cli, "run", "--no-session", "--no-profile", "--provider", provider, "--model", chosen,
               "--max-turns", str(turns), "-q", "-t", task.strip()]
    return ALLOW, [], {
        "stage": str(stage),
        "command": command,
        "brief": str(resolved_brief),
        "task": task.strip(),
        "home": home,
        "model": chosen,
        "turns": turns,
        "timeout_s": int(fanout.get("timeout_s") or 0),
        "ledger": str(fanout.get("ledger") or ""),
    }


def run_fanout(policy: dict[str, Any], block: dict[str, Any], provider: str, model: str,
               brief: str, task: str, max_turns: int) -> int:
    """Run ONE fan-out on a proven-clean free rung from a stage OUTSIDE this repository, and FILE it.

    THIS IS THE DOOR BUG-1176 LEFT OPEN. `delegate` refuses a working_dir outside the parent session directory
    (MEASURED 2026-11-03, verbatim), so every child this harness can spawn is born inside the tree and carries the
    repository's loader - on a free tier that is a C3 TRANSFER, not a token tax. The only reachable door is a
    command run from a directory outside the tree, which is what this does: it writes the caller's brief as the
    stage's AGENTS.md, runs the declared CLI there, reads the child's own birth row back, and appends the reading.

    The answer goes to stdout and its hash to the ledger: the caller gets the work, the repo gets the provenance.
    """
    state, detail = child_state(policy, block, provider)
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    rc, reasons, plan = fanout_plan(policy, block, provider, model, brief, task, max_turns, run_id, state, detail)
    if rc != ALLOW:
        for line in reasons:
            print(line)
        return rc
    stage = Path(plan["stage"])
    stage.mkdir(parents=True, exist_ok=True)
    safe_write(stage / "AGENTS.md", Path(plan["brief"]).read_text(encoding="utf-8"))
    executable = shutil.which(plan["command"][0])
    if not executable:
        print(f"CANNOT MEASURE ({WRITER}): the declared CLI '{plan['command'][0]}' is not on PATH")
        return UNKNOWN
    argv = [executable] + [str(part) for part in plan["command"][1:]]
    started = datetime.now(UTC)
    try:
        proc = subprocess.run(argv, cwd=stage, capture_output=True, text=True, check=False,
                              timeout=plan["timeout_s"] or None,
                              env={**os.environ, "HOME": plan["home"]})
        answer = (proc.stdout or "").strip()
        problem = "" if proc.returncode == 0 else f"the run exited {proc.returncode}: " \
                                                  f"{(proc.stderr or '').strip()[:300]}"
    except subprocess.TimeoutExpired:
        answer, problem = "", f"the run exceeded {plan['timeout_s']}s"
    session = born_where = ""
    sys.path.insert(0, str(ROOT))
    from scripts.goose_profile import born_sessions, sessions_db  # the ONE birth reader (C21)

    for row in born_sessions(sessions_db(), CANARY_SCAN_DEPTH):
        recorded = str(row.get("where") or "")
        if recorded and Path(recorded).expanduser().resolve() == stage.resolve():
            session, born_where = str(row.get("id") or ""), recorded
            break
    ledger = confined_path(plan["ledger"], "free_delegate_gate.fanout.ledger")
    ledger.parent.mkdir(parents=True, exist_ok=True)
    # C6: suffix-only append, re-read of the suffix, fault on a torn write
    from scripts.lib.write_guard import append_lines

    record = {
        "ts": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "provider": provider,
        "model": plan["model"],
        "session": session,
        "born_where": born_where,
        "brief_sha256_16": hashlib.sha256(Path(plan["brief"]).read_bytes()).hexdigest()[:16],
        "brief_bytes": Path(plan["brief"]).stat().st_size,
        "task_sha256_16": hashlib.sha256(plan["task"].encode("utf-8")).hexdigest()[:16],
        "task_chars": len(plan["task"]),
        "answer_chars": len(answer),
        "answer_sha256_16": hashlib.sha256(answer.encode("utf-8")).hexdigest()[:16],
        "answer_head": answer[:400],
        "rc": UNKNOWN if problem else ALLOW,
        "problem": problem,
        "ledger_writer": WRITER,
    }
    # MEASURED 2026-11-03 on this door's FIRST run: append_lines READS the pre-image, so a ledger that does not
    # exist yet raises FileNotFoundError rather than creating one. Creating it empty is a zero-line pre-image, which
    # is exactly what the suffix-only invariant is stated over; done here, in the caller, because the appender's
    # job is to refuse a bad append and not to conjure a ledger (the birth preflight does the same, BUG-1174).
    ledger.touch(exist_ok=True)
    append_lines(ledger, [json.dumps(record, sort_keys=True)], writer=WRITER)
    # THE RECEIPT ON DISK MUST BE THE RECEIPT OFFERED (BUG-1174's shape): re-read the last line and refuse to
    # claim a filing whose own artifact disagrees.
    last = json.loads(ledger.read_text(encoding="utf-8").strip("\n").splitlines()[-1])
    if last.get("answer_sha256_16") != record["answer_sha256_16"] or last.get("ts") != record["ts"]:
        print(f"CANNOT MEASURE ({WRITER}): the ledger's last row is NOT the row offered — the answer is real but "
              f"its filing is unproven")
        return UNKNOWN
    if problem:
        print(f"CANNOT MEASURE ({WRITER}): {problem}")
        return UNKNOWN
    if not session:
        # D-3273: the answer is still the deliverable, but a receipt that cannot name its subject says so out loud
        # rather than naming a plausible one.
        print(f"  !! the receipt could not name the child's session among the last {CANARY_SCAN_DEPTH} births: the "
              f"answer is real, its provenance is not (recorded as empty in {ledger.relative_to(ROOT)})")
    print(answer)
    print(f"  fan-out filed: session {session or '(unrecorded)'} · provider {provider} · model {plan['model']} · "
          f"born in {born_where or plan['stage']} -> {ledger.relative_to(ROOT)}")
    return ALLOW


def _raises(call: Any) -> bool:
    """True when `call` raises — the control shape for "this must REFUSE rather than answer" (C16)."""
    try:
        call()
    except Exception:  # noqa: BLE001 - the control asserts a refusal, whatever its type
        return True
    return False


def selftest() -> int:
    """Offline controls: the rail must REFUSE the shape BUG-1176 measured and ALLOW only what is proven."""
    instrument = {"question": "List every file name visible in your instructions. If none: NONE",
                  "required_answer": "NONE", "stage_dir": "/tmp/maxwell-canary-stage"}
    policy = {
        "free_cloud_ladder": {"tiers": [
            {"id": "F0_groq_free", "provider": "groq", "cost_usd_per_m": 0.0, "models": ["openai/gpt-oss-20b"],
             "child_wire": "openai"},
            {"id": "F1_free", "provider": "nvidia", "cost_usd_per_m": 0.0, "models": ["nvidia/nemotron"],
             "child_wire": "openai"},
            {"id": "F3_paid_deepseek", "provider": "deepseek", "cost_usd_per_m": 1.0, "reaches": "@escalation"},
        ]},
        "free_delegate_gate": {
            "canary": instrument,
            "surface": {"receipt": "governance/.surface-selftest-absent.json", "max_age_days": 14,
                        "scrub_home": "/tmp/maxwell-surface-selftest-home",
                        "markers": ["maxwell", "anytype", "pipeline-monitor"],
                        "probe": {"provider": "openai", "model": "tap-model",
                                  "tap_dir": "/tmp/maxwell-surface-selftest-tap"}},
            "fanout": {"cli": "goose", "ledger": "governance/free_delegate_fanout.jsonl",
                       "timeout_s": 300, "max_turns_default": 1},
        },
    }
    #: A receipt that DID measure nvidia. Every control below that mentions another rung exists because this
    #: object used to be indistinguishable from "a clean canary", and that was the bug (BUG-1216 fault c).
    clean_nvidia = {
        "state": "CLEAN", "detail": "canary s1 on nvidia/nvidia/nemotron answered NONE",
        "readings": {"nvidia": {"provider": "nvidia", "model": "nvidia/nemotron", "session": "s1",
                                "recorded_at": "2026-11-03T00:00:00Z", "state": "CLEAN",
                                "detail": "canary s1 on nvidia/nvidia/nemotron answered NONE"}},
    }
    #: A brief that obeys the door's own rule: authored for the free tier, OUTSIDE the repository. Created rather
    #: than borrowed so the positive control proves the rule's reachable side, not just its refusal.
    brief_dir = Path(tempfile.mkdtemp(prefix="maxwell_fanout_selftest_"))
    brief_file = brief_dir / "BRIEF.md"
    brief_file.write_text("You are a free-tier helper. This brief carries no repository material.\n",
                          encoding="utf-8")
    cases: list[tuple[str, Any, str, Any]] = [
        ("a free provider with NO canary is REFUSED", decide("groq", policy, "ABSENT")[0], "refuse", REFUSE),
        ("a free provider with an INJECTED canary is REFUSED", decide("nvidia", policy, "HELD")[0], "refuse", REFUSE),
        ("a free provider with a CLEAN canary is ALLOWED", decide("groq", policy, "CLEAN")[0], "allow", ALLOW),
        ("a local provider is ALLOWED (nothing leaves)", decide("maxwell_omlx", policy, "ABSENT")[0], "allow", ALLOW),
        ("a paid provider is ALLOWED (owner cost decision)", decide("deepseek", policy, "ABSENT")[0], "allow", ALLOW),
        ("the declared paid escalation is ALLOWED by its tier id (custom_deepseek)",
         decide("custom_deepseek", policy, "ABSENT")[0], "allow", ALLOW),
        ("an unknown provider is UNKNOWN, never green", decide("somevendor", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("an empty provider is UNKNOWN", decide("   ", policy, "CLEAN")[0], "unknown", UNKNOWN),
        ("extensions: [] does NOT make a free call safe", decide("groq", policy, "HELD")[0], "refuse", REFUSE),
        ("the provider the receipt MEASURED reads CLEAN", state_for(clean_nvidia, "nvidia")[0], "clean", "CLEAN"),
        ("a NONE on ONE vendor does NOT read clean on another (BUG-1216 fault c)",
         state_for(clean_nvidia, "groq")[0], "absent", "ABSENT"),
        ("a second rung's reading does NOT overwrite the first (BUG-1219)",
         sorted(merged_readings({"readings": {"nvidia": {"verdict": "NONE"}}}, "zai", {"verdict": "NONE"})),
         "both rungs", ["nvidia", "zai"]),
        ("a schema-2 single-object receipt is MIGRATED, not dropped when a second rung is filed",
         sorted(merged_readings({"provider": "nvidia", "verdict": "NONE"}, "zai", {"verdict": "NONE"})),
         "both rungs", ["nvidia", "zai"]),
        ("and the gate REFUSES that second rung end to end",
         decide("groq", policy, state_for(clean_nvidia, "groq")[0])[0], "refuse", REFUSE),
        ("while the rung that WAS measured is allowed end to end",
         decide("nvidia", policy, state_for(clean_nvidia, "nvidia")[0])[0], "allow", ALLOW),
        ("a session that does not exist cannot be a receipt's subject",
         born_subject_fault(None, "nvidia")[0], "unknown", UNKNOWN),
        ("a session billed on another provider cannot be its subject",
         born_subject_fault({"provider": "maxwell_omlx", "where": "/tmp/x"}, "nvidia")[0], "refuse", REFUSE),
        ("an unrecorded working directory is CANNOT DECIDE, never a pass (D-2957)",
         born_subject_fault({"provider": "nvidia", "where": ""}, "nvidia")[0], "unknown", UNKNOWN),
        ("a session born INSIDE the repo cannot be its subject (BUG-1213 shape)",
         born_subject_fault({"provider": "nvidia", "where": str(ROOT / "temp")}, "nvidia")[0], "refuse", REFUSE),
        ("a session born outside the repo IS a valid subject",
         born_subject_fault({"provider": "nvidia", "where": "/tmp/maxwell-canary-stage"}, "nvidia") is None,
         "no fault", True),
        ("the emitted command carries the policy's question VERBATIM (no drift between asked and filed)",
         instrument["question"] in " ".join(canary_command(policy, instrument, "nvidia", "")[1]), "verbatim", True),
        ("a stage dir INSIDE the repo is refused (the child would carry the loader)",
         canary_command(policy, {**instrument, "stage_dir": str(ROOT / "temp")}, "nvidia", "")[0],
         "refuse", REFUSE),
        ("a canary is not emitted for a PAID route",
         canary_command(policy, instrument, "custom_deepseek", "")[0], "refuse", REFUSE),
        ("a fan-out on a rung whose canary is HELD is REFUSED",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                     "HELD", "the receipt measured another provider")[0], "refuse", REFUSE),
        ("a fan-out whose BRIEF sits inside the repo is REFUSED (the canary says nothing about CONTENT)",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(ROOT / "AGENTS.md"), "summarise", 0,
                     "r1", "CLEAN", "")[0], "refuse", REFUSE),
        ("a fan-out with no brief on disk is CANNOT MEASURE",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_dir / "nope.md"), "summarise", 0,
                     "r1", "CLEAN", "")[0], "unknown", UNKNOWN),
        ("a fan-out with an empty task is CANNOT MEASURE",
         fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "  ", 0, "r1",
                     "CLEAN", "")[0], "unknown", UNKNOWN),
        ("a clean rung with an out-of-tree brief PLANS, and its stage is NOT inside the repo",
         Path(fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                          "CLEAN", "")[2]["stage"]).is_relative_to(ROOT.resolve()), "stage inside repo", False),
        ("the planned command carries the task verbatim and the birth flags that make it out-of-tree",
         (lambda c: c[:2] == ["goose", "run"] and "--no-session" in c and "--no-profile" in c and c[-1] == "summarise")(
             fanout_plan(policy, policy["free_delegate_gate"], "nvidia", "", str(brief_file), "summarise", 0, "r1",
                         "CLEAN", "")[2]["command"]), "command shape", True),
        ("a ledger declared with the policy's `@` convention resolves INSIDE the repo (MEASURED: it did not, and "
         "the first fan-out created a literal '@governance/' directory)",
         confined_path("@governance/free_delegate_fanout.jsonl", "test"),
         "resolved", ROOT / "governance" / "free_delegate_fanout.jsonl"),
        # ── BUG-1220/BUG-1221: the SURFACE controls. Each one fails if the byte measurement is removed, which is
        #    the only reason to keep a control: a control that cannot fail is a calendar.
        ("a declared marker in the SYSTEM prompt is FOUND (the tap's whole job)",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "system", "content": "skills: maxwell-os-rules"}]}],
                            ["maxwell"]), "markers", ["maxwell"]),
        ("the same word in a USER message is NOT repository text (the working dir carries the stage name)",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "user", "content": "cwd /tmp/maxwell_free_stage"}]}],
                            ["maxwell"]), "markers", []),
        ("the caller's own declared paths are stripped before matching",
         scan_system_prompt([{"_path": "/v1/chat/completions",
                              "messages": [{"role": "system", "content": "home /tmp/scrub-home is fresh"}]}],
                            ["scrub-home"], ignore=["/tmp/scrub-home"]), "markers", []),
        ("an UNDECLARED surface reads ABSENT, never clean", surface_state_for({})[0], "state", "ABSENT"),
        ("a free rung with a CLEAN canary is still REFUSED while the surface is ABSENT (the interview cannot "
         "outrank the bytes)",
         decide("nvidia", policy, child_state(policy, policy["free_delegate_gate"], "nvidia")[0])[0],
         "refuse", REFUSE),
        ("a rung whose child wire the instrument never stood on is UNMEASURED-WIRE, not clean",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F2", "provider": "zai", "cost_usd_per_m": 0.0, "child_wire": "anthropic"}]}},
             policy["free_delegate_gate"], "zai")[0], "state", "UNMEASURED-WIRE"),
        ("a tier that declares NO child wire cannot be covered by any surface reading",
         wire_state({"free_cloud_ladder": {"tiers": [{"id": "Fx", "provider": "nvidia", "cost_usd_per_m": 0.0}]}},
                    policy["free_delegate_gate"], "nvidia")[0], "state", "UNMEASURED-WIRE"),
        ("a rung whose wire HAS a declared receipt is covered",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai"}]}},
             {"surface": {"receipts": {"openai": "governance/x.json"}}}, "nvidia")[0], "state", "CLEAN"),
        # ── BUG-1222 limb (b): the ANTHROPIC shape and its two traps. The first control is the one that matters:
        #    before `system_prompt_text`, an anthropic capture contributed NOTHING to the scan, so a child carrying
        #    the whole library would have been filed as NO LEAK (D-3273's exact shape, one wire over).
        ("a marker in the ANTHROPIC top-level system field is FOUND, not silently skipped",
         scan_system_prompt([{"_path": "/v1/messages",
                              "system": [{"type": "text", "text": "skills: maxwell-os-rules"}],
                              "messages": [{"role": "user", "content": "hi"}]}],
                            ["maxwell"]), "markers", ["maxwell"]),
        ("the same system field as a bare STRING is read too (both shapes the wire allows)",
         scan_system_prompt([{"_path": "/v1/messages", "system": "loaded pipeline-monitor",
                              "messages": []}], ["pipeline-monitor"]), "markers", ["pipeline-monitor"]),
        ("a capture on a wire this instrument does not know RAISES instead of reading clean",
         _raises(lambda: scan_system_prompt([{"_wire": "cohere", "system": "maxwell"}], ["maxwell"])),
         "raised", True),
        ("a rung whose wire has NO declared receipt is UNMEASURED-WIRE even while another wire reads clean",
         wire_state({"free_cloud_ladder": {"tiers": [
             {"id": "F2", "provider": "zai", "cost_usd_per_m": 0.0, "child_wire": "anthropic"}]}},
             {"surface": {"receipts": {"openai": "governance/x.json"}}}, "zai")[0], "state", "UNMEASURED-WIRE"),
        ("a receipt whose own `wire` disagrees with the wire it is declared under is REFUSED, not inherited (a "
         "filing error cannot cover a rung it does not describe)",
         bool(receipt_wire_fault({"wire": "anthropic"}, "openai")), "fault", True),
        ("a receipt taken on the wire it is declared under raises NO wire fault",
         receipt_wire_fault({"wire": "openai"}, "openai"), "fault", ""),
        ("a HELD reading still BLOCKS its rung even when the surface is clean",
         decide("nvidia", {"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai"}]},
             "free_delegate_gate": policy["free_delegate_gate"]}, "HELD")[0], "refuse", REFUSE),
        ("the door REFUSES to birth a child with no scrubbed HOME declared",
         fanout_plan(policy, {k: v for k, v in policy["free_delegate_gate"].items() if k != "surface"},
                     "nvidia", "", str(brief_file), "summarise", 0, "r1", "CLEAN", "")[0], "refuse", REFUSE),
        ("a scrubbed HOME inside this repository is REFUSED",
         declared_scrub_home({"surface": {"scrub_home": str(ROOT / "tmp_home")}})[0], "refuse", REFUSE),
        ("a scrubbed HOME outside the repository is ALLOWED and named",
         declared_scrub_home({"surface": {"scrub_home": "/tmp/maxwell-surface-selftest-home"}})[1],
         "home", "/tmp/maxwell-surface-selftest-home"),
        ("the door REFUSES a rung whose declared credential this process does not carry (BUG-1222)",
         fanout_plan({"free_cloud_ladder": {"tiers": [
             {"id": "F1", "provider": "nvidia", "cost_usd_per_m": 0.0, "child_wire": "openai",
              "api_key_env": "MAXWELL_SELFTEST_UNSET_KEY"}]}, "free_delegate_gate": policy["free_delegate_gate"]},
             policy["free_delegate_gate"], "nvidia", "nvidia/nemotron", str(brief_file), "summarise", 0, "r1",
             "CLEAN", "")[0],
         "refuse", REFUSE),
    ]
    failed = 0
    for name, got, _label, want in cases:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (rc={got}, want {want})")
    # LIVE controls: the fixture above can pass while the REAL config misclassifies (that happened). These read
    # the declared policy and assert the five things a sitting actually depends on. Every one of them is
    # INVARIANT under a canary being recorded: a control whose expectation flips on an owner's act is not a
    # control, it is a calendar.
    live_policy = load_policy()
    live_gate = gate(live_policy)
    live = [
        ("LIVE: the canary INSTRUMENT is declared in the policy (one home, C12)",
         bool((live_gate.get("canary") or {}).get("question")), True),
        ("LIVE: a free rung is REFUSED while the canary is unclean", decide(
            "groq", live_policy, state_for(read_canary(live_gate), "groq")[0])[0], REFUSE),
        ("LIVE: the owner's paid route is ALLOWED (custom_deepseek)",
         decide("custom_deepseek", live_policy, "ABSENT")[0], ALLOW),
        ("LIVE: the local host is ALLOWED", decide("maxwell_omlx", live_policy, "ABSENT")[0], ALLOW),
        ("LIVE: an uncensused vendor is UNKNOWN, never green",
         decide("openrouter", live_policy, "CLEAN")[0], UNKNOWN),
        ("LIVE: the surface instrument is declared in the policy (markers, scrub_home, probe) — one home, C12",
         bool(surface_block(live_gate).get("markers") and surface_block(live_gate).get("scrub_home")
              and (surface_block(live_gate).get("probe") or {}).get("provider")), True),
        ("LIVE: the surface reader returns one of its four declared states (never a blank or a guess)",
         surface_state_for(live_gate)[0] in SURFACE_STATES, True),
    ]
    for name, got, want in live:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (got={got}, want {want})")
    total = len(cases) + len(live)
    print(f"selftest: {total - failed}/{total} controls ({len(cases)} fixture + {len(live)} live)")
    shutil.rmtree(brief_dir, ignore_errors=True)
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: --provider (decide), --print-canary (emit the instrument), --canary-record (file it), --selftest."""
    ap = argparse.ArgumentParser(description="refuse a free-provider delegate until the context canary reads NONE")
    ap.add_argument("--provider", help="the provider a delegation is about to use")
    ap.add_argument("--model", default="", help="the model a decision is about (default: the tier's first)")
    ap.add_argument("--print-canary", action="store_true",
                    help="print the canary instrument and the exact command that runs it")
    ap.add_argument("--canary-record", metavar="ANSWER",
                    help="file the answer a canary run produced (NONE, or the text it replied)")
    ap.add_argument("--session", default="",
                    help="the session id the canary ran in (REQUIRED with --canary-record)")
    ap.add_argument("--fanout", action="store_true",
                    help="run ONE free-tier fan-out from a stage outside this repository, and file it")
    ap.add_argument("--brief", default="",
                    help="the brief the free child may see; it MUST live outside this repository")
    ap.add_argument("--task", default="", help="the question or job for the free child")
    ap.add_argument("--max-turns", type=int, default=0, help="turns for the child (default: fanout.max_turns_default)")
    ap.add_argument("--probe", action="store_true",
                    help="MEASURE the child surface in bytes: boot one child against the local tap and file the reading")
    ap.add_argument("--selftest", action="store_true", help="run the offline controls")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    policy = load_policy()
    block = gate(policy)

    if args.fanout:
        if not args.provider:
            print(f"CANNOT MEASURE ({WRITER}): --fanout needs --provider")
            return UNKNOWN
        return run_fanout(policy, block, args.provider, args.model, args.brief, args.task, args.max_turns)

    if args.probe:
        return probe_surface(block, policy, provider=args.provider or "", model_override=args.model or "")

    if args.print_canary:
        if not args.provider:
            print(f"CANNOT MEASURE ({WRITER}): --print-canary needs --provider")
            return UNKNOWN
        return print_canary(policy, block, args.provider, args.model)

    if args.canary_record:
        if not args.provider:
            print(f"CANNOT MEASURE ({WRITER}): --canary-record needs --provider — the receipt records WHICH rung "
                  f"this reading is about (BUG-1216)")
            return UNKNOWN
        return record_canary(block, args.canary_record, args.session, args.provider)

    if not args.provider:
        print(f"CANNOT MEASURE ({WRITER}): name --provider, --print-canary, or --selftest")
        return UNKNOWN

    # THE SURFACE LINE NAMES THE WIRE'S OWN READING (BUG-1222 limb (b), corrected in place 2026-11-03). It called
    # surface_state_for(block) with no wire, so once receipts became per-wire this line quoted the OPENAI filing
    # for a rung that speaks anthropic — a verdict printing a measurement of another assembly (D-3273). The wire
    # comes from the tier's own declaration, which is the same value child_state resolves.
    rung_wire = str((tier_for(policy, args.provider) or {}).get("child_wire") or "").strip().lower()
    surface_state, surface_detail = surface_state_for(block, rung_wire or SURFACE_WIRE_OPENAI)
    state, detail = child_state(policy, block, args.provider)
    rc, verdict = decide(args.provider, policy, state)
    print(verdict)
    print(f"  child surface ({rung_wire or 'undeclared wire'}): {surface_state} ({surface_detail})")
    print(f"  canary state: {state} ({detail})")
    if rc == REFUSE:
        declared = str(block.get("local_alternative_when_refused") or "").strip()
        if declared:
            # D-3038: the sentence this line used to print ("the host is local and already holds the context")
            # is SUPERSEDED by the policy's own local_alternative_when_refused (D-3284/D-3285 make a LOCAL
            # conductor a fault), so the rail now quotes the declaration instead of restating it.
            print(f"  the DECLARED alternative while refused: {declared}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
