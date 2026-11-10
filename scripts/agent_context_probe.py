#!/usr/bin/env python3
"""T-132 - THE AGENT CONTEXT PROBE (READ-ONLY).

WHY THIS EXISTS. A local agent session runs on a chain of four numbers that nobody declares together:
what the MODEL SERVER can attend to, what the HARNESS is TOLD it can attend to, WHEN the harness
decides to compact, and what the harness's own LEDGER says its prompt cache actually reused. Every
link is silent when it is wrong: the server truncates without saying so, a declared window smaller
than the served one throws usable context away, and a compaction trigger derived from a cloud price
tier fires on hardware we own.

MEASURED 2026-10-14, and the reason this rail exists rather than a note: the harness's compaction
trigger for the local models resolves to ~80% of their small served window, so an agent session on them
compacts long before the window is full and pays a full COLD re-prefill of the rewritten
history on the next turn. The rule, the thresholds and the measured baseline live in
`config/agent_context.yaml` (ONE home, C12): this file names no path, no host and no baseline number of
its own, and two of its known-answer controls prove exactly that by reading its own bytes.

READ-ONLY: this rail measures, it never writes a setting. Fixing a fault it reports is a config act.

Usage:  python3 scripts/agent_context_probe.py [--json] [--selftest] [--prefix-audit] [--prefill-ab]
Exit:   rc 0 = every layer coherent | rc 2 = a declared fault | rc 1 = the probe itself failed

READ-ONLY, with ONE declared exception: `--prefill-ab` SENDS three prompts (the two-call A/B that
certifies prefix reuse, plus its control). It is opt-in and OFF the ladder, because a rail that needs
the network must never be the thing that decides whether a build is green. Every other mode only reads.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

CONFIG_REL = "config/agent_context.yaml"   # the ONE home; every other value is read from it (C12)


class ProbeError(SystemExit):
    """Fail-closed: an unreadable declaration is a fault, never a silent pass (C16)."""


def declared_value(cfg: dict[str, Any], *path: str) -> Any:
    """Fail-closed navigation of a key the DECLARATION owns: absent is a fault, never a code default.

    A code fallback for a declared value is a second home for it (C12c), and the rail that counts those
    (`scripts/check_config_defaults.py`) is shrink-only - a rule may not pay for itself with new debt.
    """
    node: Any = cfg
    for key in path:
        if not isinstance(node, dict) or key not in node:
            raise ProbeError("FAIL-CLOSED (agent-context): the declaration carries no "
                             + ".".join(path) + " - and a declared value has ONE home (C12)")
        node = node[key]
    return node


def exit_code(cfg: dict[str, Any], name: str) -> int:
    """The declared exit code for a verdict. A code the declaration does not carry is a fault (C12)."""
    return int(declared_value(cfg, "exit_codes", name))


def repo_root() -> Path:
    """The repository root, derived from this file's own location (never an absolute literal)."""
    return Path(__file__).resolve().parents[1]


def load_config(path: str | None = None) -> dict[str, Any]:
    """Load the context contract. Refuses a missing or non-mapping declaration."""
    import yaml

    p = Path(path) if path else repo_root() / CONFIG_REL
    if not p.is_file():
        raise ProbeError(f"FAIL-CLOSED (agent-context): no declaration at {p} - the rule has ONE home (C12)")
    cfg = yaml.safe_load(p.read_text(encoding='utf-8'))
    if not isinstance(cfg, dict):
        raise ProbeError(f"FAIL-CLOSED (agent-context): {p} does not parse to a mapping")
    return cfg


def home_path(cfg: dict[str, Any], key: str) -> Path:
    """Resolve a declared home to a path. The '#<field>' hint is stripped; '~' is expanded."""
    homes = declared_value(cfg, "homes")
    raw = str(homes.get(key) or "").strip()
    if not raw:
        raise ProbeError(f"FAIL-CLOSED (agent-context): the declaration names no home for {key!r} (C12)")
    return Path(os.path.expanduser(raw.split("#", 1)[0]))


def read_json(path: Path) -> dict[str, Any]:
    """Read a JSON file, refusing anything that is not an object."""
    if not path.is_file():
        raise ProbeError(f"FAIL-CLOSED (agent-context): declared declaration unreadable: {path}")
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ProbeError(f"FAIL-CLOSED (agent-context): {path} is not a JSON object")
    return data


def read_yaml_mapping(path: Path) -> dict[str, Any]:
    """Read a YAML mapping, returning {} when the file is absent (the harness may have no config yet)."""
    import yaml

    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    return data if isinstance(data, dict) else {}


def declared_windows(provider: dict[str, Any]) -> dict[str, int | None]:
    """Layer 2: what the harness is TOLD each model can attend to."""
    out: dict[str, int | None] = {}
    for model in provider.get("models") or []:
        if isinstance(model, dict) and model.get("name"):
            limit = model.get("context_limit")
            out[str(model["name"])] = int(limit) if isinstance(limit, (int, float)) else None
    return out


def provider_auth(provider: dict[str, Any]) -> tuple[str, str | None]:
    """The base URL and the Authorization header, read from the harness's own declaration."""
    base = str(provider.get("base_url") or "").strip()
    auth = None
    headers = provider.get("headers") or {}
    if isinstance(headers, dict):
        for name, value in headers.items():
            if str(name).lower() == "authorization":
                auth = str(value)
    return base, auth


def served_windows(cfg: dict[str, Any], base_url: str, auth: str | None, timeout: int = 10) -> dict[str, Any]:
    """Layer 1: what the SERVER says it can attend to. Returns {'windows': {...}, 'error': str|None}."""
    template = str(declared_value(cfg, "homes", "served_window_endpoint")).strip()
    if not template or not base_url:
        return {"windows": {}, "error": "no served-window endpoint is declared (C12)"}
    url = template.split("#", 1)[0].format(base_url=base_url.rstrip("/"))
    request = urllib.request.Request(url, headers={"Authorization": auth} if auth else {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - declared local home
            payload = json.loads(response.read().decode())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return {"windows": {}, "error": f"{type(exc).__name__}: {exc}"}
    field = template.split("#", 1)[1] if "#" in template else "max_model_len"
    windows: dict[str, int] = {}
    for entry in payload.get("data") or []:
        if isinstance(entry, dict) and entry.get("id") is not None and isinstance(entry.get(field), (int, float)):
            windows[str(entry["id"])] = int(entry[field])
    return {"windows": windows, "error": None}


def alias_map(cfg: dict[str, Any]) -> dict[str, str]:
    """D-3209: the repo-derived slug -> canonical engine id map. One id per bytes (D-3034).

    A slug the engine registers is the SAME bytes as a declared canonical model; counting it separately
    double-counts residency. Resolving it is a classification, never a measurement and never a fault.
    """
    rule = cfg.get("parity_rule") or {}
    raw = rule.get("alias_map") or {}
    return {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def parked_models(cfg: dict[str, Any]) -> set[str]:
    """D-3209: served-but-deliberately-never-loaded models. A DECLARED state, never an absence (D-2957)."""
    rule = cfg.get("parity_rule") or {}
    return {str(name) for name in (rule.get("parked_models") or [])}


def parity(served: dict[str, int], declared: dict[str, int | None], cfg: dict[str, Any]) -> dict[str, str]:
    """Layer 1 vs Layer 2. The verdict per model; the vocabulary comes from the declaration.

    D-3209 split: a repo-derived slug on the SERVED side is an ALIAS (same bytes, resolve to canonical,
    never a fault), and a served-but-never-loaded model is PARKED (a declared state, never an absence).
    Only a model that is neither - served with no declaration, or declared with no served window - is
    UNVERIFIABLE, which is the one case that is a genuine routability defect rather than a naming of
    already-classified bytes.
    """
    rule = cfg.get("parity_rule") or {}
    below, above = rule.get("on_served_below_declared"), rule.get("on_declared_below_served")
    missing = rule.get("on_missing_either_side")
    on_alias = rule.get("on_alias")
    on_parked = rule.get("on_parked")
    aliases = alias_map(cfg)
    parked = parked_models(cfg)
    verdicts: dict[str, str] = {}
    for model in sorted(set(served) | set(declared)):
        s, d = served.get(model), declared.get(model)
        if model in parked and s is not None:
            verdicts[model] = str(on_parked)
        elif model in aliases and s is not None:
            verdicts[model] = str(on_alias)
        elif s is None or d is None:
            verdicts[model] = str(missing)
        elif s == d:
            verdicts[model] = "ok"
        elif s < d:
            verdicts[model] = str(below)
        else:
            verdicts[model] = str(above)
    return verdicts


def register_windows(cfg: dict[str, Any]) -> dict[str, int | None]:
    """Layer 2b: the SELECTION register's own belief about the window each candidate is GRANTED (BUG-1380).

    This number decides WHICH MODEL MAY HOLD WHICH ROLE: `scripts/hardware_calibrate.py` refuses a role whose
    `min_ctx` exceeds the id's granted window, so a register that is wrong here silently under-seats a capability
    (declared below the truth) or seats a role the engine will refuse at 400 (declared above it). And nothing read
    it: MEASURED 2026-11-10, the repo's own dated `served:` map was consumed by NO code and had gone stale when the
    engine's per-id grant changed for four ids, while the engine's live answer was already being read one function
    above. The path and the shape are the DECLARATION's (`homes.seat_register`, C12), never this file's.
    """
    template = str(declared_value(cfg, "homes", "seat_register")).strip()
    path, _, selector = template.partition("#")
    if not path or not selector:
        raise ProbeError("FAIL-CLOSED (agent-context): homes.seat_register must read '<path>#<selector>' (C12)")
    doc = read_yaml_mapping(repo_root() / path)
    parts = selector.split(".")
    out: dict[str, int | None] = {}
    for row in doc.get(parts[0]) or []:
        if not isinstance(row, dict) or not row.get("model"):
            continue
        cell: Any = row
        for part in parts[1:]:
            if part.startswith("<"):
                continue   # the row selector: the list is KEYED by model, so the row IS the cell here
            cell = cell.get(part) if isinstance(cell, dict) else None
        out[str(row["model"])] = (
            int(cell) if isinstance(cell, int) and not isinstance(cell, bool) else None
        )
    if not out:
        raise ProbeError("FAIL-CLOSED (agent-context): the seat register declares NO candidate window - a "
                         "contest with no subject proves nothing (C12/BUG-492)")
    return out


def register_verdicts(
    served: dict[str, int], register: dict[str, int | None], cfg: dict[str, Any]
) -> dict[str, str]:
    """Layer 2b vs Layer 1: the SAME parity vocabulary, over the register's OWN subjects only.

    Two rules keep it honest. A candidate the register declares ABSENT (no window, with its reason - the phantom
    of BUG-1379) is a DECLARED state and never a fault (D-2957) - unless the engine serves that id, at which point
    the absence is a lie and is reported as one. And the comparison is restricted to the register's subjects, so a
    served model the register never names (a control model, a park, an alias) is not counted twice as a fault here
    when layer 2 has already spoken about it.
    """
    absent = {model for model, window in register.items() if window is None}
    declared = {model: window for model, window in register.items() if window is not None}
    verdicts = parity({m: w for m, w in served.items() if m in declared}, declared, cfg)
    missing = str((cfg.get("parity_rule") or {}).get("on_missing_either_side"))
    for model in sorted(absent & set(served)):
        verdicts[model] = missing
    return verdicts


def effective_trigger(window: int, threshold: float, cap: int) -> int:
    """Layer 3: the trigger is the EARLIER of the percentage and the cap (goose's own semantics)."""
    return int(min(threshold * window, cap))


def resolve_trigger_inputs(cfg: dict[str, Any], harness: dict[str, Any]) -> dict[str, Any]:
    """Read the trigger's inputs from the process env, then the harness's own config, then the default."""
    trigger = cfg.get("trigger") or {}
    out: dict[str, Any] = {}
    for label, env_key, default_key in (
        ("threshold", "threshold_env", "threshold_default"),
        ("cap", "cap_env", "cap_default"),
    ):
        env_name = str(trigger.get(env_key, ""))
        raw = os.environ.get(env_name) if env_name else None
        source = "process env" if raw is not None else "default"
        if raw is None:
            raw = harness.get(env_name)
            source = "harness config" if raw is not None else "default"
        if raw is None:
            raw = trigger.get(default_key)
        out[label] = {"value": raw, "source": source, "env": env_name}
    out["threshold"]["value"] = float(out["threshold"]["value"])
    out["cap"]["value"] = int(out["cap"]["value"])
    return out


def window_class(window: int, classes: dict[str, Any]) -> str | None:
    """The MOST capable class the window satisfies; first-declared wins a tie (the rule is declared)."""
    best: tuple[int, str] | None = None
    for name, spec in classes.items():
        minimum = spec.get("min_window") if isinstance(spec, dict) else None
        if not isinstance(minimum, (int, float)) or window < minimum:
            continue
        if best is None or int(minimum) > best[0]:
            best = (int(minimum), str(name))
    return best[1] if best else None


def measured_prompt_tokens(record: dict[str, Any]) -> int:
    """A prompt size is MEASURED or it is REFUSED. BUG-794: an estimate published a claim that was false."""
    if record.get("estimated"):
        raise ProbeError("FAIL-CLOSED (agent-context): a prompt size derived from a chars-per-token rule is "
                         "not a measurement - read the server's own counter instead (BUG-794)")
    value = record.get("prompt_tokens")
    if not isinstance(value, (int, float)) or value <= 0:
        raise ProbeError("FAIL-CLOSED (agent-context): a reading with no measured prompt size is refused")
    return int(value)


def prefill_seconds(prompt_tokens: int, tps: float | None) -> float | None:
    """Layer 5: the seconds a turn spends BEFORE its first decoded token (None when throughput is unmeasured)."""
    if not isinstance(tps, (int, float)) or tps <= 0:
        return None
    return round(float(prompt_tokens) / float(tps), 1)


def measured_prefill(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Layer 5's measured rows, resolved across EVERY dated readings block (BUG-1075).

    The first form of this reader named ONE literal key (`measured_20261014`), so a model measured on any later
    day was invisible and received NO route at all - fail-closed, and silently, because "no route" prints as an
    absence rather than as a defect. A reading is now filed under the MOMENT it was taken: the reader walks every
    top-level block whose name the declaration's pattern matches, requires each row to carry its own
    `measured_at`, and resolves NEWEST-FIRST per model so a fresh reading supersedes an older one without any
    block being rewritten (D-2642). A row with no moment is REFUSED rather than inherited from the block name:
    an undated number is a claim whose date nobody can check (D-2660), and inheriting it is how a block named
    for one day came to hold rows measured on three others.
    """
    pattern = re.compile(str(declared_value(cfg, "measurements", "block_pattern")))
    reading_key = str(declared_value(cfg, "measurements", "reading_key"))
    required = [str(key) for key in (declared_value(cfg, "measurements", "row_requires") or [])]
    rows: dict[str, dict[str, Any]] = {}
    for block in sorted(name for name in cfg if pattern.match(str(name))):
        section = cfg.get(block)
        table = section.get(reading_key) if isinstance(section, dict) else None
        for model, row in (table or {}).items():
            if not isinstance(row, dict):
                continue                 # an explicitly unmeasured model is a HOLE, not an error
            absent = [key for key in required if not row.get(key)]
            if absent:
                raise ProbeError(f"FAIL-CLOSED (agent-context): {block}.{reading_key}.{model} carries no "
                                 + ", ".join(absent) + " - a reading is filed under the moment it was taken "
                                 "(D-2660), and an inherited date is a date nobody measured")
            moment = str(row["measured_at"])          # ISO-8601: lexical order IS chronological order
            prior = rows.get(str(model))
            if prior is None or moment >= str(prior["measured_at"]):
                rows[str(model)] = {"prompt_tokens": measured_prompt_tokens(row),
                                    "prefill_tps": row.get("prefill_tps"), "decode_tps": row.get("decode_tps"),
                                    "measured_at": moment, "block": str(block)}
    return rows


def bill_basis(prompt_tokens: Any, working_set: Any, cfg: dict[str, Any]) -> str:
    """Whether a reading was taken AT the class's working set: below it, the row is a reading, not a bill.

    MEASURED 2026-10-17 (FINDING_2, config/agent_context.yaml): the SAME model read 71.3 tok/s at 2,677 prompt
    tokens and 210 tok/s at 50,082 - so a fixed small-prompt floor is not comparable to a class bill, and a
    route granted from one is arithmetic rather than a measurement. The threshold is the CLASS's own working
    set, which the declaration already owns; the below-floor verdict is declared too, never a code literal.
    """
    if not isinstance(prompt_tokens, (int, float)) or not isinstance(working_set, (int, float)):
        return "unknown"
    if float(prompt_tokens) >= float(working_set):
        return "class_context"
    return str(declared_value(cfg, "measurements", "under_floor_verdict"))


def prefill_bill(window: int, tps: float | None, classes: dict[str, Any], cfg: dict[str, Any],
                 reading_prompt_tokens: Any = None) -> dict[str, Any]:
    """Layer 5, the TWO-SIDED predicate: a class is satisfied by the WINDOW and by the PREFILL BILL.

    The window is the FLOOR a class declares; the bill is what a turn actually costs. A model with a
    large window and a small throughput satisfies the floor and fails the bill - and the class's
    WORKING SET is what gets divided, never the window: a window is not a budget.

    `reading_prompt_tokens` is the size the throughput was MEASURED at, and it decides each class row's
    `basis`: `class_context` when the reading reaches that class's working set, otherwise the declared
    below-floor verdict. A route is never hidden - it is LABELLED, so a reader can tell a measured route
    from an extrapolated one (BUG-1075; FINDING_2).
    """
    policy = str(declared_value(cfg, "prefill_budget", "unknown_tps"))
    evaluated: list[dict[str, Any]] = []
    for name, spec in classes.items():
        if not isinstance(spec, dict):
            continue
        floor, working, allowed = spec.get("min_window"), spec.get("working_set"), spec.get("prefill_budget_s")
        if not isinstance(floor, (int, float)) or window < floor:
            continue
        seconds = prefill_seconds(int(working), tps) if isinstance(working, (int, float)) else None
        if seconds is None:
            verdict = policy
        elif isinstance(allowed, (int, float)) and seconds <= float(allowed):
            verdict = "routable"
        else:
            verdict = "prefill_bill"
        evaluated.append({"class": str(name), "min_window": floor, "working_set": working,
                          "seconds": seconds, "budget_s": allowed, "verdict": verdict,
                          "basis": bill_basis(reading_prompt_tokens, working, cfg)})
    routable = [row for row in evaluated if row["verdict"] == "routable"]
    best = max(routable, key=lambda row: row["min_window"], default=None)
    return {"window": window, "prefill_tps": tps, "unknown_tps_policy": policy, "evaluated": evaluated,
            "routable": [row["class"] for row in routable], "best": best["class"] if best else None}


def cache_verdict(proof: dict[str, Any]) -> str:
    """The proof's NUMBERS decide the verdict; the prose in `status` is a label, never the evidence.

    A measured speedup below the declared bar is DISPROVEN - never "unknown", because the run HAPPENED.
    An unrun proof is `not_yet_run`, and a declaration that carries neither is a fault, not a pass.
    """
    measured = proof.get("measured_20261014") or {}
    speedup, bar = measured.get("speedup_measured"), proof.get("min_speedup")
    if isinstance(speedup, (int, float)) and isinstance(bar, (int, float)):
        return "proven" if float(speedup) >= float(bar) else "disproven"
    if str(proof.get("status", "")).strip().lower().startswith("not_yet_run"):
        return "not_yet_run"
    return "undeclared"


def prefix_rows_from_source(source: str, label: str, floor: int) -> dict[str, list[dict[str, Any]]]:
    """Classify every module-level *SYSTEM* constant in ONE file's source (pure: source in, rows out).

    Four things a grep cannot tell apart: a byte-stable PROMPT, a prompt BUILT per call (an f-string or
    a concatenation - unique every call, amortisable by nothing), a name that merely mentions a system
    (a role string, a token budget), and a constant too short to be a prompt at all.
    """
    import ast

    out: dict[str, list[dict[str, Any]]] = {"stable": [], "volatile": [], "ignored": []}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return out
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        names = [t.id for t in node.targets if isinstance(t, ast.Name) and "SYSTEM" in t.id]
        if not names:
            continue
        name = names[0]
        literal = isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
        row: dict[str, Any] = {"file": label, "name": name,
                               "chars": len(node.value.value) if literal else None}
        if not literal:
            row["state"] = ("built_per_call" if isinstance(node.value, (ast.JoinedStr, ast.BinOp, ast.Call))
                            else "not_a_prompt")
            out["volatile" if row["state"] == "built_per_call" else "ignored"].append(row)
        elif len(node.value.value) < floor:
            row["state"] = "below_the_declared_prompt_floor"
            out["ignored"].append(row)
        else:
            row["state"] = "byte_stable"
            out["stable"].append(row)
    return out


def prefix_audit(cfg: dict[str, Any]) -> dict[str, Any]:
    """The pipeline's amortisation PRECONDITION, over the pipeline's own source.

    A prefix that interpolates a date, a run id or a path is unique per call, so NO amount of batching
    can amortise it. And a prefix is only worth amortising if it is LONG: the classified rows are the
    precondition, so a label counted as a prefix would overstate what packing can buy.
    """
    declared_stable = int(declared_value(cfg, "pipeline_stages", "system_prefixes_verified_byte_stable"))
    floor = int(declared_value(cfg, "pipeline_stages", "min_prompt_chars"))
    totals: dict[str, list[dict[str, Any]]] = {"stable": [], "volatile": [], "ignored": []}
    for path in sorted((repo_root() / "pipeline").glob("*.py")):
        rows = prefix_rows_from_source(path.read_text(encoding='utf-8'), path.name, floor)
        for key, items in rows.items():
            totals[key].extend(items)
    return {"declared_stable": declared_stable, "stable": len(totals["stable"]), "rows": totals["stable"],
            "volatile": totals["volatile"], "ignored": totals["ignored"],
            "prompt_floor_chars": floor, "ok": len(totals["stable"]) >= declared_stable}


def ab_probe(cfg: dict[str, Any], model: str, prompt_tokens: int, timeout: int = 900) -> dict[str, Any]:
    """The ONLY certification of prefix REUSE: one identical prefix, two calls, the server's own count.

    Sends, so it is opt-in and declared OFF the ladder. The third call is the CONTROL: the same prefix
    on a DIFFERENT model must NOT be reused, which is what makes the first two a measurement of a cache
    rather than of a page of memory that happened to be warm.
    """
    ab = (cfg.get("prefill_budget") or {}).get("ab_probe") or {}
    filler = str(declared_value(cfg, "prefill_budget", "ab_probe", "filler"))
    per_unit = float(declared_value(cfg, "prefill_budget", "ab_probe", "chars_per_token_measured"))
    if not filler or per_unit <= 0:
        raise ProbeError("FAIL-CLOSED (agent-context): the A/B names no declared filler or its measured "
                         "chars-per-token rate - a probe may not invent either (C12)")
    prefix = (filler * (int(prompt_tokens * per_unit) // len(filler) + 1))[: int(prompt_tokens * per_unit)]
    provider = read_json(home_path(cfg, "declaration"))
    base_url, auth = provider_auth(provider)
    template = str(declared_value(cfg, "homes", "chat_endpoint")).split("#", 1)[0]
    if not template or not base_url:
        raise ProbeError("FAIL-CLOSED (agent-context): the declaration names no chat endpoint (C12)")
    url = template.format(base_url=base_url.rstrip("/"))

    def once(target: str, tail: str) -> dict[str, Any]:
        payload = {"model": target, "max_tokens": 1, "temperature": 0.0, "stream": False,
                   "messages": [{"role": "system", "content": "You are a terse assistant."},
                                {"role": "user", "content": prefix + "\n" + tail}]}
        started = time.time()
        body = _post_json(url, payload, auth, timeout)
        usage = body.get("usage") or {}
        return {"model": target, "seconds": round(time.time() - started, 1),
                "prompt_tokens": usage.get("prompt_tokens"),
                "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
                "prefill_tps": usage.get("prompt_tokens_per_second")}

    first, second = once(model, "Reply OK (a)"), once(model, "Reply OK (b)")
    control = once(str(declared_value(cfg, "prefill_budget", "ab_probe", "control_model")), "Reply OK (c)")
    speedup = None
    if first.get("seconds") and second.get("seconds"):
        speedup = round(float(first["seconds"]) / float(second["seconds"]), 2)
    proof = declared_value(cfg, "cache_accounting", "proof")
    bar = proof.get("min_speedup")
    sent = {"chars": len(prefix), "tokens_estimated_from_the_declared_rate": prompt_tokens}
    return {"model": model, "sent": sent, "call1": first, "call2": second, "control_call": control,
            "control_model": ab.get("control_model"), "speedup": speedup, "bar": bar,
            "verdict": ("proven" if isinstance(speedup, float) and isinstance(bar, (int, float))
                        and speedup >= float(bar) else "disproven")}


def _post_json(url: str, payload: dict[str, Any], auth: str | None, timeout: int) -> dict[str, Any]:
    """The one POST this probe ever makes; reached only by the declared, off-ladder A/B mode."""
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = auth
    request = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - declared local home
        return json.loads(response.read().decode())


def ledger_summary(db: Path, cfg: dict[str, Any]) -> dict[str, Any]:
    """Layer 4: the measured cache evidence, with ABSENT != ZERO (D-2957) held as a rule, not a habit."""
    ledger = declared_value(cfg, "homes", "cache_ledger")
    table = str(ledger).split("#", 1)[1] if "#" in str(ledger) else ""
    if not db.is_file() or not table:
        return {"available": False, "reason": f"declared ledger unreadable or unnamed: {db}", "per_model": []}
    field = str(declared_value(cfg, "cache_accounting", "field"))
    input_field = str(declared_value(cfg, "cache_accounting", "input_field"))
    min_calls = int(declared_value(cfg, "cache_accounting", "min_calls_for_a_ratio"))
    query = (
        f'SELECT model, COUNT(*), SUM("{input_field}"), SUM("{field}"), COUNT("{field}") '  # noqa: S608 - names declared
        f'FROM "{table}" GROUP BY model ORDER BY 3 DESC'
    )
    try:
        connection = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        rows = connection.execute(query).fetchall()
        connection.close()
    except sqlite3.Error as exc:
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}", "per_model": []}
    out_rows = []
    for model, calls, tokens_in, cache_sum, cache_present in rows:
        carried = int(cache_present or 0)
        ratio = (float(cache_sum) / float(tokens_in)) if cache_sum is not None and tokens_in else None
        if carried < min_calls or ratio is None:
            verdict = "unknown_not_zero" if carried == 0 else "inconclusive"
        else:
            verdict = "measured"
        out_rows.append({
            "model": model, "calls": int(calls), "input_tokens": int(tokens_in or 0),
            "cache_read_tokens": None if cache_sum is None else int(cache_sum),
            "rows_carrying_the_field": carried, "cache_read_ratio": ratio, "verdict": verdict,
        })
    return {"available": True, "reason": None, "per_model": out_rows, "min_calls_for_a_ratio": min_calls}


def prefix_hazards(cfg: dict[str, Any], harness: dict[str, Any]) -> list[dict[str, str]]:
    """The prefix-stability hazards this machine can settle from its own live declaration."""
    stability = declared_value(cfg, "prefix_stability")
    injections = [str(name) for name in (stability.get("injection_envs") or [])]
    if not injections:
        raise ProbeError("FAIL-CLOSED (agent-context): prefix_stability names no injection_envs - the "
                         "probe cannot report an injection hazard it has not been told how to look for (C12)")
    found: list[dict[str, str]] = []
    live = sorted(name for name in injections if os.environ.get(name) or harness.get(name))
    found.append({
        "hazard": "per_turn_injection_at_the_head",
        "state": "PRESENT" if live else "ABSENT (measured)",
        "detail": f"per-turn injection variables set: {live}" if live else "no per-turn injection is configured",
    })
    return found


def build_report(cfg: dict[str, Any]) -> dict[str, Any]:
    """Measure all four layers and assemble the report. Nothing here writes anything."""
    provider = read_json(home_path(cfg, "declaration"))
    harness = read_yaml_mapping(home_path(cfg, "harness_config"))
    base_url, auth = provider_auth(provider)
    served = served_windows(cfg, base_url, auth)
    declared = declared_windows(provider)
    verdicts = parity(served["windows"], declared, cfg)
    register = register_windows(cfg)
    register_v = register_verdicts(served["windows"], register, cfg)
    inputs = resolve_trigger_inputs(cfg, harness)
    classes = declared_value(cfg, "classes")
    prefill_rows = measured_prefill(cfg)
    aliases = alias_map(cfg)
    parked = parked_models(cfg)
    routes = {}
    for model, window in sorted(served["windows"].items()):
        if model in aliases or model in parked:
            continue   # not a routing slot (D-3209): an alias is re-registered bytes, a parked model is never-loaded
        row = prefill_rows.get(model) or {}
        tps = row.get("prefill_tps")
        bill = prefill_bill(window, tps, classes, cfg, reading_prompt_tokens=row.get("prompt_tokens"))
        routes[model] = {
            "window": window,
            "class": window_class(window, classes),
            "trigger": effective_trigger(window, inputs["threshold"]["value"], inputs["cap"]["value"]),
            "prefill_tps": tps,
            "reading_prompt_tokens": row.get("prompt_tokens"),
            "measured_at": row.get("measured_at"),
            "evaluated": bill["evaluated"],
            "routable_classes": bill["routable"],
            "best_class": bill["best"],
        }
    ledger = ledger_summary(home_path(cfg, "cache_ledger"), cfg)
    proof = declared_value(cfg, "cache_accounting", "proof")
    return {
        "served": served["windows"],
        "served_error": served["error"],
        "declared": declared,
        "parity": verdicts,
        "register": register,
        "register_verdicts": register_v,
        "trigger_inputs": inputs,
        "routes": routes,
        "ledger": ledger,
        "cache_verdict": cache_verdict(proof),
        "cache_proof_bar": proof.get("min_speedup"),
        "cache_proof_status": proof.get("status"),
        "prefix_hazards": prefix_hazards(cfg, harness),
    }


def render(report: dict[str, Any], cfg: dict[str, Any]) -> int:
    """Print the report and return the exit code the declaration names."""
    faults: list[str] = []
    print("== LAYER 1/2 - served window vs declaration ==")
    for model, verdict in sorted(report["parity"].items()):
        window = report["served"].get(model)
        print(f"   {verdict:16} {model:44} served={window if window is not None else 'UNREADABLE'}")
    if report["served_error"]:
        faults.append(f"the served window is unreadable ({report['served_error']}) - every parity verdict is UNVERIFIABLE")
    rule = declared_value(cfg, "parity_rule")
    non_fault = {"ok", str(rule.get("on_alias")), str(rule.get("on_parked"))}
    for model, verdict in report["parity"].items():
        if verdict not in non_fault:
            faults.append(f"{model}: {verdict}")
    print("== LAYER 2b - the seat register's granted window vs the served one ==")
    for model, verdict in sorted(report["register_verdicts"].items()):
        print(f"   {verdict:16} {model:44} declared={report['register'].get(model)} "
              f"served={report['served'].get(model)}")
    for model, verdict in report["register_verdicts"].items():
        if verdict not in non_fault:
            faults.append(f"{model}: {verdict} (the seat register, BUG-1380)")
    if report["cache_verdict"] == "undeclared":
        faults.append("the cache proof carries NO measured verdict and no not-yet-run status: a rail that "
                      "cannot say whether reuse was measured cannot say whether the local loop is affordable")
    print("== LAYER 3 - the derived compaction trigger ==")
    for label, spec in report["trigger_inputs"].items():
        print(f"   {label:10} {spec['value']!r:>10}  from {spec['source']} ({spec['env']})")
    for model, spec in sorted(report["routes"].items()):
        print(f"   trigger {spec['trigger']:>8} for a {spec['window']:>7} window  class={spec['class']}  {model}")
    print("== LAYER 4 - the measured cache evidence ==")
    if not report["ledger"]["available"]:
        print(f"   UNKNOWN (not zero): {report['ledger']['reason']}")
    for row in report["ledger"]["per_model"]:
        ratio = "n/a" if row["cache_read_ratio"] is None else f"{row['cache_read_ratio']:.1%}"
        print(f"   {row['verdict']:16} calls={row['calls']:>6} input={row['input_tokens']:>12} "
              f"carrying={row['rows_carrying_the_field']:>5} ratio={ratio:>7}  {row['model']}")
    print(f"== LAYER 4b - the cache proof reads: {report['cache_verdict']} "
          f"(declared bar {report['cache_proof_bar']}x, declared status {report['cache_proof_status']!r}) ==")
    print("== LAYER 5 - the prefill bill (a window is not a budget) ==")
    for model, spec in sorted(report["routes"].items()):
        if spec["prefill_tps"] is None:
            print(f"   UNMEASURED throughput -> NO route, fail-closed: {model}")
            continue
        print(f"   {float(spec['prefill_tps']):>7.1f} tok/s  best={str(spec['best_class']):13} "
              f"routable={spec['routable_classes']}  {model}   "
              f"reading={spec['reading_prompt_tokens']} tok @ {spec['measured_at']}")
        for row in spec["evaluated"]:
            print(f"        {row['class']:16} working_set={row['working_set']:>7} seconds={row['seconds']} "
                  f"budget_s={row['budget_s']} -> {row['verdict']}   basis={row['basis']}")
    for hazard in report["prefix_hazards"]:
        print(f"== PREFIX - {hazard['hazard']}: {hazard['state']} - {hazard['detail']}")
    if faults:
        #: THE WORD FOLLOWS THE DECLARED CODE, NOT A LITERAL (C12; and this is BUG-1371's class one rail over - a
        #: message that mislabels its own state). `fault` is declared 2, and the recipe maps 2 to ok, so this
        #: reading is OWNER-OWED: loud, never fatal (BUG-457). MEASURED 2026-11-10: the ladder recorded this very
        #: line `ok 0.2s` while its printed "FAIL" led a reader of the log to count it among the six real faults.
        fatal = exit_code(cfg, "fault") == exit_code(cfg, "error")
        print(f"\n{'FAIL' if fatal else 'OWED'} agent-context: {len(faults)} declared fault(s)")
        for fault in faults:
            print(f"   - {fault}")
        return exit_code(cfg, "fault")
    print("\nok agent-context: the four layers agree, and nothing measured was written")
    return exit_code(cfg, "ok")


#: ── END OF THE REPORT PATH ──────────────────────────────────────────────────────────────────────
#: Everything ABOVE this line can reach a reader as a printed path, host or number, so it may name
#: none of them (C12). Everything BELOW is control data: a KNOWN ANSWER is allowed to name the baseline
#: the declaration owns - that is what makes it known - and the control proves the split holds.
REPORT_PATH_MARKER = "#: ── END OF THE REPORT PATH"

#: The prefix auditor's own fixture: one module with all FOUR shapes the classifier must separate, so
#: the control cannot pass by classifying everything the same way.
PREFIX_FIXTURE_SOURCE = (
    'SYSTEM_PROMPT = "{pad}"\n'
    'SYSTEM = "system"\n'
    'SYSTEM_LIVE = f"built per call {pad}"\n'
    'MAX_SYSTEM_CHARS = 400\n'
)
#: The forbidden set and the baseline numbers are DECLARED (config/agent_context.yaml#self_scan, C12):
#: a fixture nobody declares is a magic value with a good excuse, and this self-scan is the rail that
#: proves the report path names neither a path, a host nor a number the declaration owns.
CONTROL_LABELS = (
    "the_trigger_is_the_earlier_of_the_percentage_and_the_cap",
    "a_cap_below_the_percentage_binds",
    "a_served_window_below_the_declaration_is_a_truncation_risk",
    "a_declaration_below_the_served_window_is_a_wasted_window",
    "parity_is_ok_only_when_the_two_are_equal",
    "a_model_with_no_served_window_is_unverifiable_never_routed",
    "the_route_is_the_most_capable_class_the_window_satisfies",
    "a_window_below_every_class_satisfies_none",
    "a_zero_cache_read_with_no_ratio_is_unknown_never_zero",
    "the_probe_names_no_path_or_host_of_its_own",
    "the_report_path_names_no_baseline_number_the_declaration_owns",
    "an_undeclared_injection_env_list_is_refused",
    "a_model_that_cannot_pay_the_prefill_bill_is_not_routable_to_the_class",
    "the_working_set_is_divided_not_the_window",
    "a_measured_cache_failure_is_disproven_and_never_unknown",
    "an_estimated_prompt_size_is_refused_as_a_measurement",
    "the_prompt_floor_separates_a_prefix_from_a_label",
    "a_reading_row_that_names_no_measured_at_is_refused",
    "a_newer_dated_block_supersedes_an_older_one_without_rewriting_it",
    "a_reading_below_the_class_working_set_is_a_reading_not_a_bill",
    "the_second_agent_loop_point_is_priced_by_the_same_predicate",
    "a_repo_slug_alias_resolves_to_its_declared_bytes_never_unverifiable",
    "a_served_but_parked_model_is_a_declared_state_never_unverifiable",
    "a_genuinely_undeclared_served_model_is_still_unverifiable",
    "the_seat_register_is_contested_against_the_served_grant",
    "a_register_that_understates_a_grant_is_a_wasted_window",
    "a_register_that_overstates_a_grant_is_a_truncation_risk",
    "a_declared_absent_candidate_is_a_state_until_the_engine_serves_it",
)


def report_path_source() -> str:
    """This file UP TO the controls: the part that can emit a number, path or host to a reader."""
    return Path(__file__).read_text(encoding='utf-8').split(REPORT_PATH_MARKER, 1)[0]


def selftest(cfg: dict[str, Any]) -> int:
    """Known-answer controls. Every control calls the SAME helper the report calls (D-2679)."""
    passed = 0
    total = 0
    classes = {"agent_loop": {"min_window": 131072}, "agent_probe": {"min_window": 32768},
               "pipeline_batch": {"min_window": 32768}}

    def control(label: str, ok: bool) -> None:
        nonlocal passed, total
        total += 1
        if ok:
            passed += 1
        print(f"   {'ok  ' if ok else 'FAIL'} {label}")

    control(CONTROL_LABELS[0], effective_trigger(32768, 0.8, 225000) == 26214)
    control(CONTROL_LABELS[1], effective_trigger(262144, 0.8, 200000) == 200000)
    rule = {"on_served_below_declared": "truncation_risk", "on_declared_below_served": "wasted_window",
            "on_missing_either_side": "unverifiable"}
    control(CONTROL_LABELS[2], parity({"m": 16384}, {"m": 32768}, {"parity_rule": rule}) == {"m": "truncation_risk"})
    control(CONTROL_LABELS[3], parity({"m": 65536}, {"m": 32768}, {"parity_rule": rule}) == {"m": "wasted_window"})
    control(CONTROL_LABELS[4], parity({"a": 32768, "b": 1}, {"a": 32768, "b": 2}, {"parity_rule": rule})["a"] == "ok")
    control(CONTROL_LABELS[5], parity({"a": 1}, {"a": 2, "b": 2}, {"parity_rule": rule})["b"] == "unverifiable")
    alias_rule = {**rule, "on_alias": "alias", "on_parked": "parked",
                  "alias_map": {"org--model": "model"}, "parked_models": ["org--parked"]}
    control(CONTROL_LABELS[21],
            parity({"org--model": 262144, "model": 32768}, {"model": 32768}, {"parity_rule": alias_rule})
            ["org--model"] == "alias")
    control(CONTROL_LABELS[22],
            parity({"org--parked": 262144}, {}, {"parity_rule": alias_rule})["org--parked"] == "parked")
    control(CONTROL_LABELS[23],
            parity({"ghost": 32768}, {}, {"parity_rule": alias_rule})["ghost"] == "unverifiable")
    #: BUG-1380: layer 2b contests the SEAT REGISTER, which is the number that decides eligibility, not routing.
    #: Both directions, because a rail that only catches an overstatement cannot see a wasted capability.
    rule_only = {"parity_rule": rule}
    control(CONTROL_LABELS[24],
            register_verdicts({"m": 32768}, {"m": 32768}, rule_only) == {"m": "ok"})
    control(CONTROL_LABELS[25],
            register_verdicts({"m": 32768}, {"m": 8192}, rule_only) == {"m": "wasted_window"})
    control(CONTROL_LABELS[26],
            register_verdicts({"m": 32768}, {"m": 131072}, rule_only) == {"m": "truncation_risk"})
    #: the phantom rule (BUG-1379): declared absent is a STATE while the engine serves nothing, and becomes a lie
    #: the moment it does. One control, two readings - the second is what makes the first mean anything.
    control(CONTROL_LABELS[27],
            register_verdicts({}, {"ghost": None}, rule_only) == {}
            and register_verdicts({"ghost": 262144}, {"ghost": None}, rule_only) == {"ghost": "unverifiable"})
    control(CONTROL_LABELS[6], window_class(262144, classes) == "agent_loop"
            and window_class(131072, classes) == "agent_loop"
            and window_class(32768, classes) == "agent_probe")
    control(CONTROL_LABELS[7], window_class(4096, classes) is None)
    # the ABSENT != ZERO rule, exercised on a real query against an in-memory ledger (D-2957)
    connection = sqlite3.connect(":memory:")
    connection.execute('CREATE TABLE "usage_ledger" (model TEXT, input_tokens INT, cache_read_tokens INT)')
    connection.executemany('INSERT INTO "usage_ledger" VALUES (?,?,?)',
                           [("local", 1000, None), ("local", 1000, None)])
    connection.commit()
    probe = {"homes": {"cache_ledger": "x#usage_ledger"},
             "cache_accounting": {"field": "cache_read_tokens", "input_field": "input_tokens",
                                  "min_calls_for_a_ratio": 1}}
    _fd, _tmp_path = tempfile.mkstemp(prefix="agent_context_probe_selftest_", suffix=".db")
    os.close(_fd)  # sqlite3 reopens by name; mkstemp gives a UNIQUE, empty file (BUG-1127: no fixed name)
    tmp = Path(_tmp_path)
    try:
        target = sqlite3.connect(str(tmp))          # the FILE-backed copy exercises the real code path
        connection.backup(target)
        target.close()
        rows = ledger_summary(tmp, probe)["per_model"]
        control(CONTROL_LABELS[8], len(rows) == 1 and rows[0]["verdict"] == "unknown_not_zero"
                and rows[0]["cache_read_ratio"] is None and rows[0]["rows_carrying_the_field"] == 0)
    finally:
        connection.close()
        tmp.unlink(missing_ok=True)
    report_path = report_path_source()
    scan = declared_value(cfg, "self_scan")
    forbidden = tuple(str(lit) for lit in (scan.get("forbidden_everywhere") or []))
    baselines = tuple(str(num) for num in (scan.get("baseline_numbers") or []))
    if not forbidden or not baselines:
        raise ProbeError("FAIL-CLOSED (agent-context): self_scan declares no fixtures - a self-scan with no "
                         "declared forbidden set proves nothing (C12)")
    control(CONTROL_LABELS[9], not [lit for lit in forbidden if lit in report_path])
    control(CONTROL_LABELS[10], not [num for num in baselines if num in report_path_source()]
            and REPORT_PATH_MARKER == str(scan.get("marker")))
    refused = False
    try:
        prefix_hazards({"prefix_stability": {}}, {})
    except ProbeError:
        refused = True
    control(CONTROL_LABELS[11], refused)

    # ── LAYER 5: the prefill bill, asserted against the DECLARATION's own measured throughputs ──
    live_classes = declared_value(cfg, "classes")
    throughputs = [float(row["prefill_tps"]) for row in measured_prefill(cfg).values()
                   if isinstance(row.get("prefill_tps"), (int, float))]
    if not throughputs:
        raise ProbeError("FAIL-CLOSED (agent-context): no measured throughput is declared - the prefill "
                         "bill cannot be controlled, and a control that cannot run is not a control")
    floor = int(declared_value(cfg, "classes", "agent_loop")["min_window"])
    # THE BOUNDARY IS DERIVED, NOT BORROWED FROM A MODEL. This control first read "the fastest measured
    # throughput must route to agent_loop" - and on 2026-10-27 that turned RED the moment the last under-floor
    # reading was replaced, because the only model that had ever cleared the bill cleared it on a 4,468-token
    # number (D-3199 limb 2). A control whose verdict depends on which model happens to be fast is not testing
    # the predicate; it is testing the roster. So the rate a class DEMANDS is computed from the class's own
    # working set and budget, and the control proves the predicate on both sides of that boundary.
    loop_class = live_classes["agent_loop"]
    needed = float(loop_class["working_set"]) / float(loop_class["prefill_budget_s"])
    fast = prefill_bill(floor, needed * 2, live_classes, cfg)
    slow = prefill_bill(floor, needed / 2, live_classes, cfg)
    control(CONTROL_LABELS[12], "agent_loop" in fast["routable"] and "agent_loop" not in slow["routable"])
    # the bill divides the WORKING SET: with the window divided instead, this model is refused
    toy = {"c": {"min_window": 1, "working_set": 10, "prefill_budget_s": 100}}
    toy_bill = prefill_bill(1000000, 1.0, toy, cfg)
    control(CONTROL_LABELS[13], toy_bill["routable"] == ["c"]
            and toy_bill["evaluated"][0]["working_set"] == 10)
    # T-212: the SECOND agent_loop point is priced by the SAME predicate (control 12's shape, applied to the
    # new class - not a borrowed verdict, D-3199 limb 2). The demanded rate is derived from the class's own
    # working_set and budget; 2x routes, 0.5x does not.
    patient_class = live_classes["agent_loop_patient"]
    patient_needed = float(patient_class["working_set"]) / float(patient_class["prefill_budget_s"])
    patient_fast = prefill_bill(floor, patient_needed * 2, live_classes, cfg)
    patient_slow = prefill_bill(floor, patient_needed / 2, live_classes, cfg)
    control(CONTROL_LABELS[20], "agent_loop_patient" in patient_fast["routable"]
            and "agent_loop_patient" not in patient_slow["routable"])
    # the verdict comes from the NUMBERS: a status string alone may not manufacture one
    control(CONTROL_LABELS[14],
            cache_verdict({"min_speedup": 5, "measured_20261014": {"speedup_measured": 1.01}}) == "disproven"
            and cache_verdict({"min_speedup": 5, "measured_20261014": {"speedup_measured": 44}}) == "proven"
            and cache_verdict({"status": "not_yet_run_on_this_machine"}) == "not_yet_run")
    estimated_refused = False
    try:
        measured_prompt_tokens({"prompt_tokens": 50000, "estimated": True})
    except ProbeError:
        estimated_refused = True
    control(CONTROL_LABELS[15], estimated_refused
            and measured_prompt_tokens({"prompt_tokens": 50000}) == 50000)
    audit = prefix_audit(cfg)
    fixture_rows = prefix_rows_from_source(PREFIX_FIXTURE_SOURCE.replace("{pad}", "x" * 300), "fixture.py", 200)
    control(CONTROL_LABELS[16],
            all(row["chars"] >= audit["prompt_floor_chars"] for row in audit["rows"])
            and [row["name"] for row in fixture_rows["stable"]] == ["SYSTEM_PROMPT"]
            and [row["name"] for row in fixture_rows["volatile"]] == ["SYSTEM_LIVE"]
            and sorted(row["name"] for row in fixture_rows["ignored"]) == ["MAX_SYSTEM_CHARS", "SYSTEM"])

    # ── the reading schema (BUG-1075): a row is filed under its own moment, and a bill states its basis ──
    schema = {"measurements": declared_value(cfg, "measurements")}
    undated = dict(schema, **{"measured_20991230": {"prefill": {
        "m": {"prompt_tokens": 9000, "prefill_tps": 100.0}}}})
    refused_undated = False
    try:
        measured_prefill(undated)
    except ProbeError:
        refused_undated = True
    control(CONTROL_LABELS[17], refused_undated)
    older = {"prefill": {"m": {"prompt_tokens": 9000, "measured_at": "2026-10-14", "prefill_tps": 100.0}}}
    newer = {"prefill": {"m": {"prompt_tokens": 9000, "measured_at": "2026-10-27", "prefill_tps": 200.0}}}
    resolved = measured_prefill(dict(schema, **{"measured_20261014": older, "measured_20261027": newer}))
    control(CONTROL_LABELS[18], resolved["m"]["prefill_tps"] == 200.0
            and resolved["m"]["block"] == "measured_20261027")
    loop_working = live_classes["agent_loop"]["working_set"]
    control(CONTROL_LABELS[19],
            bill_basis(int(loop_working) - 1, loop_working, cfg)
            == str(declared_value(cfg, "measurements", "under_floor_verdict"))
            and bill_basis(loop_working, loop_working, cfg) == "class_context")

    held = passed == total
    print(f"{'ok ' if held else 'FAIL'} agent-context-probe --selftest: {passed}/{total} known-answer control(s) green")
    return exit_code(cfg, "ok") if held else exit_code(cfg, "error")


def main(argv: Sequence[str] | None = None) -> int:
    """CLI: report the layers, audit the pipeline's prefixes, run the A/B, or prove the controls."""
    parser = argparse.ArgumentParser(description="Read-only probe of the agent harness's context contract (T-132)")
    parser.add_argument("--json", action="store_true", help="emit the report as JSON")
    parser.add_argument("--selftest", action="store_true", help="run the known-answer controls")
    parser.add_argument("--prefix-audit", action="store_true", help="audit the pipeline's system prefixes (offline)")
    parser.add_argument("--prefill-ab", action="store_true", help="SEND the two-call prefix-reuse A/B (off the ladder)")
    parser.add_argument("--model", default="", help="the model the A/B runs on (default: the declared loop slot)")
    parser.add_argument("--tokens", type=int, default=0, help="A/B prefix size (default: the declared working set)")
    parser.add_argument("--config", default=None, help="override the declaration path (testing only)")
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    if args.selftest:
        return selftest(cfg)
    if args.prefix_audit:
        audit = prefix_audit(cfg)
        for row in audit["rows"]:
            print(f"   stable  {row['chars']:>6} chars  {row['file']}:{row['name']}")
        for row in audit["volatile"]:
            print(f"   VOLATILE (built per call, not amortisable)  {row['file']}:{row['name']}")
        for row in audit["ignored"]:
            print(f"   not a prompt ({row['state']})  {row['file']}:{row['name']}")
        print(f"{'ok ' if audit['ok'] else 'FAIL'} prefix-audit: {audit['stable']} byte-stable system "
              f"prefix(es), {len(audit['volatile'])} built per call (declared minimum {audit['declared_stable']})")
        return exit_code(cfg, "ok") if audit["ok"] else exit_code(cfg, "fault")
    if args.prefill_ab:
        slots = (declared_value(cfg, "routing").get("measured_routable_20261014") or {}).get("agent_loop") or [""]
        model = args.model or str(slots[0])
        tokens = args.tokens or int(declared_value(cfg, "classes", "agent_loop")["working_set"])
        if not model or not tokens:
            raise ProbeError("FAIL-CLOSED (agent-context): the A/B needs a model and a prefix size, and "
                             "neither is invented here (C12)")
        result = ab_probe(cfg, model, tokens)
        print(json.dumps(result, indent=2, sort_keys=True))
        proven = result["verdict"] == "proven"
        print(f"{'ok ' if proven else 'FAIL'} prefill-ab: {result['speedup']}x against a declared bar of "
              f"{result['bar']}x -> {result['verdict']}")
        return exit_code(cfg, "ok") if proven else exit_code(cfg, "fault")
    try:
        report = build_report(cfg)
    except ProbeError as exc:
        print(f"FAIL agent-context: {exc}", file=sys.stderr)
        return exit_code(cfg, "fault")
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
        return exit_code(cfg, "ok")
    return render(report, cfg)


if __name__ == "__main__":
    sys.exit(main())
