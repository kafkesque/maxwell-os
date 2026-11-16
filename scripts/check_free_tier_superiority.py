#!/usr/bin/env python3
"""check_free_tier_superiority.py — the reader for the free-tier EVIDENCE LICENCE (D-3434).

WHY (owner word 2026-11-11). The owner narrowed C3 with one sentence: "I only allow freetier api llm in
the c3 its proven to be faster/better than local llms". Until that word, a free rung was admitted by a
LIVENESS reading — `scripts/cloud_route_health.py` answers "did a tool call come back", and its own
docstring refuses the stronger claim ("it does NOT claim a tier is 'good'"). The owner asked for the
stronger claim, so a live tool call is no longer sufficient: a rung may be USED only where a RECORDED
cell shows it is not worse AND is quicker than the local engine on the same invented fixture.

WHY THE FIXTURE CAN LEGALLY GO THERE, WHICH IS THE WHOLE TRICK. C3 forbids our material leaving (the
owner restated that the same sitting: third-party book text stays local). So the comparison is not made
on our corpus — it is made on `tools/eval_seat_fixtures.py`, whose items are INVENTED (substep_plan's
three-bucket system, summarisation_fidelity, deep_analysis's declared decision rule over invented
candidates). No book text, no repo content, no owner data: exactly what the free_cloud_ladder
sovereignty_rule already permits. The LOCAL side of every comparison is already on disk (D-3432/D-3433),
so the missing half is one run of the SAME instrument against the rung's own model id.

WHAT THIS INSTRUMENT DECIDES, AND ONLY THAT. For every free tier declared in
config/escalation_policy.yaml#free_cloud_ladder (a tier whose `cost_usd_per_m` is 0.0), it reads the one
declared receipt (the licence's `witness.receipt`, governance/model_eval_checkpoint.jsonl) and asks
whether that tier's superiority CLAIM resolves to a cell. It never claims a rung is good, never quotes a
single cell as a verdict on a model (D-3433), and never converts a book text into a permitted input.

FAULT CLASSES (each one is a claim that does not resolve, which is the D-3034 error):
  (i)   a FREE tier carries no `superiority` field            -> the licence did not reach its subject
  (ii)  `superiority` is not one of licence.evidence_states   -> an undeclared state is not a state
  (iii) PROVEN with no `superiority_cell` naming model+fixture+baseline_model+day -> a claim with no subject
  (iv)  PROVEN whose cell resolves to no row on the declared receipt        -> a claim that does not resolve
  (v)   PROVEN whose denominator differs from the baseline's               -> two different rulers
  (vi)  PROVEN whose cell carries a different instrument fingerprint       -> not the same task
  (vii) PROVEN whose score is LOWER than the baseline's                    -> contradicted by its own cell
  (viii)PROVEN whose median per-item seconds is NOT LOWER (a tie included)-> a tie is not superiority
  (ix)  UNPROVEN that nonetheless names a `superiority_cell`               -> an INERT declaration
  (x)   a cell naming a model that is not in the tier's own `models` list  -> a route that is not declared
  (xi)  an id listed in `models` AND under `catalogue_only.*` of ONE tier  -> one file, two opposite claims
        (BUG-1559: a tier that records an id as too slow and still lets a sitting point at it)

WHY THE CELL MUST NAME A `day` (D-3438, BUG-1396, MEASURED 2026-11-11). `must_beat.faster` says the median
per-item wall time must be lower on the SAME HOST, the SAME DAY, and until this week no witness row could
carry a date at all - so the limb was declared and unenforceable, the exact shape D-3273 names. Once
`scripts/run_free_tier_superiority.py` began stamping `measured_utc`, a second sitting of one model made the
gap visible: `cell_rows()` pools by `suite` and `model`, so a fresh twelve-row baseline pooled with a legacy
twelve-row one and the only lawful cell on disk became UNREADABLE (24 rows against 12). The remedy is not to
prune evidence - it is to make the claim say WHICH rows it means. A day may only NARROW the selection, never
widen it, so this can turn a false PROVEN into a refusal and never the reverse.

WHAT IT DELIBERATELY DOES NOT DO. It does not DEMOTE a route on a gap or a tie: D-3433 already ruled that
a twelve-item cell is not a denominator for taking a seat AWAY from a model. The licence only ever ADDS a
requirement (it can admit a rung that the material rule already admits, and can never admit material the
material rule refuses), which is the same direction as free_tier_expiry's clause 4.

TRI-STATE EXIT (BUG-457):
    0  every free tier's claim is honest: PROVEN ones resolve and win, UNPROVEN ones claim nothing
    1  at least one fault above
    2  the ladder, the licence block or the receipt is unreadable -> the instrument refuses to guess

    python3 scripts/check_free_tier_superiority.py --check      # the live reading
    python3 scripts/check_free_tier_superiority.py --selftest    # offline known-answer controls
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SURFACE_REL = "config/escalation_policy.yaml"
LADDER_KEY = "free_cloud_ladder"
LICENCE_KEY = "superiority_licence"
EXIT_OK = 0
EXIT_FAULTS = 1
EXIT_UNREADABLE = 2


class Unreadable(RuntimeError):
    """A declaration this reader needs is absent, unparseable or names nothing."""


def surface(path: Path | None = None) -> dict[str, Any]:
    """Return the escalation-policy document, raising `Unreadable` with the path named.

    Args:
        path: the surface to read; defaults to the live config.

    Returns:
        The parsed YAML mapping.
    """
    target = path or (ROOT / SURFACE_REL)
    try:
        import yaml  # local import: only this reader needs it (C21)
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise Unreadable("yaml unreadable: " + type(exc).__name__) from exc
    try:
        doc = yaml.safe_load(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise Unreadable("surface unreadable: " + str(target) + ": " + type(exc).__name__) from exc
    if not isinstance(doc, dict):
        raise Unreadable("surface is not a mapping: " + str(target))
    return doc


def licence(doc: dict[str, Any]) -> dict[str, Any]:
    """Return free_cloud_ladder.superiority_licence, or raise naming what is missing.

    Args:
        doc: the escalation-policy document.

    Returns:
        The licence mapping, guaranteed to carry the keys the reader uses.
    """
    ladder = doc.get(LADDER_KEY)
    if not isinstance(ladder, dict):
        raise Unreadable("no " + LADDER_KEY + " in " + SURFACE_REL)
    block = ladder.get(LICENCE_KEY)
    if not isinstance(block, dict):
        raise Unreadable("no " + LADDER_KEY + "." + LICENCE_KEY + " in " + SURFACE_REL)
    for key in ("evidence_states", "witness"):
        if not block.get(key):
            raise Unreadable("the licence declares no " + key)
    witness = block["witness"]
    if not isinstance(witness, dict) or not witness.get("receipt"):
        raise Unreadable("the licence's witness names no receipt")
    return block


def free_tiers(ladder: dict[str, Any]) -> list[dict[str, Any]]:
    """Return the tiers priced at zero, which are the licence's subjects.

    A tier is free because of its own declared price, never because of its id: a rename that forgets
    the licence would otherwise walk a paid rung into the free lane (C12, D-3034).

    Args:
        ladder: the free_cloud_ladder mapping.

    Returns:
        The free tier mappings, in declaration order.
    """
    out: list[dict[str, Any]] = []
    for tier in ladder.get("tiers") or []:
        if not isinstance(tier, dict):
            continue
        try:
            price = float(tier.get("cost_usd_per_m"))
        except (TypeError, ValueError):
            continue
        if price == 0.0:
            out.append(tier)
    return out


def load_rows(path: Path) -> list[dict[str, Any]]:
    """Return the receipt's rows, raising `Unreadable` when it cannot be read.

    Args:
        path: the JSONL receipt named by the licence's witness.

    Returns:
        Every parseable row; malformed lines are skipped (a receipt is append-only and may be torn).
    """
    if not path.exists():
        raise Unreadable("receipt absent: " + str(path))
    rows: list[dict[str, Any]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except Exception as exc:  # noqa: BLE001 - re-raised with the path named
        raise Unreadable("receipt unreadable: " + str(path) + ": " + type(exc).__name__) from exc
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except Exception:  # noqa: BLE001 - a torn line is not a row
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def cell_rows(rows: list[dict[str, Any]], suite: str, model: str, day: str | None = None) -> list[dict[str, Any]]:
    """Return the rows one model produced on one suite, optionally on ONE named day.

    Args:
        rows: the receipt's rows.
        suite: the fixture name, as stored.
        model: the model id, as stored.
        day: the UTC date ('YYYY-MM-DD') the claim names. When given, only rows whose `measured_utc`
            begins with it are returned - so a witness holding two sittings of one model yields the ONE
            the claim names instead of a pool of both (D-3438/BUG-1396). A row with no `measured_utc`
            never matches a named day: its date is UNRECORDED, not guessed.

    Returns:
        Rows matching both, with unmeasured rows (err set) and not-applicable rows removed.
    """
    out: list[dict[str, Any]] = []
    for row in rows:
        if row.get("suite") != suite or row.get("model") != model:
            continue
        if row.get("err") or row.get("na"):
            continue
        if day is not None and not str(row.get("measured_utc") or "").startswith(str(day)):
            continue
        out.append(row)
    return out


def score(cell: list[dict[str, Any]]) -> float | None:
    """Return the share of applicable items the cell answered correctly.

    Args:
        cell: rows from `cell_rows`.

    Returns:
        The accuracy, or None when the cell holds no gradable row.
    """
    graded = [r for r in cell if isinstance(r.get("ok"), bool)]
    if not graded:
        return None
    return sum(1 for r in graded if r["ok"]) / float(len(graded))


def median_secs(cell: list[dict[str, Any]]) -> float | None:
    """Return the median per-item wall time of a cell, in seconds.

    A median rather than a mean: one cold load would otherwise price a whole cell (BUG-1379's lesson).

    Args:
        cell: rows from `cell_rows`.

    Returns:
        The median, or None when no row carries a numeric `secs`.
    """
    secs = [float(r["secs"]) for r in cell if isinstance(r.get("secs"), (int, float))]
    if not secs:
        return None
    return round(statistics.median(secs), 3)


CATALOGUE_KEY = "catalogue_only"


def declaration_conflicts(tier: dict[str, Any]) -> list[str]:
    """Return the (xi) faults for one tier: ids it declares BOTH sat-able AND unusable.

    `models:` is the list `scripts/run_free_tier_superiority.py#resolve_model()` will let a sitting
    point at; every list under `catalogue_only:` is this tier's own register of ids it records as NOT
    usable. An id in both is one declaration making two opposite claims about the same subject — and
    no other fault class can see it, because all of them read `superiority`, which is silent here.

    MEASURED 2026-11-17 (BUG-1559): a liveness probe found three ids answering in 0.61–2.05 s and they
    were declared in `models:` — while the same file, one screen below, already listed all three under
    `too_slow_for_a_rung` on a full-cell wall clock of 41.23–109.87 s. The edit was made, the reader ran
    green, and only a human diff would have caught it. So the reader now asks the question the diff asked.

    Args:
        tier: one tier mapping from the ladder.

    Returns:
        One fault string per (bucket, id) that appears on both sides.
    """
    usable = {str(model) for model in (tier.get("models") or []) if isinstance(model, str)}
    catalogue = tier.get(CATALOGUE_KEY) or {}
    if not usable or not isinstance(catalogue, dict):
        return []
    faults: list[str] = []
    for bucket in sorted(catalogue):
        ids = catalogue[bucket]
        if not isinstance(ids, list):
            continue
        both = sorted(usable & {str(item) for item in ids if isinstance(item, str)})
        if both:
            faults.append("(xi) " + str(tier.get("id") or "?") + ": " + ", ".join(both)
                          + " is declared in `models` (a sitting may point at it) AND in `"
                          + CATALOGUE_KEY + "." + str(bucket) + "` (this tier records it as not usable) — "
                          "one file, two opposite claims; neither outranks the other, so remove one")
    return faults


def judge(ladder: dict[str, Any], rows: list[dict[str, Any]]) -> tuple[list[str], list[dict[str, Any]]]:
    """Return (faults, table) for every free tier against its own superiority claim.

    This function is PURE over its arguments, so the controls can drive it with invented declarations
    instead of editing the live config (D-3036: a control must be able to go red without a live fleet).

    Args:
        ladder: the free_cloud_ladder mapping.
        rows: the witness receipt's rows.

    Returns:
        Fault strings (empty when every claim is honest) and one table row per free tier.
    """
    block = ladder.get(LICENCE_KEY) or {}
    states = [str(s) for s in (block.get("evidence_states") or [])]
    faults: list[str] = []
    table: list[dict[str, Any]] = []
    tiers = free_tiers(ladder)
    if not tiers:
        faults.append("(0) the ladder declares NO free tier, so the licence has no subject and this "
                      "reading would be a green about nothing")
    for tier in tiers:
        tid = str(tier.get("id") or "")
        entry: dict[str, Any] = {"id": tid, "state": None, "detail": ""}
        if not tid:
            faults.append("(i) a free tier declares no id")
            table.append(entry)
            continue
        faults.extend(declaration_conflicts(tier))
        if "superiority" not in tier:
            faults.append("(i) " + tid + ": a free tier carries no `superiority` field, so the licence "
                          "never reached it and nothing says whether it may be used")
            table.append(entry)
            continue
        state = str(tier.get("superiority") or "")
        entry["state"] = state
        if state not in states:
            faults.append("(ii) " + tid + ": superiority=" + state + " is not one of the declared states "
                          + str(states) + " - an undeclared state is not a state")
            table.append(entry)
            continue
        cell = tier.get("superiority_cell")
        if state != "PROVEN":
            if cell:
                faults.append("(ix) " + tid + ": declares " + state + " AND names a superiority_cell - "
                              "an inert declaration reads as done while claiming nothing (D-3212 shape)")
            entry["detail"] = "no cell claims this rung; its work is REFUSED"
            table.append(entry)
            continue
        if not isinstance(cell, dict):
            faults.append("(iii) " + tid + ": PROVEN with no superiority_cell - a claim with no subject")
            table.append(entry)
            continue
        missing = [k for k in ("model", "fixture", "baseline_model", "day") if not cell.get(k)]
        if missing:
            faults.append("(iii) " + tid + ": superiority_cell names no " + ", ".join(missing)
                          + " - a claim with no subject cannot be checked (D-3438: `day` is required because "
                          "`same day` is a licence condition, not a footnote)")
            table.append(entry)
            continue
        model, fixture, baseline = (str(cell["model"]), str(cell["fixture"]), str(cell["baseline_model"]))
        day = str(cell["day"])
        declared_models = [str(m) for m in (tier.get("models") or [])]
        if model not in declared_models:
            faults.append("(x) " + tid + ": the cell measures " + model + ", which is not in this tier's "
                          "own models list - a route that is not declared")
        mine = cell_rows(rows, fixture, model, day)
        theirs = cell_rows(rows, fixture, baseline, day)
        entry["detail"] = model + " vs " + baseline + " on " + fixture + " (" + day + ")"
        if not mine:
            faults.append("(iv) " + tid + ": PROVEN, but the witness carries NO row for " + model
                          + " on " + fixture + " - a claim that does not resolve (D-3034)")
            table.append(entry)
            continue
        if not theirs:
            faults.append("(iv) " + tid + ": the baseline " + baseline + " has NO row on " + fixture
                          + ", so there is nothing to have beaten")
            table.append(entry)
            continue
        n_mine, n_theirs = len(mine), len(theirs)
        if n_mine != n_theirs:
            faults.append("(v) " + tid + ": the rung was measured on " + str(n_mine) + " item(s) and the "
                          "baseline on " + str(n_theirs) + " - two different rulers, so neither number "
                          "prices the other")
            table.append(entry)
            continue
        fps = {str(r.get("ifp")) for r in mine} | {str(r.get("ifp")) for r in theirs}
        if len(fps) != 1:
            faults.append("(vi) " + tid + ": the two cells carry DIFFERENT instrument fingerprints "
                          + str(sorted(fps)) + " - they did not sit the same task")
            table.append(entry)
            continue
        s_mine, s_theirs = score(mine), score(theirs)
        t_mine, t_theirs = median_secs(mine), median_secs(theirs)
        entry["reading"] = {"score_rung": s_mine, "score_base": s_theirs,
                            "secs_rung": t_mine, "secs_base": t_theirs, "n": n_mine, "ifp": fps.pop()}
        if s_mine is None or s_theirs is None:
            faults.append("(iv) " + tid + ": a claimed cell carries no gradable row")
            table.append(entry)
            continue
        if s_mine < s_theirs:
            faults.append("(vii) " + tid + ": PROVEN, but the cell reads " + str(round(s_mine, 4))
                          + " against the baseline's " + str(round(s_theirs, 4))
                          + " - contradicted by its own reading")
        if t_mine is None or t_theirs is None:
            faults.append("(viii) " + tid + ": PROVEN faster, but one of the cells carries no wall time, "
                          "so `faster` is unmeasured")
        elif t_mine >= t_theirs:
            faults.append("(viii) " + tid + ": PROVEN faster, but the cell's median " + str(t_mine)
                          + " s is not under the baseline's " + str(t_theirs) + " s - a tie is not superiority")
        table.append(entry)
    return faults, table


def report(table: list[dict[str, Any]]) -> None:
    """Print one line per free tier, so a reader sees every subject and not only the faults.

    Args:
        table: rows from `judge`.
    """
    for row in table:
        reading = row.get("reading")
        suffix = ""
        if reading:
            suffix = (" | score " + str(reading["score_rung"]) + " vs " + str(reading["score_base"])
                      + " | median " + str(reading["secs_rung"]) + "s vs " + str(reading["secs_base"])
                      + "s | n=" + str(reading["n"]) + " ifp=" + str(reading["ifp"]))
        print("  " + str(row["id"]).ljust(20) + str(row["state"]).ljust(10) + str(row.get("detail") or "")
              + suffix)


def run_check(surface_path: Path | None = None) -> int:
    """Take the live reading and return the tri-state exit code.

    Args:
        surface_path: the surface to read; defaults to the live config.

    Returns:
        0 when every claim is honest, 1 on any fault, 2 when a declaration is unreadable.
    """
    try:
        doc = surface(surface_path)
        block = licence(doc)
        receipt = ROOT / str(block["witness"]["receipt"])
        rows = load_rows(receipt)
    except Unreadable as exc:
        print("CANNOT MEASURE (C16): " + str(exc) + " - so nothing is claimed")
        return EXIT_UNREADABLE
    faults, table = judge(doc[LADDER_KEY], rows)
    print("free-tier superiority licence (D-3434) against " + str(block["witness"]["receipt"]))
    report(table)
    if faults:
        print("FAIL free-tier superiority: " + str(len(faults)) + " fault(s):")
        for fault in faults:
            print("  - " + fault)
        return EXIT_FAULTS
    proven = [r["id"] for r in table if r.get("state") == "PROVEN"]
    print("ok free-tier superiority: " + str(len(table)) + " free tier(s) declared, " + str(len(proven))
          + " PROVEN (" + (", ".join(proven) or "none") + "), " + str(len(table) - len(proven))
          + " UNPROVEN - a free rung may carry only the work of a fixture it has WON, and an UNPROVEN "
          "rung carries nothing")
    return EXIT_OK


def _tier(**kwargs: Any) -> dict[str, Any]:
    """Build one invented free tier for the controls.

    Args:
        **kwargs: fields to override on the default tier.

    Returns:
        A tier mapping priced at zero.
    """
    tier: dict[str, Any] = {"id": "F0_free", "cost_usd_per_m": 0.0, "models": ["cloud-x"],
                            "superiority": "UNPROVEN"}
    tier.update(kwargs)
    return tier


def _rows(model: str, ok: list[bool], secs: list[float], ifp: str = "abc123",
          day: str | None = "2026-11-11") -> list[dict[str, Any]]:
    """Build an invented cell's rows for the controls.

    Args:
        model: the model id.
        ok: one correctness flag per item.
        secs: one wall time per item.
        ifp: the instrument fingerprint every row carries.
        day: the UTC date stamped on every row, or None for a LEGACY row written before the door stamped
            anything - which is the state of every row taken before 2026-11-11 (BUG-1396).

    Returns:
        Receipt-shaped rows on the invented fixture.
    """
    stamp = (day + "T12:00:00Z") if day else None
    return [{"suite": "invented_suite", "model": model, "ok": flag, "secs": wall, "ifp": ifp,
             "err": None, "na": False, "measured_utc": stamp}
            for flag, wall in zip(ok, secs, strict=True)]


def selftest() -> int:
    """Prove every fault class fires and an honest declaration stays green. Touches nothing on disk.

    Returns:
        0 when every control behaved, 1 otherwise.
    """
    checks = 0
    failed = 0

    def check(name: str, cond: bool, detail: Any = "") -> None:
        """Record one control's outcome."""
        nonlocal checks, failed
        checks += 1
        if not cond:
            failed += 1
            print("  FAIL  " + name + " -> " + str(detail))
        else:
            print("  ok    " + name)

    states = ["PROVEN", "UNPROVEN"]
    base = _rows("local-y", [True] * 8, [4.0] * 8)
    win = _rows("cloud-x", [True] * 8, [0.5] * 8)
    ladder = {LICENCE_KEY: {"evidence_states": states}, "tiers": [
        _tier(superiority="PROVEN",
              superiority_cell={"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y", "day": "2026-11-11"})]}

    faults, table = judge(ladder, base + win)
    check("a PROVEN rung that is not worse and is quicker is GREEN", not faults, faults)
    check("its row is printed rather than silently passed", table and table[0]["state"] == "PROVEN", table)

    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="UNPROVEN",
                                       superiority_cell={"model": "cloud-x", "fixture": "invented_suite",
                                                         "baseline_model": "local-y", "day": "2026-11-11"})]}, base + win)
    check("(ix) UNPROVEN that names a cell is an INERT declaration",
          any(f.startswith("(ix)") for f in faults), faults)
    check("an UNPROVEN rung that claims nothing is GREEN, not a fault",
          not judge({LICENCE_KEY: {"evidence_states": states}, "tiers": [_tier()]}, base)[0])

    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [{"id": "F0_free", "cost_usd_per_m": 0.0}]}, base + win)
    check("(i) a free tier with no `superiority` field is a fault",
          any(f.startswith("(i)") for f in faults), faults)

    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROBABLY")]}, base + win)
    check("(ii) an undeclared state is not a state", any(f.startswith("(ii)") for f in faults), faults)

    faults, _ = judge({LICENCE_KEY: {"evidence_states": states}, "tiers": [_tier(superiority="PROVEN")]},
                      base + win)
    check("(iii) PROVEN with no cell is a claim with no subject",
          any(f.startswith("(iii)") for f in faults), faults)

    cell = {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y",
            "day": "2026-11-11"}
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, base)
    check("(iv) PROVEN whose model has no row does not resolve", any(f.startswith("(iv)") for f in faults),
          faults)

    lose = _rows("cloud-x", [True, True, True, True, True, False, False, False], [0.5] * 8)
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, base + lose)
    check("(vii) a lower score contradicts the claim", any(f.startswith("(vii)") for f in faults), faults)

    tie = _rows("cloud-x", [True] * 8, [4.0] * 8)
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, base + tie)
    check("(viii) a tie on speed is NOT superiority", any(f.startswith("(viii)") for f in faults), faults)

    short = _rows("cloud-x", [True] * 7, [0.5] * 7)
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, base + short)
    check("(v) two denominators are two rulers", any(f.startswith("(v)") for f in faults), faults)

    other = _rows("cloud-x", [True] * 8, [0.5] * 8, ifp="zzz999")
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, base + other)
    check("(vi) a different instrument fingerprint did not sit the same task",
          any(f.startswith("(vi)") for f in faults), faults)

    undeclared = _tier(superiority="PROVEN", superiority_cell=dict(cell, model="cloud-z"))
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states}, "tiers": [undeclared]},
                      base + _rows("cloud-z", [True] * 8, [0.5] * 8))
    check("(x) a cell measuring a model the tier does not declare is a route that is not declared",
          any(f.startswith("(x)") for f in faults), faults)

    # ── BUG-1559: one file may not make two opposite claims about the same id ────────────────────────────────
    conflicted = _tier(models=["cloud-x", "cloud-y"],
                       catalogue_only={"too_slow_for_a_rung": ["cloud-y"]})
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states}, "tiers": [conflicted]}, base + win)
    check("(xi) an id declared BOTH sat-able and unusable is a fault",
          any(f.startswith("(xi)") and "cloud-y" in f for f in faults), faults)

    disjoint = _tier(models=["cloud-x"], catalogue_only={"too_slow_for_a_rung": ["cloud-y"]})
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states}, "tiers": [disjoint]}, base + win)
    check("(xi) two lists that do NOT touch are green (the inversion)",
          not any(f.startswith("(xi)") for f in faults), faults)

    # ── D-3438 / BUG-1396: the cell must NAME its sitting, and a day may only NARROW ───────────────────────
    undated = dict(cell)
    undated.pop("day")
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=undated)]}, base + win)
    check("(iii) a PROVEN cell that names no day is a claim with no subject",
          any(f.startswith("(iii)") and "day" in f for f in faults), faults)

    # the same baseline sat TWICE, on two days - exactly the shape the first live sitting produced
    two_days = _rows("local-y", [True] * 8, [4.0] * 8) + _rows("local-y", [True] * 8, [9.0] * 8, day="2026-11-10")
    faults, table = judge({LICENCE_KEY: {"evidence_states": states},
                           "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, two_days + win)
    reading = (table[0] or {}).get("reading")
    check("a day NARROWS a witness that holds two sittings, so 16 baseline rows price as 8", not faults, faults)
    check("and the reading is taken from the NAMED day alone (median 4.0 s, not a pool of 4.0 and 9.0)",
          bool(reading) and reading.get("secs_base") == 4.0 and reading.get("n") == 8, reading)

    legacy = _rows("local-y", [True] * 8, [4.0] * 8, day=None)
    faults, _ = judge({LICENCE_KEY: {"evidence_states": states},
                       "tiers": [_tier(superiority="PROVEN", superiority_cell=cell)]}, legacy + win)
    check("a LEGACY row whose date is unrecorded never matches a named day",
          any(f.startswith("(iv)") and "NO row" in f for f in faults), faults)

    faults, _ = judge({LICENCE_KEY: {"evidence_states": states}, "tiers": []}, base + win)
    check("(0) a ladder with no free tier is a green about nothing", any(f.startswith("(0)") for f in faults),
          faults)
    paid_and_free = {"tiers": [{"id": "F3_paid", "cost_usd_per_m": 0.66}, _tier()]}
    mixed_faults, mixed_table = judge({LICENCE_KEY: {"evidence_states": states}, **paid_and_free}, base)
    check("a PAID tier is not a subject of this licence",
          [r["id"] for r in mixed_table] == ["F0_free"], [r["id"] for r in mixed_table])
    check("its presence alone is not a fault", not mixed_faults, mixed_faults)

    # The LIVE reading is printed, never claimed as passing: inside a mutation fixture the surface or the
    # receipt may legitimately be absent, and a green there would be a claim about a machine never measured
    # (BUG-1385's remedy, applied here).
    try:
        live = surface()
        block = licence(live)
        print("  live  the surface declares the licence (" + str(len(block["evidence_states"])) + " state(s), witness "
              + str(block["witness"]["receipt"]) + ")")
    except Unreadable as exc:
        print("  SKIP  the LIVE licence is not readable here (" + str(exc)[:110] + ")")

    print("selftest: " + str(checks - failed) + "/" + str(checks) + " control(s) PASS")
    return EXIT_OK if failed == 0 else EXIT_FAULTS


def main(argv: list[str] | None = None) -> int:
    """Parse the door and run it.

    Args:
        argv: arguments after the program name.

    Returns:
        The process exit code.
    """
    ap = argparse.ArgumentParser(description="the free-tier superiority licence reader (D-3434)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="take the live reading (default)")
    mode.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    return run_check()


if __name__ == "__main__":
    sys.exit(main())
