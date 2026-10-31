#!/usr/bin/env python3
"""Speculative-decoding probe for MLX on Apple Silicon (M1 Max).

WHY THIS SCRIPT EXISTS (D-3170 / BUG-1040)
    The owner asked for a VERIFIED speculative-decoding configuration that makes decode faster on this machine.
    `governance/SPECULATIVE_DECODING_M1_20261027.md` declared `mlx_lm` draft+verify the only M1-eligible route
    (mtplx native MTP is M5-TensorOps-only and its own hardware gate refuses this chip) and left the measurement
    OWED. This script is the instrument that pays that debt, in three separately failing steps:

      verify   — is the draft even a legal draft? (token->id map identical; weights load strict=True)
      convert  — quantise the draft with the UPSTREAM converter, from a normalised staging copy
      bench    — measure baseline vs draft+verify on the SAME loaded target, at two declared context lengths

WHY THE STEPS ARE SEPARATE
    The first attempt failed at step 2 with `ValueError: Model type qwen3_5_moe_text not supported.` — a NAME
    mismatch, not an architecture gap (the draft loads strict=True once aliased). Folding the three steps into
    one command is how such a failure gets reported as "speculative decoding does not work here", which would be
    a false negative (BUG-257's shape: a harness artifact scored as a model fact).

WHAT THIS SCRIPT REFUSES TO DO
    - It never edits site-packages. The alias is config data (`config/specdec_m1.yaml#draft.normalisation`),
      applied to a config dict in memory and, for conversion, to a staging copy of the artifact.
    - It never compares a prefill rate taken below the declared `seen_floor` (BUG-803/BUG-805): such a reading is
      reported INCOMPARABLE, because a 30-token prompt prefills ~1.4x faster than a 4.5k one on the same model.
    - It never reports a decode figure without its context length, and never a single reading as a fact.

USAGE
    python3 scripts/specdec_probe.py verify
    python3 scripts/specdec_probe.py convert
    python3 scripts/specdec_probe.py bench
    python3 scripts/specdec_probe.py bench --draft-tokens 3 --repeats 3
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CFG_PATH = ROOT / "config" / "specdec_m1.yaml"


def _cfg() -> dict[str, Any]:
    """Load and return the probe configuration (C12: no value in this file is a default)."""
    import yaml

    if not CFG_PATH.exists():
        raise SystemExit("specdec_probe: missing config " + str(CFG_PATH))
    data = yaml.safe_load(CFG_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("specdec_probe: config is not a mapping")
    return data


def _expand(p: str) -> Path:
    """Expand a config path (tilde + env) into an absolute Path."""
    return Path(os.path.expandvars(str(p))).expanduser()


def _model_dir(model_id: str) -> Path:
    """Resolve an oMLX model id through the single declaration rule (scripts/list_model_phantoms.py).

    WHY reuse instead of re-deriving: D-3034 — a second resolution rule is a second truth. The phantom tool
    already owns "what does this registered id point at", so the probe asks it.
    """
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from list_model_phantoms import resolve_model_dir  # noqa: PLC0415

    # BUG-1119: ask the ONE resolver instead of restating `model_dir / id`. The flat form alone missed the
    # in-app downloader's org-nested layout (`<owner>/<name>`), so a model the engine was serving read here
    # as a missing directory.
    path = resolve_model_dir(model_id)
    if path is None:
        raise SystemExit("specdec_probe: no declared layout resolves model dir for: " + model_id)
    return path


def _read_json(path: Path) -> dict[str, Any]:
    """Read a JSON file, raising a named error rather than returning {} (C16)."""
    if not path.exists():
        raise SystemExit("specdec_probe: expected file missing: " + str(path))
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON atomically and prove it reads back (C6/C16 — the repo's one write home, never write_text).

    WHY not Path.write_text: it truncates the destination first, so a crash leaves a short-but-parseable
    config.json that the converter would then read as the artifact's declaration (the BUG-188 class).
    """
    sys.path.insert(0, str(ROOT))
    from pipeline.io_guard import safe_write  # noqa: PLC0415

    text = json.dumps(payload, indent=2) + "\n"
    safe_write(path, text, shrink_guard=False)
    if json.loads(path.read_text(encoding="utf-8")) != payload:
        raise SystemExit("specdec_probe: " + str(path) + " does not read back as the payload that was written")


def _sha(obj: Any) -> str:
    """Stable sha256 over a JSON-serialisable object (key order independent)."""
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _tokenizer_fingerprint(model_path: Path) -> dict[str, Any]:
    """Fingerprint the three maps that decide token-id agreement: vocab, merges, added tokens.

    WHY exactly these three: a draft whose vocab ids differ cannot propose a token the target can verify, and a
    differing merge table yields different ids for the same text. Nothing else in tokenizer.json affects the
    accept/verify contract.
    """
    tok = _read_json(model_path / "tokenizer.json")
    model_part = tok.get("model", {}) or {}
    added = tok.get("added_tokens", []) or []
    return {
        "path": str(model_path),
        "vocab_sha": _sha(model_part.get("vocab", {})),
        "vocab_size": len(model_part.get("vocab", {}) or {}),
        "merges_sha": _sha(model_part.get("merges", [])),
        "merges_n": len(model_part.get("merges", []) or []),
        "added_sha": _sha(sorted((int(t.get("id", -1)), str(t.get("content", ""))) for t in added)),
        "added_n": len(added),
    }


def _gate_tokenizers(target: Path, draft: Path) -> dict[str, Any]:
    """Refuse a draft whose token->id maps differ from the target's — the hard gate for speculative decoding."""
    t = _tokenizer_fingerprint(target)
    d = _tokenizer_fingerprint(draft)
    same = {
        "vocab": t["vocab_sha"] == d["vocab_sha"],
        "merges": t["merges_sha"] == d["merges_sha"],
        "added_tokens": t["added_sha"] == d["added_sha"],
    }
    return {"target": t, "draft": d, "identical": all(same.values()), "same": same}


def _alias(cfg: dict[str, Any]) -> dict[str, str] | None:
    """Return the declared model_type normalisation, or None when the artifact declares none."""
    norm = (cfg["draft"].get("normalisation") or {}).get("model_type") or {}
    if not norm.get("from") or not norm.get("to"):
        return None
    return {"from": str(norm["from"]), "to": str(norm["to"])}


def _draft_model_config(cfg: dict[str, Any], draft_path: Path) -> dict[str, Any] | None:
    """Return a model_config override when the artifact's declared model_type needs the declared alias.

    WHY an override and not a rewrite: the artifact stays byte-identical to what was downloaded, so a future
    upstream release that learns the alias changes nothing here, and nothing on this machine is left patched.
    """
    declared = str(_read_json(draft_path / "config.json").get("model_type") or "")
    alias = _alias(cfg)
    if alias is None or declared != alias["from"]:
        return None
    patched = _read_json(draft_path / "config.json")
    patched["model_type"] = alias["to"]
    return patched


def _sha_file(path: Path, chunk: int = 1 << 20) -> str:
    """sha256 of a file's bytes, streamed (tokenizer files are small; weights are never read here)."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _refuse_unsafe_stage(stage: Path, src: Path, out: Path, prefix: str) -> None:
    """Refuse any staging path that is not provably a disposable, dedicated stage (R5 66811298be2bdbdf).

    WHY structural containment rather than a "must live under temp/" rule: the stage is DECLARED in
    config/specdec_m1.yaml and deliberately sits beside the artifact it stages (~/.omlx/drafts), a tree that is
    NOT in config/delete_safety.yaml#model_roots — so pipeline.safe_delete.delete_rail_gate() answers "not model
    bytes" and would wave the delete through (MEASURED 2026-10-31 on the configured stage path). The
    catastrophic case is one config typo away: with staging_dir == source_dir, `shutil.rmtree(stage)` deletes a
    966 M-parameter draft and nothing else objects. These checks are what prevent that:

      - the stage is never the source, the output, an ancestor of either, or a descendant of either
      - the stage's leaf carries the DECLARED stage prefix, so a path not named as a stage is never deleted
      - the stage is not an existing symlink (a symlinked stage would redirect rmtree at its target)
      - the stage's parent is neither the filesystem root nor $HOME (a shallow path is a typo signal)
      - the source exists and carries a config.json, so something real is being staged
      - the repository's own delete rail is asked last, and its REFUSAL is honoured
    """
    stage_real, src_real, out_real = stage.resolve(), src.resolve(), out.resolve()
    problems: list[str] = []
    if stage_real in (src_real, out_real):
        problems.append("staging_dir resolves to the source or the output directory")
    if stage_real in src_real.parents or src_real in stage_real.parents:
        problems.append("staging_dir and source_dir contain one another")
    if stage_real in out_real.parents or out_real in stage_real.parents:
        problems.append("staging_dir and mlx_out_dir contain one another")
    if not stage.name.startswith(prefix):
        problems.append("staging_dir leaf '" + stage.name + "' lacks the declared prefix '" + prefix + "'")
    if stage.is_symlink():
        problems.append("staging_dir is an existing SYMLINK — rmtree would target what it points at")
    parent_real = stage.parent.resolve()
    if parent_real == Path(stage.anchor).resolve() or parent_real == Path.home().resolve():
        problems.append("staging_dir's parent is " + str(parent_real) + " — a stage never lives at a root or in $HOME")
    if not (src / "config.json").is_file():
        problems.append("source_dir has no config.json: " + str(src))
    if not stage.parent.is_dir():
        problems.append("staging_dir's parent is not a directory: " + str(stage.parent))
    if problems:
        raise SystemExit("specdec_probe: REFUSING to build/delete " + str(stage) + " — " + "; ".join(problems))
    sys.path.insert(0, str(ROOT))
    from pipeline.safe_delete import delete_rail_gate  # noqa: PLC0415  (the one delete home)

    allowed, detail = delete_rail_gate(stage)
    if not allowed:
        raise SystemExit("specdec_probe: the delete rail REFUSED " + str(stage) + " — " + detail)


def _verify_stage(stage: Path, src: Path, draft_cfg: dict[str, Any], alias: dict[str, str]) -> str:
    """Prove the staged copy IS the source under an alias: config patched, tokenizers identical, weights linked.

    R5 66811298be2bdbdf named the gap this closes — the staged copy "was never verified" — and the failure it
    allows is silent: a missing tokenizer file yields a draft with a different vocab, which the bench then scores
    as "speculative decoding is slower here" (BUG-257's shape: a harness artifact read as a model fact).
    """
    problems: list[str] = []
    staged_cfg = _read_json(stage / "config.json")
    if str(staged_cfg.get("model_type")) != alias["to"]:
        problems.append("config.json declares model_type=" + str(staged_cfg.get("model_type"))
                        + ", expected " + alias["to"])
    copied: list[str] = []
    for name in draft_cfg["tokenizer_files"]:
        source_file, staged_file = src / name, stage / name
        if not source_file.is_file():
            continue  # the source is the authority on which optional files exist
        if not staged_file.is_file():
            problems.append("missing tokenizer file: " + name)
        elif _sha_file(staged_file) != _sha_file(source_file):
            problems.append("tokenizer file differs from source: " + name)
        else:
            copied.append(name)
    weights = sorted(src.glob(str(draft_cfg["weight_glob"])))
    if not weights:
        problems.append("no weights matched " + str(draft_cfg["weight_glob"]) + " in " + str(src))
    for weight in weights:
        link = stage / weight.name
        if not link.is_symlink():
            problems.append("weight is not a symlink: " + weight.name)
        elif link.resolve() != weight.resolve():
            problems.append("weight symlink points elsewhere: " + weight.name)
        elif link.stat().st_size != weight.stat().st_size:
            problems.append("weight size differs: " + weight.name)
    # Expected = the patched config, every declared tokenizer file that IS present, and the weight names.
    # Built from what is present rather than from what verified, so a corrupt copy reports ONE fault (its
    # content) instead of also being called an unexpected file — a verifier that names two causes for one
    # fault teaches the reader to ignore both.
    expected = {"config.json"} | {name for name in draft_cfg["tokenizer_files"] if (stage / name).exists()}
    expected |= {w.name for w in weights}
    extra = {p.name for p in stage.iterdir()} - expected
    if extra:
        problems.append("unexpected file(s) in the stage: " + ", ".join(sorted(extra)))
    if problems:
        raise SystemExit("specdec_probe: staged copy FAILED verification (" + str(stage) + ") — "
                         + "; ".join(problems))
    return ("config patched to " + alias["to"] + " + " + str(len(copied)) + " tokenizer file(s) byte-identical"
            " + " + str(len(weights)) + " weight symlink(s) resolving to the source")


def _safetensors_header(path: Path) -> dict[str, Any]:
    """Parse a safetensors HEADER only (no tensor bytes) and prove the file is not truncated.

    WHY the header and not the bytes: a conversion that runs out of disk leaves a file that EXISTS and carries
    the right first megabytes, so "the output directory is non-empty and sums to N bytes" cannot distinguish it
    from a complete one. The format is fixed — 8-byte little-endian header length, JSON header, data — so
    `8 + header_len + max(data_offsets)` must equal the file size. That equality IS the completion test.
    """
    size = path.stat().st_size
    with path.open("rb") as fh:
        raw = fh.read(8)
        if len(raw) != 8:
            raise SystemExit("specdec_probe: " + path.name + " is shorter than a safetensors header")
        header_len = int.from_bytes(raw, "little")
        if header_len <= 0 or header_len > size:
            raise SystemExit("specdec_probe: " + path.name + " declares an impossible header length " + str(header_len))
        header = json.loads(fh.read(header_len).decode("utf-8"))
    if not isinstance(header, dict):
        raise SystemExit("specdec_probe: " + path.name + " header is not a JSON object")
    tensors = {k: v for k, v in header.items() if k != "__metadata__"}
    if not tensors:
        raise SystemExit("specdec_probe: " + path.name + " header holds no tensors")
    data_end = max(int(v["data_offsets"][1]) for v in tensors.values())
    expected = 8 + header_len + data_end
    if expected != size:
        raise SystemExit(
            "specdec_probe: " + path.name + " is TRUNCATED/OVERSIZED — the header accounts for "
            + str(expected) + " bytes, the file holds " + str(size)
        )
    return tensors


def _verify_converted(out: Path, src: Path, draft_cfg: dict[str, Any]) -> str:
    """Prove the CONVERSION produced a usable draft, not merely a directory with files in it.

    R5 92e78e15ed806b06 named this gap exactly: the convert step read out/config.json and summed safetensors
    bytes, which cannot tell a complete conversion from one that died mid-write. Three checks here fail loudly
    and by name, plus a tensor accounting line that is REPORTED but never gated:

      1. the quantisation the converter actually wrote is the quantisation that was REQUESTED
      2. every output shard is a well-formed, untruncated safetensors file (header arithmetic, _safetensors_header)
      3. the output's tokenizer maps (vocab, merges, added tokens) are IDENTICAL to the source's, which is the
         property that makes acceptance possible at all (see _gate_tokenizers / _tokenizer_fingerprint)

    Weight completeness is deliberately NOT decided here — the loader decides it, with strict=True, because
    mlx_lm renames tensors per architecture and a name test would be a second home for its mapping.
    """
    written = _read_json(out / "config.json")
    quant = written.get("quantization") or {}
    if isinstance(quant, int):  # older converters wrote a bare bit count
        quant = {"bits": quant}
    expected = {
        "bits": int(draft_cfg["q_bits"]),
        "group_size": int(draft_cfg["group_size"]),
        "mode": str(draft_cfg["q_mode"]),
    }
    for key, want in expected.items():
        got = quant.get(key)
        if got is None:
            continue  # a converter that omits the key is judged by the keys it does write; nothing is assumed
        if str(got) != str(want):
            raise SystemExit(
                "specdec_probe: conversion wrote quantization." + key + "=" + str(got)
                + ", config/specdec_m1.yaml requested " + str(want)
            )
    shards = sorted(out.glob("*.safetensors"))
    if not shards:
        raise SystemExit("specdec_probe: conversion produced no *.safetensors in " + str(out))
    out_names: set[str] = set()
    out_bytes = 0
    for shard in shards:
        out_names |= set(_safetensors_header(shard))
        out_bytes += shard.stat().st_size
    src_names: set[str] = set()
    for weight in sorted(src.glob(str(draft_cfg["weight_glob"]))):
        src_names |= set(_safetensors_header(weight))
    # TENSOR ACCOUNTING — reported, never gated. MEASURED 2026-10-31 on the real conversion: 141 source tensors
    # became 357 output tensors, and 16 source names (`…mlp.experts.down_proj/gate_up_proj`) appear NOWHERE
    # under their own name because mlx_lm's architecture sanitize rewrites them to `…mlp.switch_mlp.…`, wraps
    # everything in a `language_model.` module, and adds `.scales`/`.biases` per quantised weight. A name-equality
    # or name-bijection test therefore reports a CORRECT conversion as 16 missing tensors — a false failure, which
    # is worse than no check at all. Reimplementing those renames here would be a SECOND home for mlx_lm's own
    # mapping (D-3034) that goes stale with the next architecture, so tensor completeness is proved the only way
    # it can be proved soundly: by the loader, with strict=True (see _load_probe, called by the convert step).
    out_base = [n for n in out_names if not n.endswith((".scales", ".biases"))]
    accounting = ("tensors " + str(len(src_names)) + " source → " + str(len(out_names))
                  + " output (" + str(len(out_base)) + " unquantised-name + "
                  + str(len(out_names) - len(out_base)) + " scales/biases)")
    src_fp = _tokenizer_fingerprint(src)
    out_fp = _tokenizer_fingerprint(out)
    for key in ("vocab_sha", "merges_sha", "added_sha"):
        if src_fp[key] != out_fp[key]:
            raise SystemExit(
                "specdec_probe: the converted draft's tokenizer differs from the source in " + key
                + " — it could not propose ids the target can verify"
            )
    return (
        "quant=" + json.dumps(quant)
        + " | shards=" + str(len(shards))
        + " | bytes=" + str(out_bytes)
        + " | " + accounting
        + " | tokenizer maps identical"
    )


def _load_probe(out: Path) -> str:
    """Load the converted draft with strict weights — the only SOUND proof that it is usable and complete.

    `strict=True` is the same contract `verify` applies to the source artifact: every tensor in the header is
    consumed and every parameter is set, evaluated through the model's OWN sanitize/rename path — which is why it
    can decide completeness that a name comparison cannot (measured renames: `language_model.` wrapper,
    `mlp.experts.*` → `mlp.switch_mlp.*`, `.scales`/`.biases` per quantised weight). Cheap next to the conversion
    it checks (a 966 M-parameter 4-bit draft is ~0.5 GB), and the check the reviewer named first.
    """
    from mlx_lm.utils import load_model  # noqa: PLC0415

    try:
        _model, _cfg = load_model(out, lazy=False, strict=True)
    except Exception as exc:  # C16: name the failure; an unusable conversion is never reported as OK
        raise SystemExit("specdec_probe: the converted draft does NOT load strict=True — "
                         + type(exc).__name__ + ": " + str(exc)[:400]) from exc
    return "strict=True load OK (every tensor consumed, every parameter set)"


def _stage_draft(cfg: dict[str, Any], dry_run: bool = False) -> Path | None:
    """Build the staging copy whose config declares the aliased model_type, weights symlinked (no copy).

    Every destructive step is preceded by _refuse_unsafe_stage() and the result is passed through
    _verify_stage(), so the converter only ever reads a copy this function has PROVED stands in for the source.
    The alias check runs BEFORE any deletion, so a stale normalisation cannot cost the previous stage.
    Returns the stage path, or None in dry-run (nothing is deleted, created or written).
    """
    draft_cfg = cfg["draft"]
    src = _expand(draft_cfg["source_dir"])
    stage = _expand(draft_cfg["staging_dir"])
    out = _expand(draft_cfg["mlx_out_dir"])
    alias = _alias(cfg)
    if alias is None:
        raise SystemExit("specdec_probe: convert without a declared alias is not supported by this probe")
    declared = _read_json(src / "config.json")
    if str(declared.get("model_type")) != alias["from"]:
        raise SystemExit(
            "specdec_probe: artifact declares model_type="
            + str(declared.get("model_type"))
            + ", config expects "
            + alias["from"]
            + " — the normalisation is stale, fix config/specdec_m1.yaml"
        )
    _refuse_unsafe_stage(stage, src, out, str(draft_cfg["staging_name_prefix"]))
    if dry_run:
        print("dry-run: stage  ", stage, "(exists — would be removed)" if stage.exists() else "(absent — would be created)")
        print("dry-run: write  ", stage / "config.json", "with model_type=", alias["to"])
        for name in draft_cfg["tokenizer_files"]:
            if (src / name).is_file():
                print("dry-run: copy   ", name, "(byte-identical, sha256-checked)")
        for weight in sorted(src.glob(str(draft_cfg["weight_glob"]))):
            print("dry-run: symlink", weight.name, "->", weight)
        print("dry-run: then   ", "mlx_lm.convert →", out)
        print("dry-run: nothing was deleted, created or written")
        return None
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    declared["model_type"] = alias["to"]
    _write_json(stage / "config.json", declared)
    for name in draft_cfg["tokenizer_files"]:
        if (src / name).exists():
            shutil.copy2(src / name, stage / name)
    for weight in sorted(src.glob(str(draft_cfg["weight_glob"]))):
        os.symlink(weight, stage / weight.name)
    print("staged:", stage, "|", _verify_stage(stage, src, draft_cfg, alias))
    return stage


def _cmd_convert(cfg: dict[str, Any], dry_run: bool = False) -> int:
    """Quantise the draft with the upstream mlx_lm converter, from the normalised staging copy."""
    draft_cfg = cfg["draft"]
    stage = _stage_draft(cfg, dry_run=dry_run)
    if stage is None:
        return 0  # dry-run: nothing was deleted, created or written
    src = _expand(draft_cfg["source_dir"])
    out = _expand(draft_cfg["mlx_out_dir"])
    cmd = [
        sys.executable, "-m", "mlx_lm.convert",
        "--hf-path", str(stage),
        "--mlx-path", str(out),
        "-q",
        "--q-bits", str(int(draft_cfg["q_bits"])),
        "--q-group-size", str(int(draft_cfg["group_size"])),
        "--q-mode", str(draft_cfg["q_mode"]),
    ]
    print("run:", " ".join(cmd))
    started = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True)
    print(proc.stdout[-2000:])
    if proc.returncode != 0:
        print(proc.stderr[-4000:])
        raise SystemExit("specdec_probe: convert FAILED (rc=" + str(proc.returncode) + ")")
    converted = _verify_converted(out, src, draft_cfg)
    print(
        "OK convert | model_type=" + str(_read_json(out / "config.json").get("model_type"))
        + " | " + converted
        + " | s=" + str(round(time.perf_counter() - started, 1))
    )
    print("load check | " + _load_probe(out))
    return 0


def _cmd_verify(cfg: dict[str, Any]) -> int:
    """Prove the draft is a legal draft: identical token maps, both models load with strict weights."""
    from mlx_lm.utils import load_model  # noqa: PLC0415

    target = _model_dir(str(cfg["target"]["model_id"]))
    draft_src = _expand(cfg["draft"]["source_dir"])
    print("target:", target)
    print("draft :", draft_src)

    tgt_cfg = _read_json(target / "config.json")
    print("target model_type=" + str(tgt_cfg.get("model_type"))
          + " text.model_type=" + str((tgt_cfg.get("text_config") or {}).get("model_type"))
          + " expect=" + str(cfg["target"]["expect_model_type"]))
    text_cfg = tgt_cfg.get("text_config") or {}
    print("target vocab_size=" + str(text_cfg.get("vocab_size")) + " expect=" + str(cfg["target"]["expect_vocab"]))
    if text_cfg.get("vocab_size") != int(cfg["target"]["expect_vocab"]):
        raise SystemExit("specdec_probe: target vocab drifted from the declared reading")

    gate = _gate_tokenizers(target, draft_src)
    print("tokenizer vocab  : target n=" + str(gate["target"]["vocab_size"]) + " draft n=" + str(gate["draft"]["vocab_size"])
          + " identical=" + str(gate["same"]["vocab"]))
    print("tokenizer merges : target n=" + str(gate["target"]["merges_n"]) + " draft n=" + str(gate["draft"]["merges_n"])
          + " identical=" + str(gate["same"]["merges"]))
    print("added tokens     : target n=" + str(gate["target"]["added_n"]) + " draft n=" + str(gate["draft"]["added_n"])
          + " identical=" + str(gate["same"]["added_tokens"]))
    if not gate["identical"]:
        raise SystemExit("specdec_probe: REFUSED — draft tokenizer is not the target's tokenizer")

    started = time.perf_counter()
    _model, _tcfg = load_model(target, lazy=True)
    print("target strict load: OK | s=" + str(round(time.perf_counter() - started, 1)))

    override = _draft_model_config(cfg, draft_src)
    started = time.perf_counter()
    dm, _ = load_model(draft_src, lazy=False, strict=True, model_config=override)
    import mlx.utils as mxu  # noqa: PLC0415

    n_params = sum(v.size for _, v in mxu.tree_flatten(dm.parameters()))
    print("draft strict load : OK | params=" + str(round(n_params / 1e6, 1)) + "M | alias="
          + (json.dumps(_alias(cfg)) if override is not None else "not needed")
          + " | s=" + str(round(time.perf_counter() - started, 1)))
    print("VERIFY PASS")
    return 0


def _pool_residency() -> dict[str, Any]:
    """Record what was resident during the reading (BUG-803: a bill taken against a crowded pool is pessimistic)."""
    import psutil  # noqa: PLC0415

    rss_gb = 0.0
    for proc in psutil.process_iter(["name", "cmdline", "memory_info"]):
        try:
            cmd = " ".join(proc.info.get("cmdline") or [])
            if "omlx" in cmd.lower():
                rss_gb += (proc.info.get("memory_info").rss if proc.info.get("memory_info") else 0) / 1e9
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {"omlx_rss_gb": round(rss_gb, 2), "host_available_gb": round(psutil.virtual_memory().available / 1e9, 2)}


def _prompts(cfg: dict[str, Any], tokenizer: Any) -> list[dict[str, Any]]:
    """Materialise the declared prompts; `file_head` is truncated to the declared token budget.

    A wrapped prompt (prefix/suffix) is required for a file_head: MEASURED 2026-10-27, a bare source-file head
    makes a chat model emit EOS at token 1, and a 1-token generation yields a nonsense decode rate.
    """
    out: list[dict[str, Any]] = []
    for spec in cfg["bench"]["prompts"]:
        if spec["kind"] == "literal":
            text = str(spec["text"])
        elif spec["kind"] == "file_head":
            body = (ROOT / str(spec["path"])).read_text(encoding="utf-8")
            budget = int(spec["target_tokens"])
            while len(tokenizer.encode(body)) > budget and body:
                body = body[: int(len(body) * 0.95)]
            text = str(spec["prefix"]) + body + str(spec["suffix"])
        else:
            raise SystemExit("specdec_probe: unknown prompt kind " + str(spec["kind"]))
        out.append({"name": str(spec["name"]), "text": text})
    return out


def _cache_refusal(model: Any) -> str | None:
    """Return WHY speculative decoding cannot run on this model, or None when the cache is trimmable.

    WHY this is a measurement and not a guess: `speculative_generate_step` rewinds the cache after a partial
    acceptance, so it hard-refuses a non-trimmable cache. Qwen3.8's hybrid linear-attention layers use
    ArraysCache, which declares no `is_trimmable`, so the refusal is structural — not a flag to flip.
    """
    from mlx_lm.models import cache as mlx_cache  # noqa: PLC0415

    model_cache = mlx_cache.make_prompt_cache(model)
    if mlx_cache.can_trim_prompt_cache(model_cache):
        return None
    blocked = sorted({type(c).__name__ for c in model_cache if not c.is_trimmable()})
    return (
        "REFUSED: target prompt cache is not trimmable ("
        + ", ".join(blocked)
        + ") — mlx_lm speculative draft+verify requires cache rewind after partial acceptance"
    )


def _run_once(model: Any, tokenizer: Any, prompt: str, max_tokens: int, draft_model: Any, num_draft: int) -> dict[str, Any]:
    """One generation, returning the runtime's own prefill/decode readings (never a stopwatch guess)."""
    import mlx.core as mx  # noqa: PLC0415
    from mlx_lm import stream_generate  # noqa: PLC0415

    kwargs: dict[str, Any] = {"max_tokens": max_tokens}
    if draft_model is not None:
        kwargs["draft_model"] = draft_model
        kwargs["num_draft_tokens"] = num_draft
    from_draft = 0
    total = 0
    last = None
    for resp in stream_generate(model, tokenizer, prompt, **kwargs):
        last = resp
        total += 1
        from_draft += 1 if getattr(resp, "from_draft", False) else 0
    mx.clear_cache()
    if last is None:
        raise SystemExit("specdec_probe: stream_generate yielded nothing")
    return {
        "prompt_tokens": int(last.prompt_tokens),
        "prompt_tps": float(last.prompt_tps),
        "generation_tokens": int(last.generation_tokens),
        "generation_tps": float(last.generation_tps),
        "peak_memory_gb": round(float(getattr(last, "peak_memory", 0.0)), 2),
        "draft_share": round(from_draft / total, 4) if total else 0.0,
        "decode_context_tokens": int(last.prompt_tokens) + int(last.generation_tokens),
    }


def _append_receipt(path: Path, rows: list[dict[str, Any]]) -> None:
    """Append rows to the JSONL receipt with an fsync, so a crash cannot leave a half-line (C6)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _cmd_bench(cfg: dict[str, Any], args: argparse.Namespace) -> int:
    """Measure baseline vs draft+verify on the SAME loaded target, at the declared context lengths."""
    from mlx_lm import load  # noqa: PLC0415

    bench = cfg["bench"]
    target = _model_dir(str(cfg["target"]["model_id"]))
    draft_path = _expand(cfg["draft"]["mlx_out_dir"])
    if args.no_draft:
        draft_path = None
    elif not draft_path.exists():
        raise SystemExit(
            "specdec_probe: converted draft missing at " + str(draft_path) + " — run: python3 scripts/specdec_probe.py convert"
        )

    gate = _gate_tokenizers(target, _expand(cfg["draft"]["source_dir"]))
    if not gate["identical"]:
        raise SystemExit("specdec_probe: REFUSED — draft tokenizer differs from the target's")

    print("loading target:", target)
    started = time.perf_counter()
    model, tokenizer = load(str(target))
    print("target loaded | s=" + str(round(time.perf_counter() - started, 1)))

    draft_model = None
    if draft_path is not None:
        print("loading draft:", draft_path)
        started = time.perf_counter()
        draft_model, _ = load(str(draft_path), model_config=_draft_model_config(cfg, draft_path))
        print("draft loaded | s=" + str(round(time.perf_counter() - started, 1)))

    max_tokens = int(args.max_tokens or bench["max_tokens"])
    num_draft = int(args.draft_tokens or bench["num_draft_tokens"])
    repeats = int(args.repeats or bench["repeats"])
    seen_floor = int(bench["seen_floor"])
    min_decode = int(bench["min_decode_tokens"])
    residency = _pool_residency()
    prompts = _prompts(cfg, tokenizer)

    # A refusal is a READING, not a crash: it is recorded in the receipt so nobody can claim draft+verify ran.
    refusal = _cache_refusal(model) if draft_model is not None else None
    if refusal is not None:
        print("DRAFT MODE " + refusal)
    modes: list[tuple[str, Any]] = [("baseline", None)]
    if draft_model is not None and refusal is None:
        modes.append(("draft", draft_model))
    elif draft_model is not None:
        rows_refused = [{
            "name": "*", "mode": "draft", "rep": 0, "num_draft_tokens": num_draft,
            "prompt_tokens": 0, "prompt_tps": None, "prefill_verdict": "n/a",
            "generation_tokens": 0, "decode_context_tokens": 0, "generation_tps": None,
            "draft_share": 0.0, "peak_memory_gb": 0.0, "pool_residency": residency,
            "status": refusal, "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }]
        _append_receipt(ROOT / str(bench["receipt"]), rows_refused)
        print("refusal row appended:", ROOT / str(bench["receipt"]))

    rows: list[dict[str, Any]] = []
    for prompt in prompts:
        for mode, dm in modes:
            _run_once(model, tokenizer, prompt["text"], int(bench["warmup_tokens"]), dm, num_draft)
            readings = [
                _run_once(model, tokenizer, prompt["text"], max_tokens, dm, num_draft) for _ in range(repeats)
            ]
            med = {k: statistics.median([r[k] for r in readings]) for k in readings[0]}
            enough = int(med["generation_tokens"]) >= min_decode
            rows.append({
                "name": prompt["name"],
                "mode": mode,
                "rep": repeats,
                "num_draft_tokens": num_draft if dm is not None else 0,
                "prompt_tokens": int(med["prompt_tokens"]),
                "prompt_tps": round(med["prompt_tps"], 2),
                "prefill_verdict": "comparable" if med["prompt_tokens"] >= seen_floor else "INCOMPARABLE (<seen_floor)",
                "generation_tokens": int(med["generation_tokens"]),
                "decode_context_tokens": int(med["decode_context_tokens"]),
                "generation_tps": round(med["generation_tps"], 3) if enough else None,
                "draft_share": round(med["draft_share"], 4),
                "peak_memory_gb": med["peak_memory_gb"],
                "pool_residency": residency,
                "status": "OK" if enough else "INSUFFICIENT: generation ended at " + str(int(med["generation_tokens"])) + " tokens",
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            })

    print("\n| prompt | mode | prompt_tok | prefill t/s | prefill verdict | decode t/s | decode ctx | draft share | peak GB |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        tps = "n/a" if r["generation_tps"] is None else str(r["generation_tps"])
        print(f"| {r['name']} | {r['mode']} | {r['prompt_tokens']} | {r['prompt_tps']} | {r['prefill_verdict']} | "
              f"{tps} | {r['decode_context_tokens']} | {r['draft_share']} | {r['peak_memory_gb']} |")

    print("\nspeedup (draft / baseline), same prompt:")
    for prompt in prompts:
        pair = {r["mode"]: r for r in rows if r["name"] == prompt["name"]}
        if "draft" in pair and "baseline" in pair:
            base = pair["baseline"]["generation_tps"]
            spec = pair["draft"]["generation_tps"]
            if base and spec:
                print(f"  {prompt['name']}: decode {base} -> {spec} = {round(spec / base, 3)}x | "
                      f"prefill {pair['baseline']['prompt_tps']} -> {pair['draft']['prompt_tps']} = "
                      f"{round(pair['draft']['prompt_tps'] / pair['baseline']['prompt_tps'], 3)}x")
    if refusal is not None:
        print("  no draft mode measured: " + refusal)

    _append_receipt(ROOT / str(bench["receipt"]), rows)
    print("\nreceipt appended:", ROOT / str(bench["receipt"]))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Dispatch the three probe steps."""
    cfg = _cfg()
    parser = argparse.ArgumentParser(description="speculative-decoding probe (MLX, Apple Silicon)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify", help="tokenizer gate + strict loads")
    convert = sub.add_parser("convert", help="quantise the draft from a normalised staging copy")
    convert.add_argument("--dry-run", action="store_true",
                         help="print every delete/copy/symlink the convert would perform, then stop")
    bench = sub.add_parser("bench", help="measure baseline vs draft+verify")
    bench.add_argument("--draft-tokens", type=int, default=None)
    bench.add_argument("--max-tokens", type=int, default=None)
    bench.add_argument("--repeats", type=int, default=None)
    bench.add_argument("--no-draft", action="store_true", help="baseline only (control run)")
    args = parser.parse_args(argv)

    if args.cmd == "verify":
        return _cmd_verify(cfg)
    if args.cmd == "convert":
        return _cmd_convert(cfg, dry_run=bool(args.dry_run))
    return _cmd_bench(cfg, args)


if __name__ == "__main__":
    raise SystemExit(main())
