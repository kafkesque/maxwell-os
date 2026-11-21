"""Apply the identity repair to a Stage-4 checkpoint (BUG-289 / BUG-1679 / BUG-1678).

WHAT THIS FIXES
---------------
`source_ids` was resolved per FILE. Two copies of one book therefore produced two ids, so a
cluster of duplicate copies satisfied the >=2-source gate that S1.5 uses to decide convergence.
Measured on corpus-pass-20261112: 583 of 3,439 rows (17.0%) are "convergent" only because of
duplicate copies, and 1,030 rows carry a wrong `source_diversity`.

THE RULE (transitive closure of DECLARED equivalence)
-----------------------------------------------------
Each cited book contributes the identity atoms it can PROVE:
  * ('t', compute_source_id(author, title))  -- from the metadata cache
  * ('i', compute_source_id(fallback_key="isbn:<isbn>")) -- from the book's own copyright page
Atoms of one book are unioned; unioning then joins books that share an ISBN or a cached
author|title. The representative of each component is that book's work id.

A PRIORITY ORDER IS NOT ENOUGH AND WAS MEASURED AS SUCH: resolving ISBN *instead of* the cache
flipped 0 rows, because the cache already merges the copies it knows. Only the closure merges a
cache-split book (different author/title strings per filename) with an ISBN-identified book.

WHAT IT WRITES
--------------
source_ids (closure representatives), source_diversity (= |distinct|), is_convergent
(= diversity >= config threshold), and identity_basis per row. No row is dropped, no body text
is touched, and the demoted rows KEEP their content - only the false convergence claim is removed
(owner-approved: demote-and-stamp, not discard).

USAGE
-----
    python3 scripts/apply_identity_repair.py                  # dry-run, writes nothing
    python3 scripts/apply_identity_repair.py --apply          # crash-safe rewrite + receipt
    python3 scripts/apply_identity_repair.py --selftest
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))

from pipeline.book_metadata import (  # noqa: E402
    compute_source_id,
    resolve_book_metadata,
    sanitize_source_book,
)
from pipeline.pipeline_paths import S15_MIN_SOURCE_DIVERSITY  # noqa: E402

CHECKPOINT_REL = "knowledge pipeline/stage4_merge/corpus-pass-20261112/checkpoint.jsonl"
BOOKS_REL = "knowledge pipeline/books"
RECEIPT_REL = "governance/evidence/BUG289_IDENTITY_REPAIR_receipt.json"
FRONT_MATTER_WINDOW = 14000
_EXT_RE = re.compile(r"\.(md|txt|epub|pdf|azw3|mobi|djvu|docx)$", re.I)
_TRAILING_NUM_RE = re.compile(r"[-_]\d+$")

sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
from detect_same_work_content import front_matter_facts  # noqa: E402


def book_stem(name: str) -> str:
    """Normalise a book reference to a comparable stem (drops extension and `-1` copy suffix)."""
    stem = _EXT_RE.sub("", str(name))
    stem = _TRAILING_NUM_RE.sub("", stem)
    return re.sub(r"\s+", " ", stem).strip().lower()


def declared_isbn_index(books_dir: Path) -> dict[str, str]:
    """Map book stem -> declared ISBN, read from each book's own front matter."""
    index: dict[str, str] = {}
    for path in books_dir.rglob("*"):
        if not (path.is_file() and path.suffix.lower() in (".md", ".txt")):
            continue
        try:
            facts = front_matter_facts(path.read_text(errors="replace")[:FRONT_MATTER_WINDOW], window=FRONT_MATTER_WINDOW)
        except OSError:
            continue
        if facts.get("isbn"):
            index[book_stem(path.name)] = facts["isbn"]
    return index


def identity_atoms(source_book: str, isbn_index: dict[str, str]) -> tuple[str, ...]:
    """Identity atoms a single cited book can PROVE (sorted, may be empty)."""
    atoms: set[str] = set()
    meta = resolve_book_metadata(str(source_book))
    author, title = meta.get("author", ""), meta.get("title", "")
    if author and author != "Unknown Author" and title and title != "Unknown Title":
        atoms.add("t:" + compute_source_id(author, title))
    isbn = isbn_index.get(book_stem(source_book))
    if isbn:
        atoms.add("i:" + compute_source_id("", "", fallback_key="isbn:" + isbn))
    return tuple(sorted(atoms))


class _Closure:
    """Union-find over identity atoms; disjoint-set representative is the work id."""

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, atom: str) -> str:
        """Return the component representative for `atom` (path-compressing)."""
        self._parent.setdefault(atom, atom)
        root = atom
        while self._parent[root] != root:
            root = self._parent[root]
        while self._parent[atom] != root:
            self._parent[atom], atom = root, self._parent[atom]
        return root

    def union(self, a: str, b: str) -> None:
        """Join the components of two atoms."""
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self._parent[ra] = rb

    def add_book(self, atoms: tuple[str, ...]) -> None:
        """Register one book's atoms and join them together."""
        for atom in atoms:
            self.find(atom)
        for atom in atoms[1:]:
            self.union(atoms[0], atom)

    def components(self) -> int:
        """Number of distinct components over every registered atom."""
        return len({self.find(a) for a in self._parent})


def resolve_row(closure: _Closure, per_book: dict[str, tuple[str, ...]], source_books: list[str]) -> tuple[set[str], str]:
    """Return (work ids, identity_basis) for one row's cited books."""
    ids: set[str] = set()
    bases: Counter[str] = Counter()
    for book in source_books or []:
        atoms = per_book.get(book) or ()
        kinds = {a.split(":", 1)[0] for a in atoms}
        if "t" in kinds and "i" in kinds:
            bases["cache_and_isbn"] += 1
        elif "i" in kinds:
            bases["declared_isbn"] += 1
        elif "t" in kinds:
            bases["cache_author_title"] += 1
        else:
            bases["filename"] += 1
            ids.add("f:" + compute_source_id("", "", fallback_key=sanitize_source_book(Path(str(book)).name)))
            continue
        ids.add(closure.find(atoms[0]))
    basis = bases.most_common(1)[0][0] if bases else "filename"
    return ids, basis


def build_plan(checkpoint: Path, books_dir: Path) -> tuple[list[dict], dict]:
    """Load the checkpoint and compute the repaired fields for every row (no writes)."""
    isbn_index = declared_isbn_index(books_dir)
    rows = [json.loads(line) for line in checkpoint.read_text(encoding="utf-8").splitlines() if line.strip()]

    closure = _Closure()
    per_book: dict[str, tuple[str, ...]] = {}
    for book in sorted({b for r in rows for b in (r.get("source_books") or [])}):
        atoms = identity_atoms(book, isbn_index)
        per_book[book] = atoms
        closure.add_book(atoms)

    planned: list[dict] = []
    before_div, after_div = Counter(), Counter()
    demoted: list[str] = []
    changed = 0
    for row in rows:
        new_ids, basis = resolve_row(closure, per_book, row.get("source_books") or [])
        old_ids = set(row.get("source_ids") or [])
        new_div = len(new_ids)
        new_conv = new_div >= int(S15_MIN_SOURCE_DIVERSITY)
        before_div[len(old_ids)] += 1
        after_div[new_div] += 1
        if len(old_ids) != new_div:
            changed += 1
        if row.get("is_convergent") and not new_conv:
            demoted.append(row.get("name", ""))
        planned.append(
            {
                "fb_id": row.get("fb_id"),
                "name": row.get("name", ""),
                "source_ids": sorted(new_ids),
                "source_diversity": new_div,
                "is_convergent": new_conv,
                "identity_basis": basis,
            }
        )

    summary = {
        "rows": len(rows),
        "cited_books": len(per_book),
        "work_components": closure.components(),
        "isbn_index_size": len(isbn_index),
        "rows_diversity_changed": changed,
        "rows_demoted_to_single_source": len(demoted),
        "convergent_before": sum(before_div.values()) - before_div.get(1, 0),
        "convergent_after": sum(after_div.values()) - after_div.get(0, 0) - after_div.get(1, 0),
        "threshold": int(S15_MIN_SOURCE_DIVERSITY),
        "before_diversity": dict(sorted(before_div.items())),
        "after_diversity": dict(sorted(after_div.items())),
        "demoted_sample": demoted[:25],
    }
    return planned, summary


def _crash_safe_write(path: Path, lines: list[str]) -> None:
    """tempfile -> fsync -> os.replace (C6), preserving the previous file as .bak-<n>."""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = path.with_suffix(path.suffix + ".pre_identity_repair")
    if path.exists() and not backup.exists():
        backup.write_bytes(path.read_bytes())
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".identity_repair.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line)
                fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def apply_plan(checkpoint: Path, planned: list[dict], summary: dict, canonical: bool = True) -> Path:
    """Rewrite the checkpoint with repaired fields and emit the receipt.

    Args:
        checkpoint: file to rewrite.
        planned: per-row repaired fields.
        summary: measured before/after.
        canonical: False for a rehearsal on a copy — the receipt then lands beside the copy,
            so a rehearsal can never leave an APPLIED claim against the real corpus.
    """
    by_id = {p["fb_id"]: p for p in planned}
    out_lines: list[str] = []
    for line in checkpoint.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        patch = by_id.get(row.get("fb_id"))
        if patch:
            row["source_ids"] = patch["source_ids"]
            row["source_diversity"] = patch["source_diversity"]
            row["is_convergent"] = patch["is_convergent"]
            row["identity_basis"] = patch["identity_basis"]
        out_lines.append(json.dumps(row, ensure_ascii=False))
    _crash_safe_write(checkpoint, out_lines)

    receipt = (_PROJECT_ROOT / RECEIPT_REL) if canonical else checkpoint.with_name("rehearsal_receipt.json")
    payload = {
        "schema_version": "1.0",
        "receipt": "BUG-289 identity repair — duplicate copies collapsed, false convergence demoted",
        "owner_word": "approved 2026-11-21 (demote-and-stamp, not discard)",
        "rule": "transitive closure of declared ISBN and cached author|title (see scripts/apply_identity_repair.py)",
        "parity": "source_diversity == |distinct source_ids| by construction (check_corroboration_bit.py)",
        "summary": summary,
    }
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    return receipt


def _selftest() -> int:
    """Known-answer controls: the closure must merge copies and must NOT merge different works."""
    fails: list[str] = []
    closure = _Closure()
    # Pattern the corpus actually shows (Bringhurst / Type Rules / Barrow): one book, two rips,
    # each with its own cache id, joined only by the ISBN both declare.
    copy_a = ("t:aaaa", "i:1111")
    copy_b = ("t:bbbb", "i:1111")
    # A rip with no cache entry at all, carrying only the declared ISBN.
    copy_c = ("i:1111",)
    other_work = ("t:cccc", "i:2222")
    for atoms in (copy_a, copy_b, copy_c, other_work):
        closure.add_book(atoms)
    merged = {closure.find("t:aaaa"), closure.find("t:bbbb"), closure.find("i:1111")}
    if len(merged) != 1:
        fails.append(f"declared-ISBN copies did not merge: {len(merged)} components")
    if closure.find("t:cccc") == closure.find("t:aaaa"):
        fails.append("a DIFFERENT work was merged in")
    if closure.components() != 2:
        fails.append(f"component count wrong: {closure.components()} (expected 2)")
    if book_stem("Foo Bar-1.epub") != book_stem("Foo Bar.md"):
        fails.append("stem normalisation failed to drop the copy suffix")
    if fails:
        print("FAIL apply_identity_repair selftest: " + " | ".join(fails))
        return 2
    print("ok apply_identity_repair selftest: 3/3 (copies merge on declared ISBN, distinct works separate, stems normalise)")
    return 0


def main(argv: list[str]) -> int:
    """CLI entry point."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="rewrite the checkpoint (default: dry-run)")
    parser.add_argument("--selftest", action="store_true", help="run known-answer controls")
    parser.add_argument("--checkpoint", default="", help="override the checkpoint path (rehearsal on a copy)")
    args = parser.parse_args(argv)
    if args.selftest:
        return _selftest()

    checkpoint = Path(args.checkpoint) if args.checkpoint else _PROJECT_ROOT / CHECKPOINT_REL
    if not checkpoint.exists():
        print(f"FAIL checkpoint not found: {checkpoint}")
        return 2
    planned, summary = build_plan(checkpoint, _PROJECT_ROOT / BOOKS_REL)
    print(json.dumps(summary, indent=1)[:2500])
    if args.apply:
        canonical = not args.checkpoint
        receipt = apply_plan(checkpoint, planned, summary, canonical=canonical)
        print(f"\nAPPLIED -> {checkpoint.name}; receipt {receipt.relative_to(_PROJECT_ROOT)}")
    else:
        print("\nDRY-RUN: nothing written. Re-run with --apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
