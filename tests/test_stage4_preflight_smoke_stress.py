#!/usr/bin/env python3
"""Stage 4 — preflight + smoke + stress test (deterministic + edge cases).

Exhausts S4's deterministic surface (no LLM variance) plus a live smoke run on
a DIVERSE batch. Covers:

  PREFLIGHT (deterministic, no LLM):
    - config-key resolution (depth_frugal OFF, model routing, C12 thresholds)
    - --only-fb-ids allow-list fail-closed (missing/empty/no-fb_id/0-match)
    - content-type routing (PT/PI/GE/TI → separate files)
    - taxonomy mapping (exact/synonym/emerging + cross-kind collision)
    - name normalization + collision disambiguation
    - classification validation (discipline/domain/depth/evidence)
    - metadata derivation (difficulty/temporal/jargon)

  SMOKE (real OMLX, small diverse batch):
    - run S4 on ~10 FBs spanning convergent + single-source + PT + TI + GE
      + name-collision + emerging-discipline, into a FRESH run_id
    - verify checkpoint + non-principle routing files are written

  STRESS (edge cases):
    - missing fb_id → quarantine (D2350)
    - empty/short application → quarantine (D2371)
    - name-collision auto-disambiguation
    - depth fail-closed (D2351) via SparseClassificationError path

Run:
    python3 -m pytest tests/test_stage4_preflight_smoke_stress.py -v
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _stage_run_dir(stage: str, run_id: str) -> Path:
    """The stage/{run_id} dir of a smoke run, resolved from the ONE path home.

    WHY (BUG-546): a hand-built ROOT/"knowledge pipeline"/... path cannot be
    redirected by MAXWELL_PIPELINE_ROOT, so a smoke test that WIPES its own run dir
    wipes inside the LIVE production tree - which is how the S4 smoke dirs (and the
    Dropbox conflicted siblings next to them) were deleted on 2026-09-26.
    """
    from pipeline import pipeline_paths as pp

    bases = {"stage2_extract": pp.S2_DIR, "stage4_merge": pp.S4_DIR}
    if stage not in bases:
        raise AssertionError(f"{stage} has no declared stage dir (BUG-546)")
    return Path(bases[stage]) / run_id


def _rmtree_declared_test_run(path: Path) -> None:
    """Delete a test-owned run dir ONLY when its run id is DECLARED test scratch.

    Fails closed (BUG-546): an undeclared run id is REFUSED, so this helper cannot
    delete a production run dir even if a caller passes one by mistake.
    """
    import fnmatch
    import shutil

    import yaml

    cfg_file = ROOT / "config" / "test_isolation.yaml"
    globs = list(yaml.safe_load(cfg_file.read_text(encoding="utf-8"))["allowed_run_id_globs"])
    if not any(fnmatch.fnmatch(path.name, g) for g in globs):
        raise AssertionError(f"REFUSED: {path} is not a declared test run id {globs} (BUG-546)")
    shutil.rmtree(path)

import pytest

from pipeline.pipeline_paths import (
    FB_NAME_MAX_WORDS,
    S4_DEPTH_FRUGAL_ENABLED,
    S4_DEPTH_MODEL,
    VERIFY_MODEL,
    GEN_MODEL,
)
from pipeline.stage4_merge import (
    _derive_difficulty_level,
    _load_fb_id_allowlist,
    _resolve_content_type,
    _serialize_jargon,
    _temporal_signal_hit,
    check_name_unique,
    load_stage2_fbs_via_clusters,
    map_to_canonical_with_fallback,
    normalize_fb_name,
    validate_classification,
)
from pipeline.schemas import (
    CANONICAL_DISCIPLINES,
    CANONICAL_DOMAINS,
    get_synonym_index,
)

SYN = get_synonym_index()


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — config-key resolution (script ⇄ config alignment, C12)
# ═══════════════════════════════════════════════════════════════════════════
def test_depth_frugal_is_off() -> None:
    """D2354 must stay OFF — gpt-oss is superior for depth (gemma only when ON)."""
    assert S4_DEPTH_FRUGAL_ENABLED is False
    # BUG-403/405 Gate D + D2454: the config key is DELIBERATELY null and pipeline_paths.py carries NO code
    # default (the literal this test used to assert names a model refuted by measurement). The honest
    # assertion is the state we are in: UNSET while OFF. BUG-470 - this assertion was stale at HEAD and no
    # rail ran the suite, so a red test looked green for a whole pass.
    assert S4_DEPTH_MODEL == ""  # UNSET: depth_model: null in config/pipeline_config.yaml


def test_model_routing_r5_compliant() -> None:
    """Generator ≠ Verifier (R5). S4 classifier is a different family from S2 gen."""
    assert VERIFY_MODEL == "gpt-oss-20b-MXFP4-Q8"
    assert GEN_MODEL == "Qwen3-Coder-30B-A3B-Instruct-MLX-4bit"
    assert VERIFY_MODEL != GEN_MODEL


def test_fb_name_max_words_from_config() -> None:
    """C12: FB_NAME_MAX_WORDS must come from config (was hardcoded 5, BUG-149)."""
    assert isinstance(FB_NAME_MAX_WORDS, int) and FB_NAME_MAX_WORDS > 0


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — --only-fb-ids allow-list (fail-closed, C16/D2332)
# ═══════════════════════════════════════════════════════════════════════════
def test_allowlist_missing_path_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as ei:
        _load_fb_id_allowlist(str(tmp_path / "nope.jsonl"))
    assert ei.value.code == 1


def test_allowlist_empty_file_fails_closed(tmp_path: Path) -> None:
    p = tmp_path / "empty.jsonl"
    p.write_text("")
    with pytest.raises(SystemExit) as ei:
        _load_fb_id_allowlist(str(p))
    assert ei.value.code == 1


def test_allowlist_no_fb_id_field_fails_closed(tmp_path: Path) -> None:
    p = tmp_path / "nofbid.jsonl"
    p.write_text('{"name": "x"}\n{"name": "y"}\n')
    with pytest.raises(SystemExit) as ei:
        _load_fb_id_allowlist(str(p))
    assert ei.value.code == 1


def test_allowlist_valid_returns_set(tmp_path: Path) -> None:
    p = tmp_path / "ok.jsonl"
    p.write_text('{"fb_id": "a"}\n{"fb_id": "b"}\n{"fb_id": "a"}\n')
    ids = _load_fb_id_allowlist(str(p))
    assert ids == {"a", "b"}


def test_allowlist_none_arg_returns_none() -> None:
    assert _load_fb_id_allowlist(None) is None


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — load_stage2_fbs_via_clusters filter (0-match refuse)
# ═══════════════════════════════════════════════════════════════════════════
def test_stage2_filter_matches_only_allowlisted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pipeline.stage4_merge as s4

    ckpt = tmp_path / "ckpt.jsonl"
    ckpt.write_text(
        json.dumps({"fb_id": "keep1", "name": "K", "is_convergent": True}) + "\n"
        + json.dumps({"fb_id": "drop1", "name": "D", "is_convergent": False}) + "\n"
    )
    import pipeline.pipeline_paths as pp
    monkeypatch.setattr(s4, "STAGE2_CHECKPOINT", ckpt)
    monkeypatch.setattr(pp, "STAGE2_SINGLETON_OUTPUT", tmp_path / "singletons.jsonl")
    clusters, idx = load_stage2_fbs_via_clusters(only_fb_ids={"keep1"})
    assert len(clusters) == 1
    assert clusters[0]["principle_ids"] == ["keep1"]
    assert "keep1" in idx and "drop1" not in idx


def test_stage2_filter_zero_match_fails_closed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pipeline.stage4_merge as s4

    ckpt = tmp_path / "ckpt.jsonl"
    ckpt.write_text(json.dumps({"fb_id": "keep1", "name": "K"}) + "\n")
    import pipeline.pipeline_paths as pp
    monkeypatch.setattr(s4, "STAGE2_CHECKPOINT", ckpt)
    monkeypatch.setattr(pp, "STAGE2_SINGLETON_OUTPUT", tmp_path / "singletons.jsonl")
    with pytest.raises(SystemExit) as ei:
        load_stage2_fbs_via_clusters(only_fb_ids={"does_not_exist"})
    assert ei.value.code == 1


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — content-type routing (D2323 axis-1 + D2616 route-deprecation)
# ═══════════════════════════════════════════════════════════════════════════
def test_resolve_content_type_explicit_wins() -> None:
    # D-2748: TI MUST carry syntax/params; the fixture declares syntax so the
    # structural quarantine (TI with neither → quarantine) does not apply.
    assert _resolve_content_type({"content_type": "tool_instruction", "route": "FB", "syntax": "cmd [--flag] <arg>"}) == "tool_instruction"


def test_resolve_content_type_route_deprecated() -> None:
    """D2616 Phase 0 (BUG-148): `route` is LEGACY transport, NOT an ontology
    carrier. A missing content_type resolves to QUARANTINE (hold), never a
    route-derived role — closes the silent drift where the uniform-FB route
    forced records to `principle`."""
    assert _resolve_content_type({"route": "PT"}) == "quarantine"
    assert _resolve_content_type({"route": "PI"}) == "quarantine"
    assert _resolve_content_type({"route": "GE"}) == "quarantine"
    assert _resolve_content_type({"route": "TI"}) == "quarantine"
    assert _resolve_content_type({"route": "FB"}) == "quarantine"


def test_resolve_content_type_default_quarantine() -> None:
    assert _resolve_content_type({}) == "quarantine"
    assert _resolve_content_type({"route": "UNKNOWN"}) == "quarantine"


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — taxonomy mapping (exact/synonym/emerging + cross-kind)
# ═══════════════════════════════════════════════════════════════════════════
def test_taxonomy_exact_and_synonym() -> None:
    assert map_to_canonical_with_fallback("graphic design", "domain", SYN, CANONICAL_DOMAINS) == "graphic design"
    assert map_to_canonical_with_fallback("Graphic Design", "domain", SYN, CANONICAL_DOMAINS) == "graphic design"
    assert map_to_canonical_with_fallback("", "domain", SYN, CANONICAL_DOMAINS) == "emerging"
    assert map_to_canonical_with_fallback("quantum astrology", "discipline", SYN, CANONICAL_DISCIPLINES) == "emerging"


def test_taxonomy_cross_kind_collision_resolves_correctly() -> None:
    """`user experience design` is a DOMAIN alias (→ user experience); its
    DISCIPLINE alias (→ human-computer interaction) was dropped by D-2865 C
    (cross-axis MECE violation, BUG-630), so the discipline axis now abstains
    → 'emerging'. Kind-constrained index must route each correctly (D2133)."""
    assert map_to_canonical_with_fallback("user experience design", "domain", SYN, CANONICAL_DOMAINS) == "user experience"
    assert map_to_canonical_with_fallback("user experience design", "discipline", SYN, CANONICAL_DISCIPLINES) == "emerging"
    assert map_to_canonical_with_fallback("ux design", "domain", SYN, CANONICAL_DOMAINS) == "user experience"
    assert map_to_canonical_with_fallback("ux design", "discipline", SYN, CANONICAL_DISCIPLINES) == "emerging"


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — name normalization + collision
# ═══════════════════════════════════════════════════════════════════════════
def test_normalize_fb_name_title_case() -> None:
    assert normalize_fb_name("the Law of Attraction", max_words=FB_NAME_MAX_WORDS) == "The Law of Attraction"
    assert normalize_fb_name("KERNING PAIR ADJUSTMENT.", max_words=FB_NAME_MAX_WORDS) == "Kerning Pair Adjustment"


def test_normalize_fb_name_truncation() -> None:
    out = normalize_fb_name("one two three four five six seven eight nine ten", max_words=4)
    assert len(out.split()) == 4
    # BUG-196/D2517: truncation must slice the title-cased list (not the raw
    # lowercase `words`) and append an ellipsis sentinel — a silent mid-word cut
    # that also reverted casing was the bug.
    assert out == "One Two Three Four\u2026"


def test_check_name_unique_and_disambiguation() -> None:
    #: BUG-1648 (CORRECTED 2026-11-23): the comparison is on the CONCEPT FOLD, and the CALLER therefore holds
    #: folded keys (stage4_merge seeds and updates `existing_names` with `_fold_name(...)` at :1817/:2470). This
    #: test was still handing the gate RAW display strings, so it asserted the pre-BUG-1648 contract and read as a
    #: regression the day the fold landed. The declared unit is now spelled here, and the cross-variant case is
    #: the one the fold exists for - a duplicate that differs only in case/punctuation/spacing.
    from pipeline.dedup_identity import normalize_name

    existing = {normalize_name("The Law of Attraction")}
    assert check_name_unique("New Name", existing) is True
    assert check_name_unique("The Law of Attraction", existing) is False
    #: the fold, not the spelling, decides: these are ONE concept and must collide with one another
    assert check_name_unique("the law of attraction", existing) is False
    assert check_name_unique("The Law-of Attraction", existing) is False


# ═══════════════════════════════════════════════════════════════════════════
# PREFLIGHT — classification validation + metadata derivation
# ═══════════════════════════════════════════════════════════════════════════
def test_validate_classification_clean() -> None:
    # D2512: discipline was "design strategy" — demoted to a DOMAIN (Drift C);
    # use a still-canonical discipline ("design thinking").
    ok, errors = validate_classification({
        "discipline": "design thinking",
        "domains": ["graphic design"],
        "depth": "domain",
        "evidence": "cited",
    })
    assert ok is True and errors == []


def test_validate_classification_invalid() -> None:
    ok, errors = validate_classification({
        "discipline": "quantum astrology",
        "domains": ["not-a-real-domain"],
        "depth": "cosmic",
        "evidence": "maybe",
    })
    assert ok is False and len(errors) >= 4


def test_validate_classification_discipline_list_backcompat() -> None:
    # D2512: "design strategy" demoted to DOMAIN (Drift C); use a still-canonical discipline.
    res = {"discipline": ["design thinking"], "domains": ["graphic design"], "depth": "domain", "evidence": "cited"}
    validate_classification(res)
    assert res["discipline"] == "design thinking"  # list → first element


def test_derive_difficulty_all_depths() -> None:
    assert _derive_difficulty_level("specialized", 1) == "expert"
    assert _derive_difficulty_level("universal", 1) == "beginner"
    assert _derive_difficulty_level("cross-domain", 2) == "intermediate"
    assert _derive_difficulty_level("domain", 1) == "expert"       # single → expert
    assert _derive_difficulty_level("domain", 3) == "intermediate"  # multi → intermediate
    assert _derive_difficulty_level("weird", 1) == "intermediate"   # conservative


def test_temporal_signal_boundary() -> None:
    assert _temporal_signal_hit("this holds now", ["now"]) is True
    assert _temporal_signal_hit("the knowledge is fundamental", ["now"]) is False
    assert _temporal_signal_hit("in 2024", ["202"]) is True


def test_serialize_jargon_omits_empty() -> None:
    assert _serialize_jargon(None) is None
    assert _serialize_jargon("") is None
    assert _serialize_jargon("{}") is None
    assert _serialize_jargon({}) is None
    assert _serialize_jargon({"loss aversion": "preferring to avoid losses"}) == "loss aversion: preferring to avoid losses"


# ═══════════════════════════════════════════════════════════════════════════
# STRESS — fail-closed gates via live (MAXWELL_SKIP_LLM=1) subprocess run
# ═══════════════════════════════════════════════════════════════════════════
def _run_s4_subprocess(args: list[str], env_extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env.update(env_extra)
    return subprocess.run(
        [sys.executable, "pipeline/stage4_merge.py", *args],
        capture_output=True, text=True, env=env, cwd=str(ROOT),
    )


def test_allowlist_missing_file_subprocess_fails_closed() -> None:
    r = _run_s4_subprocess(
        ["--only-fb-ids", "knowledge pipeline/stage2_extract/t11/DOES_NOT_EXIST.jsonl"],
        {"MAXWELL_RUN_ID": "smoke_preflight"},
    )
    assert r.returncode == 1
    assert "not found" in (r.stdout + r.stderr)


def test_allowlist_no_fb_id_subprocess_fails_closed(tmp_path: Path) -> None:
    bad = tmp_path / "nofbid.jsonl"
    bad.write_text('{"name": "x"}\n')
    r = _run_s4_subprocess(
        ["--only-fb-ids", str(bad)],
        {"MAXWELL_RUN_ID": "smoke_preflight"},
    )
    assert r.returncode == 1
    assert "no fb_id" in (r.stdout + r.stderr)


def _stage_smoke_s2(run_id: str, picks: list[dict[str, Any]], inject_application: bool) -> None:
    """Stage a small diverse S2 checkpoint under a fresh run_id so S4 can find it.

    MAXWELL_RUN_ID controls BOTH the S2 read path and the S4 write path, so a
    clean smoke run needs its own stage2_extract/{run_id}/checkpoint.jsonl.
    """
    s2_dir = _stage_run_dir("stage2_extract", run_id)
    s2_dir.mkdir(parents=True, exist_ok=True)
    # Wipe any prior S4 checkpoint for this run_id (test isolation: a leftover
    # checkpoint would trigger resume and skip everything, silently passing).
    # BUG-546: the path is resolved through pipeline_paths and the delete is REFUSED
    # unless the run id is declared test scratch in config/test_isolation.yaml.
    s4_dir = _stage_run_dir("stage4_merge", run_id)
    if s4_dir.exists():
        _rmtree_declared_test_run(s4_dir)
    rows = []
    for p in picks:
        rec = dict(p)
        if inject_application:
            rec["application"] = "When testing the pipeline, apply this principle because it verifies plumbing."
            # D2488: failure_mode is now REQUIRED for principles too — inject a stub so
            # the LLM-off plumbing smoke still passes the fail-closed gate.
            rec["failure_mode"] = "When the pipeline has no plumbing, this principle fails because nothing verifies the write path."
        rows.append(rec)
    with open(s2_dir / "checkpoint.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


#: Torn lines DECLARED per artifact, and why each is not hidden (BUG-1436).
#: A checkpoint line that cannot be parsed is DATA LOSS in a stage output: it must be
#: visible here, must be zero for the size of any new artifact, and may only SHRINK.
#: The number is declared rather than read from a config so that a reader cannot
#: quietly widen its own tolerance; test_the_torn_line_ceiling_equals_the_measurement
#: re-measures the file and fails if the declaration drifts from reality in EITHER
#: direction - a declaration that trails reality would hide the next lost record.
TORN_LINES_DECLARED = {
    "stage2_extract/t11/checkpoint.jsonl": 1,
}


def _read_checkpoint_visible(path: Path) -> list[dict[str, Any]]:
    """Parse a JSONL checkpoint, COUNTING torn lines instead of crashing or skipping blind.

    WHY NOT A BARE json.loads (BUG-1436): a torn line - a writer that interleaved with
    another, or a partially synced file - makes the whole artifact unreadable to a strict
    reader, so the artifact's damage became THIS TEST's failure and the damage itself went
    unnamed. WHY NOT A SILENT SKIP: a skipped line is a lost row that no rail counts.

    The contract: parse what parses, name the number that did not, and let the caller
    compare that number to a declaration that can only shrink.
    """
    rows: list[dict[str, Any]] = []
    torn = 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                torn += 1
    declared = TORN_LINES_DECLARED.get(f"stage2_extract/{path.parent.name}/checkpoint.jsonl")
    if declared is not None and torn > declared:
        raise AssertionError(
            f"{path} now holds {torn} unparseable line(s) against a DECLARED {declared}: the artifact "
            f"lost more records than are on the record (BUG-1436). This is data loss in a stage output - "
            f"investigate before widening TORN_LINES_DECLARED.")
    return rows


def test_the_torn_line_ceiling_equals_the_measurement() -> None:
    """The declared torn-line count IS the measurement - in both directions (BUG-1436)."""
    import pytest as _pytest

    for rel, declared in TORN_LINES_DECLARED.items():
        path = ROOT / "knowledge pipeline" / rel
        if not path.exists():
            _pytest.skip(f"{rel} is not present in this checkout")
        torn = 0
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if not line.strip():
                    continue
                try:
                    json.loads(line)
                except json.JSONDecodeError:
                    torn += 1
        assert torn == declared, (
            f"{rel}: measured {torn} torn line(s) against a declared {declared}. A declaration that TRAILS "
            f"reality hides lost records; one that LEADS it cries wolf. Both are failures (BUG-1436).")


def _pick_diverse_s2() -> dict[str, dict[str, Any]]:
    """Return one representative per content_type from the real S2 checkpoint."""
    s2 = _stage_run_dir("stage2_extract", "t11") / "checkpoint.jsonl"
    rows = _read_checkpoint_visible(s2)
    picks: dict[str, dict[str, Any]] = {}
    for r in rows:
        ct = r.get("content_type")
        if ct == "principle" and "principle" not in picks:
            picks["principle"] = r
        elif ct == "process_template" and "process_template" not in picks:
            picks["process_template"] = r
        elif ct == "tool_instruction" and "tool_instruction" not in picks:
            picks["tool_instruction"] = r
        elif ct == "growth_edge" and "growth_edge" not in picks:
            picks["growth_edge"] = r
        if len(picks) >= 4:
            break
    return picks


def test_smoke_d2371_quarantine_without_application(tmp_path: Path) -> None:
    """LLM-off + no application → D2371 quarantine → fail-closed exit (not silent)."""
    picks = _pick_diverse_s2()
    run_id = "smoke_preflight_q"
    _stage_smoke_s2(run_id, list(picks.values()), inject_application=False)
    allow = tmp_path / "allow.jsonl"
    with open(allow, "w", encoding="utf-8") as f:
        for r in picks.values():
            f.write(json.dumps({"fb_id": r["fb_id"]}) + "\n")

    r = _run_s4_subprocess(
        ["--only-fb-ids", str(allow)],
        {"MAXWELL_RUN_ID": run_id, "MAXWELL_SKIP_LLM": "1"},
    )
    # Application is absent → every principle is quarantined → non-zero exit.
    # BUG-330: probe the INTENT (a quarantine was reported), not one casing. D2196 prints
    # "...documents quarantined..." (lowercase), so the uppercase-only probe was a false failure.
    assert r.returncode in (1, 2)
    assert "quarantined" in (r.stdout + r.stderr).lower()


def test_smoke_diverse_batch_writes_checkpoint_and_routes(tmp_path: Path) -> None:
    """LLM-off + application injected → full plumbing writes checkpoint + routes.

    Exercises: --only-fb-ids filtering, content-type routing (PT/TI/GE → separate
    files), name normalization, metadata derivation, and the atomic S4 checkpoint
    write — all deterministically (no OMLX variance).
    """
    picks = _pick_diverse_s2()
    run_id = "smoke_preflight_plumbing"
    _stage_smoke_s2(run_id, list(picks.values()), inject_application=True)
    allow = tmp_path / "allow.jsonl"
    with open(allow, "w", encoding="utf-8") as f:
        for r in picks.values():
            f.write(json.dumps({"fb_id": r["fb_id"]}) + "\n")

    r = _run_s4_subprocess(
        ["--only-fb-ids", str(allow)],
        {"MAXWELL_RUN_ID": run_id, "MAXWELL_SKIP_LLM": "1"},
    )
    # LLM off: classification will be skipped→ no classify call; but CRIBS skipped
    # too. The FB still flows if application present + name/definition valid.
    out = r.stdout + r.stderr
    # S4 checkpoint dir must exist under the smoke run_id.
    s4_dir = _stage_run_dir("stage4_merge", run_id)
    ckpt = s4_dir / "checkpoint.jsonl"
    assert ckpt.exists(), f"S4 checkpoint missing. stdout:\n{out}"
    written = [json.loads(l) for l in open(ckpt, encoding="utf-8") if l.strip()]
    # Non-principle types are routed to separate files; principle → checkpoint.
    assert len(written) >= 1
    # PT/TI/GE sidecars must exist when those types were in the batch.
    pt = s4_dir / "process_templates.jsonl"
    ti = s4_dir / "tool_instructions.jsonl"
    ge = s4_dir / "growth_edges.jsonl"
    assert pt.exists() and ti.exists() and ge.exists()


# ═══════════════════════════════════════════════════════════════════════════
# D2490 — LIVE CRIBS contract smoke (closes the LLM-off stub blind spot)
# ═══════════════════════════════════════════════════════════════════════════
def _omlx_up() -> bool:
    """Quick TCP reachability probe so the live smoke skips cleanly when OMLX is down."""
    import socket

    from pipeline.pipeline_paths import OMLX_HOST, OMLX_PORT
    try:
        with socket.create_connection((OMLX_HOST, OMLX_PORT), timeout=2):
            return True
    except Exception:
        return False


def _assert_cribs_contract(fb: dict) -> None:
    """D2490: assert a real CRIBS-enriched principle matches the agreed contract.

    Fail-closed version of the D2293 warn-only `_validate_cribs_quality`. The
    plumbing smoke stubs `application`/`failure_mode` (LLM off), so it never
    exercises the real enrichment path — this assertion catches a regression that
    makes the LLM emit empty/short/non-CRIBS enrichment.
    """
    app = str(fb.get("application", "")).strip()
    fm = str(fb.get("failure_mode", "")).strip()
    elab = str(fb.get("elaboration", "")).strip()
    kw = str(fb.get("keywords", "")).strip()
    assert len(app) >= 10, f"application too short/empty: {app!r}"
    assert len(fm) >= 10, f"failure_mode too short/empty: {fm!r}"
    assert len(elab) >= 20, f"elaboration too short/empty: {elab!r}"
    assert kw, f"keywords empty for {fb.get('name')!r}"
    # CRIBS format: application = "when X → do Y"; failure_mode names a failure condition.
    assert ("→" in app) or ("when " in app.lower()), f"application missing 'when/→' pattern: {app[:80]!r}"
    assert "fails when" in fm.lower() or "principle fails" in fm.lower(), \
        f"failure_mode missing 'fails when' pattern: {fm[:80]!r}"


def test_smoke_live_cribs_contract(tmp_path: Path) -> None:
    """D2490: live (LLM-on) smoke — real CRIBS output must match the contract.

    Skips when OMLX is unreachable so the fast deterministic suite still runs
    offline.
    """
    if not _omlx_up():
        pytest.skip("OMLX not reachable — skipping live CRIBS contract smoke")

    picks = _pick_diverse_s2()
    principle = picks.get("principle")
    if principle is None:
        pytest.skip("no principle record in the staged S2 checkpoint")

    run_id = "smoke_live_cribs"
    _stage_smoke_s2(run_id, [principle], inject_application=False)
    allow = tmp_path / "allow.jsonl"
    with open(allow, "w", encoding="utf-8") as f:
        f.write(json.dumps({"fb_id": principle["fb_id"]}) + "\n")

    r = _run_s4_subprocess(["--only-fb-ids", str(allow)], {"MAXWELL_RUN_ID": run_id})
    out = r.stdout + r.stderr
    assert r.returncode == 0, f"S4 live smoke failed:\n{out}"

    ckpt = _stage_run_dir("stage4_merge", run_id) / "checkpoint.jsonl"
    assert ckpt.exists(), f"no checkpoint written:\n{out}"
    written = [json.loads(l) for l in open(ckpt, encoding="utf-8") if l.strip()]
    assert written, "no FBs written in live smoke"
    for fb in written:
        _assert_cribs_contract(fb)
