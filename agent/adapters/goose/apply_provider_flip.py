#!/usr/bin/env python3
"""apply_provider_flip.py — governed, backup-first edit of the harness home (config/agent_context.yaml#homes).

Implements the D-3023/D-3024 provider inversion in the SAFE order. There is no silent partial write: every edit
is a REGEX substitution that must match exactly ONCE, the file is backed up before the first write, the written
file is READ BACK (parsed) to prove the assignment is in effect, and `--rollback` restores the newest backup THIS
WRITER made — saving the bytes it replaces first, so the revert is itself reversible (BUG-1210). Default is
`--dry-run` (no writes).

THREE FACTS ABOUT THIS WRITER, MEASURED 2026-10-16 (T-174/T-175, BUG-850/BUG-851/BUG-852):

  1. THE HOME IS DECLARED, NOT CONSTRUCTED. The client's home path used to be CONSTRUCTED here - a second answer
     to a question `config/agent_context.yaml#homes.harness_config` already answers. It is now RESOLVED from that
     declaration, and the client's own override variable (which the owner may set to point this writer at a
     fixture home) is kept as the one deliberate override. The same rule applies to the VALUES: nothing here
     restates a provider or a model name - those are pointers into
     config/engine.yaml#harnesses.goose_provider_id and config/model_assignments.yaml#harness_roles, so a swap
     moves the declaration and this writer follows. `--selftest` proves it by reading its own bytes.

  3. THIS FILE MOVED TO ITS DECLARED HOME (T-175/D-3046, MEASURED 2026-10-16). It lived in `pipeline/` - the
     deterministic core - while it edits ONE named client's configuration home, and the adapter surface's own
     rule says a harness-specific file belongs under `adapter.roots` or nowhere. The surface therefore reported
     it as an OWED binding site whose remedy was "read the home from the declared pointer": the reading landed,
     and the whole-file remedy was the move. The register now declares NO owed site at all, so the count the
     ladder prints is a MEASUREMENT rather than a promise - and this file may name its own client, which is
     exactly what an adapter home is for (D-3037/C12).

  2. ALREADY-APPLIED IS NOT DRIFT. The writer refused with "matched 0 time(s)" on a file that was ALREADY in
     the state it produces (two of four edits had been applied in an earlier session), so the honest state was
     unreadable. It now classifies each edit as PENDING / APPLIED / DRIFTED and refuses only on DRIFTED — an
     ambiguous anchor or a file in neither state. A writer over the owner's own home that cannot tell "done"
     from "broken" is a writer nobody can trust with a revert.

Phases:
  now  (safe, no flip): disable nvidia.enabled, lower GOOSE_THINKING_EFFORT.
  flip (owner's word):  pin the declared agent-loop model, then flip active_provider to the declared provider.

Usage:
  python3 apply_provider_flip.py                 # dry-run: print the plan, write nothing
  python3 apply_provider_flip.py --apply-now     # the safe phase only
  python3 apply_provider_flip.py --apply-flip    # the provider binding (T-174)
  python3 apply_provider_flip.py --apply-all     # both, in order
  python3 apply_provider_flip.py --rollback      # restore the newest backup
  python3 apply_provider_flip.py --selftest      # known-answer controls on a FIXTURE home (writes nothing of yours)

Exit: 0 ok | 1 FATAL (unreadable declaration, a DRIFTED anchor, an unreadable home) | --selftest 0/1.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]  # agent/adapters/<client>/ -> the repository root
AGENT_CONTEXT = REPO / "config/agent_context.yaml"

#: WHAT THIS WRITER MAY SET — declared once, as POINTERS into the homes that own the facts (C12). A provider or
#: model name written here would be a second copy that silently disagrees the moment the declaration moves.
#: D-3284/D-3285: the model PIN anchors the LOCAL INSTRUMENT (local_provider_id), while the active_provider FLIP
#: targets the CONDUCTOR (goose_provider_id). Two distinct pointers, one per fact — the pre-3284 writer used one
#: pointer for both and would have pinned the conductor's model to the local agent-loop model.
PROVIDER_POINTER = "@config/engine.yaml#harnesses.goose_provider_id"
LOCAL_PROVIDER_POINTER = "@config/engine.yaml#harnesses.local_provider_id"
AGENT_MODEL_POINTER = "@config/model_assignments.yaml#harness_roles.AGENT_LOOP_SHORT.model"
#: THE TWO SAFE-PHASE VALUES ARE POINTERS, NOT CONSTANTS (T-135/BUG-854, MEASURED 2026-10-16). They used to be
#: this writer's own policy - the C12 defect one layer below the one T-175 fixed: the writer had stopped
#: CONSTRUCTING a home, but it still OWNED two values a client OBEYS, so a future decision about the thinking
#: budget had no home to move and no reader to follow it. Both are resolved at run time from
#: config/agent_context.yaml#ratified.knobs.safe_phase, and each is read BACK from the client home by a declared
#: home_fact (safe_phase_nvidia_off / safe_phase_thinking_effort) - a value nothing compares is a claim (D-3034).
SAFE_NVIDIA_POINTER = "@config/agent_context.yaml#ratified.knobs.safe_phase.nvidia_enabled.value"
SAFE_EFFORT_POINTER = "@config/agent_context.yaml#ratified.knobs.safe_phase.thinking_effort.value"

CONTROL_LABELS = (
    "a_pending_edit_is_applied_and_changes_exactly_one_block",
    "an_already_applied_edit_is_NOT_reported_as_drift",
    "an_ambiguous_anchor_is_drift_and_refuses_the_write",
    "a_file_in_neither_state_is_drift_and_the_home_must_exist",
    "the_backup_is_written_before_the_first_byte_changes",
    "a_rollback_restores_the_bytes_the_edit_replaced",
    "the_writer_restates_no_provider_or_model_name_of_its_own",
    "the_written_file_is_read_back_and_the_assignment_is_in_effect",
    "a_rollback_SAVES_the_bytes_it_replaces_so_the_door_is_not_one_way",
    "a_second_backup_with_the_SAME_stamp_does_not_destroy_the_first",
    "a_TRUNCATED_backup_is_REFUSED_before_the_home_is_touched",
)


def declared_home(env: dict[str, str] | None = None) -> Path:
    """The client home this writer edits, RESOLVED from its one declared home (T-175/BUG-850).

    An unreadable declaration is FATAL, never a default (C16/D-2644). `GOOSE_CONFIG` is a deliberate, explicit
    override — it exists so a control or a second client home can be pointed at — and it is the only reason a path
    literal may appear here at all.
    """
    override = (env if env is not None else os.environ).get("GOOSE_CONFIG")
    if override:
        return Path(override).expanduser()
    import yaml

    try:
        home = yaml.safe_load(AGENT_CONTEXT.read_text(encoding="utf-8"))["homes"]["harness_config"]
    except Exception as exc:  # noqa: BLE001 — any failure means this writer cannot know the home
        raise SystemExit(
            f"FATAL: {AGENT_CONTEXT}#homes.harness_config cannot be read "
            f"({type(exc).__name__}: {exc}) — this writer must not guess the client home"
        ) from exc
    return Path(str(home)).expanduser()


def pointers() -> tuple[str, str, str]:
    """(local instrument, conductor, agent-loop model) resolved from their declared homes — never restated (C12).

    D-3284/D-3285: the local instrument and the conductor are DIFFERENT facts, so both ids resolve here; the pin
    targets the local instrument and the active_provider flip targets the conductor.
    """
    sys.path.insert(0, str(REPO))
    from pipeline.harness_env import (
        resolve,  # the ONE pointer resolver (D-2646: never re-implement)
    )

    return resolve(LOCAL_PROVIDER_POINTER), resolve(PROVIDER_POINTER), resolve(AGENT_MODEL_POINTER)


def safe_value(pointer: str) -> str:
    """The declared value of one SAFE-PHASE knob, read at run time from its ONE home (T-135/BUG-854).

    A value a client OBEYS may not be a constant here (C12). The pointer goes through the SAME resolver the provider
    and the model use, so an unresolvable pointer is FATAL rather than a silent default (C16).
    """
    from pipeline.harness_env import (
        resolve,
    )  # the ONE pointer resolver (D-2646: never re-implement)

    return resolve(pointer)


def declared_edits(local: str, conductor: str, model: str) -> list[tuple[str, str, str, str]]:
    """The edit list: (label, pattern, replacement, phase).

    The OLD side of an edit is a PATTERN, so the value being replaced is read from the file rather than copied
    into this script; the NEW side is the DECLARED value. Neither side is this writer's own policy any more: the
    "flip" values resolve through pointers() and the "now" values through safe_value() (T-135/BUG-854). The pin
    targets the LOCAL instrument and the active_provider flip targets the CONDUCTOR (D-3284/D-3285).
    """
    return [
        (
            f"pin {local}.model to the declared agent_loop model",
            rf"(?m)^(  {re.escape(local)}:\n(?:    [^\n]*\n)*?    model: )\S+$",
            rf"\g<1>{model}",
            "flip",
        ),
        (
            f"flip active_provider to the declared conductor ({conductor})",
            r"(?m)^active_provider: .+$",
            f"active_provider: {conductor}",
            "flip",
        ),
        (
            "disable nvidia.enabled",
            r"(?m)^(  nvidia:\n(?:    [^\n]*\n)*?    enabled: )\S+$",
            rf"\g<1>{safe_value(SAFE_NVIDIA_POINTER)}",
            "now",
        ),
        (
            "lower GOOSE_THINKING_EFFORT",
            r"(?m)^(GOOSE_THINKING_EFFORT: ).+$",
            rf"\g<1>{safe_value(SAFE_EFFORT_POINTER)}",
            "now",
        ),
    ]


def classify(
    content: str, edits: list[tuple[str, str, str, str]]
) -> tuple[list[tuple[str, str, str]], list[str]]:
    """Per-edit state against the bytes on disk: PENDING, APPLIED, or DRIFTED (see the module docstring)."""
    pending: list[tuple[str, str, str]] = []
    problems: list[str] = []
    for label, pattern, replacement, _phase in edits:
        matches = len(re.findall(pattern, content))
        if matches == 0:
            problems.append(
                f"edit '{label}': the block it targets is NOT in the home - neither the state this "
                f"edit expects nor the state it writes"
            )
            continue
        if matches > 1:
            problems.append(
                f"edit '{label}': its anchor matches {matches} times - an ambiguous anchor is a "
                f"drift, not a choice"
            )
            continue
        if re.sub(pattern, replacement, content, count=1) == content:
            continue  # APPLIED: the home already says what this edit declares, and nothing is rewritten
        pending.append((label, pattern, replacement))
    return pending, problems


def _newest_backup(cfg: Path) -> Path | None:
    """Return the newest backup THIS WRITER's own naming scheme produced beside `cfg`, or None.

    THE CLAIM IS ONLY AS WIDE AS THE INSTRUMENT (BUG-1210/D-3273). "The newest backup beside the home" is not
    something a glob can mean: thirteen files sat beside the measured home on 2026-11-03 in THREE naming shapes
    (`config.yaml.bak.<stamp>`, `config.yaml.bak-<stamp>` and `config.yaml.bak_<stamp>`), and only one shape is
    this writer's. Widening the pattern would let it restore a file some other tool produced under different
    semantics — a worse failure than refusing — so the pattern stays exact and the refusal names it.

    ORDER IS BY mtime, which is a filesystem attribute and therefore movable (a copy, an `mv`, a sync client).
    The measured case agreed with the stamp in the name, so this is a NAMED RISK rather than a fixed defect: if a
    backup is ever renamed, its name says one thing and this ordering says another.
    """
    backups = sorted(
        cfg.parent.glob(f"{cfg.name}.bak.*"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    return backups[0] if backups else None


def _backup(cfg: Path, stamp: str | None = None) -> Path:
    """Copy the current config to a timestamped .bak and return its path.

    A NAME COLLISION IS RESOLVED, NEVER OVERWRITTEN (BUG-1210). The stamp is per-second, so two writes inside one
    second — an operator retry, a loop, a control doing rollback twice — would reuse the filename and SILENTLY
    destroy the pre-image the first write had just promised to keep. The create is therefore EXCLUSIVE (`"xb"`):
    the kernel decides the race, not a `exists()` check that two writers can both pass.

    `stamp` is injectable so a control can force the same second without waiting for one (the same seam
    `burn_report` uses for `now`). The residual window — a process that dies between create and fsync leaving a
    truncated file under a valid name — is closed by the READER, not here: `rollback` refuses a backup it cannot
    parse, so a truncated copy can never be installed and reported OK.
    """
    cfg_bytes = cfg.read_bytes()  # an unreadable home raises here, before anything is written
    label = stamp or datetime.now().strftime("%Y%m%d%H%M%S")
    attempt = 0
    while True:
        attempt += 1
        suffix = "" if attempt == 1 else f".{attempt}"
        dst = cfg.parent / f"{cfg.name}.bak.{label}{suffix}"
        try:
            handle = open(dst, "xb")
        except FileExistsError:
            continue
        with handle:
            handle.write(cfg_bytes)
            handle.flush()
            os.fsync(handle.fileno())
        return dst


def _write(cfg: Path, content: str, *, may_shrink: bool = False) -> None:
    """Write the home ATOMICALLY through the repository's ONE atomic-write helper (C6/C21).

    THIS FILE USED TO IMPLEMENT ITS OWN tempfile -> fsync -> os.replace. R5 review 2026-11-03 rejected that, and
    correctly: a second implementation of the repo's atomic-write contract is a second home for a fact
    scripts/lib/write_guard.py and pipeline/io_guard.py already own, and the next fix to either would leave this
    copy silently behind. `safe_write` writes a temp file in the destination directory, fsyncs, replaces atomically
    and REFUSES a byte count that does not match, so the caller does not re-implement the verification.

    `may_shrink` exists because that helper's shrink guard is RIGHT for an edit and WRONG for a generation restore:
    a rollback deliberately installs an older, possibly smaller home, and a guard that refused it would make the
    recovery command fail exactly when it is needed. ONLY `rollback` passes it.
    """
    sys.path.insert(0, str(REPO))
    from pipeline.io_guard import safe_write

    safe_write(cfg, content, shrink_guard=not may_shrink)


def verify(cfg: Path, applied: list[tuple[str, str, str]]) -> list[str]:
    """READ THE WRITTEN FILE BACK: it must still parse, and every applied edit must be IN EFFECT.

    "In effect" is decided by the edit itself, not by a copy of the expected value: substituting the edit's own
    pattern with its own replacement must now be a NO-OP (the same test that classifies an edit as APPLIED). A
    write that is never read back is a claim, not a fact (D-3034) — and this writer edits the home a whole
    session's behaviour depends on, so the reading is part of the act.
    """
    import yaml

    text = cfg.read_text(encoding="utf-8")
    try:
        yaml.safe_load(text)
    except Exception as exc:  # noqa: BLE001 — an unparseable client home is the fault this check exists for
        return [f"the written home does not parse as YAML ({type(exc).__name__}: {exc})"]
    faults: list[str] = []
    for label, pattern, replacement in applied:
        matches = len(re.findall(pattern, text))
        if matches != 1 or re.sub(pattern, replacement, text, count=1) != text:
            faults.append(
                f"edit '{label}' is NOT in effect after the write ({matches} anchor(s) matched, "
                f"substitution {'changed nothing' if matches == 1 else 'was not attempted'})"
            )
    return faults


def binding_faults(cfg: Path, local: str, conductor: str, model: str) -> list[str]:
    """The strong reading for the FLIP phase: the home must say the DECLARED conductor and local agent-loop model.

    D-3284/D-3285: two DIFFERENT facts — active_provider must be the conductor (goose_provider_id), while the
    model PIN is on the local instrument (local_provider_id).
    """
    import yaml

    try:
        doc = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001
        return [f"the written home does not parse as YAML ({type(exc).__name__}: {exc})"]
    faults: list[str] = []
    if str(doc.get("active_provider")) != conductor:
        faults.append(
            f"active_provider is {doc.get('active_provider')!r}, not the declared conductor {conductor!r}"
        )
    pinned = str(((doc.get("providers") or {}).get(local) or {}).get("model") or "")
    if pinned != model:
        faults.append(
            f"providers.{local}.model is {pinned!r}, not the declared agent-loop model {model!r}"
        )
    return faults


def apply_edits(
    edits: list[tuple[str, str, str, str]],
    dry_run: bool = False,
    cfg: Path | None = None,
    expect_binding: bool = False,
) -> int:
    """Apply (or plan) `edits` against the harness home. Refuses ONLY on a DRIFTED edit."""
    cfg = cfg or declared_home()
    if not cfg.exists():
        print(f"FATAL: {cfg} does not exist.", file=sys.stderr)
        return 1
    content = cfg.read_text(encoding="utf-8")
    pending, problems = classify(content, edits)
    for problem in problems:
        print(f"FATAL: {problem}. Refusing to write.", file=sys.stderr)
    if problems:
        return 1
    if dry_run:
        print(
            f"DRY-RUN on {cfg}: {len(pending)} edit(s) to apply, {len(edits) - len(pending)} already applied:"
        )
        for label, _pattern, _replacement in pending:
            print(f"  - {label}")
        return 0
    if not pending:
        print(f"OK: nothing to do — {cfg} already says what all {len(edits)} edit(s) declare.")
        return 0
    backup = _backup(cfg)
    print(f"backup: {backup}")
    for label, pattern, replacement in pending:
        content = re.sub(pattern, replacement, content, count=1)
        print(f"applied: {label}")
    try:
        _write(cfg, content)
    except (OSError, ValueError) as exc:
        print(f"FATAL (write): {type(exc).__name__}: {exc}\nthe backup is intact: python3 "
              f"{Path(__file__).name} --rollback", file=sys.stderr)
        return 1
    reading = verify(cfg, pending)
    if expect_binding:
        reading += binding_faults(cfg, *pointers())
    for fault in reading:
        print(f"FATAL (read back): {fault}", file=sys.stderr)
    if reading:
        print(f"the backup is intact: python3 {Path(__file__).name} --rollback", file=sys.stderr)
        return 1
    print(f"OK: {len(pending)} edit(s) applied to {cfg} and READ BACK in effect.")
    return 0


def rollback(cfg: Path | None = None) -> int:
    """Restore the newest backup beside `cfg` — SAVING the bytes it replaces first (BUG-1210).

    A REVERT THAT DESTROYS WHAT IT REVERTS IS A ONE-WAY DOOR. MEASURED 2026-11-03: `--rollback` overwrote the live
    home and left no copy of what had been there, so the state the owner was actually in exists nowhere on disk and
    the rollback cannot itself be rolled back. The module has promised backup-first since it was written; the
    promise covered `--apply` and not this.

    A BACKUP THAT DOES NOT PARSE IS REFUSED. A truncated file under a valid backup name is possible (a crash between
    create and fsync); installing it and printing OK would turn a recovery command into an outage, so the backup is
    read and parsed BEFORE the home is touched.

    A MISSING HOME IS RESTORABLE. There is nothing to save when nothing is there, and a rollback is exactly the
    command an owner reaches for when the home is broken or gone — so its absence is a note, never a refusal.
    """
    cfg = cfg or declared_home()
    backup = _newest_backup(cfg)
    if backup is None:
        print(f"FATAL: no backup shaped {cfg.name}.bak.* beside {cfg} to roll back to.", file=sys.stderr)
        return 1
    try:
        content = backup.read_text(encoding="utf-8")
        import yaml

        yaml.safe_load(content)
    except Exception as exc:  # noqa: BLE001 — an unparseable backup is a refusal, not a warning
        print(f"FATAL: the newest backup {backup.name} does not parse ({type(exc).__name__}: {exc}) — refusing to "
              f"install it. The home has NOT been touched.", file=sys.stderr)
        return 1
    saved: Path | None = None
    if cfg.exists():
        saved = _backup(cfg)
    else:
        print(f"note: {cfg} does not exist, so there is nothing to save before restoring it", file=sys.stderr)
    try:
        _write(cfg, content, may_shrink=True)
    except (OSError, ValueError) as exc:
        print(f"FATAL: the restore did not complete ({type(exc).__name__}: {exc}) — the pre-image backup beside "
              f"the home is still intact", file=sys.stderr)
        return 1
    tail = f" The bytes it replaced are saved as {saved.name}." if saved else ""
    print(f"OK: restored {cfg} from {backup.name}.{tail}")
    return 0


def _warn_flip() -> None:
    print(
        "NOTE: the FLIP phase pins the LOCAL instrument's model to the declared agent-loop model and flips "
        "active_provider to the declared CONDUCTOR (D-3284/D-3285, owner word 2026-11-04). Roll back in one "
        "command: --rollback.",
        file=sys.stderr,
    )


def selftest() -> int:
    """Known-answer controls over a FIXTURE home — the writer is never exercised on the owner's file."""
    failures: list[tuple[str, str]] = []

    def mark(label: str, detail: str) -> None:
        failures.append((label, detail))

    old = "active_provider: vendor_a\n"
    new = "active_provider: vendor_b\n"
    edits = [
        ("flip the provider", r"(?m)^active_provider: .+$", "active_provider: vendor_b", "flip")
    ]
    body = "providers:\n  vendor_b:\n    enabled: true\n" + old
    with tempfile.TemporaryDirectory(prefix="provider_flip_") as tmp:
        cfg = Path(tmp) / "config.yaml"
        cfg.write_text(body, encoding="utf-8")
        if apply_edits(edits, dry_run=True, cfg=cfg) != 0:
            mark(CONTROL_LABELS[0], "a clean dry-run did not return 0")
        if cfg.read_text(encoding="utf-8") != body:
            mark(CONTROL_LABELS[0], "a DRY-RUN wrote to the home")
        if apply_edits(edits, dry_run=False, cfg=cfg) != 0:
            mark(CONTROL_LABELS[0], "the apply returned non-zero on a pending edit")
        text = cfg.read_text(encoding="utf-8")
        if text.count(new) != 1 or old in text:
            mark(CONTROL_LABELS[0], "the applied home does not carry the new block exactly once")

        # MEASURED 2026-10-16: this is the state the writer used to report as DRIFT (it was already applied).
        if apply_edits(edits, dry_run=False, cfg=cfg) != 0:
            mark(CONTROL_LABELS[1], "an ALREADY APPLIED edit was reported as drift")
        if cfg.read_text(encoding="utf-8") != text:
            mark(CONTROL_LABELS[1], "a no-op apply rewrote the home")

        ambiguous = Path(tmp) / "ambiguous.yaml"
        ambiguous.write_text(body + old, encoding="utf-8")
        before = ambiguous.read_text(encoding="utf-8")
        if apply_edits(edits, dry_run=False, cfg=ambiguous) == 0:
            mark(CONTROL_LABELS[2], "an anchor matching TWICE was applied")
        if ambiguous.read_text(encoding="utf-8") != before:
            mark(CONTROL_LABELS[2], "a refused write still changed the file")

        drifted = Path(tmp) / "drifted.yaml"
        drifted.write_text("providers: {}\n", encoding="utf-8")
        if apply_edits(edits, dry_run=False, cfg=drifted) == 0:
            mark(CONTROL_LABELS[3], "a home in NEITHER state was written")
        if apply_edits(edits, dry_run=True, cfg=Path(tmp) / "nope.yaml") == 0:
            mark(CONTROL_LABELS[3], "an ABSENT home did not refuse (a blind write)")

        backups = sorted(Path(tmp).glob("config.yaml.bak.*"))
        if len(backups) != 1:
            mark(CONTROL_LABELS[4], f"expected exactly one backup, found {len(backups)}")
        elif backups[0].read_text(encoding="utf-8") != body:
            mark(CONTROL_LABELS[4], "the backup does not hold the bytes that were replaced")
        if rollback(cfg=cfg) != 0 or cfg.read_text(encoding="utf-8") != body:
            mark(CONTROL_LABELS[5], "a rollback did not restore the pre-edit bytes")
        if rollback(cfg=Path(tmp) / "no_backups_here" / "config.yaml") == 0:
            mark(CONTROL_LABELS[5], "a rollback with no backup beside the home did not refuse")

        own = Path(__file__).read_text(encoding="utf-8")
        live_local, live_conductor, live_model = (
            pointers()
        )  # the DECLARED facts, never a name written into this control
        leaks = [
            name
            for name in (live_local, live_conductor, live_model)
            if re.search(rf"['\"]{re.escape(name)}", own)
        ]
        if leaks:
            mark(
                CONTROL_LABELS[6], f"the writer restates a declared provider or model name: {leaks}"
            )
        for pointer in (
            PROVIDER_POINTER,
            LOCAL_PROVIDER_POINTER,
            AGENT_MODEL_POINTER,
            SAFE_NVIDIA_POINTER,
            SAFE_EFFORT_POINTER,
        ):
            if pointer not in own:
                mark(
                    CONTROL_LABELS[6],
                    f"the declared pointer {pointer} is not what this writer resolves",
                )
        # BUG-854/T-135: no SAFE_* knob may be a VALUE again - only a pointer. The needle is a regex over the
        # writer's own bytes, so writing one back here fails this control instead of passing review.
        if re.search(r'^SAFE_[A-Z_]*\s*=\s*["\'](?!@)', own, re.M) or ("med" + "ium") in own:
            mark(
                CONTROL_LABELS[6],
                "the writer still OWNS a safe-phase value instead of pointing at its home",
            )

        pinned = Path(tmp) / "pinned.yaml"
        pinned.write_text(
            "active_provider: vendor_b\nproviders:\n  vendor_b:\n    model: wrong-model\n",
            encoding="utf-8",
        )
        if not binding_faults(pinned, "vendor_b", "vendor_b", "right-model"):
            mark(CONTROL_LABELS[7], "an assignment that is NOT in effect passed the read-back")
        pinned.write_text(
            "active_provider: vendor_b\nproviders:\n  vendor_b:\n    model: right-model\n",
            encoding="utf-8",
        )
        if binding_faults(pinned, "vendor_b", "vendor_b", "right-model"):
            mark(CONTROL_LABELS[7], "a correct assignment was reported as not in effect")
        broken = Path(tmp) / "broken.yaml"
        broken.write_text("active_provider: [unclosed\n", encoding="utf-8")
        if not binding_faults(broken, "vendor_b", "vendor_b", "right-model"):
            mark(CONTROL_LABELS[7], "an unparseable home passed the read-back")

        # D-3284/D-3285: the LOCAL pin and the CONDUCTOR active are DIFFERENT keys. The writer must read the
        # pin from the local instrument and the active from the conductor — the pre-3284 writer used one id for
        # both and would have pinned the conductor's model to the local agent-loop model.
        split = Path(tmp) / "split.yaml"
        split.write_text(
            "active_provider: vendor_b\nproviders:\n  vendor_a:\n    model: wrong-model\n",
            encoding="utf-8",
        )
        if not binding_faults(split, "vendor_a", "vendor_b", "right-model"):
            mark(CONTROL_LABELS[7], "a LOCAL pin that differs from the CONDUCTOR active is not read from the "
                                   "local instrument's key")
        split.write_text(
            "active_provider: vendor_b\nproviders:\n  vendor_a:\n    model: right-model\n",
            encoding="utf-8",
        )
        if binding_faults(split, "vendor_a", "vendor_b", "right-model"):
            mark(CONTROL_LABELS[7], "a correct split (local pin + conductor active) was reported as not in effect")
        in_effect = Path(tmp) / "in_effect.yaml"
        in_effect.write_text("active_provider: vendor_b\n", encoding="utf-8")
        if verify(
            in_effect,
            [("flip the provider", r"(?m)^active_provider: .+$", "active_provider: vendor_b")],
        ):
            mark(CONTROL_LABELS[7], "an edit that IS in effect failed the generic read-back")
        if not verify(
            cfg, [("flip the provider", r"(?m)^active_provider: .+$", "active_provider: vendor_b")]
        ):
            mark(CONTROL_LABELS[7], "an edit that is NOT in effect passed the generic read-back")

        # BUG-1210: THE DOOR MUST NOT BE ONE-WAY. The rollback above replaced the APPLIED state (`text`); it must
        # have SAVED those bytes, and a SECOND rollback must therefore put them back. Without this control the
        # writer would keep promising "backup first" over a revert that destroys what it reverts.
        if not any(p.read_text(encoding="utf-8") == text for p in Path(tmp).glob("config.yaml.bak.*")):
            mark(CONTROL_LABELS[8], "the rollback destroyed the bytes it replaced - no backup holds them")
        elif rollback(cfg=cfg) != 0 or cfg.read_text(encoding="utf-8") != text:
            mark(CONTROL_LABELS[8], "a SECOND rollback did not undo the first - the door is still one-way")

        # THE COLLISION GUARD, EXERCISED DETERMINISTICALLY. `stamp` is injectable precisely so this control does not
        # depend on two writes landing in the same wall-clock second: the timing-dependent version passed whether the
        # guard ran or not, which is BUG-1180 (a control with the bulb removed).
        first = _backup(cfg, stamp="20260101000000")
        second = _backup(cfg, stamp="20260101000000")
        if first == second or not first.exists() or not second.exists():
            mark(CONTROL_LABELS[9], f"one stamp produced {first.name} twice instead of two separate files")
        elif first.read_bytes() != second.read_bytes():
            mark(CONTROL_LABELS[9], "the second backup does not hold the same bytes as the first")

        # A TRUNCATED BACKUP MUST NEVER BE INSTALLED. A crash between create and fsync leaves a valid-NAME file with
        # half the bytes; installing it and printing OK would turn the recovery command into an outage.
        corrupt = Path(tmp) / "corrupt.yaml"
        corrupt.write_text(body, encoding="utf-8")
        (Path(tmp) / "corrupt.yaml.bak.20260101000001").write_text("active_provider: [unclosed\n", encoding="utf-8")
        if rollback(cfg=corrupt) == 0:
            mark(CONTROL_LABELS[10], "a backup that does not parse was installed")
        elif corrupt.read_text(encoding="utf-8") != body:
            mark(CONTROL_LABELS[10], "a refused rollback still touched the home")

    failed = {label for label, _ in failures}
    for label in CONTROL_LABELS:
        print(f"  {'FAIL' if label in failed else 'ok  '} {label}")
    for label, detail in failures:
        print(f"CONTROL FAILED [{label}]: {detail}", file=sys.stderr)
    if failures:
        return 1
    print(f"selftest: {len(CONTROL_LABELS)}/{len(CONTROL_LABELS)} controls green")
    return 0


def main(argv: list[str]) -> int:
    mode = argv[0] if argv else "--dry-run"
    if mode == "--selftest":
        return selftest()
    if mode == "--rollback":
        return rollback()
    edits = declared_edits(*pointers())
    if mode == "--apply-now":
        return apply_edits([e for e in edits if e[3] == "now"], dry_run=False)
    if mode == "--apply-flip":
        _warn_flip()
        return apply_edits([e for e in edits if e[3] == "flip"], dry_run=False, expect_binding=True)
    if mode == "--apply-all":
        _warn_flip()
        return apply_edits(edits, dry_run=False, expect_binding=True)
    if mode in ("--dry-run", "-h", "--help"):
        print("DRY-RUN / usage:")
        print("  --apply-now   the safe phase (nvidia off, thinking effort lowered)")
        print("  --apply-flip  the provider binding (T-174)")
        print("  --apply-all   both, in order")
        print("  --rollback    restore the newest backup")
        print("  --selftest    known-answer controls on a FIXTURE home")
        return apply_edits(edits, dry_run=True)
    print(f"FATAL: unknown mode '{mode}'.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
