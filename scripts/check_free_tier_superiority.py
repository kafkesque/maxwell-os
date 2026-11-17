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
  (xii) a cell whose fixture carries no declared `fixture_classes` entry    -> a ruler that measures no work
        (BUG-1555: the licence is over CLASSES, so a cell that names no class licenses nothing — fail-closed)
  (xiv) a cell naming a `session` on ONE side of the comparison only   -> two rulers, selected differently
        (BUG-1562: a selector applied to one half is the fault (v) check refusing itself)
  (xiii) the RETIRED singular `superiority_cell`, or a `superiority_cells` that is not a list
        (BUG-1555: the surface is a LIST; a reader that honours both shapes keeps two homes for one fact)

FAULTS (iii)-(viii) AND (x) ARE NOW PER CELL, NOT PER TIER (BUG-1555). The evidence surface is
`superiority_cells: [...]`, one entry per task class, and each entry is judged on its own: a rung is
PROVEN for exactly the classes its RESOLVING cells name and for nothing else, so a LOSING cell narrows
the licence instead of voiding it, and a winning class can never widen into another one. The task class
is read from the RULER (`superiority_licence.fixture_classes`), never from the cell, so two cells on the
same fixture cannot disagree about what they measured. MEASURED 2026-11-17: widening the surface from one
cell to a list immediately EXPOSED a second-layer defect that a one-cell surface could not see — a day is
coarser than a sitting (BUG-1562), refused by (v) rather than priced.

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


def cell_rows(rows: list[dict[str, Any]], suite: str, model: str, day: str | None = None,
              session: str | None = None) -> list[dict[str, Any]]:
    """Return the rows one model produced on one suite, optionally on ONE named day.

    Args:
        rows: the receipt's rows.
        suite: the fixture name, as stored.
        model: the model id, as stored.
        day: the UTC date ('YYYY-MM-DD') the claim names. When given, only rows whose `measured_utc`
            begins with it are returned - so a witness holding two sittings of one model yields the ONE
            the claim names instead of a pool of both (D-3438/BUG-1396). A row with no `measured_utc`
            never matches a named day: its date is UNRECORDED, not guessed.
        session: the SITTING the claim names (BUG-1562), one grain below the day. A witness can hold two
            sittings on one day - one partial - and a day-keyed selector then prices 16 gradable items
            against a complete 24. A row carrying no session never matches a named one.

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
        #: BUG-1562: a DAY is coarser than a SITTING, so a cell may name the session it means. A row with no
        #: session never matches a named one - absent is not a value (D-2957), the same rule the day selector uses.
        if session is not None and str(row.get(SESSION_KEY) or "") != str(session):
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
SESSION_KEY = "session"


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


GRAMMAR_KEY = "quota_grammar"


def quota_provenance(tier: dict[str, Any], grammar: dict[str, Any]) -> list[str]:
    """Fault classes (xv)-(xix): a quota limb must NAME ITS READER, and a null must not borrow a number's source.

    WHY THIS IS THE KEYSTONE (BUG-1569, D-3537, D-3212). `quota_source`, `credits_source` and `limb` were declared
    on four tiers and read by NOTHING - measured 2026-11-17 by grepping the whole script tree. A provenance field no
    machine reads is a comment with better spelling, and it is the exact class the register has caught twelve times
    ("a declaration that lost its subject"). So every question below is mechanical and every answer comes from the
    DECLARED grammar (`free_cloud_ladder.quota_grammar`), never from words hardcoded here (C12):

    (xv)    a DECLARED limb with a number must name its source (`<limb>_source`, else the block's `source`), and a
            free tier with no `quota` block at all is the same fault at the tier grain - a rung whose limits nobody
            measured is not free, it is unknown.
    (xvi)   that source must be written in the declared VOCABULARY. A token nobody declared is a typo wearing a
            measurement's name.
    (xvii)  a NULL limb must not carry a source that claims a reading: absent is not zero and not a ceiling (D-2957).
    (xviii) a NUMBER must not carry an ABSENCE source: that is the same error in the other direction, and it was the
            shape of BUG-1556 (a chosen ceiling wearing a provider's name).
    (xix)   when a tier declares `per_model` AND a `narrowest_model`, every flat limb must equal the narrowest
            model's, because the DOOR paces on the FLAT limb. MEASURED 2026-11-17 on this session's own F4: the flat
            limbs were qwen's (450 rpm) while `narrowest_model` named gpt-oss-120b (5 rpm) - a five-fold overspend
            waiting for the first mixed sitting, and no rail could see it.

    Args:
        tier: one free tier mapping from the ladder.
        grammar: the declared provenance grammar.

    Returns:
        One fault string per limb that cannot answer a question, in limb order then (xix).
    """
    tid = str(tier.get("id") or "?")
    quota = tier.get("quota")
    if not isinstance(quota, dict) or not quota:
        return ["(xv) " + tid + ": a free tier declares NO `quota` block, so no limb names a reader and nothing can "
                "pace it - a rung whose limits nobody measured is not free, it is unknown"]
    limbs = [str(x) for x in (grammar.get("limb_keys") or [])]
    prefixes = [str(x) for x in (grammar.get("source_prefixes") or [])]
    absence = {str(x) for x in (grammar.get("absence_sources") or [])}
    block_key = str(grammar.get("block_source_key") or "source")
    stems = grammar.get("source_stems") or {}
    if not isinstance(stems, dict):
        stems = {}
    block_source = quota.get(block_key)
    faults: list[str] = []
    for limb in limbs:
        if limb not in quota:
            continue
        value = quota[limb]
        stem = str(stems.get(limb) or limb)
        source = quota.get(stem + "_source") or block_source
        if value is None:
            if source is not None and str(source) not in absence:
                faults.append("(xvii) " + tid + ": `quota." + limb + "` is null while its source says " + repr(str(source))
                              + " - ABSENT is not zero and not a reading (D-2957); a limb nobody could read cannot "
                              "carry a source that claims somebody did")
            continue
        if source is None:
            faults.append("(xv) " + tid + ": `quota." + limb + "` = " + repr(value) + " names NO reader - neither `"
                          + stem + "_source` nor the block's `" + block_key + "` - so the number is evidence of "
                          "nothing and nothing can re-read it")
            continue
        token = str(source)
        if not any(token.startswith(p) for p in prefixes):
            faults.append("(xvi) " + tid + ": `quota." + stem + "_source` = " + repr(token) + " is not in the declared "
                          "vocabulary " + str(prefixes) + " - a token nobody declared is a typo wearing a "
                          "measurement's name")
        elif token in absence:
            faults.append("(xviii) " + tid + ": `quota." + limb + "` = " + repr(value) + " arrives with the ABSENCE "
                          "source " + repr(token) + " - a number with no provenance reads exactly like a measured one, "
                          "which is BUG-1556's shape")
    per_model = quota.get("per_model")
    narrow = quota.get("narrowest_model")
    if isinstance(per_model, dict) and narrow is not None:
        row = per_model.get(str(narrow))
        if not isinstance(row, dict):
            faults.append("(xix) " + tid + ": `narrowest_model` names " + repr(str(narrow)) + ", a model with NO row "
                          "in `per_model` - the tier says which id it paces on and does not say what that id allows")
        else:
            for limb in limbs:
                if limb in row and quota.get(limb) is not None and row[limb] != quota[limb]:
                    faults.append("(xix) " + tid + ": flat `quota." + limb + "` = " + repr(quota[limb]) + " but the "
                                  "narrowest model " + str(narrow) + " allows " + repr(row[limb]) + " - the DOOR "
                                  "paces on the FLAT limb, so the tier would spend " + str(quota[limb]) + " where "
                                  "this id allows " + str(row[limb]))
    return faults


def cell_list(tier: dict[str, Any], tid: str, faults: list[str]) -> list[dict[str, Any]]:
    """Return a tier's declared licence cells as a LIST, refusing the retired singular form (BUG-1555).

    WHY. The licence's evidence surface used to be exactly ONE cell (`superiority_cell`), so when the
    same rung won two further classes on 2026-11-16 — summarisation_fidelity 1.000 @ 1.07 s and
    evidence_decision 1.000 @ 0.68 s, both against the same local seat — the rows sat on the witness and
    NO DECLARATION read them. A rung is licensed for WORK, and work has classes: the surface is now
    `superiority_cells: [...]`, one entry per class, and the tier's licence is what its RESOLVING cells
    admit (never more, never fewer).

    THE RETIRED KEY IS A FAULT AND NOT A ONE-ITEM LIST. A reader that honours both shapes would keep two
    homes for one fact, and the second home always rots (D-3212's direction). So the old shape is named
    and refused instead of silently promoted.

    Args:
        tier: one tier mapping from the ladder.
        tid: the tier id, for the fault text.
        faults: the running fault list, appended to in place.

    Returns:
        The cells that can be read; empty when the tier declares none or when the shape is refused.
    """
    if tier.get("superiority_cell") is not None:
        faults.append("(xiii) " + tid + ": carries the RETIRED `superiority_cell` (singular) - the licence "
                      "has been a LIST (`superiority_cells`) since BUG-1555, and a reader that honours both "
                      "shapes keeps two homes for one fact; migrate the entry rather than renaming the key "
                      "backwards")
        return []
    declared = tier.get("superiority_cells")
    if declared is None:
        return []
    if not isinstance(declared, list):
        faults.append("(xiii) " + tid + ": `superiority_cells` is not a list - an unreadable evidence "
                      "surface is an empty one, and an empty one licenses nothing")
        return []
    cells: list[dict[str, Any]] = []
    for index, cell in enumerate(declared):
        if not isinstance(cell, dict):
            faults.append("(xiii) " + tid + ": superiority_cells[" + str(index) + "] is not a mapping - "
                          "a cell that cannot be read is not a cell")
            continue
        cells.append(cell)
    return cells


def judge_cell(tid: str, tier: dict[str, Any], cell: dict[str, Any], rows: list[dict[str, Any]],
               classes: dict[str, Any], index: int) -> tuple[list[str], dict[str, Any] | None]:
    """Judge ONE declared cell: does its claim resolve, and does it win?

    Fault classes (iii)-(viii) and (x), now at the grain of one cell instead of one tier, plus (xii): a
    cell whose fixture has no declared TASK CLASS licenses nothing, because the licence is over classes.

    Args:
        tid: the tier id, for the fault text.
        tier: the tier mapping (read only for its own `models` list).
        cell: one entry of `superiority_cells`.
        rows: the witness receipt's rows.
        classes: the licence's `fixture_classes` map — the ONE home of "which class does this fixture sit".
        index: the cell's position, so a fault names WHICH cell.

    Returns:
        (faults, reading) — reading is None unless the cell resolved and its numbers are in hand.
    """
    where = tid + " superiority_cells[" + str(index) + "]"
    missing = [key for key in ("model", "fixture", "baseline_model", "day") if not cell.get(key)]
    if missing:
        return (["(iii) " + where + " names no " + ", ".join(missing)
                 + " - a claim with no subject cannot be checked (D-3438: `day` is required because "
                   "`same day` is a licence condition, not a footnote)"], None)
    model, fixture, baseline = str(cell["model"]), str(cell["fixture"]), str(cell["baseline_model"])
    day = str(cell["day"])
    faults: list[str] = []
    if fixture not in classes:
        faults.append("(xii) " + where + ": fixture " + fixture + " has NO declared task class in the "
                      "licence's `fixture_classes` - the licence is over CLASSES, so a cell that names no "
                      "class licenses no work (a fixture without a class is a ruler that measures nothing)")
    rung_session = cell.get(SESSION_KEY)
    base_session = cell.get("baseline_" + SESSION_KEY)
    if (rung_session is None) != (base_session is None):
        faults.append("(xiv) " + where + ": names a `" + SESSION_KEY + "` on ONE side only - a selector applied "
                      "to one half of a comparison is two rulers again, which is the very fault (v) exists to "
                      "refuse (BUG-1562)")
    if model not in [str(m) for m in (tier.get("models") or [])]:
        faults.append("(x) " + where + ": measures " + model + ", which is not in this tier's own models "
                      "list - a route that is not declared")
    mine = cell_rows(rows, fixture, model, day, rung_session)
    theirs = cell_rows(rows, fixture, baseline, day, base_session)
    if not mine:
        return (faults + ["(iv) " + where + ": the witness carries NO row for " + model + " on " + fixture
                          + " - a claim that does not resolve (D-3034)"], None)
    if not theirs:
        return (faults + ["(iv) " + where + ": the baseline " + baseline + " has NO row on " + fixture
                          + ", so there is nothing to have beaten"], None)
    n_mine, n_theirs = len(mine), len(theirs)
    if n_mine != n_theirs:
        return (faults + ["(v) " + where + ": the rung was measured on " + str(n_mine) + " item(s) and the "
                          "baseline on " + str(n_theirs) + " - two different rulers, so neither number "
                          "prices the other"], None)
    fps = {str(row.get("ifp")) for row in mine} | {str(row.get("ifp")) for row in theirs}
    if len(fps) != 1:
        return (faults + ["(vi) " + where + ": the two cells carry DIFFERENT instrument fingerprints "
                          + str(sorted(fps)) + " - they did not sit the same task"], None)
    score_mine, score_theirs = score(mine), score(theirs)
    secs_mine, secs_theirs = median_secs(mine), median_secs(theirs)
    reading = {"score_rung": score_mine, "score_base": score_theirs, "secs_rung": secs_mine,
               "secs_base": secs_theirs, "n": n_mine, "ifp": fps.pop(), "fixture": fixture, "day": day,
               SESSION_KEY: rung_session}
    if score_mine is None or score_theirs is None:
        return (faults + ["(iv) " + where + ": a claimed cell carries no gradable row"], None)
    if score_mine < score_theirs:
        faults.append("(vii) " + where + ": the cell reads " + str(round(score_mine, 4))
                      + " against the baseline's " + str(round(score_theirs, 4))
                      + " - contradicted by its own reading")
    if secs_mine is None or secs_theirs is None:
        faults.append("(viii) " + where + ": one of the cells carries no wall time, so `faster` is "
                      "unmeasured")
    elif secs_mine >= secs_theirs:
        faults.append("(viii) " + where + ": the cell's median " + str(secs_mine) + " s is not under the "
                      "baseline's " + str(secs_theirs) + " s - a tie is not superiority")
    return faults, reading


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
    #: BUG-1569: the quota grammar is DECLARED and read here; an absent grammar is a fault, never a
    #: vacuous pass - a reader that silently validates nothing is the state this class started in.
    grammar = ladder.get(GRAMMAR_KEY)
    states = [str(s) for s in (block.get("evidence_states") or [])]
    classes = block.get("fixture_classes") or {}
    faults: list[str] = []
    if not isinstance(grammar, dict) or not grammar.get("limb_keys") or not grammar.get("source_prefixes"):
        faults.append("(xv) the ladder declares no `" + GRAMMAR_KEY + "` (limb_keys + source_prefixes), so no "
                      "quota limb can be asked who read it - the provenance vocabulary has ONE home and it is absent")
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
        faults.extend(quota_provenance(tier, grammar if isinstance(grammar, dict) else {}))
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
        cells = cell_list(tier, tid, faults)
        if state != "PROVEN":
            if cells:
                faults.append("(ix) " + tid + ": declares " + state + " AND names " + str(len(cells))
                              + " superiority cell(s) - an inert declaration reads as done while "
                              "claiming nothing (D-3212 shape)")
            entry["detail"] = "no cell claims this rung; its work is REFUSED"
            table.append(entry)
            continue
        if not cells:
            faults.append("(iii) " + tid + ": PROVEN with no superiority cell - a claim with no subject")
            table.append(entry)
            continue
        licensed: list[str] = []
        readings: list[dict[str, Any]] = []
        clean = 0
        for index, cell in enumerate(cells):
            cell_faults, reading = judge_cell(tid, tier, cell, rows, classes, index)
            faults.extend(cell_faults)
            if cell_faults:
                continue
            clean += 1
            task_class = str(classes[str(cell["fixture"])])
            if task_class not in licensed:
                licensed.append(task_class)
            readings.append(reading)
        entry["detail"] = ", ".join(str(cell.get("fixture")) + " (" + str(cell.get("day")) + ")"
                                    for cell in cells)
        entry["licensed"] = sorted(licensed)
        entry["readings"] = readings          #: BUG-1563: EVERY resolving cell, never the first one. A licence
                                              #: is a set of classes, so a single reading printed beside it
                                              #: would put one cell's numbers under another cell's name.
        if not clean:
            faults.append("(iii) " + tid + ": PROVEN, but NOT ONE of its " + str(len(cells))
                          + " declared cell(s) resolves - a verdict whose whole evidence surface is empty")
        table.append(entry)
    return faults, table


def report(table: list[dict[str, Any]]) -> None:
    """Print one line per free tier, so a reader sees every subject and not only the faults.

    Args:
        table: rows from `judge`.
    """
    for row in table:
        print("  " + str(row["id"]).ljust(20) + str(row["state"]).ljust(10) + str(row.get("detail") or ""))
        #: ONE LINE PER RESOLVING CELL (BUG-1563). Each class keeps its own numbers and its own fixture name, so
        #: no reading is ever printed under another class's name (D-3273: a number may not wear a name it did
        #: not earn). The `licensed for` line is the CONJUNCTION, printed from the same list.
        for reading in row.get("readings") or []:
            print("  " + " " * 20 + " " * 10 + "  " + str(reading["fixture"])
                  + " | score " + str(reading["score_rung"]) + " vs " + str(reading["score_base"])
                  + " | median " + str(reading["secs_rung"]) + "s vs " + str(reading["secs_base"])
                  + "s | n=" + str(reading["n"]) + " ifp=" + str(reading["ifp"]))
        if row.get("licensed"):
            print("  " + " " * 20 + " " * 10 + "  licensed for " + ", ".join(row["licensed"]))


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


#: BUG-1569: the grammar the CONTROLS use. Invented on purpose: a control that read the live file's
#: vocabulary would fail for a wording change and pass for a rule change, which is backwards.
INVENTED_GRAMMAR: dict[str, Any] = {
    "limb_keys": ["rpm", "tpm"],
    "source_prefixes": ["MEASURED_", "PROVIDER_", "NOT_PUBLISHED_"],
    "absence_sources": ["NOT_PUBLISHED_BY_PROVIDER"],
    "block_source_key": "source",
    "source_stems": {"credits_per_month": "credits"},
}


def _tier(**kwargs: Any) -> dict[str, Any]:
    """Build one invented free tier for the controls.

    Args:
        **kwargs: fields to override on the default tier.

    Returns:
        A tier mapping priced at zero.
    """
    #: BUG-1569: the invented tier carries an ATTRIBUTED quota, because a free tier with no `quota`
    #: block is a fault now (a rung whose limits nobody measured is not free, it is unknown). A
    #: control that only passes because a rule was skipped is the vacuous pass the rule ends.
    tier: dict[str, Any] = {"id": "F0_free", "cost_usd_per_m": 0.0, "models": ["cloud-x"],
                            "superiority": "UNPROVEN",
                            "quota": {"rpm": 30, "rpm_source": "PROVIDER_PUBLISHED"}}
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
    #: BUG-1555: the class of a cell comes from the RULER, never from the cell. Every invented licence below
    #: therefore declares the invented fixture's class; a control that wants the UNCLASSIFIED ruler passes an
    #: empty mapping, which is how fault class (xii) is exercised both ways.
    classes = {"invented_suite": "invented_class"}

    base = _rows("local-y", [True] * 8, [4.0] * 8)
    win = _rows("cloud-x", [True] * 8, [0.5] * 8)
    ladder = {GRAMMAR_KEY: INVENTED_GRAMMAR,
              LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": [
        _tier(superiority="PROVEN",
              superiority_cells=[{"model": "cloud-x", "fixture": "invented_suite",
                                   "baseline_model": "local-y", "day": "2026-11-11"}])]}

    faults, table = judge(ladder, base + win)
    check("a PROVEN rung that is not worse and is quicker is GREEN", not faults, faults)
    check("its row is printed rather than silently passed", table and table[0]["state"] == "PROVEN", table)

    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="UNPROVEN",
                                       superiority_cells=[{"model": "cloud-x", "fixture": "invented_suite",
                                                            "baseline_model": "local-y",
                                                            "day": "2026-11-11"}])]}, base + win)
    check("(ix) UNPROVEN that names a cell is an INERT declaration",
          any(f.startswith("(ix)") for f in faults), faults)
    check("an UNPROVEN rung that claims nothing is GREEN, not a fault",
          not judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": [_tier()]}, base)[0])

    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [{"id": "F0_free", "cost_usd_per_m": 0.0}]}, base + win)
    check("(i) a free tier with no `superiority` field is a fault",
          any(f.startswith("(i)") for f in faults), faults)

    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROBABLY")]}, base + win)
    check("(ii) an undeclared state is not a state", any(f.startswith("(ii)") for f in faults), faults)

    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": [_tier(superiority="PROVEN")]},
                      base + win)
    check("(iii) PROVEN with no cell is a claim with no subject",
          any(f.startswith("(iii)") for f in faults), faults)

    cell = {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y",
            "day": "2026-11-11"}
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, base)
    check("(iv) PROVEN whose model has no row does not resolve", any(f.startswith("(iv)") for f in faults),
          faults)

    lose = _rows("cloud-x", [True, True, True, True, True, False, False, False], [0.5] * 8)
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, base + lose)
    check("(vii) a lower score contradicts the claim", any(f.startswith("(vii)") for f in faults), faults)

    tie = _rows("cloud-x", [True] * 8, [4.0] * 8)
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, base + tie)
    check("(viii) a tie on speed is NOT superiority", any(f.startswith("(viii)") for f in faults), faults)

    short = _rows("cloud-x", [True] * 7, [0.5] * 7)
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, base + short)
    check("(v) two denominators are two rulers", any(f.startswith("(v)") for f in faults), faults)

    other = _rows("cloud-x", [True] * 8, [0.5] * 8, ifp="zzz999")
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, base + other)
    check("(vi) a different instrument fingerprint did not sit the same task",
          any(f.startswith("(vi)") for f in faults), faults)

    undeclared = _tier(superiority="PROVEN", superiority_cells=[dict(cell, model="cloud-z")])
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": [undeclared]},
                      base + _rows("cloud-z", [True] * 8, [0.5] * 8))
    check("(x) a cell measuring a model the tier does not declare is a route that is not declared",
          any(f.startswith("(x)") for f in faults), faults)

    # ── BUG-1559: one file may not make two opposite claims about the same id ────────────────────────────────
    conflicted = _tier(models=["cloud-x", "cloud-y"],
                       catalogue_only={"too_slow_for_a_rung": ["cloud-y"]})
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": [conflicted]}, base + win)
    check("(xi) an id declared BOTH sat-able and unusable is a fault",
          any(f.startswith("(xi)") and "cloud-y" in f for f in faults), faults)

    disjoint = _tier(models=["cloud-x"], catalogue_only={"too_slow_for_a_rung": ["cloud-y"]})
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [disjoint]}, base + win)
    check("(xi) two lists that do NOT touch are green (the inversion)",
          not any(f.startswith("(xi)") for f in faults), faults)

    # ── BUG-1555: the evidence surface is a LIST, and the class comes from the RULER ───────────────────────
    other_base = [dict(row, suite="other_suite") for row in _rows("local-y", [True] * 8, [4.0] * 8)]
    other_win = [dict(row, suite="other_suite") for row in _rows("cloud-x", [True] * 8, [0.5] * 8)]
    other_lose = [dict(row, suite="other_suite") for row in _rows("cloud-x", [False] * 8, [0.5] * 8)]
    two_classes = {"invented_suite": "invented_class", "other_suite": "other_class"}
    both = _tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[
        {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y", "day": "2026-11-11"},
        {"model": "cloud-x", "fixture": "other_suite", "baseline_model": "local-y", "day": "2026-11-11"}])
    faults, table = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(two_classes)},
                           "tiers": [both]}, base + win + other_base + other_win)
    check("(BUG-1555) TWO winning cells license TWO classes on one rung",
          not faults and table[0]["licensed"] == ["invented_class", "other_class"], (faults, table))

    mixed_cells = _tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[
        {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y", "day": "2026-11-11"},
        {"model": "cloud-x", "fixture": "other_suite", "baseline_model": "local-y", "day": "2026-11-11"}])
    faults, table = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(two_classes)},
                           "tiers": [mixed_cells]}, base + win + other_base + other_lose)
    check("a LOSING cell is refused while the winning cell licenses its own class and no wider",
          any(f.startswith("(vii)") for f in faults) and table[0]["licensed"] == ["invented_class"],
          (faults, table[0]["licensed"]))

    no_cells = _tier(models=["cloud-x"], superiority="PROVEN",
                     superiority_cells=[{"model": "cloud-y", "fixture": "ghost_suite",
                                         "baseline_model": "local-y", "day": "2026-11-11"}])
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [no_cells]}, base + win)
    check("a PROVEN rung whose every cell fails to resolve is a claim with no subject",
          any(f.startswith("(iii)") and "NOT ONE" in f for f in faults), faults)

    unclassified = _tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[
        {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y", "day": "2026-11-11"}])
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": {}},
                       "tiers": [unclassified]}, base + win)
    check("(xii) a fixture with NO declared class licenses nothing (fail-closed)",
          any(f.startswith("(xii)") for f in faults), faults)

    retired = _tier(models=["cloud-x"], superiority="PROVEN",
                    superiority_cell={"model": "cloud-x", "fixture": "invented_suite",
                                      "baseline_model": "local-y", "day": "2026-11-11"})
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [retired]}, base + win)
    check("(xiii) the RETIRED singular `superiority_cell` is refused, never silently promoted",
          any(f.startswith("(xiii)") and "RETIRED" in f for f in faults), faults)

    # ── BUG-1562: one day, TWO sittings - the selector must be as fine as the thing it selects ───────────────
    #: the witness as it really is: a COMPLETE sitting (s2/b2) beside a PARTIAL one (s1/b1, six items throttled)
    complete = [dict(row, session="s2") for row in _rows("cloud-x", [True] * 8, [0.5] * 8)]
    #: THE ASYMMETRY IS THE POINT, and it is the real one: the rung's PARTIAL run contributed 6 GRADABLE items
    #: before it was throttled (and 6 `na` that are excluded), while the baseline was sat twice and completed
    #: both times. Day-keyed the two sides are 14 and 16; session-keyed they are 8 and 8 - the same witness,
    #: priced two ways, which is exactly what makes this a SELECTOR defect rather than a data defect.
    partial_run = ([dict(row, session="s1") for row in _rows("cloud-x", [True] * 6, [0.5] * 6)]
                   + [dict(row, session="s1", ok=False, na=True, err="CONTENDED")
                      for row in _rows("cloud-x", [False] * 6, [0.5] * 6)])
    base_complete = [dict(row, session="b2") for row in _rows("local-y", [True] * 8, [4.0] * 8)]
    base_partial = [dict(row, session="b1") for row in _rows("local-y", [True] * 8, [4.0] * 8)]
    two_sittings = complete + partial_run + base_complete + base_partial
    by_day = {"model": "cloud-x", "fixture": "invented_suite", "baseline_model": "local-y", "day": "2026-11-11"}
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[by_day])]},
                      two_sittings)
    check("(v) a DAY-keyed cell on a day holding a partial sitting is refused (the defect)",
          any(f.startswith("(v)") for f in faults), faults)

    by_run = dict(by_day, session="s2", baseline_session="b2")
    faults, table = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                           "tiers": [_tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[by_run])]},
                          two_sittings)
    check("(BUG-1562) the SAME witness, one session selector added, licenses the claim it always held",
          not faults and table[0]["licensed"] == ["invented_class"], (faults, table))

    one_sided = dict(by_day, session="s2")
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[one_sided])]},
                      two_sittings)
    check("(xiv) a session named on ONE side only is two rulers, selected differently",
          any(f.startswith("(xiv)") for f in faults), faults)

    ghost_run = dict(by_day, session="s9", baseline_session="b9")
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(models=["cloud-x"], superiority="PROVEN", superiority_cells=[ghost_run])]},
                      two_sittings)
    check("a session that no row carries resolves to NOTHING (absent is not every row)",
          any(f.startswith("(iv)") for f in faults), faults)

    # ── D-3438 / BUG-1396: the cell must NAME its sitting, and a day may only NARROW ───────────────────────
    undated = dict(cell)
    undated.pop("day")
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[undated])]}, base + win)
    check("(iii) a PROVEN cell that names no day is a claim with no subject",
          any(f.startswith("(iii)") and "day" in f for f in faults), faults)

    # the same baseline sat TWICE, on two days - exactly the shape the first live sitting produced
    two_days = _rows("local-y", [True] * 8, [4.0] * 8) + _rows("local-y", [True] * 8, [9.0] * 8, day="2026-11-10")
    faults, table = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                           "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, two_days + win)
    readings = (table[0] or {}).get("readings") or [None]
    reading = readings[0]
    check("a day NARROWS a witness that holds two sittings, so 16 baseline rows price as 8", not faults, faults)
    check("and the reading is taken from the NAMED day alone (median 4.0 s, not a pool of 4.0 and 9.0)",
          bool(reading) and reading.get("secs_base") == 4.0 and reading.get("n") == 8, reading)

    legacy = _rows("local-y", [True] * 8, [4.0] * 8, day=None)
    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)},
                       "tiers": [_tier(superiority="PROVEN", superiority_cells=[cell])]}, legacy + win)
    check("a LEGACY row whose date is unrecorded never matches a named day",
          any(f.startswith("(iv)") and "NO row" in f for f in faults), faults)

    faults, _ = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, "tiers": []}, base + win)
    check("(0) a ladder with no free tier is a green about nothing", any(f.startswith("(0)") for f in faults),
          faults)
    paid_and_free = {"tiers": [{"id": "F3_paid", "cost_usd_per_m": 0.66}, _tier()]}
    mixed_faults, mixed_table = judge({GRAMMAR_KEY: INVENTED_GRAMMAR, LICENCE_KEY: {"evidence_states": states, "fixture_classes": dict(classes)}, **paid_and_free}, base)
    check("a PAID tier is not a subject of this licence",
          [r["id"] for r in mixed_table] == ["F0_free"], [r["id"] for r in mixed_table])
    check("its presence alone is not a fault", not mixed_faults, mixed_faults)

    #: BUG-1569: the provenance reader's five classes, driven by an INVENTED grammar so the control does not
    #: depend on the live file's wording - and one live reading that says the four real tiers answer their own.
    g = {"limb_keys": ["rpm", "tpm"], "source_prefixes": ["MEASURED_", "PROVIDER_", "NOT_PUBLISHED_"],
         "absence_sources": ["NOT_PUBLISHED_BY_PROVIDER"], "block_source_key": "source"}
    clean_tier = _tier(quota={"rpm": 10, "rpm_source": "PROVIDER_PUBLISHED", "tpm": None,
                              "tpm_source": "NOT_PUBLISHED_BY_PROVIDER"})
    check("a limb that names its reader and a null that names its absence are both CLEAN",
          not quota_provenance(clean_tier, g), quota_provenance(clean_tier, g))
    check("a DECLARED number with no source is fault (xv): the number is evidence of nothing",
          any(f.startswith("(xv)") for f in quota_provenance(_tier(quota={"rpm": 10}), g)), "no (xv)")
    check("a token outside the declared vocabulary is fault (xvi): a typo wearing a measurement's name",
          any(f.startswith("(xvi)") for f in quota_provenance(_tier(quota={"rpm": 10, "rpm_source": "I_SAW_IT"}), g)),
          "no (xvi)")
    check("a NULL carrying a READING source is fault (xvii): absent is not zero (D-2957)",
          any(f.startswith("(xvii)") for f in quota_provenance(
              _tier(quota={"tpm": None, "tpm_source": "MEASURED_IN_RESPONSE_HEADERS"}), g)), "no (xvii)")
    check("a NUMBER carrying an ABSENCE source is fault (xviii): BUG-1556's shape",
          any(f.startswith("(xviii)") for f in quota_provenance(
              _tier(quota={"tpm": 8000, "tpm_source": "NOT_PUBLISHED_BY_PROVIDER"}), g)), "no (xviii)")
    check("a flat limb that disagrees with the NARROWEST model is fault (xix): the door paces on the flat limb",
          any(f.startswith("(xix)") for f in quota_provenance(
              _tier(quota={"rpm": 450, "rpm_source": "MEASURED_IN_HEADERS", "narrowest_model": "narrow",
                           "per_model": {"narrow": {"rpm": 5}}}), g)), "no (xix)")
    check("a null limb with NO source at all is SILENCE, not a fault (absence needs no alibi)",
          not quota_provenance(_tier(quota={"rpm": 10, "rpm_source": "PROVIDER_PUBLISHED", "tpm": None}), g), "faulted")
    check("a free tier with NO quota block at all is fault (xv) at the tier grain",
          any(f.startswith("(xv)") for f in quota_provenance(_tier(quota=None), g)), "no (xv)")
    try:
        live_ladder = surface()
        real_grammar = (live_ladder.get(LADDER_KEY) or {}).get(GRAMMAR_KEY) or {}
        live_faults = [f for t in free_tiers(live_ladder.get(LADDER_KEY) or {})
                       for f in quota_provenance(t, real_grammar)]
        check("every tier of the LIVE ladder answers its own grammar", not live_faults, live_faults)
    except Unreadable as exc:
        print("  SKIP  the LIVE quota grammar is not readable here (" + str(exc)[:100] + ")")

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
