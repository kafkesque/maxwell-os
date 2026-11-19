#!/usr/bin/env python3
"""scripts/derive_anchor2_authority_sheet.py — BUG-677 / D-3578: derive the AUTHORITY-ALIGNED ANCHOR-2 referee.

WHY. ANCHOR-2 is the 60-row human referee the discipline and domains kappa is measured against, and it carried
the 2026-10-07 verdicts while the owner's LATER adjudication (D-2874/D-2875/D-2876 + the 2026-10-08 review
sheet) lived only in the frozen ruler. BUG-677 measured what that cost: 45/60 rows disagreed on domains and
31/60 on discipline, so the kappa ranked the pipeline against labels the owner had already corrected, and the
per-row repair queue would have instructed the pipeline to adopt SUPERSEDED labels. The owner answered the one
open question on 2026-11-19 — the frozen ruler IS the authority — so the reconciliation is now a data transform.

WHAT IT DOES, AND WHAT IT REFUSES TO DO. It writes a DERIVED, authority-aligned copy of the sheet plus a
re-minted key beside the originals, and it MEASURES the sheet-vs-ruler divergence instead of hiding it. The
original sheet is immutable provenance (it is the independent-pass signal, and rewriting it would destroy the
only record that two truths existed); the frozen ruler is a value this script never asserts about itself, so the
owner's sheet stays the generator of the human side (D-2898: a label is never minted by a script).

THREE READS, NOT ONE, so a "clean" result cannot be produced by an accident of matching (D-3273):
  1. the JOIN — 60 rows resolve positionally to their anchor item id, and a row whose item is absent from the
     ruler is classified by its DECLARED disposition (noise_drop / abstention / cap-drop), never by a default;
  2. the DIVERGENCE — per axis, how many rows the sheet and the ruler disagree on BEFORE alignment. This is the
     annotation-reliability ceiling, and it is published, because it is the number that says how much a kappa
     measured against the old sheet was measuring the sheet.
  3. the ABSENCE — an item missing from the authority with NO declared disposition is counted against a
     SHRINK-ONLY ceiling (D-3551 zero-slack). Both directions fire: a new hole is a fault, and a ceiling that no
     longer equals the measurement is a fault too, so paying the debt is the only way the number falls.

All paths, the join rule, the aligned axes and the ceiling load from `config/anchor2_authority.yaml` (C12); this
file hardcodes no path and no count. Deterministic, LLM-free (R5 not implicated: a data transform, not
generation). Writes are `pipeline.io_guard.safe_write` — atomic, fsync'd, shrink-guarded (C6).

USAGE
  python3 scripts/derive_anchor2_authority_sheet.py --derive    # write sheet + key + report (preview-print)
  python3 scripts/derive_anchor2_authority_sheet.py --check     # re-derive in memory and compare to disk; exit 1 on drift
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.io_guard import safe_write  # noqa: E402  (C6: the ONE atomic writer)

WRITER = "scripts/derive_anchor2_authority_sheet.py"
CONFIG = ROOT / "config" / "anchor2_authority.yaml"

#: Column POSITIONS of the blind sheet. They are positions, not names: the sheet's trailing columns are unnamed,
#: and a name-keyed reader would silently collapse them (measured: three empty header cells).
COL_ROW, COL_FB_ID, COL_NAME, COL_DEFINITION = 0, 1, 2, 3
COL_DISCIPLINE, COL_DOMAINS, COL_CONTENT_TYPE, COL_DISPOSITION = 4, 5, 6, 7
#: The two columns this derivation APPENDS, so a reader can tell an aligned cell from an original one.
COL_AUTHORITY_ITEM, COL_AUTHORITY_BASIS = 11, 12

#: The declared basis vocabulary. A row's basis says WHY its human side is what it is, and nothing else may
#: appear in that column: a verdict that cannot name its basis is an inference wearing a measurement's name.
BASIS_RULER = "ruler"
BASIS_RULER_ABSTENTION = "ruler_abstention"
BASIS_NOISE_DROP = "noise_drop"
BASIS_UNDECLARED = "undeclared_absence"
BASIS_FOLDED = "ruler_folded"


def load_config() -> dict:
    """Return the declared alignment contract, failing closed on an absent or unparseable file (C16)."""
    if not CONFIG.exists():
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): {CONFIG.relative_to(ROOT)} is absent - the alignment has no "
                         "declared subject (paths, join rule, axes, ceiling) and must not be guessed (C12/C16)")
    data = yaml.safe_load(CONFIG.read_text(encoding="utf-8")) or {}
    for key in ("inputs", "outputs", "join", "undeclared_absence"):
        if key not in data:
            raise SystemExit(f"FAIL-CLOSED ({WRITER}): config declares no `{key}` block - refusing to derive "
                             "against a contract that does not name it")
    return data


def sha256_of(path: Path) -> str:
    """Return the full sha256 of a file's bytes; raise rather than answer UNKNOWN about the question asked."""
    if not path.exists():
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): {path.relative_to(ROOT)} is absent - an artifact this "
                         "derivation names cannot be hashed, and a freeze claim over nothing is not a freeze")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_sheet(path: Path) -> tuple[list[str], list[list[str]]]:
    """Read the blind sheet POSITIONALLY (header + data rows), preserving every column exactly as found."""
    with path.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): {path.name} is EMPTY - there is no referee to align")
    return rows[0], rows[1:]


def read_ruler(path: Path) -> dict[str, dict]:
    """Return the frozen ruler keyed by item id; the authority is read, never paraphrased."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc.get("rows") or []
    if not rows:
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): the ruler at {path.name} carries no rows - an empty authority "
                         "would align every row to nothing, which reads as agreement")
    return {str(r["item_id"]): r for r in rows}


def item_for_row(row_no: int, join: dict) -> str:
    """Return the anchor item id a sheet row POSITIONS to, with the declared exceptions applied."""
    exceptions = {int(k): str(v) for k, v in (join.get("exceptions") or {}).items()}
    if row_no in exceptions:
        return exceptions[row_no]
    prefix = str(join["item_prefix"])
    width = int(join["item_width"])
    return f"{prefix}{row_no + int(join['row_to_item_offset']):0{width}d}"


def tokens(cell: str) -> set[str]:
    """Return the comparable token set of one label cell (case/space folding only, never an alias rewrite)."""
    return {t.strip().lower() for t in (cell or "").split(",") if t.strip()}


def ordered_domains(ruler_row: dict) -> str:
    """Return the ruler's domains as the sheet spells them: primary first, then the declared order."""
    doms = [str(d) for d in (ruler_row.get("domains") or [])]
    primary = str(ruler_row.get("primary_domain") or "")
    if primary and primary in doms:
        doms = [primary] + [d for d in doms if d != primary]
    return ", ".join(doms)


def dispositions(cfg: dict) -> dict[str, str]:
    """Return item id -> declared disposition, read from the ONE register that owns it (never restated)."""
    doc = yaml.safe_load((ROOT / str(cfg["inputs"]["dispositions"])).read_text(encoding="utf-8")) or {}
    out: dict[str, str] = {}
    for item in doc.get("noise_drop_excluded") or []:
        out[str(item)] = BASIS_NOISE_DROP
    for item in doc.get("discipline_abstention") or []:
        out.setdefault(str(item), BASIS_RULER_ABSTENTION)
    for item in (doc.get("declared_cap_drops") or {}):
        out.setdefault(str(item), "declared_cap_drop")
    return out


def align(cfg: dict) -> dict:
    """Derive the aligned sheet rows, the re-minted key and the divergence report — as VALUES, writing nothing."""
    sheet_path = ROOT / str(cfg["inputs"]["sheet_source"])
    header, rows = read_sheet(sheet_path)
    ruler = read_ruler(ROOT / str(cfg["inputs"]["ruler"]))
    key_doc = json.loads((ROOT / str(cfg["inputs"]["key_source"])).read_text(encoding="utf-8"))
    pipeline_key = key_doc.get("key") or {}
    declared = dispositions(cfg)
    join = cfg["join"]
    fold = {str(k): str(v) for k, v in (join.get("folded_items") or {}).items()}
    folded_decision = str(join.get("folded_decision") or "")
    folded_rows: list[dict] = []
    axes = [str(a) for a in (join.get("axes_aligned") or [])]

    out_header = list(header) + ["authority_item_id", "authority_basis"]
    out_rows: list[list[str]] = []
    changes: list[dict] = []
    divergence = {"discipline": 0, "domains": 0}
    basis_counts: dict[str, int] = {}
    undeclared: list[dict] = []
    unkeyed: list[int] = []

    for raw in rows:
        if not raw or not str(raw[COL_ROW]).strip():
            continue
        if len(raw) < COL_AUTHORITY_ITEM:
            raw = raw + [""] * (COL_AUTHORITY_ITEM - len(raw))
        row_no = int(str(raw[COL_ROW]).strip())
        item = item_for_row(row_no, join)
        cfg_name = item
        aligned = list(raw[:COL_AUTHORITY_ITEM])
        ruler_row = ruler.get(item)
        if ruler_row is None and item in fold:
            # D-2701: a stripped duplicate carries its authority under the SURVIVING id. The fold is verified by
            # NAME here, because a fold that lands on an unrelated row would align a principle to a stranger and
            # would read as agreement (D-3273).
            target = fold[item]
            target_row = ruler.get(target)
            sheet_name = tokens(str(aligned[COL_NAME]))
            target_name = tokens(str((target_row or {}).get("name") or ""))
            joined = " ".join(sorted(sheet_name))
            joined_target = " ".join(sorted(target_name))
            if target_row is None or not (joined.startswith(joined_target) or joined_target.startswith(joined)):
                raise SystemExit(f"FAIL-CLOSED ({WRITER}): row {row_no} declares a fold {item} -> {target} that "
                                 f"does not resolve to a matching name in the ruler - refusing to align a folded "
                                 f"item to a row that describes something else ({folded_decision})")
            ruler_row = target_row
            item = target
            basis = BASIS_FOLDED
            folded_rows.append({"row": row_no, "from": str(cfg_name), "to": target,
                                "decision": folded_decision, "name_verified": True})
        elif ruler_row is not None:
            basis = BASIS_RULER
            new_disc = str(ruler_row.get("discipline") or "")
            new_doms = ordered_domains(ruler_row)
            if not new_disc:
                basis = BASIS_RULER_ABSTENTION
        elif declared.get(item) == BASIS_NOISE_DROP:
            basis = BASIS_NOISE_DROP
            new_disc, new_doms = "", ""
        elif item in declared:
            basis = declared[item]
            new_disc, new_doms = str(aligned[COL_DISCIPLINE]), str(aligned[COL_DOMAINS])
        else:
            basis = BASIS_UNDECLARED
            new_disc, new_doms = str(aligned[COL_DISCIPLINE]), str(aligned[COL_DOMAINS])
            undeclared.append({"row": row_no, "item_id": item, "name": aligned[COL_NAME]})

        old_disc, old_doms = str(aligned[COL_DISCIPLINE]), str(aligned[COL_DOMAINS])
        if "discipline" in axes and tokens(old_disc) != tokens(new_disc):
            divergence["discipline"] += 1
        if "domains" in axes and tokens(old_doms) != tokens(new_doms):
            divergence["domains"] += 1
        if (old_disc, old_doms) != (new_disc, new_doms):
            changes.append({"row": row_no, "item_id": item, "basis": basis,
                            "discipline": {"before": old_disc, "after": new_disc},
                            "domains": {"before": old_doms, "after": new_doms}})
        if "discipline" in axes:
            aligned[COL_DISCIPLINE] = new_disc
        if "domains" in axes:
            aligned[COL_DOMAINS] = new_doms
        aligned += [item, basis]
        out_rows.append(aligned)
        basis_counts[basis] = basis_counts.get(basis, 0) + 1

        fb_id = str(raw[COL_FB_ID]).strip()
        if fb_id not in pipeline_key:
            unkeyed.append(row_no)

    key_rows = {}
    for row in out_rows:
        fb_id = str(row[COL_FB_ID]).strip()
        if fb_id in pipeline_key:
            src = pipeline_key[fb_id]
            key_rows[fb_id] = {
                "row": int(str(row[COL_ROW]).strip()),
                "stratum": src.get("stratum"),
                "max_contra": src.get("max_contra"),
                "name": str(row[COL_NAME]),
                "pipeline_discipline": src.get("pipeline_discipline"),
                "pipeline_domains": src.get("pipeline_domains"),
                "pipeline_content_type": src.get("pipeline_content_type"),
                "authority_item_id": str(row[COL_AUTHORITY_ITEM]),
            }
    new_key = {
        "schema_version": "1.0",
        "n": len(key_rows),
        "menu_hash": key_doc.get("menu_hash"),
        "r5_hash": key_doc.get("r5_hash"),
        "contra_n": key_doc.get("contra_n"),
        "clean_n": key_doc.get("clean_n"),
        "answer_space_hash": key_doc.get("answer_space_hash"),
        "taxonomy_version": key_doc.get("taxonomy_version"),
        "key": dict(sorted(key_rows.items(), key=lambda kv: kv[1]["row"])),
        "_provenance": {
            "schema_version": "1.0",
            "generated_by": WRITER,
            "gen_model": "none",
            "decision": "D-3578",
            "bug": "BUG-677",
            "inputs": {name: str(cfg["inputs"][name]) for name in ("sheet_source", "key_source", "ruler",
                                                                   "dispositions")},
            "freeze": {
                "sheet_source_sha256": sha256_of(sheet_path),
                "key_source_sha256": sha256_of(ROOT / str(cfg["inputs"]["key_source"])),
                "ruler_sha256": sha256_of(ROOT / str(cfg["inputs"]["ruler"])),
                "immutable_sheet_sha256": sha256_of(ROOT / str(cfg["inputs"]["immutable_sheet"])),
            },
            "join": {"kind": "positional", "rule": "row N -> item_prefix + (N + offset), exceptions declared",
                     "exceptions": join.get("exceptions") or {}},
            "axes_aligned": axes,
        },
    }
    report = {
        "schema_version": "1.0",
        "generated_by": WRITER,
        "gen_model": "none",
        "decision": "D-3578",
        "bug": "BUG-677",
        "authority": "governance/DOMAIN_RULER_FROZEN_20261008.json (owner word 2026-11-19: D-2874/75/76 + the "
                     "2026-10-08 sheet)",
        "n_rows": len(out_rows),
        "n_key_rows": len(key_rows),
        "basis_counts": dict(sorted(basis_counts.items())),
        "sheet_vs_ruler_divergence": {
            "what_it_is": "rows whose sheet label differed from the authority BEFORE alignment - the "
                          "annotation-reliability ceiling for any kappa measured against the unaligned sheet",
            "rows_compared": len(out_rows),
            "discipline": divergence["discipline"],
            "domains": divergence["domains"],
        },
        "changes": changes,
        "folded": folded_rows,
        "undeclared_absence": {
            "rows": undeclared,
            "measured": len(undeclared),
            "ceiling": int(cfg["undeclared_absence"]["ceiling"]),
        },
        "unkeyed_rows": unkeyed,
        "freeze": new_key["_provenance"]["freeze"],
    }
    sheet_text = render_sheet(out_header, out_rows)
    return {"sheet_text": sheet_text, "key": new_key, "report": report, "rows": out_rows}


def render_sheet(header: list[str], rows: list[list[str]]) -> str:
    """Render the aligned sheet with the SAME dialect the source uses, so a diff shows cells and not formatting."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def menu_vocab() -> tuple[set[str], set[str]]:
    """Return the v8 discipline and domain canonicals — the closed menus every human label must sit inside."""
    tax = yaml.safe_load((ROOT / "config" / "taxonomy_v8.yaml").read_text(encoding="utf-8"))
    return ({str(d["canonical"]) for d in tax["disciplines"]},
            {str(d["canonical"]) for d in tax["domains"]})


def vocab_faults(rows: list[list[str]]) -> list[str]:
    """Return every aligned label that is outside the v8 menus (blank is legal: an abstention is an absence)."""
    disc_vocab, dom_vocab = menu_vocab()
    faults: list[str] = []
    for row in rows:
        row_no = str(row[COL_ROW]).strip()
        disc = str(row[COL_DISCIPLINE]).strip()
        if disc and disc not in disc_vocab:
            faults.append(f"row {row_no}: discipline '{disc}' is outside the v8 menu")
        for tok in tokens(str(row[COL_DOMAINS])):
            if tok not in dom_vocab:
                faults.append(f"row {row_no}: domain '{tok}' is outside the v8 menu")
    return faults


def derive_main(cfg: dict) -> int:
    """Write the derived sheet, key and report; print the three readings and the freeze."""
    result = align(cfg)
    outputs = cfg["outputs"]
    safe_write(ROOT / str(outputs["sheet"]), result["sheet_text"])
    safe_write(ROOT / str(outputs["key"]), json.dumps(result["key"], indent=2, sort_keys=False) + "\n")
    safe_write(ROOT / str(outputs["report"]), json.dumps(result["report"], indent=2, sort_keys=False) + "\n")
    rep = result["report"]
    print(f"ok ({WRITER}): {rep['n_rows']} row(s) aligned, {rep['n_key_rows']} keyed")
    print(f"   basis: {rep['basis_counts']}")
    div = rep["sheet_vs_ruler_divergence"]
    print(f"   sheet-vs-ruler divergence BEFORE alignment: discipline {div['discipline']}/{div['rows_compared']}, "
          f"domains {div['domains']}/{div['rows_compared']}")
    ua = rep["undeclared_absence"]
    print(f"   undeclared absence: {ua['measured']} of ceiling {ua['ceiling']}"
          + ("" if ua["measured"] <= ua["ceiling"] else "  <-- OVER THE CEILING"))
    print(f"   freeze: sheet {rep['freeze']['sheet_source_sha256'][:16]} | ruler "
          f"{rep['freeze']['ruler_sha256'][:16]} | immutable sheet "
          f"{rep['freeze']['immutable_sheet_sha256'][:16]}")
    print(f"   wrote {outputs['sheet']}, {outputs['key']}, {outputs['report']}")
    return 0


def check_main(cfg: dict) -> int:
    """Re-derive in memory and compare with disk — a derived artifact that no longer reproduces is a false claim."""
    result = align(cfg)
    outputs = cfg["outputs"]
    faults = vocab_faults(result["rows"])
    for name, text in (("sheet", result["sheet_text"]),
                       ("key", json.dumps(result["key"], indent=2, sort_keys=False) + "\n"),
                       ("report", json.dumps(result["report"], indent=2, sort_keys=False) + "\n")):
        path = ROOT / str(outputs[name])
        if not path.exists():
            faults.append(f"derived {name} is ABSENT at {outputs[name]} - run --derive (an artifact a register "
                          "cites but no run produced is the BUG-588 class)")
        elif path.read_text(encoding="utf-8") != text:
            faults.append(f"derived {name} does NOT reproduce at {outputs[name]} - the bytes on disk are not what "
                          "this instrument derives from today's inputs (mint again, or find what moved)")
    ua = result["report"]["undeclared_absence"]
    if ua["measured"] > ua["ceiling"]:
        faults.append(f"undeclared absence {ua['measured']} EXCEEDS the shrink-only ceiling {ua['ceiling']} - a "
                      "row left the authority with no declared disposition")
    if ua["measured"] < ua["ceiling"]:
        faults.append(f"undeclared absence {ua['measured']} is BELOW the ceiling {ua['ceiling']} - the ceiling "
                      "must equal the last measurement (D-3551 zero-slack); lower it in the same act")
    if faults:
        for f in faults:
            print("  FAULT " + f)
        print(f"FAIL ({WRITER}) --check: {len(faults)} fault(s)")
        return 1
    print(f"ok ({WRITER}) --check: {result['report']['n_rows']} row(s), 0 out-of-menu label(s), derived artifacts "
          f"reproduce byte-identically, undeclared absence {ua['measured']} == ceiling {ua['ceiling']}")
    return 0


def main(argv: list[str]) -> int:
    """Parse the two modes; exactly one is required, so a run can never do both and report neither (C16)."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--derive", action="store_true", help="write the aligned sheet, key and divergence report")
    ap.add_argument("--check", action="store_true", help="re-derive in memory, compare to disk, exit 1 on drift")
    args = ap.parse_args(argv[1:])
    if args.derive == args.check:
        raise SystemExit(f"FAIL-CLOSED ({WRITER}): exactly ONE of --derive | --check is required")
    cfg = load_config()
    return derive_main(cfg) if args.derive else check_main(cfg)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
