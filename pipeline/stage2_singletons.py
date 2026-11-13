#!/usr/bin/env python3
"""stage2_singletons.py - The singleton pass - one passage at a time, with the batch path that feeds it.

SPLIT OUT OF pipeline/stage2_extract.py (BUG-1344 / T-221, 2026-11-07). Not a rewrite: every function
here is BYTE-IDENTICAL to the code that stood in the driver, moved because a 168,512-byte module
cannot carry a whole-file review against the declared 100,000-byte cap (`config/r5_review_gate.yaml#
tiers.deep.max_source_chars`), so NOTHING in it could be committed at all - the remedy T-221 names is
SPLIT, never a cap raise. The partition is declared once, in temp/bug1344_deps.py#partition, and the
module graph it forms was proved ACYCLIC before this move ran; this module may import only from the
layers ABOVE it in temp/split_stage2.py#LAYERS.

The driver (pipeline/stage2_extract.py) re-exports this module's public names, so every external
importer keeps the surface it unpacks and there is ONE definition of each name.
"""
from __future__ import annotations

import ast
import json
import os
import sys
import threading
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # BUG-1349: before the first package import

from pipeline import stage2_schema
from pipeline.content_types import (  # D2323: config-first enum source (C12)
    CONTENT_TYPES,  # P2-1: type-specific body fields (BUG-152 follow-up)
)
from pipeline.io_guard import (
    safe_write,  # BUG-1453: load_jsonl no longer read here (stage2_resume does)
)
from pipeline.pipeline_paths import (
    GEN_MODEL,
    S2_GOLDEN_SINGLE_SOURCE_INJECT,  # BUG-152: balanced single-source golden
    S2_GOLDEN_SINGLE_SOURCE_MAX,
    S2_GOLDEN_SINGLE_SOURCE_NEGATIVE,
    S2_GOLDEN_SINGLE_SOURCE_PATH,
    S2_MAX_WORKERS,
    S2_SINGLETON_BATCH_MAX_TOKENS_PER_ITEM,  # D2xxx: per-item output budget in a batch call
    S2_SINGLETON_BATCH_SIZE,  # D2xxx: batched singleton extraction
)
from pipeline.stage2_dedup import (
    init_minhash_lsh,
)
from pipeline.stage2_engine import (
    call_llm,
    load_segments,
)
from pipeline.stage2_prompts import (
    SINGLETON_BATCH_SYSTEM,
    SINGLETON_SYSTEM,
    _accumulate_facts,
    _prepare_passages,
    format_golden_fewshot_single_source,
    load_golden_single_source,
    passage_budgets,
    passage_summary,
)
from pipeline.stage2_resume import (  # BUG-1453: the resume ledger the convergent leg uses too
    read_checkpoint,
    read_sidecar,
    reconcile,
)
from pipeline.stage2_schema import (
    _blank_elaboration_for_non_principle,
    _capture_type_specific_fields,
    _code_hint,
    _code_role_guard,
    _enrich_provenance,
    _narrative_role_guard,
    _normalize_role_fields,
    _sanitize_books,
    _warn_extraction_type_dominance,
    contamination_cue,
    null_shape,
)
from pipeline.stamp import (
    check_stage_code_fingerprint,
    get_pipeline_commit,
    make_hash_id,
    stamp_record,
    write_stage_code_fingerprint,
)


def _singleton_result_to_fb(result: dict, item: dict, gate_enabled: bool) -> dict | None:
    """Convert one singleton LLM result into an FB record (D2xxx).

    Shared by the per-singleton and batched paths. Returns
    None / {"_null": True} / {"_gate": True} / {"_failed": True} / the FB dict.

    BUG-1343: the singleton path is the surface contamination can actually reach — measured 2026-11-07, the one
    live passage in the corpus carrying instruction-shaped text sits at char 541, past the convergent (400) and
    single-source (300) budgets and INSIDE the singleton one (2000). So the census is applied here too: a NULL
    carries its SHAPE and, when its own passage contains instruction-shaped text, the CUE that named it. Nothing
    is refused and nothing is rewritten — the model's verdict stands; what changes is that the row can now be told
    apart from a genuine finding (and from the bare shape a blind directive produces).
    """
    route: str = result.get("route", "FB").strip().upper()
    if route == "NULL":
        return {"_null": True, "cluster_id": item.get("cluster_id", ""),
                "_null_shape": null_shape(result),
                "_null_cue": contamination_cue(str(item.get("text") or "")),
                "_null_model_reason": str(result.get("null_reason") or "")[:200]}
    # D2417 (BUG-145): repair extraction_type/content_type conflation.
    result = _normalize_role_fields(result)
    name: str = result.get("name", "").strip()
    definition: str = result.get("definition", "").strip()
    if not name or len(definition) < 30:
        # BUG-1343: told apart at no cost — an incomplete FB is not an empty passage, and the two must not share
        # one representation. Behaviour unchanged: still counted as a NULL, still marked processed.
        return {"_null": True, "_null_shape": "incomplete_fb",
                "_null_model_reason": "the reply carried no name or a definition under 30 chars — an incomplete FB"}
    is_summary: bool = result.get("is_summary", False)
    extraction_type: str = result.get("extraction_type", "").strip()  # D2376
    content_type: str = result.get("content_type", "principle").strip()
    non_principle_roles: frozenset[str] = CONTENT_TYPES - {"principle"}
    if is_summary and gate_enabled and content_type not in non_principle_roles:
        return {"_gate": True}
    # BUG-181#3 (2026-08-27): fail-closed content-aware validation for the
    # singleton path (validate_fb_output is convergent-path only). Runs AFTER the
    # NULL/gate checks so precedence is preserved; a principle without elaboration
    # is incomplete by spec (D2448) — mark FAILED so it is never silently
    # committed to S4/S5/S6.
    if content_type == "principle" and not str(result.get("elaboration", "")).strip():
        return {"_failed": True,
                "_schema_errors": ["principle requires non-empty elaboration (D2448)"]}
    # D2457: deterministic code-role guard — if the passage is code but the model
    # emitted an empty process_template, correct the role to tool_instruction.
    _cg_ct, _cg_body, _cg_flag = _code_role_guard(content_type, result, item["text"])
    if _cg_flag:
        content_type = _cg_ct
        result = {**result, **_cg_body}
        if not extraction_type:
            extraction_type = "normative_heuristic"
    # D2471: narrative-role guard — empty PT that is NOT code → principle.
    _ng_ct, _ng_body, _ng_flag = _narrative_role_guard(content_type, result, item["text"])
    if _ng_flag:
        content_type = _ng_ct
        result = {**result, **_ng_body}
        if not extraction_type:
            extraction_type = "descriptive_model"
    # D2449: align the singleton record with the single-source/convergent record.
    # Historically this builder forked and dropped `elaboration`, bibliographic
    # provenance (source_authors/citation/primary_source) and the R14 stamps —
    # the source of the singleton/single-source schema drift. It now emits the
    # same field set as `_build_fb_from_result`.
    evidence: list[str] = [item["text"][:500]]
    src_books: list[str] = item["singleton"].get("source_books", [item["source_book"]])
    fb: dict = {
        "fb_id": make_hash_id(name, definition),
        "name": name,
        "definition": definition,
        "mechanism": result.get("mechanism", "").strip(),
        "boundary": result.get("boundary", result.get("application", "")).strip(),
        "consequence": result.get("consequence", result.get("failure_mode", "")).strip(),
        # D2452: elaboration is PRINCIPLE-ONLY — blank for non-principle roles.
        "elaboration": _blank_elaboration_for_non_principle(
            result.get("elaboration", ""), content_type
        ),
        "is_summary": is_summary,
        "extraction_type": extraction_type,
        "content_type": content_type,
        "evidence_passages": evidence,
        "evidence_passages_shown": evidence,  # D2449: parity with single-source path
        "route": route,
        "source_cluster": item["singleton"].get("cluster_id", f"singleton_{item['segment_id'][:8]}"),
        "source_books": _sanitize_books(src_books),  # D2449: strip piracy markers
        "source_ids": item["singleton"].get("source_ids", []),
        "source_segments": [item["segment_id"]],
        "cluster_cohesion": 1.0,
        "cluster_size": 1,
        "source_diversity": 1,
        "is_convergent": False,
        "is_singleton_fb": True,
        **_capture_type_specific_fields(result, content_type),  # P2-1
    }
    if _cg_flag:  # D2457: record the deterministic correction for audit traceability
        fb["code_role_corrected"] = True
    # D2449: shared bibliographic provenance + R14 stamps (parity with the
    # single-source/convergent builder — no more null source_authors / missing stamps).
    fb.update(_enrich_provenance(src_books, evidence))
    fb = stamp_record(fb, gen_model=GEN_MODEL)
    return fb

def _map_batch_results(raw: object, n: int) -> list[dict | None]:
    """Map a batched LLM response (JSON array) to per-passage results (D2xxx).

    Prefers embedded "index" (1..N) alignment; falls back to positional order;
    a position with no object -> None (the caller then falls back to a
    per-singleton call so no singleton is dropped).
    """
    results: list[dict | None] = [None] * n
    if isinstance(raw, list):
        indexed: dict[int, dict] = {}
        positional: list[dict] = []
        for obj in raw:
            if not isinstance(obj, dict):
                continue
            idx = obj.get("index")
            if isinstance(idx, int) and 1 <= idx <= n:
                indexed[idx] = obj
            elif len(positional) < n:
                positional.append(obj)
        for i in range(n):
            results[i] = indexed.get(i + 1) if (i + 1) in indexed else (
                positional[i] if i < len(positional) else None
            )
    elif isinstance(raw, dict):
        results[0] = raw
    return results

def process_singletons(
    provider: str = "omlx",
    gate_enabled: bool = True,
    gate_strict: bool = True,
) -> tuple[list[dict], int, int]:
    """Extract principles from singleton segments (D2149).

    Singletons are segments that found zero reciprocal neighbors in the embedding
    space. They may contain unique principles not present in any other book.

    Returns:
        (fbs, total_extracted, total_null) — fbs list, extraction counts.
    """
    from pipeline.pipeline_paths import (
        S2_SINGLETON_PREFILTER_ENABLED,
        STAGE1_5_SINGLETONS,
        STAGE1_5_SINGLETONS_PREFILTERED,
    )

    if not STAGE1_5_SINGLETONS.exists():
        print(f"❌ No singletons file at {STAGE1_5_SINGLETONS}")
        return [], 0, 0

    # Load singletons
    singletons: list[dict] = []
    with open(STAGE1_5_SINGLETONS, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                singletons.append(json.loads(line))
    print(f"📂 Loaded {len(singletons)} singletons from S1.5")

    if not singletons:
        return [], 0, 0

    # Load segments for text lookup
    segments = load_segments()

    # BUG-152 fix (2026-08-21): load the balanced single-source golden for the
    # singleton path. `ss_few_shot_text` was previously referenced here but only
    # defined in run_stage2 — a latent NameError that would crash the first
    # singleton extraction. Load it independently (process_singletons is standalone).
    ss_golden_path: str | None = S2_GOLDEN_SINGLE_SOURCE_PATH
    if ss_golden_path and not os.path.isabs(str(ss_golden_path)):
        ss_golden_path = str(Path(__file__).resolve().parent.parent / ss_golden_path)
    _ss_pos, _ss_neg, _ = load_golden_single_source(
        ss_golden_path, S2_GOLDEN_SINGLE_SOURCE_NEGATIVE, S2_GOLDEN_SINGLE_SOURCE_MAX
    )
    ss_few_shot_text: str = ""
    if S2_GOLDEN_SINGLE_SOURCE_INJECT and _ss_pos:
        ss_few_shot_text = format_golden_fewshot_single_source(_ss_pos, _ss_neg)
        print(f"   🎯 Singleton golden few-shot: {len(_ss_pos)} pos + {len(_ss_neg)} neg "
              f"({len(ss_few_shot_text)} chars)")

    # D2211: Health check — use stress_test (real chat requests, not just /v1/models)
    if provider == "omlx":
        from pipeline.omlx_call import CircuitOpenError, stress_test_omlx
        health = stress_test_omlx(verbose=False)
        if not health["healthy"]:
            print(f"❌ OMLX stress test FAILED: {health['verdict']}")
            for r in health["results"]:
                if r.get("error"):
                    print(f"   [{r['size']} chars]: {r['error']}")
            sys.exit(1)

    # Init dedup
    lsh, minhash_ok = init_minhash_lsh()
    minhash_cache: dict = {}
    dedup_lock: threading.Lock = threading.Lock()  # D2212: thread safety for MinHash (F-H11 fix)
    all_fbs: list[dict] = []
    total_extracted: int = 0
    total_null: int = 0
    null_shapes: Counter = Counter()  # BUG-1343: bare (the blind-directive shape) / reasoned / named / incomplete
    total_null_cued: int = 0          # BUG-1343: NULLs drawn from passages carrying instruction-shaped text
    total_failed: int = 0  # BUG-181#3 (2026-08-27): schema-defective records (fail-closed)
    prep_total: dict[str, int] = {}        # BUG-159/D-3381: the preparation's reading, aggregated under the lock
    prep_lock: threading.Lock = threading.Lock()
    pipeline_commit: str = get_pipeline_commit()

    # Resume support (D2453): the singleton pass previously wrote FBs ONLY at the
    # very end (plus a circuit-breaker bailout) and declared `processed_ids`/`segids`
    # but never read or wrote them — a kill/logout/OOM mid-run lost everything in
    # `all_fbs`. Now it (a) resumes prior FBs + processed cluster_ids, and (b)
    # incremental-checkpoints after every N batches so nothing is lost.
    processed_ids: set[str] = set()
    from pipeline.pipeline_paths import STAGE2_SINGLETON_OUTPUT
    singleton_segids_file = str(STAGE2_SINGLETON_OUTPUT.parent / "singleton.segids")
    Path(singleton_segids_file).parent.mkdir(parents=True, exist_ok=True)
    # BUG-1453: same ledger as the convergent leg (pipeline/stage2_resume.py). The FBs are the RECORD and
    # `singleton.segids` is an OPTIMISATION, so a kill between the two writes can no longer duplicate a
    # singleton and a lost segids can no longer restart the pass with the FBs unread. An UNREADABLE output
    # is refused rather than overwritten — the incremental writer uses force_shrink=True and would end it.
    if STAGE2_SINGLETON_OUTPUT.exists() and STAGE2_SINGLETON_OUTPUT.stat().st_size > 0:
        # BUG-614/BUG-1453: refuse to resume FBs produced by different code (config-declared file list).
        check_stage_code_fingerprint(STAGE2_SINGLETON_OUTPUT, "stage2_singletons")
        prior_rows, _sn_status = read_checkpoint(STAGE2_SINGLETON_OUTPUT)
        if _sn_status not in ("ok", "absent"):
            print(f"\n❌ REFUSING TO START: the singleton output exists but cannot be read ({_sn_status}).",
                  file=sys.stderr)
            print(f"   Path: {STAGE2_SINGLETON_OUTPUT}", file=sys.stderr)
            print("   The incremental writer would overwrite it on the next batch (force_shrink=True). Move it",
                  file=sys.stderr)
            print(f'   aside and re-run:  mv "{STAGE2_SINGLETON_OUTPUT}" "{STAGE2_SINGLETON_OUTPUT}.quarantine"',
                  file=sys.stderr)
            sys.exit(2)
        all_fbs = prior_rows
        total_extracted = len(all_fbs)
        print(f"   📋 Resuming singleton pass: {len(all_fbs)} FBs already extracted")
    _sn_segids, _sn_segids_status = read_sidecar(singleton_segids_file)
    _sn_reading = reconcile(all_fbs, _sn_segids, set(), segids_status=_sn_segids_status)
    processed_ids = _sn_reading.processed_ids
    for _sn_line in _sn_reading.report():
        print(_sn_line)
    if processed_ids:
        print(f"   📋 Resume segids: {len(processed_ids)} singletons already processed "
              f"({len(_sn_reading.recovered)} reconstructed from the FBs)")

    def _write_singleton_checkpoint(fbs: list[dict], pids: set[str]) -> None:
        """D2453: crash-safe incremental checkpoint — FBs + processed segids (C6).

        Uses safe_write (tempfile → fsync → os.replace) for BOTH files. Written
        FBs-first then segids: on a crash between the two, the worst case is a
        small number of re-extracted singletons whose fb_ids are re-derived
        deterministically and caught by downstream dedup — never data loss.
        """
        STAGE2_SINGLETON_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        safe_write(
            STAGE2_SINGLETON_OUTPUT,
            "\n".join(json.dumps(fb, ensure_ascii=False) for fb in fbs) + ("\n" if fbs else ""),
            force_shrink=True,
        )
        safe_write(
            Path(singleton_segids_file),
            json.dumps(sorted(pids), ensure_ascii=False),
            force_shrink=True,
        )

    # D2452: gate the singleton pass on the deterministic pre-LLM prefilter
    # (scripts/prefilter_clusters.py → singletons.prefiltered.jsonl). The prefilter
    # is model-free and cheap; skipping its SKIP verdicts avoids spending LLM time
    # on noise/summary/narrative singletons. Fail LOUD if enabled but the verdict
    # file is absent (C16: no silent fallback that would quietly extract junk).
    prefilter_extract: set[str] | None = None
    if S2_SINGLETON_PREFILTER_ENABLED:
        if not STAGE1_5_SINGLETONS_PREFILTERED.exists():
            raise FileNotFoundError(
                f"singleton_prefilter_enabled=true but no prefiltered verdict file "
                f"at {STAGE1_5_SINGLETONS_PREFILTERED}. Run "
                f"scripts/prefilter_clusters.py --clusters {STAGE1_5_SINGLETONS} "
                f"--chunks <stage1_chunk checkpoint> --config config/filtering.yaml "
                f"--out {STAGE1_5_SINGLETONS_PREFILTERED} first (D2437/D2452)."
            )
        prefilter_extract = set()
        with open(STAGE1_5_SINGLETONS_PREFILTERED, encoding="utf-8") as pf:
            for line in pf:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if row.get("verdict") == "EXTRACT":
                    prefilter_extract.add(row.get("cluster_id"))

    # Filter to viable singletons (skip fragments + prefilter SKIP verdicts)
    viable: list[dict] = []
    for sn in singletons:
        cid = sn.get("cluster_id")
        if prefilter_extract is not None and cid not in prefilter_extract:
            continue
        if cid in processed_ids:
            continue  # D2453: resume — skip already-processed singletons
        sid_raw = sn.get("segment_ids", [])
        if isinstance(sid_raw, str):
            try:
                sid_list = ast.literal_eval(sid_raw)
            except Exception as e:
                # C16 (D2491): malformed segment_ids was silently coerced to [],
                # which silently dropped the singleton's principles with no trace.
                print(f"   ⚠️  singleton {cid!r} has malformed segment_ids "
                      f"{sid_raw[:120]!r}: {type(e).__name__}: {e} — skipping (C16)",
                      file=sys.stderr)
                sid_list = []
        else:
            sid_list = sid_raw
        for sid in sid_list:
            seg = segments.get(sid)
            if seg and len(seg.get("text", "").strip()) >= 50:
                viable.append({"singleton": sn, "cluster_id": cid, "segment_id": sid,
                               "text": seg["text"], "source_book": seg.get("source_book", "?")})
                break  # One FB per singleton

    if prefilter_extract is not None:
        print(f"   Prefilter (D2452): {len(prefilter_extract)} EXTRACT verdicts loaded from "
              f"{STAGE1_5_SINGLETONS_PREFILTERED.name}")
    print(f"   Viable singletons (text >= 50 chars): {len(viable)}/{len(singletons)}")
    print(f"   Provider: {provider} | Model: {GEN_MODEL} | temp=0.0")

    # Process with ThreadPoolExecutor
    import concurrent.futures
    max_workers: int = S2_MAX_WORKERS

    def _process_one(item: dict) -> dict | None:
        _hint = _code_hint(item["text"])
        # BUG-159/D-3381: prepared once — sanitised and cut at the DECLARED budget, the cut COUNTED. `Source:`
        # stays outside the passage: it is a pipeline-derived slug, not evidence.
        _lines, _prep = _prepare_passages([("", item["text"])], budget=passage_budgets()["singleton"])
        _accumulate_facts(prep_total, _prep, prep_lock)
        prompt = f"Text passage:\n{_lines[0]}\n\nSource: {item['source_book'][:80]}"
        if _hint:
            prompt = _hint + "\n\n" + prompt
        try:
            result = call_llm(prompt, SINGLETON_SYSTEM, GEN_MODEL, provider,
                              few_shot=ss_few_shot_text if ss_few_shot_text else None)
        except Exception as e:
            # C16 (D2491): an LLM transport/parse crash was silently conflated
            # with "no result" (both returned None). None is still handled
            # correctly downstream (NOT marked processed → re-enters on resume),
            # but the failure must be visible.
            print(f"   ⚠️  singleton LLM call failed (will re-enter on resume): "
                  f"{type(e).__name__}: {e} (C16)", file=sys.stderr)
            return None
        if result is None:
            return None
        return _singleton_result_to_fb(result, item, gate_enabled)

    def _build_batch_prompt(batch: list[dict]) -> str:
        parts: list[str] = []
        for i, item in enumerate(batch, 1):
            _hint = _code_hint(item["text"])
            # BUG-159/D-3381: one preparation per passage; the facts are summed by the caller that owns the run
            # total, so a batched call reports its drops exactly like a single-passage one.
            _lines, _prep = _prepare_passages([("", item["text"])], budget=passage_budgets()["singleton"])
            _accumulate_facts(prep_total, _prep, prep_lock)
            _p = f"[{i}] Text passage:\n{_lines[0]}\n\nSource: {item['source_book'][:80]}"
            if _hint:
                _p = f"[{i}] ⚠️ CODE DETECTED → tool_instruction (not process_template).\n" + _p
            parts.append(_p)
        return "\n\n".join(parts)

    def _process_batch(batch: list[dict]) -> list[dict]:
        """D2xxx: process a batch of singletons in ONE LLM call (option-1 speedup).

        One call returns a JSON ARRAY aligned to the numbered passages; positions the
        batched call failed to return fall back to a per-singleton call so no singleton
        is silently dropped. Returns one result marker per item (None / {"_null": True}
        / {"_gate": True} / FB dict) in batch order.
        """
        n: int = len(batch)
        try:
            from pipeline.omlx_call import call_omlx_json
            batch_system: str = SINGLETON_BATCH_SYSTEM
            if ss_few_shot_text:
                batch_system = batch_system + "\n\n" + ss_few_shot_text
            raw = call_omlx_json(
                prompt=_build_batch_prompt(batch),
                model=GEN_MODEL,
                system=batch_system,
                max_tokens=n * S2_SINGLETON_BATCH_MAX_TOKENS_PER_ITEM,
            )
        except CircuitOpenError:
            raise
        except Exception:
            raw = None
        results: list[dict | None] = _map_batch_results(raw, n)
        out: list[dict] = []
        for i, item in enumerate(batch):
            r = results[i]
            if r is None:
                out.append(_process_one(item))  # fallback: never drop a singleton
            else:
                out.append(_singleton_result_to_fb(r, item, gate_enabled))
        return out

    print(f"⚡ Processing {len(viable)} singletons with {max_workers} workers "
          f"in batches of {S2_SINGLETON_BATCH_SIZE}...")
    batches: list[list[dict]] = [
        viable[i:i + S2_SINGLETON_BATCH_SIZE]
        for i in range(0, len(viable), S2_SINGLETON_BATCH_SIZE)
    ]
    checkpoint_every: int = 5   # D2453/D2459: incremental crash-safe checkpoint cadence
                                # (5 batches ≈ 20 singletons — first checkpoint lands
                                # fast; full-file rewrite cost is acceptable on SSD)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(_process_batch, b): i for i, b in enumerate(batches)}
        completed = 0
        for future in concurrent.futures.as_completed(futures):
            bi: int = futures[future]
            completed += 1
            try:
                batch_out: list[dict] = future.result()
            except CircuitOpenError:
                # D2211: Breaker open — cancel all futures, preserve checkpoint, abort
                print("\n❌ CIRCUIT BREAKER OPEN during singleton extraction — aborting")
                print(f"   Preserving {len(all_fbs)} singleton FBs")
                for f in futures:
                    f.cancel()
                _write_singleton_checkpoint(all_fbs, processed_ids)
                raise
            except Exception as e:
                # D2177 (C16): Log singleton extraction failures. Do NOT mark the
                # batch processed — its singletons re-enter on resume.
                print(f"  [{completed}/{len(batches)}] ⚠️  batch worker error: {type(e).__name__}: {e}")
                continue
            # D2453/D2459: only mark a singleton processed on a DEFINITE verdict.
            # None = transient transport/parse failure → NOT marked → it re-enters
            # on resume (previously silently dropped forever). NULL/gate/FB are
            # definite outcomes → marked (no re-ask on resume).
            for fb, item in zip(batch_out, batches[bi]):
                if fb is None:
                    continue
                if fb.get("_null"):
                    total_null += 1
                    null_shapes[str(fb.get("_null_shape") or "bare")] += 1
                    if fb.get("_null_cue"):
                        total_null_cued += 1
                    processed_ids.add(item["cluster_id"])
                    continue
                if fb.get("_gate"):
                    processed_ids.add(item["cluster_id"])
                    continue
                if fb.get("_failed"):  # BUG-181#3: definite schema verdict — no re-ask on resume
                    total_failed += 1
                    processed_ids.add(item["cluster_id"])
                    continue
                all_fbs.append(fb)
                total_extracted += 1
                processed_ids.add(item["cluster_id"])
            # D2453: incremental crash-safe checkpoint
            if completed % checkpoint_every == 0:
                _write_singleton_checkpoint(all_fbs, processed_ids)
                print(f"  [{completed}/{len(batches)}] {total_extracted} extracted, {total_null} NULL, {total_failed} FAILED — checkpointed")
            elif completed % 50 == 0:
                print(f"  [{completed}/{len(batches)}] {total_extracted} extracted, {total_null} NULL")

    # Final checkpoint (D2453: crash-safe write — replaces the old single non-atomic
    # end-of-run write). This is idempotent with the incremental checkpoints above.
    _write_singleton_checkpoint(all_fbs, processed_ids)
    # BUG-1453/BUG-614: bind the output to the code that produced it, so a later resume cannot mix records
    # from two different writers. The convergent leg has carried this sidecar since BUG-614; this one had
    # none, so an edit to the singleton builder was invisible to resume.
    _sn_fingerprint: str = write_stage_code_fingerprint(STAGE2_SINGLETON_OUTPUT, "stage2_singletons")
    print(f"   🧬 Code fingerprint: {_sn_fingerprint}")

    print("\n✅ Singleton extraction complete:")
    print(f"   Extracted FBs: {total_extracted}")
    print(f"   NULL routes:   {total_null} ({dict(sorted(null_shapes.items())) if null_shapes else 0})")
    print(f"   NULL from cued passages: {total_null_cued} (instruction-shaped text in the passage — a CENSUS, "
          f"nothing refused; BUG-1343)")
    print(f"   Schema-FAILED: {total_failed}")  # BUG-181#3 (2026-08-27): fail-closed
    print(f"   extraction_type defaulted: {stage2_schema._EXTRACTION_TYPE_DEFAULTED_COUNT} (BUG-226)")
    print(f"   Output:        {STAGE2_SINGLETON_OUTPUT}")
    print(f"   {passage_summary(prep_total)}")   # BUG-159/D-3381: what preparation dropped and stripped (C16)

    # Content type distribution
    ct_dist = Counter(fb.get("content_type", "principle") for fb in all_fbs)
    et_dist = Counter(fb.get("extraction_type", "") for fb in all_fbs)  # D2376: absent → "" (no over-claim)
    print(f"   Content types:  {dict(ct_dist)}")
    print(f"   Extraction types: {dict(et_dist)}")
    _warn_extraction_type_dominance(et_dist, total=len(all_fbs), where="singleton")

    return all_fbs, total_extracted, total_null
