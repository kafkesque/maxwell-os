"""THE BURN MEASUREMENT LAYER — windows, rates, the rate ladder and the runway projection (BUG-1347/T-221).

WHY THIS MODULE EXISTS, AND WHY IT IS SEPARATE FROM `delegation_economy`. The burn reading grew a RATE LADDER
(BUG-1347: a runway is spendable / rate, and a day-average lags a rising rate, so the projection is taken from the
highest rate any declared window measured). That addition took `pipeline/delegation_economy.py` from 90,255 to
107,721 characters — past the 100,000-char cap the deep-tier reviewer can be handed — which does not make the code
wrong, it makes the module UNREVIEWABLE, and an unreviewable module cannot be committed (check_r5_verdicts.py). The
seam is the one this code already drew: how a rate and a runway are MEASURED lives here; how they are JUDGED
(`burn_state`, the exit codes) and how they are PRINTED (`_report_burn`, `_report_ladder`) stay in
`delegation_economy.py`.

ONE HOME, NOT TWO. Every function here was moved VERBATIM and is re-imported by the module it came from, so the
names resolve exactly where they resolved before and no caller or control changed. The acceptance test for the move
is that `--burn` prints the same reading and that the module's own controls still pass; a move that changed
behaviour would be a defect, not a refactor.

`split_window` came along because `burn_window` is its only caller inside the measurement layer and "undated is never
silently dropped" (D-2957) is the rule the whole window arithmetic rests on — leaving half of that rule in each file
would be two homes for a rule that must not fork.
"""
from __future__ import annotations

import datetime
import time
from typing import Any

BURN_LADDER_KEY = "rate_windows_hours"


def window_since(days: int, now: float | None = None, unit: str = "rolling") -> float:
    """The epoch a window opens at.

    `now` is injectable so a control's answer is known, not clock-dependent. `unit` decides WHERE a
    window opens: "rolling" = `days` back from now; "calendar_month" = the first instant of the CURRENT
    calendar month. A MONTHLY budget is a calendar-month budget (owner word 2026-11-01: cloud ceiling
    $50/month), and a calendar-month window must RESET on the 1st rather than carry last month's spend —
    a flat ceiling above historical spend is the D-3101 defect this window exists to avoid.
    """
    n = time.time() if now is None else now
    if unit == "calendar_month":
        d = datetime.datetime.fromtimestamp(n)
        return datetime.datetime(d.year, d.month, 1).timestamp()
    return n - float(days) * 86400.0


def split_window(rows: list[dict[str, Any]], days: float,
                 now: float | None = None, unit: str = "rolling") -> tuple[list[dict[str, Any]], int]:
    """(rows inside the window, count of UNDATED rows). An undated row is never silently dropped.

    It stays in the lifetime total, it is REPORTED as undated, and it is excluded from the window —
    because a row that cannot be dated cannot be claimed inside a period (D-2957: absent is not zero).
    """
    since = window_since(days, now, unit)
    inside: list[dict[str, Any]] = []
    undated = 0
    for row in rows:
        at = row.get("at")
        if at is None:
            undated += 1
        elif float(at) >= since:
            inside.append(row)
    return inside, undated


def burn_window(rows: list[dict[str, Any]], window_hours: float,
                now: float | None = None) -> dict[str, Any]:
    """The rows inside the window, their cost, and the two spans a rate can be taken over.

    TWO SPANS, BECAUSE THEY ANSWER DIFFERENT QUESTIONS. `active_hours` is first-row -> last-row: the span the
    work actually occupied. `elapsed_hours` is first-row -> now: the same span plus whatever idle time
    followed. A projection down the ELAPSED rate is optimistic by exactly the idle time, and an optimistic
    runway is the one error this reading exists to prevent — so the rate PROJECTS from the active span and
    the elapsed one is printed beside it (D-3273: name what the number measured).

    The window arithmetic is `split_window`'s, not a second copy of it: one home for "undated is never
    silently dropped" (D-2957).
    """
    clock = time.time() if now is None else now
    inside, undated = split_window(rows, float(window_hours) / 24.0, clock)
    cost, cost_rows, cost_unknown, calls = 0.0, 0, 0, 0
    stamps: list[float] = []
    by_session: dict[str, dict[str, float]] = {}
    by_model: dict[str, dict[str, float]] = {}
    for row in inside:
        calls += 1
        value = row.get("cost")
        # WHICH MODEL (BUG-1338): the ledger's own `model` column, counted for EVERY row — a model's call share
        # is a fact about the bill even when its cost is unknown, and dropping those rows would make an
        # expensive-but-unpriced model look cheap. A row with no model name is grouped under a NAMED absence,
        # never dropped (D-2957) — the same discipline as `by_session`.
        model_bucket = by_model.setdefault(str(row.get("model") or "(no model recorded)"),
                                           {"calls": 0, "input": 0, "cache_read": 0, "output": 0,
                                            "cost_usd": 0.0, "cost_rows": 0})
        model_bucket["calls"] += 1
        model_bucket["input"] += int(row.get("input") or 0)
        model_bucket["cache_read"] += int(row.get("cache_read") or 0)
        model_bucket["output"] += int(row.get("output") or 0)
        if value is None:
            cost_unknown += 1
        else:
            cost += float(value)
            cost_rows += 1
            model_bucket["cost_usd"] += float(value)
            model_bucket["cost_rows"] += 1
            # WHICH SITTING: the ledger's own column, never inferred from the model name. A row with no session
            # is grouped under a named absence rather than dropped (D-2957).
            bucket = by_session.setdefault(str(row.get("session") or "(no session recorded)"),
                                           {"cost_usd": 0.0, "calls": 0})
            bucket["cost_usd"] += float(value)
            bucket["calls"] += 1
        stamps.append(float(row["at"]))
    first = min(stamps) if stamps else None
    last = max(stamps) if stamps else None
    return {"calls": calls, "cost_usd": cost, "cost_rows": cost_rows, "cost_unknown": cost_unknown,
            "undated": undated, "first_at": first, "last_at": last,
            "by_model": sorted(by_model.items(), key=lambda kv: -kv[1]["cost_usd"]),
            "active_hours": (last - first) / 3600.0 if first is not None and last is not None else None,
            "elapsed_hours": (clock - first) / 3600.0 if first is not None else None,
            "by_session": sorted(by_session.items(), key=lambda kv: -kv[1]["cost_usd"])}


def burn_reading(inner: dict[str, Any], capacity: dict[str, Any], block: dict[str, Any],
                 now: float | None = None) -> dict[str, Any]:
    """The rate, the runway, and WHY each is absent when it is absent — PURE, so a control is exact.

    The three quantities are never collapsed: a RATE (estimated, from the ledger), a CAPACITY (measured, from
    the provider, stale by construction) and a RUNWAY (their ratio, inheriting both weaknesses).
    """
    clock = time.time() if now is None else now
    rate: float | None = None
    why_no_rate = ""
    if inner["cost_unknown"] and not inner["cost_rows"]:
        why_no_rate = (f"{inner['cost_unknown']} row(s) in the window carry no cost — an unrecorded cost is "
                       f"UNKNOWN, never zero (D-2957)")
    elif inner["calls"] < int(block["min_rows_in_window"]):
        why_no_rate = (f"{inner['calls']} dated row(s) in the {block['window_hours']:g}h window < the declared "
                       f"floor of {block['min_rows_in_window']:g} — one point is a level, not a slope")
    elif not inner["active_hours"]:
        why_no_rate = ("every row in the window sits on the same second, so the span is zero — a rate taken "
                       "over no time would be an invention, not a measurement")
    else:
        rate = inner["cost_usd"] / float(inner["active_hours"])
    runway: float | None = None
    if rate:
        runway = float(capacity["spendable"]) / rate
    return {"rate_usd_per_hour": rate, "runway_hours": runway, "why_no_rate": why_no_rate,
            "active_hours": inner["active_hours"], "elapsed_hours": inner["elapsed_hours"],
            "as_of": clock}


def burn_ladder_windows(block: dict[str, Any]) -> tuple[float, ...]:
    """The DECLARED rate ladder, VALIDATED — fail-closed three ways, and the DAY window must be a member.

    WHY THE DAY WINDOW MUST BE A MEMBER. `window_hours` is the reading this block was written for and the number
    every historical receipt quotes; `rate_windows_hours` is the ladder the runway is now projected from. Were the
    day window allowed to sit outside the ladder, "the day reading" and "the highest measured rate" would be two
    populations of windows and the one place they must agree — which span the day IS — would be unchecked. That is
    a membership test, not a preference (BUG-1347).

    WHY AN EMPTY OR MALFORMED LADDER IS FATAL. An empty ladder measures nothing and would arrive downstream as
    UNMEASURED, i.e. as a legitimate state, when the truth is that the declaration is broken (C16). A window of
    zero or less is refused for the reason the single-window reader already refuses a zero span: a rate over no
    time is an invention, never a measurement.
    """
    raw = block[BURN_LADDER_KEY]      # DIRECT INDEX: a code default here would be a ladder nobody declared (D-2982)
    if not isinstance(raw, (list, tuple)) or not raw:
        raise SystemExit(f"FATAL: burn.{BURN_LADDER_KEY} must be a NON-EMPTY list of window lengths in hours — an "
                         f"empty ladder measures nothing and would read as UNMEASURED rather than as broken (C16)")
    try:
        windows = tuple(float(w) for w in raw)
    except (TypeError, ValueError) as exc:
        raise SystemExit(f"FATAL: burn.{BURN_LADDER_KEY} carries a non-numeric window ({exc}) — every member is an "
                         f"hour count or the ladder is not a ladder (C16)") from exc
    if any(window <= 0 for window in windows):
        raise SystemExit(f"FATAL: burn.{BURN_LADDER_KEY} carries a window of zero or less ({list(windows)}) — a rate "
                         f"over no time is an invention, never a measurement")
    if len(set(windows)) != len(windows):
        raise SystemExit(f"FATAL: burn.{BURN_LADDER_KEY} names the same window twice ({list(windows)}) — one span "
                         f"appearing twice would be counted twice in the reading and mean nothing twice over")
    day = float(block["window_hours"])
    if day not in windows:
        raise SystemExit(f"FATAL: burn.window_hours ({day:g}) is not a member of burn.{BURN_LADDER_KEY} "
                         f"({list(windows)}) — the DAY reading and the ladder would then disagree about which span "
                         f"the day is (BUG-1347)")
    return windows


def burn_rate_ladder(rows: list[dict[str, Any]], block: dict[str, Any],
                     now: float | None = None) -> list[dict[str, Any]]:
    """THE SAME SLOPE OVER EVERY DECLARED WINDOW, each with its own eligibility — PURE (BUG-1347).

    WHY A LADDER AT ALL. A runway is spendable / rate, and the rate is a SLOPE over a span, so the span is a CHOICE —
    and a day-average LAGS whenever the rate rises. MEASURED 2026-11-07 on one ledger, one night: the 24 h window
    read 0.0892 USD/h while the 12 h read 0.1433 and the provider's balance delta read 0.1368. The runway the owner
    reads to decide a top-up therefore overstated the hours left by ~53 %, and it overstated them in the one
    direction a money instrument may not err in.

    WHY NOT ONE BETTER WINDOW. Replacing 24 h with 12 h is the same defect with a shorter span: the choice would be
    invisible in the reading and unreviewable after the fact. So EVERY declared window is measured, each one is
    printed, and the projection rule (in `burn_ladder_reading`) is stated once instead of being implied by whichever
    span happened to be declared.

    WHAT THIS DOES NOT DO. No averaging, weighting or smoothing: each window is an independent estimate of one
    quantity, and an average of them would invent a span nobody declared and nobody could check. Each row carries
    the three quantities that make its rate reviewable — rows, cost, ACTIVE span — plus a reason when it has none.
    """
    clock = time.time() if now is None else now
    floor = float(block["ladder_min_rows"])
    out: list[dict[str, Any]] = []
    for window in burn_ladder_windows(block):
        inner = burn_window(rows, window, clock)
        rate: float | None = None
        why = ""
        if inner["cost_unknown"] and not inner["cost_rows"]:
            why = (f"{inner['cost_unknown']} row(s) carry no cost — an unrecorded cost is UNKNOWN, never zero "
                   f"(D-2957)")
        elif inner["calls"] < floor:
            why = (f"{inner['calls']} dated row(s) < the declared ladder floor of {floor:g} — too few to tell a "
                   f"burst from a regime")
        elif not inner["active_hours"]:
            why = "every row sits on the same second — a rate over no time is an invention, not a measurement"
        else:
            rate = inner["cost_usd"] / float(inner["active_hours"])
        out.append({"window_hours": float(window), "calls": inner["calls"], "cost_rows": inner["cost_rows"],
                    "cost_unknown": inner["cost_unknown"], "cost_usd": inner["cost_usd"],
                    "active_hours": inner["active_hours"], "elapsed_hours": inner["elapsed_hours"],
                    "rate_usd_per_hour": rate, "why_no_rate": why})
    return out


def burn_ladder_reading(rows: list[dict[str, Any]], inner: dict[str, Any], capacity: dict[str, Any],
                        block: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    """THE READING THE OWNER READS: DAY rate kept, RUNWAY projected from the HIGHEST measured rate (BUG-1347).

    WHY THE HIGHEST, AND WHY THAT IS NOT A PREFERENCE. A runway PROJECTS an expenditure, and a projection that
    understates the rate understates nothing but the danger. The error is asymmetric, so the conservative direction
    is the only one a money instrument may take (D-3273). The rule is therefore not "the best window" but "the most
    expensive rate any declared window measured" — the one that, if it holds, empties the account soonest.

    ONE READING, NOT TWO. `rate_usd_per_hour` IS the projected rate and `rate_window_hours` NAMES the window that
    produced it, so the state, the horizon and the printed line all read the same quantity — and the SPAN is taken
    from that same window, because a rate from one span printed beside the active hours of another is the exact
    shape this instrument exists to refuse. The DAY rate is carried beside it as `day_rate_usd_per_hour` precisely
    because it is NOT the projection.

    WHEN NOTHING QUALIFIES the reading is UNMEASURED and names every window's own refusal — never zero, and never
    the day rate by default: a fallback here would be the silent single-window instrument this function replaces.
    """
    clock = time.time() if now is None else now
    ladder = burn_rate_ladder(rows, block, clock)
    reading = burn_reading(inner, capacity, block, clock)
    reading["ladder"] = ladder
    day = next((w for w in ladder if float(w["window_hours"]) == float(block["window_hours"])), None)
    reading["day_rate_usd_per_hour"] = day["rate_usd_per_hour"] if day else None
    reading["day_runway_hours"] = (float(capacity["spendable"]) / float(day["rate_usd_per_hour"])
                                   if day is not None and day["rate_usd_per_hour"] else None)
    eligible = [w for w in ladder if w["rate_usd_per_hour"] is not None]
    if not eligible:
        #: The projection is CLEARED, not left holding the day window's rate: `burn_reading` fills that field from the
        #: day aggregate under its own (looser) floor, and a projection nobody could take must not survive as one.
        reading["rate_window_hours"] = None
        reading["rate_usd_per_hour"] = None
        reading["runway_hours"] = None
        reading["why_no_rate"] = ("no window in the declared ladder qualified: "
                                  + "; ".join(f"{w['window_hours']:g}h — {w['why_no_rate']}" for w in ladder))
        return reading
    hot = max(eligible, key=lambda w: float(w["rate_usd_per_hour"]))
    reading["rate_window_hours"] = float(hot["window_hours"])
    reading["rate_usd_per_hour"] = float(hot["rate_usd_per_hour"])
    reading["runway_hours"] = (float(capacity["spendable"]) / float(hot["rate_usd_per_hour"])
                               if hot["rate_usd_per_hour"] else None)
    reading["active_hours"] = hot["active_hours"]
    reading["elapsed_hours"] = hot["elapsed_hours"]
    reading["why_no_rate"] = ""
    return reading
