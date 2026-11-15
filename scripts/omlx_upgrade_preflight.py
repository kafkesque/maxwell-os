#!/usr/bin/env python3
"""omlx_upgrade_preflight.py — snapshot the engine's SERVED numbers before an oMLX upgrade and DIFF them after.

WHY THIS EXISTS (2026-11-12, owner asked "is it worth updating to 0.8.0rc1"). Three facts made a snapshot the
right artifact rather than a promise to be careful:

1. The REPOSITORY DECLARES what the engine serves. `config/agent_context.yaml` binds `served_window` to
   `~/.omlx/model_settings.json#models.<model>.max_context_window`, and the agent-side declaration lives in
   `~/.config/goose/custom_providers/maxwell_omlx.json`. An app upgrade that rewrites `settings.json` /
   `model_settings.json` can move a window WITHOUT touching the repo, so the declaration goes stale silently -
   and a stale window is the class of defect this tree has already paid for (D-3151: a refusal spoken from
   recollection instead of an engine reading).
2. The release notes claim speed changes (gpt-oss prefill ~4x on 0.8.0rc1). A claim is not a measurement on THIS
   machine, so the same snapshot records the version and model pool that any before/after benchmark must be
   attributed to.
3. It is a RELEASE CANDIDATE. The vendor itself points at 0.7.3 for stability, so the rollback path has to be
   named before the upgrade, not after.

WHAT IT DOES NOT DO: it never installs, restarts or configures anything, and it needs no API key (the `/health`
endpoint is open; `/v1/models` is not, so the model pool is read from health plus the settings files).

USAGE
    python3 scripts/omlx_upgrade_preflight.py --snapshot            # before the upgrade
    python3 scripts/omlx_upgrade_preflight.py --verify <snapshot>   # after it; rc 1 if a window MOVED
    python3 scripts/omlx_upgrade_preflight.py --selftest            # the diff's known-answer controls
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

RC_OK, RC_DRIFT, RC_FAULT = 0, 1, 2

#: C12: EVERY path, host and port below is READ from the config that already declares it, never re-spelled here.
#: `config/engine.yaml#engine` owns the engine's own coordinates; `config/agent_context.yaml#homes` owns the two
#: settings files and the agent-side declaration. A second spelling in this file would be a second home, which is
#: the defect C12 exists to prevent - and R5 flagged exactly that on the first version of this script.


def _engine_cfg() -> dict[str, Any]:
    """The engine's declared coordinates (config/engine.yaml#engine)."""
    import yaml

    return (yaml.safe_load((_ROOT / "config" / "engine.yaml").read_text(encoding="utf-8")) or {}).get("engine") or {}


def _homes_cfg() -> dict[str, Any]:
    """The declared HOME facts (config/agent_context.yaml#homes): served_window, server_settings, declaration."""
    import yaml

    doc = yaml.safe_load((_ROOT / "config" / "agent_context.yaml").read_text(encoding="utf-8")) or {}
    homes = doc.get("homes") or {}
    if not homes:
        raise SystemExit("FAIL-CLOSED (omlx-preflight): config/agent_context.yaml#homes is not declared - the two "
                         "settings files and the agent declaration have no home to be read from (C16)")
    return homes


def _health_url() -> str:
    """The engine's health endpoint, composed from the declared host and port."""
    engine = _engine_cfg()
    return f"http://{engine.get('host')}:{engine.get('port')}/health"


def _served_window_path() -> Path:
    """`~/.omlx/model_settings.json#models.<model>.max_context_window` -> the PATH half, expanded."""
    raw = str(_homes_cfg().get("served_window") or "")
    if not raw:
        raise SystemExit("FAIL-CLOSED (omlx-preflight): agent_context.yaml#homes.served_window is not declared")
    return Path(raw.split("#", 1)[0]).expanduser()


def _server_settings_path() -> Path:
    """The server's own settings file, expanded from its declared home."""
    raw = str(_homes_cfg().get("server_settings") or "")
    if not raw:
        raise SystemExit("FAIL-CLOSED (omlx-preflight): agent_context.yaml#homes.server_settings is not declared")
    return Path(raw).expanduser()


def _goose_provider_path() -> Path:
    """The agent-side declaration of what the engine serves, expanded from its declared home."""
    raw = str(_homes_cfg().get("declaration") or "")
    if not raw:
        raise SystemExit("FAIL-CLOSED (omlx-preflight): agent_context.yaml#homes.declaration is not declared")
    return Path(raw).expanduser()


def _evidence_prefix() -> Path:
    """`config/engine.yaml#engine.preflight_evidence_prefix`, a PATH PREFIX (the stamp is appended)."""
    raw = str(_engine_cfg().get("preflight_evidence_prefix") or "")
    if not raw:
        raise SystemExit("FAIL-CLOSED (omlx-preflight): config/engine.yaml#engine.preflight_evidence_prefix is not "
                         "declared - an evidence file with no declared home is a file nobody will look for")
    return _ROOT / raw


def _sha(path: Path) -> str | None:
    """The file's sha256_16, or None when it does not exist - absent is a reading, never a hash of nothing."""
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def _json(path: Path) -> dict[str, Any] | None:
    """Parse a settings file, or None. A malformed settings file is reported by the caller, never swallowed."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None


def engine_version() -> str | None:
    """The installed app's version, from the binary itself - never from a recollection."""
    cli = str(_engine_cfg().get("launch_cli") or "")
    if cli:
        candidate = Path(cli)
        try:
            out = subprocess.run([str(candidate), "--version"], capture_output=True, text=True, timeout=30)
            if out.returncode == 0:
                return (out.stdout or out.stderr).strip().splitlines()[-1].strip()
        except (OSError, subprocess.SubprocessError):
            return None
    return None


def health() -> dict[str, Any] | None:
    """The engine's own /health payload, or None when it is not answering (reported, never defaulted)."""
    try:
        with urllib.request.urlopen(_health_url(), timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def served_windows(settings: dict[str, Any] | None) -> dict[str, Any]:
    """Per-model max_context_window, read from the file the repo's declaration POINTS AT (agent_context.yaml)."""
    models = (settings or {}).get("models") or {}
    out: dict[str, Any] = {}
    if isinstance(models, dict):
        for name, block in models.items():
            if isinstance(block, dict):
                out[str(name)] = block.get("max_context_window")
    return out


def declared_context_limits() -> dict[str, Any]:
    """What the AGENT side declares, so a drift between the two homes is visible in one place."""
    data = _json(_goose_provider_path()) or {}
    out: dict[str, Any] = {}
    for model in data.get("models") or []:
        if isinstance(model, dict) and model.get("name"):
            out[str(model["name"])] = model.get("context_limit")
    return out


def snapshot() -> dict[str, Any]:
    """Everything a before/after comparison needs, captured in one reading."""
    settings_path = _server_settings_path()
    model_settings_path = _served_window_path()
    model_settings = _json(model_settings_path)
    return {
        "schema_version": "1.0",
        "taken_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "engine_version": engine_version(),
        "app_plist_version": _plist_version(),
        "settings_sha256_16": _sha(settings_path),
        "model_settings_sha256_16": _sha(model_settings_path),
        "model_settings_parses": model_settings is not None,
        "served_windows": served_windows(model_settings),
        "declared_context_limits": declared_context_limits(),
        "declared_context_source": str(_goose_provider_path()),
        "declared_provider_exists": _goose_provider_path().exists(),
        "health": health(),
    }


def _plist_version() -> str | None:
    """The .app bundle's declared version - a second home for the same fact, so it is read, not assumed equal."""
    bundle = str(_engine_cfg().get("bundle") or "")
    plist = Path(bundle) / "Info.plist"
    if not plist.exists():
        return None
    try:
        out = subprocess.run(["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleShortVersionString", str(plist)],
                             capture_output=True, text=True, timeout=15)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def diff_snapshots(before: dict[str, Any], after: dict[str, Any]) -> tuple[list[str], list[str]]:
    """PURE: (moved, notes). A MOVED window is drift and an engine-VERSION change is a MOVE too (D-3179: it
    un-calibrates every seat); every other change is a note, so the verdict stays precise."""
    moved: list[str] = []
    notes: list[str] = []
    if before.get("engine_version") != after.get("engine_version"):
        # D-3179: every calibration receipt is keyed to engine.version, so a version change makes ALL SIX role
        # seats UNCALIBRATED until re-baselined. This is a MOVE, not a note — the bracket's job is to bracket the
        # upgrade, and an upgrade whose derived seat face did not follow is the exact silent defect BUG-1511 was.
        moved.append(f"engine_version {before.get('engine_version')!r} -> {after.get('engine_version')!r}: "
                     f"every calibration receipt is keyed to engine.version (D-3179), so ALL SIX role seats are "
                     f"UNCALIBRATED until re-baselined via `python3 scripts/hardware_calibrate.py`")
    b_windows = before.get("served_windows") or {}
    a_windows = after.get("served_windows") or {}
    for name in sorted(set(b_windows) | set(a_windows)):
        if name not in a_windows:
            moved.append(f"model {name!r} is NO LONGER DECLARED by the engine (was max_context_window="
                         f"{b_windows.get(name)!r})")
        elif name not in b_windows:
            moved.append(f"model {name!r} is NEWLY declared by the engine (max_context_window="
                         f"{a_windows.get(name)!r}) - no repo declaration covers it yet")
        elif b_windows[name] != a_windows[name]:
            moved.append(f"model {name!r} max_context_window MOVED {b_windows[name]!r} -> {a_windows[name]!r}")
    for key in ("settings_sha256_16", "model_settings_sha256_16"):
        if before.get(key) != after.get(key):
            notes.append(f"{key} {before.get(key)!r} -> {after.get(key)!r}")
    b_health, a_health = before.get("health") or {}, after.get("health") or {}
    for key in ("default_model",):
        if b_health.get(key) != a_health.get(key):
            notes.append(f"health.{key} {b_health.get(key)!r} -> {a_health.get(key)!r}")
    #: DECLARED vs SERVED (found by USING this rail on the real 0.7.3 -> 0.8.0rc1 upgrade, 2026-11-12). A snapshot
    #: that compares the engine only against ITSELF cannot see the DECLARATION drifting away from it - and the
    #: declaration is the thing every agent reads. Compared only where the engine carries an override: a model with
    #: no override serves the model's own window, which /v1/models is the only place to ask (and it needs the key).
    a_decl = after.get("declared_context_limits") or {}
    for name in sorted(set(a_decl) & set(a_windows)):
        if a_windows[name] is not None and a_decl[name] != a_windows[name]:
            moved.append(f"model {name!r} is DECLARED {a_decl[name]!r} by the agent but SERVED {a_windows[name]!r}"
                         f" - the declaration is what an agent obeys, so this is drift even when the engine is stable")
    no_override = sorted(n for n, v in a_windows.items() if v is None)
    if no_override:
        notes.append(f"{len(no_override)} of {len(a_windows)} served model(s) carry NO settings override "
                     f"(MEASURED 2026-11-12: {', '.join(no_override[:3])}{'...' if len(no_override) > 3 else ''}) - "
                     f"the engine serves each model's own window, so a settings-only comparison is silent about them")
    if not after.get("model_settings_parses", True):
        moved.append("model_settings.json no longer PARSES after the upgrade - every served window is now unreadable")
    return moved, notes


def snapshot_main() -> int:
    """`--snapshot`: write the reading, then say what the evidence file is for."""
    rec = snapshot()
    prefix = _evidence_prefix()
    prefix.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = prefix.with_name(f"{prefix.name}{stamp}.json")
    #: C6: the snapshot is the ONLY record of what the engine served before the upgrade, so losing it to a crash
    #: mid-write would leave the upgrade unbracketed. Written through the repo's crash-safe writer (tempfile ->
    #: fsync -> os.replace), never a bare write_text. R5 (deep) rejected the first version for exactly this.
    from pipeline.io_guard import safe_write

    safe_write(out, json.dumps(rec, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    print(f"engine {rec['engine_version']!r} (bundle {rec['app_plist_version']!r}) · "
          f"{len(rec['served_windows'])} served model(s) · health={'up' if rec['health'] else 'DOWN'}")
    if not rec["declared_provider_exists"]:
        print(f"  ⚠️  {rec['declared_context_source']} does not exist - the agent-side declaration is unreadable "
              f"on this machine, so served-vs-declared cannot be compared")
    print(f"wrote {out.relative_to(_ROOT)}")
    print("now upgrade, then: python3 scripts/omlx_upgrade_preflight.py --verify "
          f"{out.relative_to(_ROOT)}")
    return RC_OK


def verify_main(path: Path) -> int:
    """`--verify <snapshot>`: rc 1 when a served window MOVED or the engine VERSION changed (D-3179: the seats
    must be re-calibrated), because a stale declaration is the defect."""
    try:
        before = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL-CLOSED (omlx-preflight): {path} is not a readable snapshot ({exc})", file=sys.stderr)
        return RC_FAULT
    after = snapshot()
    moved, notes = diff_snapshots(before, after)
    for note in notes:
        print(f"  note  {note}")
    for item in moved:
        print(f"  MOVED {item}")
    if moved:
        print(f"\nFAIL: {len(moved)} declaration(s) moved. For a served-window move, re-run the rails that read "
              f"them (python3 scripts/check_agent_surface.py --check) and repair config/agent_context.yaml + the "
              f"goose provider BEFORE any pipeline run. For an engine-VERSION change, re-baseline the six seats "
              f"(`python3 scripts/hardware_calibrate.py` until the planning budget is quiet, then --write). Roll "
              f"back to the snapshot's version {before.get('engine_version')!r} is always available.")
        return RC_DRIFT
    print(f"\nok: no served window moved and the engine version is unchanged "
          f"({len(after.get('served_windows') or {})} model(s) compared, engine {after.get('engine_version')!r}).")
    return RC_OK


def selftest() -> int:
    """Known-answer controls: a control that has never been seen to fire is a comment (BUG-492)."""
    base = {"engine_version": "0.7.3", "served_windows": {"a": 32768, "b": 131072},
            "settings_sha256_16": "x", "model_settings_sha256_16": "y", "model_settings_parses": True,
            "health": {"default_model": "m1"}}
    cases = []
    moved, notes = diff_snapshots(base, dict(base))
    cases.append(("identical readings move nothing", moved == [] and notes == [], moved, notes))
    after = json.loads(json.dumps(base))
    after["served_windows"]["a"] = 16384
    moved, _ = diff_snapshots(base, after)
    cases.append(("a narrower window is a MOVE", len(moved) == 1 and "16384" in moved[0], moved, None))
    after2 = json.loads(json.dumps(base))
    del after2["served_windows"]["b"]
    moved, _ = diff_snapshots(base, after2)
    cases.append(("a model the engine stops declaring is a MOVE", len(moved) == 1 and "NO LONGER" in moved[0],
                  moved, None))
    after3 = json.loads(json.dumps(base))
    after3["settings_sha256_16"] = "z"
    moved, notes3 = diff_snapshots(base, after3)
    cases.append(("a settings byte change is a NOTE, not a MOVE", moved == [] and len(notes3) == 1, notes3, None))
    after5 = json.loads(json.dumps(base))
    after5["declared_context_limits"] = {"a": 4096}
    moved, _ = diff_snapshots(base, after5)
    cases.append(("a DECLARED limit that disagrees with the served window is a MOVE", len(moved) == 1, moved, None))
    after4 = json.loads(json.dumps(base))
    after4["model_settings_parses"] = False
    moved, _ = diff_snapshots(base, after4)
    cases.append(("an unparseable settings file is a MOVE", any("no longer PARSES" in m for m in moved), moved, None))
    after6 = json.loads(json.dumps(base))
    after6["engine_version"] = "0.8.0rc1"
    moved, _ = diff_snapshots(base, after6)
    cases.append(("an engine version change is a MOVE (seats must be re-calibrated, D-3179)",
                  len(moved) == 1 and "UNCALIBRATED" in moved[0], moved, None))
    bad = 0
    for name, ok, detail, _extra in cases:
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {name}{'' if ok else ' :: ' + str(detail)}")
    print(f"selftest: {'ok - every control fired' if not bad else f'FAIL - {bad} control(s) did not fire'} "
          f"({len(cases)} controls)")
    return RC_OK if not bad else RC_FAULT


def main(argv: list[str] | None = None) -> int:
    """CLI: exactly one of --snapshot | --verify <file> | --selftest (C16: a bare run decides nothing)."""
    parser = argparse.ArgumentParser(description="Snapshot oMLX's served numbers before an upgrade and diff after.")
    parser.add_argument("--snapshot", action="store_true")
    parser.add_argument("--verify", metavar="SNAPSHOT")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    given = [bool(args.snapshot), bool(args.verify), bool(args.selftest)]
    if sum(given) != 1:
        print("FAIL-CLOSED (omlx-preflight): exactly one of --snapshot | --verify <file> | --selftest is required "
              "(C16)", file=sys.stderr)
        return RC_FAULT
    if args.snapshot:
        return snapshot_main()
    if args.verify:
        return verify_main(Path(args.verify))
    return selftest()


if __name__ == "__main__":
    sys.exit(main())
