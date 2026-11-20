#!/usr/bin/env python3
"""test_cache_gate_policy.py — BUG-1663 controls: ONE gate per fact, and the surviving gate is measured-true.

THE CONTRADICTION THESE CLOSE. Two governance artifacts asserted the engine's cache configuration and disagreed:
D2460/D2463 (via `assert_omlx_no_cache`, wired into `just stage4`) refused `cache.enabled=true` outright, while
D-3465 (via `config/engine.yaml#engine.decode_policy`, enforced by `pipeline.engine_policy`) measured cache-ON +
mid-system-cache-OFF as the ONLY byte-identical arm and the FASTEST one (pass^k 1.0000 at 14.9 s/cluster versus
29.7 s with cache off). A corpus run could satisfy one and not the other: the gate refused the exact arm the
policy requires. Two switches for one fact is the BUG-1660 shape, and here it blocked a 21-hour run at second 0.

WHAT THE MEASUREMENT SETTLED. `store_cache_main_dispatch` was 39.8 / 40.1 / 40.3 ms over three consecutive live
batches with ZERO `adaptive_prefill_throttle` and ZERO `Evicting idle model` markers — 20-75x below the thrash
signature D2460 exists to catch (817 ms -> 3.08 s -> 9.8 s). So the refusal keyed on a FLAG whose CONDITION is
absent, while the value question has a declared home that already covers it.

WHAT THESE CONTROLS PROTECT: the flag that is still measured-true on its own (`hot_cache_only`) still refuses;
a healthy settings file no longer refuses; the decode policy is DELEGATED to, not restated (a gate that copies a
policy is a second home); the delegation cannot be silently dropped; and an unreadable settings file refuses.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.omlx_call import assert_omlx_no_cache  # noqa: E402

HEALTHY = {
    "cache": {"enabled": True, "hot_cache_only": False, "gdn_ssd_split_enabled": True},
    "server": {"preserve_mid_system_cache": False},
}


def _fixture(**overrides) -> str:
    d = json.loads(json.dumps(HEALTHY))
    for dotted, value in overrides.items():
        outer, inner = dotted.split("__")
        d[outer][inner] = value
    p = Path(tempfile.mkdtemp(prefix="bug1663_")) / "settings.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return str(p)


def _raises(fn) -> str:
    try:
        fn()
    except RuntimeError as e:
        return str(e)
    raise AssertionError("expected RuntimeError — the gate did not refuse")


def test_hot_cache_only_still_refuses():
    """The one flag still measured-true on its own: dispatch 1 ms -> 305 ms as the 8 GB hot cache filled."""
    msg = _raises(lambda: assert_omlx_no_cache(_fixture(cache__hot_cache_only=True)))
    assert "hot_cache_only" in msg and "D2460" in msg, msg


def test_a_healthy_engine_no_longer_refuses():
    """The live configuration: cache on, SSD split on, mid-system cache off, hot-cache-only off."""
    assert_omlx_no_cache(_fixture())   # no raise


def test_the_decode_policy_is_delegated_not_restated():
    """A gate that copies a policy is a second home for it — it must CALL the declared one."""
    src = (REPO / "pipeline" / "omlx_call.py").read_text(encoding="utf-8")
    assert "assert_decode_policy(strict=True)" in src, (
        "the cache gate no longer delegates the value question to pipeline.engine_policy"
    )
    assert 'if cache.get("enabled"):' not in src, (
        "the blanket cache.enabled refusal is back — it refuses the arm D-3465 measured as the only "
        "byte-identical one, without measuring the thrash condition it stands in for (BUG-1663)"
    )


def test_an_unreadable_settings_file_refuses():
    p = Path(tempfile.mkdtemp(prefix="bug1663_")) / "settings.json"
    p.write_text("{not json", encoding="utf-8")
    assert "cannot parse" in _raises(lambda: assert_omlx_no_cache(str(p)))


def test_a_missing_settings_file_does_not_claim_verification():
    """No file must not read as 'checked and clean' — the gate says it cannot verify, then proceeds."""
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        assert_omlx_no_cache(str(Path(tempfile.mkdtemp(prefix="bug1663_")) / "absent.json"))
    assert "cannot verify" in buf.getvalue()


def test_both_gates_agree_on_the_live_machine():
    """The end-to-end property: the justfile's gate and the declared policy must not contradict each other."""
    assert_omlx_no_cache()          # raises if the declared policy is out of force
    from pipeline.engine_policy import assert_decode_policy
    assert_decode_policy(strict=True)


def _main() -> int:
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for name, fn in tests:
        try:
            fn()
            print(f"  ✅ {name}")
        except Exception as e:  # noqa: BLE001 - a control reports
            print(f"  ❌ {name}: {type(e).__name__}: {e}")
            bad += 1
    print(f"\n{'✅' if not bad else '❌'} test_cache_gate_policy: {len(tests) - bad}/{len(tests)} controls held")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(_main())
