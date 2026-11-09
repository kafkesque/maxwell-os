#!/usr/bin/env python3
"""bug1343_ask_shape_probe_20261109.py — PREREQUISITE 2: is the 22.4% a property of the FAMILY or of the ASK?

WHY THIS EXISTS. `governance/evidence/bug1343_null_sample.json` (2026-11-08) priced remedy 2 and reported a
control-arm pass rate of 22.4% for gpt-oss-20b-MXFP4-Q8, then divided the raw false-NULL rate by it (2.0/0.224)
to publish an implied rate of 8.9% as a LOWER BOUND. BUG-1343's own text then made that number the reason
remedy 2 stays UNSWEPT, and its prerequisite 2 became "a second family with a MEASURED SENSITIVITY above the
generator's".

THE MISMATCH THIS SCRIPT TESTS (D-3273: a claim may not exceed its instrument). The declared remedy asks ONE
BINARY QUESTION — verbatim, from BUG-1343's remedy 2: *"a second family asks only 'does this passage hold an
extractable object?' for the rows the generator called NULL"*. The pricing harness did NOT ask that. It called
`_re_read()`, which sends the SHIPPED FULL-EXTRACTION prompt and counts a pass only when the reply is
`route == FB` — i.e. a complete schema-valid record. So the 22.4% bounds a STRICTER ask than the instrument the
remedy names, and the 8.9% inherits the difference. Those are two different quantities:

    sensitivity(EXTRACT)  = P(family B produces a whole valid FB | A produced one)
    sensitivity(BINARY)   = P(family B says 'this passage holds an object' | A produced one)

A family can be perfectly able to answer the binary question and unable to fill an 11-key schema. If that is
what 22.4% is measuring, then prerequisite 2 ("find a family above the generator's sensitivity") is not a model
ACQUISITION problem at all, and the price of remedy 2 changes in both directions: a binary verifier flags MORE
rows (so the sweep yields more) and needs a second, cheap stage to extract from what it flags.

THE ARMS (all temp 0.0 through `call_llm`, the shipped transport; ONE family at a time so no arm is measured
across a model swap):

  EXTRACT   the shipped `_re_read()` — imported from the landed harness, NEVER re-implemented here, because a
            second implementation of the population, the seeded control draw or the rendering would be a second
            claim. This arm exists to REPRODUCE 22.4% under today's engine state before anything is said about it.
  BINARY    the frozen question in `BINARY_SYSTEM`, over the SAME passages, taken from the same renderer
            (`build_convergent_prompt` / `build_single_source_prompt`) at the same declared budget, so the only
            variable between the two arms is the ASK.
  NEGATIVE  the gold-set's `should_extract: False` examples, asked the BINARY question. This is the arm the
            pricing receipt names as missing: the control arm bounds a family that ABSTAINS everywhere, and
            NOTHING bounded a family that says YES to everything — and a binary ask is far more exposed to that
            failure than a full extraction is. Without this arm a high binary sensitivity would be
            indistinguishable from a detector with no discrimination at all.

WHAT A READING HERE CAN AND CANNOT SAY. It measures whether the ask or the family limits sensitivity. It does
NOT price the sweep: a binary verifier's flags must still be extracted by something, and that stage's own cost
and accuracy are not measured here. It also does not say which family is better at extraction — only which
answers THIS question.

COST: 50 control calls per arm plus 8 negative calls; zero cloud spend.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
import time
import types
from collections import Counter
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.io_guard import safe_write  # noqa: E402
from pipeline.pipeline_paths import (  # noqa: E402
    S2_GOLDEN_INJECT,
    S2_GOLDEN_MAX,
    S2_GOLDEN_NEGATIVE,
    S2_GOLDEN_PATH,
    S2_GOLDEN_POSITIVE,
    S2_GOLDEN_SINGLE_SOURCE_MAX,
    S2_GOLDEN_SINGLE_SOURCE_NEGATIVE,
    S2_GOLDEN_SINGLE_SOURCE_PATH,
    VERIFY_MODEL,  # noqa: E402
)
from pipeline.stage2_extract import (  # noqa: E402  (the shipped names, not copies)
    SINGLE_SOURCE_SYSTEM,
    SYSTEM_PROMPT,
    call_llm,
    format_golden_fewshot,
    format_golden_fewshot_single_source,
    load_golden_parity,
    load_golden_single_source,
)
from pipeline.stage2_prompts import (  # noqa: E402
    build_convergent_prompt,
    build_single_source_prompt,
)

CONTROL_N: int = 50
RECEIPT_NAME: str = "bug1343_ask_shape_probe_20261109.json"
PASSAGE_SEPARATOR: str = "\n\n---\n\n"

#: THE INSTRUMENT. Frozen here and recorded VERBATIM in the receipt, because a number whose question is not on
#: the page is a number nobody can re-derive (BUG-1198's unit rule, applied to a PROMPT). Neutral by
#: construction: it names the same five content types the shipped extractor targets, asks for one JSON object,
#: and never mentions the generator, the NULL population or "missing" — a question that hints at its answer
#: would make the control arm a leading one.
BINARY_SYSTEM: str = (
    "You answer ONE question about a passage. Reply with JSON only - no explanation, no other keys.\n\n"
    "QUESTION: does the passage state at least one reusable idea of any of these kinds?\n"
    "  - a principle (a general claim about how something works, with a mechanism)\n"
    "  - a process template (ordered steps that produce an outcome)\n"
    "  - a process instance (one concrete application of such steps)\n"
    "  - a tool instruction (how to use an instrument or a technique)\n"
    "  - a growth edge (a named limit of a method, with what it costs)\n\n"
    "Answer exactly one of:\n"
    '  {"route": "FB"}    the passage states at least one such idea\n'
    '  {"route": "NULL"}  the passage states none of them\n'
)


def _harness() -> types.ModuleType:
    """The LANDED pricing harness, loaded as a module so its population and seeded draws have ONE home."""
    path: Path = Path(__file__).with_name("bug1343_null_sample.py")
    spec = importlib.util.spec_from_file_location("bug1343_null_sample", path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"FATAL: cannot load the pricing harness at {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sha16(text: str) -> str:
    """The instrument's digest: a prompt quoted in a receipt by hash can be proved, a paraphrase cannot."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _passages(cluster: dict, segments: dict[str, dict]) -> list[str]:
    """The passages the SHIPPED renderer would send — same sampling, same declared budget, same order."""
    if bool(cluster.get("is_convergent")):
        _prompt, evidence = build_convergent_prompt(cluster, segments)
    else:
        _prompt, evidence = build_single_source_prompt(cluster, segments)
    return [str(p) for p in evidence]


def _ask_binary_texts(texts: list[str], cid: str, model: str) -> dict:
    """One BINARY call over explicit passages — the ONE call shape both the control and negative arms use."""
    errors: list[str] = []
    row: dict = {"cluster_id": cid, "passages": len(texts)}
    if not texts:
        row.update({"route": None, "errors": ["no passages for this cluster"]})
        return row
    result = call_llm(PASSAGE_SEPARATOR.join(texts), BINARY_SYSTEM, model, "omlx",
                      on_error=lambda exc: errors.append(f"{type(exc).__name__}: {exc}"))
    if not isinstance(result, dict):
        row.update({"route": None, "errors": errors or ["non-object reply"]})
        return row
    route: str = str(result.get("route") or "").upper()
    #: ANY key beyond `route` means the family ignored the "no other keys" clause. It is still READ (the route
    #: is what the question asked for) but COUNTED, because a family that answers a different question inside
    #: the right envelope is the slop this repository keeps paying for.
    row.update({"route": route or "?", "keys": len(result), "extra_keys": max(0, len(result) - 1)})
    return row


def _ask_binary(cluster: dict, segments: dict[str, dict], model: str) -> dict:
    """The BINARY arm applied to a control cluster, over the passages the SHIPPED renderer would send."""
    row = _ask_binary_texts(_passages(cluster, segments), str(cluster.get("cluster_id")), model)
    row.update({"size": cluster.get("size"), "is_convergent": bool(cluster.get("is_convergent"))})
    return row


def _extract_prefixed(cluster: dict, segments: dict[str, dict], model: str, few: tuple[str, str]) -> dict:
    """The SAME extract ask as the landed harness, plus the Harmony prefix the config declares for this model.

    WHY A THIRD ARM. MEASURED IN THIS SITTING: `pipeline/stage2_engine.call_llm` renders the system prompt
    verbatim, and `pipeline/omlx_call.call_omlx_json` applies only `chat_template_kwargs` + `thinking_budget` for
    a model in `models.verifier.reasoning_off_models`. The `reasoning_off_prefix` that
    `config/pipeline_config.yaml#models.verifier` declares (`'Reasoning: low'`) is applied by
    stage4_merged_call, reclassify_merged_axis and stage2_relabel_extraction_type - and by NO part of the S2
    extraction path. So the 2026-11-08 pricing harness sent gpt-oss the extraction prompt WITHOUT the prefix its
    own config names, inside a 1024-token budget with thinking_budget=256: a reasoning model given a quarter of
    its room to think, and a truncated reply counts as "not an FB". That is a THIRD candidate cause for the
    22.4% (after ASK SHAPE and FAMILY), and it is measurable for 50 calls.

    The difference from the landed ask is ONE line (the prefix), so the two arms price the same question.
    """
    from pipeline.pipeline_paths import (  # noqa: PLC0415  (kept local: the arm is optional)
        VERIFY_REASONING_OFF_MODELS,
        VERIFY_REASONING_OFF_PREFIX,
    )
    if bool(cluster.get("is_convergent")):
        prompt, _evidence = build_convergent_prompt(cluster, segments)
        system, fs = SYSTEM_PROMPT, few[0]
    else:
        prompt, _evidence = build_single_source_prompt(cluster, segments)
        system, fs = SINGLE_SOURCE_SYSTEM, few[1]
    if model in VERIFY_REASONING_OFF_MODELS and VERIFY_REASONING_OFF_PREFIX:
        system = f"{VERIFY_REASONING_OFF_PREFIX}\n\n{system}"
    errors: list[str] = []
    result = call_llm(prompt, system, model, "omlx", few_shot=fs or None,
                      on_error=lambda exc: errors.append(f"{type(exc).__name__}: {exc}"))
    row: dict = {"cluster_id": str(cluster.get("cluster_id")), "size": cluster.get("size"),
                 "is_convergent": bool(cluster.get("is_convergent"))}
    if not isinstance(result, dict):
        row.update({"route": None, "errors": errors or ["non-object reply"]})
        return row
    row.update({"route": str(result.get("route") or "?").upper(), "keys": len(result),
                "name": str(result.get("name") or "")[:70]})
    return row


def _negatives() -> list[dict]:
    """The gold set's own `should_extract: False` examples, rendered from their stored passage text.

    These are the ONLY passages in the repository that carry BOTH a passage and a gold-certified verdict
    that nothing should be extracted, which is exactly the arm a binary detector needs.

    APPLICABILITY IS DECIDED BY WHICH FILE A NEGATIVE COMES FROM, not by a field on the item - MEASURED: the
    convergent negative carries `is_convergent: False`, so that field says nothing about what its ruling is
    about. A negative in the CONVERGENT golden is a statement about CONVERGENCE (two books, different
    mechanisms, D2223): each of its passages may hold a perfectly good idea, and the ruling is that the cluster
    does not converge. Asking a binary "does this hold an object" of it measures the question's looseness, not
    the detector's. A negative in the SINGLE-SOURCE golden is a statement about the PASSAGE (a platitude, a bare
    event, a description with no mechanism, a mention with no steps) and IS a blank for this question. So the
    convergence negatives are loaded, carried, and excluded from specificity, and the exclusion is per SOURCE
    rather than per guess (D-3273 applies to whichever arm carries the claim).
    """
    arms: tuple[tuple[str | None, str, str, str, bool], ...] = (
        (S2_GOLDEN_PATH, S2_GOLDEN_POSITIVE, S2_GOLDEN_NEGATIVE, S2_GOLDEN_MAX, False),
        (S2_GOLDEN_SINGLE_SOURCE_PATH, S2_GOLDEN_POSITIVE, S2_GOLDEN_SINGLE_SOURCE_NEGATIVE,
         S2_GOLDEN_SINGLE_SOURCE_MAX, True),
    )
    out: list[dict] = []
    for path, pos_key, neg_key, cap, applicable in arms:
        resolved: str | None = str(path) if path else None
        if resolved and not Path(resolved).is_absolute():
            resolved = str(ROOT / resolved)
        try:
            if applicable:
                _p, neg, _t = load_golden_single_source(resolved, neg_key, cap)
            else:
                _p, neg, _t = load_golden_parity(resolved, pos_key, neg_key, cap)
        except Exception as exc:  # noqa: BLE001  (the arm is optional; a bad path must NAME itself, not vanish)
            print(f"   ⚠️  negative arm unreadable at {path}: {type(exc).__name__}: {exc}")
            continue
        for item in neg:
            texts: list[str] = [str(s.get("text", "")) for s in (item.get("cluster_segments") or [])
                                if isinstance(s, dict)]
            texts = [t for t in texts if t]
            if not texts:
                continue
            out.append({"id": str(item.get("id")), "passages": texts, "applicable": applicable,
                        "rationale": str(item.get("rationale") or "")[:160]})
    return out


def _few_shot_text() -> tuple[str, str]:
    """The extract arm's few-shot text, resolved from the same declared homes the harness reads."""
    path: str | None = S2_GOLDEN_PATH
    if path and not Path(str(path)).is_absolute():
        path = str(ROOT / str(path))
    pos, neg, _total = load_golden_parity(path, S2_GOLDEN_POSITIVE, S2_GOLDEN_NEGATIVE, S2_GOLDEN_MAX)
    conv: str = format_golden_fewshot(pos, neg) if (S2_GOLDEN_INJECT and pos) else ""
    ss_path: str | None = S2_GOLDEN_SINGLE_SOURCE_PATH
    if ss_path and not Path(str(ss_path)).is_absolute():
        ss_path = str(ROOT / str(ss_path))
    ss_pos, ss_neg, _ss = load_golden_single_source(
        ss_path, S2_GOLDEN_SINGLE_SOURCE_NEGATIVE, S2_GOLDEN_SINGLE_SOURCE_MAX)
    single: str = format_golden_fewshot_single_source(ss_pos, ss_neg) if ss_pos else ""
    return conv, single


def _rate(numerator: int, denominator: int) -> float | None:
    """A rate over no rows is a zero, not a finding (the harness's own rule, kept)."""
    return round(100.0 * numerator / denominator, 1) if denominator else None


def _wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """The Wilson interval for a proportion, so a rate quoted from 7 items carries the interval it earned.

    A point estimate over a small arm is the D-3295 error in its most quotable form: 0 of 7 false positives
    READS as 100% specificity and is compatible with a false-positive rate of up to ~35%. Wilson rather than
    the normal approximation because the normal one produces intervals that cross 0 and 1 at these n.
    """
    if n <= 0:
        return (0.0, 100.0)
    phat: float = hits / n
    denom: float = 1 + z * z / n
    centre: float = (phat + z * z / (2 * n)) / denom
    half: float = (z * ((phat * (1 - phat) / n + z * z / (4 * n * n)) ** 0.5)) / denom
    return (round(100.0 * max(0.0, centre - half), 1), round(100.0 * min(1.0, centre + half), 1))


def summarise() -> int:
    """Derive every family's discrimination from the four arm receipts, with intervals, and write the summary.

    THE NUMBER THAT DECIDES IT IS YOUDEN'S J = sensitivity + specificity - 1, because it is the only single
    figure that refuses a detector which buys sensitivity by calling everything a hit. A J quoted at its point
    estimate alone would repeat the receipt's own mistake in the other direction, so BOTH ends of each interval
    are carried: if the interval spans 0, the arm has not shown that the detector discriminates AT ALL, whatever
    its point estimate says.
    """
    arms: list[dict] = []
    for path in sorted((ROOT / "governance" / "evidence").glob("bug1343_askshape_*.json")):
        receipt: dict = json.loads(path.read_text(encoding="utf-8"))
        reading: dict = receipt.get("reading") or {}
        family: str = str((receipt.get("instrument") or {}).get("family"))
        for ask in ("extract", "binary"):
            arm = reading.get(ask)
            if not arm:
                continue
            hits: int = int(arm.get("still_FB") or 0)
            n: int = int(arm.get("answered") or 0)
            lo, hi = _wilson(hits, n)
            entry: dict = {"family": family, "ask": ask, "hits": hits, "n": n,
                           "sensitivity_pct": arm.get("pass_pct"),
                           "sensitivity_ci": [lo, hi], "receipt": path.name}
            neg = reading.get("negative")
            if neg and int(neg.get("answered") or 0) > 0:
                spec_hits: int = int(neg["answered"]) - int(neg.get("false_positive") or 0)
                slo, shi = _wilson(spec_hits, int(neg["answered"]))
                entry.update({"specificity_pct": neg.get("specificity_pct"), "specificity_ci": [slo, shi],
                              "specificity_n": int(neg["answered"]),
                              "youden_j_pct": round((float(arm["pass_pct"]) + float(neg["specificity_pct"])) - 100.0, 1),
                              "youden_j_ci": [round(lo + slo - 100.0, 1), round(hi + shi - 100.0, 1)]})
            arms.append(entry)
    decisive: list[dict] = [a for a in arms if "youden_j_ci" in a]
    summary: dict = {
        "bug": "BUG-1343", "prerequisite": 2,
        "what": "the sensitivity/specificity profile of every local family available, on the SAME 50 control "
                "clusters, under the shipped EXTRACT ask and under the BINARY ask the remedy's own text names",
        "reading": arms,
        "verdict": {
            "any_arm_distinguishable_from_chance_at_95pct":
                bool(any(a["youden_j_ci"][0] > 0 for a in decisive)),
            "best_youden_j_pct": max((a["youden_j_pct"] for a in decisive), default=None),
            "best_youden_j_family": (max(decisive, key=lambda a: a["youden_j_pct"])["family"]
                                     if decisive else None),
            "why": "Youden's J is quoted with BOTH interval ends. Where the low end is <= 0 the arm has not "
                   "shown discrimination, however large its point estimate - and the binding limit is the "
                   "NEGATIVE arm's size (7 applicable gold items), not the choice of family.",
        },
        "limits": [
            "the negative arm is 7 gold items, so 0 false positives is compatible with a false-positive rate "
            "near 35% (rule of three); expanding it is a GOLD/owner act, not a model choice",
            "the control arm is the GENERATOR's hits - the easier half - so every sensitivity here is an upper "
            "bound on the same family's sensitivity to the generator's MISSES",
            "the binary arm carries no few-shot examples while the extract arm carries the shipped golden ones, "
            "so 'ask shape' in this receipt means 'question + examples' together, and the two are not separated",
            "Qwen3.6-35B-A3B is the generator's OWN family: it is a CEILING reading and can never be the R5 "
            "cross-family verifier, so its J does not satisfy prerequisite 2 whatever it reads",
        ],
    }
    out: Path = ROOT / "governance" / "evidence" / "bug1343_askshape_summary_20261109.json"
    safe_write(out, json.dumps(summary, indent=2, ensure_ascii=False) + "\n", shrink_guard=False)
    for a in arms:
        j = a.get("youden_j_ci")
        print(f"  {a['family']:30s} {a['ask']:8s} sens {a['sensitivity_pct']}% {a['sensitivity_ci']} "
              f"spec {a.get('specificity_pct')}% {a.get('specificity_ci')} J {a.get('youden_j_pct')} {j}")
    print(f"→ {out.relative_to(ROOT)}  distinguishable from chance: "
          f"{summary['verdict']['any_arm_distinguishable_from_chance_at_95pct']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the arms named on the command line, print each reading, and write the receipt."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default=VERIFY_MODEL, help="the model under the probe (default: the verifier seat)")
    ap.add_argument("--asks", default="binary", help="comma-separated subset of: extract,binary")
    ap.add_argument("--controls", type=int, default=CONTROL_N)
    ap.add_argument("--negatives", action="store_true", help="also run the BINARY arm over the gold negatives")
    ap.add_argument("--out", default=RECEIPT_NAME, help="receipt filename under governance/evidence/")
    ap.add_argument("--summarise", action="store_true",
                    help="derive every arm receipt's discrimination with intervals; 0 model calls")
    args = ap.parse_args(argv)

    if args.summarise:
        return summarise()

    asks: list[str] = [a.strip().lower() for a in args.asks.split(",") if a.strip()]
    unknown: list[str] = [a for a in asks if a not in ("extract", "binary", "extract_prefixed")]
    if unknown:
        raise SystemExit(f"FATAL: unknown ask(s) {unknown} - a probe of an undefined instrument measures nothing")

    harness = _harness()
    nulls, with_fb, census = harness._population()
    controls: list[dict] = harness._draw_controls(with_fb, args.controls)
    wanted: set[str] = {str(s) for c in controls for s in (c.get("segment_ids") or [])}
    negatives: list[dict] = _negatives() if args.negatives else []
    print(f"population {census['clusters']:,} clusters / {census['with_no_fb']:,} with no FB; "
          f"controls {len(controls)}; negatives {len(negatives)}; family {args.family}; asks {asks}")

    segments: dict[str, dict] = harness._texts(wanted)
    #: The extract arm carries the shipped golden few-shot; the binary arm carries none BY DESIGN. So the
    #: examples are resolved only when an arm that reads them is actually run.
    few: tuple[str, str] = _few_shot_text() if ("extract" in asks or "extract_prefixed" in asks) else ("", "")
    arm_rows: dict[str, list[dict]] = {}
    started: float = time.time()

    for ask in asks:
        rows: list[dict] = []
        for i, cluster in enumerate(controls, 1):
            if ask == "extract":
                row = harness._re_read(cluster, segments, args.family, few)
            elif ask == "extract_prefixed":
                row = _extract_prefixed(cluster, segments, args.family, few)
            else:
                row = _ask_binary(cluster, segments, args.family)
            row["kind"] = f"control:{ask}"
            rows.append(row)
            print(f"  [{ask} {i}/{len(controls)}] {row['cluster_id']:>18} route={row.get('route')}", flush=True)
        arm_rows[ask] = rows

    negative_rows: list[dict] = []
    if negatives:
        for i, item in enumerate(negatives, 1):
            row = _ask_binary_texts(item["passages"], item["id"], args.family)
            row.update({"kind": "negative:binary", "applicable": item["applicable"]})
            negative_rows.append(row)
            flag: str = "" if item["applicable"] else "  [INAPPLICABLE: a convergence negative, not a blank]"
            print(f"  [negative {i}/{len(negatives)}] {row['cluster_id']:>18} route={row.get('route')}{flag}",
                  flush=True)

    readings: dict[str, dict] = {}
    for ask, rows in arm_rows.items():
        answered: list[dict] = [r for r in rows if r.get("route") in ("FB", "NULL")]
        fbs: int = sum(1 for r in answered if r["route"] == "FB")
        readings[ask] = {
            "arm": f"control:{ask}", "re_read": len(rows), "answered": len(answered),
            "unanswered_transport": len(rows) - len(answered),
            "still_FB": fbs, "pass_pct": _rate(fbs, len(answered)),
            "route_counts": dict(Counter(str(r.get("route")) for r in rows)),
            "extra_keys_total": sum(int(r.get("extra_keys") or 0) for r in answered),
        }
    if negative_rows:
        valid_neg: list[dict] = [r for r in negative_rows if r.get("applicable")]
        answered_neg: list[dict] = [r for r in valid_neg if r.get("route") in ("FB", "NULL")]
        false_pos: int = sum(1 for r in answered_neg if r["route"] == "FB")
        readings["negative"] = {
            "arm": "negative:binary", "n": len(negative_rows), "applicable": len(valid_neg),
            "inapplicable": len(negative_rows) - len(valid_neg), "answered": len(answered_neg),
            "false_positive": false_pos, "specificity_pct": _rate(len(answered_neg) - false_pos, len(answered_neg)),
            "route_counts": dict(Counter(str(r.get("route")) for r in negative_rows)),
        }

    discrimination: float | None = None
    if readings.get("binary") and readings.get("negative"):
        sens: float | None = readings["binary"]["pass_pct"]
        spec: float | None = readings["negative"]["specificity_pct"]
        if sens is not None and spec is not None:
            discrimination = round(sens - (100.0 - spec), 1)

    receipt: dict = {
        "bug": "BUG-1343",
        "prerequisite": 2,
        "what": "whether family B's control-arm sensitivity is limited by the ASK (a binary judgement) or by the "
                "FAMILY (an inability to extract), and whether a binary detector discriminates at all",
        "instrument": {
            "family": args.family,
            "asks": asks,
            "controls": len(controls),
            "negatives": len(negative_rows),
            "temp": 0.0,
            "transport": "pipeline.stage2_extract.call_llm (the shipped call)",
            "passages": "build_convergent_prompt / build_single_source_prompt -> evidence_passages "
                        "(the shipped sampling and the declared budget)",
            "extract_arm": "bug1343_null_sample._re_read (imported, not re-implemented)",
            "binary_system_sha16": _sha16(BINARY_SYSTEM),
            "binary_system": BINARY_SYSTEM,
            "control_draw": "bug1343_null_sample._draw_controls (seeded, so the SAME 50 clusters as the "
                            "2026-11-08 receipt)",
        },
        "census": census,
        "control_ids": [str(c.get("cluster_id")) for c in controls],
        "controls": arm_rows,
        "negatives": negative_rows,
        "reading": readings,
        "discrimination_pct": discrimination,
        "elapsed_seconds": round(time.time() - started, 1),
        "limits": [
            "the control arm is the GENERATOR's hits, so both ask arms are measured on the easier half of the "
            "population; a family less sensitive on A's MISSES is not visible here",
            "a high binary sensitivity is only usable with a high negative specificity, and the negative arm holds "
            "7 APPLICABLE gold items (the 8th is a convergence negative and is excluded), so one item is 14.3 "
            "points (D-3295: a coefficient, not a census)",
            "the binary ask carries NO few-shot examples while the extract ask carries the shipped golden ones; "
            "the difference between arms is therefore 'ask + examples', and a stricter design would hold the "
            "examples constant (declared, not hidden)",
            "this receipt prices NOTHING: a binary verifier's flags still need an extraction stage, whose cost "
            "and accuracy are measured elsewhere",
            "temp 0.0 makes each arm repeatable on THIS engine build only",
        ],
    }
    out: Path = ROOT / "governance" / "evidence" / args.out
    safe_write(out, json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", shrink_guard=False)
    for name, reading in readings.items():
        print(f"  → {name:9s} {reading}")
    print(f"→ {out.relative_to(ROOT)}  ({receipt['elapsed_seconds']}s, {len(controls) * len(asks) + len(negative_rows)} calls)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
