"""
stamp.py — R14 provenance stamp decorator for pipeline objects.
=================================================================
Authority: CONSTITUTION.md R14, C10, D2282

Usage:
    from pipeline.stamp import stamp, get_git_commit

    @stamp(gen_model="Qwen3-Coder-30B-A3B-Instruct-MLX-4bit")
    def stage2_extract(segments):
        ...

    # Every dict output automatically gets:
    #   schema_version, gen_model, pipeline_commit, taxonomy_version,
    #   manifest_hash (D2282), pipeline_run_id, created_at

    # Manual stamp:
    stamped = stamp_record({"principle_text": "..."}, gen_model="Qwen3-Coder-30B-A3B")

    # Stage SIDECARS (BUG-614/D2485/T-410) — three families, one home, all crash-safe and read-back verified:
    from pipeline.stamp import (stage_code_fingerprint, write_stage_code_fingerprint,
                                write_stage_input_fingerprint)
    write_stage_code_fingerprint(checkpoint, "stage6")            # which CODE wrote this checkpoint
    write_stage_input_fingerprint(checkpoint, "stage6",           # which INPUT FACE it read
                                  {"s5_checkpoint": str(s5), "s5_checkpoint_sha256": digest})

WHERE EACH FAMILY IS READ, so a writer cannot be changed without its reader in view:
    * `<ckpt>.code_fingerprint`          -> check_stage_code_fingerprint / read_stage_code_fingerprint (resume gates)
    * `<ckpt>.input_fingerprint.json`    -> scripts/verify_declared_inputs.py (C-3 hash claim) AND
                                            scripts/check_stage_lineage.py (the S4 -> S5 -> S6 join)
The input declaration's SUFFIX is not spelled here: it is read from
`config/verify_declared_inputs.yaml#fingerprint_suffix`, the config the verifier already scans, so the writer and the
reader cannot drift apart (C12). Every writer in this module goes through `pipeline.io_guard.safe_write` (C6) and then
PARSES ITS OWN BYTES BACK, removing the sidecar when it cannot vouch for it — the honest state is a verified
declaration or none.
"""

import ast
import hashlib
import json
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path

from pipeline.pipeline_paths import SCHEMA_VERSION, TAXONOMY_VERSION

# Memoized: the git commit never changes within a process. Caching here stops
# ~200K subprocess spawns when stamp_record() is called per cluster/singleton in
# S1.5 build_clusters (BUG-144: 27+ min silent grind). Mirrors _PIPELINE_RUN_ID
# and _MANIFEST_HASH singleton pattern.
_GIT_COMMIT: str | None = None


def get_git_commit() -> str:
    """Get current git commit hash (short). Returns 'unknown' if not in git repo.

    Memoized: git rev-parse is a subprocess (~5-10ms); stamp_record() calls
    this once per record, which in S1.5's build_clusters loop is ~200K spawns (~27 min).
    """
    global _GIT_COMMIT
    if _GIT_COMMIT is not None:
        return _GIT_COMMIT
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            _GIT_COMMIT = result.stdout.strip()
            return _GIT_COMMIT
        # C16 (D2491): non-zero exit was previously swallowed silently → R14
        # provenance stamped "unknown" with no trace.
        print(f"   ⚠️  git rev-parse exited {result.returncode}: "
              f"{result.stderr.strip()[:200]!r} — falling back to 'unknown' (C16)",
              file=sys.stderr)
    except Exception as e:
        print(f"   ⚠️  git rev-parse raised {type(e).__name__}: {e} — "
              f"falling back to 'unknown' (C16)", file=sys.stderr)
    _GIT_COMMIT = "unknown"
    return _GIT_COMMIT


def get_pipeline_commit() -> str:
    """Get pipeline commit — uses git if available, else pipeline_paths default."""
    commit = get_git_commit()
    if commit == "unknown":
        from pipeline.pipeline_paths import PIPELINE_COMMIT
        return PIPELINE_COMMIT
    return commit


# Singleton: generated once per process, reused across all calls (P0.9 FIX)
_PIPELINE_RUN_ID: str | None = None


def get_pipeline_run_id() -> str:
    """Return the current pipeline run ID (created once, reused).

    D2335: derive from the pipeline `run_id` (MAXWELL_RUN_ID / config default)
    instead of a fresh `uuid4()` per process. The UUID singleton was generated
    once per *process*, but every stage runs as its own subprocess — so S2, S4,
    and S6 each stamped a different `pipeline_run_id`, breaking R14 lineage
    across stages AND breaking e2e DB scoping (rows were stamped with a UUID
    while `e2e_test.py` filters `WHERE pipeline_run_id = get_run_id()`).
    """
    global _PIPELINE_RUN_ID
    if _PIPELINE_RUN_ID is None:
        from pipeline.pipeline_paths import get_run_id

        run_id = get_run_id() or ""
        # Use the named run_id so pipeline_run_id == run_id across all stage
        # subprocesses (stable lineage + scoping). Fall back to a UUID only if
        # run_id is somehow empty (config always provides `run.default_id`).
        _PIPELINE_RUN_ID = run_id if run_id else uuid.uuid4().hex
    return _PIPELINE_RUN_ID


# D2282: Manifest hash — frozen config fingerprint embedded in every checkpoint.
# Computed once per process from pipeline_manifest section + runtime git_commit.
_MANIFEST_HASH: str | None = None


def _load_manifest() -> dict:
    """D2282: Load pipeline_manifest from config/pipeline_config.yaml.

    BUG-1449/D-3467: the manifest is also where the RUN's engine decode context is folded in, because it is
    the INPUT to `manifest_hash` — the one hook that reaches every record without changing the shape of any
    of them (S4 re-stamps from an explicit field list, S6 inserts into a fixed column set, S5 passes unknown
    keys through). Before this, the drifting engine arm and the byte-identical arm produced the SAME hash,
    so a corpus could not say which one made it.

    No longer swallows: an unreadable config returns nothing from here, and a record stamped with a manifest
    nobody can reproduce is not provenance (C16). It RAISES instead — the D-325 boundary fail-closed branch
    below was previously swallowed by the same `except`, which turned a control into a print.
    """
    import yaml as _yaml
    _cfg_path = Path(__file__).resolve().parent.parent / "config" / "pipeline_config.yaml"
    try:
        with open(_cfg_path, encoding='utf-8') as _f:
            _cfg = _yaml.safe_load(_f) or {}
    except Exception as e:
        raise RuntimeError(
            f"stamp: pipeline_manifest unreadable ({type(e).__name__}: {e}) — refusing to stamp records with "
            f"a manifest nobody can reproduce (C16)") from e
    manifest = _cfg.get("pipeline_manifest", {}) or {}
    # D-318/D-325: a pin is a control only if it is byte-compared IN THE RUN PATH. Folding the
    # bytes of the ruled boundary rules (and the taxonomy) into manifest_hash means an FB
    # classified under different boundary rules cannot carry the same stamp (R14).
    from pipeline.pipeline_paths import PROJECT_ROOT, S4_BOUNDARY_INJECT_ENABLED, S4_BOUNDARY_PATH
    if S4_BOUNDARY_INJECT_ENABLED:
        _bp = PROJECT_ROOT / S4_BOUNDARY_PATH
        if not _bp.exists():
            raise RuntimeError(
                f"D-325: boundary_inject_enabled but {S4_BOUNDARY_PATH} is missing (fail-closed, C16)")
        manifest["_s4_boundary_rules_sha256"] = hashlib.sha256(_bp.read_bytes()).hexdigest()[:16]
    # BUG-1449: the DECLARED engine keys, digested by their EFFECTIVE values (pipeline/engine_policy.py).
    # An unreadable settings file is recorded AS A STATE rather than skipped or raised: it must not hash the
    # same as a measured arm (BUG-457), and it must not brick a stage that only needed a stamp.
    from pipeline.engine_policy import (
        settings_digest,  # noqa: PLC0415 - a config read, not a hot path
    )
    try:
        _digest = settings_digest()
    except (OSError, ValueError) as _exc:
        _digest = f"unreadable:{type(_exc).__name__}"
    manifest["engine_decode_policy"] = {
        "home": "config/engine.yaml#engine.decode_policy",
        "settings_digest": _digest,
        "covers": "only the DECLARED keys' effective values; unrelated engine settings are not provenance",
    }
    return manifest


def get_manifest_hash() -> str:
    """D2282: Compute frozen config manifest hash.

    Combines pipeline_manifest from config with runtime git_commit.
    Returns the same hash for all records in a single pipeline run.
    Any config change → different hash → FB provenance is auditable.
    """
    global _MANIFEST_HASH
    if _MANIFEST_HASH is None:
        manifest = _load_manifest()
        # Add runtime git commit (not in static config)
        manifest["_git_commit"] = get_git_commit()
        # Canonical JSON serialization for deterministic hashing
        manifest_json = json.dumps(manifest, sort_keys=True, default=str)
        _MANIFEST_HASH = hashlib.sha256(manifest_json.encode()).hexdigest()[:16]
    return _MANIFEST_HASH


def stamp_record(
    record: dict,
    gen_model: str | None = None,
    classify_model: str | None = None,
) -> dict:
    """Add provenance stamps to a dict record.

    Args:
        record: Dict to stamp.
        gen_model: Model that generated this record (S2 extraction).
        classify_model: Model that CLASSIFIED this record (S4 taxonomy, D2476).
            Distinct from gen_model — the classifier (gpt-oss) is a different
            family from the generator (Qwen3-Coder) per R5. Omitted (key absent)
            when the record was not classified (e.g. S2-side generation).

    Returns:
        Same dict with added stamp fields including manifest_hash (D2282).
    """
    record["schema_version"] = SCHEMA_VERSION
    record["gen_model"] = gen_model
    if classify_model is not None:
        record["classify_model"] = classify_model
    record["pipeline_commit"] = get_pipeline_commit()
    record["taxonomy_version"] = TAXONOMY_VERSION
    record["manifest_hash"] = get_manifest_hash()  # D2282: config fingerprint
    record["pipeline_run_id"] = get_pipeline_run_id()  # P0.9 FIX: singleton
    record["created_at"] = datetime.now(UTC).isoformat()
    return record


def stamp(gen_model: str | None = None):
    """Decorator: stamp every dict in the returned list.

    Usage:
        @stamp(gen_model="Qwen3-Coder-30B-A3B-Instruct-MLX-4bit")
        def extract_principles(segments: list[dict]) -> list[dict]:
            ...

    The decorated function should return a list[dict]. Each dict gets stamped.
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            result = func(*args, **kwargs)
            if isinstance(result, list):
                return [stamp_record(r, gen_model=gen_model) if isinstance(r, dict) else r for r in result]
            elif isinstance(result, dict):
                return stamp_record(result, gen_model=gen_model)
            return result
        return wrapper
    return decorator


def make_hash_id(*fields: str) -> str:
    """Create a SHA-256 content-based ID from one or more fields.

    Usage:
        fb_id = make_hash_id(name, definition)
        segment_id = make_hash_id(text)
        principle_id = make_hash_id(principle_text)
    """
    combined = "|".join(fields)
    return hashlib.sha256(combined.encode("utf-8")).hexdigest()


# ── BUG-614 (D-2801/D-2805): config-owned stage code fingerprints ──────────
# The pipeline/** lock was re-scoped from an edit-prohibition (will_not_touch) to an
# accountability gate: R5 generator!=verifier review + D-naming + a stage code
# fingerprint. This gate replaces the stale edit prohibition with a mechanism — the
# checkpoint a stage writes is bound to the byte content of the code that produced it,
# so an uncommitted (or committed) edit invalidates a stale resume fail-closed.
# The file list is config-owned (C12: ``{stage_key}.fingerprint_files``), mirroring the
# stage5_verify.py pattern (D-330/BUG-362). An empty/missing list is refused (C16).

_STAGE_CFG: dict | None = None


def _stage_config() -> dict:
    """Load config/pipeline_config.yaml once per process (memoized), mirroring _load_manifest."""
    global _STAGE_CFG
    if _STAGE_CFG is None:
        import yaml as _yaml
        _cfg_path = Path(__file__).resolve().parent.parent / "config" / "pipeline_config.yaml"
        with open(_cfg_path, encoding="utf-8") as _f:
            _STAGE_CFG = _yaml.safe_load(_f) or {}
    return _STAGE_CFG


def _semantic_file_bytes(rel: str, raw: bytes) -> bytes:
    """The bytes a fingerprint file CONTRIBUTES: a normalized semantic AST for Python, raw otherwise.

    BUG-1693: a whole-file byte hash cannot tell a benign edit from a substantive one, so a purely
    cosmetic change — an ``encoding='utf-8'`` argument (the BUG-998/T-114 sweep), a comment, a
    docstring reword, a reflow — moved the fingerprint and forced a full re-run of a stage whose
    behaviour was identical. Measured over a 9-edit matrix (temp/ab_fingerprint_mechanisms.py):
    byte hashing false-blocked on 4 of 4 benign edits; a semantic AST scored 0 false-block AND 0
    false-pass.

    For a ``.py`` file we hash the AST with docstrings and ``encoding=`` keywords dropped (both are
    non-behavioral here: encoding is a no-op on this UTF-8 host and not part of any extraction
    contract), so comments/whitespace/formatting/re-encoding vanish by construction while ANY real
    logic edit (a changed expression, a new branch, a ``.strip()``) still moves the hash. Non-Python
    files — e.g. the ``stage4`` ``config/*.yaml`` fingerprint files — fall back to raw bytes, because
    their whitespace can be semantic. A ``.py``-named file that does not parse also falls back to
    bytes (respect the bytes rather than guess).
    """
    if not rel.endswith(".py"):
        return raw
    try:
        tree = ast.parse(raw.decode("utf-8"))
    except (SyntaxError, UnicodeDecodeError, ValueError):
        return raw
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = node.body
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                node.body = body[1:] or [ast.Pass()]
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.keywords:
            node.keywords = [k for k in node.keywords if k.arg != "encoding"]
    return ast.dump(tree, annotate_fields=True, include_attributes=False).encode("utf-8")


def stage_code_fingerprint(stage_key: str) -> str:
    """BUG-614/BUG-1693: SEMANTIC-content fingerprint of a stage's producing code (config-owned list).

    The file list lives in ``config/pipeline_config.yaml`` under
    ``{stage_key}.fingerprint_files`` (C12). An empty/missing list is refused (C16, fail-closed):
    fingerprinting nothing would silently accept ANY code. Returns a 16-hex SHA-256 prefix over the
    sorted file list, where each Python file contributes its NORMALIZED SEMANTIC AST (not its raw
    bytes — see ``_semantic_file_bytes``) so a benign edit does not block a valid resume while any
    behavioral edit does (BUG-1693).
    """
    stage_cfg = _stage_config().get(stage_key) or {}
    files = list(stage_cfg.get("fingerprint_files") or [])
    if not files:
        raise RuntimeError(
            f"{stage_key}.fingerprint_files is empty — refusing to fingerprint nothing (C16)"
        )
    root = Path(__file__).resolve().parent.parent
    h = hashlib.sha256()
    for rel in sorted(files):
        f = root / rel
        if not f.exists():
            raise RuntimeError(f"{stage_key}.fingerprint_files entry missing: {rel} (C16)")
        h.update(rel.encode())
        h.update(b"\0")
        h.update(_semantic_file_bytes(rel, f.read_bytes()))
        h.update(b"\0")
    return h.hexdigest()[:16]


def stage_code_fingerprint_path(checkpoint_path, *, suffix: str = ".code_fingerprint") -> Path:
    """The sidecar path that stores a checkpoint's producing-code fingerprint.

    ``suffix`` lets a SECOND producer on the SAME checkpoint keep a distinct sidecar
    (BUG-1692): stage2_extract owns ``.code_fingerprint``; stage2_relabel, which rewrites the
    SAME checkpoint's ``extraction_type`` field, owns ``.relabel_code_fingerprint`` — so its
    write can never clobber extract's, and its resume check can never read extract's.
    """
    return Path(str(checkpoint_path) + suffix)


def write_stage_code_fingerprint(checkpoint_path, stage_key: str, *, suffix: str = ".code_fingerprint") -> str:
    """Persist the current code fingerprint beside ``checkpoint_path`` (crash-safe, C6).

    Returns the persisted fingerprint id, or ``""`` when the write could not be VERIFIED.

    R5 (2026-11-14): this writer hand-rolled tempfile → fsync → os.replace and then never read
    its own work back, so it was the one write in the pipeline that could not say whether the
    bytes it persisted were the bytes it composed. It now goes through ``io_guard.safe_write``
    — the repository's verified atomic writer (byte-count checked on disk BEFORE replace, so a
    partial write can never reach the target) — and then PARSES the sidecar back and compares
    the fingerprint id, because a byte count proves the length and not the content.

    A verification failure is LOUD AND NOT FATAL, on D2383's reasoning applied to this artifact:
    the sidecar only makes a later resume REFUSE on code drift, and "absent" is already a
    supported state (``read_stage_code_fingerprint`` returns None; ``check_stage_code_fingerprint``
    fails closed only on a MISMATCH). So an unverifiable write REMOVES the sidecar rather than
    leaving a file nobody can vouch for — the honest state is either a verified fingerprint or
    none — and returns "" so the caller and the operator both see it. The alternative, raising,
    would convert a bad sidecar into a dead 19-hour run.
    """
    fp = stage_code_fingerprint(stage_key)
    sidecar = stage_code_fingerprint_path(checkpoint_path, suffix=suffix)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps({"fingerprint_id": fp, "stage_key": stage_key}, sort_keys=True)

    from pipeline.io_guard import (  # noqa: PLC0415 — import at use, keeps stamp importable alone
        safe_write,
    )

    try:
        # shrink_guard=False: this sidecar is ONE small record, replaced wholesale by design, so
        # the partial-STATE guard (a >10% shrink means a truncated batch) does not apply to it.
        safe_write(sidecar, payload + "\n", shrink_guard=False)
    except (OSError, ValueError) as exc:
        print(
            f"   ⚠️  {sidecar.name} write failed: {type(exc).__name__}: {exc} — NO code fingerprint "
            f"persisted, so a later resume cannot refuse on drift (C16: this is loud, not fatal)",
            file=sys.stderr,
            flush=True,
        )
        return ""

    # VERIFY THE CONTENT, not just the byte count: read back and parse the sidecar that is now on disk.
    try:
        read_back = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        read_back = {"_unreadable": f"{type(exc).__name__}: {exc}"}
    if read_back.get("fingerprint_id") != fp or read_back.get("stage_key") != stage_key:
        print(
            f"   ⚠️  {sidecar.name} read-back MISMATCH: wrote {fp!r}/{stage_key!r}, read "
            f"{read_back.get('fingerprint_id')!r}/{read_back.get('stage_key')!r} — removing the "
            "unverifiable sidecar so no false state survives (C16)",
            file=sys.stderr,
            flush=True,
        )
        try:
            sidecar.unlink()
        except OSError:
            pass
        return ""
    return fp


def read_stage_code_fingerprint(checkpoint_path, *, suffix: str = ".code_fingerprint") -> str | None:
    """Return the stored code fingerprint id, or None when absent/unreadable."""
    sidecar = stage_code_fingerprint_path(checkpoint_path, suffix=suffix)
    if not sidecar.exists():
        return None
    try:
        return (json.loads(sidecar.read_text(encoding="utf-8")) or {}).get("fingerprint_id")
    except Exception:
        return None


# ── D2485 / D-2938 / T-410: a stage DECLARES the INPUT FACE it read ────────
# S5 has declared its S4 input since D2485 (BUG-362), and that declaration is what makes the S4 -> S5
# edge VERIFIABLE rather than assumed. S6 declared nothing: its `.code_fingerprint` carries only
# {fingerprint_id, stage_key} BY DESIGN (it answers "which code wrote this", never "which face"), so the
# S6 -> S5 edge was UNDECLARED. MEASURED 2026-11-23 (scripts/check_stage_lineage.py): 1,049 S6 rows could
# not be attributed for six weeks because nothing recorded which S5 bytes S6 read.
#
# THE CONVENTION IS NOT THIS FILE'S TO INVENT (C12). `scripts/verify_declared_inputs.py` already scans every
# `<x>.input_fingerprint.json` under `knowledge pipeline` and verifies that a key naming a path pairs with
# `<key>_sha256`. So the payload below obeys THAT reader, and the SUFFIX is read from THAT reader's config
# (`config/verify_declared_inputs.yaml#fingerprint_suffix`) instead of becoming a third literal in the tree.

_INPUT_CFG: dict | None = None


def _input_fingerprint_config() -> dict:
    """Load config/verify_declared_inputs.yaml once per process (memoized) - the verifier's OWN config."""
    global _INPUT_CFG
    if _INPUT_CFG is None:
        import yaml as _yaml
        cfg_path = Path(__file__).resolve().parent.parent / "config" / "verify_declared_inputs.yaml"
        with open(cfg_path, encoding="utf-8") as fh:
            _INPUT_CFG = _yaml.safe_load(fh) or {}
    return _INPUT_CFG


def input_fingerprint_suffix() -> str:
    """The sidecar suffix, taken from the config the VERIFIER reads, so writer and reader cannot drift (C12).

    An empty/missing key is refused (C16): a writer that invents its own sidecar name would land a file
    the verifier never scans, which is the "declared, not wired" class this module exists to remove.
    """
    suffix = str(_input_fingerprint_config().get("fingerprint_suffix") or "").strip()
    if not suffix:
        raise RuntimeError(
            "verify_declared_inputs.yaml#fingerprint_suffix is empty - refusing to invent a sidecar name (C16)"
        )
    return suffix


def stage_input_fingerprint_path(checkpoint_path) -> Path:
    """Where a stage declares the INPUT FACE it read: beside its checkpoint, under the verifier's suffix."""
    return Path(str(checkpoint_path) + input_fingerprint_suffix())


def write_stage_input_fingerprint(
    checkpoint_path,
    stage_key: str,
    inputs: dict,
    *,
    informational: dict | None = None,
) -> str:
    """Declare the input face a checkpoint was computed against. Returns the fingerprint id, or ``""``.

    ``inputs`` must obey the verifier's convention: a key naming a path pairs with ``<key>_sha256``. The
    digest is expected to have been taken over the EXACT bytes the stage parsed (see
    ``stage6_commit.load_stage5_fbs_with_digest``), because a digest taken in a second read cannot vouch
    for the rows that were actually used.

    Crash-safe through ``io_guard.safe_write`` (C6, BUG-1240: one temp-name home) and VERIFIED by parsing
    the file back, because a byte count proves the length and not the content. An unverifiable write REMOVES
    the sidecar rather than leaving a file nobody can vouch for (the same reasoning as
    ``write_stage_code_fingerprint``): the honest state is either a verified declaration or none.
    """
    canonical = json.dumps(inputs, sort_keys=True, default=str)
    fp = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    sidecar = stage_input_fingerprint_path(checkpoint_path)
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "1",
        "fingerprint_id": fp,
        "stage_key": stage_key,
        "input": inputs,
        "informational": dict(informational or {}),
    }

    from pipeline.io_guard import (  # noqa: PLC0415 - import at use, keeps stamp importable alone
        safe_write,
    )

    try:
        # shrink_guard=False: one small record, replaced wholesale by design (a fingerprint legitimately
        # SHRINKS when an upstream face does), so the partial-STATE guard does not apply to it.
        safe_write(sidecar, json.dumps(payload, sort_keys=True, default=str) + "\n", shrink_guard=False)
    except (OSError, ValueError) as exc:
        print(
            f"   ⚠️  {sidecar.name} write failed: {type(exc).__name__}: {exc} - NO input declaration "
            f"persisted, so the {stage_key} -> upstream edge cannot be verified (C16: loud, not fatal)",
            file=sys.stderr,
            flush=True,
        )
        return ""

    try:
        read_back = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        read_back = {"_unreadable": f"{type(exc).__name__}: {exc}"}
    if read_back.get("fingerprint_id") != fp or read_back.get("stage_key") != stage_key:
        print(
            f"   ⚠️  {sidecar.name} read-back MISMATCH (wrote {fp[:16]}/{stage_key}, read "
            f"{str(read_back.get('fingerprint_id'))[:16]}/{read_back.get('stage_key')}) - removing the "
            "unverifiable declaration so no false state survives (C16)",
            file=sys.stderr,
            flush=True,
        )
        try:
            sidecar.unlink()
        except OSError:
            pass
        return ""
    return fp


def read_stage_input_fingerprint(checkpoint_path) -> dict | None:
    """Return a stage's declared input fingerprint document, or None when absent/unreadable."""
    sidecar = stage_input_fingerprint_path(checkpoint_path)
    if not sidecar.exists():
        return None
    try:
        doc = json.loads(sidecar.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def check_stage_code_fingerprint(checkpoint_path, stage_key: str, *, suffix: str = ".code_fingerprint") -> None:
    """BUG-614: refuse to resume a checkpoint whose producing code has drifted.

    Fail-closed ONLY on a mismatch — a stored fingerprint that no longer equals the
    current code. A checkpoint with NO sidecar (legacy, pre-BUG-614) is allowed to
    resume unchanged: the mechanism is introduced incrementally without forcing a
    re-run of every legacy checkpoint.
    """
    stored = read_stage_code_fingerprint(checkpoint_path, suffix=suffix)
    if stored is None:
        return
    current = stage_code_fingerprint(stage_key)
    if stored != current:
        raise RuntimeError(
            f"{stage_key} code fingerprint mismatch for {checkpoint_path}: "
            f"stored {stored} != current {current} — the producing code changed since "
            f"this checkpoint was written; re-run the stage (or --force) rather than "
            f"silently resuming a stale checkpoint (BUG-614/C16)"
        )
