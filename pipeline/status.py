#!/usr/bin/env python3
"""
status.py — Pipeline status dashboard for Maxwell OS v3.0.
============================================================
Authority: CONSTITUTION.md §6 (Startup Sequence)

Displays:
  - Pipeline stage status (which stages have checkpoints)
  - Record counts per stage
  - Database summary
  - Model health (OMLX, Ollama)

Usage:
    python3 pipeline/status.py
    python3 pipeline/status.py --json   # Machine-readable output
"""

import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.omlx_call import check_omlx_health, get_omlx_version
from pipeline.pipeline_paths import (
    BOOKS_DIR,
    CANONICAL_RUN,
    DB_PATH,
    PARQUET_DIR,
    SCHEMA_VERSION,
    SOURCE_EPUB_DIR,
    SOURCE_PDF_DIR,
    STAGE_CHECKPOINTS,
)


def get_ollama_version() -> str | None:
    """Get Ollama server version (D2456: make drift visible).

    Uses /api/version (authoritative server version), falls back to the
    client binary. Returns None if unreachable.
    """
    try:
        import requests
        resp = requests.get("http://localhost:11434/api/version", timeout=5)
        if resp.status_code == 200:
            return resp.json().get("version")
    except Exception:
        pass
    return None


def count_jsonl(path: Path) -> int:
    """Count records in a JSONL checkpoint file."""
    if not path.exists():
        return 0
    count = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                count += 1
    return count


def count_parquet_snapshots() -> int:
    """Count Parquet snapshots."""
    if not PARQUET_DIR.exists():
        return 0
    return len(list(PARQUET_DIR.glob("*.parquet")))


def get_db_stats(db_path: Path) -> dict:
    """Get summary statistics from the SQLite database."""
    stats = {"total_fbs": 0, "pass": 0, "flag": 0, "quarantine": 0,
             "runs": 0, "last_commit": None}
    if not db_path.exists():
        return stats

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row

        # D-2881: pin stats to the canonical run (column-aware for test DBs).
        cols: set[str] = {r[1] for r in conn.execute("PRAGMA table_info(fbs)")}

        # THE INFLOW GAUGE (2026-11-19). Every other number in this file measures what is INSIDE the store and none
        # measures what is GETTING IN, which is why a corpus that had not grown since 2026-09-29 read as entirely
        # healthy: there was no gauge on the door. Deliberately read over the WHOLE table, never through the
        # canonical-run pin below - a reading that can only see the pinned run could never report a second one
        # arriving, which is the one thing it exists to report. No threshold here on purpose: a threshold is a
        # declaration and would need a config home (C12); this is a READING, and a reading with no verdict cannot
        # be wrong.
        if {"pipeline_run_id", "committed_at"} <= cols:
            row = conn.execute(
                "SELECT COUNT(DISTINCT pipeline_run_id) AS runs, MAX(committed_at) AS last FROM fbs"
            ).fetchone()
            if row:
                stats["runs"] = int(row["runs"] or 0)
                stats["last_commit"] = row["last"]
        run_where: str = "WHERE pipeline_run_id = ?" if "pipeline_run_id" in cols else ""
        run_param: tuple = (CANONICAL_RUN,) if run_where else ()

        row = conn.execute(
            f"SELECT COUNT(*) as cnt FROM fbs {run_where}", run_param
        ).fetchone()
        if row:
            stats["total_fbs"] = row["cnt"]

        for status in ["PASS", "FLAG", "QUARANTINE"]:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM fbs WHERE status = ?"
                + (" AND pipeline_run_id = ?" if run_where else ""),
                (status, *run_param),
            ).fetchone()
            if row:
                stats[status.lower()] = row["cnt"]

        conn.close()
    except sqlite3.OperationalError:
        pass

    return stats


def check_ollama_health() -> bool:
    """Check if Ollama is running."""
    try:
        import requests
        resp = requests.get("http://localhost:11434/api/tags", timeout=5)
        return resp.status_code == 200
    except Exception:
        return False


#: The formats a SOURCE book can arrive in. A source is a file a person put on disk; a converted artefact is an
#: .md this pipeline WROTE. They are counted separately and never added together (BUG-1397): MEASURED 2026-11-11,
#: `count_books()` returned 1,709 by summing 1,364 .md OUTPUTS with 345 epub/pdf INPUTS that share one folder, and
#: the dashboard printed that as "Books: 1709 available in books/" - a number whose unit is "files in a folder",
#: which silently answers a question nobody asked and hides the one they did.
SOURCE_FORMATS = (".epub", ".pdf", ".mobi", ".docx", ".doc", ".rtf", ".txt", ".pptx")

#: The reason the corpus-coverage cell reads UNMEASURED rather than a percentage. Printed, not assumed, so the gap
#: is visible where a reader looks for the number (D-3273: absent is not zero, and not-zero is not "probably fine").
COVERAGE_UNMEASURED = ("provenance names in the store do not resolve to conversion records by name, so the share "
                       "of the corpus REPRESENTED in the store cannot be computed from the current registers")

#: THE DOOR'S OWN RECEIPTS (D-3407). One file per act, named by the applier, never by a second convention. The
#: selector is a GLOB on the declared prefix because the applier writes a new file per run (MEASURED 2026-11-11:
#: 12 receipt files, 1,212 rows, 444 `applied`), and a fixed name would read one run and report it as the whole
#: history.
ADMISSION_RECEIPTS_GLOB = "governance/evidence/ADMISSION_APPLIED_*.jsonl"

#: The distance box's geometry, declared once so the renderer and its control cannot disagree about it.
BOX_WIDTH = 78
BOX_LABEL_WIDTH = 10
#: One interior column of gutter, so no word ever ends hard against the border (a reading that touches its own
#: frame looks cut even when it is not - and "looks cut" is what this box was guilty of).
BOX_GUTTER = 1


def _norm_source(name: object) -> str:
    """Normalise a file name for a join ACROSS registers.

    Args:
        name: a path or file name from a conversion record or from a row's provenance cell.

    Returns:
        The lower-cased stem, so `X.epub`, `X.pdf` and `X.md` are one key. The join is by NAME because no
        register carries a shared identity field yet (BUG-1397); a name join is what that absence permits, and
        it is reported as an approximation, never as an identity.
    """
    text = str(name or "").split("/")[-1]
    for ext in (*SOURCE_FORMATS, ".md"):
        if text.lower().endswith(ext):
            return text[: -len(ext)].strip().lower()
    return text.strip().lower()


def _is_source_record(record: dict) -> bool:
    """True when a stage-0 record's INPUT was a SOURCE file rather than an .md this pipeline wrote.

    WHY THIS IS A DIFFERENT QUESTION FROM "did stage 0 run on this work" (BUG-1397, MEASURED 2026-11-11): 940 of
    the 1,365 stage-0 records name an .md as their input, and 809 of the source names on disk have NO record that
    names a source but DO have a record naming their .md - so a join that accepts either calls 809 unconverted
    books converted, which is the same defect as the headline number one layer down: a count whose unit is not the
    unit asked for. The record's own `format` field cannot answer this (it reads 'md' on 940 rows and '.epub' with
    a leading dot on the rest), while the INPUT's extension answers it uniformly.

    Args:
        record: one parsed stage-0 checkpoint record.

    Returns:
        True if the input file name ends in a declared source format.
    """
    return str(record.get("source_file") or "").lower().endswith(SOURCE_FORMATS)


def _wrap(text: str, width: int) -> list[str]:
    """Greedy word-wrap that NEVER DROPS A CHARACTER (BUG-1397).

    WHY THIS EXISTS: the first version of the distance box cut every row at its border (`body[:width]`), so the
    reading "chunks 295079  facts 8217  merged 6592  verified 6591" printed as "... verified 6" - the same defect
    as the bug this box exists to fix, one layer down: a measurement quietly changed to fit its frame. A word
    longer than the width is SPLIT rather than dropped, so the only thing a wrap may move is whitespace.

    Args:
        text: the measurement line to fit.
        width: the maximum line length; must be positive.

    Returns:
        The lines whose concatenation, with whitespace removed, equals `text` with whitespace removed.
    """
    if width < 1:
        raise ValueError("a wrap width must be positive")
    lines: list[str] = []
    current = ""
    for word in str(text).split():
        while len(word) > width:
            if current:
                lines.append(current)
                current = ""
            lines.append(word[:width])
            word = word[width:]
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current = current + " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _box_lines(title: str, rows: list[tuple[str, str]], width: int = BOX_WIDTH,
               label_width: int = BOX_LABEL_WIDTH) -> list[str]:
    """Render a fixed-width box whose every emitted line is EXACTLY `width + 2` characters.

    A dashboard whose border wanders reads as broken, and a broken-looking reading is one a person stops
    trusting. A measurement too long for one line is WRAPPED onto continuation lines that carry the label's
    indentation and not its label, so it still reads as one row and nothing is lost.

    Args:
        title: the title, printed in the top border.
        rows: (label, text) pairs; an empty label means a continuation row.
        width: interior width.
        label_width: the column reserved for the label.

    Returns:
        The box's lines, top border first.
    """
    out = ["┌" + ("─ " + title + " ").ljust(width, "─") + "┐"]
    for label, text in rows:
        for index, segment in enumerate(_wrap(text, width - label_width - BOX_GUTTER)):
            prefix = label.ljust(label_width) if index == 0 else " " * label_width
            out.append("│" + (prefix + segment).ljust(width) + "│")
    out.append("└" + "─" * width + "┘")
    return out


def measure_admission(receipts: "Path | None" = None, root: Path | None = None,
                      configured_roots: "tuple[Path, ...] | None" = None) -> dict:
    """Measure what the INGEST DOOR admitted, from its own receipts rather than from a directory walk (D-3443).

    WHY THE DOOR AND NOT THE DISK. The door's receipts are the only register that says a source was READ, hashed and
    given an artefact target: MEASURED 2026-11-11, 1,212 receipts, 444 `applied`, every applied row carrying
    `source_sha256`, its absolute `source` and its `md_target`. A stage-0 record does NOT carry the source's digest
    (its `sha256` describes the .md it wrote - measured on four records whose source still exists), so the content
    identity lives HERE. Reading it is the difference between a name join and an identity join.

    THE HONEST LIMIT, measured rather than assumed: the door's library is BROADER than the two configured roots
    (230 of the 444 applied sources sit under `source_epub_dir`/`source_pdf_dir`; the rest come from roots this
    stage does not declare), so `under_configured_roots` is reported as a JOIN QUALITY and never as a total.

    Args:
        receipts: a directory or a single receipt file; defaults to the declared receipts home.
        root: the repository root the declared glob is resolved against; defaults to this file's root.
        configured_roots: the library roots the join quality is measured against; defaults to the configured
            epub/pdf roots. Injected so a control can prove the join against a fixture instead of the world.

    Returns:
        Counts by state, the artefact-presence split, and the join quality against the configured roots.
    """
    base = Path(root) if root is not None else Path(__file__).resolve().parent.parent
    #: THE DECLARED GLOB IS RESOLVED AS DECLARED (a relative path under the root), which is what makes the constant
    #: above a PATH rather than a file name restated in two shapes. A caller that names a directory gets that
    #: directory's own receipts; a caller that names a file gets that file - the control fixtures need both.
    given = Path(receipts) if receipts is not None else base
    if given.is_dir() and receipts is None:
        files = sorted(base.glob(ADMISSION_RECEIPTS_GLOB))
    elif given.is_dir():
        files = sorted(given.glob(ADMISSION_RECEIPTS_GLOB.split("/")[-1]))
    else:
        files = [given]
    states: dict[str, int] = {}
    applied: list[dict] = []
    digests: set[str] = set()
    for path in files:
        if not path.is_file():
            continue
        #: STRICT, never `errors="replace"` (C16/BUG-511): a repaired byte can move a name into or out of the
        #: counts below, and this limb's whole job is to count. A receipt that is not UTF-8 is refused BY NAME.
        try:
            receipt_text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise SystemExit(
                f"FAIL-CLOSED (status): admission receipt {path} is not UTF-8 ({exc}); "
                "a repaired byte can move a count (C16/BUG-511)"
            ) from exc
        for line in receipt_text.splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(record, dict) or "state" not in record:
                continue
            state = str(record.get("state") or "(blank)")
            states[state] = states.get(state, 0) + 1
            if str(record.get("source_sha256") or ""):
                digests.add(str(record["source_sha256"]))
            if state == "applied":
                applied.append(record)
    present = 0
    under_roots = 0
    roots = (SOURCE_EPUB_DIR, SOURCE_PDF_DIR) if configured_roots is None else tuple(configured_roots)
    configured = [Path(p).resolve() for p in roots]
    for record in applied:
        target = str(record.get("md_target") or "")
        if target and Path(target).exists():
            present += 1
        source = Path(str(record.get("source") or ""))
        if source and any(str(source.resolve()).startswith(str(c)) for c in configured):
            under_roots += 1
    return {
        "receipt_files": len([p for p in files if p.is_file()]),
        "receipt_rows": sum(states.values()),
        "by_state": dict(sorted(states.items())),
        "admitted": len(applied),
        "admitted_artefact_present": present,
        "admitted_artefact_absent": len(applied) - present,
        "admitted_source_digests": len(digests),
        "admitted_under_configured_roots": under_roots,
    }


def measure_funnel(
    library_roots: tuple[Path, ...] | None = None,
    corpus_dir: Path | None = None,
    checkpoint: Path | None = None,
    db_path: Path | None = None,
    receipts: "Path | None" = None,
) -> dict:
    """Measure the corpus funnel, each stage in its OWN unit against its OWN denominator (T-366, BUG-1397).

    WHY THIS EXISTS. The dashboard's headline number was 1,709 "books": 1,364 .md files this pipeline WROTE plus
    345 epub/pdf files a person supplied, added together because they share a folder. A reader could not tell how
    much of the corpus was converted, how much of it reached the store, or whether either number was even the same
    unit - so the one question a distance-to-production view must answer was unanswerable while the dashboard
    looked complete.

    THE THREE UNITS, never mixed:
      * FILES - what a person sees on disk. The library roots (config/pipeline_config.yaml#source_epub_dir and
        #source_pdf_dir) hold sources; `books_dir` holds the .md artefacts AND, measured 2026-11-11, 445 source
        files kept beside them.
      * NAMES - the only identity any two registers share today (BUG-1397 files the remedy: a conversion record
        should carry the canonical source identity it produced). Every join below is by name and reports its own
        quality rather than pretending the join is an identity.
      * RECORDS - what stage 0 wrote. A record whose input was an .md is a REPROCESS and is NOT evidence that
        the source was converted (`_is_source_record`).

    WHAT REMAINS UNMEASURED, printed rather than guessed: the share of the corpus REPRESENTED in the store.
    A row's provenance names a WORK, a conversion record names a FILE, and a percentage there would be inventing
    the one number this function exists to stop inventing (D-3273).

    Args:
        library_roots: where sources live; defaults to the configured epub/pdf roots.
        corpus_dir: the corpus folder that holds artefacts; defaults to `books_dir`.
        checkpoint: the stage-0 checkpoint; defaults to the configured one.
        db_path: the knowledge store; defaults to the configured path.

    Returns:
        Measured counts keyed by unit, plus the unmeasured cell and its reason.
    """
    roots = (SOURCE_EPUB_DIR, SOURCE_PDF_DIR) if library_roots is None else tuple(library_roots)
    corpus = BOOKS_DIR if corpus_dir is None else Path(corpus_dir)
    ckpt = STAGE_CHECKPOINTS.get(0) if checkpoint is None else Path(checkpoint)
    store_path = DB_PATH if db_path is None else Path(db_path)

    by_format: dict[str, int] = {}
    library_names: set[str] = set()
    library_files = 0
    for root in roots:
        if not Path(root).exists():
            continue
        for path in Path(root).rglob("*"):
            if path.is_file() and path.suffix.lower() in SOURCE_FORMATS:
                library_files += 1
                by_format[path.suffix.lower()] = by_format.get(path.suffix.lower(), 0) + 1
                library_names.add(_norm_source(path.name))

    corpus_names: set[str] = set()
    corpus_source_files = 0
    corpus_md_artefacts = 0
    if corpus.exists():
        for path in corpus.rglob("*"):
            if not path.is_file():
                continue
            suffix = path.suffix.lower()
            if suffix in SOURCE_FORMATS:
                corpus_source_files += 1
                corpus_names.add(_norm_source(path.name))
            elif suffix == ".md":
                corpus_md_artefacts += 1

    conversions: set[str] = set()
    reprocesses: set[str] = set()
    conversion_records = 0
    reprocess_records = 0
    if ckpt.exists():
        for line in Path(ckpt).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            name = _norm_source(record.get("source_file"))
            #: A record is COUNTED in its bucket even when its name normalises to nothing, because the two
            #: buckets must PARTITION the checkpoint - MEASURED 2026-11-11: the corpus holds one record whose
            #: source_file is "  .pdf" (a file named after its own extension), and skipping it made the printed
            #: arithmetic read 424 + 940 against a 1,365-line checkpoint. One unexplained record is a gap a later
            #: reader has to explain; a record that CANNOT JOIN is a different fact from a record that DOES NOT
            #: EXIST, and only the first is true here.
            if _is_source_record(record):
                conversion_records += 1
                if name:
                    conversions.add(name)
            else:
                reprocess_records += 1
                if name:
                    reprocesses.add(name)

    on_disk = library_names | corpus_names
    staged = conversions | reprocesses

    store_names: set[str] = set()
    if store_path.exists():
        try:
            conn = sqlite3.connect(str(store_path))
            for (cell,) in conn.execute("SELECT source_books FROM fbs WHERE source_books IS NOT NULL"):
                try:
                    names = json.loads(cell) if isinstance(cell, str) else (cell or [])
                except json.JSONDecodeError:
                    names = []
                for name in names if isinstance(names, list) else []:
                    if name:
                        store_names.add(_norm_source(name))
            conn.close()
        except sqlite3.OperationalError:
            pass

    return {
        "library_source_files": library_files,
        "library_by_format": dict(sorted(by_format.items())),
        "corpus_source_files": corpus_source_files,
        "corpus_md_artefacts": corpus_md_artefacts,
        "distinct_source_names": len(on_disk),
        "names_in_two_homes": len(library_names & corpus_names),
        "conversion_records": conversion_records,
        "reprocess_records": reprocess_records,
        "sources_with_a_conversion": len(on_disk & conversions),
        "never_converted": len(on_disk - conversions),
        "converted_source_gone": len(conversions - on_disk),
        "store_works_named": len(store_names),
        "store_works_resolving_to_a_stage0_record": len(store_names & staged),
        "store_works_unjoinable": len(store_names - staged),
        "store_coverage": "UNMEASURED",
        "store_coverage_reason": COVERAGE_UNMEASURED,
        "admission": measure_admission(receipts=receipts),
    }


def get_status(json_output: bool = False) -> dict:
    """Gather full pipeline status."""
    stage_counts = {i: count_jsonl(STAGE_CHECKPOINTS[i]) for i in range(7) if i in STAGE_CHECKPOINTS}
    db_stats = get_db_stats(DB_PATH)
    parquet_count = count_parquet_snapshots()
    omlx_ok = check_omlx_health()
    ollama_ok = check_ollama_health()
    omlx_version = get_omlx_version()
    ollama_version = get_ollama_version()

    status = {
        "schema_version": SCHEMA_VERSION,
        "stages": {
            "0_convert": stage_counts[0],
            "1_chunk": stage_counts[1],
            "2_extract": stage_counts[2],
            "3_cluster": stage_counts.get(3, "removed"),  # D2120: Stage 3 removed
            "4_merge": stage_counts[4],
            "5_verify": stage_counts[5],
            "6_commit": stage_counts[6],
        },
        "database": db_stats,
        "funnel": measure_funnel(),
        "parquet_snapshots": parquet_count,
        "services": {
            "omlx": "UP" if omlx_ok else "DOWN",
            "ollama": "UP" if ollama_ok else "DOWN",
            "omlx_version": omlx_version,
            "ollama_version": ollama_version,
        },
    }

    if json_output:
        return status

    # Pretty print
    print("╔══════════════════════════════════════════════╗")
    print("║   Maxwell OS v3.0 — Pipeline Status         ║")
    print("╚══════════════════════════════════════════════╝")
    print()

    # Services
    omlx_icon = "✅" if omlx_ok else "❌"
    ollama_icon = "✅" if ollama_ok else "❌"
    print(f"  Services:  OMLX {omlx_icon}  |  Ollama {ollama_icon}")
    if omlx_version:
        print(f"  Versions:  OMLX {omlx_version}  |  Ollama {ollama_version or '?'}")
    funnel = status["funnel"]
    #: BUG-1397: the headline number is SPLIT because 1,709 was 1,364 OUTPUTS plus 345 INPUTS sharing one folder.
    #: Sources live at the configured library roots; `books_dir` holds the converted artefacts AND the source files
    #: kept beside them, so each count is printed in its OWN unit and the two are never added together.
    print(f"  Sources:   {funnel['library_source_files']:,} library file(s) at the configured roots "
          f"({', '.join(f'{v:,} {k}' for k, v in funnel['library_by_format'].items()) or 'none'})")
    print(f"  Corpus:    {funnel['corpus_md_artefacts']:,} .md artefact(s) and "
          f"{funnel['corpus_source_files']:,} source file(s) share books/ - NOT a book count (BUG-1397)")
    print()
    # Pipeline stages
    print("  ┌─ Pipeline Stages ──────────────────────────┐")
    stage_names = {
        0: "0. Convert  ",
        1: "1. Chunk    ",
        2: "2. Extract  ",
        4: "4. Merge    ",
        5: "5. Verify   ",
        6: "6. Commit   ",
    }
    for i in sorted(stage_names):
        count = stage_counts.get(i, 0)
        bar = _bar(count, max(max(stage_counts.values()), 1), 20)
        name = stage_names[i]
        print(f"  │ {name} │ {bar} │ {count:>6} │")
    print("  └────────────────────────────────────────────┘")
    print()
    #: BUG-1397: a distance-to-production view where EVERY number carries its unit, and a row too long for the
    #: box is WRAPPED by `_wrap` rather than cut (the shipped version cut it, which is the same defect one layer
    #: down: a measurement silently changed to fit its frame).
    rows = [
        ("sources", f"{funnel['distinct_source_names']:,} distinct name(s) on disk: "
                    f"{funnel['library_source_files']:,} library file(s) + "
                    f"{funnel['corpus_source_files']:,} source file(s) kept in the corpus folder "
                    f"({funnel['names_in_two_homes']:,} name(s) sit in both homes)"),
        ("convert", f"{funnel['sources_with_a_conversion']:,} of {funnel['distinct_source_names']:,} "
                    f"converted FROM a source; {funnel['never_converted']:,} never converted; "
                    f"{funnel['converted_source_gone']:,} conversion(s) whose source is gone"),
        ("records", f"{status['stages']['0_convert']:,} stage-0 record(s): "
                    f"{funnel['conversion_records']:,} converted a source, "
                    f"{funnel['reprocess_records']:,} re-processed an .md - a reprocess is NOT a conversion"),
        ("1-6", f"chunks {status['stages']['1_chunk']:,}  facts {status['stages']['2_extract']:,}  "
                f"merged {status['stages']['4_merge']:,}  verified {status['stages']['5_verify']:,}"),
        ("door", f"{funnel['admission']['admitted']:,} source(s) ADMITTED by the ingest door, of "
                 f"{funnel['admission']['receipt_rows']:,} receipt row(s); "
                 f"{funnel['admission']['admitted_artefact_present']:,} have their artefact on disk, "
                 f"{funnel['admission']['admitted_artefact_absent']:,} do not, and "
                 f"{funnel['admission']['admitted_source_digests']:,} source digest(s) are on record - the door is "
                 f"the ONE home of a source's identity (a stage-0 record's sha256 is its OUTPUT's)"),
        ("store", f"{funnel['store_works_named']:,} work(s) named; "
                  f"{funnel['store_works_resolving_to_a_stage0_record']:,} resolve by name to a stage-0 record, "
                  f"{funnel['store_works_unjoinable']:,} do not"),
        ("coverage", f"{funnel['store_coverage']} - {funnel['store_coverage_reason']}"),
    ]
    for line in _box_lines("Distance to production - every number carries its own unit", rows):
        print("  " + line)
    print()

    # Database
    print(f"  Database:  {DB_PATH}")
    print(f"    Total FBs:    {db_stats['total_fbs']}")
    print(f"    PASS:         {db_stats['pass']}")
    print(f"    FLAG:         {db_stats['flag']}")
    print(f"    QUARANTINE:   {db_stats['quarantine']}")
    print(f"    Snapshots:    {parquet_count} Parquet files")
    #: The one line about the INFLOW. A frozen corpus with perfect bookkeeping reads as healthy on every other
    #: line of this screen, so the age of the newest row is printed rather than left to be remembered.
    print(f"    Inflow:       {db_stats['runs']} distinct run(s); newest row "
          f"{db_stats['last_commit'] or 'n/a'}{_age_suffix(db_stats['last_commit'])}")
    print()

    return status


def _age_suffix(stamp: object) -> str:
    """How long ago the newest row entered the store, as a parenthetical - or "" when it cannot be read.

    WHY A READING AND NOT A VERDICT. This says how old the newest knowledge is; it does not say whether that is
    too old, because "too old" is a policy a config file should declare and this module may not invent (C12).
    An unparsable stamp returns "" rather than 0 days: absent is not zero (D-2957), and a stamp nobody can read
    must not render as freshness.
    """
    #: The comparison is aware on both sides: a stamp WITHOUT a zone cannot be subtracted from an aware "now", and
    #: that TypeError is caught below so an unreadable stamp reports NOTHING rather than a made-up age (D-2957).
    try:
        when = datetime.fromisoformat(str(stamp))
        days = (datetime.now().astimezone() - when).days
    except (TypeError, ValueError):
        return ""
    return f" ({days} day(s) ago)"


def _bar(value: int, max_value: int, width: int = 20) -> str:
    """Draw a simple ASCII bar."""
    if max_value == 0:
        return "─" * width
    filled = int(value / max_value * width)
    return "█" * filled + "─" * (width - filled)


def selftest() -> int:
    """Known-answer controls for the funnel and its renderer, in both directions (BUG-492, BUG-1397).

    WHY: both faults this file shipped survived because no reading of them was ever compared with a known
    answer - a sum of two units printed as one number, and a row cut at the box border. The controls below pin
    the JOIN'S DISCRIMINATOR (a record that reprocessed an .md is not evidence that a source was converted), the
    arithmetic that follows from it, the renderer's exact width, and the fact that a measured reading survives
    the renderer intact.

    Returns:
        0 when every control holds, 1 otherwise (never 0 by default - a silent pass is the defect).
    """
    failures: list[str] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  -> " + detail))
        if not ok:
            failures.append(name)

    # (1) THE JOIN KEY: one name for a work, whatever its extension or directory.
    for raw, want in (("A.epub", "a"), ("x/y/B.PDF", "b"), ("c.md", "c"), ("", ""), (None, "")):
        check(f"_norm_source({raw!r}) == {want!r}", _norm_source(raw) == want, repr(_norm_source(raw)))
    check("a source and its .md share one name",
          _norm_source("A.epub") == _norm_source("A.md"), repr((_norm_source("A.epub"), _norm_source("A.md"))))

    # (2) THE WRAP moves whitespace and NOTHING ELSE, at every width that could bite.
    long_line = "chunks 295079  facts 8217  merged 6592  verified 6591"
    for width in (10, 20, 42, BOX_WIDTH - BOX_LABEL_WIDTH):
        lines = _wrap(long_line, width)
        check(f"wrap@{width} preserves every character",
              "".join(lines).replace(" ", "") == "".join(long_line.split()), repr(lines))
        check(f"wrap@{width} never exceeds its width", all(len(line) <= width for line in lines),
              str([len(line) for line in lines]))
    check("a word longer than the width is SPLIT, not dropped",
          "".join(_wrap("x" * 200, 20)) == "x" * 200, str(len("".join(_wrap("x" * 200, 20)))))

    # (3) THE BOX: one fixed width, and a row too long for it still PRINTS its last number (the shipped defect).
    box = _box_lines("t", [("1-6", long_line + " " + long_line)])
    check("every box line is exactly width+2", all(len(line) == BOX_WIDTH + 2 for line in box),
          str(sorted({len(line) for line in box})))
    check("the last number of a too-long row is PRINTED, not truncated",
          "6591" in "".join(box), "".join(box))
    check("no body line ends hard against the border (the gutter is real)",
          all(line[-2] == " " for line in box[1:-1]), str([line[-2] for line in box[1:-1]]))
    check("a continuation line is indented past the label, never truncated to it",
          all(("│" + " " * BOX_LABEL_WIDTH) in line for line in box[2:-1]),
          str([line for line in box[2:-1]]))

    # (3b) THE INFLOW GAUGE: a reading that can be compared with a known answer, and two ways it must NOT read.
    #      The gauge exists because every other line on this screen measures what is INSIDE the store, so a frozen
    #      corpus with perfect bookkeeping was indistinguishable from a growing one. A control that only tested the
    #      happy path would let "0 day(s) ago" stand in for "unreadable", which is the whole defect class (D-2957).
    _t3 = (datetime.now().astimezone() - timedelta(days=3)).isoformat()
    check("_age_suffix reads a 3-day-old stamp as 3 days", _age_suffix(_t3) == " (3 day(s) ago)", repr(_age_suffix(_t3)))
    check("_age_suffix reads an UNPARSABLE stamp as NOTHING, never as fresh",
          _age_suffix("not a date") == "", repr(_age_suffix("not a date")))
    check("_age_suffix reads NO stamp as NOTHING", _age_suffix(None) == "", repr(_age_suffix(None)))

    # (4) THE FUNNEL on a tree whose answers are known BY CONSTRUCTION.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        (base / "lib" / "epub").mkdir(parents=True)
        (base / "lib" / "pdf").mkdir(parents=True)
        (base / "corpus").mkdir()
        for rel in ("lib/epub/A.epub", "lib/epub/B.epub", "lib/pdf/C.pdf",   # library sources: a, b, c
                    "corpus/A.epub", "corpus/D.epub", "corpus/F.epub",        # source copies: a, d, f
                    "corpus/D.md", "corpus/E.md", "corpus/F.md"):             # .md artefacts
            (base / rel).write_text("x", encoding="utf-8")
        ckpt = base / "checkpoint.jsonl"
        ckpt.write_text("\n".join(json.dumps(row) for row in (
            {"source_file": "A.epub"},   # a source, converted, source on disk
            {"source_file": "D.epub"},   # a source, converted
            {"source_file": "G.epub"},   # a source, converted, source NO LONGER on disk
            {"source_file": "E.md"},     # a reprocess of an .md artefact
            {"source_file": "F.md"},     # THE DISCRIMINATOR: F.epub was never converted
            {"source_file": "  .pdf"},   # a file named after its own extension: COUNTS, cannot JOIN
        )) + "\n", encoding="utf-8")
        db = base / "t.db"
        conn = sqlite3.connect(str(db))
        conn.execute("CREATE TABLE fbs (source_books TEXT)")
        conn.execute("INSERT INTO fbs VALUES (?)", (json.dumps(["A", "zzz-unknown"]),))
        conn.commit()
        conn.close()
        got = measure_funnel(library_roots=(base / "lib" / "epub", base / "lib" / "pdf"),
                             corpus_dir=base / "corpus", checkpoint=ckpt, db_path=db)
        want = {
            "library_source_files": 3, "library_by_format": {".epub": 2, ".pdf": 1},
            "corpus_source_files": 3, "corpus_md_artefacts": 3,
            "distinct_source_names": 5, "names_in_two_homes": 1,
            "conversion_records": 4, "reprocess_records": 2,
            "sources_with_a_conversion": 2, "never_converted": 3, "converted_source_gone": 1,
            "store_works_named": 2, "store_works_resolving_to_a_stage0_record": 1, "store_works_unjoinable": 1,
            "store_coverage": "UNMEASURED",
        }
        for key, value in want.items():
            check(f"funnel.{key} == {value!r}", got.get(key) == value, repr(got.get(key)))
        #: The buckets must PARTITION the checkpoint: a record that cannot JOIN is still a record.
        check("the two record buckets partition the checkpoint (6 lines, 4 + 2)",
              got["conversion_records"] + got["reprocess_records"] == 6,
              str((got["conversion_records"], got["reprocess_records"])))

        # The ONE control that pins the second defect: with the reprocess join removed, this reads 3, not 2.
        # F.epub has a stage-0 record (of F.md) and no conversion: a join that accepts either calls it converted.
        check("a name whose only stage-0 record reprocessed an .md is NEVER CONVERTED",
              got["never_converted"] == 3 and got["sources_with_a_conversion"] == 2,
              str((got["never_converted"], got["sources_with_a_conversion"])))
        check("funnel.store_coverage_reason is printed, not assumed", bool(got["store_coverage_reason"]), "")

        #: THE DOOR'S RECEIPTS (D-3443). Hermetic: three rows written here, one artefact present, one absent, one
        #: not applied at all - so the limb is proved to count STATES and to look for the artefact, not to trust a
        #: state name alone.
        evidence = base / "evidence"
        evidence.mkdir()
        artefact = base / "corpus" / "D.md"
        receipt_file = evidence / "ADMISSION_APPLIED_TEST.jsonl"
        receipt_file.write_text("\n".join(json.dumps(row) for row in (
            {"state": "applied", "source": str(base / "lib" / "epub" / "A.epub"),
             "source_sha256": "a" * 64, "md_target": str(artefact)},
            {"state": "applied", "source": str(base / "elsewhere" / "Z.pdf"),
             "source_sha256": "b" * 64, "md_target": str(base / "corpus" / "gone.md")},
            {"state": "failed", "source": str(base / "lib" / "epub" / "B.epub")},
        )) + "\n", encoding="utf-8")
        door = measure_admission(receipts=evidence,
                                  configured_roots=(base / "lib" / "epub", base / "lib" / "pdf"))
        for key, want in (("receipt_files", 1), ("receipt_rows", 3), ("admitted", 2),
                          ("admitted_artefact_present", 1), ("admitted_artefact_absent", 1),
                          ("admitted_source_digests", 2), ("admitted_under_configured_roots", 1)):
            check(f"admission.{key} == {want!r}", door.get(key) == want, repr(door.get(key)))
        check("an absent receipt home is ZEROS, not an exception",
              measure_admission(receipts=base / "no-such-home").get("admitted") == 0,
              repr(measure_admission(receipts=base / "no-such-home")))

        empty = measure_funnel(library_roots=(base / "nope",), corpus_dir=base / "nope",
                               checkpoint=base / "nope.jsonl", db_path=base / "nope.db")
        check("a missing root, checkpoint and store are ZEROS, not an exception",
              empty["distinct_source_names"] == 0 and empty["never_converted"] == 0
              and empty["store_works_named"] == 0 and empty["store_coverage"] == "UNMEASURED",
              json.dumps(empty, sort_keys=True))

    # (5) THE LIVE WIRING: the real tree answers, and its two units partition (complement by construction).
    live = measure_funnel()
    check("the LIVE buckets partition the configured checkpoint",
          live["conversion_records"] + live["reprocess_records"] == count_jsonl(STAGE_CHECKPOINTS[0]),
          str((live["conversion_records"], live["reprocess_records"], count_jsonl(STAGE_CHECKPOINTS[0]))))
    check("the live admission limb is SELF-CONSISTENT (present + absent == admitted, true even at zero)",
          live["admission"]["admitted_artefact_present"] + live["admission"]["admitted_artefact_absent"]
          == live["admission"]["admitted"], repr(live["admission"]))
    check("the live reading resolves and its name units partition",
          live["never_converted"] + live["sources_with_a_conversion"] == live["distinct_source_names"]
          and live["store_works_resolving_to_a_stage0_record"] + live["store_works_unjoinable"]
          == live["store_works_named"],
          json.dumps(live, sort_keys=True))

    print()
    print(f"status.py --selftest: {len(failures)} failure(s)")
    return 1 if failures else 0


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Pipeline status dashboard")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--selftest", action="store_true",
                        help="run the funnel's known-answer controls and exit (BUG-492, BUG-1397)")
    args = parser.parse_args()

    if args.selftest:
        return selftest()
    if args.json:
        print(json.dumps(get_status(json_output=True), indent=2, ensure_ascii=False))
    else:
        get_status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
