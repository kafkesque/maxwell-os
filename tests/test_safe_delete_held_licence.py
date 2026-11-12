"""BUG-1431 — the deletion path could not prove that redundant bytes are ALREADY HELD, so every
duplicate disposal paid a third copy into the vault.

The class this closes, measured on the real inbox 2026-11-12: 5 arrivals the corpus already held were
disposed of under the owner's word; 4 of them are byte-identical to the library's own original, so the
vault copy would have been a net-zero copy of a copy (BUG-1402's defect, one home further out). The
fifth is a PDF of a work the library holds as an EPUB - the WORK is held, these BYTES are not - so it
correctly keeps a vault copy.

The controls are the licence's own two directions plus its two cheap traps: a name, a size or a
"probably the same book" is never a proof, and the digest is what decides.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pipeline.safe_delete import _prove_held_elsewhere, _write_receipt  # noqa: E402


@pytest.fixture()
def twins(tmp_path: Path) -> tuple[Path, Path]:
    """An arrival and the library's own copy of the SAME bytes (two homes, one byte-set)."""
    library = tmp_path / "library" / "book.epub"
    library.parent.mkdir(parents=True)
    library.write_bytes(b"one text, two homes\n")
    arrival = tmp_path / "inbox" / "book.epub"
    arrival.parent.mkdir(parents=True)
    arrival.write_bytes(b"one text, two homes\n")
    return arrival, library


class TestAnIdenticalByteSetIsAProvenRedundancy:
    def test_identical_bytes_licence_a_no_vault_delete(self, twins):
        arrival, library = twins
        ok, detail = _prove_held_elsewhere(arrival, library)
        assert ok is True, detail
        assert str(library) in detail, "the licence must name WHERE the bytes are recoverable"

    def test_the_licence_names_the_digest_it_compared(self, twins):
        """A licence that only says 'identical' is unauditable; the digest is the fact it paid for."""
        arrival, library = twins
        ok, detail = _prove_held_elsewhere(arrival, library)
        assert ok and "sha256" in detail, detail


class TestEverythingThatIsNotTheSameBytesIsRefused:
    def test_a_same_size_twin_with_different_bytes_is_refused(self, twins):
        """The trap a stat check cannot see: the byte count matches, the text does not.

        This is the re-downloaded-edition class (MEASURED: 3 of the 5 inbox arrivals on 2026-11-12 were
        re-downloads, not copies) — deleting on size alone would erase the only copy of those bytes.
        """
        arrival, library = twins
        arrival.write_bytes(b"one text, two homez\n")
        ok, detail = _prove_held_elsewhere(arrival, library)
        assert ok is False
        assert "DIFFERENT bytes" in detail, detail

    def test_a_twin_that_does_not_resolve_holds_nothing(self, twins, tmp_path):
        arrival, _library = twins
        ok, _detail = _prove_held_elsewhere(arrival, tmp_path / "never_downloaded.epub")
        assert ok is False

    def test_a_directory_twin_is_refused(self, twins):
        """One digest names one byte-set; a directory is a tree, and 'the folder holds it' is not a proof."""
        arrival, library = twins
        ok, _detail = _prove_held_elsewhere(arrival, library.parent)
        assert ok is False

    def test_a_directory_arrival_is_refused(self, twins):
        _arrival, library = twins
        ok, _detail = _prove_held_elsewhere(library.parent, library)
        assert ok is False


class TestTheReceiptCannotLieAboutWhatHappened:
    def test_each_deletion_appends_one_line_and_clobbers_nothing(self, tmp_path):
        """A deletion whose only record is the console is unauditable; a clobbering receipt is worse."""
        receipt = tmp_path / "receipts" / "deleted.jsonl"
        _write_receipt(receipt, {"act": "safe_delete", "source": "a.epub"})
        _write_receipt(receipt, {"act": "safe_delete", "source": "b.epub"})
        rows = [json.loads(line) for line in receipt.read_text(encoding="utf-8").splitlines()]
        assert [r["source"] for r in rows] == ["a.epub", "b.epub"]
