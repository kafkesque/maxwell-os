#!/usr/bin/env python3
"""check_s0_provenance_stamp.py — T-396: the S0 provenance stamp is READ, or it is measured as decoration.

WHY THIS RAIL EXISTS (T-396 / BUG-1476 / BUG-1477 / D-3487). BUG-1476 is the defect of a fact nobody reads:
the .md has recorded `source_path` for a year while every downstream reader resolved "a sibling by filename
stem" instead, so a GUESS and a FACT were indistinguishable in the census, the S4 gate and every audit.
BUG-1477 is its twin: nothing recorded whether a text layer was the author's or a machine transcription, so 19
OCR books were served as CLEAN/CLEAN_MINOR with no caveat anywhere in the chain.

The writer landed at d0f97b89 (pipeline/source_provenance.py + the S0 write). A writer with no reader is
decoration, which is why T-396 stays OPEN — D-3273: a verdict may not claim more than its instrument measures.
This rail is the instrument for that claim. It measures THREE of T-396's four clauses and DECLARES the fourth
out of scope (clause 4 requires CONVERTING a book, and a read-only rail must never convert: its evidence is
T-398's, not this file's).

  1. every container row carries source_container_path + source_container_sha256 + text_layer, and the sha256
     is a 64-hex content digest (with --verify-bytes it is RECOMPUTED from the container on disk)
  2. a non-.pdf container is never labelled NATIVE or OCR — the probe cannot read it, so the label would be an
     assumption wearing a measurement's clothes (an .epub stamping NATIVE is BUG-1477 itself)
  3. the three readers CONSUME the stamp, checked as landmarks in their source text

GREEN means the population is stamped and read, MEASURED. A FAULT means some row is stampless or mis-stamped,
or a reader stopped reading — and the honest current state IS a fault: 0 of 592 container rows are stamped,
because every one was converted before the writer existed. The stamps arrive with T-398's re-conversion;
this rail makes their arrival visible instead of assumed. NEVER edit this declaration to accept the gap.

Exit: 0 = stamped and read, measured | 1 = FAULT (a row lacks a valid stamp, or a reader stopped reading)
      | 2 = FATAL (the checkpoint or this declaration is unreadable — an unreadable ledger falsifies nothing).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import yaml  # noqa: E402

CONFIG_REL = "config/s0_provenance.yaml"
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


class Fatal(Exception):
    """The checkpoint or the declaration is unreadable. Never a fault: an unreadable ledger proves nothing."""


def load_config(path: Path) -> dict:
    """The declaration, refused rather than defaulted when any limb is missing (C12: no value without a home)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    for key in ("checkpoint_attr", "container_formats_excluded", "required_fields", "text_layer_vocabulary",
                "probe_suffixes", "measured_layers", "code", "max_faults_printed"):
        if key not in doc:
            raise Fatal(f"{path}#{key} is not declared — a stamp check with no declared shape is unfalsifiable (T-396)")
    for key in ("container_formats_excluded", "required_fields", "text_layer_vocabulary", "probe_suffixes",
                "measured_layers"):
        if not isinstance(doc[key], list) or not doc[key]:
            raise Fatal(f"{path}#{key} is not a non-empty list")
    if not isinstance(doc["code"], dict) or not doc["code"]:
        raise Fatal(f"{path}#code declares no reader landmarks — clause 3 would be unchecked")
    if not isinstance(doc["checkpoint_attr"], str) or not doc["checkpoint_attr"]:
        raise Fatal(f"{path}#checkpoint_attr is not a non-empty string")
    return doc


def resolve_checkpoint(attr: str) -> Path:
    """The name is resolved through pipeline_paths so the run-scoped path has ONE home (C12 / BUG-500 class)."""
    from pipeline import pipeline_paths

    path = getattr(pipeline_paths, attr, None)
    if path is None:
        raise Fatal(f"checkpoint_attr {attr!r} is not defined by pipeline.pipeline_paths")
    return Path(path)


def _norm_format(value: object) -> str:
    """`.PDF` and `pdf` are one format. A format this file cannot normalise is reported as-is, never dropped."""
    return str(value or "").strip().lower().lstrip(".")


def read_checkpoint(path: Path, cfg: dict) -> tuple[list[dict], dict]:
    """(container rows, counts). Every row is counted; only container rows are the population."""
    excluded = {_norm_format(f) for f in cfg["container_formats_excluded"]}
    rows: list[dict] = []
    total = 0
    try:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise Fatal(f"{path} has a non-JSON line (line {total + 1}): {exc}") from exc
                total += 1
                if _norm_format(rec.get("format")) in excluded:
                    continue
                rows.append(rec)
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    counts = {"checkpoint": str(path), "total_rows": total, "container_rows": len(rows),
              "excluded_rows": total - len(rows)}
    return rows, counts


def check_rows(rows: list[dict], cfg: dict, verify_bytes: bool = False) -> tuple[dict, list[str]]:
    """(counts, faults). Counts are returned even when it faults, so a red run states its own population."""
    required = list(cfg["required_fields"])
    vocab = set(cfg["text_layer_vocabulary"])
    measured = set(cfg["measured_layers"])
    probe_suffixes = {str(s).lower() for s in cfg["probe_suffixes"]}
    faults: list[str] = []
    stamped = 0
    verified = 0

    for rec in rows:
        label = str(rec.get("source_file") or rec.get("output_path") or "<no name>")
        missing = [f for f in required if not rec.get(f)]
        if missing:
            faults.append(f"row lacks {missing}: {label}")
            continue
        stamped += 1

        sha = str(rec["source_container_sha256"])
        if not SHA256_HEX.match(sha):
            faults.append(f"source_container_sha256 is not a 64-hex digest ({sha[:16]!r}): {label}")

        layer = str(rec["text_layer"])
        if layer not in vocab:
            faults.append(f"text_layer={layer!r} outside {sorted(vocab)}: {label}")
        suffix = Path(str(rec["source_container_path"])).suffix.lower()
        if suffix not in probe_suffixes and layer in measured:
            faults.append(
                f"text_layer={layer!r} on a {suffix or '<no suffix>'} container the probe cannot read "
                f"(must be UNPROBED — D-3487 fail-closed): {label}"
            )

        if verify_bytes:
            from pipeline.source_provenance import container_sha256

            container = Path(str(rec["source_container_path"]))
            if not container.is_file():
                faults.append(f"stamped container is GONE ({container}): {label}")
            else:
                actual = container_sha256(container)
                verified += 1
                if actual != sha:
                    faults.append(f"stamped sha256 does not match the container's bytes (stamp {sha[:12]}, "
                                  f"disk {actual[:12]}): {label}")

    counts = {"stamped": stamped, "stampless": sum(1 for r in rows if not all(r.get(f) for f in required)),
              "bytes_verified": verified}
    return counts, faults


def check_readers(cfg: dict, root: Path) -> tuple[int, list[str]]:
    """Clause 3 as landmarks: a reader that stops importing the single door is caught HERE, not by luck."""
    checked = 0
    faults: list[str] = []
    for rel, landmarks in cfg["code"].items():
        path = root / rel
        if not path.is_file():
            faults.append(f"declared reader is MISSING: {rel}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            faults.append(f"declared reader is unreadable ({rel}): {exc}")
            continue
        checked += 1
        for landmark in landmarks:
            if str(landmark) not in text:
                faults.append(f"reader {rel} no longer carries {landmark!r} — the stamp is not being READ")
    return checked, faults


def _describe(counts: dict, readers: int) -> str:
    return (
        f"checkpoint `{counts['checkpoint']}` ({counts['total_rows']} rows, {counts['excluded_rows']} .md "
        f"passthrough excluded) | container rows {counts['container_rows']} | stamped {counts['stamped']} | "
        f"stampless {counts['stampless']} | bytes verified {counts['bytes_verified']} | readers checked {readers}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no live read")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    parser.add_argument("--verify-bytes", action="store_true",
                        help="recompute each stamped container's sha256 (reads the source library; opt-in)")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        cfg = load_config(Path(args.config))
        checkpoint = resolve_checkpoint(str(cfg["checkpoint_attr"]))
        rows, counts = read_checkpoint(checkpoint, cfg)
        row_counts, faults = check_rows(rows, cfg, verify_bytes=args.verify_bytes)
        readers, reader_faults = check_readers(cfg, REPO)
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_s0_provenance_stamp): {exc}")
        return 2
    counts.update(row_counts)
    faults.extend(reader_faults)
    if faults:
        shown = faults[: int(cfg["max_faults_printed"])]
        print("FAIL s0 provenance stamp (T-396): the stamp is not read by the whole chain — it is decoration:")
        for fault in shown:
            print("  - " + fault)
        if len(faults) > len(shown):
            print(f"  ... and {len(faults) - len(shown)} more fault(s)")
        print(f"  measured: {_describe(counts, readers)}")
        return 1
    print(f"ok s0 provenance stamp (T-396): every container row is stamped and every reader reads it, measured — "
          f"{_describe(counts, readers)}")
    return 0


# ——— known-answer controls ———


def _cfg(**over: object) -> dict:
    base = {
        "checkpoint_attr": "STAGE0_CHECKPOINT",
        "container_formats_excluded": ["md"],
        "required_fields": ["source_container_path", "source_container_sha256", "text_layer"],
        "text_layer_vocabulary": ["NATIVE", "OCR", "NO_TEXT_LAYER", "UNPROBED", "PROBE_ERROR"],
        "probe_suffixes": [".pdf"],
        "measured_layers": ["NATIVE", "OCR", "NO_TEXT_LAYER"],
        "code": {"x.py": ["landmark"]},
        "max_faults_printed": 5,
    }
    base.update(over)
    return base


def _row(**over: object) -> dict:
    row = {
        "source_file": "Book.pdf",
        "format": ".pdf",
        "source_container_path": "/tmp/Book.pdf",
        "source_container_sha256": "a" * 64,
        "text_layer": "NATIVE",
    }
    row.update(over)
    return row


def selftest() -> int:
    import tempfile

    failures: list[str] = []

    def check(name: str, cond: bool, note: str = "") -> None:
        if not cond:
            failures.append(f"{name} FAILED {note}")
    # 1. a fully stamped population is GREEN
    _c, faults = check_rows([_row(), _row(source_file="B.pdf", text_layer="OCR")], _cfg())
    check("stamped population is green", not faults, str(faults))

    # 2. a stampless row is a FAULT
    _c, faults = check_rows([_row(source_container_sha256="")], _cfg())
    check("stampless row is a fault", any("lacks" in f for f in faults), str(faults))
    check("counts state the stampless population", _c["stampless"] == 1, str(_c))

    # 3. an .epub labelled NATIVE is a FAULT — the probe cannot read it (BUG-1477's own shape)
    _c, faults = check_rows(
        [_row(source_container_path="/tmp/Book.epub", text_layer="NATIVE")], _cfg()
    )
    check("epub stamped NATIVE is a fault", any("cannot read" in f for f in faults), str(faults))

    # 4. the same .epub stamped UNPROBED is CORRECT (fail-closed, not a fault)
    _c, faults = check_rows(
        [_row(source_container_path="/tmp/Book.epub", text_layer="UNPROBED")], _cfg()
    )
    check("epub stamped UNPROBED is green", not faults, str(faults))

    # 5. a sha that is not 64 hex is a FAULT
    _c, faults = check_rows([_row(source_container_sha256="deadbeef")], _cfg())
    check("short sha is a fault", any("64-hex" in f for f in faults), str(faults))

    # 6. a text_layer outside the vocabulary is a FAULT
    _c, faults = check_rows([_row(text_layer="MAYBE")], _cfg())
    check("unknown layer is a fault", any("outside" in f for f in faults), str(faults))

    # 7. a reader that lost its landmark is a FAULT; a missing reader file is a FAULT
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "x.py").write_text("landmark\n", encoding="utf-8")
        checked, rfaults = check_readers(_cfg(), root)
        check("reader landmark present is green", checked == 1 and not rfaults, str(rfaults))
        (root / "x.py").write_text("nothing here\n", encoding="utf-8")
        _c2, rfaults = check_readers(_cfg(), root)
        check("lost landmark is a fault", any("no longer carries" in f for f in rfaults), str(rfaults))
        _c2, rfaults = check_readers(_cfg(code={"absent.py": ["x"]}), root)
        check("missing reader is a fault", any("MISSING" in f for f in rfaults), str(rfaults))

    # 8. a config missing a limb is FATAL; an unreadable checkpoint is FATAL
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "cfg.yaml"
        p.write_text("checkpoint_attr: X\ncontainer_formats_excluded: [md]\n", encoding="utf-8")
        try:
            load_config(p)
            check("config missing limbs is Fatal", False, "no Fatal raised")
        except Fatal:
            check("config missing limbs is Fatal", True)
        try:
            read_checkpoint(Path(tmp) / "absent.jsonl", _cfg())
            check("missing checkpoint is Fatal", False, "no Fatal raised")
        except Fatal:
            check("missing checkpoint is Fatal", True)

    # 9. a .md row is EXCLUDED from the population, and a non-JSON line is FATAL
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "ckpt.jsonl"
        p.write_text(
            json.dumps(_row(format="md", source_container_sha256="", text_layer="")) + "\n"
            + json.dumps(_row()) + "\n",
            encoding="utf-8",
        )
        rows, counts = read_checkpoint(p, _cfg())
        check(".md row is excluded", counts["container_rows"] == 1, str(counts))
        bad = Path(tmp) / "bad.jsonl"
        bad.write_text("{not json}\n", encoding="utf-8")
        try:
            read_checkpoint(bad, _cfg())
            check("malformed line is Fatal", False, "no Fatal raised")
        except Fatal:
            check("malformed line is Fatal", True)

    if failures:
        print("SELFTEST FAILED:")
        for f in failures:
            print("  - " + f)
        return 1
    print(
        "selftest ok (check_s0_provenance_stamp): 13 controls held — stamped population green; stampless, "
        "short sha, unknown layer, epub-as-NATIVE, lost landmark and missing reader each fault; epub-as-UNPROBED "
        "green; .md excluded; missing limbs, missing checkpoint and malformed line each fatal"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
