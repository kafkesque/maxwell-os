#!/usr/bin/env python3
"""ANCHOR-2 per-axis kappa + disagreement/repair queue (R2 annotation vs pipeline labels).

Reads the human-annotated 60-row ANCHOR-2 adjudication sheet (discipline_verdict,
domains_verdict) and the pipeline-label key, then reports chance-corrected agreement
per axis (D-275a: report ERROR RATE / kappa, never "accuracy") plus a per-row repair queue.

Deterministic measurement script, no generation. Vocabulary + alias resolution come from
config/taxonomy.yaml (C12: no hardcoded vocabulary).

Outputs:
  governance/anchor2_kappa_20260921.json   machine-readable (kappa, per-row verdicts, queue)
  governance/anchor2_kappa_20260921.md     human-readable summary + repair queue

Usage:
  python3 scripts/anchor2_kappa.py            # write artifacts
  python3 scripts/anchor2_kappa.py --check    # exit 1 if any human label is out-of-vocabulary
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.anchor_menu_guard import assert_referee_menu_current  # noqa: E402
from pipeline.io_guard import safe_write  # noqa: E402  (C6: the ONE atomic writer)

# D-3578 (owner-confirmed 2026-11-19): THE DEFAULT REFEREE IS THE DECLARED AUTHORITY. A bare run measures the
# authority-aligned sheet and key (the frozen ruler + the 2026-10-08 sheet), because leaving the default on the
# pre-alignment pair would make every unflagged invocation answer a question D-3578 has already answered — the
# divergence is measured at discipline 33/60 and domains 47/60, so the two referees are not interchangeable.
# The unaligned pair is still reachable EXPLICITLY (--sheet …20261007.csv --key …20261007.json) for reproducing
# the historical reading. The OUTPUT names moved with the subject for the mirror-image reason: a bare run that kept
# writing anchor2_kappa_v8_20261007.* would overwrite a 2026-10-07 citation with a measurement of DIFFERENT bytes.
SHEET = ROOT / "governance" / "ANCHOR2_BLIND_SHEET_V8_AUTHORITY_20261119.csv"
KEY = ROOT / "governance" / "ANCHOR2_KEY_V8_AUTHORITY_20261119.json"
TAXONOMY = ROOT / "config" / "taxonomy_v8.yaml"
OUT_JSON = ROOT / "governance" / "anchor2_kappa_authority_20261119.json"
OUT_MD = ROOT / "governance" / "anchor2_kappa_authority_20261119.md"
AXES = ("discipline", "domains", "content_type")


def load_vocab() -> tuple[set[str], set[str], dict[str, str]]:
    """Return (disc canonicals, domain canonicals, taxonomy alias, DOMAIN-ONLY alias).

    The owner-approved surface-variant map (D-307) is domain-scoped on purpose: feeding it
    into the shared alias dict also rewrote DISCIPLINE tokens (BUG-325) and depressed the
    discipline kappa for a purely cosmetic reason.
    """
    import yaml

    tax = yaml.safe_load(TAXONOMY.read_text(encoding="utf-8"))
    disc = {d["canonical"] for d in tax["disciplines"]}
    doms = {d["canonical"] for d in tax["domains"]}
    alias: dict[str, str] = {}
    for coll in (tax["disciplines"], tax["domains"]):
        for entry in coll:
            for raw in entry.get("raw") or []:
                alias[raw.strip().lower()] = entry["canonical"]
            alias[entry["canonical"].strip().lower()] = entry["canonical"]
    dom_alias = dict(alias)
    norm_path = ROOT / "config" / "normalization_map.yaml"
    if norm_path.exists():   # owner-approved surface variants (D-307), DOMAIN axis only (BUG-325)
        for raw, canon in (yaml.safe_load(norm_path.read_text(encoding="utf-8")).get("domains") or {}).items():
            dom_alias[str(raw).strip().strip('"').lower()] = canon
    return disc, doms, alias, dom_alias


def norm_token(value: str, alias: dict[str, str]) -> str:
    """Lowercase/strip a single label token and resolve it through the alias map."""
    tok = (value or "").strip().strip('"').strip().lower()
    return alias.get(tok, tok)


def read_sheet(path: Path) -> list[dict]:
    """Read the adjudication sheet; keep raw cells so typos stay auditable."""
    with path.open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))[1:]
    out = []
    for r in rows:
        if not r or not r[0].strip():
            continue
        out.append({
            "row": int(r[0]), "fb_id": r[1].strip(),
            "disc_raw": r[4], "dom_raw": r[5], "ct_raw": r[6],
            "note": (r[7] if len(r) > 7 else "").strip(),
        })
    return out


def cohen_kappa(pairs: list[tuple]) -> dict:
    """Nominal Cohen's kappa over (human, pipeline) pairs; None-labelled pairs excluded."""
    n = len(pairs)
    if n == 0:
        return {"n": 0, "po": None, "pe": None, "kappa": None}
    po = sum(1 for a, b in pairs if a == b) / n
    ca, cb = collections.Counter(a for a, _ in pairs), collections.Counter(b for _, b in pairs)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in set(ca) | set(cb))
    kappa = (po - pe) / (1 - pe) if pe < 1 else None
    return {"n": n, "po": round(po, 4), "pe": round(pe, 4),
            "kappa": round(kappa, 4) if kappa is not None else None,
            "error_rate": round(1 - po, 4), "agrees": sum(1 for a, b in pairs if a == b)}


def domain_metrics(rows: list[dict], dom_vocab: list[str]) -> dict:
    """Micro-binary kappa over the domain vocabulary plus set-level agreement stats."""
    n = len(rows)
    cells = n * len(dom_vocab)
    both = neither = hpos = ppos = 0
    per_domain: dict[str, dict] = {}
    for dom in dom_vocab:
        a = sum(1 for r in rows if dom in r["doms"])
        b = sum(1 for r in rows if dom in r["pipeline_domains"])
        ab = sum(1 for r in rows if dom in r["doms"] and dom in r["pipeline_domains"])
        nn = sum(1 for r in rows if dom not in r["doms"] and dom not in r["pipeline_domains"])
        hpos += a
        ppos += b
        both += ab
        neither += nn
        if a or b:
            po_ = (ab + nn) / n
            ca, cb = a / n, b / n
            pe_ = ca * cb + (1 - ca) * (1 - cb)
            per_domain[dom] = {"human": a, "pipeline": b, "both": ab,
                               "kappa": round((po_ - pe_) / (1 - pe_), 3) if pe_ < 1 else None}
    po_m = (both + neither) / cells
    pe_m = (hpos / cells) * (ppos / cells) + (1 - hpos / cells) * (1 - ppos / cells)
    jac = [len(r["doms"] & r["pipeline_domains"]) / max(1, len(r["doms"] | r["pipeline_domains"]))
           for r in rows]
    return {
        "micro_kappa": round((po_m - pe_m) / (1 - pe_m), 4),
        "micro_po": round(po_m, 4), "micro_pe": round(pe_m, 4),
        "human_positives": hpos, "pipeline_positives": ppos, "both": both,
        "jaccard_micro": round(both / max(1, hpos + ppos - both), 4),
        "mean_jaccard": round(statistics.mean(jac), 4),
        "exact_set_match": sum(1 for r in rows if r["doms"] == r["pipeline_domains"]),
        "active_domains": len(per_domain),
        "macro_kappa_active": round(statistics.mean(v["kappa"] for v in per_domain.values()
                                                    if v["kappa"] is not None), 4),
        "per_domain": dict(sorted(per_domain.items(), key=lambda kv: -kv[1]["human"])),
    }


def referee_freeze(sheet_path: Path, key_path: Path) -> dict:
    """Return the identity of the BYTES this kappa was measured against (BUG-677): the freeze, or a refusal.

    WHY A FREEZE AND NOT A FILENAME. BUG-677's lesson is that a kappa is a claim about a PAIR of artifacts, and a
    filename survives the pair changing underneath it — the 2026-10-07 sheet kept its name while the owner's later
    adjudication made it a superseded referee. So the artifact names the sha256 of what it read, and a reader can
    tell a current measurement from a historical one without opening anything else. When the sheet declares an
    authority (its header carries `authority_item_id`), the AUTHORITY artifact it was aligned to is named and
    hashed too: a kappa measured against an authority-aligned sheet must say WHICH authority.
    """
    import hashlib

    freeze = {"sheet_sha256": hashlib.sha256(sheet_path.read_bytes()).hexdigest(),
              "key_sha256": hashlib.sha256(key_path.read_bytes()).hexdigest(),
              "sheet": "governance/" + sheet_path.name, "key": "governance/" + key_path.name}
    header = next(csv.reader(sheet_path.open(encoding="utf-8")), [])
    if "authority_item_id" in header:
        cfg_path = ROOT / "config" / "anchor2_authority.yaml"
        if not cfg_path.exists():
            raise SystemExit(f"FAIL-CLOSED ({Path(__file__).name}): the sheet declares an authority column but "
                             f"{cfg_path.relative_to(ROOT)} is absent - a kappa cannot name the authority it was "
                             "aligned to (D-3273: refuse rather than infer)")
        import yaml as _yaml

        cfg = _yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        ruler_rel = str((cfg.get("inputs") or {}).get("ruler") or "")
        if not ruler_rel:
            raise SystemExit(f"FAIL-CLOSED ({Path(__file__).name}): {cfg_path.relative_to(ROOT)} names no ruler")
        ruler_path = ROOT / ruler_rel
        freeze["authority"] = ruler_rel
        freeze["authority_sha256"] = hashlib.sha256(ruler_path.read_bytes()).hexdigest()
        report_rel = str((cfg.get("outputs") or {}).get("report") or "")
        if report_rel and (ROOT / report_rel).exists():
            freeze["alignment_report"] = report_rel
    return freeze


def main() -> int:
    """Compute per-axis agreement, write artifacts, print the headline block."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="exit 1 if a human label is out-of-vocabulary")
    #: BUG-677/D-3578: the referee pair is a PARAMETER, so the authority-aligned pair can be measured by the SAME
    #: instrument as the historical one. Defaults are unchanged — an invocation without flags still reads the pair
    #: every earlier kappa read, so this cannot silently re-point an existing citation.
    ap.add_argument("--sheet", help="adjudication sheet (default: the D-3578 AUTHORITY sheet; pass the "
                            "2026-10-07 file explicitly to reproduce the pre-alignment reading)")
    ap.add_argument("--key", help="pipeline label key (default: the D-3578 AUTHORITY key, re-minted against "
                          "the frozen ruler; the 2026-10-07 key is reachable explicitly)")
    ap.add_argument("--out-json", help="report path (default: the 2026-11-19 constant, unchanged)")
    ap.add_argument("--out-md", help="summary path (default: the 2026-11-19 constant, unchanged)")
    args = ap.parse_args()

    sheet_path = Path(args.sheet) if args.sheet else SHEET
    key_path = Path(args.key) if args.key else KEY
    out_json = Path(args.out_json) if args.out_json else OUT_JSON
    out_md = Path(args.out_md) if args.out_md else OUT_MD
    for p in (sheet_path, key_path):
        if not p.exists():
            raise SystemExit(f"FAIL-CLOSED (anchor2_kappa.py): {p} is absent - a kappa over a missing referee is "
                             "not a measurement (C16)")

    disc_vocab, dom_vocab, alias, dom_alias = load_vocab()
    dom_list = sorted(dom_vocab)
    key_doc = json.loads(key_path.read_text(encoding="utf-8"))
    # BUG-650 / D-2839: ANCHOR-2's discipline/domains axis is menu-v8 stamped
    # (KEY re-minted by remint_anchor2_v8.py to the LIVE pins). Refuse kappa unless the
    # referee is menu-current — a stale-menu kappa is CIRCULAR.
    assert_referee_menu_current(key_doc, label=key_path.name, axis="discipline")
    key = key_doc["key"]
    sheet = read_sheet(sheet_path)

    rows, invalid = [], []
    for r in sheet:
        disc = norm_token(r["disc_raw"], alias) or None
        doms = {norm_token(t, dom_alias) for t in r["dom_raw"].split(",") if t.strip().strip('"')}
        ct = norm_token(r["ct_raw"], {})
        p = key[r["fb_id"]]
        rows.append({"row": r["row"], "fb_id": r["fb_id"], "stratum": p["stratum"],
                     "max_contra": p.get("max_contra"), "disc": disc, "doms": doms, "ct": ct,
                     "pipeline_discipline": p["pipeline_discipline"],
                     "pipeline_domains": set(p["pipeline_domains"]),
                     "pipeline_content_type": p["pipeline_content_type"], "note": r["note"],
                     "raw": {"disc": r["disc_raw"], "doms": r["dom_raw"], "ct": r["ct_raw"]}})
        if disc and disc not in disc_vocab and disc not in ("emerging",):
            invalid.append({"row": r["row"], "axis": "discipline", "value": disc})
        for d in sorted(doms):
            if d not in dom_vocab and d not in ("emerging",):
                invalid.append({"row": r["row"], "axis": "domains", "value": d})

    report: dict = {"schema_version": "1.0", "sheet": "governance/" + sheet_path.name,
                    "key": "governance/" + key_path.name, "n_rows": len(rows),
                    # BUG-677/D-3578: a kappa never travels without the identity of the bytes it measured.
                    "referee_freeze": referee_freeze(sheet_path, key_path),
                    "out_of_vocab": invalid, "axes": {}}

    for axis in AXES:
        if axis == "domains":
            met = domain_metrics(rows, dom_list)
            for stratum in ("contra", "clean"):
                sub = [r for r in rows if r["stratum"] == stratum]
                sm = domain_metrics(sub, dom_list)
                met[stratum] = {k: v for k, v in sm.items() if k != "per_domain"}
            report["axes"][axis] = met
            continue
        def pick(r: dict, human: bool, _axis: str = axis) -> str | None:
            """Read one row's value on the current axis (bound now, not at call time — B023)."""
            if human:
                return r["disc"] if _axis == "discipline" else r["ct"]
            return r["pipeline_discipline"] if _axis == "discipline" else r["pipeline_content_type"]
        pairs = [(pick(r, True), pick(r, False)) for r in rows if pick(r, True) is not None]
        met = cohen_kappa(pairs)
        met["pipeline_distinct"] = len({b for _, b in pairs})
        met["human_distinct"] = len({a for a, _ in pairs})
        met["pipeline_marginal"] = dict(collections.Counter(b for _, b in pairs).most_common(8))
        met["human_marginal"] = dict(collections.Counter(a for a, _ in pairs).most_common(8))
        met["confusions"] = [{"human": a, "pipeline": b, "n": c} for (a, b), c in
                             collections.Counter((a, b) for a, b in pairs if a != b).most_common(10)]
        for stratum in ("contra", "clean"):
            sub = [(pick(r, True), pick(r, False)) for r in rows if r["stratum"] == stratum]
            met[stratum] = cohen_kappa([p for p in sub if p[0] is not None])
        report["axes"][axis] = met

    queue = []
    for r in rows:
        issues = []
        if r["disc"] and r["disc"] != r["pipeline_discipline"]:
            issues.append("discipline: human=" + str(r["disc"]) + " pipeline=" + str(r["pipeline_discipline"]))
        if r["doms"] != r["pipeline_domains"]:
            issues.append("domains: human_only=" + str(sorted(r["doms"] - r["pipeline_domains"])) +
                          " pipeline_only=" + str(sorted(r["pipeline_domains"] - r["doms"])))
        if issues:
            queue.append({"row": r["row"], "fb_id": r["fb_id"], "stratum": r["stratum"],
                          "max_contra": r["max_contra"], "issues": issues, "note": r["note"]})
    report["repair_queue"] = {"n": len(queue), "items": queue}

    safe_write(out_json, json.dumps(report, indent=1, ensure_ascii=False))

    a = report["axes"]
    lines = ["# ANCHOR-2 per-axis agreement (60-row R2 adjudication sheet)", "",
             "Sheet: " + report["sheet"] + "  vs  pipeline key: " + report["key"] +
             "  (n=" + str(report["n_rows"]) + ").",
             "D-275a: report chance-corrected agreement and error rate, never 'accuracy'.", "",
             "| axis | n | observed agree | error rate | Cohen kappa | contra kappa | clean kappa |",
             "|---|---|---|---|---|---|---|"]
    for axis in AXES:
        m = a[axis]
        if axis == "domains":
            lines.append("| domains (micro-binary, " + str(len(dom_list)) + " classes) | " +
                         str(report["n_rows"]) + " | " + str(m["micro_po"]) + " | " +
                         str(round(1 - m["micro_po"], 4)) + " | **" + str(m["micro_kappa"]) + "** | " +
                         str(m["contra"]["micro_kappa"]) + " | " + str(m["clean"]["micro_kappa"]) + " |")
        else:
            lines.append("| " + axis + " | " + str(m.get("n")) + " | " + str(m.get("po")) + " | " +
                         str(m.get("error_rate")) + " | **" + str(m.get("kappa")) + "** | " +
                         str(m.get("contra", {}).get("kappa")) + " | " + str(m.get("clean", {}).get("kappa")) + " |")
    d = a["domains"]
    lines += ["", "## Domain set agreement", "",
              "- mean Jaccard per row: **" + str(d["mean_jaccard"]) + "**; exact set match: **" +
              str(d["exact_set_match"]) + "/" + str(report["n_rows"]) + "**",
              "- human positives " + str(d["human_positives"]) + " vs pipeline " + str(d["pipeline_positives"]) +
              " (both " + str(d["both"]) + ")",
              "- macro kappa over " + str(d["active_domains"]) + " active domains: " + str(d["macro_kappa_active"]),
              "", "## Repair queue", "", str(len(queue)) + " rows disagree on at least one axis.", "",
              "| row | stratum | max_contra | issue |", "|---|---|---|---|"]
    for q in queue:
        lines.append("| " + str(q["row"]) + " | " + str(q["stratum"]) + " | " + str(q["max_contra"]) +
                     " | " + "; ".join(q["issues"]).replace("|", "/") + " |")
    if invalid:
        lines += ["", "## Out-of-vocabulary human tokens (normalisation debt)", ""] + \
                 ["- row " + str(i["row"]) + " [" + i["axis"] + "] '" + str(i["value"]) + "'" for i in invalid]
    safe_write(out_md, "\n".join(lines) + "\n")

    print(json.dumps({k: {kk: vv for kk, vv in v.items() if not isinstance(vv, (dict, list))}
                      for k, v in a.items()}, indent=1))
    print("queue=" + str(len(queue)) + " out_of_vocab=" + str(len(invalid)) +
          " wrote " + out_json.name + " + " + out_md.name)
    print("freeze sheet=" + report["referee_freeze"]["sheet_sha256"][:16] + " key=" +
          report["referee_freeze"]["key_sha256"][:16] + (" authority=" +
          report["referee_freeze"]["authority_sha256"][:16] if "authority_sha256" in report["referee_freeze"] else ""))
    return 1 if (args.check and invalid) else 0


if __name__ == "__main__":
    raise SystemExit(main())
