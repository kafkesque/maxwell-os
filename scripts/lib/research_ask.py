"""research_ask.py — WHEN the research lane must be asked, said in the terms this OS already measures (D-3345).

WHY THIS EXISTS (the class, not the instance). D-3343 declared the lane's three roles and D-3344 declared what a
candidate row means, but neither said WHEN the lane must be asked - so the answer lived in a session's memory. A
standing instrument that fires when someone remembers is occasional research with a schema, and the failure is
silent: the lane stays green while nothing asks it.

THE READER IS NOT BUILT HERE, AND THAT IS THE DECISION. `pipeline/acquisition/gaps.py` (D-3078) already declares
the three classes of thing this OS cannot back:

  discipline_starvation  a discipline whose golden/convergent counts fall short of the declared targets (MEASURED
                         today: 17 rows in the eligible tiers)
  primitive_absence      a query whose top-k retrieval cosine falls below a DECLARED tau (NO PRODUCER - BUG-1300)
  claim_unsupported      stage5_verify.py's fail-closed verdicts (NO PRODUCER - BUG-1299)

and its own docstring states the authority this module consumes: "a gap is only ever a QUESTION here. It authorises
an ask, never a fetch." So this module is the JOIN that sentence was always missing: it turns a gap into a
question, and decides whether that question may be asked NOW. A fourth predicate beside the reader would be a
second home for "the knowledge layer cannot back this" (C12), and on the day the two disagreed nothing would say
which one a decision rested on.

WHAT IT DOES NOT DO. It opens no door socket, fetches nothing, resolves no body and judges nothing. Every refusal it
can print is cheaper than the spend it prevents, which is why the refusals live HERE and not in the brief: a
refusal that costs nothing belongs before the act that costs something.

CARRIED, NEVER RESTATED (C12). The reader's `authority` comes out of the reader's own payload; the spend comes from
`research_access.allowance` (the ONE reader of a door's quota); the store from `research_refs.held_bytes` (the ONE
reader of the bytes the ceiling counts). Nothing in this module re-derives a fact another module already owns.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from scripts.lib import research_access
from scripts.lib.research_doors import doors_in
from scripts.lib.research_refs import held_bytes, settings

ROOT = Path(__file__).resolve().parents[2]
ACQ_CONFIG = ROOT / "config" / "acquisition.yaml"
WRITER = "scripts/lib/research_ask.py"

#: Every key this reader refuses to invent. A block missing one of these is a declaration that cannot be read, and
#: a trigger that guesses its own classes or its own cap is not a trigger (C12/C16).
REQUIRED = (
    "reader",
    "classes",
    "question_templates",
    "per_question_max_briefs",
    "max_asks_per_reading",
    "unmeasured_authorises",
    "ceiling_behaviour",
    "boundary",
)

#: The three states a plan row can carry. "fire" is the only one that spends anything, and it is spelled out here so
#: a caller cannot compare against a string it half-remembers.
FIRE = "fire"
CAPPED = "capped"
UNMEASURED = "unmeasured"
UNTRANSLATED = "untranslated"


def knobs(path: Path | None = None) -> dict[str, Any]:
    """The declared `research_ref.ask` block, REFUSED rather than defaulted when a key is absent (C12/C16).

    `path` exists so a control can drive this reader against a FIXTURE declaration: the refusal it has to prove is
    the one that fires on a block missing a key, and that block cannot live in the repository's own config.
    """
    document = yaml.safe_load((path or ACQ_CONFIG).read_text(encoding="utf-8")) or {}
    block = (document.get("research_ref") or {}).get("ask")
    if not isinstance(block, dict):
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): config/acquisition.yaml#research_ref.ask is not declared - "
                         "a trigger whose classes and cap are code defaults is a trigger nobody can re-judge (C12)")
    missing = [key for key in REQUIRED if key not in block]
    if missing:
        raise SystemExit("FAIL-CLOSED (" + WRITER + "): research_ref.ask declares no " + ", ".join(missing)
                         + " - the ask reader will not invent " + ("them" if len(missing) > 1 else "it"))
    return block


def normalise(question: str) -> str:
    """A question's OWN words, collapsed: the key the once-per-question cap is measured on.

    The cap is deliberately NOT keyed on `research_ref.question_slug`: a slug is bounded at 40 characters for use in
    an id, so two different long questions would share a prefix and silently share one allowance.
    """
    return " ".join(str(question or "").lower().split())


def gap_reading(limit: int | None = None) -> dict[str, Any]:
    """The reader's own payload, imported LAZILY so a caller that only needs the declarations pays nothing.

    The import is inside the function on purpose: `pipeline.acquisition.config` reads the acquisition config and
    builds the pen paths, which this module must not force on `--selftest` or on a caller asking about the cap.

    `limit` is threaded straight to the reader, which caps its answer at `gaps.max_gaps_per_run` by default - the
    ACQUIRER's per-run budget. Reusing it here is right (one home for "how many gaps one act may act on") but it must
    never be INVISIBLE: the reader reports `counts.total`, `counts.returned` and the un-offered remainder in `owed`,
    and `plan()` carries all three. A reading that shows the worst five gaps and hides the other twelve is
    indistinguishable from a world with five gaps.
    """
    from pipeline.acquisition import config as acq_config
    from pipeline.acquisition import gaps

    return gaps.read_all(acq_config.load_config(), limit)


def question_of(gap: dict[str, Any], block: dict[str, Any] | None = None) -> dict[str, str]:
    """A gap as a QUESTION, or `{}` when the declarations do not translate its class.

    An untranslated class returns `{}` and never a guess: searching for a gap_id would ask the doors a string no
    author wrote, and the empty answer that followed would be read as "the world has nothing on this".
    """
    knobs_block = block if block is not None else knobs()
    klass = str(gap.get("class") or "")
    if klass not in [str(item) for item in knobs_block["classes"]]:
        return {}
    template = str((knobs_block["question_templates"] or {}).get(klass) or "")
    if not template:
        return {}
    question = template
    for field, value in gap.items():
        if not isinstance(value, (str, int, float)):
            continue
        question = question.replace("{" + field + "}", str(value))
    question = " ".join(question.split())
    if "{" in question or "}" in question or not question:
        return {}
    return {"class": klass, "question": question, "gap_id": str(gap.get("gap_id") or ""),
            "source": str(gap.get("source") or "")}


def asked_before(question: str, runs: list[dict[str, Any]]) -> tuple[int, int]:
    """`(briefs already asked for this question, runs that carry no question at all)`.

    The second number exists because ABSENT IS NOT ZERO (D-2957) in the other direction too: a runs row with no
    `question` cannot be attributed to any question, so counting it as zero would quietly hand a question an extra
    allowance. It is reported instead of assumed.
    """
    key = normalise(question)
    matches = 0
    unnamed = 0
    for row in runs:
        other = normalise(str(row.get("question") or ""))
        if not other:
            unnamed += 1
            continue
        if other == key:
            matches += 1
    return matches, unnamed


def store_room() -> dict[str, Any]:
    """The store's headroom in the units the ceiling is DECLARED in: BODY bytes and refs (never `du`).

    MEASURED 2026-11-06 and worth knowing before anyone reconciles the two readings: `du -sh research/refs` reports
    ~21 MB while `held_bytes()` reports 20.3 MB, because `du` counts each ref's `extract.txt` and `meta.json` as
    well and `max_body_bytes` counts bodies. The ceiling's own reader is the one used here; a pruner reconciled
    against `du` would drop bodies it did not need to drop.
    """
    block = settings()
    sizes = held_bytes()
    used = sum(sizes.values())
    ceiling = int(block["max_body_bytes"])
    return {
        "refs_with_body": len(sizes),
        "max_refs": int(block["max_refs"]),
        "body_bytes": used,
        "max_body_bytes": ceiling,
        "headroom_bytes": max(0, ceiling - used),
        "over_ceiling": used >= ceiling or len(sizes) >= int(block["max_refs"]),
    }


def spend_room(lanes: list[str], moment: Any) -> dict[str, Any]:
    """Per METERED door of the given lanes: what is spent, what is left, and whether it may be asked.

    A door that declares no quota is unmetered by design (D-3341: the keyed door is metered, a courtesy door is not)
    and is not listed - listing it with a limit of 0 would read as "exhausted" to anyone scanning the output.
    """
    doors: dict[str, Any] = {}
    askable = 0
    for lane in lanes:
        for name, door in doors_in(lane):
            quota = research_access.quota_of(door)
            if quota is None:
                continue
            allowed, used, limit, why_not = research_access.allowance(name, door, moment)
            doors[str(name)] = {"lane": lane, "used": used, "limit": limit, "allowed": allowed,
                                "unit": quota["unit"], "period": quota["period"], "why_not": why_not}
        if doors_in(lane):
            askable += 1
    blocked = [name for name, row in doors.items() if not row["allowed"]]
    return {
        "metered": doors,
        "spent_doors": blocked,
        #: A lane is askable when it declares at least one queryable door; an exhausted METERED door inside that lane
        #: degrades the lane, it does not forbid it - the papers/code/registry/discourse doors are unmetered and a
        #: brief that refused because Brave's month was spent would trade four lawful lanes for none.
        "lanes_with_doors": askable,
        "any_door_can_be_asked": askable > 0,
    }


def plan(*, runs: list[dict[str, Any]] | None = None, lanes: list[str] | None = None,
         moment: Any = None, reading: dict[str, Any] | None = None,
         limit: int | None = None) -> dict[str, Any]:
    """The ask decision: one row per gap, plus the spend, the store and the boundary it carries.

    `runs` and `reading` are injectable so a control can drive this reader against a fixture instead of the live
    ledgers; the live defaults are the run ledger named by `research_ref.brief.runs` and `gap_reading()`.
    """
    from datetime import UTC, datetime

    block = knobs()
    width = int(limit if limit is not None else block["max_asks_per_reading"])
    payload = reading if reading is not None else gap_reading(width)
    run_rows = runs if runs is not None else _runs_rows()
    when = moment or datetime.now(UTC)
    walk = lanes if lanes is not None else [str(lane) for lane in (settings().get("brief") or {})["lanes"]]

    states = {str(name): str((row or {}).get("state") or "UNKNOWN")
              for name, row in (payload.get("reading") or {}).items()}
    gathered = {str(name): int((row or {}).get("rows") or 0) for name, row in (payload.get("reading") or {}).items()}
    counts = payload.get("counts") or {}
    owed = len(payload.get("owed") or [])
    notes: list[str] = []
    if owed:
        notes.append(str(owed) + " further gap(s) were NOT offered by the reader: `gaps.max_gaps_per_run` caps one "
                     "act at " + str(counts.get("returned")) + " of " + str(counts.get("total")) + " - the five "
                     "worst starved disciplines are asked about first and the remainder is named here, never "
                     "silently dropped. `--limit` widens this reading; nothing widens it by itself.")

    asks: list[dict[str, Any]] = []
    for gap in payload.get("gaps") or []:
        klass = str(gap.get("class") or "")
        translated = question_of(gap, block)
        if not translated:
            asks.append({"gap_id": str(gap.get("gap_id") or ""), "class": klass, "state": UNTRANSLATED,
                         "why": "no declared translation for class " + repr(klass) + " - an untranslated class is "
                                "not an askable one"})
            continue
        if states.get(klass, "UNKNOWN") != "MEASURED":
            asks.append({**translated, "state": UNMEASURED,
                         "why": "class " + klass + " is " + states.get(klass, "UNKNOWN") + " and "
                                + str(block["unmeasured_authorises"]) + " is authorised by an unmeasured class"})
            continue
        asked, unnamed = asked_before(translated["question"], run_rows)
        cap = int(block["per_question_max_briefs"])
        if asked >= cap:
            asks.append({**translated, "state": CAPPED, "asked": asked, "cap": cap,
                         "why": str(asked) + " brief(s) already asked for this question of " + str(cap)
                                + " allowed - a question is asked ONCE; a second brief needs a new question or a "
                                  "decision that raises the cap"})
            continue
        asks.append({**translated, "state": FIRE, "asked": asked, "cap": cap, "unnamed_runs": unnamed,
                     "why": "the reader measured this class as MEASURED and the question is unasked"})

    return {
        "schema_version": "1.0",
        "gen_model": "none-deterministic",
        "act": "ask_reader",
        #: CARRIED, NEVER RESTATED (C12): the reader reports the authority its own payload claims.
        "authority": str(payload.get("authority") or ""),
        "reader": str(block["reader"]),
        "classes": {name: {"state": states.get(name, "UNKNOWN"), "rows": gathered.get(name, 0)}
                    for name in [str(item) for item in block["classes"]]},
        "asks": asks,
        "fireable": sum(1 for row in asks if row["state"] == FIRE),
        "gaps": {"offered": int(counts.get("total") or len(asks)), "returned": int(counts.get("returned")
                 if counts.get("returned") is not None else len(asks)), "not_offered": owed},
        "notes": notes,
        "spend": spend_room(walk, when),
        "store": store_room(),
        "lanes": walk,
        "boundary": dict(block["boundary"]),
    }


def resolve_top_for(record: dict[str, Any]) -> int | None:
    """What to resolve when a gap-fired brief runs here and now: `None` = unset (the brief's declared default).

    The store's ceiling is a BUDGET (C12) and the ask is the only place that can see it before the brief spends, so a
    full store turns the ask into ENUMERATION ONLY rather than into a refusal: the question is still asked, the
    ledger still gets its rows, and not one byte is added. `0` is a real value to `brief()` - the resolve loop breaks
    before the first fetch - so this returns 0 and never "false".
    """
    store = record.get("store") or {}
    if not store.get("over_ceiling"):
        return None
    return int((knobs()["ceiling_behaviour"] or {}).get("resolve_top") or 0)


def _runs_rows() -> list[dict[str, Any]]:
    """The brief-run ledger, read as rows; an unreadable line REFUSES the plan (C16 - a corrupt cap is no cap)."""
    import json

    knobs_block = settings().get("brief") or {}
    path = ROOT / str(knobs_block.get("runs") or "")
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as error:
            raise SystemExit("FAIL-CLOSED (" + WRITER + "): " + str(path.name) + " line " + str(number)
                             + " is not JSON - the once-per-question cap cannot be measured over a ledger it "
                               "cannot read (C16)") from error
    return rows
