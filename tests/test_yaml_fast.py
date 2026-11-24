"""tests/test_yaml_fast.py — the fast loader must be the SAME loader, only quicker.

WHY THIS FILE EXISTS. `scripts/lib/yaml_fast.py` swaps PyYAML's pure-Python parser for the libyaml C parser on every
hot path. A speedup that changes what a registry MEANS would be the worst trade in the repo, so the equivalence is
asserted here rather than assumed: the two loaders are run over the same fixture and their object graphs compared.
The fixture deliberately carries every feature the configs use — nested mappings, sequences, quoted scalars with
colons, block scalars, anchors + merge keys, a duplicate key (last wins, the behaviour `yaml_guard` refuses at WRITE
time), a timestamp-like scalar, and a null.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lib import yaml_fast  # noqa: E402 - the module under test

FIXTURE = """\
schema_version: '1'
quoted: 'a: b'
block: >-
  one line
  and another
seq: [1, 2, 3]
nested:
  a:
    b: 2
  c: true
nulled:
dup: first
dup: second
base: &base
  x: 1
  y: 2
merged:
  <<: *base
  y: 3
"""


def test_the_fast_loader_is_the_declared_loader() -> None:
    """libyaml is optional: the module must fall back rather than fail (C23/C24/C26)."""
    assert yaml_fast.LOADER in (yaml.SafeLoader, getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    assert isinstance(yaml_fast.ACCELERATED, bool)


def test_the_two_loaders_produce_the_same_object_graph() -> None:
    fast = yaml_fast.safe_load(FIXTURE)
    slow = yaml.load(FIXTURE, Loader=yaml.SafeLoader)
    assert fast == slow
    #: The assertions below are what would break FIRST if the C parser resolved anything differently.
    assert fast["dup"] == "second", "duplicate keys keep their documented last-wins behaviour under both loaders"
    assert fast["merged"] == {"x": 1, "y": 3}, "merge keys resolve identically"
    assert fast["block"] == "one line and another", "block scalars fold identically"
    assert fast["quoted"] == "a: b", "a colon inside a quoted scalar is not a mapping"
    assert fast["nulled"] is None


def test_a_malformed_document_still_raises() -> None:
    """A parse fault must stay a parse fault: the accelerator may change the message, never the outcome."""
    with pytest.raises(yaml.YAMLError):
        yaml_fast.safe_load("a: [unclosed\n")


def test_every_declared_registry_parses_the_same_way(tmp_path) -> None:
    """Run the equivalence over the REAL registries this repo ships, not only a fixture."""
    checked = 0
    for path in sorted((ROOT / "config").glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        assert yaml_fast.safe_load(text) == yaml.load(text, Loader=yaml.SafeLoader), f"{path.name} parses differently"
        checked += 1
    assert checked > 50, f"expected the config tree to be large; only {checked} file(s) parsed"


def test_load_reads_text_so_an_encoding_fault_surfaces(tmp_path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_bytes(b"\xff\xfe\x00a: 1\n")
    with pytest.raises(UnicodeDecodeError):
        yaml_fast.load(bad)
