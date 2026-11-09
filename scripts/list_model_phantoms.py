#!/usr/bin/env python3
"""List (and optionally prune) phantom model entries in the oMLX model registry.

A PHANTOM is a model id that the oMLX server still advertises but whose bytes no
longer resolve anywhere on disk (D-3034: a declaration whose realpath lands nowhere).
Resolution follows the layout DECLARED in config/engine.yaml#engine.model_id_layout,
tried in order:

  * `{name}`         ->  <model_dir>/<name>      (a symlink or a real dir)
  * `{owner}/{name}` ->  <model_dir>/<owner>/<name>  (what the in-app downloader writes for a HF repo id)
  * HF-cache alias   ->  ~/.cache/huggingface/hub/models--<name>  (a name carrying the `org--repo`
     separator, so the hub dir is `models--` + name)

PARKED IS NOT PHANTOM (BUG-1368, 2026-11-09). `config/engine.yaml#engine.parked_dir` is a
DECLARED, first-class state: a model's bytes are deliberately moved out of the serving tree so the
engine stops offering it while the store is kept (D-3035/T-167 forbid a script deleting it). A parked
model stays REGISTERED - parking moves a directory, it does not edit `model_settings.json` - so a rule
that looks only in the serving tree reports its bytes as landing nowhere. MEASURED 2026-11-09: after
Devstral was parked, `tools/bench_preflight.py` refused EVERY bench with
`PREFLIGHT ENV FAIL phantom_models: UNRESOLVED: Devstral-Small-2-24B-Instruct-2512-4bit`, i.e. one
`mv` made the whole measurement surface unusable and the reading it blocked was about a different
model entirely. The state is therefore resolved in THREE places - serving tree, `parked_dir`, hub
cache - and only an id that lands in NONE of them is a phantom. This is not a relaxation: the
phantom report exists to catch a store that VANISHED, and a parked store has not vanished. It is
also what keeps `--apply` from pruning a registration whose bytes are sitting in `parked_dir`.

BUG-1119 (2026-10-30) is why the second form exists: with only the flat form, a COMPLETE
org-nested checkpoint (`Jundot/Qwen3.6-35B-A3B-oQ4e-mtp`, 5 shards, bytes == its index
total_size) read as a phantom, which made tools/bench_preflight.py refuse EVERY model in the
portfolio (`unsafe`) and made `--apply` here willing to PRUNE a served model's registration.
A false phantom is not a harmless warning: on the prune path it is a delete.

This is the same resolution rule the BUG-1037 phantom check must apply in
tools/bench_preflight.py: an inventory id whose bytes do not resolve is UNSAFE.
`resolve_model_dir` is THE home for "what does this registered id point at" (C21) - do not
re-derive it in a second place.

Reads its paths from config/engine.yaml (engine.model_dir) and falls back to the
documented defaults under Path.home(). No model name is hardcoded here (C12).

Usage:
    python3 scripts/list_model_phantoms.py            # list phantoms, no writes
    python3 scripts/list_model_phantoms.py --apply    # back up + prune (crash-safe)
    python3 scripts/list_model_phantoms.py --selftest # known-answer controls (no engine needed)
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_ENGINE_YAML = _REPO / "config" / "engine.yaml"

DEFAULT_SETTINGS = Path.home() / ".omlx" / "model_settings.json"
DEFAULT_MODEL_DIR = Path.home() / ".omlx" / "models"
DEFAULT_HUB = Path.home() / ".cache" / "huggingface" / "hub"
DEFAULT_PARKED = Path.home() / ".omlx" / "_unloaded"
# The flat form is all a tree with no engine.yaml can be known to hold. It is NOT a fallback for a
# tree that HAS a declaration: a missing layout key there is fatal (C16), never silently flat-only.
DEFAULT_LAYOUT = ("{name}",)


def _load_yaml(path: Path) -> dict:
    """Load a YAML file fail-closed (a missing config must not pass silently, C16)."""
    import yaml  # local import: keeps the tool usable even where yaml is absent

    if not path.is_file():
        raise RuntimeError(f"missing config: {path}")
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _engine_paths() -> tuple[Path, Path]:
    """Return (model_dir, settings) from config/engine.yaml, else documented defaults."""
    model_dir = DEFAULT_MODEL_DIR
    settings = DEFAULT_SETTINGS
    if _ENGINE_YAML.is_file():
        eng = _load_yaml(_ENGINE_YAML).get("engine") or {}
        if eng.get("model_dir"):
            model_dir = Path(os.path.expanduser(str(eng["model_dir"])))
        if eng.get("settings") and Path(os.path.expanduser(str(eng["settings"]))).name == "model_settings.json":
            settings = Path(os.path.expanduser(str(eng["settings"])))
    return model_dir, settings


def _engine_parked() -> Path:
    """Return the declared park root (config/engine.yaml#engine.parked_dir), else the documented default.

    A park is a MOVE on the same volume, so the layout under it is the same one the serving tree uses;
    that is why `classify` reuses `resolve_model_dir` with a different root instead of growing a second
    resolution rule (C21).
    """
    parked = DEFAULT_PARKED
    if _ENGINE_YAML.is_file():
        eng = _load_yaml(_ENGINE_YAML).get("engine") or {}
        if eng.get("parked_dir"):
            parked = Path(os.path.expanduser(str(eng["parked_dir"])))
    return parked


def _engine_layout() -> tuple[str, ...]:
    """Return the declared id->bytes layout (config/engine.yaml#engine.model_id_layout).

    Fail-closed when the config exists but the declaration does not: a missing layout must never degrade
    silently to flat-only, because flat-only IS the defect this function was written for (BUG-1119, C16).
    """
    if not _ENGINE_YAML.is_file():
        return DEFAULT_LAYOUT
    eng = _load_yaml(_ENGINE_YAML).get("engine") or {}
    layout = eng.get("model_id_layout")
    if not isinstance(layout, list) or not layout or not all(
            isinstance(item, str) and "{name}" in item for item in layout):
        raise RuntimeError("config/engine.yaml#engine.model_id_layout must be a non-empty list of path "
                           "templates containing {name} (e.g. ['{name}', '{owner}/{name}'])")
    return tuple(str(item) for item in layout)


def resolve_model_dir(name: str, model_dir: Path | None = None, hub: Path | None = None,
                      layout: tuple[str, ...] | None = None) -> Path | None:
    """Return the directory a registered model id's bytes land in, or None when they land nowhere.

    The single home for "what does this registered id point at" (C21/D-3034). Templates come from the
    DECLARED layout and are tried in order; `{name}` is glob-escaped so an id can never be read as a
    pattern, while `{owner}` is the layout's own single-segment wildcard.
    """
    model_dir = Path(model_dir) if model_dir is not None else _engine_paths()[0]
    hub = Path(hub) if hub is not None else DEFAULT_HUB
    layout = layout or _engine_layout()
    safe = glob.escape(name)
    for template in layout:
        pattern = template.replace("{name}", safe).replace("{owner}", "*")
        hits = sorted(glob.glob(str(model_dir / pattern)))
        if hits:
            return Path(hits[0])
    if "--" in name:
        alias = hub / f"models--{name}"
        if alias.exists():
            return alias
    return None


def classify(name: str, model_dir: Path, hub: Path | None = None,
             layout: tuple[str, ...] | None = None,
             parked_dir: Path | None = None) -> str:
    """Return the registered id's state: "served", "parked" or "missing" (BUG-1368).

    `resolve_model_dir` answers "where are the bytes NOW" over the SERVING roots only, and it keeps
    that meaning because `scripts/specdec_probe.py` asks it exactly that question - a probe aimed at
    parked weights would be a measurement of nothing. The three-state answer needed to tell a park
    from a loss is therefore built ON TOP of it, in one place, rather than by widening that rule.
    """
    layout = layout or _engine_layout()
    hub = Path(hub) if hub is not None else DEFAULT_HUB
    if resolve_model_dir(name, model_dir, hub, layout) is not None:
        return "served"
    parked = Path(parked_dir) if parked_dir is not None else _engine_parked()
    if resolve_model_dir(name, parked, hub, layout) is not None:
        return "parked"
    return "missing"


def _registry_states(model_dir: Path, settings: Path, hub: Path | None = None,
                     layout: tuple[str, ...] | None = None,
                     parked_dir: Path | None = None) -> dict[str, str]:
    """Map every registered id to `classify`'s state, reading the registry once (C6: one read)."""
    with settings.open(encoding="utf-8") as handle:
        data = json.load(handle)
    models = data.get("models") or {}
    return {name: classify(name, model_dir, hub, layout, parked_dir) for name in models}


def list_phantoms(model_dir: Path, settings: Path, hub: Path | None = None,
                  layout: tuple[str, ...] | None = None,
                  parked_dir: Path | None = None) -> list[str]:
    """Return model ids in the registry whose bytes do not resolve ANYWHERE on disk (BUG-1368).

    "Anywhere" is the word that governs: the serving tree, the DECLARED park root and the HF cache.
    A parked id is excluded because its bytes DO resolve - that is the whole point of parking - and
    including it made the bench's environment gate refuse every run after a single park.
    """
    states = _registry_states(model_dir, settings, hub, layout, parked_dir)
    return [name for name, state in states.items() if state == "missing"]


def list_parked(model_dir: Path, settings: Path, hub: Path | None = None,
                layout: tuple[str, ...] | None = None,
                parked_dir: Path | None = None) -> list[str]:
    """Return model ids whose bytes resolve in the DECLARED park root and nowhere serving."""
    states = _registry_states(model_dir, settings, hub, layout, parked_dir)
    return [name for name, state in states.items() if state == "parked"]


def _crash_safe_write(path: Path, data: dict) -> None:
    """Write JSON via tempfile + fsync + os.replace (C6), preserving file mode."""
    serialized = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(serialized)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _backup(path: Path) -> Path:
    """Copy the registry to a timestamped .bak before any prune (C13)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = path.with_name(path.name + f".bak-phantom-prune-{stamp}")
    shutil.copy2(path, dest)
    return dest


def selftest() -> int:
    """Known-answer controls (D-3036): the rule must resolve every layout the engine WRITES, and must
    still refuse an id whose bytes land nowhere. Runs on a synthetic tree - no engine, no real registry."""
    layout = ["{name}", "{owner}/{name}"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "models"
        (root / "someowner").mkdir(parents=True)
        (root / "flat-model").mkdir()
        (root / "someowner" / "nested-model").mkdir()
        (root / "someowner" / "nested-model" / "model.safetensors").write_bytes(b"\0")
        hub = Path(tmp) / "hub"
        (hub / "models--org--alias").mkdir(parents=True)
        absent = Path(tmp) / "settings-absent.json"
        absent.write_text(json.dumps({"models": {"no-such-model": {}, "nested-model": {}}}), encoding="utf-8")
        controls = [
            ("c1 flat dir resolves (the pre-existing form)",
             resolve_model_dir("flat-model", root, hub, layout) == root / "flat-model"),
            ("c2 ORG-NESTED dir resolves (BUG-1119 - this is the regression)",
             resolve_model_dir("nested-model", root, hub, layout) == root / "someowner" / "nested-model"),
            ("c3 HF-cache alias (org--repo) resolves",
             resolve_model_dir("org--alias", root, hub, layout) == hub / "models--org--alias"),
            ("c4 an id with no bytes anywhere is STILL a phantom (the fix must not blind the tool)",
             resolve_model_dir("no-such-model", root, hub, layout) is None),
            ("c5 a glob metacharacter in an id is taken LITERALLY, never as a pattern",
             resolve_model_dir("fl*t-model", root, hub, layout) is None),
            ("c6 list_phantoms counts exactly the unresolvable id",
             list_phantoms(root, absent, hub, layout) == ["no-such-model"]),
            ("c7 the declared layout is read from config (single home, C12)",
             "{name}" in _engine_layout()),
        ]
        # BUG-1368 controls: the parked state, on a synthetic park root. No engine, no real registry.
        park = Path(tmp) / "unloaded"
        (park / "parked-model").mkdir(parents=True)
        (park / "flat-model").mkdir()  # the SAME id also exists in the serving tree, on purpose (c10)
        parked_settings = Path(tmp) / "settings-parked.json"
        parked_settings.write_text(
            json.dumps({"models": {"parked-model": {}, "no-such-model": {}, "flat-model": {}}}),
            encoding="utf-8")
        controls += [
            ("c8 a registration whose bytes sit in the DECLARED park root is NOT a phantom "
             "(BUG-1368 - the regression: one park made the bench refuse everything)",
             list_phantoms(root, parked_settings, hub, layout, park) == ["no-such-model"]),
            ("c9 the same id is reported as PARKED, so the state is visible rather than silently dropped",
             list_parked(root, parked_settings, hub, layout, park) == ["parked-model"]),
            ("c10 a parked copy never shadows the served one (served wins)",
             classify("flat-model", root, hub, layout, park) == "served"),
            ("c11 an id in NEITHER root is still a phantom (the fix must not blind the tool)",
             classify("no-such-model", root, hub, layout, park) == "missing"),
            ("c12 the park root is not inside the serving tree (or every id would read as parked)",
             not str(_engine_parked()).startswith(str(_engine_paths()[0]) + os.sep)),
        ]
        bad = [msg for msg, ok in controls if not ok]
        for msg, ok in controls:
            print(("PASS " if ok else "FAIL ") + msg)
    print(f"{'OK' if not bad else 'FAILED'} phantom-resolver controls: {len(controls) - len(bad)}/{len(controls)}")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    """Discover phantoms; with --apply, back up and prune them."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="back up and prune phantom entries")
    parser.add_argument("--settings", type=Path, default=None, help="override model_settings.json path")
    parser.add_argument("--selftest", action="store_true", help="run known-answer controls and exit")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()

    model_dir, settings = _engine_paths()
    if args.settings is not None:
        settings = args.settings
    hub = DEFAULT_HUB

    if not settings.is_file():
        print(f"ERR registry missing: {settings}", file=sys.stderr)
        return 1

    phantoms = list_phantoms(model_dir, settings, hub)
    # A PARKED id is reported, never counted as a fault (BUG-1368): the state is a deliberate act, and
    # printing it is what keeps "0 phantoms" from meaning two different things to two readers.
    parked = list_parked(model_dir, settings, hub)
    for name in parked:
        print(f"parked (bytes kept, out of service): {name}")
    if not phantoms:
        print("no phantoms: every registered model id resolves" + (" or is parked" if parked else ""))
        return 0

    print(f"{len(phantoms)} phantom(s) — registered id whose bytes do not resolve:")
    for name in phantoms:
        print(f"  - {name}")

    if not args.apply:
        return 0

    backup = _backup(settings)
    print(f"backup: {backup}")
    with settings.open(encoding="utf-8") as handle:
        data = json.load(handle)
    models = data.get("models") or {}
    for name in phantoms:
        models.pop(name, None)
    _crash_safe_write(settings, data)
    # R5 FINDING (2026-10-31): an atomic write is owed only if SOMEBODY READS IT BACK. `_crash_safe_write`
    # was already crash-safe, so what was missing is the property atomicity is FOR: a prune that silently
    # no-oped would report success over an unchanged settings file, and the next reload would re-advertise
    # every phantom while the operator believed them gone (the BUG-1057 shape).
    if json.dumps(json.loads(settings.read_text(encoding="utf-8")), sort_keys=True) != \
            json.dumps(data, sort_keys=True):
        raise SystemExit("FATAL: " + str(settings) + " does not read back as the pruned settings - refusing to "
                         "report success over a write that did not land")
    print(f"pruned {len(phantoms)} phantom(s) from {settings}")
    print("NEXT: python3 scripts/omlx_reload.py   # re-discover models WITHOUT a full restart (D-2637)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
