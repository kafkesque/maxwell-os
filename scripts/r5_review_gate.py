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

CONCURRENCY (D-3311, owner word 2026-11-04; the proposal is D-3310). Several --file arguments are gated with at
most `concurrency.reviewers_in_flight` reviewer calls IN FLIGHT, because MEASURED 2026-11-04 the deterministic
layers are 1.24 s of a 35-120 s gate - 96-99% of the tail is ONE model call - and the local engine does not
serialise two of them (two ~55k-char prompts returned in 7.24 s wall). WHAT DOES NOT MOVE: one reviewer per FILE
and one verdict per file+digest (two reviewers on ONE artifact would be parallel APPROVAL, which R5 forbids -
parallel REVIEW of two files is not that), and the commit rails run once on the whole staged set (P5). The width
is PLANNED by plan_width() and RECORDED on every receipt, so a verdict produced at width 2 is distinguishable
from a serial one after the fact; a host below the declared memory floor DEGRADES to serial and says so, rather
than refusing the gate or widening past what it can hold (the BUG-457 rule: unmeasured is not green).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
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
#: BUG-1355: the third way a gate can end WITHOUT a judgement, named instead of implied. A draw whose reply the BUDGET
#: ended is not an abstention ON THE FILE, so reporting it as INSUFFICIENT sends the author to answer a concern that
#: was never the objection - MEASURED 2026-11-08: five INSUFFICIENT draws of one digest at --max-tokens 2600, APPROVE
#: on the same digest at 4000. It sits beside VERDICT_SIZE_GUARD because both are "no verdict, and here is the
#: mechanical reason", and neither is a reading of the code.
VERDICT_TRUNCATED: str = "INDECISIVE(TRUNCATED)"
#: The finish reason the reviewer reports when the BUDGET, not the model, ended a reply (model_eval_suite.call_ex).
FINISH_TRUNCATED: str = "length"

#: D-3311: at a width above 1 two workers write into ONE stdout, so a line is emitted under a lock and TAGGED with
#: the file its worker is gating. The tag is per-THREAD, so the call sites inside gate_one are still the plain
#: lines they always were (`print(x)` -> `_emit(x)`) and the width-1 path prints the same tag: one format, so a
#: serial log and a concurrent log are read the same way and no reader has to know which one produced it.
_EMIT_LOCK = threading.Lock()
_EMIT_TAG = threading.local()


def _emit(*parts: object) -> None:
    """Emit ONE whole stdout line, tagged with this thread's file, under a lock (D-3311)."""
    tag: str = str(getattr(_EMIT_TAG, "tag", ""))
    line: str = "".join(str(part) for part in parts)
    with _EMIT_LOCK:
        print((tag + line) if tag else line)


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


def journal_row(journal: Path, rel: str, digest16: str) -> dict | None:
    """The LAST journal row for THIS file and digest, or None - the draw's own conditions, read from its one home.

    BUG-1355: the gate could tell WHETHER a verdict existed but not WHAT it was drawn under, so a reply the budget cut
    was reported with the same words as a reply the reviewer chose to abstain from. The row carries finish_reason, the
    budget actually used and the value the cut draw had parsed to; copying them onto the receipt is what lets a reader
    (and this gate's own label) tell a budget fault from a content objection.

    THE LAST ROW WINS, deliberately: the journal is append-only and a digest may be drawn more than once (D-3352), so
    the most recent draw is the state of the evidence now. An earlier row is still there for a reader who wants the
    history, which is the whole point of not rewriting it.

    Args:
        journal: the verdict journal path (config/r5_review_gate.yaml#verdict_journal).
        rel: repo-relative file the verdict is about.
        digest16: first 16 hex chars of the reviewed bytes.

    Returns:
        The last matching row as a dict, or None when the journal has no row for these bytes.
    """
    if not journal.exists():
        return None
    found: dict | None = None
    #: The scan window is the tail, not the whole file: a journal is append-only and can be years long, and this runs
    #: immediately after the reviewer appended its row. A row older than the last 50 lines is not this run's draw.
    for line in journal.read_text(encoding="utf-8").splitlines()[-50:]:
        if not line.strip():
            continue
        try:
            entry: dict = json.loads(line)
        except Exception:  # noqa: BLE001 - a malformed line is not a verdict, and must not stop the scan
            continue
        if str(entry.get("file")) == rel and str(entry.get("sha256_16")) == digest16:
            found = entry
    return found


def journal_has_verdict(journal: Path, rel: str, digest16: str) -> bool:
    """Whether the reviewer's journal holds a verdict line for THIS file and digest (the verdict's ONE home)."""
    return journal_row(journal, rel, digest16) is not None


def refine_verdict(verdict: str, finish: object) -> str:
    """NAME the mechanical reason a gate ended without a judgement, when there is one (BUG-1355).

    The DEMOTION - a cut reply is not a verdict - happens in the reviewer, once, at the point the reply is parsed
    (scripts/r5_code_review.py#review). This function does NOT re-decide that; it only relabels an already-indecisive
    outcome with the reason, so an operator reads "the budget cut this" instead of "the reviewer objected".

    The asymmetry is deliberate and is the reason this is not a rewrite of `verdict_of`: an APPROVE or a REJECT is a
    judgement that exists, and this gate restates no verdict (D-2646). If a cut draw ever arrived here reading APPROVE
    the defect would be in the producer, and silently relabelling a verdict in the consumer is how the same class of
    bug gets buried one layer down.

    Args:
        verdict: the verdict label this gate computed (APPROVE / REJECT / INDECISIVE / LAYER_FAIL / ...).
        finish: the finish_reason recorded on the draw, or None when the row predates the field.

    Returns:
        ``INDECISIVE(TRUNCATED)`` when the outcome was already indecisive and the reply was cut by the budget;
        otherwise ``verdict`` unchanged.
    """
    if verdict in (VERDICT_NO_VERDICT, VERDICT_BY_RC.get(2, "INDECISIVE")) and str(finish or "") == FINISH_TRUNCATED:
        return VERDICT_TRUNCATED
    return verdict


def draw_conditions(row: dict | None) -> dict | None:
    """The conditions of ONE draw, COPIED off the journal row that holds them (never re-derived here).

    BUG-1355 brought the budget and the finish reason onto the receipt; BUG-1502 adds the SIZE the draw judged.
    The distinction matters: a gate that re-measured the file would report today's size for a draw taken yesterday
    (or for a DIFF verdict, the wrong object entirely), while the row is the evidence of what was actually sent.

    A row drawn before T-425 carries no size, and that is recorded as None rather than 0 - the population of sized
    rows is a DECLARED SPLIT (D-3509), so a receipt that pooled the two halves would report a number about neither.

    Args:
        row: the last journal row for this file+digest, or None when the reviewer wrote no verdict at all.

    Returns:
        The receipt's draw block, or None when there was no draw - a receipt must not invent one (BUG-746).
    """
    if not row:
        return None
    return {
        "finish_reason": row.get("finish_reason"),
        "completion_tokens": row.get("completion_tokens"),
        "max_tokens": row.get("max_tokens"),
        #: BUG-1502: the two units that let the rail be PRICED from its own journal instead of by hand.
        "prompt_tokens": row.get("prompt_tokens"),
        "source_bytes": row.get("source_bytes"),
        "review_prompt_version": row.get("review_prompt_version"),
        "scope": row.get("scope"),
        "verdict_in_journal": row.get("verdict"),
        "verdict_parsed": row.get("verdict_parsed"),
        "truncated": bool(row.get("truncated")),
    }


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


DIFF_SCOPE_KEY: str = "diff_scope"


def staged_diff(rel: str, diff: dict) -> bytes:
    """The CHANGE a diff-scoped verdict is about: `git diff --cached` against HEAD, in the DECLARED format (D-3512).

    The format flags are not decoration: `--no-color`, `--no-ext-diff` and a pinned `-U3` are what make the digest
    re-derivable by the rail from the SAME index. An external diff driver or a terminal colour mode would make two
    readings of one change differ, i.e. a verdict about bytes nobody can reproduce (C12/D-2646: one implementation,
    two consumers - this function is the only place the flags exist).
    """
    out = subprocess.run(
        ["git", "diff", "--cached", "--no-color", "--no-ext-diff", "-U3", "--", rel],
        cwd=str(REPO), capture_output=True, check=False,
    )
    if out.returncode != 0:
        raise SystemExit("FAIL-CLOSED: `git diff --cached` failed for " + rel + " (C16): "
                         + out.stderr.decode("utf-8", "replace")[:400])
    return out.stdout


def staged_diff_digest(rel: str, diff: dict) -> tuple[str, int]:
    """(sha256_16 of the staged change, its size in chars) - the identity a diff verdict and the rail share."""
    blob = staged_diff(rel, diff)
    return hashlib.sha256(blob).hexdigest()[:16], len(blob.decode("utf-8", "replace"))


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
    #: The evidence file is UNIQUE PER RUN (D-3311). It used to be "$TMPDIR/r5_gate_evidence_<rel>.txt" - a name
    #: DERIVED FROM ITS SUBJECT with no run identity - so two gates over the same file (a rail and an agent, two
    #: sessions, or the census over a file someone is staging) wrote ONE path and each receipt recorded the digest
    #: of whichever bytes were there when it looked. That is the BUG-1186 defect one step further out: a receipt
    #: whose recorded INPUTS can be another run's is a receipt that cannot be re-read. mkstemp makes the name
    #: collision-proof BY CONSTRUCTION rather than by a convention nobody enforces; the path is still recorded in
    #: the receipt, and still lives in the temp dir because it is regenerated per run and must not become a repo
    #: artifact.
    fd, name = tempfile.mkstemp(prefix="r5_gate_evidence_" + rel.replace("/", "_") + ".", suffix=".txt")
    handle = Path(name)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(chr(10).join(lines) + chr(10))
    return handle


def rel_or_absolute(path: Path) -> str:
    """A path as the receipt should name it: repo-relative when it lives in the repo, absolute when it does not."""
    try:
        return path.resolve().relative_to(REPO).as_posix()
    except ValueError:
        return str(path.resolve())


def context_census(paths: list, cap: int | None = None) -> tuple[list, list]:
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
    #: The cap is READ FROM THE SAME DECLARED CELL THE REVIEWER OBEYS (BUG-1536). A receipt that measures one number
    #: while the instrument applies another is the defect; two readers of two numbers would recreate it.
    declared_cap: int = int(cap if cap is not None else
                            ((load_config().get("context_inputs") or {}).get("max_chars") or 0))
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
        #: BUG-1536: A RECEIPT MAY NOT DESCRIBE A PROMPT NO MODEL SAW. `bytes` alone let a 13,299-byte input be
        #: recorded as if it had been sent whole while the reviewer read its first 6,000 chars. Both numbers are now
        #: recorded, and `truncated` says which of the two the verdict actually rests on - read from the SAME declared
        #: cell the reviewer obeys, so the receipt cannot drift from the instrument.
        supplied_chars: int = len(path.read_text(encoding="utf-8", errors="replace"))
        used_chars: int = min(supplied_chars, declared_cap) if declared_cap else supplied_chars
        rows.append({"path": rel_or_absolute(path), "sha256_16": digest(path), "bytes": path.stat().st_size,
                     "chars_supplied": supplied_chars, "chars_used": used_chars,
                     "truncated": used_chars < supplied_chars})
    return rows, faults


ASSUMPTION_VERDICTS: tuple = ("STILL ABSENT", "NO LONGER ABSENT", "CANNOT DECIDE")
ASSUMPTION_KEYS: tuple = ("assumes_absent", "evidenced_by", "re_test", "verdict", "verdict_detail",
                      "may_not_claim")


def capability_assumption(cfg: dict) -> tuple[dict, list]:
    """(block, faults): the capability claim this rail's WIDTH exists to answer, READ rather than assumed (BUG-1258).

    WHY THIS IS HERE AND NOT IN A NEW REGISTRY. BUG-1258's finding is that every load-bearing rail in this repo
    encodes an assumption about what the model cannot do, that no rail RECORDS which, and that nothing re-tests the
    assumption when the engine or the served model set changes. D-3316 adopts the rule; the mechanism was to land
    with the first rail that needs it, and the width is that rail (D-3310/D-3311: the second reviewer in flight is
    justified by a performance claim nobody had re-measured). The rule's own prohibition decides the home: "a schema
    key with no consumer is not a rule" - so the declaration lives beside the width it justifies and THIS function is
    its consumer, refusing a block that is absent, incomplete, worded outside the three declared verdicts, or
    re-tested by an instrument that does not exist. No second registry: the identity comparison already lives at
    scripts/check_seat_claim.py, and a new home would be D-2642's second-home defect.
    """
    block = cfg.get("capability_assumption")
    if not isinstance(block, dict) or not block:
        return {}, ["(assumption) the gate declares NO capability_assumption: the width's justification is then an "
                    "assumption the register cannot express, which is the whole of BUG-1258 - and a rail whose "
                    "premise cannot be re-tested cannot be retired by evidence either"]
    faults: list = []
    for key in ASSUMPTION_KEYS:
        if not str(block.get(key) or "").strip():
            faults.append("(assumption) capability_assumption is missing " + repr(key) + " (BUG-1258: the claim, "
                          "the receipt it rests on, the command that re-tests it, the verdict, the verdict's OWN "
                          "numbers, and what it may NOT claim are six different facts - and the six are declared as "
                          "ASSUMPTION_KEYS rather than listed here a second time, so this sentence cannot drift)")
    verdict = str(block.get("verdict") or "").strip()
    if verdict and verdict not in ASSUMPTION_VERDICTS:
        faults.append("(assumption) verdict " + repr(verdict) + " is outside the three declared words " +
                      repr(list(ASSUMPTION_VERDICTS)) + " - a fourth word would be a verdict nobody defined")
    re_test = block.get("re_test") or {}
    if isinstance(re_test, dict):
        instrument = str(re_test.get("instrument") or "")
        if instrument and not (REPO / instrument).is_file():
            faults.append("(assumption) re_test names " + repr(instrument) + ", which does not exist: a re-test "
                          "pointing at an absent instrument is a promise nobody can keep (BUG-548)")
    else:
        faults.append("(assumption) re_test must DECLARE the instrument and the command (a bare string cannot be "
                      "checked for existence)")
    return block, faults


def declared_width(cfg: dict) -> tuple[int, float]:
    """(declared reviewers-in-flight, memory floor) read from the ONE block that owns them (C12, D-3311).

    AN UNDECLARED WIDTH IS SERIAL. That is the only default this gate may take, because it is the SAFE direction:
    a missing key must never be read as "widen". A declared width WITHOUT a memory floor REFUSES instead, because
    a gate that widens without a floor is exactly what the decision refused - the floor is the condition, not a
    second opinion about it.
    """
    block: dict = cfg.get("concurrency") or {}
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED: config/r5_review_gate.yaml#concurrency must be a mapping, not "
                         + type(block).__name__)
    if "reviewers_in_flight" not in block:
        return 1, 0.0
    try:
        declared: int = int(block["reviewers_in_flight"])
    except (TypeError, ValueError):
        raise SystemExit("FAIL-CLOSED: concurrency.reviewers_in_flight is not an integer: "
                         + repr(block["reviewers_in_flight"])) from None
    if declared < 1:
        raise SystemExit("FAIL-CLOSED: concurrency.reviewers_in_flight is " + str(declared)
                         + " - a width of 0 spawns no reviewer, and a negative width is a typo, never a policy")
    if declared == 1:
        return 1, 0.0
    try:
        floor: float = float(block.get("min_free_gb"))
    except (TypeError, ValueError):
        raise SystemExit("FAIL-CLOSED: concurrency declares " + str(declared) + " reviewer(s) in flight and NO "
                         "usable concurrency.min_free_gb - a widening gate without a memory floor is what D-3310 "
                         "refused") from None
    return declared, floor


def memory_headroom_ok(min_free_gb: float) -> bool:
    """Whether this host can hold a SECOND reviewer right now - the repo's ONE memory check, never a copy of it.

    The import is DEFERRED to the call site on purpose (the same seam as append_jsonl below): `pipeline.*` is
    importable only once REPO is on sys.path, and REPO is derived from __file__ at module load.
    """
    sys.path.insert(0, str(REPO))
    from pipeline.memory_guard import check_memory

    return bool(check_memory(min_free_gb=min_free_gb, verbose=False))


def plan_width(n_files: int, declared: int, memory_ok: bool) -> int:
    """How many reviewer calls may be IN FLIGHT for this run. PURE: no state, no I/O, so it is controllable.

    Every rule SHRINKS the width, and there are only three of them: never wider than the declaration, never wider
    than the WORK (an idle reviewer is a spawned process that reviews nothing), and never wider than the host can
    hold. A width computed any other way would be a number a reader argues with (D-3034).
    """
    if n_files < 1 or declared < 1:
        return 0
    width: int = min(int(declared), int(n_files))
    if width > 1 and not memory_ok:
        width = 1
    return max(1, width)


def derived_inputs(rel: str, cfg: dict, *, region: Path | None) -> tuple[Path | None, dict]:
    """T-453: build the declared-intent + callee-contract inputs and return them as ONE DERIVED context file.

    WHY A FILE AND NOT A STRING. The gate's context contract is a list of PATHS, censused by digest onto the
    receipt (BUG-1186, measured). Writing the body to a file means a DERIVED input is recorded on exactly the same
    footing as a human-supplied one, so a verdict taken WITH it can never be mistaken for one taken without it -
    no new receipt shape and no second thing to audit. It lives in the temp dir because it is regenerated per run
    and must not become a repo artifact.

    IT REFUSES NOTHING AND BLOCKS NOTHING. A subject that states no intent (a YAML file has no docstring) is a NAMED
    skip printed into the input itself, never a gate failure: evidence that could BLOCK a review would be a new way
    for the gate to be unusable, which is the failure this tree keeps re-learning.
    """
    ricfg: dict = dict(cfg.get("review_inputs") or {})
    if not ricfg:
        return None, {"attached": [], "skipped": [{"input": "derived", "name": rel,
                                                   "why": "config declares no review_inputs block"}]}
    scripts_dir = str(REPO / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    from lib import review_inputs as ri

    subject: Path = (REPO / rel).resolve()
    try:
        text: str = subject.read_text(encoding="utf-8")
        region_text: str = region.read_text(encoding="utf-8", errors="replace") if region is not None else text
    except OSError as exc:
        return None, {"attached": [], "skipped": [{"input": "derived", "name": rel, "why": type(exc).__name__}]}
    body, census = ri.build(text, subject_path=subject, region=region_text, cfg=ricfg, root=REPO)
    if not body.strip():
        return None, census
    skipped = [row for row in (census.get("skipped") or []) if row.get("input") in ("intent", "contracts")]
    if skipped:   # the absences are printed INTO the input: a silent gap is the defect this input removes
        body += ("\n\n## WHAT IS NOT ATTACHED, AND WHY (named rather than omitted)\n\n"
                 + "\n".join("- " + str(row.get("name")) + ": " + str(row.get("why")) for row in skipped))
    out: Path = Path(tempfile.mkdtemp(prefix="r5inputs_")) / (subject.name + ".declared-inputs.md")
    out.write_text(body, encoding="utf-8")
    return out, census


def diff_scope_refusal(rel: str, source_chars: int, cfg: dict) -> str | None:
    """(refusal sentence, or None): is `--scope diff` a DRAW THE BOUNDARY WILL ACCEPT for this file? (BUG-1573)

    THE TRAP, MEASURED 2026-11-17 and paid for across three acts: `check_r5_verdicts.py --staged` accepts a diff
    draw only for a file whose STAGED blob exceeds the DEEP tier's cap, or that
    `config/r5_review_gate.yaml#diff_scope.whole_file_infeasible` DECLARES infeasible (BUG-1498) - because the
    identity it joins on is otherwise the file's own `sha256_16`. This gate accepted `--scope diff` for ANY file,
    so a file UNDER the cap could be drawn at diff scope, and the verdict was keyed on the DIFF digest: legal,
    recorded, paid for, and INVISIBLE to the boundary, which then demanded a whole-file approve and cost a second
    draw plus a second wait. Two instruments, two acceptance tests, and nothing compared them.

    So the rule lives HERE, as a predicate, and both directions are controlled: the acceptance test is the
    BOUNDARY's (read from the same config cell it reads), never this gate's convenience.
    """
    dcfg: dict = cfg.get(DIFF_SCOPE_KEY) or {}
    boundary_cap: int = int((cfg.get("tiers") or {}).get("deep", {}).get("max_source_chars") or 0)
    infeasible: set = {str(m.get("path")) for m in (dcfg.get("whole_file_infeasible") or []) if isinstance(m, dict)}
    forbidden: set = {str(x) for x in (dcfg.get("never_self_review") or [])}
    if rel in forbidden:
        return ("--scope diff for " + rel + ": the boundary FORBIDS a diff draw for this file "
                "(config/r5_review_gate.yaml#diff_scope.never_self_review - an instrument may not sign its own "
                "change), so a draw taken here would be legal, recorded, paid for and UNUSABLE. Its change is "
                "reviewed by the seat's own declared instrument, not by this route (BUG-1573)")
    if source_chars > boundary_cap or rel in infeasible:
        return None
    return ("--scope diff for " + rel + ": " + str(source_chars) + " chars FITS the DEEP tier's declared cap of "
            + str(boundary_cap) + ", so the commit boundary will demand a WHOLE-FILE approve keyed on this file's "
            "sha256_16 while a diff draw is keyed on the DIFF digest - the draw you are about to take is legal, "
            "recorded, paid for and UNUSABLE (BUG-1573). Drop --scope diff and review the file whole. Diff scope is "
            "legal ONLY where the file exceeds the cap or config/r5_review_gate.yaml#diff_scope.whole_file_infeasible "
            "DECLARES it infeasible with a stated cause")


def gate_one(rel: str, cfg: dict, tier_name: str, no_llm: bool, context: list, max_tokens: int,
             conc: dict | None = None, scope: str = "file") -> dict:
    """Run the layers for ONE file, then invoke the declared reviewer unless a fatal layer failed.

    `conc` is the PLANNED width this run is executing under (D-3311). It is recorded on the receipt and changes no
    decision: a verdict is about the FILE, never about how many files were in flight beside it.
    """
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
        #: D-3311: HOW this verdict was produced, recorded rather than assumed. A verdict reached at width 2 must be
        #: distinguishable after the fact from one reached serially, or a quality regression has no field to land in
        #: and the only witness would be a human's memory of how they invoked the gate.
        "concurrency": dict(conc or {"requested": 1, "effective": 1, "files_in_run": 1, "min_free_gb": 0.0,
                                     "memory_ok": True, "why": "gate_one called directly (serial)"}),
        "context_files": context_rows,
        "context_supplied": bool(context_rows),
        # BUG-1225: WHAT decided the deterministic layers, recorded rather than printed, so a
        # disagreement between two implementations is readable in the artifact that carries the verdict.
        "layer_arbiter": layer_arbiter(),
    }
    for layer in layers:
        _emit("  layer  " + layer["name"].ljust(9) + layer["status"].ljust(9)
              + ("rc=" + str(layer["rc"]) if layer["rc"] is not None else "")
              + ("  " + layer["detail"][:110] if layer.get("detail") else ""))
    if fatal:
        record["verdict"] = VERDICT_LAYER_FAIL
        record["verdict_exit"] = cfg["exit"]["fail"]
        append_jsonl(REPO / cfg["receipt"], record)
        _emit("  VERDICT  " + VERDICT_LAYER_FAIL + " (fatal layer: " + ", ".join(fatal)
              + ") - no verdict recorded, the file is not reviewable until it compiles and satisfies C11/C12")
        return record
    if no_llm:
        record["verdict"] = "LAYERS_ONLY"
        record["verdict_exit"] = cfg["exit"]["approve"]
        append_jsonl(REPO / cfg["receipt"], record)
        _emit("  VERDICT  LAYERS_ONLY (--no-llm: the reviewer was not invoked, this is NOT an approval of the code)")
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
    #: D-3512: THE REVIEW UNIT OF AN OVER-CAP MODULE IS THE CHANGE. At diff scope the SOURCE is the staged diff (with
    #: its own declared cap, bounded by the reviewer's context rather than by the file's size) and the file stays the
    #: identity. Absent `--scope diff`, this block is skipped and the behaviour is byte-for-byte as before.
    dcfg: dict = cfg.get(DIFF_SCOPE_KEY) or {}
    diff_path: Path | None = None
    if str(scope) == str(dcfg.get("scope_word") or "diff"):
        if not dcfg:
            raise SystemExit("FAIL-CLOSED (C12/C16): --scope diff but config/r5_review_gate.yaml#" + DIFF_SCOPE_KEY
                             + " is not declared - refusing to guess what a diff verdict means")
        #: BUG-1573: the boundary's OWN acceptance test, asked BEFORE a draw is bought (see diff_scope_refusal).
        _refused: str | None = diff_scope_refusal(rel, source_chars, cfg)
        if _refused is not None:
            raise SystemExit("FAIL-CLOSED (C16): " + _refused)
        diff_blob: bytes = staged_diff(rel, dcfg)
        if not diff_blob.strip():
            raise SystemExit("FAIL-CLOSED (C16): --scope diff for " + rel + " but NOTHING IS STAGED. A verdict about"
                             " an empty diff is a verdict about nothing; stage the change first (git add).")
        d_chars: int = len(diff_blob.decode("utf-8", "replace"))
        d_cap: int = int(dcfg["diff_cap_chars"])
        if d_chars > d_cap:
            record["verdict"] = VERDICT_SIZE_GUARD
            record["verdict_exit"] = cfg["exit"]["indecisive"]
            record["size_guard"] = {"diff_chars": d_chars, "diff_cap_chars": d_cap, "file_chars": source_chars,
                                    "why": "the CHANGE is past the diff's own cap - review it in parts"}
            append_jsonl(REPO / cfg["receipt"], record)
            _emit("  VERDICT  " + VERDICT_SIZE_GUARD + " (0 model calls): the staged diff is " + str(d_chars)
                  + " chars, past the declared diff cap " + str(d_cap) + ". NO verdict was recorded: split the change"
                  " into reviewable parts. The cap never moves upward without a new measurement (D-2956/C16).")
            return record
        diff_path = Path(tempfile.mkdtemp(prefix="r5diff_")) / (rel.replace("/", "_") + ".diff")
        diff_path.write_bytes(diff_blob)
        record["diff_scope"] = {
            "decision": dcfg.get("decision"),
            "base": dcfg.get("base"),
            "digest": hashlib.sha256(diff_blob).hexdigest()[:16],
            "chars": d_chars,
            "diff_cap_chars": d_cap,
            "file_chars": source_chars,
            "file_level_reading": dcfg.get("file_level_reading"),
            #: D-3512 clause B: the weakening is stated on the ARTIFACT, not only in the decision.
            #: BUG-1536: this sentence used to assert a slice size that no code read and no receipt recorded. The
            #: number now has ONE home (config#context_inputs.max_chars) and the receipt states, per input, what was
            #: supplied and what was used - so the claim is a pointer to a measurement rather than a second copy of it.
            "context_claim": "the change is the question; the module rides along as a context input CUT at the"
                             " declared config#context_inputs.max_chars slice, and the per-input cut is recorded on"
                             " this receipt (chars_supplied vs chars_used) - a diff verdict is a WEAKER reading than"
                             " a whole-file one and is accepted only because the file cannot be edited otherwise",
        }
    elif source_chars > cap:
        record["verdict"] = VERDICT_SIZE_GUARD
        record["verdict_exit"] = cfg["exit"]["indecisive"]
        record["size_guard"] = {"source_chars": source_chars, "max_source_chars": cap}
        append_jsonl(REPO / cfg["receipt"], record)
        _emit("  VERDICT  " + VERDICT_SIZE_GUARD + " (0 model calls): " + str(source_chars) + " chars exceeds the"
              " declared cap " + str(cap) + " for tier '" + tier_name + "'. NO verdict was recorded: this source"
              " cannot be sent to " + str(cfg["tiers"][tier_name]["reviewer"]) + " without the model returning"
              " HTTP 400, and a crash is not a decision. The unit of review for such a file is the CHANGE:"
              " re-run with --scope diff, which reviews the staged change under its own declared cap"
              " (D-3512). After a diff-scoped verdict, run `git commit` - NEVER `git add`: the identity is"
              " the INDEX that was reviewed (clause C).")
        return record
    #: ── T-453: WHAT THE REVIEWER IS TOLD THE SUBJECT MEANS ────────────────────────────────────────────────────
    #: Built HERE, after the route is known, because the REGION is the CHANGE at diff scope and the whole file
    #: otherwise: a contract attached for a name the change never touches is prompt budget spent on a question
    #: nobody asked. MEASURED (BUG-1531, twice on ONE digest): the reviewer answered a question about a callee it
    #: had never been shown, and changed its verdict when shown the callee's own source - so this is not an
    #: improvement to the prompt, it is the missing half of the QUESTION.
    derived, derived_census = derived_inputs(rel, cfg, region=diff_path)
    #: BUG-1713: the derived input is AUTHORED BY THIS DOOR (a docstring and the contracts of the names the subject
    #: calls), not by the author of the change - it travels on its own list so the verdict row can say so. MEASURED on
    #: the fix's first attempt: it was routed with the author's inputs and would have made EVERY draw read `steered`,
    #: because a derived contract is never the staged diff. The origin of an input is a fact about who wrote it, and
    #: this door wrote this one.
    gate_authored: list = []
    if derived is not None:
        gate_authored = [derived]
        context_rows, context_faults = context_census(list(context) + gate_authored)
        if context_faults:
            raise SystemExit("FAIL-CLOSED (" + "scripts/r5_review_gate.py" + "): a DERIVED input could not be"
                             " accounted for: " + "; ".join(map(str, context_faults)))
        record["context_files"] = context_rows
        record["context_supplied"] = True
        record["derived_inputs"] = {k: derived_census.get(k) for k in ("attached", "skipped", "chars", "note")}
        _emit("  inputs   " + str(len(derived_census.get("attached") or [])) + " derived input(s), "
              + str(derived_census.get("chars") or 0) + " chars (docstring + callee contracts, 0 model calls)")

    evidence: Path = evidence_file(rel, layers, cfg)
    #: The DERIVED evidence file is a context input too, and it is the one the reviewer is always shown, so it is
    #: recorded on the same footing. It lives in the temp dir by design (it is regenerated per run and must not
    #: become a repo artifact), so its digest names bytes that this receipt alone can vouch for.
    record["evidence_file"] = {"path": str(evidence), "sha256_16": digest(evidence),
                               "bytes": evidence.stat().st_size}
    record["max_tokens"] = max_tokens   # D-3352/BUG-1311: the budget is a CONDITION of the verdict, not a setting
    reviewer_argv: list = [
        sys.executable, str(REPO / cfg["reviewer_script"]),
        "--file", rel,
        "--reviewer", str(cfg["tiers"][tier_name]["reviewer"]),
        "--tier", tier_name,
        "--task", str(cfg["task"]).strip(),
        "--max-tokens", str(max_tokens),
        "--out", str(cfg["verdict_journal"]),
        "--gate-context-file", str(evidence),
    ]
    #: BUG-1713: the author's inputs and this door's own are the SAME text to the reviewer and different EVIDENCE to
    #: a reader - so they travel on separate flags and land on the row with different `origin`. The evidence file
    #: above is authored here; these are the ones the caller passed.
    for extra in context:
        reviewer_argv += ["--context-file", str(extra)]
    for extra in gate_authored:
        reviewer_argv += ["--gate-context-file", str(extra)]
    if diff_path is not None:
        #: D-3512: the SOURCE becomes the change and the file rides along as CONTEXT. BUG-1536: that sentence used to
        #: say the truncation "is declared on the receipt" while the receipt recorded only the FULL byte count - a
        #: claim the code did not keep. It is now true: the slice is declared once in config and both numbers are
        #: recorded per input, so the ride-along file being cut is a documented condition, not a silent one.
        #: D-3514: and the QUESTION becomes the diff-shaped one. Measured on the route's first live use: with the
        #: whole-file question, a correct 4,646-char diff drew INSUFFICIENT because the reviewer went looking for the
        #: rest of the file. A diff route asked a file-shaped question is inert by construction, so a config that
        #: declares the route but not its question is refused rather than drawn against.
        diff_task: str = str(dcfg.get("task") or "").strip()
        if not diff_task:
            raise SystemExit(
                "FAIL-CLOSED (C12/C16): config/r5_review_gate.yaml#" + DIFF_SCOPE_KEY + ".task is absent, so the"
                " reviewer would be asked the WHOLE-FILE question about a DIFF - an abstention by construction, which"
                " would then be recorded as if the change had been judged (D-3514)",
            )
        reviewer_argv += ["--source-file", str(diff_path), "--scope", str(scope), "--gate-context-file", rel,
                          "--task", diff_task]
    _emit("  reviewer " + str(cfg["tiers"][tier_name]["reviewer"]) + "  budget " + str(max_tokens) + " tokens")
    proc = subprocess.run(reviewer_argv, cwd=str(REPO), capture_output=True, text=True, timeout=1800)
    for line in (proc.stdout or "").strip().splitlines():
        _emit("  " + line)
    # BUG-746: a VERDICT exists only if the reviewer WROTE one for this file+digest - never because a process
    # exited 0 or 1. A crash, a timeout or an empty stdout must not be readable as a decision in either direction.
    #: D-3512: at diff scope the row is keyed by the DIFF's digest - the bytes actually judged. Reading the file's
    #: digest here would find nothing and record a REAL verdict as a failure (the C16 shape this rail exists for).
    reviewed: str = (str(record["diff_scope"]["digest"]) if diff_path is not None else str(record["sha256_16"]))
    record["reviewed_digest"] = reviewed
    gained: bool = journal_has_verdict(REPO / cfg["verdict_journal"], rel, reviewed)
    row: dict | None = journal_row(REPO / cfg["verdict_journal"], rel, reviewed)
    record["verdict"] = verdict_of(proc.returncode, gained)
    #: BUG-1355: the DRAW's conditions go on the receipt, because "no verdict" has three mechanically different causes
    #: here - a crash, a source too large to send, and a reply the budget cut - and until this line landed only the
    #: first two were named. The row is the verdict's own home, so the values are COPIED rather than re-derived.
    record["reviewer_draw"] = draw_conditions(row)
    record["verdict"] = refine_verdict(record["verdict"], (row or {}).get("finish_reason"))
    if record["verdict"] == VERDICT_TRUNCATED:
        _emit("  TRUNCATED  finish_reason=" + str((row or {}).get("finish_reason")) + " at max_tokens="
              + str((row or {}).get("max_tokens")) + " (generated " + str((row or {}).get("completion_tokens"))
              + "): THE BUDGET ENDED THIS REPLY. It is NOT a judgement about " + rel + " and NOT an objection to it"
              + (" - the cut reply had said " + str((row or {}).get("verdict_parsed"))
                 if (row or {}).get("verdict_parsed") else "")
              + ". Re-draw: python3 scripts/r5_review_gate.py --file " + rel + " --max-tokens <larger>"
              + " (or raise tiers." + tier_name + ".max_tokens, the declared home - BUG-1355)")
    record["verdict_exit"] = (cfg["exit"]["approve"] if record["verdict"] == "APPROVE"
                              else cfg["exit"]["fail"] if record["verdict"] == "REJECT"
                              else cfg["exit"]["indecisive"])
    record["reviewer_rc"] = proc.returncode
    record["verdict_recorded_by_reviewer"] = gained
    record["verdict_journal"] = cfg["verdict_journal"]
    if not gained:
        for line in (proc.stderr or "").strip().splitlines()[-6:]:
            _emit("  reviewer stderr: " + line[:200])
        record["reviewer_stderr_tail"] = (proc.stderr or "").strip().splitlines()[-1:] or []
        _emit("  NOTICE (C16): the reviewer recorded NO verdict for this file+digest, so this is INDECISIVE - an"
              " exit code says how the process ENDED, not what it decided. A crash must never be read as a"
              " rejection (BUG-746).")
    append_jsonl(REPO / cfg["receipt"], record)
    _emit("  receipt  " + cfg["receipt"] + " (append-only)")
    return record


def gate_many(rels: list, cfg: dict, *, no_llm: bool = False, context: list | None = None,
              max_tokens: int | None = None, tier: str | None = None, width: int = 1,
              conc: dict | None = None, scope: str = "file") -> int:
    """Gate every file EXACTLY ONCE and return the WORST exit code, with at most `width` reviewers in flight.

    THE WORST, never the first and never the majority's (BUG-1228's lesson, one register over): a run that mixes an
    APPROVE with an INDECISIVE is INDECISIVE, and a run is never readable as an approve because SOME of its files
    were clean. Order is not preserved on purpose - the RECEIPTS carry the per-file verdicts, and the exit code
    carries the only aggregate this gate is allowed to make.
    """
    context = list(context or [])
    worst: int = int(cfg["exit"]["approve"])

    def one(rel: str) -> dict:
        _EMIT_TAG.tag = "[" + rel + "] "
        tier_name: str = tier or tier_for(rel, cfg)
        if tier_name not in cfg["tiers"]:
            raise SystemExit("FAIL-CLOSED: undeclared tier: " + tier_name)
        budget: int = max_tokens or int(cfg["tiers"][tier_name]["max_tokens"])
        _emit("tier=" + tier_name)
        return gate_one(rel, cfg, tier_name, no_llm, context, budget, conc, scope=scope)

    if width <= 1 or len(rels) <= 1:
        for rel in rels:
            worst = max(worst, int(one(rel).get("verdict_exit") or 0))
        return worst
    with ThreadPoolExecutor(max_workers=int(width)) as pool:
        futures = [pool.submit(one, rel) for rel in rels]
        for future in futures:
            worst = max(worst, int(future.result().get("verdict_exit") or 0))
    return worst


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
    #: BUG-1573: the draw-vs-boundary acceptance test, BOTH directions and a declared exception. A refusal that fires
    #: on every diff draw is as unusable as one that never fires: the first forbids the only legal route for an
    #: over-cap module, the second is the trap.
    _deep_cap: int = int(cfg["tiers"]["deep"]["max_source_chars"])
    _infeasible: str = str(((cfg.get(DIFF_SCOPE_KEY) or {}).get("whole_file_infeasible") or [{}])[0].get("path") or "")
    check("a MID-SIZE file is REFUSED at diff scope - the boundary would not accept the draw (BUG-1573)",
          bool(diff_scope_refusal("scripts/anything.py", _deep_cap // 2, cfg)),
          diff_scope_refusal("scripts/anything.py", _deep_cap // 2, cfg))
    check("an OVER-CAP file is ALLOWED at diff scope - it is the only route that can review it (D-3512)",
          diff_scope_refusal("scripts/anything.py", _deep_cap + 1, cfg) is None,
          diff_scope_refusal("scripts/anything.py", _deep_cap + 1, cfg))
    check("a file DECLARED whole-file-infeasible is allowed at diff scope whatever its size (BUG-1498)",
          bool(_infeasible) and diff_scope_refusal(_infeasible, 10, cfg) is None,
          {"declared": _infeasible, "verdict": diff_scope_refusal(_infeasible, 10, cfg)})
    _self: str = str(((cfg.get(DIFF_SCOPE_KEY) or {}).get("never_self_review") or [""])[0])
    check("a NEVER-SELF-REVIEW file is refused at diff scope whatever its size - the boundary forbids that draw",
          bool(_self) and diff_scope_refusal(_self, _deep_cap + 1, cfg) is not None,
          {"declared": _self, "verdict": diff_scope_refusal(_self, _deep_cap + 1, cfg)})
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
    # BUG-1355: a reply the BUDGET ended is NAMED, and it is named only where it is true. Three directions, because a
    # relabel that fires too widely is as misleading as one that never fires - the first would turn a real abstention
    # into a budget complaint, the second is the defect this repairs.
    check("a draw the BUDGET cut is named INDECISIVE(TRUNCATED), never left reading as an abstention on the file "
          "(BUG-1355)",
          [refine_verdict("INDECISIVE", "length"), refine_verdict(VERDICT_NO_VERDICT, "length")]
          == [VERDICT_TRUNCATED, VERDICT_TRUNCATED],
          [refine_verdict("INDECISIVE", "length"), refine_verdict(VERDICT_NO_VERDICT, "length")])
    check("a reply that ENDED is left reading exactly as it read (a content abstention is not a budget complaint)",
          [refine_verdict("INDECISIVE", "stop"), refine_verdict("INDECISIVE", None)]
          == ["INDECISIVE", "INDECISIVE"],
          [refine_verdict("INDECISIVE", "stop"), refine_verdict("INDECISIVE", None)])
    check("a JUDGEMENT is never relabelled by this gate - the demotion is the reviewer's act, one home, so a cut "
          "APPROVE can only arrive here as a producer BUG and must stay visible as one (D-2646)",
          [refine_verdict("APPROVE", "length"), refine_verdict("REJECT", "length")] == ["APPROVE", "REJECT"],
          [refine_verdict("APPROVE", "length"), refine_verdict("REJECT", "length")])
    # journal_row is the ONE reader of a draw's conditions: it must return the LAST row for the bytes (D-3352 says the
    # journal is append-only and may hold several draws), and nothing at all for bytes nobody drew on.
    _jrow: Path = tmp / "journal_rows.jsonl"
    _jrow.write_text(chr(10).join(json.dumps(r) for r in (
        {"file": "scripts/z.py", "sha256_16": "aa", "verdict": "INSUFFICIENT", "finish_reason": "length",
         "max_tokens": 2600},
        {"file": "scripts/z.py", "sha256_16": "bb", "verdict": "APPROVE", "finish_reason": "stop", "max_tokens": 4000},
        {"file": "scripts/z.py", "sha256_16": "aa", "verdict": "APPROVE", "finish_reason": "stop", "max_tokens": 4000},
    )) + chr(10), encoding="utf-8")
    check("the gate reads a draw's CONDITIONS from the journal's LAST row for those bytes (a re-draw supersedes the "
          "reading, never the artifact)",
          (journal_row(_jrow, "scripts/z.py", "aa") or {}).get("max_tokens") == 4000,
          journal_row(_jrow, "scripts/z.py", "aa"))
    check("bytes nobody drew on have NO row, so 'no verdict' stays distinguishable from 'no draw'",
          journal_row(_jrow, "scripts/z.py", "cc") is None, journal_row(_jrow, "scripts/z.py", "cc"))
    check("a TRUNCATED draw exists in the journal as a row, so the ledger cannot say 'no verdict' about a draw the "
          "budget cut",
          journal_has_verdict(_jrow, "scripts/z.py", "aa") is True, "aa")
    # BUG-1502/T-425: the receipt states the SIZE the draw judged, copied off the row that holds it. The three controls
    # go in the three directions the defect had: a sized row is copied (never re-measured here), a pre-fix row reads
    # UNKNOWN rather than 0, and no row means no draw at all.
    _sized = draw_conditions({"verdict": "APPROVE", "finish_reason": "stop", "completion_tokens": 120,
                              "max_tokens": 4000, "prompt_tokens": 606, "source_bytes": 1842,
                              "review_prompt_version": 2, "scope": "diff"})
    check("the receipt carries the SIZE the draw judged (prompt_tokens + source_bytes), copied from the row",
          (_sized or {}).get("prompt_tokens") == 606 and (_sized or {}).get("source_bytes") == 1842
          and (_sized or {}).get("scope") == "diff", _sized)
    _legacy = draw_conditions({"verdict": "APPROVE", "finish_reason": "stop", "completion_tokens": 120,
                               "max_tokens": 4000})
    check("a PRE-EXISTING row's size reads UNKNOWN (None), never 0 - the sized population is a declared split "
          "(D-3509), not a pooled average",
          (_legacy or {}).get("prompt_tokens") is None and (_legacy or {}).get("source_bytes") is None
          and (_legacy or {}).get("verdict_in_journal") == "APPROVE", _legacy)
    check("no verdict row means NO draw block, so a receipt cannot describe a draw that never happened (BUG-746)",
          draw_conditions(None) is None, draw_conditions(None))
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
    #: BUG-1536: THE RECEIPT IS THE ARTIFACT THAT LIED, so it gets its own control in both directions. `bytes` alone
    #: let a 13,299-byte input be recorded as if it were sent whole while the reviewer read its first 6,000 chars.
    _big = tmp / "big_ctx.md"
    _big.write_text("y" * 90, encoding="utf-8")
    rows_cut, _cutf = context_census([str(_big)], cap=50)
    check("a context input OVER the declared slice records BOTH numbers and says it was CUT (BUG-1536)",
          rows_cut[0]["chars_supplied"] == 90 and rows_cut[0]["chars_used"] == 50
          and rows_cut[0]["truncated"] is True, rows_cut[0])
    rows_whole, _wholef = context_census([str(_big)], cap=90)
    check("... and an input AT the slice is NOT flagged as cut, so `truncated` can say something",
          rows_whole[0]["truncated"] is False and rows_whole[0]["chars_used"] == 90, rows_whole[0])
    ctx_missing, missing_faults = context_census([str(tmp / "does_not_exist.md")])
    check("a declared context input that does NOT exist is a FAULT, never a silent omission (C16)",
          ctx_missing == [] and len(missing_faults) == 1, len(missing_faults))

    # ── D-3311 CONCURRENCY: the width is PLANNED (pure, so it is controllable) and the SCHEDULER is SEEN to
    # honour it. The scheduler controls STUB gate_one, so they cost no model call and write no receipt; what they
    # assert is the property a width above 1 could break - that every file is gated exactly ONCE, and that the
    # width is a CEILING rather than an average.
    def raises(fn) -> bool:
        try:
            fn()
        except SystemExit:
            return True
        return False

    check("the width never exceeds the DECLARED ceiling (2 declared over 5 files -> 2)",
          plan_width(5, 2, True) == 2, plan_width(5, 2, True))
    check("the width never exceeds the WORK (2 declared over 1 file -> 1: no idle reviewer is spawned)",
          plan_width(1, 2, True) == 1, plan_width(1, 2, True))
    check("the MEMORY gate can only SHRINK the width (no headroom -> 1), never widen it",
          plan_width(5, 2, False) == 1, plan_width(5, 2, False))
    check("a serial declaration stays serial whatever the memory reading says (a floor may not start a fan-out)",
          plan_width(5, 1, True) == 1 and plan_width(5, 1, False) == 1,
          [plan_width(5, 1, True), plan_width(5, 1, False)])
    check("an UNDECLARED width is serial, never an invented one (the safe direction is the only default)",
          declared_width({})[0] == 1, declared_width({})[0])
    check("a declared width that is not an integer REFUSES the gate",
          raises(lambda: declared_width({"concurrency": {"reviewers_in_flight": "two"}})), "refused")
    check("a WIDENING block with no memory floor REFUSES (the floor is the condition, not a second opinion)",
          raises(lambda: declared_width({"concurrency": {"reviewers_in_flight": 2}})), "refused")
    check("a width of 0 or below REFUSES (a typo is never a policy)",
          raises(lambda: declared_width({"concurrency": {"reviewers_in_flight": 0}})), "refused")

    # ── BUG-1258: THE WIDTH'S CAPABILITY CLAIM IS DECLARED AND READ. The three words are the whole vocabulary; the
    # controls go in BOTH directions (a complete block is silent, each way of lying is reported), because a reader
    # that fires on everything is as useless as one that fires on nothing (BUG-492).
    good_block = {"assumes_absent": "an engine that overlaps two decode streams",
                  "evidenced_by": "governance/R5_WIDTH_READING_20261105.json",
                  "verdict": "STILL ABSENT",
                  "verdict_detail": "three pairs, ratios 0.97-1.05, no threshold cleared",
                  "may_not_claim": "a factor transferable to another corpus",
                  "re_test": {"instrument": "scripts/r5_width_reading.py",
                              "command": "python3 scripts/r5_width_reading.py"}}
    check("a COMPLETE capability_assumption is silent (the rule is not a refusal of every declaration)",
          capability_assumption({**cfg, "capability_assumption": good_block})[1] == [],
          capability_assumption({**cfg, "capability_assumption": good_block})[1])
    no_block = capability_assumption({k: v for k, v in cfg.items() if k != "capability_assumption"})[1]
    check("a gate with NO capability_assumption reports it (BUG-1258's defect, as a control)",
          len([f for f in no_block if "declares NO capability_assumption" in f]) == 1, no_block)
    bad_word = capability_assumption({**cfg, "capability_assumption":
                                      {**good_block, "verdict": "PROBABLY FINE"}})[1]
    check("a verdict word OUTSIDE the three declared ones is refused",
          len([f for f in bad_word if "outside the three declared words" in f]) == 1, bad_word)
    no_instrument = capability_assumption({**cfg, "capability_assumption":
                                           {**good_block, "re_test": {"instrument": "scripts/nope.py",
                                                                      "command": "python3 scripts/nope.py"}}})[1]
    check("a re_test pointing at an ABSENT instrument is refused",
          len([f for f in no_instrument if "does not exist" in f]) == 1, no_instrument)
    no_numbers = capability_assumption({**cfg, "capability_assumption":
                                        {**good_block, "verdict_detail": ""}})[1]
    check("a VERDICT without its numbers is refused (D-3273: a verdict may not be wider than its instrument)",
          len([f for f in no_numbers if "missing 'verdict_detail'" in f]) == 1, no_numbers)
    missing_fact = capability_assumption({**cfg, "capability_assumption":
                                          {**good_block, "evidenced_by": ""}})[1]
    check("an INCOMPLETE block names the missing fact rather than passing",
          len([f for f in missing_fact if "missing 'evidenced_by'" in f]) == 1, missing_fact)

    observed: dict = {"in_flight": 0, "max": 0, "calls": {}}
    observe_lock = threading.Lock()

    def stub(rel: str, *_args, **_kwargs) -> dict:
        with observe_lock:
            observed["calls"][rel] = observed["calls"].get(rel, 0) + 1
            observed["in_flight"] += 1
            observed["max"] = max(observed["max"], observed["in_flight"])
        time.sleep(0.15)
        with observe_lock:
            observed["in_flight"] -= 1
        return {"verdict_exit": 0}

    real_gate_one = globals()["gate_one"]
    try:
        globals()["gate_one"] = stub
        gate_many(["a.py", "b.py", "c.py", "d.py"], cfg, no_llm=True, width=2, conc={"effective": 2})
    finally:
        globals()["gate_one"] = real_gate_one
    check("width 2 over 4 files gates each file EXACTLY once and never has 3 in flight",
          observed["max"] == 2 and sorted(observed["calls"]) == ["a.py", "b.py", "c.py", "d.py"]
          and all(count == 1 for count in observed["calls"].values()),
          {"max_in_flight": observed["max"], "calls": observed["calls"]})

    exits: dict = {"a.py": 0, "b.py": 2}
    try:
        globals()["gate_one"] = lambda rel, *_a, **_k: {"verdict_exit": exits[rel]}
        mixed: int = gate_many(["a.py", "b.py"], cfg, no_llm=True, width=2, conc={"effective": 2})
    finally:
        globals()["gate_one"] = real_gate_one
    check("a MIXED run reports the WORST exit (2), never the majority's and never the first (BUG-1228)",
          mixed == 2, mixed)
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
    ap.add_argument("--scope", default="file", choices=["file", "diff"],
                    help="D-3512: review the whole file (default) or the STAGED CHANGE. At diff scope the file's"
                         " identity is kept, the change is the question, and the change carries its own cap")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.file:
        ap.error("--file is required (or --selftest)")
    cfg: dict = load_config()
    _arb = layer_arbiter()
    print("layer arbiter: " + str(_arb["python"]) + " (" + str(_arb["source"]) + ") · " + str(_arb["ruff"]))
    declared, floor = declared_width(cfg)
    headroom: bool = memory_headroom_ok(floor) if declared > 1 else True
    width: int = plan_width(len(args.file), declared, headroom)
    conc: dict = {
        "requested": declared,
        "effective": width,
        "files_in_run": len(args.file),
        "min_free_gb": floor,
        "memory_ok": headroom,
        "why": ("declared in config/r5_review_gate.yaml#concurrency (D-3311)"
                if declared > 1 else "serial: no width declared"),
    }
    if width > 1:
        _emit("concurrency " + str(width) + " reviewer(s) in flight (declared " + str(declared) + " over "
              + str(len(args.file)) + " file(s); memory floor " + str(floor) + " GB, headroom ok)")
    elif declared > 1:
        _emit("concurrency 1: DEGRADED from the declared " + str(declared) + " - this host is under the declared "
              + str(floor) + " GB memory floor, so the gate runs SERIAL rather than wider than the host can hold")
    return gate_many(args.file, cfg, no_llm=args.no_llm, context=args.context_file, max_tokens=args.max_tokens,
                     tier=args.tier, width=width, conc=conc, scope=args.scope)


if __name__ == "__main__":
    sys.exit(main())
