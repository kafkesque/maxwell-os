#!/usr/bin/env python3
"""derive_library_move_plan.py — READ-ONLY: derive a library-move plan from the DECLARED arrangement (D-3450).

WHAT IT DOES. Reads `config/ingest_identity_gate.yaml#source_library.roots` and `#placement.homes`, takes one
(from_root, kind, to_root) triple, and writes a plan of rows {source, target, bytes, sha256, why}. The target of a
row is the DESTINATION root's own axis folder followed by the file's OWN path below its present kind folder - so
the topic is INHERITED from the file's arrangement and is never decided here (`admission.target_rule`: "a topic is
never decided by an engine").

WHAT YOU DO NOT GET. No name is derived, changed or sanitised (that is `plan_source_rename.py`, and a row whose
basename would change is refused by the act). No file is touched: this reader WRITES ONE PLAN and nothing else.

WHY A PLAN FILE AT ALL. Because the act that spends it must be able to prove each row against the disk, and a
row that exists only as a shell loop cannot be proved, diffed, cited or reversed (BUG-1408's finding: a lane with
a plan and no act; the mirror image here would be an act with no readable plan).

CLI
  python3 governance/evidence/derive_library_move_plan.py --from-root books --kind md --to-root journals_notes \\
      --owner-word '2026-11-12 (verbatim): "..."' --why 'a .md in the notes home is a reading note, not a work'
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
#: this reader lives under governance/evidence/, so the tree's own modules (`pipeline.io_guard`) are not on the
#: path by default: the bootstrap is here rather than in the writer, so the ATOMIC WRITE is the same one every
#: other plan in this tree uses (plan_source_rename.py's `safe_write` finding, BUG-1411's sibling).
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
_POLICY = _PROJECT_ROOT / "config" / "ingest_identity_gate.yaml"
PLAN_PREFIX = "governance/LIBRARY_MOVE_PLAN_"
CHUNK = 1 << 20


class DeriveError(SystemExit):
    """Fail-closed: an undeclared root, axis or home is a fault, never an empty plan (C16/D-795)."""


def _config() -> dict[str, Any]:
    doc = yaml.safe_load(_POLICY.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise DeriveError(f"FATAL: {_POLICY.name} does not parse as a document")
    return doc


def _roots(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The declared roots by id, expanded; an absent root is fatal (an absent root is never a count of zero)."""
    out: dict[str, dict[str, Any]] = {}
    for entry in (doc.get("source_library") or {}).get("roots") or []:
        path = Path(str(entry.get("path") or "")).expanduser()
        if not path.is_dir():
            raise DeriveError(f"FATAL: the declared root {entry.get('id')!r} does not resolve ({path})")
        out[str(entry.get("id"))] = {"path": path.resolve(), "kinds": [str(k).lower().lstrip(".")
                                                                      for k in entry.get("kinds") or []],
                                     "admits_to": entry.get("admits_to")}
    if not out:
        raise DeriveError(f"FATAL: {_POLICY.name}#source_library.roots is empty")
    return out


def _axis(doc: dict[str, Any], root_id: str) -> dict[str, Any]:
    """A root's declared placement axis; a root with none cannot be asked where a file belongs (D-3038)."""
    homes = ((doc.get("source_library") or {}).get("placement") or {}).get("homes") or {}
    home = homes.get(root_id)
    if not isinstance(home, dict) or not home.get("axis"):
        raise DeriveError(f"FATAL: placement.homes declares no axis for the root {root_id!r} - this reader will "
                          f"not guess where a file belongs (D-3038)")
    return home


def _corpus_domains(doc: dict[str, Any]) -> set[str]:
    """The DOMAIN names the corpus MATERIALISES - read from its own immediate subdirectories, never restated."""
    home = ((doc.get("source_library") or {}).get("arrangement") or {}).get("corpus_home")
    if not home:
        raise DeriveError("FATAL: arrangement.corpus_home is not declared")
    corpus = (_PROJECT_ROOT / str(home)).resolve()
    if not corpus.is_dir():
        raise DeriveError(f"FATAL: the corpus home does not resolve ({corpus})")
    return {path.name for path in corpus.iterdir() if path.is_dir()}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def derive(doc: dict[str, Any], from_root: str, kind: str, to_root: str) -> list[dict[str, Any]]:
    """PURE over the arguments: every OUT-OF-FOLDER file of `kind` under `from_root`, mapped into `to_root`.

    RETURNS (rows, settled): `rows` are the moves; `settled` are the derived files whose destination the disk
    already occupies, classified by BYTES (identical = a duplex, different = an owner word). Neither list touches
    a file.

    THE RULE, AND WHY IT IS THIS ONE. The class being corrected is `refused_not_in_its_kind_folder` - the files
    whose KIND is not the folder they sit in. So the population is NOT "every .md under books/md" (that folder is
    where they BELONG; MEASURED 2026-11-12: 852 `.md` there, every one a work the corpus already holds) but "every
    .md under the books root that is NOT under books/md". MEASURED the same hour, that is exactly 24 - the owner's
    reading notes, mis-filed under `pdf/DOMAIN 2 Design/communication+design/`. A derivation that mapped the whole
    kind folder would have moved 852 WORKS into the notes home; this reader was written wrong once in exactly that
    way and the first `--dry-run` said so (852 row(s) derived), which is why a plan is printed before it is spent.

    The target is the DESTINATION's own axis folder plus the file's path with its WRONG kind-folder segment dropped,
    so the topic is INHERITED from the owner's arrangement and never decided here:
      books/pdf/DOMAIN 2 Design/communication+design/X.md -> journals:notes/DOMAIN 2 Design/communication+design/X.md
      books/pdf/DOMAIN 2 Design/X.epub                    -> books/epub/DOMAIN 2 Design/X.epub   (the 29, same rule)
    """
    roots = _roots(doc)
    if from_root not in roots or to_root not in roots:
        raise DeriveError(f"FATAL: {from_root!r} or {to_root!r} is not a declared root ({sorted(roots)})")
    axis = _axis(doc, to_root)
    kind = kind.lower().lstrip(".")
    if kind not in roots[from_root]["kinds"]:
        raise DeriveError(f"FATAL: the root {from_root!r} does not declare the kind {kind!r}")
    declared_kinds = set(roots[from_root]["kinds"])
    domains = _corpus_domains(doc) if axis["axis"] == "domain" else set()
    if axis["axis"] not in ("domain", "kind"):
        raise DeriveError(f"FATAL: the destination root {to_root!r} declares an axis this reader was never taught "
                          f"({axis['axis']!r}) - a folder nobody declared is how a class gets invented (BUG-973)")
    in_place = roots[from_root]["path"] / kind
    rows: list[dict[str, Any]] = []
    #: rows that are DERIVED but NOT MOVES: a target the disk already occupies (see the branch below)
    settled: list[dict[str, Any]] = []
    for path in sorted(roots[from_root]["path"].rglob(f"*.{kind}")):
        if not path.is_file() or path.name.startswith("."):
            continue
        if in_place.is_dir() and path.is_relative_to(in_place):
            continue  #: already in its OWN kind folder: it is not out of place and this rule is not about it
        rel = path.relative_to(roots[from_root]["path"])
        tail = rel.parts[1:] if (rel.parts and rel.parts[0] in declared_kinds) else rel.parts
        tail_path = Path(*tail) if tail else Path(path.name)
        if axis["axis"] == "domain":
            domain = tail_path.parts[0] if len(tail_path.parts) > 1 else ""
            if domain not in domains:
                raise DeriveError(f"FATAL: {path} would land under {domain!r}, which the corpus does NOT "
                                  f"materialise as a DOMAIN - it would reach the corpus TOP LEVEL and silently WIDEN "
                                  f"the domain vocabulary (D-3062).")
            target = roots[to_root]["path"] / tail_path
        else:
            target = roots[to_root]["path"] / kind / tail_path
        size = path.stat().st_size
        digest = _sha256(path)
        #: A TARGET THE DISK ALREADY OCCUPIES IS NOT A MISPLACEMENT THIS ACT MAY CORRECT (measured 2026-11-12: 1 of
        #: 55 rows). Identical bytes mean the file IS the work the target already holds - a DUPLEX - and placing it
        #: would require an overwrite, which no act in this tree performs (R-D410: nothing is deleted). Different
        #: bytes mean two works claim one path, which is an OWNER word. Both are REPORTED and neither becomes a row,
        #: so a plan can never carry a row the act would have to refuse (the act still refuses, independently).
        if target.exists():
            same = target.is_file() and target.stat().st_size == size and _sha256(target) == digest
            settled.append({
                "source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                "class": "duplex_identical_bytes" if same else "target_occupied_by_different_bytes",
                "why": ("the destination already holds a BYTE-IDENTICAL copy: one work under two paths, so there is "
                        "nothing to place and nothing an arrangement act may overwrite (BUG-1403's class - only "
                        "CONTENT dedup sees it; the retention duplex reading is its route, not this one)"
                        if same else
                        "the destination holds DIFFERENT bytes under this name: two works claim one path, which is an "
                        "OWNER word (which copy is the work) and never an arrangement decision"),
            })
            continue
        rows.append({"source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                     "why": f".{kind} OUT of its kind folder -> {to_root} on its {axis['axis']} axis; "
                            f"the topic is INHERITED from the owner's own arrangement, never decided here"})
    return rows, settled


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Derive a library-move plan from the declared arrangement.")
    parser.add_argument("--from-root", required=True)
    parser.add_argument("--kind", help="one kind; omit it and name --all-kinds to repair a whole root")
    parser.add_argument("--all-kinds", action="store_true",
                        help="every kind the FROM root declares - one plan for the whole class, because the class "
                             "IS 'any file outside its own kind folder' and splitting it would split one reading")
    parser.add_argument("--to-root", required=True)
    parser.add_argument("--owner-word", required=True)
    parser.add_argument("--why", required=True)
    parser.add_argument("--skip-kind", help="a kind to leave alone in an --all-kinds repair")
    parser.add_argument("--dry-run", action="store_true", help="print the rows, write no plan")
    args = parser.parse_args(argv)

    if not args.kind and not args.all_kinds:
        raise DeriveError("FATAL: name --kind <k> or --all-kinds - this reader derives one of two populations and "
                          "will not guess which (C16)")
    doc = _config()
    kinds = ([k for k in _roots(doc)[args.from_root]["kinds"] if not args.skip_kind or k != args.skip_kind]
             if args.all_kinds else [str(args.kind)])
    rows = []
    settled = []
    for kind in kinds:
        got, held = derive(doc, args.from_root, kind, args.to_root)
        rows.extend(got)
        settled.extend(held)
    rows.sort(key=lambda row: row["source"])
    settled.sort(key=lambda row: row["source"])
    if not rows:
        raise DeriveError("FATAL: the derivation is EMPTY - an empty plan is a permission with nothing to spend, "
                          "and a silent zero here would read as 'nothing is mis-filed'")
    rule = (f"every file of a kind {args.from_root!r} DECLARES, sitting UNDER {args.from_root} but OUTSIDE "
            f"{args.from_root}/<its own kind> -> {args.to_root} on that root's declared axis, with the wrong "
            f"kind-folder segment dropped and the owner's own subtopic PRESERVED"
            if args.all_kinds else
            f"every .{args.kind} file under {args.from_root} but OUTSIDE {args.from_root}/{args.kind} -> "
            f"{args.to_root} on its declared axis, with the wrong kind-folder segment dropped and the owner's own "
            f"subtopic PRESERVED")
    plan = {
        "act": "D-3450 library move (the arrangement's plan)",
        "authority": "D-3450",
        "generated": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "owner_word": args.owner_word,
        "why": args.why,
        "rule": rule,
        "derived_by": "governance/evidence/derive_library_move_plan.py",
        "rows": rows,
        #: derived but NOT moves: the destination is already occupied (identical bytes = duplex, different = owner
        #: word). Present so a reader can never conclude the class was 55 rows when 54 were placeable.
        "not_moved": settled,
    }
    for row in rows:
        print(f"  {Path(row['source']).name}\n      {row['target']}")
    for row in settled:
        print(f"  NOT MOVED [{row['class']}] {Path(row['source']).name}\n      {row['target']}")
    print(f"{len(rows)} row(s) derived, {len(settled)} derived but NOT a move")
    if args.dry_run:
        print("nothing was written (--dry-run)")
        return 0
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    out = _PROJECT_ROOT / f"{PLAN_PREFIX}{stamp}.json"
    from pipeline.io_guard import safe_write
    safe_write(out, json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    print(f"plan written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
