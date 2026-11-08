#!/usr/bin/env python3
"""bug1343_null_sample.py — PRICE THE CROSS-FAMILY RE-READ: what is the FALSE-NULL RATE, on 200 rows?

WHY THIS EXISTS (BUG-1343 remedy 2, approved 2026-11-08). Three remedies have already been spent or
refuted on this bug, and the fourth (a cross-family re-read of every NULL row) was priced at ~8.6k
local calls with NO COEFFICIENT — i.e. a sweep whose value nobody could state. D-3295 says one data
point cannot fit a coefficient and this script is how the coefficient is obtained instead: draw 200,
re-read them with a DIFFERENT MODEL FAMILY, and report the rate plus the one thing that could make the
full sweep unnecessary — whether the declared contamination CUE already predicts the false NULLs.

THREE FACTS MEASURED BEFORE THIS SCRIPT WAS WRITTEN (all re-derived on every run, none quoted):
  1. THE POPULATION IS NOT PERSISTED. `pipeline/stage2_extract.py` attaches `_null_shape`, `_null_cue`
     and `_null_model_reason` to every NULL and then keeps NONE of them: the stage-2 checkpoint holds
     produced FBs only (8,217 rows, every one `route=FB`). So a historical NULL row cannot be read off
     a file — it must be RECONSTRUCTED as "a cluster Stage 1.5 formed that Stage 2 never returned an FB
     for". That is what `_population()` does, and it is why `_null_shape` cannot be a stratum here: it
     is an OBSERVATION of this re-read, not an input to it. (Remedy 4 — a NULL sidecar — is therefore
     not only a cheaper census: without it the rows a re-read finds cannot be REPAIRED.)
  2. THE POPULATION IS ~4.4k, NOT ~8.6k (measured 12,514 clusters / 8,217 FBs / 4,415 with none).
  3. THE CUE IS RECOMPUTABLE. It is a regex over the passage bytes, so it can be re-derived for a
     historical cluster with no model call — which is what makes "does the cue predict a false NULL?"
     answerable at all.

THE ARMS (all temp 0.0, all through the SHIPPED rendering — `build_convergent_prompt` /
`build_single_source_prompt`, the singleton/convergent passage budgets, the golden few-shot, the same
system prompts as the run):
  SAMPLE 200 NULL clusters        re-read by family B. An FB is a FALSE NULL. A NULL is not.
  CONTROL 50 committed clusters   re-read by family B. These MUST still extract, or family B is simply
                                  abstaining and every "false NULL" above is an artefact of B, not of
                                  the generator (the guard that keeps this from trading false NULLs for
                                  a dead second family).
ABSTENTION IS ALLOWED in both arms — the route vocabulary already has NULL, and a re-reader forbidden
to abstain would only convert false NULLs into false FBs.

COST: 250 local calls, zero cloud spend. `--limit` runs a prefix (a smoke test), `--dry-run` writes the
sample and the strata with ZERO model calls.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pipeline.pipeline_paths import (  # noqa: E402
    GEN_MODEL,
    S2_GOLDEN_INJECT,
    S2_GOLDEN_MAX,
    S2_GOLDEN_NEGATIVE,
    S2_GOLDEN_PATH,
    S2_GOLDEN_POSITIVE,
    S2_GOLDEN_SINGLE_SOURCE_MAX,
    S2_GOLDEN_SINGLE_SOURCE_NEGATIVE,
    S2_GOLDEN_SINGLE_SOURCE_PATH,
    STAGE1_5_CHECKPOINT,
    STAGE1_CHECKPOINT,
    STAGE2_CHECKPOINT,
    VERIFY_MODEL,
)
from pipeline.stage2_prompts import (  # noqa: E402
    SINGLE_SOURCE_SYSTEM,
    SYSTEM_PROMPT,
    build_convergent_prompt,
    build_single_source_prompt,
    format_golden_fewshot,
    format_golden_fewshot_single_source,
    load_golden_parity,
    load_golden_single_source,
)
from pipeline.stage2_schema import contamination_cue  # noqa: E402

#: THE DECLARED SAMPLE. 200 is the size that puts a ~3-point standard error on a rate near 10% without
#: spending the sweep's hours to find out where the sweep is needed (D-3295).
SAMPLE_N: int = 200
CONTROL_N: int = 50
#: The sampled population is drawn with a FIXED seed so the receipt names a sample anyone can re-derive.
SEED: int = 1343
#: Cluster-size bands — the bulk of the population is size 2, and a two-passage cluster has less room to
#: hold a principle than a ten-passage one, so size is the one stratum that is a property of the CLUSTER.
SIZE_BANDS: tuple[tuple[str, int, int], ...] = (("2", 2, 2), ("3", 3, 3), ("4-5", 4, 5), ("6+", 6, 10**9))


def _band(size: int) -> str:
    """The declared size band a cluster falls in (a stratum, never a filter)."""
    for name, lo, hi in SIZE_BANDS:
        if lo <= size <= hi:
            return name
    return f"<{SIZE_BANDS[0][1]}"


def _population() -> tuple[list[dict], list[dict], dict]:
    """Every Stage-1.5 cluster, split by whether Stage 2 returned an FB for it — plus the census."""
    clusters: list[dict] = []
    with open(STAGE1_5_CHECKPOINT, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                clusters.append(json.loads(line))
    produced: set[str] = set()
    rows: int = 0
    with open(STAGE2_CHECKPOINT, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rows += 1
            produced.add(str(json.loads(line).get("source_cluster")))
    nulls: list[dict] = [c for c in clusters if str(c.get("cluster_id")) not in produced]
    with_fb: list[dict] = [c for c in clusters if str(c.get("cluster_id")) in produced]
    return nulls, with_fb, {"clusters": len(clusters), "stage2_rows": rows, "with_fb": len(produced),
                            "with_no_fb": len(nulls)}


def _texts(wanted: set[str]) -> dict[str, dict]:
    """The segments for the sampled clusters ONLY — one streaming pass, no 295k-row dict in memory."""
    out: dict[str, dict] = {}
    with open(STAGE1_CHECKPOINT, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            seg = json.loads(line)
            sid = str(seg.get("segment_id"))
            if sid in wanted:
                out[sid] = seg
    return out


def _cue(cluster: dict, segments: dict[str, dict]) -> str:
    """The declared contamination cue over the cluster's passage text — recomputed, never stored.

    DECLARED DIFFERENCE FROM THE RUN: the run read the cue over the passages it had PREPARED (capped at
    the prompt budget); this reads it over the cluster's full text, so a cue sitting past the budget is
    visible here and was invisible to the run. That widens the census deliberately — a cue that the run
    could not see still means the passage carries directive-shaped text.
    """
    parts: list[str] = [str(segments[s].get("text", "")) for s in cluster.get("segment_ids") or []
                        if s in segments]
    return contamination_cue(" ".join(parts))


def _draw(nulls: list[dict], cue_of: dict[str, str]) -> list[dict]:
    """The sample itself: proportional over cells, book-balanced inside a cell, fixed seed."""
    cells: dict[tuple[str, bool], list[dict]] = defaultdict(list)
    for c in nulls:
        cue = cue_of.get(str(c.get("cluster_id")), "")
        cells[(_band(int(c.get("size") or 0)), bool(cue))].append(c)
    total: int = sum(len(v) for v in cells.values())
    rng = random.Random(SEED)
    picked: list[dict] = []
    for key in sorted(cells, key=lambda k: (k[0], k[1])):
        cell = sorted(cells[key], key=lambda c: str(c.get("cluster_id")))
        rng.shuffle(cell)
        quota = max(5, round(SAMPLE_N * len(cell) / max(total, 1)))
        by_book: dict[str, list[dict]] = defaultdict(list)
        for c in cell:
            books = c.get("source_books") or ["?"]
            by_book[str(books[0])].append(c)
        taken: list[dict] = []
        order = sorted(by_book, key=lambda b: -len(by_book[b]))
        while len(taken) < min(quota, len(cell)):
            progressed = False
            for b in order:
                if by_book[b] and len(taken) < min(quota, len(cell)):
                    taken.append(by_book[b].pop(0))
                    progressed = True
            if not progressed:
                break
        picked.extend(taken)
    return picked


def _draw_controls(with_fb: list[dict], n: int) -> list[dict]:
    """CONTROL_N clusters that DID yield an FB — re-read by family B, they must still yield one.

    This is the guard that decides whether the reading means anything: a second family that abstains
    everywhere would report a false-NULL rate of 0 and look like a clean corpus, and one that extracts
    from anything would report a false-NULL rate of 100 and look like a broken generator. The control
    bounds the FIRST failure only; `limits` in the receipt says so, because a guard believed to bound
    both directions is worse than no guard.
    """
    rng = random.Random(SEED + 1)
    pool = sorted(with_fb, key=lambda c: str(c.get("cluster_id")))
    rng.shuffle(pool)
    return pool[:n]


def _few_shot() -> tuple[str, str]:
    """The golden few-shot text EXACTLY as the driver builds it (a re-read on a different prompt is not one)."""
    path: str | None = S2_GOLDEN_PATH
    if path and not Path(str(path)).is_absolute():
        path = str(ROOT / str(path))
    pos, neg, _total = load_golden_parity(path, S2_GOLDEN_POSITIVE, S2_GOLDEN_NEGATIVE, S2_GOLDEN_MAX)
    conv: str = format_golden_fewshot(pos, neg) if (S2_GOLDEN_INJECT and pos) else ""
    ss_path: str | None = S2_GOLDEN_SINGLE_SOURCE_PATH
    if ss_path and not Path(str(ss_path)).is_absolute():
        ss_path = str(ROOT / str(ss_path))
    ss_pos, ss_neg, _ss_total = load_golden_single_source(
        ss_path, S2_GOLDEN_SINGLE_SOURCE_NEGATIVE, S2_GOLDEN_SINGLE_SOURCE_MAX)
    single: str = format_golden_fewshot_single_source(ss_pos, ss_neg) if ss_pos else ""
    return conv, single


def _re_read(cluster: dict, segments: dict[str, dict], model: str, few: tuple[str, str]) -> dict:
    """One cross-family call through the SHIPPED rendering; every outcome is a reading, never a guess."""
    from pipeline.stage2_extract import call_llm  # noqa: PLC0415  (the shipped call, by design)

    is_conv: bool = bool(cluster.get("is_convergent"))
    if is_conv:
        prompt, _evidence = build_convergent_prompt(cluster, segments)
        system, fs = SYSTEM_PROMPT, few[0]
    else:
        prompt, _evidence = build_single_source_prompt(cluster, segments)
        system, fs = SINGLE_SOURCE_SYSTEM, few[1]
    row: dict = {"cluster_id": str(cluster.get("cluster_id")), "size": cluster.get("size"),
                 "is_convergent": is_conv}
    errors: list[str] = []
    result = call_llm(prompt, system, model, "omlx", few_shot=fs or None,
                      on_error=lambda exc: errors.append(f"{type(exc).__name__}: {exc}"))
    if not isinstance(result, dict):
        row.update({"route": None, "errors": errors or ["non-object reply"]})
        return row
    route = str(result.get("route") or "").upper()
    row.update({"route": route or "?", "keys": len(result),
                "name": str(result.get("name") or "")[:70]})
    return row


def _sensitivity(rd: dict) -> dict:
    """THE CORRECTION THE TWO NUMBERS DEMAND, and the reason the raw rate may not be quoted alone.

    MEASURED 2026-11-08: the raw false-NULL rate is 1.9-2.0%, and the control arm pass rate is 22.4%. Those two
    numbers are not independent. The control arm is 49 clusters the GENERATOR extracted from, so a second family
    that re-extracts only 22.4% of them has a SENSITIVITY of 0.224 on this task — and a re-read of the NULL
    population only ever sees `sensitivity x (rows that really held an object)`. Dividing the observed rate by the
    sensitivity is therefore the smallest correction the data supports:

        P(second family extracts | generator said NULL) = false-NULL rate
        false-NULL rate = true false-NULL rate x sensitivity      [if B invents none from empty passages]
        true false-NULL rate ~= observed / sensitivity

    THE ASSUMPTION IS NAMED, NOT BURIED: this assumes B is as sensitive to an object the GENERATOR MISSED as to one
    it FOUND. The controls are A's hits, which are plausibly the more explicit passages, so B would be LESS sensitive
    on A's misses and the corrected rate is a LOWER BOUND. That direction is stated in `why` because a correction
    that flatters its own arithmetic is the class this repo keeps paying for.
    """
    sens = rd.get("control_pass_pct")
    raw = rd.get("false_null_rate_population_weighted_pct")
    if not sens or raw is None:
        return {"second_family_sensitivity_pct": sens, "implied_false_null_rate_pct": None,
                "why": "the control arm did not answer, so the raw rate cannot be corrected and must not be quoted"}
    implied = round(raw / (float(sens) / 100.0), 1)
    return {
        "second_family_sensitivity_pct": sens,
        "implied_false_null_rate_pct": implied,
        "why": f"raw {raw}% / sensitivity {sens}% = {implied}%. A LOWER BOUND: the controls are the generator's "
               f"HITS, plausibly easier than its misses, so a second family is less sensitive on the population "
               f"this divides — the true rate, if it differs, is higher. An implied rate above 100% is not an "
               f"error: it says the second family is too insensitive for the correction to mean anything, which "
               f"is itself the finding.",
    }


def _recompute(path: Path) -> dict:
    """Re-derive the corrected fields from an EXISTING receipt — zero model calls, so the artefact can be
    completed without re-running 259 of them (and so the correction has exactly one home)."""
    receipt: dict = json.loads(path.read_text(encoding="utf-8"))
    receipt["reading"].update(_sensitivity(receipt["reading"]))
    path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    """Draw the sample, then re-read it with a second family and report the coefficient."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="deterministic phases only: strata + sample, 0 calls")
    ap.add_argument("--limit", type=int, default=SAMPLE_N, help="re-read only the first N of the sample (smoke)")
    ap.add_argument("--controls", type=int, default=CONTROL_N, help="how many control clusters to re-read")
    ap.add_argument("--recompute", action="store_true",
                    help="complete an EXISTING receipt's corrected fields; 0 model calls")
    args = ap.parse_args(argv)

    if args.recompute:
        done = _recompute(ROOT / "governance" / "evidence" / "bug1343_null_sample.json")
        rd0: dict = done["reading"]
        print(f"recomputed: sensitivity {rd0['second_family_sensitivity_pct']}% -> implied false-NULL rate "
              f"{rd0['implied_false_null_rate_pct']}%")
        return 0

    nulls, with_fb, census = _population()
    print(f"population: {census['clusters']:,} clusters, {census['stage2_rows']:,} stage-2 rows, "
          f"{census['with_no_fb']:,} produced no FB "
          f"({100.0 * census['with_no_fb'] / max(census['clusters'], 1):.1f}%)")
    if not nulls:
        print("REFUSED: no population — a rate over no rows is a zero, not a finding")
        return 2

    control_clusters: list[dict] = _draw_controls(with_fb, args.controls) if args.controls else []
    wanted: set[str] = {str(s) for c in nulls + control_clusters for s in (c.get("segment_ids") or [])}
    segments: dict[str, dict] = _texts(wanted)
    cue_of: dict[str, str] = {str(c.get("cluster_id")): _cue(c, segments) for c in nulls}
    cue_share: float = 100.0 * sum(1 for v in cue_of.values() if v) / len(cue_of)
    print(f"cue: {cue_share:.1f}% of the population carries directive-shaped text (recomputed, no model call)")

    sample: list[dict] = _draw(nulls, cue_of)
    print(f"sample: {len(sample)} clusters, seed {SEED}")

    receipt: dict = {
        "bug": "BUG-1343", "remedy": 2, "what": "the false-NULL rate of the S2 extraction, and whether the "
        "declared contamination cue predicts it",
        "instrument": {"generator_family": GEN_MODEL, "second_family": VERIFY_MODEL,
                       "temp": 0.0, "sample": len(sample), "controls": args.controls, "seed": SEED,
                       "renderer": "build_convergent_prompt / build_single_source_prompt (the shipped ones)"},
        "census": census,
        "cue_share_pct": round(cue_share, 1),
        "strata": {f"{k[0]}|cue={k[1]}": v for k, v in sorted(
            Counter((_band(int(c.get("size") or 0)), bool(cue_of[str(c.get("cluster_id"))])) for c in nulls).items())},
        "control_ids": [str(c.get("cluster_id")) for c in control_clusters],
        "sample_ids": [{"cluster_id": str(c.get("cluster_id")), "size": c.get("size"),
                        "cue": cue_of[str(c.get("cluster_id"))],
                        "book": str((c.get("source_books") or ["?"])[0])[:70]} for c in sample],
    }
    if args.dry_run:
        out: Path = ROOT / "temp" / "bug1343_null_sample_dry.json"
        out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"→ {out.relative_to(ROOT)}  (dry run: 0 model calls)")
        return 0

    few = _few_shot()
    run_set: list[dict] = sample[:args.limit]
    rows: list[dict] = []
    for i, cluster in enumerate(run_set, 1):
        row = _re_read(cluster, segments, VERIFY_MODEL, few)
        row["cue"] = cue_of[str(cluster.get("cluster_id"))]
        row["book"] = str((cluster.get("source_books") or ["?"])[0])[:70]
        rows.append(row)
        print(f"  [{i}/{len(run_set)}] {row['cluster_id']:>18} size={row.get('size')} "
              f"route={row.get('route')} {(row.get('name') or (row.get('errors') or [''])[0])[:48]}", flush=True)

    control_rows: list[dict] = []
    for cluster in control_clusters:
        row = _re_read(cluster, segments, VERIFY_MODEL, few)
        row["kind"] = "control"
        control_rows.append(row)
        print(f"  [control] {str(row['cluster_id']):>18} route={row.get('route')}", flush=True)

    answered: list[dict] = [r for r in rows if r.get("route") in ("FB", "NULL")]
    fbs: int = sum(1 for r in answered if r["route"] == "FB")
    rate: float | None = (100.0 * fbs / len(answered)) if answered else None
    ctrl_answered: list[dict] = [r for r in control_rows if r.get("route") in ("FB", "NULL")]
    ctrl_fb: int = sum(1 for r in ctrl_answered if r["route"] == "FB")

    def cell(cue: bool) -> dict:
        """The 2x2 half of the reading: how the cue splits the false NULLs."""
        sub = [r for r in answered if bool(r.get("cue")) is cue]
        return {"n": len(sub), "false_nulls": sum(1 for r in sub if r["route"] == "FB"),
                "rate_pct": round(100.0 * sum(1 for r in sub if r["route"] == "FB") / len(sub), 1) if sub else None}

    #: THE SAMPLE IS NOT PROPORTIONAL, AND THE COEFFICIENT MUST SAY SO. `_draw` puts a floor of 5 under every
    #: (size band x cue) cell, so a cell holding 1.4% of the population can hold 10% of the sample. A raw mean
    #: over the sample would then report the corpus through the rare cell's weight — a number that is neither
    #: the sample's nor the population's. So the rate the sweep is priced on is WEIGHTED BACK to the population
    #: by each cell's own count, and both readings are printed so the difference is visible rather than assumed.
    pop_cells: dict[tuple[str, bool], int] = Counter(
        (_band(int(c.get("size") or 0)), bool(cue_of[str(c.get("cluster_id"))])) for c in nulls)
    per_cell: list[dict] = []
    weight_sum: int = 0
    weighted_fbs: float = 0.0
    for key in sorted(pop_cells, key=lambda k: (k[0], k[1])):
        sub = [r for r in answered if (_band(int(r.get("size") or 0)), bool(r.get("cue"))) == key]
        fb = sum(1 for r in sub if r["route"] == "FB")
        per_cell.append({"band": key[0], "cue": key[1], "population": pop_cells[key],
                         "sampled": len(sub), "false_nulls": fb,
                         "rate_pct": round(100.0 * fb / len(sub), 1) if sub else None})
        if sub:
            weight_sum += pop_cells[key]
            weighted_fbs += pop_cells[key] * (fb / len(sub))
    weighted: float | None = round(100.0 * weighted_fbs / weight_sum, 1) if weight_sum else None

    receipt.update({
        "rows": rows, "controls": control_rows,
        "reading": {
            "re_read": len(rows), "answered": len(answered),
            "unanswered_transport": len(rows) - len(answered),
            "false_nulls": fbs,
            "false_null_rate_pct": round(rate, 1) if rate is not None else None,
            "false_null_rate_population_weighted_pct": weighted,
            "per_cell": per_cell,
            "cue_absent": cell(False), "cue_present": cell(True),
            "control_re_read": len(control_rows), "control_answered": len(ctrl_answered),
            "control_still_FB": ctrl_fb,
            "control_pass_pct": round(100.0 * ctrl_fb / len(ctrl_answered), 1) if ctrl_answered else None,
        },
        "limits": [
            "a false NULL is a re-read that produced an FB; it does NOT prove the FB is good, only that a "
            "second family found one where the generator found none (the FB is not verified here)",
            "temp 0.0 makes the re-read repeatable on THIS engine build; it does not make a different family's "
            "answer stable across engine upgrades",
            "the sample is 200 of the population; the rate carries roughly +/-3 points at 10% (D-3295: this "
            "is a coefficient, not a census)",
            "the control arm bounds a DEAD second family, not an eager one: a family B that extracts from "
            "anything would pass the control and inflate the rate — read the two numbers together",
        ],
    })
    receipt["reading"].update(_sensitivity(receipt["reading"]))
    out = ROOT / "governance" / "evidence" / "bug1343_null_sample.json"
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rd: dict = receipt["reading"]
    print(f"\nfalse-NULL rate   {rd['false_null_rate_pct']}%  ({rd['false_nulls']} of {rd['answered']} answered; "
          f"{rd['unanswered_transport']} transport failures excluded)")
    print(f"  weighted back to the population: {rd['false_null_rate_population_weighted_pct']}%  "
          f"(the sweep is priced on THIS number — the sample over-weights rare cue cells by design)")
    print(f"cue ABSENT        {rd['cue_absent']['rate_pct']}%  (n={rd['cue_absent']['n']})")
    print(f"cue PRESENT       {rd['cue_present']['rate_pct']}%  (n={rd['cue_present']['n']})")
    print(f"CORRECTED         {rd['implied_false_null_rate_pct']}% implied true rate = raw / the control arm's own "
          f"sensitivity ({rd['second_family_sensitivity_pct']}%) — a LOWER bound")
    print(f"control           {rd['control_pass_pct']}% still extracted ({rd['control_still_FB']} of "
          f"{rd['control_answered']}) — the guard against a dead second family")
    print(f"→ {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
