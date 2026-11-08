
"""decisions_registry_mint_20261108.py - mint D-3393 and D-3394 into the registry THROUGH write_guard.

WHY THIS FILE EXISTS. The two records were first appended by hand, and the registry-receipt commit rail
refused the commit (BUG-796): config/decisions.yaml is a governed document, and bytes that are not the
post-image of a journalled write have no attribution. That rail is correct - it is the one that stops a
hand-edit from becoming permanent. This script is the mint path it names: it renders the registry through
write_guard.canonical_text (the DECLARED width, config/artifact_ownership.yaml#document_style.yaml_width, so
this cannot repeat BUG-1149's width-120 re-render) and writes it with OWNED_ANY, which is what a whole-file
regeneration must declare (D-401). HEAD's registry was verified byte-identical to its own canonical rendering
before this ran, so the diff is the two new records and nothing else.
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")
import yaml
from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document

P = Path("config/decisions.yaml")
doc = yaml.safe_load(P.read_text(encoding="utf-8"))
text = canonical_text(doc)
assert [d["id"] for d in doc["decisions"]][-2:] == ["D-3393", "D-3394"], "the two records are not the tail"
rep = write_document(P, text, writer="governance/evidence/decisions_registry_mint_20261108.py",
                     owned_keys={OWNED_ANY}, backup=True)
print(rep)
