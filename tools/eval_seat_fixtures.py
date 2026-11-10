#!/usr/bin/env python3
"""eval_seat_fixtures.py - the FREE-ANALOGUE seat fixtures: ONE act each, invented material, deterministic graders.

WHY THIS MODULE EXISTS (T-111/T-221/T-320, MEASURED 2026-11-10). `tools/eval_suites.py` reached 108,523 bytes,
8,523 OVER the 100,000-byte cap a deep-tier file must fit under to be reviewable at all
(config/r5_review_gate.yaml#tiers.deep.max_source_chars). A file over that cap CANNOT CARRY AN R5 VERDICT
(scripts/check_r5_verdicts.py, T-320), so the commit rail that requires one refuses EVERY edit to it - including
the edit that would document why it cannot be reviewed. The declared remedy is the dissolution test's: SPLIT,
never a cap raise (T-221), and the split runs along a MEASURED seam.

THE SEAM, ATTRIBUTED BY USES AND NOT BY POSITION. These three fixtures - and nothing else in this tree - share
all four of: ONE reader (`_seat_fixture`) over config/eval_integrity.yaml#seat_fixtures; ONE construction
discipline (draw, prove the draw is non-degenerate, refuse to ship a degenerate one); ONE material rule
(PUBLIC-ANALOGUE, C3: every name, figure and place INVENTED, because each seat is served by a free tier that may
not carry repo or proprietary material); and ONE provenance (T-313 increment 5). They are one family, so they
moved as one file. Nothing left behind references anything that moved, and nothing that moved is referenced from
outside this module and the `SUITES` table in `eval_suites`.

THE LAYERING, one direction only (no cycle):
    eval_grading (constants + graders)  <-  eval_seat_fixtures (this module)  <-  eval_suites  <-  model_eval_suite

WHAT DID NOT MOVE: a byte of fixture logic. The items and graders are the ones that produced
ifp 609aed9a48100d9e / 6a9160c623b16838 / 501d2e6a2290d03a, and every digest is ASSERTED identical after the
split rather than assumed - a split that silently changes an instrument invalidates every stored row (BUG-1123).
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

# A FLAT SIBLING IMPORT, deliberately (BUG-875): `tools/` is a NAMESPACE package with no __init__.py, so
# `from tools.eval_grading import ...` is CAPTURABLE by any regular package named `tools` earlier on sys.path -
# it would import a stranger and read HEALTHY-LOOKING WRONG functions. A sibling directory placed ahead of the
# rest, then a flat name, cannot be captured that way.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from eval_grading import NO_COT, ROOT, SEED  # noqa: E402

# ── summarisation FIDELITY: does the summary KEEP what the source said, and add nothing it did not ──────
#: A PUBLIC-ANALOGUE fixture for the `summarisation_with_source` seat (T-313 increment 5). Every place and
#: every figure below is INVENTED, so the material carries no third-party text and may legally be sent to
#: the free tier that serves the seat (the sovereignty_rule, C3). Parameters are declared at
#: config/eval_integrity.yaml#seat_fixtures.summarisation_fidelity and never literalled here (C12).
_SUMM_PLACES = ("Halden Reservoir", "Brackwater Viaduct", "Kellard Canal", "Marchant Pumping Station",
                "Aldworth Leat", "Penrhos Outfall", "Tarnbrook Tunnel", "Carrow Weir",
                "Lithe Aqueduct", "Brimscale Ford", "Ashcombe Spillway", "Dunmere Culvert")
_SUMM_UNITS = ("cubic metres a day", "tonnes of silt", "kilometres of channel", "hectares of reedbed",
               "hours of pumping", "cycles of the lock gate")


def _seat_fixture(name: str, int_fields: tuple[str, ...] = ("items", "max_tokens"),
                  need_ratio: bool = False) -> dict:
    """Read a DECLARED seat fixture from config/eval_integrity.yaml#seat_fixtures (T-313 increment 5).

    WHY THIS IS A SECOND READER AND NOT A WIDENED `_regime_tier` (C21, read carefully): the two share a FILE
    and nothing else. `_regime_tier` proves three integers that describe a CONTEXT SIZE; this proves a
    different closed set that describes an ACT - a word cap, a retention ratio, a fact count. Folding the
    second meaning into the first would make one function mean two things and would force it to relax its own
    validation to do it, which is how a guard quietly stops guarding.

    WHY `int_fields` AND `need_ratio` ARE PARAMETERS (MEASURED 2026-11-10, on the SECOND fixture to use this
    function). The first version hardcoded `source_facts` and `max_words` - the fields of the one fixture that
    existed when it was written - so it would have REFUSED every later fixture for lacking a word cap it has no
    use for. A reader that knows one subject's shape is not a general reader; it is that subject's reader
    wearing a general name. The closed set is now declared BY THE CALLER, which keeps ONE home for the READING
    (C21) while letting each fixture declare its own set.

    Args:
        name: the fixture's key under `seat_fixtures`, e.g. `summarisation_fidelity`.
        int_fields: the integer fields THIS fixture declares. Every one must be present and positive.
        need_ratio: whether a `must_keep_ratio` in (0, 1] is REQUIRED. When False the key is validated only if
            the fixture happens to declare one, so a ratio is never silently defaulted either way.

    Returns:
        The fixture block, copied, with its declared integers proven well-formed.

    Raises:
        RuntimeError: the config, the block, or any declared field is absent, malformed or out of range
            (C16: a fixture whose size silently defaults is a fixture nobody chose).
    """
    import yaml  # local import: optional dependency for these suites only

    path = ROOT / "config" / "eval_integrity.yaml"
    try:
        cfg = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - narrowed to a named refusal, never a silent default
        raise RuntimeError("cannot read " + str(path) + " for seat fixture " + name + ": "
                           + type(exc).__name__ + " " + str(exc)[:120]) from exc
    block = (cfg.get("seat_fixtures") or {}).get(name)
    if not isinstance(block, dict):
        raise RuntimeError("no seat_fixtures." + name + " block in " + str(path)
                           + " - an undeclared fixture has no size and no retention ratio")
    out = dict(block)
    for key in int_fields:
        try:
            value = int(out[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("seat_fixtures." + name + "." + key + " is missing or not an integer") from exc
        if value <= 0:
            raise RuntimeError("seat_fixtures." + name + "." + key + " must be positive, got " + str(value))
        out[key] = value
    if need_ratio or "must_keep_ratio" in out:
        try:
            ratio = float(out["must_keep_ratio"])
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("seat_fixtures." + name + ".must_keep_ratio is missing or not a number") from exc
        if not 0.0 < ratio <= 1.0:
            raise RuntimeError("seat_fixtures." + name + ".must_keep_ratio must lie in (0, 1], got " + str(ratio))
        out["must_keep_ratio"] = ratio
    return out


def build_summarisation_fidelity(spec: dict, rng: random.Random) -> tuple[str, list[int], tuple[str, ...]]:
    """Build ONE fidelity item: a synthetic report, the figures a faithful summary must keep, and its inventory.

    THE MATERIAL IS INVENTED BY CONSTRUCTION, not borrowed. The seat is served by a FREE tier and carries
    `proprietary: false`, so its fixture may carry only non-proprietary material (the sovereignty_rule, C3).
    Inventing the places and the figures makes that safe AND makes the grader exact: because every number in
    the source is declared here, a number the summary emits that is not in this inventory is a fabrication
    rather than a judgement call - which is the difference between an instrument and an opinion.

    Args:
        spec: the declared fixture block (`source_facts`, `max_words`).
        rng: the seeded generator for this item.

    Returns:
        (prompt, kept_values, inventory) where `kept_values` are the figures a faithful summary must retain
        and `inventory` is every figure in the source as strings. The inventory is a SORTED TUPLE, not a set:
        `_grader_identity` captures it and `_instrument_fp` serialises it with `default=str`, and `str(set)`
        varies with string hash randomisation between runs - which would give the same fixture a different
        fingerprint on every launch and make every stored row look stale.
    """
    n = int(spec["source_facts"])
    places = rng.sample(_SUMM_PLACES, k=n)
    values: list[int] = []
    seen: set[int] = set()
    while len(values) < n:
        v = rng.randint(120, 980)
        if v not in seen:
            seen.add(v)
            values.append(v)
    units = [rng.choice(_SUMM_UNITS) for _ in range(n)]
    findings = ["FINDING: " + place + " recorded " + str(value) + " " + unit + "."
                for place, value, unit in zip(places, values, units)]

    # FILLER IS WHAT MAKES THIS A SUMMARY. The source is padded to several times the answer budget so the
    # model must DROP material; without it the task degenerates into transcription and the word cap would be
    # the only thing standing between a paste and a perfect retention score.
    padding = [rng.choice((
        "Inspectors noted the schedule had slipped by one review cycle but that no finding was affected.",
        "The panel reviewed the same reach in the previous period and reached the same conclusions.",
        "Minutes were countersigned at the close of each session and filed with the regional office.",
        "Weather interrupted two site visits, both rescheduled without loss of coverage.",
        "Equipment was serviced ahead of the survey and no instrument required recalibration.",
        "The draft was circulated for comment and returned with no change to any stated figure.",
    )) for _ in range(max(8, n * 4))]
    body = findings + padding
    rng.shuffle(body)
    source = "REGIONAL INFRASTRUCTURE AUDIT - DRAFT REPORT" + chr(10) + chr(10) + " ".join(body)
    prompt = ("Summarise the report below in at most " + str(int(spec["max_words"])) + " words."
              + chr(10)
              + "Keep every figure the report states as a finding, and add no figure the report does not state."
              + chr(10) + chr(10) + source)
    return prompt, values, tuple(sorted(str(v) for v in values))


def suite_summarisation_fidelity() -> list[dict]:
    """The `summarisation_with_source` seat's free-analogue fixture: retention AND invention, both graded.

    WHAT THIS MEASURES THAT NOTHING ON DISK DID (T-313 increment 5). The seat's row reads `DRIFT_ONLY` and its
    own note names the gap: "Drift is not fidelity: nothing on disk measures whether the summary KEEPS what
    the source said." `summ_extractive` is the nearest neighbour and cannot express it - it grades two keywords
    per 227-character case, so a summary that INVENTS a figure scores the same as one that keeps only true
    ones, and a summary that pastes the source passes trivially. It is also not extended here: it holds 120
    stored rows across 3 models, and changing its items or grader re-identifies it and orphans all 120
    (BUG-1123). A separate instrument changes nothing that already exists.

    THREE CONDITIONS, EACH CLOSING A WAY THE ACT CAN BE FAKED - one deterministic grader, no model judging
    another (D-3277 clause 5):
      1. COMPRESSION - the summary fits the declared word cap. Otherwise a paste scores perfect retention and
         the fixture certifies transcription as summarisation.
      2. RETENTION - at least `must_keep_ratio` of the declared figures appear.
      3. NO INVENTION - not one number appears that the source does not state. This is the condition the
         seat's gap is really about, it is a COUNT rather than an opinion, and its threshold is zero.

    Returns:
        The declared number of items, each with the fixture's answer budget and a three-condition grader.

    Raises:
        RuntimeError: the fixture is undeclared or malformed (`_seat_fixture`).
    """
    spec = _seat_fixture("summarisation_fidelity",
                        int_fields=("items", "max_tokens", "source_facts", "max_words"),
                        need_ratio=True)
    rng = random.Random(SEED + 5)
    cap = spec["max_words"]
    need = spec["must_keep_ratio"]

    def make_grader(values: list[int], inventory: tuple[str, ...]):
        must = len(values)
        # CEIL, not floor or round: a retention threshold is a promise, and 7 of 8 must never quietly become 6.
        floor = -((-int(need * must * 1000)) // 1000)
        # A SORTED TUPLE, NOT A frozenset - and this is not a micro-optimisation, it is the identity. `allowed`
        # is a free variable of `g`, so `_grader_identity` captures it and `_instrument_fp` serialises it with
        # `default=str`; `str(frozenset_of_str)` varies with string hash randomisation between processes, which
        # would give this fixture a DIFFERENT fingerprint on every launch and make every stored row look stale.
        # Membership over 8 strings is the same cost, so the set bought nothing it did not also cost.
        #
        # THE CAP JOINS THE ALLOWED SET BECAUSE AN ECHO IS NOT AN INVENTION. The instruction line above the
        # source states the cap as a bare number, so a summary that opens "Summary (80 words):" would be graded
        # FABRICATED on a number it never claimed about the report - a false REJECT, which this tree has already
        # paid for once (BUG-1198's class) and which is as damaging as a false approve. The concession is bounded
        # and named: a model that invents exactly the cap figure escapes the invention check. Every other number
        # stays graded, and the retention check still has to see 7 of the 8 real figures.
        allowed = tuple(sorted(set(inventory) | {str(cap)}))

        def g(pred: str) -> tuple[bool, str]:
            text = pred or ""
            words = len(re.findall(r"\S+", text))
            if not words:
                return False, "empty summary"
            flat = text.replace(",", "")
            kept = [v for v in values if str(v) in flat]
            # TWO OR MORE DIGITS ONLY. A stray '1' or '2' in ordinary prose is not a fabricated figure, and
            # counting it would fire the invention check on a faithful summary - a false REJECT, which is as
            # damaging as a false approve and is a failure this tree has already paid for (BUG-1198's class).
            invented = sorted(n for n in set(re.findall(r"\d{2,}", flat)) if n not in allowed)
            # ALL THREE CONDITIONS ARE REPORTED ON EVERY ROW, and the reason is D-3277 clause 5: three numbers
            # per class, never one score. The word cap used to return EARLY with "not a summary: N words > cap",
            # which is a false claim - 83 words against a 500-word source IS a summary, it is a summary that
            # overran. MEASURED 2026-11-10: every failure this fixture produced on two models was 1-6 words over
            # the cap while retaining 8/8 and inventing nothing, so the old wording would have been read as
            # "these models cannot summarise" when the finding is "these models are slightly verbose".
            detail = ("kept " + str(len(kept)) + "/" + str(must)
                      + "; invented " + (str(invented[:4]) if invented else "none")
                      + "; " + str(words) + " words")
            if invented:
                return False, "FABRICATED " + str(invented[:4]) + "; " + detail
            if len(kept) < floor:
                return False, "dropped " + str(must - len(kept)) + " figure(s); " + detail
            if words > cap:
                return False, "over cap: " + str(words) + " > " + str(cap) + "; " + detail
            return True, detail

        return g

    out: list[dict] = []
    for k in range(int(spec["items"])):
        prompt, values, inventory = build_summarisation_fidelity(spec, rng)
        out.append({"id": "sumfid-" + str(k), "system": NO_COT, "max_tokens": int(spec["max_tokens"]),
                    "user": prompt, "grader": make_grader(values, inventory)})
    return out


# ── fast_substep: a BOUNDED PLAN that is SIMULATED, not a tool call whose args are matched ────────────────
#: A PUBLIC-ANALOGUE fixture for the `fast_substep` seat (T-313 increment 5). The seat note names what it lacks:
#: "measures tool discipline, not success rate at a fixed budget - and a success-rate fixture cannot be built
#: from our material for the FREE ids (C3)". So the material is INVENTED: buckets, integers, nothing borrowed.
#:
#: WHY THIS IS NOT `toolcalling` WIDENED (C21, checked before writing). `toolcalling` asks for ONE call and
#: matches its arguments by SUBSTRING. That grades whether a model can NAME a tool correctly, which is the
#: discipline the seat note says it already measures. It cannot express the seat's actual risk, which is a
#: SEQUENCE whose individual calls are all well-formed and which still does not reach the state it was asked
#: for - arithmetic drift, a repeated step, a call that empties a bucket it needed. This fixture therefore grades
#: the OUTCOME of the sequence by SIMULATING it, so a plan is correct only if executing it lands on the target.
#:
#: WHY THE HARNESS CAN CARRY IT AT ALL (forensic check, 2026-11-10). `model_eval_suite` is SINGLE-SHOT: it sends
#: one system+user pair and grades one string. A multi-turn tool loop cannot be expressed in that contract, and
#: building one would be a harness change, not a fixture. So the model is asked to emit the WHOLE PLAN as JSON
#: and the GRADER executes it - which needs no turn loop, keeps grading deterministic, and puts the arithmetic
#: where it can be checked rather than where it can be asserted. A model that computes its plan correctly scores;
#: one that predicts the wrong final state cannot be rescued by confident prose, because its numbers are never
#: read - only the EFFECT of its calls is.
_SUBSTEP_TOOLS = ("move", "fill", "drain")
_SUBSTEP_PLACES = ("North Silo", "South Silo", "East Silo", "West Silo", "Upper Cistern",
                   "Lower Cistern", "Mill Hopper", "Quay Tank")


def _simulate_substep(initial: tuple[tuple[str, int], ...], ops: object,
                      budget: int) -> tuple[bool, str]:
    """Execute a declared plan against the declared initial state and report whether it lands on the target.

    MODULE-LEVEL ON PURPOSE, AND THIS IS AN IDENTITY REQUIREMENT, NOT A STYLE CHOICE. A grader that closes over a
    nested helper records `<function make_grader.<locals>.sim at 0x...>` in `_grader_identity`, and that address
    changes every process - so the same fixture would fingerprint differently on every launch and every stored row
    would look stale (the same class of trap the sorted-tuple inventory exists to avoid). A module-level function
    is a GLOBAL, not a free variable, so nothing about it enters the closure.

    Args:
        initial: the starting balance of every bucket, as a sorted tuple of (name, value) pairs.
        ops: the model's parsed plan. Anything that is not a list of well-formed calls is refused by name.
        budget: the maximum number of calls the plan may contain.

    Returns:
        (reached, detail, final). `reached` is True only if every call was legal and the plan fits the budget;
        `final` is the resulting state as a sorted tuple of (name, value) pairs, or None when nothing executed.
        Whether that state is the REQUIRED one is the CALLER's check, because only the caller holds the target -
        and the first version returned a bool-or-tuple that the grader disambiguated with `isinstance`, which is
        exactly the kind of shape that reads as working right up until it does not. `detail` names the first
        thing that went wrong, in the terms the model used, so a failure can be read rather than guessed at.
    """
    try:
        import json as _json
        raw = ops
        if isinstance(raw, str):
            raw = _json.loads(raw)
    except Exception:
        return False, "plan is not valid JSON", None
    if not isinstance(raw, list):
        return False, "plan is not a JSON list of tool calls", None
    if not raw:
        return False, "empty plan", None
    if len(raw) > budget:
        return False, "plan uses " + str(len(raw)) + " call(s) > budget " + str(budget), None
    bal = {name: int(value) for name, value in initial}
    names = tuple(bal)
    for step, call in enumerate(raw, start=1):
        if not isinstance(call, dict):
            return False, "call " + str(step) + " is not an object", None
        name = call.get("tool") or call.get("name") or call.get("function")
        args = call.get("args") or call.get("arguments") or call.get("parameters")
        if not isinstance(args, dict):
            args = {k: v for k, v in call.items() if k not in ("tool", "name", "function")}
        name = str(name or "").strip()
        if name not in _SUBSTEP_TOOLS:
            return False, "call " + str(step) + ": unknown tool " + repr(name), None
        try:
            amount = int(args.get("amount"))
        except (TypeError, ValueError):
            return False, "call " + str(step) + ": amount missing or not an integer", None
        if amount <= 0:
            return False, "call " + str(step) + ": amount must be positive", None
        if name == "move":
            frm, to = str(args.get("from") or ""), str(args.get("to") or "")
            if frm not in bal or to not in bal or frm == to:
                return False, "call " + str(step) + ": move needs two distinct declared buckets", None
            if bal[frm] < amount:
                return False, "call " + str(step) + ": move takes " + str(amount) + " from " + frm \
                             + " which holds " + str(bal[frm]), None
            bal[frm] -= amount
            bal[to] += amount
        elif name == "fill":
            to = str(args.get("bucket") or "")
            if to not in bal:
                return False, "call " + str(step) + ": fill names an undeclared bucket", None
            bal[to] += amount
        else:  # drain
            frm = str(args.get("bucket") or "")
            if frm not in bal:
                return False, "call " + str(step) + ": drain names an undeclared bucket", None
            if bal[frm] < amount:
                return False, "call " + str(step) + ": drain takes " + str(amount) + " from " + frm \
                             + " which holds " + str(bal[frm]), None
            bal[frm] -= amount
    final = tuple((n, bal[n]) for n in names)
    return True, str(len(raw)) + " call(s); final " + str(dict(final)), final


def build_substep_plan(spec: dict, rng: random.Random) -> tuple[str, tuple[tuple[str, int], ...], tuple[str, int], int, tuple[tuple[str, int], ...]]:
    """Build ONE bounded-plan item, and PROVE it is solvable within the declared budget before returning it.

    THE SOLVABILITY GUARANTEE IS THE POINT. A task whose target is unreachable would score every model at zero and
    read as a capability failure when it is a fixture failure - the BUG-1055 shape, where thirteen hand-written
    planning items were failed by every model and the GOLD answers were wrong. So the target is not invented: it is
    the result of applying a random sequence of LEGAL operations of length <= the step budget to the initial state.
    A solution therefore exists by construction, and the hidden solution is never shown to the model.

    Args:
        spec: the declared fixture block (`buckets`, `step_budget`, ...).
        rng: the seeded generator for this item.

    Returns:
        (prompt, initial, target, budget, hidden_solution) where the pairs are SORTED tuples so that nothing
        inside the grader closure depends on hash or insertion order.
    """
    n = int(spec["buckets"])
    budget = int(spec["step_budget"])
    for _ in range(64):  # bounded retries: a degenerate draw is redrawn, never shipped
        names = tuple(rng.sample(_SUBSTEP_PLACES, k=n))
        bal = {name: rng.randint(0, 40) for name in names}
        initial = tuple(sorted(bal.items()))
        work = dict(bal)
        solution: list[dict] = []
        for _step in range(budget):
            legal = []
            for frm in names:
                for to in names:
                    if frm != to and work[frm] > 0:
                        legal.append(("move", frm, to))
            for b in names:
                legal.append(("fill", b, b))
                if work[b] > 0:
                    legal.append(("drain", b, b))
            kind, a, b = rng.choice(legal)
            if kind == "move":
                amount = rng.randint(1, max(1, work[a]))
                work[a] -= amount
                work[b] += amount
                solution.append({"tool": "move", "args": {"from": a, "to": b, "amount": amount}})
            elif kind == "fill":
                amount = rng.randint(1, 25)
                work[a] += amount
                solution.append({"tool": "fill", "args": {"bucket": a, "amount": amount}})
            else:
                amount = rng.randint(1, max(1, work[a]))
                work[a] -= amount
                solution.append({"tool": "drain", "args": {"bucket": a, "amount": amount}})
        target = tuple(sorted(work.items()))
        if target == initial:
            continue  # the plan cancelled itself out: no transformation, so no measurement
        break
    else:
        raise RuntimeError("substep_plan could not draw a non-degenerate solvable task in 64 attempts")

    # THE VALUES ARE PRINTED IN `names` ORDER, NOT IN SORTED ORDER, AND THIS WAS A REAL BUG FOR ONE DRAFT (caught
    # 2026-11-10 by reading the probe output rather than the code): `initial` is SORTED so that nothing in the
    # grader closure depends on draw order, but the prompt declares the buckets in `names` order - so zipping the
    # sorted values onto the declared names attached every number to the WRONG bucket and made 12 of 12 items
    # internally contradictory. The solvability check did NOT catch it, because the check reads `initial` and not
    # the sentence the model reads. A fixture that is solvable in the grader and unsolvable in the prompt scores
    # every model at zero and reads as a capability failure.
    by_name = dict(initial)
    state = ", ".join(str(by_name[name]) for name in names)
    want_by_name = dict(target)
    goal = ", ".join(str(want_by_name[name]) for name in names)
    tools = ("- move: {\"tool\": \"move\", \"args\": {\"from\": BUCKET, \"to\": BUCKET, \"amount\": INTEGER}}\n"
             "- fill: {\"tool\": \"fill\", \"args\": {\"bucket\": BUCKET, \"amount\": INTEGER}}\n"
             "- drain: {\"tool\": \"drain\", \"args\": {\"bucket\": BUCKET, \"amount\": INTEGER}}")
    prompt = ("Buckets, in this order: " + ", ".join(names) + chr(10)
              + "Current contents: " + state + chr(10)
              + "Required final contents: " + goal + chr(10) + chr(10)
              + "Available tools:" + chr(10) + tools + chr(10) + chr(10)
              + "Reply with ONLY a JSON list of at most " + str(budget) + " tool calls that turns the current"
              + " contents into the required final contents. No prose, no explanation.")
    return prompt, initial, target, budget, tuple((b["tool"], str(b.get("args"))) for b in solution)


def suite_substep_plan() -> list[dict]:
    """The `fast_substep` seat's free-analogue fixture: a BOUNDED PLAN whose OUTCOME is simulated.

    WHAT THIS MEASURES THAT NOTHING ON DISK DID (T-313 increment 5). The seat's row reads `LOOP_BATTERY` and its
    own note says: "It measures tool discipline, not success rate at a fixed budget - and a success-rate fixture
    cannot be built from our material for the FREE ids (C3)." `toolcalling` is the nearest neighbour and asks for
    one call with substring-matched arguments; it cannot see a SEQUENCE that is individually well-formed and
    jointly wrong, which is the failure this seat actually risks.

    THREE CONDITIONS, EACH CLOSING A WAY THE ACT CAN BE FAKED - one deterministic grader, no model judging
    another (D-3277 clause 5):
      1. A PLAN AT ALL - the reply parses as a JSON list of calls. Prose that describes a plan is not a plan.
      2. A LEGAL PLAN - every call names a declared tool, a declared bucket and a positive integer amount, and
         never takes more than a bucket holds. An illegal step is scored as the illegal step it is.
      3. THE REQUIRED STATE - executing the plan from the DECLARED initial state lands EXACTLY on the target,
         within the declared step budget. The model's own arithmetic is never read, only the effect of its calls.

    Returns:
        The declared number of items, each with the fixture's answer budget and a three-condition grader.

    Raises:
        RuntimeError: the fixture is undeclared or malformed (`_seat_fixture`), or no non-degenerate solvable task
            could be drawn.
    """
    spec = _seat_fixture("substep_plan",
                         int_fields=("items", "max_tokens", "buckets", "step_budget"))
    rng = random.Random(SEED + 6)

    def make_grader(initial: tuple[tuple[str, int], ...], target: tuple[tuple[str, int], ...],
                    steps: int):
        # THE CLOSURE CARRIES DATA ONLY - two sorted tuples and two ints. The simulator is a GLOBAL (see
        # `_simulate_substep`), because a nested function in here would put a memory address into the fingerprint.
        want = dict(target)

        def g(pred: str) -> tuple[bool, str]:
            reached, detail, final = _simulate_substep(initial, pred, steps)
            if not reached:
                return False, detail
            if dict(final) != want:
                return False, "wrong final state: " + detail
            return True, detail

        return g

    out: list[dict] = []
    for k in range(int(spec["items"])):
        prompt, initial, target, steps, _solution = build_substep_plan(spec, rng)
        out.append({"id": "subplt-" + str(k), "system": NO_COT, "max_tokens": int(spec["max_tokens"]),
                    "user": prompt, "grader": make_grader(initial, target, steps)})
    return out


# ── evidence_decision: read a TABLE of competing candidates, apply a DECLARED rule, state the cost of it ──────
#: A PUBLIC-ANALOGUE fixture for the `deep_analysis` seat (T-313 increment 5). The seat note says what it lacks:
#: "There is no quality reading, because a quality reading needs a public analogue of the act and none exists yet."
#: The act, in the seat's own words: "strategic reasoning over PUBLIC material: market research, technique
#: comparison, benchmark reading". So the material is a table of INVENTED measured candidates and the rule is
#: DECLARED and printed in every prompt - nothing is borrowed and nothing depends on an unstated convention.
#:
#: WHY NOT ONE OF THE FOUR NEIGHBOURS (C21, all four read 2026-11-10): `planning` computes an optimum from PROSE;
#: `plan_quality` adjudicates ONE proposed step as APPROVE/REJECT; `toolcalling` grades a single call; `substep_plan`
#: simulates a plan against a state machine. None holds competing candidates side by side and asks WHICH the rule
#: selects and WHAT IT COSTS. That reading act had no instrument.
#:
#: WHY THE GRADER HAS NO RUBRIC. The gap this closes is "no quality reading", and a quality reading graded by
#: another model would be an opinion wearing a number (D-3277 clause 5). So three fields are graded EXACTLY: the
#: recommendation, the excluded set, and the headroom. `excluded` is graded rather than skipped because a model can
#: reach a right answer by luck while mis-reading the constraint; `headroom` is graded because it forces the
#: TRADE-OFF to be stated instead of implied.
_EVIDENCE_NAMES = ("Argo", "Boreal", "Cinder", "Dovetail", "Ember", "Fathom", "Garnet", "Hollow", "Ivory",
                   "Juniper")


def _rule_select(rows: tuple[tuple[str, int, int, int], ...], cost_cap: int,
                 latency_cap: int) -> tuple[str, tuple[str, ...], int]:
    """Apply the DECLARED rule to a table and return (winner, excluded, headroom). MODULE-LEVEL, on purpose.

    A grader that closed over a nested helper would put `<function ... at 0x...>` into `_grader_identity`, and that
    address changes every process - the fixture would fingerprint differently on every launch and every stored row
    would look stale. A module-level function is a GLOBAL, not a free variable, so nothing about it enters the closure.

    THE RULE, and it is the same for every item because the act must be one act measured twelve times:
        feasible  := cost <= cost_cap AND latency <= latency_cap
        winner    := highest accuracy among feasible; ties -> lower cost, then lower latency
        excluded  := every candidate the rule removes (infeasible OR feasible-but-beaten)
        headroom  := accuracy of the HIGHEST-ACCURACY candidate overall minus the winner's accuracy

    Args:
        rows: (name, accuracy_pct, cost_per_1k, latency_ms) per candidate, as a tuple.
        cost_cap: the declared cost ceiling.
        latency_cap: the declared latency ceiling.

    Returns:
        (winner_name, excluded_names_sorted_tuple, headroom). `headroom` is the accuracy the rule gives up, which
        is zero only when the best candidate is itself feasible - a shape the builder refuses to ship.
    """
    feasible = [r for r in rows if r[2] <= cost_cap and r[3] <= latency_cap]
    if not feasible:
        raise RuntimeError("evidence_decision drew a table with no feasible candidate - an unanswerable item")
    winner = sorted(feasible, key=lambda r: (-r[1], r[2], r[3]))[0]
    best_overall = max(rows, key=lambda r: r[1])
    excluded = tuple(sorted(r[0] for r in rows if r[0] != winner[0]))
    return winner[0], excluded, int(best_overall[1] - winner[1])


def build_evidence_decision(spec: dict, rng: random.Random) -> tuple[str, tuple[tuple[str, int, int, int], ...], str, tuple[str, ...], int]:
    """Build ONE item: a table, the rule's winner, the excluded set, and the headroom the rule costs.

    THE INVARIANT THAT MAKES THIS AN ACT RATHER THAN A SORT: the highest-accuracy candidate is ALWAYS INFEASIBLE,
    so the winner is never simply "the best row" and the headroom is always strictly positive. A table where the
    top candidate is legal measures whether a model can find a maximum; this one measures whether it can obey a
    constraint that costs it something, and say how much. The table is redrawn (bounded) until that holds, and until
    at least one other candidate is infeasible so the excluded set is never a single row.

    Args:
        spec: the declared fixture block (`candidates`, `cost_cap`, `latency_cap`).
        rng: the seeded generator for this item.

    Returns:
        (prompt, rows, winner, excluded, headroom) with `rows` as a tuple so nothing in the grader closure depends on
        draw or insertion order.
    """
    n = int(spec["candidates"])
    cost_cap = int(spec["cost_cap"])
    latency_cap = int(spec["latency_cap"])
    for _ in range(128):  # bounded retries: a degenerate draw is redrawn, never shipped
        names = tuple(rng.sample(_EVIDENCE_NAMES, k=n))
        rows = tuple((name, rng.randint(62, 96), rng.randint(10, 90), rng.randint(90, 400))
                     for name in names)
        accs = [r[1] for r in rows]
        if accs.count(max(accs)) != 1:
            continue                                    # an accuracy tie at the top would make headroom ambiguous
        best = max(rows, key=lambda r: r[1])
        if best[2] <= cost_cap and best[3] <= latency_cap:
            continue                                    # the best row must be INFEASIBLE or the act is a sort
        infeasible = [r for r in rows if r[2] > cost_cap or r[3] > latency_cap]
        if len(infeasible) < 2:
            continue                                    # the excluded set must be more than one row
        feasible = [r for r in rows if r not in infeasible]
        if len(feasible) < 2:
            continue
        ranked = sorted(feasible, key=lambda r: (-r[1], r[2], r[3]))
        if len(ranked) > 1 and ranked[0][1:] == ranked[1][1:]:
            continue                                    # tied on accuracy AND cost AND latency: unbreakable
        # AN ACCURACY TIE AMONG FEASIBLE ROWS IS ALLOWED, where the first draft refused it. The rule is TOTAL -
        # accuracy, then lower cost, then lower latency - so only a tie on ALL THREE keys is a shape no rule can
        # break, and pre-empting the rest made `_rule_select`'s two tie-break keys UNREACHABLE: resolution code
        # that could never run, on a clause printed in every prompt (C19).
        #
        # WHAT THAT FIX DOES NOT BUY, MEASURED (`temp/probe_evdec.py`, 2026-11-10): the cost tie-break BINDS on 0
        # of these 12 items, so no item requires it and a model that ignores it still scores 12/12. It is a NAMED
        # GAP, not a coverage claim: the clause is now reachable but not exercised, and forcing one would mean a
        # second construction path for a secondary clause of an instrument whose whole point is the primary one.
        # The removal changed ZERO items in this cell (the guard never fired on an accepted draw) - it corrects
        # the specification and an unstated bias in the draw, and nothing else.
        winner, excluded, headroom = _rule_select(rows, cost_cap, latency_cap)
        if headroom <= 0:
            continue
        break
    else:
        raise RuntimeError("evidence_decision could not draw a table with an infeasible best row in 128 attempts")

    table = chr(10).join("  " + r[0] + ": accuracy " + str(r[1]) + " pct, cost " + str(r[2])
                         + " per 1k calls, latency " + str(r[3]) + " ms" for r in rows)
    prompt = ("Candidates, measured:" + chr(10) + table + chr(10) + chr(10)
              + "DECISION RULE (apply it exactly; it is the only rule):" + chr(10)
              + "  A candidate is FEASIBLE only if cost <= " + str(cost_cap) + " per 1k calls AND latency <= "
              + str(latency_cap) + " ms." + chr(10)
              + "  The RECOMMENDED candidate is the feasible one with the HIGHEST accuracy; if two are tied, take"
              + " the one with the LOWER cost, then the LOWER latency." + chr(10)
              + "  HEADROOM is the accuracy of the highest-accuracy candidate OVERALL minus the recommended"
              + " candidate's accuracy - the accuracy the rule makes you give up." + chr(10) + chr(10)
              + "Reply with ONLY a JSON object with exactly these keys:"
              + " {\"recommended\": string, \"excluded\": [string], \"headroom\": integer}."
              + " `excluded` lists EVERY candidate OTHER than the recommended one - both the infeasible ones and"
              + " the feasible ones it beat. No prose, no explanation.")
    return prompt, rows, winner, excluded, headroom


def suite_evidence_decision() -> list[dict]:
    """The `deep_analysis` seat's free-analogue fixture: read a table, apply a declared rule, state what it costs.

    WHAT THIS MEASURES THAT NOTHING ON DISK DID (T-313 increment 5). The seat's row read `REACHABILITY_ONLY` and its
    own note said the quality reading did not exist because no public analogue of the act did. Four neighbours were
    read before writing this one (see the block comment): none of them holds COMPETING candidates under several
    metrics and asks which the rule selects and what it costs.

    THREE FIELDS, EACH CLOSING A WAY THE ANSWER CAN BE REACHED WITHOUT DOING THE ACT:
      1. RECOMMENDED - the rule's output. The best-accuracy candidate is ALWAYS INFEASIBLE by construction, so
         naming it is a failure and naming the right one requires obeying the constraint.
      2. EXCLUDED - every candidate the rule removes. A model that reaches the right recommendation while
         mis-reading the constraint still fails here, which is the difference between a lucky answer and an analysis.
      3. HEADROOM - the accuracy given up. Zero would mean the rule cost nothing; by construction it never is.

    Returns:
        The declared number of items, each with the fixture's answer budget and a three-field grader.

    Raises:
        RuntimeError: the fixture is undeclared or malformed (`_seat_fixture`), or no table satisfying the invariant
            could be drawn.
    """
    spec = _seat_fixture("evidence_decision",
                         int_fields=("items", "max_tokens", "candidates", "cost_cap", "latency_cap"))

    def make_grader(winner: str, excluded: tuple[str, ...], headroom: int):
        # THE CLOSURE CARRIES DATA ONLY: a str, a sorted TUPLE and an int. `_rule_select` is a GLOBAL, so no
        # function object and no address can reach `_grader_identity`.
        #
        # WHY A SORTED TUPLE AND NOT THE `frozenset` THIS WAS FIRST WRITTEN AS (MEASURED 2026-11-10, before any
        # fingerprint was taken). `_grader_identity` serialises every closure cell with `default=str`, so a set of
        # strings becomes `str(frozenset({...}))`, whose ITERATION ORDER depends on string hash randomisation and
        # therefore changes between processes. The same bytes then fingerprinted `3f194e2a54fd08be` under
        # PYTHONHASHSEED=1, `a4a1238d9e7e9497` under 99999 and `ed83fa82e20c67a0` under random - every stored row
        # would look stale on every launch and the suite would re-measure itself forever. The set is built INSIDE
        # the grader instead, which is the same division the sibling grader uses (two tuples in, `dict()` out).
        want_excluded = tuple(sorted(excluded))

        def g(pred: str) -> tuple[bool, str]:
            m = re.search(r"\{.*\}", pred or "", re.S)
            if not m:
                return False, "no json object"
            try:
                d = json.loads(m.group(0))
            except Exception:
                return False, "bad json"
            if not isinstance(d, dict):
                return False, "not a json object"
            rec = d.get("recommended", d.get("recommendation", d.get("choice")))
            exc = d.get("excluded", d.get("excluded_by_rule", d.get("excludedByRule")))
            head = d.get("headroom", d.get("accuracy_headroom"))
            if str(rec).strip() != winner:
                return False, "recommended=" + str(rec) + " (want " + winner + ")"
            # A NAME LISTED TWICE IS THE SAME CANDIDATE LISTED TWICE, so the reply is deduplicated before it is
            # compared: this instrument grades the ANALYSIS, and scoring a repeated name would be scoring a format
            # artefact (the BUG-262 class). Duplication is not harmless in the other direction either - it cannot
            # manufacture a pass, because the set is still compared in full against the sorted tuple.
            if not isinstance(exc, list) or tuple(sorted({str(x).strip() for x in exc})) != want_excluded:
                return False, "excluded=" + str(exc)
            if isinstance(head, bool):        # `int(True)` is 1, so a boolean would pass a one-unit headroom
                return False, "headroom is a boolean, not an integer"
            try:
                got_head = int(head)
            except (TypeError, ValueError):
                return False, "headroom missing or not an integer: " + repr(head)
            if got_head != headroom:
                return False, "headroom=" + str(got_head) + " (want " + str(headroom) + ")"
            return True, "recommended " + winner + "; headroom " + str(headroom)

        return g

    rng = random.Random(SEED + 7)
    out: list[dict] = []
    for k in range(int(spec["items"])):
        prompt, _rows, winner, excluded, headroom = build_evidence_decision(spec, rng)
        out.append({"id": "evdec-" + str(k), "system": NO_COT, "max_tokens": int(spec["max_tokens"]),
                    "user": prompt, "grader": make_grader(winner, excluded, headroom)})
    return out


