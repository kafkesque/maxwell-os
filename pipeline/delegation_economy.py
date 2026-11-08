#!/usr/bin/env python3
"""pipeline/delegation_economy.py — THE DELEGATION ECONOMY, MEASURED (D-3023).

WHY. Measured 2026-10-15: the harness's own ledger holds 4,151,736,928 CLOUD input tokens
($112.75) against 3,663,410 LOCAL ones — the local fleet carried 0.09% of the load while it sat
idle. Nothing in the repo measured that, so nothing could route around it. This is the instrument
that makes a cloud token an ESCALATION: a counted, ceilinged, provenance-carrying event instead of
an ambient default (C1/C3 sovereignty first, money second).

WHAT IT DOES. Reads the harness's OWN ledger, classifies every row into a tier (local / cloud /
unclassified) by JOINING the engine's model registry, and holds the totals against the
SHRINK-ONLY ceilings declared in config/delegation_economy.yaml. It WRITES NOTHING and sends
nothing.

C12. This file names no path, no table, no model, no threshold and no ceiling of its own: every
one of them is read from config/delegation_economy.yaml, and --selftest proves that by reading its
own bytes. The pointer resolver is pipeline/harness_env.py::resolve, REUSED rather than rewritten
(C21). The engine model registry is joined from the home config/agent_context.yaml already
declares — no list of local models is written down anywhere.

rc: 0 within every ceiling | 1 a ceiling is EXCEEDED (a budget breach — the only fatal reading)
    2 UNMEASURED (no ledger, or an empty one) — loud, NOT fatal (BUG-457)

`--burn` answers the question `--check` structurally cannot: what THIS session is spending per hour and how
long the money lasts. Its rc is the same tri-state and for the same reason — 1 when the measured runway is
below the declared floor (the account empties inside one window), 2 when the capacity cannot be trusted (no
balance reading, or one older than the declared age) or the rate cannot be taken (fewer dated rows than
declared). A stale balance is reported as an UPPER BOUND, never as a fact: a delta cannot see money that left
after the last reading (BUG-1171 / D-3273).

Usage: python3 pipeline/delegation_economy.py            # the reading
       python3 pipeline/delegation_economy.py --check     # the gate
       python3 pipeline/delegation_economy.py --burn      # BUG-1171: the session's own RATE and RUNWAY
       python3 pipeline/delegation_economy.py --json
       python3 pipeline/delegation_economy.py --burn --json
       python3 pipeline/delegation_economy.py --selftest
"""
from __future__ import annotations

import argparse
import calendar
import collections
import datetime
import json
import os
import pathlib
import re
import sqlite3
import sys
import time
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:      # the repo idiom: runnable directly AND importable (C21)
    sys.path.insert(0, str(ROOT))

from pipeline.harness_env import resolve  # ONE resolver (C21) — never a second pointer reader
from pipeline.burn_reading import (BURN_LADDER_KEY, burn_ladder_reading, burn_ladder_windows,
                                 burn_rate_ladder, burn_reading, burn_window, split_window)

CONFIG = ROOT / "config" / "delegation_economy.yaml"

RC_OK = 0
RC_BREACH = 1      # a declared SHRINK-ONLY ceiling is exceeded: the only fatal reading
RC_UNMEASURED = 2  # nothing to measure: loud, NOT fatal (BUG-457)

TIERS = ("local", "cloud", "unclassified")


def load_config(path: pathlib.Path = CONFIG) -> dict[str, Any]:
    """Read the ONE home of the economy's declarations; never invent a default (C12/C16)."""
    if not path.exists():
        raise SystemExit(f"FATAL: {path} is absent — it is the one home of the economy's ceilings (C12)")
    cfg = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    for key in ("homes", "ledger_fields", "ceiling", "cloud_model_families", "ratio",
                "metering_classes", "token_ceiling_counts"):
        if key not in cfg:
            raise SystemExit(f"FATAL: {path.name} declares no '{key}' — refusing to invent it (C12)")
    return cfg


def pointer(ref: str) -> str:
    """Resolve an '@file#dotted.path' pointer through the ONE resolver; refuse a bare literal.

    A pointer may point AT another pointer (a class home names `homes.ledger` rather than restating the
    ledger path, so the address lives in exactly one place — C12). The chain is followed to its END,
    bounded: a chain that does not terminate is refused, because a home that cannot be reached is not
    a home (C16).
    """
    text = str(ref)
    if not text.startswith("@"):
        raise SystemExit(f"FATAL: '{ref}' is not a pointer — a path written into this file would be "
                         f"the second home C12 forbids")
    for _ in range(5):
        text = resolve(text)
        if not str(text).startswith("@"):
            return str(text)
    raise SystemExit(f"FATAL: the pointer chain from '{ref}' does not terminate — refusing to guess "
                     f"which home it meant (C16)")


def local_model_set(cfg: dict[str, Any]) -> set[str]:
    """The engine's OWN model registry, joined from the home the context contract declares.

    The join is the measurement: a model the engine knows cannot be a cloud model, whatever its
    name looks like. An unreadable registry is FATAL — a tier nobody can decide is not a tier.
    """
    home = pointer(cfg["homes"]["local_model_set"])
    path = pathlib.Path(os.path.expanduser(home.split("#", 1)[0]))
    if not path.exists():
        raise SystemExit(f"FATAL: the engine's model registry is absent at {path} — the local tier "
                         f"cannot be decided, and an undecidable tier is not a tier (C16)")
    doc = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
    models = doc.get("models") if isinstance(doc, dict) else None
    if not isinstance(models, dict) or not models:
        raise SystemExit(f"FATAL: {path} carries no 'models' mapping — the join that defines LOCAL "
                         f"has nothing to join against (C16)")
    return set(models)


def resolve_home(ref: str) -> tuple[pathlib.Path, str]:
    """A declared HOME as (REALPATH, table). 'Ownership' means realpath — this is the D-3034 resolver.

    A pointer is followed to its end (so a class home can name `homes.ledger` instead of restating the
    address — C12), and a repo-relative path is resolved from ROOT. The returned path is passed through
    `realpath`, so two spellings of one file can never be mistaken for two ledgers, and two different
    files can never be mistaken for one.
    """
    text = pointer(ref) if str(ref).startswith("@") else str(ref)
    file_part, _, table = text.partition("#")
    if not table:
        raise SystemExit(f"FATAL: the home '{ref}' names no table after '#' — a table invented here "
                         f"would be a second home (C12)")
    path = pathlib.Path(os.path.expanduser(file_part))
    if not path.is_absolute():
        path = ROOT / path
    return pathlib.Path(os.path.realpath(path)), table


def ledger_home(cfg: dict[str, Any]) -> tuple[pathlib.Path, str]:
    """The ledger FILE and its TABLE, both read from the declared pointer (no literal here)."""
    return resolve_home(cfg["homes"]["ledger"])


def metering_classes(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The declared classes. A class without a home, a reading, or a reason is not a class (C16).

    Validated here rather than trusted: `reading` must be one of the two the instrument can compute, and
    a `windowed` class must declare the window, because "the last N days" with no N is not a reading.
    """
    classes = cfg.get("metering_classes")
    if not isinstance(classes, dict) or not classes:
        raise SystemExit("FATAL: config declares no 'metering_classes' — one class is not a split (D-3101)")
    for name, spec in classes.items():
        if not isinstance(spec, dict):
            raise SystemExit(f"FATAL: metering class '{name}' is not a mapping (C16)")
        for key in ("home", "reading", "why"):
            if not spec.get(key):
                raise SystemExit(f"FATAL: metering class '{name}' declares no '{key}' — a class with no "
                                 f"reason cannot be reviewed and is refused (C12)")
        if spec["reading"] not in ("lifetime", "windowed"):
            raise SystemExit(f"FATAL: metering class '{name}' declares reading "
                             f"'{spec['reading']}' — only lifetime|windowed are computable (C16)")
        if spec["reading"] == "windowed" and not int(spec.get("window_days") or 0):
            raise SystemExit(f"FATAL: metering class '{name}' is windowed but declares no "
                             f"'window_days' — a window with no length is not a reading (C16)")
        if str(spec.get("window_unit", "rolling")) not in ("rolling", "calendar_month"):
            raise SystemExit(f"FATAL: metering class '{name}' declares window_unit "
                             f"'{spec.get('window_unit')}' — only rolling|calendar_month are computable (C16)")
    return classes


def read_rows(db: pathlib.Path, table: str, fields: dict[str, str]) -> list[dict[str, Any]] | None:
    """Read the declared columns, READ-ONLY. Returns None when there is no ledger to read.

    A missing COLUMN is fatal (C16); a missing FILE is not an error but an absence, and an absence
    is reported as UNMEASURED rather than as a zero (D-2957).
    """
    if not db.exists():
        return None
    cols = ", ".join(f"{col} AS {name}" for name, col in fields.items())
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        cur = con.execute(f"SELECT {cols} FROM {table}")
        names = [d[0] for d in cur.description]
        return [dict(zip(names, row)) for row in cur.fetchall()]
    except sqlite3.Error as exc:
        raise SystemExit(f"FATAL: the ledger at {db} does not carry the declared columns ({exc}) — "
                         f"a column that is missing is not a zero (C16)")
    finally:
        con.close()


def tier_of(model: str, local: set[str], families: list[str]) -> str:
    """LOCAL if the engine's registry knows it; CLOUD if it names a declared family; else UNCLASSIFIED."""
    if model in local:
        return "local"
    low = (model or "").lower()
    if any(fam in low for fam in families):
        return "cloud"
    return "unclassified"


def declared_min_calls(cfg: dict[str, Any]) -> int:
    """The declared floor below which a share is INCONCLUSIVE and is never printed as a number."""
    value = cfg["ratio"]["min_calls"]
    return int(resolve(value)) if isinstance(value, str) and value.startswith("@") else int(value)


def summarise(rows: list[dict[str, Any]], local: set[str], families: list[str],
              min_calls: int) -> dict[str, Any]:
    """Totals per tier. A row with no cost is counted as UNKNOWN, never as a measured zero."""
    tiers: dict[str, dict[str, Any]] = {
        t: {"calls": 0, "input": 0, "output": 0, "cache_read": 0, "cost": 0.0,
            "cost_rows": 0, "cost_unknown": 0} for t in TIERS}
    sources: collections.Counter = collections.Counter()
    for row in rows:
        bucket = tiers[tier_of(str(row.get("model") or ""), local, families)]
        bucket["calls"] += 1
        for key in ("input", "output", "cache_read"):
            bucket[key] += int(row.get(key) or 0)
        cost = row.get("cost")
        if cost is None:
            bucket["cost_unknown"] += 1
            sources["(no cost recorded)"] += 1
        else:
            bucket["cost"] += float(cost)
            bucket["cost_rows"] += 1
            sources[str(row.get("cost_source") or "(no cost_source)")] += 1
    decided = tiers["local"]["calls"] + tiers["cloud"]["calls"]
    share = (tiers["local"]["input"] / (tiers["local"]["input"] + tiers["cloud"]["input"])
             if tiers["local"]["input"] + tiers["cloud"]["input"] else None)
    return {"tiers": tiers, "rows": len(rows), "decided_calls": decided,
            "local_share": share, "min_calls": min_calls, "sources": dict(sources)}


def breaches(summary: dict[str, Any], ceiling: dict[str, Any],
             token_basis: str = "gross") -> list[str]:
    """Every ceiling that is EXCEEDED, named with both numbers — never a bare boolean.

    `token_basis` decides what the TOKEN leg counts: `gross` (every reported input token — the gated
    number) or `billable_fresh` (gross minus cache reads — the tokens that are new work). The basis is
    declared in config, never inferred here, and the label says which one produced the number.
    """
    cloud = summary["tiers"]["cloud"]
    if token_basis == "billable_fresh":
        tokens = cloud["input"] - cloud["cache_read"]
        token_label = "cloud billable-fresh input tokens"
    else:
        tokens = cloud["input"]
        token_label = "cloud input tokens"
    out: list[str] = []
    for key, measured, label in (
            ("cloud_cost_usd", cloud["cost"], "cloud cost USD"),
            ("cloud_input_tokens", tokens, token_label),
            ("cloud_calls", cloud["calls"], "cloud calls")):
        limit = float(ceiling[key])
        if measured > limit:
            out.append(f"{label}: {measured:,.2f} > ceiling {limit:,.2f}")
    return out


def report_text(summary: dict[str, Any], cfg: dict[str, Any]) -> str:
    """The reading, as a table plus the provenance of every number in it."""
    lines = [f"{'tier':<13}{'calls':>8}{'input_tok':>16}{'output_tok':>14}{'cache_read':>16}{'cost_usd':>12}"]
    for tier in TIERS:
        b = summary["tiers"][tier]
        lines.append(f"{tier:<13}{b['calls']:>8,}{b['input']:>16,}{b['output']:>14,}"
                     f"{b['cache_read']:>16,}{b['cost']:>12,.2f}")
    lines.append(f"rows read: {summary['rows']:,} | tier-decided calls: {summary['decided_calls']:,} "
                 f"(floor for a share: {summary['min_calls']})")
    lines.append("cost provenance: " + ", ".join(f"{k}={v:,}" for k, v in sorted(summary["sources"].items())))
    share = summary["local_share"]
    lines.append("local share of decided input tokens: " +
                 (f"{share * 100:.2f}% (advisory — not a gate until a route registry exists)"
                  if share is not None and summary["decided_calls"] >= summary["min_calls"]
                  else "INCONCLUSIVE below the declared call floor"))
    ceiling = cfg["ceiling"]
    measured = ceiling.get("measured_20261015") or {}
    for key, label in (("cloud_cost_usd", "cloud cost USD"),
                       ("cloud_input_tokens", "cloud input tokens"),
                       ("cloud_calls", "cloud calls")):
        value = float(ceiling[key])
        was = measured.get(key)
        lines.append(f"ceiling {label}: {value:,.2f} (shrink-only; measured 2026-10-15 at "
                     f"{float(was):,.2f})" if was is not None else f"ceiling {label}: {value:,.2f}")
    lines.append("an escalation carries a reason: " + ", ".join(cfg["escalation"]["reasons"])
                 if "escalation" in cfg else "an escalation carries a reason (none declared)")
    return "\n".join(lines)


#: The keys `burn` must declare. A rate with no window, or a floor with no number, is not a reading.
#: BUG-1347 adds `ladder_min_rows` — the SAMPLING floor a ladder window must clear — so the "no declared number is
#: copied into this module" needle control covers it exactly as it covers every other scalar. The ladder's WINDOW
#: LIST is required separately (BURN_LADDER_KEY) because a list is a SHAPE: the needle builder formats numbers, so a
#: list in this tuple would be a control that crashes instead of one that fires.
BURN_KEYS = ("window_hours", "min_rows_in_window", "min_runway_windows", "max_balance_age_hours",
             "notify_balance_below_usd", "ladder_min_rows")

#: The rate ladder's own required key (BUG-1347), named once and read by DIRECT INDEX in `burn_ladder_windows`.


def burn_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """The declared `burn` block, VALIDATED — an absent or partial block is FATAL, never defaulted (C12/C16).

    WHY A SEPARATE READER AND NOT A `load_config` REQUIREMENT. `load_config`'s key contract is the one
    `--check` and `--json` were written against, and widening it would make a missing BURN declaration break
    the CEILING gate — a new question taking an old reader down with it. The block is therefore required by
    the mode that reads it, and by nothing else. That is also C12: the numbers live in config, so this
    function may name only the SHAPE it needs, never a value.
    """
    block = cfg.get("burn")
    if not isinstance(block, dict) or not block:
        raise SystemExit("FATAL: config/delegation_economy.yaml declares no 'burn' block — a burn reading with "
                         "no declared window or floor is a number nobody can review (C12/BUG-1171)")
    missing = [key for key in BURN_KEYS if key not in block]
    if missing:
        raise SystemExit(f"FATAL: burn.{missing[0]} is not declared — a rate with no window, or a floor with no "
                         f"number, is not a reading (C12/C16)")
    if "at" not in (cfg.get("ledger_fields") or {}):
        raise SystemExit("FATAL: burn needs ledger_fields.at — a rate that cannot date a row is a level, not a "
                         "slope (D-2957)")
    #: A declared POINTER is followed to its one home (C12/D-2646), the same shape `ratio.min_calls` uses: the
    #: staleness ceiling belongs to the instrument that TAKES the readings. A pointer that does not resolve is
    #: FATAL, never a literal string a comparison would silently coerce (C16).
    resolved = dict(block)
    for key in BURN_KEYS:
        if isinstance(resolved[key], str) and resolved[key].startswith("@"):
            resolved[key] = resolve(resolved[key])
    try:
        for key in ("window_hours", "min_rows_in_window", "min_runway_windows", "max_balance_age_hours",
                    "notify_balance_below_usd", "ladder_min_rows"):
            resolved[key] = float(resolved[key])
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"FATAL: burn.{key} does not resolve to a number ({exc}) — a floor nobody can compare "
                         f"is not a floor (C16)") from exc
    #: BUG-1347: the ladder is required by the mode that reads it, and validated as a SHAPE rather than coerced as a
    #: scalar. Refusing here rather than at the projection keeps the failure at the declaration instead of at the
    #: reading, where it would look like a measurement that could not be taken.
    if BURN_LADDER_KEY not in block:
        raise SystemExit(f"FATAL: burn.{BURN_LADDER_KEY} is not declared — the runway's rate must be taken over a "
                         f"DECLARED ladder of windows, and a ladder this reader has to invent is a rate nobody can "
                         f"review (BUG-1347/C12)")
    resolved[BURN_LADDER_KEY] = burn_ladder_windows(resolved)
    return resolved


def by_model_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """The declared default/quality model names, resolved (BUG-1338; authority C12).

    WHY AN ABSENT BLOCK IS A NAMED GAP AND A MALFORMED ONE IS FATAL. `--burn` already answers a question
    that has nothing to do with this one, and `burn_config`'s own docstring records why a new question may
    not take an old reader down with it. So an undeclared block yields `declared: False` with a reason the
    report PRINTS — absence must be visible, never silent (BUG-1241) — while a block that EXISTS and
    resolves to nothing is a defect: a name resolving to nothing would measure against nothing (C16).
    """
    block = (cfg.get("burn") or {}).get("by_model")
    if not isinstance(block, dict) or not block:
        return {"declared": False,
                "why": "burn.by_model is not declared — the BY MODEL table prints shares but cannot name a "
                       "model NON-DEFAULT, so `pricing.cost_levers.model_choice` stays UNVERIFIED (BUG-1338)"}
    missing = [key for key in ("default", "quality") if key not in block]
    if missing:
        raise SystemExit(f"FATAL: burn.by_model.{missing[0]} is not declared — a table with no declared "
                         f"default has nothing to compare against (C12/C16)")
    default = pointer(block["default"]).strip()
    if not default or default.startswith("@"):
        raise SystemExit("FATAL: burn.by_model.default does not resolve to a model name — the flag it feeds "
                         "would compare against nothing (C16)")
    raw = resolve(block["quality"])
    quality = ([part.strip() for part in str(raw).split(",") if part.strip()] if isinstance(raw, str)
               else [str(item).strip() for item in (raw or []) if str(item).strip()])
    return {"declared": True, "default": default, "quality": quality}


def arrangement_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """The arrangement's declared END, as an instant — the one fact no ledger column can supply.

    A timestamp with NO UTC OFFSET is refused rather than assumed: an end in an unknown timezone is not an
    end, and the whole reason this block exists is that a date in prose could not be compared to a runway
    (D-3273). The ceiling is NOT restated here — it is `ceiling.cloud_cost_usd`, its one home (C12).
    """
    block = cfg.get("arrangement")
    if not isinstance(block, dict) or not block:
        return {"declared": False,
                "why": "arrangement.ends_at is not declared — the arrangement has no declared end, so a "
                       "runway cannot be held against one"}
    ends = block.get("ends_at")
    if not ends:
        raise SystemExit("FATAL: arrangement.ends_at is absent — an arrangement with no end is not "
                         "temporary, and its date belongs in config, not in prose (C12/C16)")
    try:
        stamp = datetime.datetime.fromisoformat(str(ends))
    except ValueError as exc:
        raise SystemExit(f"FATAL: arrangement.ends_at '{ends}' is not an ISO-8601 timestamp ({exc}) (C16)") from exc
    if stamp.tzinfo is None:
        raise SystemExit(f"FATAL: arrangement.ends_at '{ends}' carries no UTC offset — an end in an unknown "
                         f"timezone is not an end (C16)")
    return {"declared": True, "ends_at": stamp.timestamp(), "ends_iso": str(ends)}


def model_reading(inner: dict[str, Any], declared: dict[str, Any], ceiling_usd: float | None,
                  days_in_month: float, rate: float | None = None) -> dict[str, Any]:
    """The per-model split of the window, and the ONE flag that is arithmetic rather than taste (BUG-1338).

    A SHARE IS A FACT AND IS ALWAYS PRINTED. The FLAG is narrower: a model the declaration does not name as
    the default, whose own share of the window's rate would exhaust the declared monthly ceiling. No
    threshold is invented — the projection is the window's own rate over the calendar's own length, and the
    yardstick is the ceiling the owner already set. A window whose rate is unmeasured projects nothing.
    """
    total_cost = float(inner.get("cost_usd") or 0.0)
    total_calls = int(inner.get("calls") or 0)
    projected = (float(rate) * 24.0 * float(days_in_month)) if rate else None
    rows: list[dict[str, Any]] = []
    flagged: list[dict[str, Any]] = []
    for model, bucket in inner.get("by_model") or []:
        row = {"model": model, "calls": bucket["calls"],
               "call_share": (bucket["calls"] / total_calls) if total_calls else None,
               "input": bucket["input"], "cache_read": bucket["cache_read"], "output": bucket["output"],
               "cost_usd": bucket["cost_usd"],
               "cost_share": (bucket["cost_usd"] / total_cost) if total_cost else None,
               "cache_hit": (bucket["cache_read"] / bucket["input"]) if bucket["input"] else None}
        rows.append(row)
        if (declared.get("declared") and model != declared["default"] and projected and ceiling_usd
                and row["cost_share"] is not None):
            own = row["cost_share"] * projected
            if own > float(ceiling_usd):
                flagged.append({"model": model, "projected_month_usd": own,
                                "ceiling_usd": float(ceiling_usd),
                                "cost_share": row["cost_share"], "call_share": row["call_share"]})
    return {"rows": rows, "flagged": flagged, "projected_month_usd": projected,
            "default": declared.get("default"), "quality": declared.get("quality") or [],
            "why_no_flag": "" if declared.get("declared") else str(declared.get("why") or "")}


def horizon_reading(reading: dict[str, Any], arrangement: dict[str, Any],
                    now: float | None = None) -> dict[str, Any]:
    """The runway held against the declared END — two quantities in DIFFERENT dimensions, joined honestly.

    A RUNWAY IS IN ACTIVE HOURS AND A DEADLINE IS IN WALL HOURS. Comparing 40 h of runway to 29 days would
    be the D-3273 error in its purest form (a number claiming more than its instrument measured), so the join
    goes through the density the window already measured: active hours per elapsed hour. The depletion time
    is then a PROJECTION OF ONE WINDOW, and it says so. Nothing here is gated: a horizon the tree cannot
    repair must not turn a ladder line red (D-3101's anti-pattern), only be impossible to miss.
    """
    clock = time.time() if now is None else now
    out: dict[str, Any] = {"verdict": "UNDECLARED", "why": "", "ends_at": None, "wall_hours_left": None,
                           "density": None, "depletion_at": None, "shortfall_days": None,
                           "runway_hours": reading.get("runway_hours")}
    if not arrangement.get("declared"):
        out["why"] = str(arrangement.get("why") or "")
        return out
    wall_left = (float(arrangement["ends_at"]) - clock) / 3600.0
    out["ends_at"], out["wall_hours_left"] = arrangement["ends_at"], wall_left
    active, elapsed = reading.get("active_hours"), reading.get("elapsed_hours")
    density = (float(active) / float(elapsed)) if active and elapsed and float(elapsed) > 0 else None
    out["density"] = density
    runway = reading.get("runway_hours")
    if wall_left <= 0:
        out["verdict"] = "PASSED"
        out["why"] = ("the declared end is already in the past — the declaration is STALE, and a stale "
                      "horizon is worse than none because it would compare a current runway to a dead date")
        return out
    if runway is None:
        out["verdict"] = "UNMEASURED"
        out["why"] = "no runway in this window, so there is nothing to hold against the end"
        return out
    if not density:
        out["verdict"] = "UNPROJECTABLE"
        out["why"] = ("the window's active span is zero or absent, so active hours cannot be converted to "
                      "wall hours — a projection over no elapsed time would be an invention (D-3273)")
        return out
    wall = float(runway) / density
    out["depletion_at"] = clock + wall * 3600.0
    if wall < wall_left:
        out["verdict"] = "ENDS EARLY"
        out["shortfall_days"] = (wall_left - wall) / 24.0
        out["why"] = (f"at the density this window measured ({density:.2f} active h per wall h) the runway "
                      f"buys {wall:,.1f} more wall-clock hours — {out['shortfall_days']:,.1f} days short of "
                      f"the declared end")
    else:
        out["verdict"] = "COVERS"
        out["why"] = (f"at the density this window measured ({density:.2f} active h per wall h) the runway "
                      f"buys {wall:,.1f} wall-clock hours against {wall_left:,.1f} h to the declared end")
    return out


def capacity_reading(now: float | None = None) -> dict[str, Any]:
    """CAPACITY: what can actually be spent, from the ONE balance instrument — never `ceiling - spent`.

    WHY IT IMPORTS `scripts/cloud_balance.py` RATHER THAN RECOMPUTING. `spendable()` exists because
    MEASURED 2026-11-01 a preflight printed 49.93 USD of "remaining" against an account holding 0.37 — two
    quantities collapsed into one word, the wrong one printed, the error 135x. A second derivation here
    would be a second chance to make the same mistake (C21/C12): the balance ledger, its window and the
    spendable rule are READ from their one reader.

    `now` is injectable so a control's answer is known rather than clock-dependent.
    """
    from scripts.cloud_balance import (instrument, month_start, read_ledger, resolve_ref,  # noqa: PLC0415
                                       spend_in_window, spendable)

    block = instrument()
    ledger = ROOT / str(block["ledger"])
    ceiling = float(resolve_ref(str(block["ceiling_home"])))
    now_dt = (datetime.datetime.fromtimestamp(now, datetime.UTC) if now is not None
              else datetime.datetime.now(datetime.UTC))
    measured = spend_in_window(read_ledger(ledger), month_start(now_dt))
    cap = spendable(measured, ceiling)
    age: float | None = None
    last = (measured.get("last") or {}).get("taken_utc")
    if last:
        try:
            stamp = datetime.datetime.fromisoformat(str(last).replace("Z", "+00:00"))
            age = (now_dt - stamp).total_seconds() / 3600.0
        except ValueError:
            age = None
    return {"spendable": cap["spendable"], "binding": cap["binding"], "balance": cap["balance"],
            "remaining_ceiling": cap["remaining_ceiling"], "readings_in_month": measured["rows"],
            "spent_usd": measured["spent_usd"], "age_hours": age, "ceiling": ceiling,
            "ledger": str(block["ledger"])}


def burn_state(reading: dict[str, Any], capacity: dict[str, Any], block: dict[str, Any]
               ) -> tuple[int, str, list[str]]:
    """(rc, STATE, reasons) — tri-state, in the order the facts bind. Fail-closed: unproven is never a pass.

    1. CAPACITY FIRST. If the balance cannot be trusted (no reading, or older than the declared age) then no
       runway exists to compare, and a verdict about money that has not been measured would be exactly the
       D-3273 failure this instrument was built after.
    2. Then the RATE. A rate that cannot be taken is UNMEASURED, never a zero.
    3. A measured ZERO is a PASS and is named as one: no cloud cost in the window is not an absence.
    """
    reasons: list[str] = []
    age = capacity.get("age_hours")
    if capacity.get("balance") is None:
        return RC_UNMEASURED, "UNVERIFIED", [
            "no BALANCE reading in this calendar month — capacity is unverified, so no runway can be claimed "
            "(take one with scripts/cloud_balance.py --record)"]
    if age is None:
        return RC_UNMEASURED, "UNVERIFIED", [
            "the last balance reading carries no usable timestamp — a capacity of UNKNOWN AGE is not a reading"]
    if age > float(block["max_balance_age_hours"]):
        return RC_UNMEASURED, "UNVERIFIED", [
            f"the last balance reading is {age:.1f} h old > the declared {block['max_balance_age_hours']:g} h — "
            f"capacity is UNVERIFIED (refresh: scripts/cloud_balance.py --record)"]
    if reading["rate_usd_per_hour"] is None:
        return RC_UNMEASURED, "UNMEASURED", [reading["why_no_rate"]]
    if reading["rate_usd_per_hour"] == 0.0:
        return RC_OK, "NO-COST", ["zero cloud cost in the window — a measured zero, not an absent reading"]
    floor = float(block["window_hours"]) * float(block["min_runway_windows"])
    runway = reading["runway_hours"]
    if runway is None:
        return RC_UNMEASURED, "UNMEASURED", ["the runway could not be derived from a measured rate"]
    if runway < floor:
        reasons.append(f"runway {runway:,.1f} h < the declared floor of {floor:,.1f} h "
                       f"({block['min_runway_windows']:g} x {block['window_hours']:g}h window): at the measured "
                       f"{reading['rate_usd_per_hour']:,.4f} USD/h the account empties inside one window, and "
                       f"the CEILING is no longer the binding constraint")
        return RC_BREACH, "BREACH", reasons
    return RC_OK, "OK", reasons


def notify_reading(capacity: dict[str, Any], block: dict[str, Any]) -> dict[str, Any]:
    """Whether the OWNER'S BALANCE TRIGGER has fired — pure, so a control is exact (D-3378).

    WHY A BALANCE AND NOT A RUNWAY. D-3377 clause 3 declared the top-up trigger as a runway and the owner replaced the
    unit on 2026-11-07. A runway is spendable / rate, so it inherits the rate's ESTIMATE; a balance is the one MEASURED
    quantity in this reading. A trigger that fires on a derivation can fire on a stale slope.

    AN ABSENT READING IS NOT A QUIET 'NO'. With no balance in the window the trigger cannot be EVALUATED, which is a
    different answer from 'not fired' and is reported as such — the D-2957 lesson (absent is not zero) applied to a
    threshold rather than to a rate.

    STALENESS IS REPORTED, NOT ABSORBED. Past `max_balance_age_hours` the balance is an UPPER BOUND, so a reading
    above the trigger proves nothing; the caller names the command that refreshes it.
    """
    threshold = float(block["notify_balance_below_usd"])
    balance = capacity.get("balance")
    age = capacity.get("age_hours")
    max_age = float(block["max_balance_age_hours"])
    out: dict[str, Any] = {"threshold_usd": threshold, "balance_usd": balance, "age_hours": age,
                           "fires": False, "stale": False, "why": ""}
    if balance is None:
        out["why"] = ("no balance reading in this calendar month — the trigger CANNOT BE EVALUATED, which is not the "
                      "same as not fired (take one: python3 scripts/cloud_balance.py --record)")
        return out
    out["fires"] = float(balance) <= threshold
    out["stale"] = age is not None and float(age) > max_age
    if out["stale"]:
        out["why"] = (f"the balance is {float(age):.1f} h old > the declared {max_age:g} h, so it is an UPPER BOUND: "
                      f"a reading above the trigger does NOT prove the trigger has not fired "
                      f"(refresh: python3 scripts/cloud_balance.py --record)")
    return out


def _report_notify(notify: dict[str, Any]) -> None:
    """Print the owner's balance trigger — SILENT when a fresh reading sits above it (D-3378).

    REPORTED, never gated: the rc of this mode is unchanged by a notification. A trigger is an alarm, and an alarm
    that reddens the ladder is an alarm the next sitting disables (D-3101's anti-pattern).
    """
    if not (notify.get("fires") or notify.get("stale") or notify.get("balance_usd") is None):
        return
    balance = notify.get("balance_usd")
    head = "TRIGGER" if notify.get("fires") else ("STALE" if notify.get("stale") else "UNMEASURED")
    shown = "UNMEASURED" if balance is None else f"{float(balance):,.2f} USD"
    print(f"  NOTIFY          {head:>13}  balance {shown} vs the owner's trigger "
          f"{notify['threshold_usd']:,.2f} USD — TELL THE OWNER before spending more")
    if notify.get("why"):
        print(f"    {notify['why']}")


def report_burn(inner: dict[str, Any], reading: dict[str, Any], capacity: dict[str, Any],
                block: dict[str, Any], state: str, reasons: list[str], rc: int,
                by_model: dict[str, Any] | None = None, horizon: dict[str, Any] | None = None) -> None:
    """The reading, with every quantity labelled by what measured it (D-3273)."""
    print(f"session burn — RATE from the harness ledger, CAPACITY from the provider balance "
          f"(window {block['window_hours']:g}h)")
    print(f"  rows in window     {inner['calls']:>10,}  ({inner['cost_rows']:,} carry a cost, "
          f"{inner['cost_unknown']:,} UNKNOWN, {inner['undated']:,} undated and excluded from the window)")
    print(f"  cost in window  {inner['cost_usd']:>13,.4f} USD  (the ledger's own per-call cost — an ESTIMATE; "
          f"the authoritative spend is the balance delta below)")
    for name, bucket in (inner.get("by_session") or [])[:3]:
        print(f"    {name:<22}{bucket['cost_usd']:>9,.4f} USD  {bucket['calls']:>6,} calls")
    active, elapsed = reading["active_hours"], reading["elapsed_hours"]
    print(f"  span            {('%.2f h active' % active) if active is not None else 'unknown':>13}"
          f"  ({('%.2f h elapsed' % elapsed) if elapsed is not None else 'unknown'} since the first row)")
    rate = reading["rate_usd_per_hour"]
    window = reading.get("rate_window_hours")
    source = (f"from the highest measured window ({float(window):g}h)" if window is not None
              else "no declared window qualified")
    print(f"  rate            {('%.4f USD/h' % rate) if rate is not None else 'UNMEASURED':>13}"
          f"  ^ {source}; taken over THAT window's ACTIVE span — a projection down the elapsed rate would be "
          f"optimistic by the idle time")
    _report_ladder(reading, block)
    print(f"  spent (month)   {capacity['spent_usd']:>13,.4f} USD  (balance deltas, {capacity['ledger']})")
    print(f"  balance         {capacity['balance']:>13,.4f} USD" if capacity["balance"] is not None
          else f"  balance         {'NO READING':>13}")
    print(f"  spendable       {capacity['spendable']:>13,.4f} USD  smaller of ceiling headroom and balance — "
          f"BOUND BY: {capacity['binding']}")
    print(f"  balance age     {capacity['age_hours']:>13,.1f} h" if capacity["age_hours"] is not None
          else f"  balance age     {'UNKNOWN':>13}")
    if capacity["age_hours"] is not None and capacity["age_hours"] > float(block["max_balance_age_hours"]):
        # D-3273, the direction of the error: a balance DELTA cannot see money that left after the last
        # reading, so a stale `spendable` is an UPPER bound — and the ledger's own estimate for the window
        # is the size of what it may be missing. Named, never subtracted: an estimate over an estimate is a
        # fourth quantity, and this instrument prints three.
        print(f"                  {'^ UPPER BOUND':>13}  spend after the last reading is INVISIBLE to a delta; "
              f"the ledger estimates {inner['cost_usd']:,.4f} USD in the last {block['window_hours']:g}h, which "
              f"may all have left since")
    runway = reading["runway_hours"]
    print(f"  runway          {('%.1f h' % runway) if runway is not None else 'UNMEASURED':>13}"
          f"  = spendable / the HIGHEST measured rate (BUG-1347: a day-average lags a rising rate, so the "
          f"conservative direction is the only one a money instrument may take); it inherits the rate's estimate "
          f"and the balance's age")
    print(f"  VERDICT         {state:>13}  rc {rc}")
    for line in reasons:
        print(f"    {line}")
    _report_notify(notify_reading(capacity, block))
    _report_by_model(by_model)
    _report_horizon(horizon)


def _report_ladder(reading: dict[str, Any], block: dict[str, Any]) -> None:
    """The LADDER as printed evidence: every declared window, its three quantities, and which one is the projection.

    WHY THE WHOLE TABLE AND NOT ONE NUMBER (BUG-1347). The defect was not that a day was chosen; it was that the
    choice was INVISIBLE. Printing every window beside the one the runway used makes the reading reviewable after
    the fact — an operator can see a thin window win, or a burst inside a short span — and it is the only form in
    which "the highest measured rate" is a claim somebody can check instead of a number to be trusted.
    """
    ladder = reading.get("ladder") or []
    if not ladder:
        return
    chosen = reading.get("rate_window_hours")
    floor = float(block["ladder_min_rows"])
    print(f"  RATE LADDER     {len(ladder)} declared window(s), floor {floor:g} row(s); the runway projects from "
          f"the HIGHEST measured rate (BUG-1347)")
    print(f"    {'window':>7}{'rows':>8}{'cost USD':>11}{'active h':>10}{'USD/h':>10}   note")
    for row in ladder:
        rate = f"{float(row['rate_usd_per_hour']):.4f}" if row["rate_usd_per_hour"] is not None else "—"
        span = f"{float(row['active_hours']):.2f}" if row["active_hours"] is not None else "—"
        note = row["why_no_rate"] or ("<- the projection" if chosen is not None
                                      and float(chosen) == float(row["window_hours"]) else "")
        print(f"    {float(row['window_hours']):>6g}h{row['calls']:>8,}{row['cost_usd']:>11,.4f}{span:>10}"
              f"{rate:>10}   {note}")
    day = reading.get("day_rate_usd_per_hour")
    day_runway = reading.get("day_runway_hours")
    if day is not None:
        print(f"    DAY reading: {float(block['window_hours']):g}h at {float(day):,.4f} USD/h"
              + (f" = {float(day_runway):,.1f} h of runway" if day_runway is not None else "")
              + "  (the span this block was written for — printed, NOT projected)")

def _pct(value: float | None) -> str:
    """A share as a percentage, or a dash — a missing share is never printed as 0 % (D-2957)."""
    return "—" if value is None else f"{float(value) * 100.0:,.1f}%"


def _report_by_model(by_model: dict[str, Any] | None) -> None:
    """The BY MODEL table: shares first, then the ONE arithmetic flag (BUG-1338)."""
    if by_model is None:
        return
    named = by_model.get("default")
    print(f"  BY MODEL        declared default: {named if named else 'NONE DECLARED'}")
    print(f"    {'model':<26}{'calls':>7}{'calls%':>8}{'cost USD':>11}{'cost%':>8}{'in tok':>12}{'hit%':>8}")
    for row in by_model.get("rows") or []:
        print(f"    {row['model']:<26}{row['calls']:>7,}{_pct(row['call_share']):>8}"
              f"{row['cost_usd']:>11,.4f}{_pct(row['cost_share']):>8}{row['input']:>12,}"
              f"{_pct(row['cache_hit']):>8}")
    for flag in by_model.get("flagged") or []:
        print(f"    ^ NON-DEFAULT MODEL OVER THE CEILING: {flag['model']} alone projects "
              f"{flag['projected_month_usd']:,.2f} USD for a calendar month against the declared "
              f"{flag['ceiling_usd']:,.2f} — on {_pct(flag['cost_share'])} of the cost for "
              f"{_pct(flag['call_share'])} of the calls, so 'it is never the default' has stopped "
              f"describing the bill (BUG-1338)")
    if by_model.get("why_no_flag"):
        print(f"    UNVERIFIED  {by_model['why_no_flag']}")


def _report_horizon(horizon: dict[str, Any] | None) -> None:
    """The HORIZON block: the declared end, and the runway converted into the deadline's own dimension."""
    if horizon is None:
        return
    ends = horizon.get("ends_at")
    when = (datetime.datetime.fromtimestamp(float(ends)).astimezone().strftime("%Y-%m-%d %H:%M %Z")
            if ends else "NONE DECLARED")
    print(f"  HORIZON         {when:>20}  the DECLARED end of the arrangement — a word, not a measurement")
    left = horizon.get("wall_hours_left")
    if left is not None:
        print(f"    time left       {left / 24.0:>13,.1f} d  ({left:,.1f} h of wall clock)")
    if horizon.get("density") is not None:
        print(f"    density         {horizon['density']:>13,.2f}  active h per wall h (this window's own "
              f"span — the ONLY bridge between the two dimensions)")
    runway = horizon.get("runway_hours")
    if runway is not None and left and left > 0:
        per_day = float(runway) / (left / 24.0)
        print(f"    runway buys     {runway:>13,.1f} active h  =  {per_day:,.2f} active h for each of the "
              f"{left / 24.0:,.1f} days left")
    dry = horizon.get("depletion_at")
    if dry is not None:
        stamp = datetime.datetime.fromtimestamp(float(dry)).astimezone().strftime("%Y-%m-%d %H:%M %Z")
        print(f"    projected dry   {stamp:>20}  (runway / density — a PROJECTION OF ONE WINDOW, not a "
              f"forecast)")
    print(f"    HORIZON VERDICT {horizon.get('verdict', ''):>13}  {horizon.get('why', '')}")
    print("                    ^ REPORTED, never gated (rc unchanged): the tree cannot repair a horizon, and "
          "a permanently red ladder line is D-3101's anti-pattern")


def measure(config_path: pathlib.Path = CONFIG, *, ledger: pathlib.Path | None = None,
            local: set[str] | None = None, table: str | None = None
            ) -> tuple[dict[str, Any] | None, dict[str, Any], str]:
    """The one reading. Returns (summary_or_None, config, why_unmeasured)."""
    cfg = load_config(config_path)
    if local is None:
        local = local_model_set(cfg)
    if ledger is None:
        db, tname = ledger_home(cfg)
    else:
        db, tname = pathlib.Path(ledger), (table or ledger_home(cfg)[1])
    rows = read_rows(db, tname, cfg["ledger_fields"])
    if rows is None:
        return None, cfg, f"no ledger at {db} — the economy is UNMEASURED (absent is not zero, D-2957)"
    if not rows:
        return None, cfg, f"the ledger at {db} carries no rows"
    return summarise(rows, local, cfg["cloud_model_families"], declared_min_calls(cfg)), cfg, ""


def read_economy(cfg: dict[str, Any] | None = None, *, local: set[str] | None = None,
                 now: float | None = None) -> dict[str, dict[str, Any]]:
    """ONE reading PER METERING CLASS — the whole of D-3101 in one function.

    A class owns the ledger its home resolves to (REALPATH — D-3034), so the discriminator is a file,
    not a judgement. A class whose ledger is absent, or empty, is UNMEASURED: loud, rc-neutral, and
    never satisfied by another class's rows — otherwise the "split" would be two names for one number,
    which is exactly the defect it exists to repair.
    """
    cfg = cfg or load_config()
    local = local_model_set(cfg) if local is None else local
    families = cfg["cloud_model_families"]
    floor = declared_min_calls(cfg)
    basis = str(cfg["token_ceiling_counts"])
    ceiling = cfg["ceiling"]
    readings: dict[str, dict[str, Any]] = {}
    for name, spec in metering_classes(cfg).items():
        db, table = resolve_home(str(spec["home"]))
        rows = read_rows(db, table, cfg["ledger_fields"])
        if rows is None or not rows:
            why = (f"no ledger at {db}" if rows is None else f"the ledger at {db} carries no rows")
            if spec.get("local_only"):
                # A class that DECLARES a local-only lane (D-3023 retired its cloud routes) reads a DECLARED
                # zero, not an absent reading: the absence of a ledger is the expected shape, and zero is the
                # declaration's own value, not a number nobody measured (D-2957). It is therefore not a gate.
                # The `gate` stays true in config so that a ROW appearing later (a re-declared cloud route that
                # actually fires) flips the class back to MEASURED + gated, contradicting the declaration loudly.
                readings[name] = {"state": "LOCAL_ONLY", "home": db, "spec": spec, "gate": False,
                                  "why": (f"declared local-only (D-3023): {why}; zero is the declared state, "
                                          f"not an absent one, so this class is reported and never gated")}
            else:
                readings[name] = {"state": "UNMEASURED", "home": db, "spec": spec,
                                  "gate": bool(spec.get("gate", True)),
                                  "why": f"{why} — this class is UNMEASURED and is NOT folded into another "
                                         f"class (absent is not zero, D-2957)"}
            continue
        lifetime = summarise(rows, local, families, floor)
        entry: dict[str, Any] = {"state": "MEASURED", "home": db, "spec": spec, "rows": len(rows),
                                 "lifetime": lifetime, "gate": bool(spec.get("gate", True))}
        if spec["reading"] == "windowed":
            days = int(spec["window_days"])
            unit = str(spec.get("window_unit", "rolling"))
            inside, undated = split_window(rows, days, now, unit)
            entry["window"] = summarise(inside, local, families, floor)
            entry["window_days"] = days
            entry["window_unit"] = unit
            entry["undated"] = undated
            entry["gated"] = entry["window"]
        else:
            entry["undated"] = sum(1 for row in rows if row.get("at") is None)
            entry["gated"] = lifetime
        entry["breaches"] = breaches(entry["gated"], ceiling, basis) if entry["gate"] else []
        readings[name] = entry
    return readings


def _tier_line(label: str, summary: dict[str, Any]) -> str:
    """One line per READING, always carrying gross and fresh input side by side (the named second axis)."""
    cloud = summary["tiers"]["cloud"]
    fresh = cloud["input"] - cloud["cache_read"]
    return (f"  {label:<24}{cloud['calls']:>9,} calls {cloud['input']:>16,} gross "
            f"{cloud['cache_read']:>16,} cached {fresh:>15,} fresh {cloud['cost']:>10,.2f} USD")


def report_economy(readings: dict[str, dict[str, Any]], cfg: dict[str, Any]) -> str:
    """The class-by-class reading. The LIFETIME total is printed for EVERY measured class, gate or not,
    so a window can never hide history — it only decides what the GATE looks at."""
    lines = [f"metering classes ({len(readings)} declared) — a class owns the ledger its home resolves to"]
    for name, reading in readings.items():
        spec = reading["spec"]
        head = f"[{name}] reading={spec['reading']}"
        if spec["reading"] == "windowed":
            if str(spec.get("window_unit", "rolling")) == "calendar_month":
                head += " window=calendar_month"
            else:
                head += f" window={int(spec['window_days'])}d"
        head += f" gate={'yes' if reading.get('gate') else 'no'}"
        lines.append(head)
        if reading["state"] == "UNMEASURED":
            lines.append(f"  UNMEASURED  {reading['why']}")
            continue
        if reading["state"] == "LOCAL_ONLY":
            lines.append(f"  LOCAL-ONLY  {reading['why']}")
            continue
        lines.append(_tier_line("lifetime (history)", reading["lifetime"]))
        if spec["reading"] == "windowed":
            label = ("this calendar month (gate)" if reading.get("window_unit") == "calendar_month"
                     else f"last {reading['window_days']}d (gate)")
            lines.append(_tier_line(label, reading["window"]))
        if reading["undated"]:
            lines.append(f"  {reading['undated']:,} row(s) UNDATED — counted in the lifetime total, "
                         f"excluded from the window (a row that cannot be dated is not claimed)")
        lines.append("  gate: " + ("within every ceiling" if not reading["breaches"]
                                  else "CEILING EXCEEDED — " + "; ".join(reading["breaches"])))
    ceiling = cfg["ceiling"]
    measured = ceiling.get("measured_20261015") or {}
    for key, label in (("cloud_cost_usd", "cloud cost USD"),
                       ("cloud_input_tokens", "cloud input tokens"),
                       ("cloud_calls", "cloud calls")):
        value = float(ceiling[key])
        was = measured.get(key)
        lines.append(f"ceiling {label}: {value:,.2f} (shrink-only; measured 2026-10-15 at "
                     f"{float(was):,.2f})" if was is not None else f"ceiling {label}: {value:,.2f}")
    lines.append(f"token ceiling counts: {cfg['token_ceiling_counts']} "
                 f"(reported bases: {', '.join(cfg.get('report_token_bases') or [])})")
    lines.append("an escalation carries a reason: " + ", ".join(cfg["escalation"]["reasons"])
                 if "escalation" in cfg else "an escalation carries a reason (none declared)")
    return "\n".join(lines)


def _synth(dirname: pathlib.Path, rows: list[dict[str, Any]], drop: str | None = None) -> pathlib.Path:
    """A synthetic ledger carrying the DECLARED schema — the control's known answer (D-400)."""
    dirname.mkdir(parents=True, exist_ok=True)
    db = dirname / "sessions.db"
    spec = {"model": "TEXT", "input_tokens": "INTEGER", "output_tokens": "INTEGER",
            "cache_read_tokens": "INTEGER", "cost": "REAL", "cost_source": "TEXT",
            "created_timestamp": "INTEGER"}
    if drop:
        spec.pop(drop)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE usage_ledger (" + ", ".join(f"{c} {t}" for c, t in spec.items()) + ")")
    for r in rows:
        keys = [k for k in spec]
        con.execute(f"INSERT INTO usage_ledger ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})",
                    [r.get(k) for k in keys])
    con.commit()
    con.close()
    return db


def _selftest() -> int:
    """Known-answer controls. A control verifies the SHIPPED path, never a copy of it."""
    import tempfile
    checks: list[tuple[str, bool]] = []
    src = pathlib.Path(__file__).read_text(encoding='utf-8')
    cfg_text = CONFIG.read_text(encoding='utf-8') if CONFIG.exists() else ""

    def row(model: str, i: int, o: int = 0, cr: int = 0, cost: float | None = None,
            cs: str | None = None, at: int | None = None) -> dict[str, Any]:
        return {"model": model, "input_tokens": i, "output_tokens": o, "cache_read_tokens": cr,
                "cost": cost, "cost_source": cs, "created_timestamp": at}

    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        cpath = tmp / "cfg.yaml"
        base = {
            "homes": {"ledger": "@config/x.yaml#y", "local_model_set": "@config/x.yaml#z"},
            "ledger_fields": {"model": "model", "input": "input_tokens", "output": "output_tokens",
                              "cache_read": "cache_read_tokens", "cost": "cost",
                              "cost_source": "cost_source"},
            "cloud_model_families": ["deepseek", "gpt-"],
            "ceiling": {"cloud_cost_usd": 10.0, "cloud_input_tokens": 1000000, "cloud_calls": 100},
            "ratio": {"min_calls": 30},
            "metering_classes": {"harness_metering": {"home": "@config/x.yaml#y", "reading": "lifetime",
                                                      "why": "control: one class, the baseline shape"}},
            "token_ceiling_counts": "gross",
            "report_token_bases": ["gross", "billable_fresh"],
        }
        cpath.write_text(yaml.safe_dump(base), encoding='utf-8')
        LOC = {"gemma-4-E4B-it-MLX-4bit", "gpt-local-test"}

        s, _, why = measure(cpath, ledger=_synth(tmp / "local_only", [
            row("gpt-local-test", 1000), row("gpt-local-test", 500)]), local=LOC, table="usage_ledger")
        checks.append(("a_local_only_ledger_reads_within_ceiling",
                       s is not None and s["tiers"]["cloud"]["calls"] == 0 and breaches(s, base["ceiling"]) == []))

        s_over, _, _ = measure(cpath, ledger=_synth(tmp / "over", [
            row("deepseek-v4-pro", 2000000, 10, 0, 20.0, "estimated")]), local=LOC, table="usage_ledger")
        checks.append(("a_cloud_row_over_the_ceiling_reads_BREACH",
                       s_over is not None and len(breaches(s_over, base["ceiling"])) == 2))

        s_under, _, _ = measure(cpath, ledger=_synth(tmp / "under", [
            row("deepseek-v4-pro", 100, 10, 0, 0.01, "estimated")]), local=LOC, table="usage_ledger")
        checks.append(("a_cloud_row_under_the_ceiling_reads_ok",
                       s_under is not None and breaches(s_under, base["ceiling"]) == []))

        absent, _, why_absent = measure(cpath, ledger=tmp / "nope" / "sessions.db", local=LOC,
                                            table="usage_ledger")
        checks.append(("an_absent_ledger_is_UNMEASURED_and_never_zero",
                       absent is None and "UNMEASURED" in why_absent))

        s_mixed, _, _ = measure(cpath, ledger=_synth(tmp / "mixed", [
            row("gemma-4-E4B-it-MLX-4bit", 700),
            row("deepseek-v4-pro", 300, 5, 0, 0.02, "estimated"),
            row("mystery-9B-MLX", 50, 0, 0, None, None)]), local=LOC, table="usage_ledger")
        checks.append(("a_local_model_whose_name_carries_a_cloud_marker_still_reads_LOCAL",
                       s_mixed is not None and s_mixed["tiers"]["local"]["calls"] == 1
                       and s_mixed["tiers"]["cloud"]["calls"] == 1))
        checks.append(("an_unrecognised_model_reads_UNCLASSIFIED_and_joins_neither_tier",
                       s_mixed is not None and s_mixed["tiers"]["unclassified"]["calls"] == 1
                       and s_mixed["tiers"]["cloud"]["calls"] == 1 and s_mixed["tiers"]["local"]["calls"] == 1))
        checks.append(("a_row_with_no_cost_is_UNKNOWN_never_a_measured_zero",
                       s_mixed is not None and s_mixed["tiers"]["unclassified"]["cost_unknown"] == 1
                       and s_mixed["tiers"]["unclassified"]["cost_rows"] == 0
                       and s_mixed["tiers"]["cloud"]["cost_rows"] == 1))
        checks.append(("a_ratio_below_the_declared_call_floor_is_INCONCLUSIVE",
                       s_mixed is not None and s_mixed["local_share"] is not None
                       and s_mixed["decided_calls"] < s_mixed["min_calls"]))
        checks.append(("a_share_is_never_printed_below_the_declared_floor",
                       "INCONCLUSIVE" in report_text(s_mixed, base)))

        try:
            measure(cpath, ledger=_synth(tmp / "missing_col", [row("gemma-4-E4B-it-MLX-4bit", 1)],
                                         drop="output_tokens"), local=LOC, table="usage_ledger")
            fatal_on_missing_column = False
        except SystemExit:
            fatal_on_missing_column = True
        checks.append(("a_ledger_missing_a_declared_column_is_FATAL_not_a_zero", fatal_on_missing_column))

        # ── D-3101 CONTROLS ────────────────────────────────────────────────────────────────────────
        # These prove the SPLIT, which is the whole decision: (a) one ledger can yield two readings,
        # (b) a row in one class can never be counted in another, (c) an absent class ledger is
        # UNMEASURED rather than satisfied by the other class's rows, (d) the token ceiling's BASIS is
        # declared and changes the answer, and (e) a row that cannot be dated is reported, never
        # quietly slipped into the window.
        NOW = 1_800_000_000.0                      # a FIXED clock: a windowed answer must be known
        old_at, new_at = int(NOW - 40 * 86400), int(NOW - 1 * 86400)

        def class_cfg(name: str, classes: dict[str, Any], **over: Any) -> pathlib.Path:
            """A config with declared classes — the shipped loader is exercised, never a copy of it."""
            doc = json.loads(json.dumps(base))
            doc["metering_classes"] = classes
            doc["ledger_fields"] = dict(base["ledger_fields"], at="created_timestamp")
            doc.update(over)
            path = tmp / f"{name}.yaml"
            path.write_text(yaml.safe_dump(doc), encoding='utf-8')
            return path

        def cost_of(summary: dict[str, Any]) -> float:
            return float(summary["tiers"]["cloud"]["cost"])

        two = _synth(tmp / "two_readings", [
            row("deepseek-v4-pro", 1000, 10, 0, 5.0, "estimated", at=old_at),
            row("deepseek-v4-pro", 1000, 10, 0, 0.5, "estimated", at=new_at)])
        rd1 = read_economy(load_config(class_cfg("two_readings", {"harness_metering": {
            "home": f"{two}#usage_ledger", "reading": "windowed", "window_days": 30, "gate": True,
            "why": "control"}})), local=LOC, now=NOW)["harness_metering"]
        checks.append(("one_ledger_yields_TWO_readings_that_differ",
                       rd1["state"] == "MEASURED"
                       and abs(cost_of(rd1["lifetime"]) - 5.5) < 1e-9
                       and abs(cost_of(rd1["window"]) - 0.5) < 1e-9))

        hdb = _synth(tmp / "split_h", [row("deepseek-v4-pro", 10, 1, 0, 1.0, "estimated", at=new_at)])
        pdb = _synth(tmp / "split_p", [row("deepseek-v4-pro", 20, 2, 0, 2.0, "estimated", at=new_at),
                                       row("deepseek-v4-pro", 30, 3, 0, 3.0, "estimated", at=new_at)])
        rd2 = read_economy(load_config(class_cfg("split", {
            "harness_metering": {"home": f"{hdb}#usage_ledger", "reading": "lifetime", "gate": True,
                                 "why": "control"},
            "pipeline_ingestion": {"home": f"{pdb}#usage_ledger", "reading": "windowed",
                                   "window_days": 30, "gate": True, "why": "control"}})),
            local=LOC, now=NOW)
        checks.append(("a_pipeline_row_is_never_counted_as_harness",
                       rd2["harness_metering"]["lifetime"]["tiers"]["cloud"]["calls"] == 1
                       and rd2["pipeline_ingestion"]["window"]["tiers"]["cloud"]["calls"] == 2
                       and abs(cost_of(rd2["harness_metering"]["lifetime"]) - 1.0) < 1e-9))

        rd3 = read_economy(load_config(class_cfg("absent_class", {
            "harness_metering": {"home": f"{hdb}#usage_ledger", "reading": "lifetime", "gate": True,
                                 "why": "control"},
            "pipeline_ingestion": {"home": f"{tmp / 'nope' / 'usage.db'}#usage_ledger",
                                   "reading": "windowed", "window_days": 30, "gate": True,
                                   "why": "control"}})), local=LOC, now=NOW)
        checks.append(("an_absent_class_ledger_is_UNMEASURED_never_satisfied_by_the_other_class",
                       rd3["pipeline_ingestion"]["state"] == "UNMEASURED"
                       and "UNMEASURED" in rd3["pipeline_ingestion"]["why"]
                       and rd3["harness_metering"]["state"] == "MEASURED"))

        rd6 = read_economy(load_config(class_cfg("declared_local_only", {
            "harness_metering": {"home": f"{hdb}#usage_ledger", "reading": "lifetime", "gate": True,
                                 "why": "control"},
            "pipeline_ingestion": {"home": f"{tmp / 'nope' / 'usage.db'}#usage_ledger",
                                   "reading": "windowed", "window_days": 30, "gate": True,
                                   "local_only": True, "why": "control"}})), local=LOC, now=NOW)
        checks.append(("a_class_declared_local_only_reads_LOCAL_ONLY_never_UNMEASURED_nor_a_gate",
                       rd6["pipeline_ingestion"]["state"] == "LOCAL_ONLY"
                       and not rd6["pipeline_ingestion"]["gate"]
                       and rd6["harness_metering"]["state"] == "MEASURED"))

        cached = _synth(tmp / "cached", [
            row("deepseek-v4-pro", 2000000, 10, 1900000, 0.01, "estimated", at=new_at)])
        base_classes = {"harness_metering": {"home": f"{cached}#usage_ledger", "reading": "lifetime",
                                             "gate": True, "why": "control"}}
        gross_b = read_economy(load_config(class_cfg("basis_gross", base_classes,
                                                     token_ceiling_counts="gross")),
                               local=LOC, now=NOW)["harness_metering"]["breaches"]
        fresh_b = read_economy(load_config(class_cfg("basis_fresh", base_classes,
                                                     token_ceiling_counts="billable_fresh")),
                               local=LOC, now=NOW)["harness_metering"]["breaches"]
        checks.append(("the_token_ceiling_basis_is_declared_and_decides_the_reading",
                       any("input tokens" in b for b in gross_b)
                       and not any("input tokens" in b for b in fresh_b)))

        und = _synth(tmp / "undated", [
            row("deepseek-v4-pro", 1000, 10, 0, 2.0, "estimated", at=None),
            row("deepseek-v4-pro", 1000, 10, 0, 0.5, "estimated", at=new_at)])
        rd5 = read_economy(load_config(class_cfg("undated", {"harness_metering": {
            "home": f"{und}#usage_ledger", "reading": "windowed", "window_days": 30, "gate": True,
            "why": "control"}})), local=LOC, now=NOW)["harness_metering"]
        checks.append(("an_undated_row_is_counted_in_the_lifetime_and_never_smuggled_into_the_window",
                       rd5["undated"] == 1
                       and abs(cost_of(rd5["lifetime"]) - 2.5) < 1e-9
                       and abs(cost_of(rd5["window"]) - 0.5) < 1e-9))

        # ── BUG-1171 CONTROLS: THE BURN READING ────────────────────────────────────────────────────
        # The bug is "nothing surfaces a SESSION's own burn rate, and the ceiling only notices after the
        # money is gone". Each control below is a way that statement could be false again: a rate invented
        # from one point, a row smuggled in from outside the window, an unknown cost read as zero, a
        # capacity of unknown age read as verified, or a runway below the declared floor read as a pass.
        BURN = {"window_hours": 48, "min_rows_in_window": 3, "min_runway_windows": 2,
                "max_balance_age_hours": 99, "notify_balance_below_usd": 5.0,
                "rate_windows_hours": [12, 24, 48], "ladder_min_rows": 3}
        CAP = {"spendable": 200.0, "binding": "balance", "balance": 200.0, "remaining_ceiling": 300.0,
               "readings_in_month": 2, "spent_usd": 0.14, "age_hours": 1.0, "ceiling": 400.0,
               "ledger": "governance/cloud_balance_ledger.jsonl"}

        def brow(hours_ago: float | None, cost: float | None) -> dict[str, Any]:
            """A row in the shape `read_rows` YIELDS (role names, not column names) at a KNOWN distance
            from the fixed clock. None = undated, which is a state the window must report, not swallow."""
            return {"model": "deepseek-v4-pro", "cost": cost, "cost_source": "estimated",
                    "at": None if hours_ago is None else NOW - hours_ago * 3600}

        three_rows = [brow(30, 2.0), brow(28, 1.0), brow(26, 1.0)]
        inner1 = burn_window(three_rows, BURN["window_hours"], NOW)
        rd1b = burn_reading(inner1, CAP, BURN, NOW)
        checks.append(("a_burn_rate_is_cost_over_the_ACTIVE_span_of_its_rows",
                       abs(float(rd1b["rate_usd_per_hour"]) - 4.0 / 4.0) < 1e-9
                       and abs(float(rd1b["active_hours"]) - 4.0) < 1e-9))

        inner2 = burn_window(three_rows + [brow(60, 100.0)], BURN["window_hours"], NOW)
        rd2b = burn_reading(inner2, CAP, BURN, NOW)
        checks.append(("a_row_before_the_window_contributes_nothing_to_the_rate",
                       abs(inner2["cost_usd"] - 4.0) < 1e-9
                       and abs(float(rd2b["rate_usd_per_hour"]) - 1.0) < 1e-9))

        rd3b = burn_reading(burn_window([brow(0, 1.0)], BURN["window_hours"], NOW), CAP, BURN, NOW)
        checks.append(("a_single_dated_row_is_UNMEASURED_never_a_zero_rate",
                       rd3b["rate_usd_per_hour"] is None
                       and burn_state(rd3b, CAP, BURN)[0] == RC_UNMEASURED))

        inner4 = burn_window(three_rows + [brow(None, 100.0)], BURN["window_hours"], NOW)
        rd4b = burn_reading(inner4, CAP, BURN, NOW)
        checks.append(("an_undated_row_is_reported_and_never_smuggled_into_the_rate",
                       inner4["undated"] == 1 and abs(inner4["cost_usd"] - 4.0) < 1e-9
                       and abs(float(rd4b["rate_usd_per_hour"]) - 1.0) < 1e-9))

        inner5 = burn_window(three_rows + [brow(27, None)], BURN["window_hours"], NOW)
        rd5b = burn_reading(inner5, CAP, BURN, NOW)
        checks.append(("a_row_with_no_cost_is_UNKNOWN_and_never_a_measured_zero",
                       inner5["cost_unknown"] == 1 and inner5["cost_rows"] == 3
                       and abs(float(rd5b["rate_usd_per_hour"]) - 1.0) < 1e-9))

        checks.append(("runway_is_spendable_over_the_measured_rate",
                       abs(float(rd1b["runway_hours"]) - 200.0 / 1.0) < 1e-9
                       and burn_state(rd1b, CAP, BURN)[0] == RC_OK))

        sess_inner = burn_window([dict(brow(6, 1.0), session="s_a"),
                                  dict(brow(4, 1.0), session="s_a"),
                                  brow(2, 0.5)], BURN["window_hours"], NOW)
        named = dict(sess_inner["by_session"])
        checks.append(("the_window_names_which_SESSION_carries_the_cost_and_names_the_absence",
                       sess_inner["by_session"][0][0] == "s_a"
                       and abs(named["s_a"]["cost_usd"] - 2.0) < 1e-9
                       and abs(named["(no session recorded)"]["cost_usd"] - 0.5) < 1e-9))

        stale = dict(CAP, age_hours=100.0)
        checks.append(("a_balance_reading_older_than_the_declared_age_is_UNVERIFIED_never_a_pass",
                       burn_state(rd1b, stale, BURN)[0] == RC_UNMEASURED
                       and burn_state(rd1b, stale, BURN)[1] == "UNVERIFIED"))
        checks.append(("a_balance_reading_with_NO_timestamp_is_UNVERIFIED_never_a_pass",
                       burn_state(rd1b, dict(CAP, age_hours=None), BURN)[0] == RC_UNMEASURED))
        checks.append(("a_balance_reading_that_DOES_NOT_EXIST_is_UNVERIFIED_never_a_pass",
                       burn_state(rd1b, dict(CAP, balance=None), BURN)[0] == RC_UNMEASURED
                       and burn_state(rd1b, dict(CAP, balance=None), BURN)[1] == "UNVERIFIED"))

        broke = dict(CAP, spendable=40.0)
        st_broke = burn_state(burn_reading(inner1, broke, BURN, NOW), broke, BURN)
        checks.append(("a_runway_below_the_declared_floor_is_a_BREACH_that_names_both_numbers",
                       st_broke[0] == RC_BREACH and "runway" in st_broke[2][0]
                       and "floor" in st_broke[2][0]))

        zero_inner = burn_window([brow(6, 0.0), brow(4, 0.0), brow(2, 0.0)], BURN["window_hours"], NOW)
        zero_rd = burn_reading(zero_inner, CAP, BURN, NOW)
        checks.append(("a_measured_ZERO_burn_reads_NO_COST_and_is_not_an_absence",
                       zero_rd["rate_usd_per_hour"] == 0.0 and zero_rd["runway_hours"] is None
                       and burn_state(zero_rd, CAP, BURN)[0] == RC_OK
                       and burn_state(zero_rd, CAP, BURN)[1] == "NO-COST"))

        # ── BUG-1347 CONTROLS: THE RATE LADDER ────────────────────────────────────────────────────
        # The bug is "the runway divides by the ONE span that disagrees with the bill". Each control below is a way
        # that statement could be false again: the projection silently reverting to the day rate, a window winning on
        # a burst rather than on a rate, a thin or unpriced window reading as a zero, or a ladder that omits the very
        # span it is supposed to be a superset of.
        HOT_ROWS = [brow(0.9, 3.0), brow(0.5, 3.0), brow(0.2, 3.0),      # three expensive rows, all inside an hour
                    brow(20, 0.1), brow(18, 0.1), brow(16, 0.1)]         # three calm rows, inside the day only
        LADDER = {"window_hours": 24, "min_rows_in_window": 2, "min_runway_windows": 1,
                  "max_balance_age_hours": 99, "notify_balance_below_usd": 5.0,
                  "rate_windows_hours": [1, 24], "ladder_min_rows": 3}
        ladder_rows = burn_rate_ladder(HOT_ROWS, LADDER, NOW)
        by_window = {w["window_hours"]: w for w in ladder_rows}
        rd_ladder = burn_ladder_reading(HOT_ROWS, burn_window(HOT_ROWS, 24, NOW), CAP, LADDER, NOW)
        checks.append(("the_runway_projects_from_the_HIGHEST_measured_rate_and_NAMES_the_window_that_produced_it",
                       rd_ladder["rate_window_hours"] == 1.0
                       and abs(float(rd_ladder["rate_usd_per_hour"])
                               - float(by_window[1.0]["rate_usd_per_hour"])) < 1e-12
                       and abs(float(rd_ladder["runway_hours"])
                               - 200.0 / float(by_window[1.0]["rate_usd_per_hour"])) < 1e-9
                       and float(rd_ladder["rate_usd_per_hour"]) > float(rd_ladder["day_rate_usd_per_hour"])))

        checks.append(("the_DAY_reading_is_still_carried_and_is_DISTINGUISHED_from_the_projection",
                       abs(float(rd_ladder["day_rate_usd_per_hour"])
                           - float(by_window[24.0]["rate_usd_per_hour"])) < 1e-12
                       and float(rd_ladder["day_runway_hours"]) > float(rd_ladder["runway_hours"])
                       and abs(float(rd_ladder["day_runway_hours"])
                               - 200.0 / float(rd_ladder["day_rate_usd_per_hour"])) < 1e-9))

        checks.append(("the_ladder_and_the_single_window_reader_agree_on_the_DAY_rate_ONE_arithmetic",
                       abs(float(by_window[24.0]["rate_usd_per_hour"])
                           - float(burn_reading(burn_window(HOT_ROWS, 24, NOW), CAP, LADDER,
                                                NOW)["rate_usd_per_hour"])) < 1e-12))

        THIN = dict(LADDER, ladder_min_rows=10)
        rd_thin = burn_ladder_reading(HOT_ROWS, burn_window(HOT_ROWS, 24, NOW), CAP, THIN, NOW)
        checks.append(("a_window_BELOW_the_sampling_floor_is_REPORTED_with_its_row_count_and_cannot_win",
                       all(w["rate_usd_per_hour"] is None and "ladder floor" in w["why_no_rate"]
                           for w in burn_rate_ladder(HOT_ROWS, THIN, NOW))))
        checks.append(("when_NO_window_clears_the_floor_the_reading_is_UNMEASURED_and_names_every_window",
                       rd_thin["rate_window_hours"] is None and rd_thin["rate_usd_per_hour"] is None
                       and rd_thin["runway_hours"] is None
                       and burn_state(rd_thin, CAP, THIN)[0] == RC_UNMEASURED
                       and "declared ladder" in rd_thin["why_no_rate"]))

        def ladder_refused(block: dict[str, Any]) -> bool:
            """True when the DECLARATION is refused — the only direction that may refuse, so each call is a check."""
            try:
                burn_ladder_windows(block)
            except SystemExit:
                return True
            return False

        checks.append(("a_ladder_that_OMITS_the_DAY_window_is_REFUSED_never_quietly_reconciled",
                       ladder_refused({"window_hours": 24, "rate_windows_hours": [2, 4]})))
        checks.append(("an_EMPTY_a_non_numeric_a_DUPLICATED_or_a_ZERO_window_is_REFUSED_C16",
                       ladder_refused({"window_hours": 24, "rate_windows_hours": []})
                       and ladder_refused({"window_hours": 24, "rate_windows_hours": [2, "x"]})
                       and ladder_refused({"window_hours": 24, "rate_windows_hours": [24, 24]})
                       and ladder_refused({"window_hours": 24, "rate_windows_hours": [0, 24]})))

        # ── BUG-1338 / D-3374 CONTROLS: THE BY MODEL SPLIT AND THE HORIZON ────────────────────────
        # The claim: "pro is never the default" is CHECKABLE, and a runway can be held against a calendar
        # date without pretending active hours are wall hours. Each control is a way that could be false.
        DECL = {"declared": True, "default": "deepseek-flash", "quality": ["deepseek-v4-pro"]}
        mix_inner = burn_window([dict(brow(6, 1.0), model="deepseek-flash"),
                                 dict(brow(4, 3.0), model="deepseek-v4-pro"),
                                 dict(brow(2, 0.0), model="deepseek-v4-pro")], BURN["window_hours"], NOW)
        mix_rd = burn_reading(mix_inner, CAP, BURN, NOW)
        share = model_reading(mix_inner, DECL, 300.0, 30, mix_rd["rate_usd_per_hour"])
        checks.append(("the_by_model_table_splits_every_row_and_its_shares_sum_to_one",
                       len(share["rows"]) == 2
                       and abs(sum(row["cost_share"] for row in share["rows"]) - 1.0) < 1e-9
                       and share["rows"][0]["model"] == "deepseek-v4-pro"))
        checks.append(("every row lands in exactly ONE model bucket: calls and cost BOTH reconcile",
                       sum(row["calls"] for row in share["rows"]) == mix_inner["calls"]
                       and abs(sum(row["cost_usd"] for row in share["rows"]) - mix_inner["cost_usd"]) < 1e-9))
        checks.append(("a_non_default_model_whose_own_month_would_bust_the_ceiling_is_FLAGGED",
                       len(share["flagged"]) == 1
                       and share["flagged"][0]["model"] == "deepseek-v4-pro"
                       and share["flagged"][0]["projected_month_usd"] > 300.0))
        named_as_default = model_reading(mix_inner, {"declared": True, "default": "deepseek-v4-pro",
                                                    "quality": []}, 300.0, 30, mix_rd["rate_usd_per_hour"])
        checks.append(("the_model_the_declaration_NAMES_as_default_is_never_flagged",
                       named_as_default["flagged"] == []))
        checks.append(("an_undeclared_by_model_block_is_UNVERIFIED_rather_than_a_silent_no_flag",
                       model_reading(mix_inner, {"declared": False, "why": "not declared"}, 300.0, 30,
                                     1.0)["flagged"] == []
                       and model_reading(mix_inner, {"declared": False, "why": "not declared"}, 300.0, 30,
                                         1.0)["why_no_flag"] == "not declared"))
        rd_syn = {"runway_hours": 10.0, "active_hours": 4.0, "elapsed_hours": 8.0}
        hz_early = horizon_reading(rd_syn, {"declared": True, "ends_at": NOW + 100 * 3600}, NOW)
        checks.append(("the_horizon_converts_ACTIVE_hours_to_WALL_hours_before_comparing_them",
                       hz_early["verdict"] == "ENDS EARLY" and abs(hz_early["density"] - 0.5) < 1e-9
                       and abs(hz_early["depletion_at"] - (NOW + 20 * 3600)) < 1e-6))
        checks.append(("the_horizon_COVERS_when_the_runway_outlasts_the_remaining_wall_clock",
                       horizon_reading(rd_syn, {"declared": True, "ends_at": NOW + 10 * 3600},
                                       NOW)["verdict"] == "COVERS"))
        checks.append(("the_horizon_is_UNPROJECTABLE_never_a_guess_when_the_density_is_zero_or_absent",
                       horizon_reading(dict(rd_syn, active_hours=None),
                                       {"declared": True, "ends_at": NOW + 100 * 3600},
                                       NOW)["verdict"] == "UNPROJECTABLE"
                       and horizon_reading(dict(rd_syn, runway_hours=None),
                                           {"declared": True, "ends_at": NOW + 100 * 3600},
                                           NOW)["verdict"] == "UNMEASURED"))
        checks.append(("a_declared_end_already_in_the_past_is_PASSED_and_never_compared",
                       horizon_reading(rd_syn, {"declared": True, "ends_at": NOW - 3600},
                                       NOW)["verdict"] == "PASSED"))
        try:
            arrangement_config({"arrangement": {"ends_at": "2026-12-06T23:59:59"}})
            naive_refused = False
        except SystemExit:
            naive_refused = True
        checks.append(("an_end_with_no_UTC_offset_is_REFUSED_never_assumed_local",
                       naive_refused and not arrangement_config(
                           {"arrangement": {"ends_at": "2026-12-06T23:59:59+01:00"}}).get("ends_at") is None))

        # THE SHIPPED JOIN: burn_report reads a ledger AND a capacity through the same path --burn takes.
        jdb = _synth(tmp / "burn", [dict(model="deepseek-v4-pro", input_tokens=1000, output_tokens=10,
                                         cache_read_tokens=900, cost=2.0, cost_source="estimated",
                                         created_timestamp=int(NOW - h * 3600)) for h in (5, 3, 1)])
        jdoc = json.loads(json.dumps(base))
        jdoc["burn"] = BURN
        jdoc["ledger_fields"] = dict(base["ledger_fields"], at="created_timestamp")
        jdoc["homes"] = dict(base["homes"], ledger=f"{jdb}#usage_ledger")
        jpath = tmp / "burn.yaml"
        jpath.write_text(yaml.safe_dump(jdoc), encoding='utf-8')
        jrc, jpay, _jcap = burn_report(load_config(jpath), now=NOW,
                                      capacity=dict(CAP, spendable=300.0, balance=300.0))
        checks.append(("the_shipped_join_reads_a_ledger_and_a_capacity_together",
                       jrc == RC_OK and jpay["state"] == "OK"
                       and abs(float(jpay["reading"]["rate_usd_per_hour"]) - 6.0 / 4.0) < 1e-9))

    # C12, proved by reading the module's own bytes: the needles are DERIVED from the config, so a
    # ceiling copied into this file would be caught instead of declared.
    declared = (yaml.safe_load(cfg_text) or {}).get("ceiling", {}) if cfg_text else {}
    keys = ("cloud_cost_usd", "cloud_input_tokens", "cloud_calls")
    needles = [str(declared[k]) for k in keys if k in declared]
    checks.append(("the_module_names_no_ceiling_of_its_own",
                   len(needles) == 3 and all(n not in src for n in needles)))
    baseline = declared.get("measured_20261015") or {}
    # A ceiling that gates a CALENDAR-MONTH window is judged against the MONTHLY baseline, not the
    # lifetime one: a month opens near zero, so comparing a $50/month ceiling to a $105 lifetime reading
    # would refuse a ceiling the owner legitimately set (D-3273 — a verdict may not claim more than its
    # instrument measures). Lifetime gating still compares to measured_20261015.
    try:
        _classes = (yaml.safe_load(cfg_text) or {}).get("metering_classes") or {}
        _month_gate = any(str(s.get("window_unit", "rolling")) == "calendar_month" and s.get("gate")
                          for s in _classes.values() if isinstance(s, dict))
    except Exception:
        _month_gate = False
    if _month_gate and isinstance(declared.get("measured_20261101_month"), dict):
        baseline = declared["measured_20261101_month"]
    checks.append(("every_ceiling_sits_at_or_above_its_measured_baseline",
                   all(k in baseline and float(declared[k]) >= float(baseline[k]) for k in keys)))
    # BUG-1171, the same discipline one level down: the burn WINDOW and its FLOOR are declared in the one
    # home, and this module may name neither. The needle is `key: value` / `key = value`, because a bare
    # number is indistinguishable from arithmetic in any file — what a copied DEFAULT looks like is a binding.
    #
    # AUDIT 2026-11-03 (found before any reviewer saw it): the needles used to be built from the RAW yaml block,
    # and `burn.max_balance_age_hours` became a POINTER on the same day — so its needle turned into
    # `...: @config/escalation_policy.yaml#...`, a string this module can never contain. The control still PASSED
    # and had stopped looking: a copy of 12 written into this file would have gone undetected (the BUG-1180 shape,
    # a green control over a question it no longer asks). The needles are therefore derived from the RESOLVED
    # values — through `burn_config`, the very function that follows pointers — and formatted `:g`, which is how
    # the module prints them. `\b` is deliberately loose (it also catches 12.5): this control is allowed to err
    # RED on an odd literal, never GREEN on a copied default.
    try:
        burn_declared = burn_config(yaml.safe_load(cfg_text) or {}) if cfg_text else {}
    except SystemExit:
        burn_declared = {}
    burn_needles = [rf"{key}\s*[:=]\s*{re.escape(format(float(burn_declared[key]), 'g'))}\b"
                    for key in BURN_KEYS if key in burn_declared]
    checks.append(("the_burn_reader_names_no_window_and_no_floor_of_its_own_C12",
                   len(burn_needles) == len(BURN_KEYS) and not any(re.search(n, src) for n in burn_needles)))
    # THE CONTROL OF THE CONTROL (audit 2026-11-03): a needle nothing can match is a green light with the bulb
    # removed. Each needle is fired at a source that DOES carry the copied value, so the control proves it can
    # still SEE one — a pointer, a `:g` format or a renamed key cannot quietly disarm it a second time.
    copied = src + "".join(f"\nburn_copy_{key} = {format(float(burn_declared[key]), 'g')}"
                           for key in BURN_KEYS if key in burn_declared)
    checks.append(("the_burn_needle_STILL_FIRES_on_a_copied_default_of_every_key",
                   len(burn_needles) == len(BURN_KEYS) and all(re.search(n, copied) for n in burn_needles)))
    checks.append(("the_module_reuses_the_ONE_pointer_resolver_C21",
                   "from pipeline.harness_env import resolve" in src))
    try:
        real = load_config(CONFIG)
        names = local_model_set(real)
        db_file, table = ledger_home(real)
        ok = len(names) >= 1 and db_file.name.endswith(".db") and bool(table)
    except SystemExit:
        ok = False
    checks.append(("the_declared_homes_resolve_to_a_registry_and_a_ledger", ok))

    #: D-3378: the OWNER'S BALANCE TRIGGER, proved rather than declared. A threshold with no control is a number
    #: nobody has seen fire (BUG-492), and the three states it must distinguish are the three the ledger can be in:
    #: at the trigger, above it, or unmeasurable. The values are DERIVED from the declared cell so this module
    #: still names none of its own (the needle above is the control on that).
    try:
        thr = float(burn_declared["notify_balance_below_usd"])
        stale_age = float(burn_declared["max_balance_age_hours"]) * 2.0
        at = notify_reading({"balance": thr, "age_hours": 0.0}, burn_declared)
        above = notify_reading({"balance": thr * 2.0, "age_hours": 0.0}, burn_declared)
        absent = notify_reading({"balance": None, "age_hours": None}, burn_declared)
        old = notify_reading({"balance": thr * 2.0, "age_hours": stale_age}, burn_declared)
        checks.append(("the_owner_balance_trigger_FIRES_at_the_declared_threshold_and_is_silent_above_it",
                       at["fires"] and not above["fires"]))
        checks.append(("an_absent_balance_is_UNMEASURED_and_never_reads_as_not_fired",
                       absent["balance_usd"] is None and not absent["fires"] and bool(absent["why"])))
        checks.append(("a_balance_older_than_the_declared_age_is_STALE_so_a_high_reading_proves_nothing",
                       old["stale"] and not old["fires"]))
    except (KeyError, TypeError, ValueError):
        checks.append(("the_owner_balance_trigger_is_declarable_and_its_reader_runs", False))

    bad = 0
    for label, good in checks:
        print(("  PASS " if good else "  FAIL ") + label)
        bad += 0 if good else 1
    print(f"selftest: {len(checks) - bad}/{len(checks)}")
    return RC_OK if not bad else RC_BREACH


def burn_report(cfg: dict[str, Any], *, now: float | None = None,
                ledger: pathlib.Path | None = None, capacity: dict[str, Any] | None = None
                ) -> tuple[int, dict[str, Any], dict[str, Any]]:
    """ONE burn reading: (rc, the reading, the capacity it was taken against). Used by --burn and by nothing else.

    `ledger`/`capacity` are injectable so a control exercises THIS function rather than a copy of it — the
    same discipline `measure()` already uses for the ceiling gate.
    """
    block = burn_config(cfg)
    if ledger is None:
        db, table = ledger_home(cfg)
    else:
        db, table = pathlib.Path(ledger), ledger_home(cfg)[1]
    rows = read_rows(db, table, cfg["ledger_fields"])
    if rows is None:
        print(f"UNMEASURED burn: no ledger at {db} — absent is not zero (D-2957)")
        return RC_UNMEASURED, {}, {}
    cap = capacity_reading(now) if capacity is None else capacity
    inner = burn_window(rows, float(block["window_hours"]), now)
    #: BUG-1347: the reading the owner sees is the LADDER's, not one span's. `inner` stays the DAY window because the
    #: BY SESSION / BY MODEL tables are about the day this block was written for; the RATE and the RUNWAY come from
    #: whichever declared window measured the highest one, and the window is NAMED in the reading.
    reading = burn_ladder_reading(rows, inner, cap, block, now)
    rc, state, reasons = burn_state(reading, cap, block)
    clock = time.time() if now is None else now
    month = datetime.datetime.fromtimestamp(clock, datetime.UTC)
    days_in_month = float(calendar.monthrange(month.year, month.month)[1])
    split = model_reading(inner, by_model_config(cfg), (cfg.get("ceiling") or {}).get("cloud_cost_usd"),
                          days_in_month, reading["rate_usd_per_hour"])
    horizon = horizon_reading(reading, arrangement_config(cfg), clock)
    return rc, {"inner": inner, "reading": reading, "state": state, "reasons": reasons,
                "by_model": split, "horizon": horizon, "notify": notify_reading(cap, block)}, cap


def main(argv: list[str] | None = None) -> int:
    """Entry point: the reading, the gate, the burn, the JSON form, the controls."""
    ap = argparse.ArgumentParser(description="The delegation economy, measured (D-3023).")
    ap.add_argument("--check", action="store_true", help="the gate: rc 1 when a ceiling is exceeded")
    ap.add_argument("--burn", action="store_true",
                    help="BUG-1171: the session's own burn rate and runway, against the measured spendable")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    try:
        cfg = load_config()
    except SystemExit as exc:
        print(str(exc))
        return RC_BREACH
    if args.burn:
        try:
            rc, payload, cap = burn_report(cfg)
        except SystemExit as exc:
            print(str(exc))
            return RC_BREACH
        if args.json:
            print(json.dumps({"burn": payload, "capacity": cap}, indent=1, default=str))
        elif payload:
            report_burn(payload["inner"], payload["reading"], cap, burn_config(cfg),
                        payload["state"], payload["reasons"], rc,
                        payload.get("by_model"), payload.get("horizon"))
        return rc
    try:
        readings = read_economy(cfg)
    except SystemExit as exc:
        print(str(exc))
        return RC_BREACH
    measured = {name: r for name, r in readings.items() if r["state"] == "MEASURED"}
    if not measured:
        print("UNMEASURED delegation-economy: no metering class has a ledger to read — "
              + "; ".join(f"{name}: {r['why']}" for name, r in readings.items()))
        return RC_UNMEASURED
    bad = [f"[{name}] {line}" for name, reading in measured.items() if reading.get("gate")
           for line in reading["breaches"]]
    # A declared GATE class with no ledger is not "green": nothing about it was measured. That is the
    # whole of D-2957 (absent is not zero), so it is reported loudly and returns UNMEASURED (2) —
    # tolerated by the ladder exactly as an OWNER-OWED env name is (BUG-457), never silently passed.
    unmeasured_gates = [name for name, reading in readings.items()
                        if reading["state"] == "UNMEASURED" and reading.get("gate")]
    if args.json:
        print(json.dumps({"classes": readings, "breaches": bad,
                          "unmeasured_gate_classes": unmeasured_gates}, indent=1, default=str))
    else:
        print(report_economy(readings, cfg))
        for line in bad:
            print(f"  BREACH  {line}")
        if bad:
            print("  a ceiling is SHRINK-ONLY: route the work to T0 (script) or T1 (local engine), or the "
                  "OWNER raises the ceiling with a reason (D-3023)")
        for name in unmeasured_gates:
            print(f"  UNMEASURED CLASS  [{name}] {readings[name]['why']}")
        if unmeasured_gates:
            print("  a class with no ledger is not a zero and not a pass: the gate is green only on what "
                  "was measured, and this class was not (D-2957)")
    if bad:
        return RC_BREACH
    if unmeasured_gates:
        return RC_UNMEASURED
    return RC_OK


if __name__ == "__main__":
    raise SystemExit(main())
