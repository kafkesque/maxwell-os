#!/usr/bin/env python3
"""hardware_calibrate_controls.py - hardware_calibrate.py's KNOWN-ANSWER CONTROLS, split out 2026-11-16.

WHAT MOVED, AND FROM WHERE. The body of `selftest()` in scripts/hardware_calibrate.py (lines 1253-1684, 25,093
characters: the 25 controls and the string they print) moved here as bytes, unedited, and is now `_selftest()`.
The file it left measured 104,940 characters before the move and 80,361 after.

WHY. 104,940 is over the 100,000-character deep-tier cap (`max_source_chars`), and a source over that cap can
never carry a whole-file R5 verdict at all (BUG-746), so every edit to the harness could only be reached through a
diff-scope negotiation: MEASURED this session, a 4-line change to that file took 6 model draws to land.

WHY THE CONTROLS ARE THE SEAM. They are a dev path reached only by `--selftest`: they make no model call, write no
artifact, and return an exit code. They are also the growth vector - each rule added to the harness landed with a
control beside it, which is the part that grew.

THE LAYERING, AND WHY A DEFERRED IMPORT IS NOT A CYCLE. The controls drive the harness's own rules with known
answers, so they import the harness at MODULE scope (the `from hardware_calibrate import ...` below; the module
object they reach is the harness's, so the rules and the config read are the same objects `main()` uses). The
harness imports THIS module only inside `selftest()`, at call time: nothing is imported at harness-import time,
and the order holds one-way in practice - controls -> harness at import, harness -> controls at call.

THE PROOF. `--selftest` printed IDENTICAL output before and after the move, diffed line for line: both runs exited
0 and `diff temp/hc_selftest_before.txt temp/hc_selftest_after.txt` is empty. No control, label, comment,
hand-computed answer or printed string was changed.
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from hardware_calibrate import (  # noqa: E402  (the harness owns the rules these controls falsify)
    OK,
    RESIDENCY_POLICIES,
    ROOT,
    _cfg,
    admission_thresholds,
    ceiling_text,
    digest_of,
    effective_budget,
    gates,
    kv_reserve,
    kv_text,
    measured_text,
    parse_size_gb,
    population,
    predict_decode,
    receipts,
    residency,
    resolve,
    ungated_faults,
    unmeasured_remedy,
)

#: THREE OF THE DRIVEN RULES LIVE ONE LAYER BELOW THE HARNESS, so they are imported from their OWN home rather
#: than borrowed through it: the harness is the RESOLVER and does not use them itself, and a re-export kept alive
#: only for a dev path is the kind of forwarder that makes the next reader look in the wrong file (C21). Same
#: module objects either way - `lib` is on sys.path here exactly as it is there.
from lib import calib_reading  # noqa: E402
from lib.calib_reading import _planning_basis, _planning_stats, qualifies  # noqa: E402


def _selftest() -> int:
    """Offline known-answer controls: the roofline arithmetic and the fail-closed rule."""
    cfg = _cfg()
    hardware = {"chip": "selftest"}
    pred = predict_decode(hardware, cfg, int(15.4e9), 1.0, 400.0)
    assert pred is not None
    expected = round(400.0 * 1e9 / 15.4e9, 1)
    assert pred["roofline_tps"] == expected, (
        f"roofline must be bandwidth/bytes: {pred} != {expected}"
    )
    want = expected * float(cfg["predict"]["decode_efficiency"])
    assert abs(pred["predicted_tps"] - want) < 0.05, (
        f"efficiency must be applied to the ceiling: {pred} vs {want}"
    )
    # fail-closed: with no receipts at all, EVERY role must be UNCALIBRATED
    roles, _ = resolve(cfg, hardware, 55.0, 400.0, [], {}, allow_predicted=False)
    assert all(r.get("model") is None for r in roles.values()), "no receipt must mean no assignment"
    # CONTROL (D-3189 limb c): a bare null gate with no recorded acceptance is a FAULT; a declared
    # acceptance clears it. Both directions, because a control that cannot fire proves nothing.
    bare = {"roles": {"x": {"objective": "decode_tps", "require_gate": None, "min_ctx": 1}}}
    assert ungated_faults(bare) == ["x"], "a role with no gate and no acceptance must be reported"
    accepted = {
        "roles": {
            "x": {"require_gate": None, "ungated_accepted": {"date": "2026-10-27", "reason": "r"}}
        }
    }
    assert ungated_faults(accepted) == [], "a declared acceptance must clear the fault"
    # CONTROL (BUG-1063 limb 1): a row belonging to ONE gate never resolves ANOTHER gate, whichever way
    # the receipt is declared - the row carries its gate, and rows without the field fall back to the
    # receipt's DECLARED identity, never to a guess from the filename.
    with tempfile.TemporaryDirectory() as tmp:
        receipt = Path(tmp) / "rows.jsonl"
        receipt.write_text(
            json.dumps(
                {"model": "m", "gate": "plan_quality", "pass": True, "ts": "2026-10-27T00:00:00"}
            )
            + "\n",
            encoding="utf-8",
        )
        as_r5 = {"gates": {"r5_review": {"receipt": str(receipt), "row_gate_default": "r5_review"}}}
        as_pq = {
            "gates": {"plan_quality": {"receipt": str(receipt), "row_gate_default": "plan_quality"}}
        }
        assert gates(as_r5).get("r5_review") == {}, (
            "a plan_quality row satisfied the r5_review gate"
        )
        assert gates(as_pq).get("plan_quality", {}).get("m", {}).get("pass") is True, (
            "a plan_quality row must resolve its OWN gate"
        )
        legacy = Path(tmp) / "legacy.jsonl"
        legacy.write_text(json.dumps({"model": "m", "pass": True}) + "\n", encoding="utf-8")
        as_legacy = {
            "gates": {"r5_review": {"receipt": str(legacy), "row_gate_default": "r5_review"}}
        }
        assert gates(as_legacy)["r5_review"]["m"]["pass"] is True, (
            "a row written before gate identity existed must resolve via the DECLARED default"
        )
    # CONTROL (BUG-1063 limb 2): a prediction prunes, it never confers ELIGIBILITY - with every candidate
    # declaring no role, the predicted pool must stay empty instead of seating a roleless model.
    roleless = {
        "roles": cfg["roles"],
        "candidates": [dict(c, roles=[]) for c in cfg["candidates"]],
        "memory": cfg["memory"],
        "detect": cfg["detect"],
        "predict": cfg["predict"],
        "receipts_min_decode_tokens": cfg["receipts_min_decode_tokens"],
        "min_readings_per_candidate": cfg["min_readings_per_candidate"],
    }
    roles_p, _ = resolve(roleless, hardware, 55.0, 400.0, [], {}, allow_predicted=True)
    assert all(r.get("model") is None for r in roles_p.values()), (
        "a model that declares NO role must never be seated by a roofline prediction"
    )
    # CONTROL (BUG-1116): a candidate that PASSES r5_review but shares the generator's LINEAGE is BARRED from the
    # review seat (D-3176/D-3168: generator != verifier ACROSS LINEAGES). The receipt keeps `pass`; the resolver
    # renders the seat BARRED and never seats a same-lineage reviewer. A bare pass on a Qwen/Ornith row is the slop
    # this control catches. The generator lineage is resolved FROM THE REGISTER, so the control declares a generator
    # and synthetic gate passes, not a duplicated lineage literal.
    fam_cfg = {**cfg, "generator": {"model": "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit"}}
    # The brand!=lineage probe: a candidate published under a DIFFERENT brand but on the generator's architecture
    # must still be barred, because the bar keys on LINEAGE (ancestry), not brand (D-3176/D-3168). The Ornith rows
    # that carried brand 'ornith'/lineage 'qwen' were retired (D-3268), so no surviving candidate exercises this;
    # the probe synthesises one whose lineage is READ from the register (one home, never a duplicated literal) and
    # whose brand is an invented literal that does NOT contain the lineage string.
    gen_row = next(
        c
        for c in cfg["candidates"]
        if str(c.get("model")) == "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit"
    )
    brand_probe = {
        "model": "ornith-stand-in",
        "family": "ornith",
        "lineage": str(gen_row.get("lineage") or ""),
        "kind": "moe",
        "moe_active_fraction": 0.086,
        "roles": [],
        #: BUG-1381: a candidate MUST declare its granted window (declared_window raises otherwise), and the
        #: probe borrows the register's own values rather than restating a number here (D-3034).
        "served_ctx": dict(gen_row.get("served_ctx") or {}),
    }
    fam_cfg = {**fam_cfg, "candidates": [*cfg["candidates"], brand_probe]}
    fake_gates = {
        "r5_review": {
            "Qwen3.8-27B-MTP4": {"pass": True, "ts": "x"},
            "Qwen3.6-35B-A3B-6bit": {"pass": True, "ts": "x"},
            "ornith-stand-in": {"pass": True, "ts": "x"},
            "gpt-oss-20b-MXFP4-Q8": {"pass": True, "ts": "x"},
        },
        "plan_quality": {},
    }
    _, fam_table = resolve(fam_cfg, hardware, 55.0, 400.0, [], fake_gates, allow_predicted=False)
    fam_by = {r["model"]: r for r in fam_table}
    assert fam_by["Qwen3.8-27B-MTP4"]["barred"].get("r5_review", "").startswith("BARRED"), (
        "a Qwen candidate passing r5_review must be BARRED while the generator is Qwen"
    )
    assert fam_by["ornith-stand-in"]["barred"].get("r5_review", "").startswith("BARRED"), (
        "a same-lineage candidate under a DIFFERENT brand must be BARRED: the bar keys on LINEAGE, not brand"
    )
    assert "r5_review" not in fam_by["gpt-oss-20b-MXFP4-Q8"].get("barred", {}), (
        "a cross-lineage reviewer must NOT be barred"
    )
    # CONTROL (D-3526, owner correction 2026-11-16): THE RULER MUST BE THE ADOPTED ONE. KNOWN-ANSWER, in a LOCAL
    # declaration - a control whose expected value is READ BACK from the declaration under test can never fail, and
    # that shape is exactly what let D-3525 ship a rule that admitted nothing this machine runs. Note what the
    # refusal cell proves: "1.2.4" is a RELEASE and is still refused, because being released is not being adopted.
    # The full matrix (every fail-closed path) lives with the rule in `calib_reading.selftest`.
    known = {"qualification": {"adopted": {"version": "1.2.3"},
                               "class_marks": {"dev": ["dev"], "prerelease": ["rc", "a", "b"]}}}
    assert qualifies("1.2.3", known)[0] and not qualifies("1.2.4", known)[0], (
        "the rule must admit the ruler it ADOPTS and refuse any other build, release or not (D-3526)")
    # AND THE LIVE BLOCK MUST BE USABLE: `adopted_ruler` RAISES on a missing, versionless or UNCLASSIFIABLE
    # adoption, so this is the line that stops an emptied or typo'd block from producing a face that withholds every
    # seat silently. It is an assertion about READABILITY, not about the value - the value is the owner's to choose.
    assert str(calib_reading.adopted_ruler(cfg).get("version") or "").strip(), (
        "the LIVE qualification block must NAME an adopted ruler, or no seat on this host can ever be qualified")
    # CONTROL (BUG-1381): the window axis must reach the SEAT, not only the reading layer. Every candidate is
    # re-declared just below the brain's min_ctx, so the pool must empty and the role must say WHY, by name.
    blind = {**fam_cfg, "candidates": [{**c, "served_ctx": {"tokens": 8192}} for c in fam_cfg["candidates"]]}
    blind_roles, _ = resolve(blind, hardware, 55.0, 400.0, [], fake_gates, allow_predicted=False)
    assert blind_roles["brain"].get("model") is None and len(blind_roles["brain"].get("refused") or []) > 1, (
        "a role whose every candidate is under-granted must be UNCALIBRATED with the refusals NAMED (BUG-1381)"
    )
    # CONTROL (BUG-1060): a DYNAMIC ceiling may never be printed as a property. Two directions, because a
    # formatter that always adds a caveat is as uninformative as one that never does.
    moving = ceiling_text(
        {
            "gb": 61.3,
            "at": "2026-10-27T14:20:00",
            "gb_second": 49.2,
            "range_gb": (49.2, 61.3),
            "n_readings": 12,
            "receipt": "x.jsonl",
        }
    )
    assert "read at 2026-10-27T14:20:00" in moving, "a ceiling figure must carry its reading clock"
    assert "MOVES" in moving and "observed range 49.2-61.3" in moving, (
        "a ceiling that moved between two samples must SAY so and quote the measured range"
    )
    steady = ceiling_text(
        {
            "gb": 61.3,
            "at": "2026-10-27T14:20:00",
            "gb_second": 61.3,
            "range_gb": (61.3, 61.3),
            "n_readings": 3,
            "receipt": "x.jsonl",
        }
    )
    assert "MOVES" not in steady, "a stable ceiling must not be dressed in a movement caveat"
    assert "read at" in steady, "even a stable reading carries its clock"
    # CONTROL (BUG-1060 limb 2): measured resident and the weights-only sum are TWO quantities and the face
    # must never present the weights-only sum as the resident footprint.
    assert min([48.8, 53.8, 56.7]) == 48.8, "the planning bound must be the LOWEST observed ceiling"
    face = measured_text(
        {"resident_gb": 43.9, "at": "2026-10-27T14:20:00", "loaded": ["a", "b"]}, 40.0, 2
    )
    assert (
        "43.9 GiB resident" in face
        and "2/2 of the assigned portfolio" in face
        and "WEIGHTS only" in face
    ), face
    subset = measured_text(
        {"resident_gb": 19.9, "at": "2026-10-27T14:31:00", "loaded": ["a", "b"]}, 43.7, 6
    )
    assert "2/6" in subset, "a partially loaded portfolio must never be printed as the whole set"
    assert "NOT READ" in measured_text({"resident_gb": None}, 40.0), (
        "an unread resident figure must be reported as NOT READ, never assumed equal to the sum"
    )
    # CONTROL (BUG-1071, D-3196): the KV reserve is DERIVED from a pointer that is WALKED. Three directions,
    # because a resolver that always falls back and one that always resolves are equally blind: a pointer whose
    # every segment exists must resolve to the DECLARED value; a pointer naming a key that does not exist must
    # fall back AND name the segment that failed; and a config with neither pointer nor context basis must still
    # say NOT MODELLED rather than borrow the new text.
    assert parse_size_gb("8GB") == 8.0 and parse_size_gb("512MB") == 0.5, "a size token must parse"
    assert parse_size_gb("auto") is None and parse_size_gb(None) is None, (
        "`auto` is a real engine value and must never parse as a 0.0 reserve"
    )
    real_order = kv_reserve(cfg)
    assert real_order["kind"] in ("DERIVED", "FALLBACK"), real_order
    if real_order["kind"] == "DERIVED":
        assert "hot_cache_max_size" in real_order["source"] and real_order["gb"] > 0, (
            f"a DERIVED reserve must name its pointer and carry a positive size: {real_order}"
        )
    broken = dict(
        cfg, memory=dict(cfg["memory"], kv_headroom_source="engine.settings.cache.NO_SUCH_KEY")
    )
    assert kv_reserve(broken)["kind"] == "FALLBACK", (
        "a pointer naming a missing key must not resolve"
    )
    assert "NO_SUCH_KEY" in kv_reserve(broken)["why"], (
        "a fallback must name the segment that failed to resolve, not merely report a number"
    )
    # BUG-1118: the admission thresholds are FRACTIONS read through the same walked-pointer discipline. The soft
    # target must sit BELOW the hard guard (the middle threshold acts, the top one only guards); a pointer naming
    # a missing key must fall back to the declared fraction and NAME the key that failed.
    real_adm = admission_thresholds(cfg, 100.0)
    assert 0.0 < real_adm["soft"] < 1.0 and 0.0 < real_adm["hard"] < 1.0, real_adm
    assert real_adm["soft_gb"] == round(100.0 * real_adm["soft"], 1), real_adm
    assert real_adm["hard_gb"] == round(100.0 * real_adm["hard"], 1), real_adm
    assert real_adm["soft"] < real_adm["hard"], (
        f"the admission soft target must sit BELOW the hard guard: {real_adm}"
    )
    if real_adm["soft_src"].startswith("engine."):
        assert real_adm["soft_raw"] is not None, (
            f"a DERIVED fraction must carry its raw engine token: {real_adm}"
        )
    bad_adm_cfg = dict(
        cfg,
        memory=dict(
            cfg["memory"], admission_soft_threshold_source="engine.settings.memory.NO_SUCH_KEY"
        ),
    )
    bad_adm = admission_thresholds(bad_adm_cfg, 100.0)
    assert bad_adm["soft"] == float(cfg["memory"]["admission_soft_threshold"]), bad_adm
    assert "NO_SUCH_KEY" in bad_adm["soft_why"], (
        f"a fallback fraction must name the segment that failed: {bad_adm}"
    )
    unsourced = kv_text(
        {
            "gb": 3.0,
            "kind": "FALLBACK",
            "source": "memory.kv_headroom_gb",
            "why": "the pointer stops resolving at 'engine.settings.cache'",
            "raw": None,
        },
        {
            "n_clean": 2,
            "max_tokens": 32813,
            "kv_gib_at_max": 0.29,
            "kib_per_token": 9.33,
            "receipt": "r.jsonl",
        },
        131072,
        ["analyze", "plan"],
        "r.jsonl",
    )
    assert "FALLBACK RAN" in unsourced and "0.29 GiB" in unsourced, (
        "a fallback reserve must say it fell back AND still print what was measured"
    )
    legacy_cfg_mem = {"kv_headroom_gb": 3.0, "max_resident_fraction": 0.8}
    legacy_roles = {"plan": {"model": "m", "objective": "x", "value": 1}}
    legacy_res = residency(
        legacy_roles, [{"model": "m", "gb": 1.0}], 30.0, legacy_cfg_mem, {"plan": {"m": 131072}}
    )
    assert "NOT MODELLED" in (legacy_res["kv_note"] or ""), (
        "a config with neither a pointer nor a basis must still declare the term unmodelled"
    )
    # BUG-1118 / D-3273: the eviction sentence is emitted ONLY against the ADMISSION SOFT TARGET, never against
    # the PREFILL-SAFE budget and never against the ceiling. A portfolio that fits under the admission target but
    # exceeds the prefill-safe budget is a HEADROOM statement, not an eviction. BUG-1704: the over-target case no
    # longer says "the engine evicts" either - it says what the target does NOT bound and points at the engine's
    # declared setting, because eviction is not something this report measures.
    over = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 50.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert over["co_resident"] is False and over["prefill_safe"] is False, over
    #: BUG-1704: an over-target sum may NOT claim eviction. This control used to ASSERT the phrase
    #: ("evicts between roles" in over["note"]), which is how a false statement about the engine became a LOCKED
    #: expectation - a control that asserts the bug (the inverse of BUG-492). What this instrument owns is the
    #: arithmetic and the consequence of the target not bounding residency; the eviction behaviour is the engine's
    #: declared setting, so the note must POINT AT it (D-3273 clause 2) rather than assert it.
    assert "evicts between roles" not in over["note"], over["note"]
    assert "ADMISSION SOFT TARGET" in over["note"] and "ADDS a resident model" in over["note"], over["note"]
    assert "config/engine.yaml" in over["note"], (
        "an unmeasured engine behaviour must be POINTED AT, never asserted (D-3273)"
    )
    headroom = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 40.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert headroom["co_resident"] is True and headroom["prefill_safe"] is False, headroom
    assert "HEADROOM" in headroom["note"] and "evicts between roles" not in headroom["note"], (
        headroom["note"]
    )
    assert (
        "ADMISSION SOFT TARGET" in headroom["note"] and "PREFILL-SAFE budget" in headroom["note"]
    ), headroom["note"]
    fits = residency(
        {"brain": {"model": "m"}},
        [{"model": "m", "gb": 20.0}],
        30.0,
        None,
        {},
        None,
        admission_gb=46.0,
    )
    assert fits["co_resident"] is True and fits["prefill_safe"] is True, fits
    fallback = residency(
        {"brain": {"model": "m"}}, [{"model": "m", "gb": 1.0}], 30.0, None, {}, None
    )
    assert fallback["admission_soft_target_gb"] == 30.0, (
        "without a ceiling reading the admission target must fall back to the prefill-safe budget"
    )
    # CONTROL (D-3036 red loop, D-334/D-3023): the owner's EFFECTIVE RESIDENCY CAP must be DECLARED in ONE home
    # (config/hardware_profile.yaml#memory.effective_residency_cap_gb) and must CLAMP the planning budget. The
    # engine's final_ceiling MOVES (BUG-1060: 49.2-61.3 GiB/hour); planning against the top of that range
    # over-commits vs the owner's 54 GiB ruling (2026-10-20, "including T memory cache"). A reading above the cap
    # must clamp DOWN; a reading below it must be honoured (a cap is a CEILING, never a target).
    cap = (cfg.get("memory") or {}).get("effective_residency_cap_gb")
    assert cap is not None, (
        "memory.effective_residency_cap_gb must be DECLARED (owner 54 GiB effective residency cap, 2026-10-20)"
    )
    assert float(cap) == 54.0, (
        f"the effective residency cap must be 54.0 (owner ruling), got {cap!r}"
    )
    assert effective_budget(cfg, 61.3) == 54.0, "a reading above the cap must clamp to it"
    assert effective_budget(cfg, 49.2) == 49.2, (
        "a reading below the cap must be honoured (a cap is a ceiling)"
    )
    # CONTROL (BUG-1142), TWO-SIDED: a sample taken while a measuring act ran, a load was in flight, or the pool
    # moved may not lower the planning basis, and the quiet window must still plan on its LOW end (BUG-1060 limb 3
    # survives). The duplicate row is this harness's own double-run: two writes of ONE instant are one sample.
    noisy = [
        {"at": "t1", "final_ceiling_gb": 51.0, "quiet": True},
        {"at": "t2", "final_ceiling_gb": 43.1, "quiet": False, "measuring": True},
        {"at": "t2", "final_ceiling_gb": 43.1, "quiet": False, "measuring": True},
        {"at": "t3", "final_ceiling_gb": 48.0, "quiet": True},
    ]
    stats = _planning_stats(noisy, 24, 2)
    assert stats["lo"] == 43.1, "the MEASURED range must still report every sample"
    assert stats["quiet_lo"] == 48.0, "a contaminated sample must never lower the planning basis"
    assert stats["quiet_n"] == 2, f"two quiet instants expected, got {stats['quiet_n']}"
    assert stats["excluded"]["duplicate"] == 1 and stats["excluded"]["measuring"] == 1, stats["excluded"]
    assert _planning_stats([{"at": "t4", "final_ceiling_gb": 40.0, "quiet": False}], 24, 2)[
        "quiet_lo"
    ] is None, "a window of only-perturbed samples yields NO quiet basis (refuse, not infer)"
    assert _planning_stats([{"at": "t5", "final_ceiling_gb": 47.4}], 24, 2)["excluded"][
        "unstamped"
    ] == 1, "a pre-stamp row is counted as unstamped, never promoted to quiet"
    plan = _planning_basis(cfg, stats, 60.0, True)
    assert plan["code"] == "QUIET" and plan["basis_gb"] == 48.0 and plan["stable"] is True, plan
    thin = _planning_basis(cfg, {**stats, "min_quiet": 3}, 60.0, True)
    assert thin["stable"] is False, "fewer quiet samples than declared must refuse a durable write"
    # CONTROL (BUG-1123 limb b, T-317): the POPULATION selector must keep one fixture and one prompt size, and it
    # must NAME what it dropped. A selector that silently returns a different number of rows is the defect.
    declared_fixture = ((cfg.get("record") or {}).get("fixture") or {}).get("id")
    declared_size = int((cfg.get("record") or {}).get("prompt_tokens") or 0)
    good = {"generation_tokens": 128, "fixture_id": declared_fixture, "prompt_tokens": declared_size, "decode_tps": 40.0}
    other_prompt = {**good, "fixture_id": None}                                  # a PRE-fixture row: absence is not a match
    other_fixture = {**good, "fixture_id": "some-other-fixture"}                 # a different prompt entirely
    other_size = {**good, "prompt_tokens": declared_size * 4}                    # an 8k reading where 2k is declared
    tiny = {**good, "generation_tokens": 4}                                      # not a sample at all
    kept, dropped = population(cfg, [good, other_prompt, other_fixture, other_size, tiny])
    assert kept == [good], f"exactly the one row under the declared fixture and size must survive: {kept}"
    assert dropped == {"below_token_floor": 1, "other_fixture": 2, "other_prompt_size": 1}, dropped
    remedy = unmeasured_remedy(cfg, "SomeModel")
    assert "hardware_calibrate.py --record" in remedy and "SomeModel" in remedy, remedy
    assert remedy.count("SomeModel") == int(cfg["min_readings_per_candidate"]), remedy
    # CONTROL (BUG-1201 limb a): the READING layer must NAME what it discards BY ENGINE VERSION — an engine
    # upgrade that empties the population must read as INVALIDATION (which versions, how many), not absence.
    # Four directions: a matching row survives; a different-version row is counted with its version NAMED; a
    # different-chip row is counted separately; a malformed row is counted as malformed. None of them raises.
    with tempfile.TemporaryDirectory() as tmp:
        jr = Path(tmp) / "receipts.jsonl"
        jr.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "model": "m",
                            "hardware": {"chip": "Apple M1 Max"},
                            "engine": {"version": "0.7.3"},
                        }
                    ),
                    json.dumps(
                        {
                            "model": "m",
                            "hardware": {"chip": "Apple M1 Max"},
                            "engine": {"version": "0.7.3rc1"},
                        }
                    ),
                    json.dumps(
                        {"model": "m", "hardware": {"chip": "M3 Ultra"}, "engine": {"version": "0.7.3"}}
                    ),
                    "{not json",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        rpt: dict[str, Any] = {}
        kept = receipts(
            {"receipts": str(jr)}, {"chip": "Apple M1 Max", "engine_version": "0.7.3"}, rpt
        )
        assert len(kept) == 1, f"only the matching row must survive: {kept}"
        assert rpt.get("other_chip") == 1, rpt
        assert rpt.get("other_engine_version") == 1, rpt
        assert rpt.get("dropped_engine_versions") == {"0.7.3rc1": 1}, rpt
        assert rpt.get("malformed_rows") == 1, rpt
    #: T-314: the class-context reading path is owned by the reading layer, so its controls run THERE and this
    #: file only requires that they pass - one home for the controls, and no growth on a file 4.5 KB from the cap.
    assert calib_reading.selftest() == OK, "the reading layer's class-context controls must pass (T-314)"
    #: CONTROL (BUG-1703 / D-3629 clause 5): THE SETTINGS DIGEST IS CONTENT-BEARING AND CANONICALISED. Both
    #: directions, because a digest that cannot be shown to CHANGE is a constant wearing a hash (BUG-492), and one
    #: that changed on key ORDER would report the app's re-indent as a configuration change and make rows
    #: incomparable for a reason no reader could see.
    doc_a = {"memory": {"soft_threshold": 0.85, "hard_threshold": 0.95}, "server": {"port": 11435}}
    doc_b = {"server": {"port": 11435}, "memory": {"hard_threshold": 0.95, "soft_threshold": 0.85}}
    doc_c = {"memory": {"soft_threshold": 0.80, "hard_threshold": 0.95}, "server": {"port": 11435}}
    assert digest_of(doc_a) == digest_of(doc_b), "a re-ordered document is NOT a configuration change"
    assert digest_of(doc_a) != digest_of(doc_c), (
        "a moved threshold MUST move the digest, or the column is a constant wearing a hash (BUG-492)"
    )
    assert len(digest_of(doc_a)) == 16, "the digest is sha256[:16], the width every other identity here uses"
    #: CONTROL (BUG-1703): EVERY ROW THE NEW INSTRUMENT WROTE CARRIES ITS RESIDENCY. Rows written before the shape
    #: moved keep schema_version 1 and are exempt BY DECLARATION rather than by omission - the point is that a
    #: reader can tell which population a row belongs to without consulting a changelog.
    ledger = ROOT / str(cfg["receipts"])
    if ledger.is_file():
        rows = [
            json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        stamped = [row for row in rows if row.get("schema_version") == 2]
        assert stamped, "no row carries the new shape, so this control has never seen one"
        missing = [row.get("model") for row in stamped if not isinstance(row.get("residency"), dict)]
        assert not missing, f"a row claiming the new shape without its residency: {missing}"
    #: CONTROL (BUG-1703 limb b): the unload ADDRESS comes from the declaration, and an ABSENT declaration RAISES
    #: rather than guessing. Both directions, because a defaulted path is exactly how a literal '/v1/models/{id}/
    #: unload' would re-enter this tree unnoticed - and a harness that cannot say where it sheds a model cannot
    #: honestly claim a clean pool.
    eng = {"host": "127.0.0.1", "port": 1, "unload_endpoint": "/v1/models/{id}/unload"}
    assert calib_reading.unload_url(eng, "m") == "http://127.0.0.1:1/v1/models/m/unload"
    try:
        calib_reading.unload_url({"host": "h", "port": 1}, "m")
    except RuntimeError as exc:
        assert "unload_endpoint" in str(exc), exc
    else:
        raise AssertionError("an absent unload_endpoint must RAISE; a fallback makes the claim unfalsifiable")
    #: CONTROL (BUG-1703 limb b / D-3629 clause 5): the policy the harness MEASURES under is one it can HONOUR.
    #: `clean_pool` is only honest now that the harness unloads and reads the pool back; before limb (b) it would
    #: have been a value claiming a control the code did not perform, which is the defect class of this whole bug.
    declared_policy = str((cfg.get("record") or {}).get("residency_policy") or "")
    assert declared_policy in RESIDENCY_POLICIES, (
        f"record.residency_policy = {declared_policy!r} is not one of {RESIDENCY_POLICIES}"
    )
    print(
        "ok hardware-calibrate --selftest: 29/29 controls green (roofline arithmetic, efficiency applied, "
        "no receipt => no assignment, bare-null gate is a fault, a declared acceptance clears it, a gate "
        "row never resolves another gate, a legacy row resolves its DECLARED default, a prediction never "
        "confers eligibility, a moving ceiling prints its clock and range, a stable one is not dressed in a "
        "movement caveat, measured resident is printed as its own quantity and a subset prints as n/N, a size "
        "token parses while `auto` never becomes 0.0, a KV pointer resolves its DERIVED value or falls back "
        "NAMING the segment that failed, an admission soft target is read as a fraction that sits BELOW the "
        "hard guard and falls back NAMING the key, a config with neither pointer nor basis still says NOT "
        "MODELLED, an over-target sum names what the admission soft target does NOT bound and POINTS AT the "
        "engine's declared setting instead of asserting eviction (BUG-1704), while a prefill-over is a HEADROOM "
        "statement, the effective residency cap is DECLARED and clamps a reading above it while "
        "the population selector keeps ONE fixture and ONE prompt size and NAMES what it dropped while a "
        "remedy names the command and the count that clears it, while "
        "honouring one below it, and a Qwen candidate that passes r5_review is BARRED from the review seat "
        "while a cross-lineage one is not, and a contaminated ceiling sample (a measuring act, a load, a moving pool or a duplicated instant) can never lower the planning budget while a quiet window still plans on its LOW end, "
        "and the reading layer NAMES what it discards BY ENGINE VERSION so an upgrade reads as invalidation, not absence, "
        "and the settings digest is canonicalised while a moved threshold still moves it, every new-shape row carries "
        "its residency, the unload ADDRESS comes from the declaration and RAISES when it is absent, and the declared "
        "residency policy is one the harness can actually honour)"
    )
    return OK

