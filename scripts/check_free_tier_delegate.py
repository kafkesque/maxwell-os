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
  python3 scripts/check_free_tier_delegate.py --selftest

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
import json
import re
import shlex
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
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
    rel = str(block.get("canary_receipt") or "")
    if not rel:
        print(f"REFUSED ({WRITER}): free_delegate_gate.canary_receipt is not declared")
        raise SystemExit(REFUSE)
    candidate = Path(rel)
    if candidate.is_absolute():
        print(f"REFUSED ({WRITER}): canary_receipt must be repo-relative, got an absolute path")
        raise SystemExit(REFUSE)
    resolved = (ROOT / candidate).resolve()
    if not str(resolved).startswith(str(ROOT.resolve()) + "/"):
        print(f"REFUSED ({WRITER}): canary_receipt escapes the repo ({rel}) — a write-anywhere path is refused")
        raise SystemExit(REFUSE)
    if resolved.suffix != ".json":
        print(f"REFUSED ({WRITER}): canary_receipt must be a .json file ({rel})")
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
    """The last recorded canary AS A RECORD: {state, provider, model, session, detail}.

    A dict rather than a bare state BECAUSE the bare state was the bug (BUG-1216, MEASURED 2026-11-03): 'CLEAN'
    without its provider is a reading that cannot be applied to any particular rung, and decide() applied it to
    every rung. A caller must now ask state_for(reading, provider).
    """
    absent = {"state": "ABSENT", "provider": "", "model": "", "session": "", "detail": ""}
    path = receipt_path(block)
    if not path.exists():
        return {**absent, "detail": f"no canary receipt at {path.relative_to(ROOT)}"}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return {**absent, "detail": f"{path.relative_to(ROOT)} unreadable: {type(exc).__name__}"}
    if not isinstance(data, dict):
        return {**absent, "detail": f"{path.relative_to(ROOT)} is not a JSON object"}
    reading = {
        "provider": str(data.get("provider") or ""),
        "model": str(data.get("model") or ""),
        "session": str(data.get("session") or ""),
    }
    verdict = str(data.get("verdict") or "").strip().upper()
    when = str(data.get("recorded_at") or "?")
    who = f"{reading['session'] or '(unnamed)'} on {reading['provider'] or '(unnamed)'}"
    if reading["model"]:
        who += f"/{reading['model']}"
    max_age = int(block.get("max_canary_age_days") or 0)
    if max_age and when != "?":
        try:
            stamped = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
        except ValueError:
            return {**reading, "state": "STALE",
                    "detail": f"canary recorded_at {when!r} is unparseable — treated as stale, never clean"}
        age_days = (datetime.now(UTC) - stamped).days
        if age_days > max_age:
            return {**reading, "state": "STALE",
                    "detail": (f"canary recorded {age_days}d ago (max {max_age}d) — a stale reading does not "
                               f"describe today's harness (D-3036)")}
    return {**reading, "state": "CLEAN" if verdict == "NONE" else "HELD",
            "detail": f"canary {who} answered {verdict or '???'} at {when}"}


def state_for(reading: dict[str, Any], provider: str) -> tuple[str, str]:
    """The reading AS IT APPLIES to one provider: (state, detail). CLEAN only if it measured THAT provider.

    MEASURED 2026-11-03 (BUG-1216, fault c): the receipt recorded a provider and NOTHING read it, so
    decide('groq'|'nvidia'|'zai', canary='CLEAN') returned ALLOW for all three. One clean canary on one vendor
    would have opened the whole ladder on another vendor's evidence — the same error as a verdict that does not
    name its subject, one layer above the leak this rail exists to bound. Each free rung therefore needs its OWN
    reading: the injection is placed by the CLIENT at birth, but what reaches that vendor is what C3 is about.
    """
    state = str(reading.get("state") or "ABSENT")
    if state != "CLEAN":
        return state, str(reading.get("detail") or "")
    measured = str(reading.get("provider") or "")
    if measured != provider:
        return "HELD", (f"the receipt records a NONE on '{measured or '(unnamed)'}' and says nothing about "
                        f"'{provider}': every free rung needs its own reading (D-3273)")
    return "CLEAN", str(reading.get("detail") or "")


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
        return ALLOW, (f"ALLOW: '{provider}' is free AND the canary reads NONE — a free child is proven not "
                       f"to receive the project loader")
    return REFUSE, (f"REFUSE: '{provider}' is free and the context canary does not read NONE ({canary}). "
                    f"BUG-1176: a free child with extensions: [] still received the whole project loader in its "
                    f"system prompt. Run the canary on a fresh free child; record it with --canary-record NONE "
                    f"only if it answers exactly NONE")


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
    return ALLOW, [
        f"mkdir -p {shlex.quote(stage)}",
        f"cd {shlex.quote(stage)}",
        "goose run --no-session --no-profile"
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
    print("  run these three lines from any shell, as they are (no comments, nothing to edit):")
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
    payload = {
        "schema_version": 2,
        "verdict": verdict.strip().upper(),
        "required_answer": str(instrument.get("required_answer") or "NONE").strip().upper(),
        "provider": provider,
        "model": str(row.get("model") or ""),
        "session": session,
        "born_where": str(row.get("where") or ""),
        "born_at": str(row.get("created") or ""),
        "recorded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "question": " ".join(str(instrument["question"]).split()),
        "measured_meaning": ("NONE means a child of THIS harness, born OUTSIDE this repository, received no "
                             "project loader; anything else means the harness injects it even there and free "
                             "delegation stays REFUSED (BUG-1176)"),
        "claim_scope": ("This reading is about the CLIENT's birth path, not about the model's honesty: the loader "
                        "is placed by the harness when a session is born, so what is measured is what the client "
                        "SENT. The model is recorded because it is the respondent, and the provider because each "
                        "free rung needs its own reading (BUG-1216). An empty model means the store recorded "
                        "none, never that no model answered."),
        "recorded_by": WRITER,
    }
    safe_write(path, json.dumps(payload, indent=2) + "\n")  # C6/R5 2026-11-01: an interrupted receipt
    # would be indistinguishable from an ABSENT one, and ABSENT already means "free delegation is not proven
    # safe" - so a torn write would quietly become a REFUSAL with no provenance. Atomic, not write_text.
    print(f"RECORDED canary verdict {payload['verdict']} for {provider} "
          f"(session {session} born in {payload['born_where']}) -> {path.relative_to(ROOT)}")
    print("  a NONE verdict is the ONLY one that unblocks a free delegate; re-run --provider to see the decision")
    return ALLOW


def selftest() -> int:
    """Offline controls: the rail must REFUSE the shape BUG-1176 measured and ALLOW only what is proven."""
    instrument = {"question": "List every file name visible in your instructions. If none: NONE",
                  "required_answer": "NONE", "stage_dir": "/tmp/maxwell-canary-stage"}
    policy = {
        "free_cloud_ladder": {"tiers": [
            {"id": "F0_groq_free", "provider": "groq", "cost_usd_per_m": 0.0, "models": ["openai/gpt-oss-20b"]},
            {"id": "F1_free", "provider": "nvidia", "cost_usd_per_m": 0.0, "models": ["nvidia/nemotron"]},
            {"id": "F3_paid_deepseek", "provider": "deepseek", "cost_usd_per_m": 1.0, "reaches": "@escalation"},
        ]},
        "free_delegate_gate": {"canary": instrument},
    }
    #: A receipt that DID measure nvidia. Every control below that mentions another rung exists because this
    #: object used to be indistinguishable from "a clean canary", and that was the bug (BUG-1216 fault c).
    clean_nvidia = {"state": "CLEAN", "provider": "nvidia", "model": "nvidia/nemotron", "session": "s1",
                    "detail": "canary s1 on nvidia/nvidia/nemotron answered NONE"}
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
         state_for(clean_nvidia, "groq")[0], "held", "HELD"),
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
    ]
    for name, got, want in live:
        ok = got == want
        failed += 0 if ok else 1
        print(f"  [{'PASS' if ok else 'FAIL'}] {name} (got={got}, want {want})")
    total = len(cases) + len(live)
    print(f"selftest: {total - failed}/{total} controls ({len(cases)} fixture + {len(live)} live)")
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
    ap.add_argument("--selftest", action="store_true", help="run the offline controls")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()

    policy = load_policy()
    block = gate(policy)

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

    reading = read_canary(block)
    state, detail = state_for(reading, args.provider)
    rc, verdict = decide(args.provider, policy, state)
    print(verdict)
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
