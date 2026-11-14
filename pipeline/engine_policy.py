#!/usr/bin/env python3
"""engine_policy.py - THE ENGINE SETTINGS THAT CHANGE THE TOKENS, asserted instead of assumed.

WHY THIS MODULE EXISTS (BUG-1448, D-3465). R7 fixes `temperature: 0.0` and R14 stamps the model, the
schema and the pipeline commit. Neither of those is the whole determinism story on this engine: oMLX's
KV/prefix cache changes the OUTPUT. Measured 2026-11-13 on 24 real clusters at 1 worker through the
production call path, two independent runs each:

    cache ON,  preserve_mid_system_cache ON   pass_k_text 0.0526   (~17.3 s/cluster)  <- the old default
    cache OFF, preserve_mid_system_cache ON   pass_k_text 1.0000   (~29.7 s/cluster)
    cache ON,  preserve_mid_system_cache OFF  pass_k_text 1.0000   (~14.9 s/cluster)  <- DECLARED HERE

So reproducibility on this box is a SERVER SETTING, not a code property, and the setting lives in a file
this repository does not own (`~/.omlx/settings.json`). A value nobody asserts is a value that drifts:
an engine update, a GUI toggle or a reinstall silently restores the drift, and an 86-hour generation then
produces prose that no re-run can settle. That is the defect class this module closes.

WHAT IT DOES NOT DO. It does not write the setting. A generator that silently reconfigures its own engine
mid-run is a worse defect than the one above (D-2455/D-2456: never blind-start or reconfigure the engine).
It READS and it REFUSES, with the exact command to fix it in the message.

CLI:
  python3 pipeline/engine_policy.py --check     # exit 0 declared policy in force, 1 not, 2 unreadable
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent
_DECLARED: dict[str, Any] | None = None


def declared() -> dict[str, Any]:
    """The `engine.decode_policy` block from config/engine.yaml (C12: one home, no restated values)."""
    global _DECLARED
    if _DECLARED is None:
        import yaml  # noqa: PLC0415 - a config read, not a hot path

        doc = yaml.safe_load((ROOT / "config" / "engine.yaml").read_text(encoding="utf-8")) or {}
        block = (doc.get("engine") or {}).get("decode_policy") or {}
        if not block.get("required"):
            raise RuntimeError(
                "config/engine.yaml#engine.decode_policy.required is missing - the policy has no home, "
                "so no run can assert it (C12)"
            )
        _DECLARED = block
    return _DECLARED


def settings_path() -> Path:
    """Where the engine persists its settings, resolved from config (never hardcoded here)."""
    return Path(os.path.expanduser(str(declared().get("settings_file", "~/.omlx/settings.json"))))


def read_settings(path: Path | None = None) -> dict[str, Any]:
    """Read the engine's persisted settings. Raises FileNotFoundError when the engine is not installed."""
    p = path or settings_path()
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def decode_policy_faults(settings: dict[str, Any], required: dict[str, Any] | None = None) -> list[str]:
    """Every declared setting whose LIVE value differs. Empty list means the policy is in force.

    The keys are compared against the top-level AND the nested blocks the engine uses (`server.*`,
    `cache.*`), because oMLX has moved a key between blocks across versions and a policy that reads only
    one nesting level would report "in force" for a setting it never found.
    """
    want = required if required is not None else declared()["required"]
    faults: list[str] = []
    for key, expected in want.items():
        found, actual = False, None
        if key in settings:
            found, actual = True, settings[key]
        else:
            for block in settings.values():
                if isinstance(block, dict) and key in block:
                    found, actual = True, block[key]
                    break
        if not found:
            faults.append(f"{key}: NOT PRESENT in the engine settings (declared {expected!r})")
        elif bool(actual) is not bool(expected) if isinstance(expected, bool) else actual != expected:
            faults.append(f"{key}: engine has {actual!r}, declared {expected!r}")
    return faults


def settings_digest(settings: dict[str, Any] | None = None) -> str:
    """A 16-hex digest of the DECLARED keys' EFFECTIVE values, for the provenance stamp (BUG-1449).

    WHY THIS EXISTS. D-3465 made the decode policy a run-start assertion, so a run cannot BEGIN under the
    wrong settings — but nothing recorded WHICH policy produced the records, so two corpora generated under
    different engine arms carry identical provenance (the 7.5%-content arm and the byte-identical arm look
    the same after the fact). The stamp has one hook that can carry this without changing a single record:
    `manifest_hash` (pipeline/stamp.py), which folds a canonical JSON of the manifest into every record.

    WHAT IT DIGESTS, AND WHAT IT DELIBERATELY DOES NOT. Only the keys `engine.decode_policy.required`
    declares, resolved to their EFFECTIVE values (the engine has moved a key between top-level and nested
    blocks across versions, so the same resolution order `decode_policy_faults` uses is reused). It does NOT
    digest the whole settings file: every unrelated GUI toggle (window sizes, keep-warm intervals) would then
    move the hash of the entire corpus, which is a provenance stamp that says "something changed" instead of
    "the tokens changed". A missing key is digested as the literal "NOT PRESENT" - an absent setting is a
    state of the arm, not a reason to skip.

    `settings=None` reads the live engine settings; a caller may pass a modified dict to answer
    "would this configuration stamp differently?" without touching the engine.
    """
    live = read_settings() if settings is None else settings
    want = declared()["required"]
    effective: dict[str, Any] = {}
    for key in sorted(want):
        found, actual = False, None
        if key in live:
            found, actual = True, live[key]
        else:
            for block in live.values():
                if isinstance(block, dict) and key in block:
                    found, actual = True, block[key]
                    break
        effective[key] = actual if found else "NOT PRESENT"
    payload = json.dumps({"home": "config/engine.yaml#engine.decode_policy", "effective": effective},
                         sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def assert_decode_policy(strict: bool = True) -> list[str]:
    """Refuse a generation run whose engine would emit a different corpus than the declared one.

    `strict=False` returns the faults instead of raising, for callers that must report rather than stop
    (a probe, an integrity check). Default is strict: the caller that matters is an 86-hour run.
    """
    try:
        settings = read_settings()
    except (OSError, ValueError) as exc:
        # An UNREADABLE settings file is not a pass. Silence here is how the drift got in.
        faults = [f"engine settings unreadable at {settings_path()}: {type(exc).__name__}: {exc}"]
    else:
        faults = decode_policy_faults(settings)
    if faults and strict:
        raise RuntimeError(
            "ENGINE DECODE POLICY NOT IN FORCE - refusing to generate (BUG-1448/D-3465):\n  - "
            + "\n  - ".join(faults)
            + f"\n  fix: set it in {settings_path()} (oMLX > Global Settings), or run "
            f"`python3 pipeline/engine_policy.py --check` for the declared values."
        )
    return faults


def main(argv: list[str] | None = None) -> int:
    """CLI: report the declared policy against the live engine. Exit 0 in force, 1 not, 2 unreadable."""
    args = list(sys.argv[1:] if argv is None else argv)
    if "--check" not in args:
        print(__doc__)
        return 2
    want = declared()["required"]
    try:
        settings = read_settings()
    except (OSError, ValueError) as exc:
        print(f"❌ UNVERIFIED: engine settings unreadable at {settings_path()}: {exc}", file=sys.stderr)
        return 2
    faults = decode_policy_faults(settings, want)
    if faults:
        print("❌ DECODE POLICY NOT IN FORCE (BUG-1448/D-3465):", file=sys.stderr)
        for f in faults:
            print(f"   - {f}", file=sys.stderr)
        return 1
    print(f"✅ decode policy in force: {want} ({settings_path()})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
