#!/usr/bin/env python3
"""scripts/r5_review_gate.py - deterministic layers FIRST, then ONE advisory reviewer (D-2962, BUG-738).

THE PROBLEM THIS RETIRES (measured, not asserted). R5 review was a single LLM pass. governance/r5_reviews.jsonl
holds 43 verdicts: 30 APPROVE / 6 REJECT / 4 INSUFFICIENT / 3 UNPARSED. Seven of 43 (16%) were not decisions at
all, and every UNPARSED was a TRUNCATION of the verdict JSON. Two of those modes are mechanical, so the model
was being asked questions a machine answers exactly and for free.

THE ORDER IS THE FIX:
  1. DETERMINISTIC (0 LLM calls, declared in config/r5_review_gate.yaml): syntax (compile), lint (ruff),
     C11/C12 (scripts/pre_commit_gate.py). A fatal layer FAILS CLOSED - the file is never sent to a reviewer,
     because a file that does not compile is not reviewable.
  2. ADVISORY: scripts/r5_code_review.py is INVOKED (never re-implemented) with the deterministic evidence
     attached as context, and a budget large enough that the verdict JSON cannot be truncated.

WHY A SEPARATE SCRIPT AND NOT A FLAG ON r5_code_review.py: the verdict rule (a verdict is evidence only when
that script produced it) must not move. This gate is an ORCHESTRATOR plus a receipt, and it restates no verdict
of its own (D-2646).

USAGE
  python3 scripts/r5_review_gate.py --file scripts/foo.py                 # deterministic + reviewer
  python3 scripts/r5_review_gate.py --file scripts/foo.py --no-llm        # deterministic only (offline / CI)
  python3 scripts/r5_review_gate.py --selftest                            # known-answer controls, no LLM, no network
Exit: 0 all deterministic pass and the reviewer APPROVEd | 1 a fatal layer failed or the reviewer REJECTed |
      2 the reviewer was indecisive (INSUFFICIENT / UNPARSED) - LOUD, and never readable as approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from fnmatch import fnmatch
from pathlib import Path

import yaml

REPO: Path = Path(__file__).resolve().parents[1]
CONFIG: Path = REPO / "config" / "r5_review_gate.yaml"
SKIP_MARKERS: tuple = ("no module named", "command not found", "not found")
STATUS_PASS: str = "PASS"
STATUS_FINDINGS: str = "FINDINGS"
STATUS_FAIL: str = "FAIL"
STATUS_NA: str = "N/A"
STATUS_SKIPPED: str = "SKIPPED"
#: NOT a verdict about the code: the layer could not be RUN under a declared instrument. It is loud and
#: never fatal (BUG-457 assigns 2 to "unmeasured"), and it exists so that "we could not say" can never
#: be printed as "we said OK" (BUG-1225).
STATUS_UNMEASURED: str = "UNMEASURED"
VERDICT_LAYER_FAIL: str = "LAYER_FAIL"
VERDICT_BY_RC: dict = {0: "APPROVE", 1: "REJECT", 2: "INDECISIVE"}
VERDICT_NO_VERDICT: str = "INDECISIVE"
VERDICT_SIZE_GUARD: str = "INDECISIVE(SIZE_GUARD)"


def verdict_of(rc: int, journal_gained_verdict: bool) -> str:
    """The VERDICT RULE: an exit code is not a verdict (D-2962/BUG-738, hardened by BUG-746).

    A reviewer's exit code says HOW its process ENDED, not WHAT it decided. The model call can raise (measured
    2026-10-12: HTTP 400 from the oMLX server on a 152,853-char source), time out, or die after printing nothing,
    and every one of those exits non-zero - so an rc-only rule records a CRASH as a REJECT. The other direction is
    worse: an rc with no verdict text would be read as an APPROVAL. A verdict exists ONLY when
    scripts/r5_code_review.py WROTE one to its journal for this file and digest, so:
      rc 0 + a journal verdict -> APPROVE | rc 1 + a journal verdict -> REJECT
      rc 2 + a journal verdict -> INDECISIVE | NO journal verdict -> INDECISIVE, whatever the rc
    """
    if not journal_gained_verdict:
        return VERDICT_NO_VERDICT
    return VERDICT_BY_RC.get(rc, "INDECISIVE")


def journal_has_verdict(journal: Path, rel: str, digest16: str) -> bool:
    """Whether the reviewer's journal holds a verdict line for THIS file and digest (the verdict's ONE home)."""
    if not journal.exists():
        return False
    for line in journal.read_text(encoding="utf-8").splitlines()[-50:]:
        if not line.strip():
            continue
        try:
            entry: dict = json.loads(line)
        except Exception:  # noqa: BLE001 - a malformed line is not a verdict, and must not stop the scan
            continue
        if str(entry.get("file")) == rel and str(entry.get("sha256_16")) == digest16:
            return True
    return False


def load_config(path: Path = CONFIG) -> dict:
    """Load the gate declaration. A missing or partial config is a FAULT, never a silent default (C12/C16)."""
    if not path.exists():
        raise SystemExit("FAIL-CLOSED: " + str(path) + " missing - the gate has no declaration to run")
    cfg: dict = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for key in ("layers", "tiers", "tier_by_path", "reviewer_script", "verdict_journal", "receipt", "task", "exit"):
        if key not in cfg:
            raise SystemExit("FAIL-CLOSED: config key missing: " + key)
    for name, tier in cfg["tiers"].items():
        if not str(tier.get("reviewer") or "").strip():
            raise SystemExit("FAIL-CLOSED: tier has no reviewer: " + name)
        if int(tier.get("max_tokens") or 0) < 256:
            raise SystemExit("FAIL-CLOSED: tier budget too small to hold a verdict: " + name)
        if int(tier.get("max_source_chars") or 0) < 1000:
            raise SystemExit("FAIL-CLOSED: tier has no usable source cap (max_source_chars): " + name
                             + " - without it a source too large for the reviewer's context is sent anyway and the"
                             + " resulting HTTP 400 is indistinguishable from a rejection (BUG-746)")
    return cfg


def tier_for(rel: str, cfg: dict) -> str:
    """Path -> tier by the declared rules; the LAST match wins so the config can declare a catch-all first."""
    tier = None
    for rule in cfg["tier_by_path"]:
        if fnmatch(rel, rule["match"]):
            tier = rule["tier"]
    if tier is None or tier not in cfg["tiers"]:
        raise SystemExit("FAIL-CLOSED: no declared tier for " + rel)
    return tier


def digest(path: Path) -> str:
    """First 16 hex chars of the file sha256 - the identity a receipt and a verdict share."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


PIN_CONFIG: Path = REPO / "config" / "pipeline_config.yaml"
PIN_KEY: str = "run.python_bin"
_PIN: dict = {}


def _read_pin(config: Path) -> tuple[str, str]:
    """(absolute interpreter, why-it-is-absent) read from the ONE key that owns it."""
    try:
        declared = yaml.safe_load(config.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        return "", f"{config.relative_to(REPO)} is unreadable ({type(exc).__name__})"
    value = str(((declared.get("run") or {}).get(PIN_KEY.split(".", 1)[1])) or "").strip()
    if not value:
        return "", f"{config.relative_to(REPO)}#{PIN_KEY} declares no value"
    path = Path(value).expanduser()
    if not path.is_file():
        return "", f"{config.relative_to(REPO)}#{PIN_KEY} names {value!r}, which is not a file"
    return str(path), ""


def python_pin(config: Path = PIN_CONFIG) -> tuple[str, str]:
    """(pin, why) for the interpreter a bare `python3` layer must run under — the DECLARED one.

    MEASURED 2026-11-03 (BUG-1225): this gate ALREADY substituted an interpreter for a bare `python3`, and what it
    substituted was `sys.executable` — whatever `python3` happened to START the gate. That moved the ambiguity up a
    level instead of removing it. On this host the ambient `python3` has been seen as
    /opt/homebrew/opt/python@3.14/bin/python3.14 (ruff 0.17.3: "All checks passed!") and as
    /Users/barn/miniforge3/bin/python3 (ruff 0.15.17: I001 on the same file), so the lint layer's verdict was a
    property of the calling shell rather than of the code. The pin is NOT declared here: it is read from the key
    that already owns it (config/pipeline_config.yaml#run.python_bin — BUG-607's canonical stage interpreter), so
    there is no second copy to drift (C12).
    """
    if config not in _PIN:
        _PIN[config] = _read_pin(config)
    return _PIN[config]


def resolve_interpreter(argv0: str, pin: str, why: str = "") -> tuple[str, str]:
    """(the interpreter this argv must run under, fault). PURE, so a control can hold it to account.

    '' fault means the layer may run. A non-empty fault is CANNOT MEASURE (D-3273): a layer may not claim PASS under
    an interpreter nobody declared, and it may not fall back to the ambient one either — a fallback that works on
    this host and quietly degrades on the next is the BUG-1000 shape inside the gate (BUG-1065 measured exactly
    that shape once already).
    """
    if argv0 not in ("python3", "python"):
        return argv0, ""
    if pin:
        return pin, ""
    return "", ("this layer declares a bare '" + argv0 + "' and the declared pin "
                "(config/pipeline_config.yaml#run.python_bin) " + (why or "is unreadable") +
                " — the deciding interpreter would be whatever shell started the gate (BUG-1225)")


def layer_arbiter() -> dict:
    """The instrument that will decide the deterministic layers, named — printed AND recorded."""
    pin, why = python_pin()
    ruff = "UNMEASURED: the pin did not resolve"
    if pin:
        try:
            proc = subprocess.run([pin, "-m", "ruff", "--version"], capture_output=True, text=True, timeout=120)
            ruff = (proc.stdout or proc.stderr or "").strip().splitlines()[0] if proc.returncode == 0 else \
                f"UNMEASURED: rc={proc.returncode}"
        except (OSError, subprocess.TimeoutExpired) as exc:
            ruff = f"UNMEASURED: {type(exc).__name__}"
    return {"python": pin or "UNRESOLVED", "source": f"config/pipeline_config.yaml#{PIN_KEY}",
            "ruff": ruff, "why": why}


def run_layer(layer: dict, target: str) -> dict:
    """Run ONE declared deterministic layer and classify it. Never raises: a layer is data."""
    name: str = layer["name"]
    if not any(fnmatch(target, pat) for pat in layer.get("applies") or ["*"]):
        return {"name": name, "status": STATUS_NA, "rc": None, "detail": "not applicable to this path"}
    argv: list = [str(a).replace("{file}", target) for a in layer["argv"]]
    # THE FORM DECLARED IS THE FORM RUN (BUG-842), and a bare `python3` is the AMBIENT one: measured 2026-10-27, a
    # gate started by the repo interpreter still ran its layers under /Library/Developer/CommandLineTools/usr/bin/
    # python3, so `ruff` was absent (layer SKIPPED) and PyYAML was absent (c11_c12 FINDINGS - a repo-wide layer
    # reporting a defect the reviewed file did not cause).
    # CORRECTED IN PLACE 2026-11-03 (BUG-1225, quoting the old wording): this block substituted `sys.executable` —
    # "the interpreter that LOADED this gate, which is by construction the one that has the gate's own
    # dependencies". That is true and it is also the defect: the gate inherits an identity from its CALLER, so the
    # deciding ruff was whichever `python3` the shell resolved, and two of them disagreed on one file. A letter that
    # differs from the pin now reads UNMEASURED instead of picking a winner.
    if argv and argv[0] in ("python3", "python"):
        pin, why = python_pin()
        argv[0], fault = resolve_interpreter(argv[0], pin, why)
        if fault:
            return {"name": name, "status": STATUS_UNMEASURED, "rc": None, "detail": fault}
    if shutil.which(argv[0]) is None and layer.get("optional"):
        return {"name": name, "status": STATUS_SKIPPED, "rc": None, "detail": argv[0] + " not on PATH"}
    try:
        proc = subprocess.run(argv, cwd=str(REPO), capture_output=True, text=True, timeout=300)
    except FileNotFoundError:
        if layer.get("optional"):
            return {"name": name, "status": STATUS_SKIPPED, "rc": None, "detail": argv[0] + " not found"}
        return {"name": name, "status": STATUS_FAIL, "rc": 127, "detail": argv[0] + " not found"}
    stderr_tail: str = (proc.stderr or "").strip().splitlines()[-1] if (proc.stderr or "").strip() else ""
    detail: str = stderr_tail or ((proc.stdout or "").strip().splitlines()[0] if (proc.stdout or "").strip() else "")
    if proc.returncode == 0:
        return {"name": name, "status": STATUS_PASS, "rc": 0, "detail": detail}
    if layer.get("optional") and any(m in (proc.stderr or "").lower() for m in SKIP_MARKERS):
        return {"name": name, "status": STATUS_SKIPPED, "rc": proc.returncode, "detail": detail}
    return {"name": name, "status": STATUS_FAIL if layer.get("fatal") else STATUS_FINDINGS,
            "rc": proc.returncode, "detail": detail}


def append_jsonl(path: Path, record: dict) -> None:
    """Append ONE receipt line through the repository's ONE appender (D-2646).

    CORRECTED IN PLACE 2026-11-04 (BUG-1247) - the previous body was WEAKER THAN ITS OWN DOCSTRING, which is
    the slop class this repo files rather than tolerates. It claimed "fsync'd" and wrote through a BUFFERED
    text handle that only `flush()`ed: a flush hands bytes to the kernel and a crash before the kernel's own
    writeback loses the row, so the durability the docstring promised was exactly the window it left open. The
    concurrency half is worse and was the reason to look: a record larger than the 8 KiB buffer is emitted as
    more than one `write()` syscall, so two reviewers running at once can INTERLEAVE inside a single line and
    produce one unparseable row instead of two good ones - a receipt that is evidence only until the review
    tail is parallelised.

    The fix is not a third appender. `pipeline.io_guard.PrincipleJournal` is the repo's verified one
    (O_APPEND, looped `os.write` that raises on a short append, `os.fsync` before returning, D2177), and it is
    ALREADY what `scripts/r5_code_review.py` writes the VERDICT journal with - so the two halves of one gate
    receipt now share one implementation instead of two of different strength sitting in the same directory.

    The import is DEFERRED to the call site on purpose: `pipeline.*` is importable only once REPO is on
    sys.path, and REPO is derived from __file__ at module load - a top-level import here would either need the
    cwd to be the repo root or an E402 suppression, and both are ways of making the script's correctness depend
    on how it was invoked. Ruff is right to refuse that block order; the seam moves instead of the rule.
    """
    sys.path.insert(0, str(REPO))
    from pipeline.io_guard import PrincipleJournal

    PrincipleJournal(path).append(record)


def evidence_file(rel: str, layers: list, cfg: dict) -> Path:
    """Write the MACHINE-PROVED facts the reviewer is told, so it never spends budget re-deciding them."""
    lines: list = [
        "DETERMINISTIC LAYERS ALREADY RUN BY scripts/r5_review_gate.py on " + rel + " (do not re-report these):",
    ]
    for layer in layers:
        lines.append("  - " + layer["name"] + ": " + layer["status"]
                     + (" (rc " + str(layer["rc"]) + ")" if layer["rc"] is not None else "")
                     + (" - " + layer["detail"][:200] if layer.get("detail") else ""))
    lines.append("")
    lines.append("Reviewer question: " + str(cfg["task"]).strip())
    lines.append("Your job is the RESIDUE: semantics, safety, irreversibility, silent failure, self-verification.")
    handle = Path(tempfile.gettempdir()) / ("r5_gate_evidence_" + rel.replace("/", "_") + ".txt")
    handle.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    return handle


def rel_or_absolute(path: Path) -> str:
    """A path as the receipt should name it: repo-relative when it lives in the repo, absolute when it does not."""
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path.resolve())


def context_census(paths: list) -> tuple[list, list]:
    """Every --context-file input as {path, sha256_16, bytes}, plus a FAULT for any that cannot be accounted for.

    WHY (BUG-1186, measured 2026-11-02). `--context-file` was passed straight through to the reviewer and recorded
    NOWHERE, so two receipts for the same file+digest were indistinguishable - one produced with a specification in
    front of the model and one without. The risk is ASYMMETRIC: supplying a specification can only make a verdict
    EASIER to reach, so an unrecorded context is precisely the field a later reader would need in order to DISCOUNT
    the verdict, and the one field they cannot see. The digest is what makes it reproducible: a path can be edited
    or deleted, a digest cannot be edited into agreement with it.
    An input that does not exist is a FAULT and never a silent omission (C16): a review that proceeds while the
    evidence it was told to read is absent produces a verdict whose inputs no longer exist, which is worse than one
    that never claimed any.
    """
    rows: list = []
    faults: list = []
    for raw in paths or []:
        path: Path = Path(str(raw))
        if not path.is_absolute():
            path = REPO / str(raw)
        if not path.is_file():
            faults.append(str(raw) + ": a declared context input that does not exist - the reviewer would have been "
                          "asked to read a file the receipt could not name, and a verdict whose inputs are absent "
                          "is not reproducible (BUG-1186)")
            continue
        rows.append({"path": rel_or_absolute(path), "sha256_16": digest(path), "bytes": path.stat().st_size})
    return rows, faults


def gate_one(rel: str, cfg: dict, tier_name: str, no_llm: bool, context: list, max_tokens: int) -> dict:
    """Run the layers for ONE file, then invoke the declared reviewer unless a fatal layer failed."""
    path: Path = (REPO / rel).resolve()
    if not path.exists():
        raise SystemExit("FAIL-CLOSED: no such file: " + rel)
    #: BUG-1186: the inputs of the verdict are READ BEFORE anything is reviewed, and a missing one REFUSES the
    #: whole gate. Placing it here means every exit path below - layer fail, --no-llm, size guard, reviewer - records
    #: the same context, so no branch can write a receipt that is silent about what the reviewer was shown.
    context_rows, context_faults = context_census(context)
    if context_faults:
        raise SystemExit("FAIL-CLOSED (" + "scripts/r5_review_gate.py" + "): " + "; ".join(map(str, context_faults)))
    layers: list = [run_layer(layer, rel) for layer in cfg["layers"]]
    fatal: list = [layer["name"] for layer in layers if layer["status"] == STATUS_FAIL]
    record: dict = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "gate": "r5_review_gate",
        "decision": cfg["decision"],
        "file": rel,
        "sha256_16": digest(path),
        "tier": tier_name,
        "reviewer": cfg["tiers"][tier_name]["reviewer"],
        "layers": layers,
        "fatal_layers": fatal,
        "context_files": context_rows,
        "context_supplied": bool(context_rows),
        # BUG-1225: WHAT decided the deterministic layers, recorded rather than printed, so a
        # disagreement between two implementations is readable in the artifact that carries the verdict.
        "layer_arbiter": layer_arbiter(),
    }
    for layer in layers:
        print("  layer  " + layer["name"].ljust(9) + layer["status"].ljust(9)
              + ("rc=" + str(layer["rc"]) if layer["rc"] is not None else "")
              + ("  " + layer["detail"][:110] if layer.get("detail") else ""))
    if fatal:
        record["verdict"] = VERDICT_LAYER_FAIL
        record["verdict_exit"] = cfg["exit"]["fail"]
        append_jsonl(REPO / cfg["receipt"], record)
        print("  VERDICT  " + VERDICT_LAYER_FAIL + " (fatal layer: " + ", ".join(fatal)
              + ") - no verdict recorded, the file is not reviewable until it compiles and satisfies C11/C12")
        return record
    if no_llm:
        record["verdict"] = "LAYERS_ONLY"
        record["verdict_exit"] = cfg["exit"]["approve"]
        append_jsonl(REPO / cfg["receipt"], record)
        print("  VERDICT  LAYERS_ONLY (--no-llm: the reviewer was not invoked, this is NOT an approval of the code)")
        return record
    # BUG-746 (deterministic, 0 model calls): a source too large for the reviewer's context is REFUSED HERE rather
    # than sent. MEASURED 2026-10-12: 98,664 chars returned a verdict (pipeline/stage6_commit.py, APPROVE) while
    # 152,853 chars (pipeline/stage4_merge.py) returned HTTP 400 from the oMLX server - a crash whose exit code was
    # recorded as REJECT with no verdict text and no journal line, i.e. the repo's largest module could not be
    # reviewed at all and the failure looked like a decision. The cap is declared per tier (config-first) and sits
    # UNDER the largest measured success rather than guessing the true context limit: refusing is fail-safe,
    # fabricating a verdict is not. The unit of review for such a file is the CHANGE (a diff).
    cap: int = int(cfg["tiers"][tier_name]["max_source_chars"])
    source_chars: int = path.stat().st_size
    if source_chars > cap:
        record["verdict"] = VERDICT_SIZE_GUARD
        record["verdict_exit"] = cfg["exit"]["indecisive"]
        record["size_guard"] = {"source_chars": source_chars, "max_source_chars": cap}
        append_jsonl(REPO / cfg["receipt"], record)
        print("  VERDICT  " + VERDICT_SIZE_GUARD + " (0 model calls): " + str(source_chars) + " chars exceeds the"
              " declared cap " + str(cap) + " for tier '" + tier_name + "'. NO verdict was recorded: this source"
              " cannot be sent to " + str(cfg["tiers"][tier_name]["reviewer"]) + " without the model returning"
              " HTTP 400, and a crash is not a decision. Review the CHANGE (its diff) instead of the whole file.")
        return record
    evidence: Path = evidence_file(rel, layers, cfg)
    #: The DERIVED evidence file is a context input too, and it is the one the reviewer is always shown, so it is
    #: recorded on the same footing. It lives in the temp dir by design (it is regenerated per run and must not
    #: become a repo artifact), so its digest names bytes that this receipt alone can vouch for.
    record["evidence_file"] = {"path": str(evidence), "sha256_16": digest(evidence),
                               "bytes": evidence.stat().st_size}
    reviewer_argv: list = [
        sys.executable, str(REPO / cfg["reviewer_script"]),
        "--file", rel,
        "--reviewer", str(cfg["tiers"][tier_name]["reviewer"]),
        "--task", str(cfg["task"]).strip(),
        "--max-tokens", str(max_tokens),
        "--out", str(cfg["verdict_journal"]),
        "--context-file", str(evidence),
    ]
    for extra in context:
        reviewer_argv += ["--context-file", str(extra)]
    print("  reviewer " + str(cfg["tiers"][tier_name]["reviewer"]) + "  budget " + str(max_tokens) + " tokens")
    proc = subprocess.run(reviewer_argv, cwd=str(REPO), capture_output=True, text=True, timeout=1800)
    for line in (proc.stdout or "").strip().splitlines():
        print("  " + line)
    # BUG-746: a VERDICT exists only if the reviewer WROTE one for this file+digest - never because a process
    # exited 0 or 1. A crash, a timeout or an empty stdout must not be readable as a decision in either direction.
    gained: bool = journal_has_verdict(REPO / cfg["verdict_journal"], rel, str(record["sha256_16"]))
    record["verdict"] = verdict_of(proc.returncode, gained)
    record["verdict_exit"] = (cfg["exit"]["approve"] if record["verdict"] == "APPROVE"
                              else cfg["exit"]["fail"] if record["verdict"] == "REJECT"
                              else cfg["exit"]["indecisive"])
    record["reviewer_rc"] = proc.returncode
    record["verdict_recorded_by_reviewer"] = gained
    record["verdict_journal"] = cfg["verdict_journal"]
    if not gained:
        for line in (proc.stderr or "").strip().splitlines()[-6:]:
            print("  reviewer stderr: " + line[:200])
        record["reviewer_stderr_tail"] = (proc.stderr or "").strip().splitlines()[-1:] or []
        print("  NOTICE (C16): the reviewer recorded NO verdict for this file+digest, so this is INDECISIVE - an"
              " exit code says how the process ENDED, not what it decided. A crash must never be read as a"
              " rejection (BUG-746).")
    append_jsonl(REPO / cfg["receipt"], record)
    print("  receipt  " + cfg["receipt"] + " (append-only)")
    return record


def selftest() -> int:
    """Known-answer controls (D-355: a control must assert the state it is in). No LLM, no network."""
    cfg: dict = load_config()
    tmp: Path = Path(tempfile.mkdtemp(prefix="r5_gate_selftest_"))
    good: Path = tmp / "good.py"
    good.write_text("def add(a: int, b: int) -> int:" + chr(10) + "    return a + b" + chr(10), encoding="utf-8")
    truncated: Path = tmp / "truncated.py"
    truncated.write_text("def add(a: int, b: int) -> int:" + chr(10) + "    return a + (b" + chr(10), encoding="utf-8")
    syntax_layer: dict = next(layer for layer in cfg["layers"] if layer["name"] == "syntax")
    results: list = []

    def check(label: str, ok: bool, got: object) -> None:
        results.append(ok)
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    check("a good file PASSES the syntax layer", run_layer(syntax_layer, str(good))["status"] == STATUS_PASS,
          run_layer(syntax_layer, str(good))["status"])
    check("a TRUNCATED file FAILS the syntax layer (this is the 3 UNPARSED verdicts of BUG-738)",
          run_layer(syntax_layer, str(truncated))["status"] == STATUS_FAIL,
          run_layer(syntax_layer, str(truncated))["status"])
    check("an undeclared path still resolves to a declared tier (catch-all present)",
          tier_for("governance/whatever.md", cfg) in cfg["tiers"], tier_for("governance/whatever.md", cfg))
    check("scripts/* resolves to the DEEP tier", tier_for("scripts/r5_review_gate.py", cfg) == "deep",
          tier_for("scripts/r5_review_gate.py", cfg))
    check("every tier declares a reviewer and a budget that can hold a verdict",
          all(str(t.get("reviewer") or "").strip() and int(t.get("max_tokens") or 0) >= 256 for t in cfg["tiers"].values()),
          {name: t["max_tokens"] for name, t in cfg["tiers"].items()})
    check("the Qwen-lineage model is DECLARED not-a-candidate (R5 family rule)",
          "Qwen3.8-27B-MLX-4bit" in (cfg["tiers"]["deep"].get("not_candidates") or []),
          cfg["tiers"]["deep"].get("not_candidates"))
    check("the verdict journal is the ONE home the reviewer script writes",
          cfg["verdict_journal"] == "governance/r5_reviews.jsonl", cfg["verdict_journal"])
    # BUG-746: the verdict rule itself, both directions of the lie it had. An exit code is how a process ENDED.
    check("an exit code WITH a reviewer verdict is read as it reads (0 APPROVE / 1 REJECT / 2 INDECISIVE)",
          [verdict_of(0, True), verdict_of(1, True), verdict_of(2, True)] == ["APPROVE", "REJECT", "INDECISIVE"],
          [verdict_of(0, True), verdict_of(1, True), verdict_of(2, True)])
    check("a NON-ZERO exit with NO verdict is INDECISIVE, never a fabricated REJECT (the 2026-10-12 crash)",
          verdict_of(1, False) == "INDECISIVE", verdict_of(1, False))
    check("a ZERO exit with NO verdict is INDECISIVE, never a fabricated APPROVE",
          verdict_of(0, False) == "INDECISIVE", verdict_of(0, False))
    check("an unknown exit with NO verdict is INDECISIVE",
          verdict_of(137, False) == "INDECISIVE", verdict_of(137, False))
    check("every tier declares a source cap that a reviewer can actually be sent (BUG-746)",
          all(int(t.get("max_source_chars") or 0) >= 1000 for t in cfg["tiers"].values()),
          {n: t.get("max_source_chars") for n, t in cfg["tiers"].items()})
    check("the declared cap admits the largest source this host has ever reviewed (98,664 chars, measured)",
          all(int(t["max_source_chars"]) >= 98664 for t in cfg["tiers"].values()),
          {n: t["max_source_chars"] for n, t in cfg["tiers"].items()})
    # BUG-1065: a declared `python3` layer must run under the interpreter that LOADED the gate, not the ambient
    # one - measured 2026-10-27, the ambient one had neither ruff nor PyYAML, so two layers were silently degraded.
    # CORRECTED IN PLACE 2026-11-03 (BUG-1225, quoting the old wording): "runs under the interpreter that loaded the
    # gate" was held as the control. That is the DEFECT stated as an expectation - the loader is the caller's
    # choice - so the assertion now names the DECLARED pin, and the two implementations that disagreed on one file
    # can no longer both be right.
    _probe = run_layer({"name": "interpreter", "applies": ["*"], "fatal": True, "optional": False,
                        "argv": ["python3", "-c", "import sys; print(sys.executable)"]}, "probe.py")
    _pin, _why = python_pin()
    check("a bare `python3` layer runs under the DECLARED pin, not under whichever shell started the gate",
          _probe["status"] == STATUS_PASS and _probe["detail"] == _pin, _probe["detail"])
    check("the pin resolves from the key that owns it (no second copy to drift, C12)", bool(_pin), _why)
    check("an ABSENT pin reads UNMEASURED, never PASS and never a silent fallback to the ambient interpreter",
          resolve_interpreter("python3", "", "not declared")[1] != "",
          resolve_interpreter("python3", "", "not declared"))
    check("a layer that is not a python layer is left exactly as declared",
          resolve_interpreter("/bin/sh", _pin, "")[0] == "/bin/sh", resolve_interpreter("/bin/sh", _pin, ""))
    check("the arbiter is NAMED with the ruff that will decide, so a version drift is a reading not a mystery",
          str(layer_arbiter()["ruff"]).startswith("ruff"), layer_arbiter())
    check("layers are declared with a why (no unexplained control)",
          all(str(layer.get("why") or "").strip() for layer in cfg["layers"]), len(cfg["layers"]))
    # BUG-1186, BOTH DIRECTIONS: the verdict's INPUTS are recorded, and an input that is not there REFUSES rather
    # than quietly shrinking what the reviewer was shown. The first control is the measured defect: two receipts for
    # one file+digest were indistinguishable, and the only thing that can separate them is what they were shown.
    ctx_a: Path = tmp / "ctx_a.md"
    ctx_a.write_text("specification ONE" + chr(10), encoding="utf-8")
    ctx_b: Path = tmp / "ctx_b.md"
    ctx_b.write_text("specification TWO" + chr(10), encoding="utf-8")
    rows_a, faults_a = context_census([str(ctx_a)])
    rows_ab, _faults_ab = context_census([str(ctx_a), str(ctx_b)])
    check("a context input is recorded by PATH and by DIGEST, so two receipts for one file can be told apart",
          faults_a == [] and len(rows_ab) == 2 and rows_ab[0]["path"] != rows_ab[1]["path"]
          and rows_ab[0]["sha256_16"] != rows_ab[1]["sha256_16"], [r["sha256_16"] for r in rows_ab])
    check("the SAME bytes give the SAME digest - a digest is an identity, never a timestamp",
          bool(rows_a) and rows_a[0]["sha256_16"] == context_census([str(ctx_a)])[0][0]["sha256_16"],
          rows_a[0]["sha256_16"] if rows_a else None)
    ctx_missing, missing_faults = context_census([str(tmp / "does_not_exist.md")])
    check("a declared context input that does NOT exist is a FAULT, never a silent omission (C16)",
          ctx_missing == [] and len(missing_faults) == 1, len(missing_faults))
    shutil.rmtree(tmp, ignore_errors=True)
    print("  controls " + str(sum(1 for r in results if r)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


def main() -> int:
    """Gate one or more files. Returns the WORST exit code across them."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", action="append", default=[], help="repo-relative file to gate (repeatable)")
    ap.add_argument("--tier", default=None, help="override the declared tier")
    ap.add_argument("--context-file", action="append", default=[],
                    help="extra file the reviewer needs to judge this change (repeatable)")
    ap.add_argument("--no-llm", action="store_true", help="deterministic layers only; NEVER an approval")
    ap.add_argument("--max-tokens", type=int, default=None, help="override the declared reviewer budget")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls, no LLM")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.file:
        ap.error("--file is required (or --selftest)")
    cfg: dict = load_config()
    _arb = layer_arbiter()
    print("layer arbiter: " + str(_arb["python"]) + " (" + str(_arb["source"]) + ") · " + str(_arb["ruff"]))
    worst: int = cfg["exit"]["approve"]
    for rel in args.file:
        tier_name: str = args.tier or tier_for(rel, cfg)
        if tier_name not in cfg["tiers"]:
            raise SystemExit("FAIL-CLOSED: undeclared tier: " + tier_name)
        max_tokens: int = args.max_tokens or int(cfg["tiers"][tier_name]["max_tokens"])
        print("== " + rel + "  tier=" + tier_name)
        record: dict = gate_one(rel, cfg, tier_name, args.no_llm, args.context_file, max_tokens)
        worst = max(worst, int(record.get("verdict_exit") or 0))
    return worst


if __name__ == "__main__":
    sys.exit(main())
