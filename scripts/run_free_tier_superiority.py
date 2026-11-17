#!/usr/bin/env python3
"""run_free_tier_superiority.py - ONE PAIRED SITTING: a LOCAL baseline and a FREE rung, on the same items, in one day.

WHAT THIS EXISTS FOR (D-3434). The owner's word admits a free tier into C3 only when it is "proven to be faster/
better than local llms". `scripts/check_free_tier_superiority.py` is the READER of that licence: it can only
REFUSE a claim it cannot resolve, and until this file existed NOTHING could produce the rows a claim resolves
against. `tools/model_eval_suite.py` hard-codes the LOCAL engine (URL 127.0.0.1:11435, bearer sk-maxwell-local),
so every stored cell in `governance/model_eval_checkpoint.jsonl` is a local reading - the witness had one hand.
This is the second hand, and it is deliberately the SMALLEST one that can make a superiority claim decidable.

THE FOUR PROPERTIES THAT MAKE A PAIRING A PROOF RATHER THAN A RESEMBLANCE:

1. THE SAME INSTRUMENT. `ifp` (the instrument fingerprint: items + graders + per-item budget) is IMPORTED from
   `model_eval_suite._instrument_fp`, never re-derived here. A second derivation of the same digest would be a
   second home (C21), and two firms of the same number is how a measurement silently stops being one.
2. THE SAME DENOMINATOR. Both halves sit the SAME item list, built once from `SUITES[fixture]()` in this process.
   The reader refuses two different rulers (`fault (v)`), so the door must not create them: an item the rung could
   not answer is recorded as `na` with its HTTP class, NEVER as a wrong answer (a 429 is a cap, not a mistake).
3. THE SAME DAY. The licence's `faster` limb says "same host, same day", and MEASURED 2026-11-11 the witness had
   NO timestamp on any of its 1,518 rows - so that condition was DECLARED but UNRECORDABLE, i.e. unenforceable
   (D-3273: the instrument may claim only what it measured). Every row this door writes carries `measured_utc`,
   and the reader now REFUSES a PROVEN cell whose two halves are not on one date. The host is not recorded
   because it cannot differ: both halves are measured by this one process, so a re-run on another machine
   re-measures both.
4. NOTHING PROPRIETARY LEAVES THE BOX. C3 outranks C1, so the door may only sit a fixture DECLARED under
   `config/eval_integrity.yaml#seat_fixtures` - the PUBLIC-ANALOGUE family whose every name, figure and place is
   INVENTED (`tools/eval_seat_fixtures.py`). Any other suite is REFUSED BY NAME, including a frozen eval-set and
   every suite built from book text.

WHAT IT DELIBERATELY DOES NOT DO. It does not write `superiority: PROVEN` (that is a routing change and belongs
to a decision, not to a measuring instrument), it does not retry a verdict class (a 429/401/402 already answered -
`cloud_route_health.RETRYABLE_CLASSES` is the ONE home for that rule), and it does not read the keychain: the
reveal is GUI-gated on this host (BUG-1351), so a door that depended on it would be a door that never opens.
Credentials are resolved through `vault_sync.carrier_for` - the ONE home for "which carrier wins" - whose
precedence is the environment, then the durable `~/.zshrc` carrier, each REPORTED by fingerprint and never merged.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
# A FLAT SIBLING IMPORT for `tools/`, deliberately (BUG-875): `tools` is a NAMESPACE package with no __init__.py,
# so `from tools.eval_grading import ...` can be CAPTURED by any regular package of that name earlier on
# sys.path and would read healthy-looking wrong functions.
_TOOLS = str(ROOT / "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)

import yaml  # noqa: E402
from eval_grading import CKPT, _append_jsonl  # noqa: E402
from eval_suites import SUITES  # noqa: E402
from model_eval_suite import (  # noqa: E402
    _cell_status,
    _gen_cfg_fp,
    _instrument_fp,
    call_ex,
)

from scripts.check_free_tier_superiority import (  # noqa: E402
    cell_rows,
    free_tiers,
    median_secs,
    score,
)
from scripts.cloud_route_health import (  # noqa: E402
    CLASS_ERROR,
    CLASS_OK,
    classify,
    headers_for,
    response_fault,
)
from scripts.vault_sync import carrier_for, fingerprint, is_placeholder, read_zshrc  # noqa: E402

WRITER = "scripts/run_free_tier_superiority.py"
SURFACE_REL = "config/escalation_policy.yaml"
INTEGRITY_REL = "config/eval_integrity.yaml"
LADDER_KEY = "free_cloud_ladder"
LICENCE_KEY = "superiority_licence"
SEAT_FIXTURES_KEY = "seat_fixtures"
PROBE_KEY = "probe"

EXIT_OK = 0
EXIT_FAULTS = 1
EXIT_UNREADABLE = 2

#: R7: every generation script in this tree samples at 0.0. A temperature is not a tuning knob here, it is the
#: condition under which two readings can be compared at all.
TEMPERATURE = 0.0
HTTP_OK_FLOOR = 200
HTTP_OK_CEIL = 300
FINISH_LENGTH = "length"
#: BUG-1114: an answer cut off by the ceiling is a measurement never taken. The ONE retry doubles the budget for
#: THAT ITEM, exactly as `model_eval_suite.call_with_escalation` does for the local half - so both halves of a
#: sitting are treated identically and the declared per-item budget in `ifp` stays the fixed budget.
TRUNCATION_RETRY_FACTOR = 2
MAX_ATTEMPTS = 2

#: The row shape the LOOP and the GATE both read. This door ADDS fields (measured_utc, provider, carrier,
#: http_class) and may never OMIT one: a row that is a subset of the harness row would be pooled by `_row_key`
#: and then priced by the reader with a hole in it. Asserted by `assert_row_shape` before every write.
SESSION_KEY = "session"
#: BUG-1562: A DAY IS COARSER THAN A SITTING. `measured_utc` names the day, and one day can hold two sittings -
#: MEASURED 2026-11-16: the rung has 24 rows on summarisation_fidelity of which 8 are `na` (the pre-TokenWindow
#: contended run) beside a complete 12/12 one, so the rung prices 16 gradable items against the baseline's 24 and
#: the reader's (v) refuses a TRUE claim. The remedy is a selector one grain below the day: `session` is stamped
#: ONCE per sitting, so a cell can name the run it means.
#: AND THERE IS NO GRACE WINDOW, deliberately: a dated exemption was written first and DELETED, because the clock
#: this file stamps with is UTC and a local date boundary let EVERY row through (MEASURED: a row at
#: 2026-11-16T23:46Z counted as "legacy" against a 2026-11-17 local cutoff). `assert_row_shape` governs the rows
#: THIS door writes - it has never been a validator for the witness's older families, which lack `attempts`,
#: `paced_wait_s` and `cfg_fp` too - so an absolute rule costs nothing and a date would rot.
CORE_ROW_KEYS = ("model", "suite", "id", "ok", "detail", "secs", "err", "ctx_tokens", "stab_key", "pred",
                 "finish_reason", "budget_tokens", "completion_tokens", "prompt_tokens", "attempts", "cfg_fp",
                 "ifp")


class Refusal(RuntimeError):
    """A condition under which NO measurement may be taken or claimed. Loud, named, and never a silent 0.

    Raised rather than returned because every caller in this file must DECIDE what to do about it - and the one
    decision that is never available is "record something anyway". A refused sitting leaves the store untouched.
    """


def surface(rel: str = SURFACE_REL, path: Path | None = None) -> dict[str, Any]:
    """Read one declared surface, fail-closed.

    Args:
        rel: the surface's repo-relative path, used for the error message.
        path: an explicit path (the controls drive invented surfaces through here).

    Returns:
        The parsed mapping.

    Raises:
        Refusal: the surface is absent, unparseable, or not a mapping.
    """
    target = path or (ROOT / rel)
    if not target.is_file():
        raise Refusal("FATAL (" + WRITER + "): " + rel + " is ABSENT - it is the declared home of this policy")
    try:
        doc = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise Refusal("FATAL (" + WRITER + "): " + rel + " does not parse: " + str(exc)[:160]) from exc
    if not isinstance(doc, dict):
        raise Refusal("FATAL (" + WRITER + "): " + rel + " is a " + type(doc).__name__ + ", not a mapping")
    return doc


def permitted_fixtures(integrity: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The fixtures this door may sit: the DECLARED PUBLIC-ANALOGUE seat family, keyed by SUITE name.

    C3 is the reason this is a whitelist and not a blacklist. A blacklist would admit every suite nobody had
    thought to forbid yet, and the suites that matter - the frozen eval-sets, anything built from book text - are
    exactly the ones that must never leave the machine. The declaration carries `suite:`, because one seat can
    own a fixture whose suite name differs from the key it is filed under.

    Args:
        integrity: the parsed `config/eval_integrity.yaml`.

    Returns:
        suite name -> the fixture's declared block.

    Raises:
        Refusal: the block is undeclared or empty, so the door would have no lawful subject at all.
    """
    block = integrity.get(SEAT_FIXTURES_KEY)
    if not isinstance(block, dict) or not block:
        raise Refusal("FATAL (" + WRITER + "): " + INTEGRITY_REL + "#" + SEAT_FIXTURES_KEY + " is ABSENT or "
                      "empty - with no declared seat fixture there is no material this door may lawfully send")
    out: dict[str, dict[str, Any]] = {}
    for key, spec in block.items():
        if not isinstance(spec, dict):
            raise Refusal("FATAL (" + WRITER + "): seat fixture '" + str(key) + "' is not a mapping")
        suite = str(spec.get("suite") or key)
        out[suite] = spec
    return out


def resolve_rung(ladder: dict[str, Any], rung_id: str) -> dict[str, Any]:
    """Return the DECLARED free rung with this id, or refuse by name.

    `free_tiers` is IMPORTED from the reader rather than re-implemented: "free" has exactly one definition in this
    tree (priced at `cost_usd_per_m == 0.0`, never by id, because a rename would otherwise walk a paid rung into
    the free lane) and a door with its own idea of free would be able to prove something the gate never asked for.

    Args:
        ladder: the `free_cloud_ladder` mapping.
        rung_id: the tier id to resolve.

    Returns:
        The tier mapping.

    Raises:
        Refusal: no free tier carries that id.
    """
    ids = [str(t.get("id") or "") for t in free_tiers(ladder)]
    for tier in free_tiers(ladder):
        if str(tier.get("id") or "") == rung_id:
            return tier
    raise Refusal("REFUSED (" + WRITER + "): '" + rung_id + "' is not a FREE tier of this ladder (free tiers "
                  "declared: " + (", ".join(ids) if ids else "none") + "). A paid rung is not a subject of the "
                  "superiority licence - it is bought, not proven, and its cost is a pricing question.")


def resolve_model(tier: dict[str, Any], model: str | None) -> str:
    """Return the model to sit, defaulting to the rung's OWN first declared id.

    The default is the tier's `models[0]` - a declared value, never a literal here (C12). An id that is not on the
    tier's own list is refused with the same wording the reader uses for fault (x), so a door and a gate that
    disagree about what a rung may run are impossible.

    Args:
        tier: the free tier mapping.
        model: the requested model id, or None for the tier's first.

    Returns:
        The model id to sit.

    Raises:
        Refusal: the tier declares no models, or the requested id is not one of them.
    """
    declared = [str(m) for m in (tier.get("models") or [])]
    if not declared:
        raise Refusal("REFUSED (" + WRITER + "): rung '" + str(tier.get("id")) + "' declares NO models, so there "
                      "is nothing to sit and no route to measure")
    chosen = str(model or declared[0])
    if chosen not in declared:
        raise Refusal("REFUSED (" + WRITER + "): '" + chosen + "' is not in rung '" + str(tier.get("id"))
                      + "'s own models list " + str(declared) + " - a route that is not declared cannot be "
                      "proven to be better, it can only be measured by accident")
    return chosen


def credential(name: str, shell: dict[str, str] | None = None) -> tuple[str, str]:
    """Resolve one credential through the ONE declared carrier chain, naming the carrier that WINS.

    Precedence and conflict reporting are `vault_sync.carrier_for`'s, imported rather than restated (C21): the
    environment wins for a scrubbed child and there is NO fallback to the keychain - so a missing variable is a
    refusal that names what was checked, never a quiet second attempt somewhere else.

    Args:
        name: the environment variable the policy declares (`api_key_env`).
        shell: the durable carrier, read when not supplied (the controls pass an invented one).

    Returns:
        (value, source) where source is the carrier that answered.

    Raises:
        Refusal: no carrier holds the name, or the value is a stand-in rather than a credential.
    """
    carrier = read_zshrc() if shell is None else shell
    state, value, source = carrier_for(name, carrier)
    if state == "ABSENT" or not value:
        raise Refusal("REFUSED (" + WRITER + "): " + name + " resolves from NO carrier (checked: the environment, "
                      "then ~/.zshrc). Nothing was measured and nothing was written. The owner action is to put "
                      "the value in ONE of those two carriers - never in a third place (BUG-1161).")
    if is_placeholder(value):
        raise Refusal("REFUSED (" + WRITER + "): " + name + " resolves from " + source + " but the value is a "
                      "STAND-IN (" + fingerprint(value) + "), and a stand-in is not a credential")
    return value, source


def request_body(model: str, system: str, user: str, max_tokens: int,
                 request_extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """The exact payload one free-tier request carries. PURE, so the shape is checkable offline.

    Args:
        model: the rung's model id.
        system: the fixture item's system prompt.
        user: the fixture item's material and question.
        max_tokens: the item's DECLARED budget (never the door's choice).

    Returns:
        The JSON body.
    """
    body: dict[str, Any] = {"model": model, "temperature": TEMPERATURE, "max_tokens": int(max_tokens),
                            "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": user}]}
    # BUG-1567: a rung that reasons by default must be TOLD how much to reason, and the lever belongs to the RUNG's
    # declaration, not to this file (C12). MEASURED 2026-11-17: without this, qwen-3.8-27b spent its whole budget
    # reasoning and returned EMPTY content - D-3421's defect. An absent key changes NOTHING about the payload, which
    # is the property the control asserts.
    if request_extra:
        body.update(dict(request_extra))
    return body


def cloud_call(*, base_url: str, key: str, model: str, system: str, user: str, max_tokens: int,
               timeout_s: int, user_agent: str, request_extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """POST one chat completion to a free rung and return the FULL reading, transport fault included.

    `headers_for` and `classify` are imported from `cloud_route_health` (C21): the header set is what BUG-1175
    fixed (a missing User-Agent made four LIVE Groq routes read as AUTH) and the HTTP class vocabulary is what the
    breaker ledger already speaks. The body is NOT that module's: it sends a tool-calling probe, and this act is a
    plain completion against a fixture, so the act is re-declared here rather than the instrument bent to it.

    Args:
        base_url: the rung's declared endpoint.
        key: the resolved credential.
        model: the rung's model id.
        system: the item's system prompt.
        user: the item's material and question.
        max_tokens: the item's declared budget.
        timeout_s: the declared per-request ceiling.
        user_agent: the declared User-Agent.

    Returns:
        A reading: `http`, `class`, `text`, `finish_reason`, token counts, `secs`, `detail`.
    """
    body = request_body(model, system, user, max_tokens, request_extra)
    request = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers=headers_for(key, user_agent), method="POST")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read().decode()
            http = response.status
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:300]
        return {"http": exc.code, "class": classify(exc.code, detail), "text": "", "finish_reason": None,
                "completion_tokens": None, "prompt_tokens": None, "secs": round(time.time() - started, 2),
                "detail": detail}
    except Exception as exc:  # noqa: BLE001 - the transport fault IS the reading, and it is named
        note = type(exc).__name__ + ": " + str(exc)[:200]
        return {"http": None, "class": classify(None, note), "text": "", "finish_reason": None,
                "completion_tokens": None, "prompt_tokens": None, "secs": round(time.time() - started, 2),
                "detail": note}
    # BUG-1551: THE BODY, not the status line. This line used to classify the EMPTY STRING it had just replaced
    # with a parsed body, so a 2xx carrying `{"code":500,"msg":"404 NOT_FOUND","success":false}` was recorded as a
    # MEASURED item, graded FAIL, and read as a model that answered wrongly - a WRONG PATH scored against a model.
    fault = response_fault(raw)
    if fault:
        return {"http": http, "class": fault, "text": "", "finish_reason": None,
                "completion_tokens": None, "prompt_tokens": None, "secs": round(time.time() - started, 2),
                "detail": raw[:300]}
    payload = json.loads(raw) if raw.strip() else {}
    choice = (payload.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    usage = payload.get("usage") or {}
    return {"http": http, "class": classify(http, raw), "text": str(message.get("content") or ""),
            "finish_reason": choice.get("finish_reason"),
            "completion_tokens": usage.get("completion_tokens"),
            "prompt_tokens": usage.get("prompt_tokens"),
            "secs": round(time.time() - started, 2), "detail": ""}


def local_call(*, model: str, system: str, user: str, max_tokens: int, timeout_s: int) -> dict[str, Any]:
    """Read one LOCAL item through the harness's own call path, so the baseline is the baseline the repo already uses.

    Args:
        model: the local model id as served by oMLX.
        system: the item's system prompt.
        user: the item's material and question.
        max_tokens: the item's declared budget.
        timeout_s: the per-item ceiling.

    Returns:
        A reading with the same keys `cloud_call` returns, plus the harness's `cfg_fp`.
    """
    reading = call_ex(model, system, user, max_tokens=max_tokens, timeout=timeout_s)
    return {"http": None, "class": "LOCAL", "text": reading["text"],
            "finish_reason": reading.get("finish_reason"),
            "completion_tokens": reading.get("completion_tokens"),
            "prompt_tokens": reading.get("prompt_tokens"),
            "secs": None, "detail": "", "cfg_fp": reading.get("cfg_fp")}


def measured_utc() -> str:
    """The moment a row was taken, in the only shape a same-day condition can be checked against.

    Returns:
        An ISO-8601 UTC stamp, second resolution.
    """
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def assert_row_shape(row: dict[str, Any]) -> None:
    """Refuse to write a row that is not a SUPERSET of the harness row shape.

    A missing core key would still be pooled by `_row_key` and then priced by the reader with a hole in it - which
    is BUG-1393's class exactly: a stored cell nothing re-checks. This is the one place the door can be caught
    drifting from the loop it shares a receipt with.

    Args:
        row: the row about to be appended.

    Raises:
        Refusal: a core key is absent, or the row carries no `measured_utc` (so a same-day claim is unprovable).
    """
    missing = [key for key in CORE_ROW_KEYS if key not in row]
    if missing:
        raise Refusal("REFUSED (" + WRITER + "): refusing to write a row missing " + ", ".join(missing)
                      + " - a subset row is pooled and then priced with a hole in it")
    if not row.get("measured_utc"):
        raise Refusal("REFUSED (" + WRITER + "): refusing to write a row with no measured_utc - the licence's "
                      "'same day' condition would then be declared and unenforceable (D-3273)")
    session = row.get(SESSION_KEY)
    if session and not isinstance(session, str):
        raise Refusal("REFUSED (" + WRITER + "): " + SESSION_KEY + " must be a string stamp, not "
                      + type(session).__name__ + " - a selector that cannot be compared selects nothing")
    if not session:
        raise Refusal("REFUSED (" + WRITER + "): refusing to write a row with no " + SESSION_KEY
                      + " - a day is COARSER than a sitting (BUG-1562): two sittings on one day pool, and the "
                      "reader then prices a partial run against a complete one and refuses a claim that is true")


def sit_cell(items: list[dict], model: str, call: Callable[..., dict[str, Any]], *, suite: str,
             min_interval_s: float, timeout_s: int, extra: dict[str, Any] | None = None,
             token_window: TokenWindow | None = None) -> list[dict[str, Any]]:
    """Sit every item of one fixture with one model, pacing the requests, and return one row per item.

    A row is written for every item the instrument ACTUALLY measured. An item the rung could not answer is
    recorded as `na` with its class and is NOT scored as a wrong answer - the reader excludes `na` from both the
    numerator and the denominator, so a throttled sitting shrinks the ruler and is refused as `fault (v)` instead of
    being read as a worse model.

    BUG-1554 (MEASURED 2026-11-16): a 429 is WAITED OUT, up to MAX_CONTENDED_WAITS times, before the row is
    recorded `na`. A throttle is the one class where waiting is the physically correct act - the window refills -
    and letting it stand as `na` is what turned a 12-item cell into a 4-item cell whose evidence the reader then
    had to REFUSE. A class that already answered (AUTH / NO_CREDIT / ERROR) is still never retried: no wait
    repairs a wrong key or a wrong path.

    Args:
        items: the built fixture items.
        model: the model id.
        call: the call function (injected, so the controls drive this without a network or an engine).
        suite: the fixture name, as stored on the row.
        min_interval_s: the pacing floor derived from the rung's declared rpm.
        timeout_s: the per-request ceiling.
        extra: row fields the caller owns (provider, carrier, http_class...).
        token_window: the rung's per-minute TOKEN budget, when it declares a tpm. Absent for a local half.

    Returns:
        The rows, in item order.
    """
    extras = dict(extra or {})
    rows: list[dict[str, Any]] = []
    last = 0.0
    last_prompt = 0
    #: ONE stamp for the whole sitting, taken BEFORE the first request (BUG-1562). Every row of this cell carries
    #: it, so "which run do you mean" is answered by the evidence rather than inferred from row order. Second
    #: resolution is enough because a cell is never interleaved with another cell of the same (suite, model).
    session = measured_utc()
    for item in items:
        budget = int(item.get("max_tokens", 512))
        attempts = 0
        contended_waits = 0
        waited = 0.0
        reading: dict[str, Any] = {}
        ok, detail, err = False, "", None
        while True:
            attempts += 1
            wait = min_interval_s - (time.time() - last) if min_interval_s > 0 else 0.0
            if token_window is not None:
                # The provider's own count replaces the estimate as soon as one request has come back, so the
                # window is fed by measurement and seeded by arithmetic only once per cell (D-3273).
                wait = max(wait, token_window.wait_seconds(budget + last_prompt))
            if wait > 0:
                time.sleep(wait)
                waited += wait
            started = time.time()
            try:
                reading = call(model=model, system=str(item.get("system") or ""), user=str(item.get("user") or ""),
                               max_tokens=budget, timeout_s=timeout_s)
                secs = round(time.time() - started, 2) if reading.get("secs") is None else float(reading["secs"])
            except Exception as exc:  # noqa: BLE001 - a call fault is a reading, and it is named on the row
                reading = {"text": "", "finish_reason": None, "class": "CALL_FAILED",
                           "detail": type(exc).__name__ + " " + str(exc)[:160]}
                secs = round(time.time() - started, 2)
                err = reading["detail"]
            last = time.time()
            if token_window is not None:
                prompt = int(reading.get("prompt_tokens") or 0)
                used = prompt + int(reading.get("completion_tokens") or 0)
                if used:
                    token_window.record(used)
                    last_prompt = prompt or last_prompt
            if reading.get("class") not in (None, "LOCAL", "OK") and not reading.get("text"):
                # A VERDICT CLASS IS AN ANSWER, NOT A FAULT: it says the cap is spent or the key is wrong, and
                # neither is a statement about the model's ability. It is recorded as an outcome and never scored.
                if (str(reading.get("class")) == "CONTENDED" and token_window is not None
                        and contended_waits < MAX_CONTENDED_WAITS):
                    contended_waits += 1
                    cooldown = token_window.cool_down_seconds() or WINDOW_S
                    print("  " + model[:34].ljust(34) + " " + str(item.get("id")).ljust(6)
                          + " WAIT " + str(round(cooldown, 1)) + "s (429: the window was spent, not the cell)",
                          flush=True)
                    time.sleep(cooldown)
                    waited += cooldown
                    err = None
                    continue
                err = str(reading.get("class")) + " " + str(reading.get("detail") or "")[:160]
                break
            ok, detail = item["grader"](str(reading.get("text") or ""))
            if reading.get("finish_reason") == FINISH_LENGTH and attempts < MAX_ATTEMPTS:
                # BUG-1114: the budget cut the answer, so no measurement was taken. Retry THIS item at double.
                budget *= TRUNCATION_RETRY_FACTOR
                continue
            break
        row = {"model": model, "suite": suite, "id": item["id"], "ok": bool(ok), "detail": detail,
               "secs": secs, "err": err, "ctx_tokens": item.get("ctx_tokens"),
               "stab_key": item.get("stab_key"), "pred": str(reading.get("text") or "")[:400],
               "finish_reason": reading.get("finish_reason"), "budget_tokens": budget,
               "completion_tokens": reading.get("completion_tokens"),
               "prompt_tokens": reading.get("prompt_tokens"), "attempts": attempts,
               "paced_wait_s": round(waited, 2),
               "cfg_fp": reading.get("cfg_fp") or _gen_cfg_fp(model),
               "ifp": _instrument_fp(suite), "measured_utc": measured_utc(), SESSION_KEY: session,
               "http_class": reading.get("class")}
        if err:
            row["na"] = True
            row["na_reason"] = str(reading.get("class") or "CALL_FAILED")
        if reading.get("finish_reason") == FINISH_LENGTH:
            row["truncated"] = True
        row.update(extras)
        assert_row_shape(row)
        rows.append(row)
        width = max(len(str(row.get("id"))), 3)
        print("  " + model[:34].ljust(34) + " " + str(row["id"]).ljust(width) + " "
              + ("PASS" if row["ok"] else ("NA:" + str(row.get("na_reason")) if row.get("na") else "FAIL"))
              + " " + str(row["secs"]) + "s", flush=True)
    return rows


def pacing_seconds(tier: dict[str, Any]) -> float:
    """Derive the request pacing floor from the rung's DECLARED requests-per-minute.

    A schedule is derived, never guessed (C12): 30 rpm is 2.0 s between requests, and a run that ignores it spends
    the cap and then reads its own throttle as a model failure - the instrument's mistake, not the route's.

    Args:
        tier: the free tier mapping.

    Returns:
        Seconds to leave between requests.

    Raises:
        Refusal: the rung declares no usable rpm, so no lawful schedule exists.
    """
    quota = tier.get("quota") if isinstance(tier.get("quota"), dict) else {}
    rpm = quota.get("rpm")
    if not isinstance(rpm, (int, float)) or rpm <= 0:
        raise Refusal("REFUSED (" + WRITER + "): rung '" + str(tier.get("id")) + "' declares no positive "
                      "quota.rpm, so no schedule can be derived and a run would spend a cap it never read")
    return round(60.0 / float(rpm), 2)


def token_ceiling(items: list[dict]) -> int:
    """Return the tokens one cell could spend at most, so the rung's tpm is compared BEFORE anything is sent.

    A CEILING, and labelled as one: every item counted at its full declared budget, which is the only figure the
    door can compute without measuring. It is NOT a forecast - the first measurement the door ever took
    (2026-11-11, gpt-oss-20b on substep_plan) came in at 6,094 tokens against a 7,860 ceiling, i.e. 78% - and a
    report that called a ceiling a "typical estimate" would be two labels for one number, which reads as two
    measurements and is the class of claim D-3273 ends.

    Args:
        items: the built fixture items.

    Returns:
        The worst-case total tokens for the cell.
    """
    per_item_prompt = token_estimate(items)
    return (per_item_prompt + max((int(it.get("max_tokens", 512)) for it in items), default=0)) * len(items)


def token_estimate(items: list[dict]) -> int:
    """The widest PROMPT one item of a cell will send, from the only figure the door can compute without measuring.

    `chars // 4` is an ESTIMATE and it is named as one; it seeds the token window only until the first real
    `usage.prompt_tokens` arrives, after which the provider's own count replaces it (BUG-1554: a schedule built on
    an estimate alone is the same defect as a schedule built on nothing).

    Args:
        items: the built fixture items.

    Returns:
        The widest estimated prompt in the cell, in tokens.
    """
    return max(((len(str(it.get("user") or "")) + len(str(it.get("system") or ""))) // 4 for it in items),
               default=0)


#: Every rate window this ladder speaks is per MINUTE (rpm, tpm). A declared `rpd`/`tpd` is a second, longer window
#: and is checked by `plan()`'s ceiling report rather than by the pacer, which is a fact about one minute.
WINDOW_S = 60.0
#: How many times one item may WAIT OUT a 429 before the row is recorded `na`. Bounded because an unbounded wait is
#: a sitting that never returns, which is BUG-1114's shape at the pacing layer. Two is enough for one spent window
#: plus the cooling of a neighbour's burst, and costs at most ~2 minutes on a cell that was never going to land.
MAX_CONTENDED_WAITS = 2


def token_window_for(tier: dict[str, Any]) -> TokenWindow | None:
    """The rung's token window, or None when it declares NO tpm (BUG-1556).

    A window is built only from a figure the provider PUBLISHED or a receipt MEASURED. A chosen ceiling stays a
    choice, and a choice expressed as a window is worse than no window at all: it refuses every request larger than
    itself before a byte is sent, which is how a 1M-context rung came to be unsat-able on anything long.

    Args:
        tier: the free tier mapping.

    Returns:
        A TokenWindow over the declared tpm, or None when the tpm is absent/zero/not a number.
    """
    tpm = (tier.get("quota") or {}).get("tpm")
    if not isinstance(tpm, (int, float)) or isinstance(tpm, bool) or int(tpm) <= 0:
        return None
    return TokenWindow(int(tpm))


class TokenWindow:
    """A sliding per-minute TOKEN budget, fed by the provider's OWN usage counts (BUG-1554).

    WHY THIS EXISTS, MEASURED 2026-11-16. The door derived its schedule from `quota.rpm` alone and read `quota.tpm`
    NOWHERE, so on `summarisation_fidelity` (16,750 tokens against an 8,000 tpm window) it paced 12 requests in 24 s
    and the provider answered **4 PASS then 8 x NA:CONTENDED**. The reader then REFUSED the cell for a denominator
    mismatch - correct behaviour, and the point: **the instrument shrank its own ruler**. The failure was not the
    provider's cap; it was a declared quota cell that no code read, which is BUG-1553's class in a second evening.

    WHY A BUCKET AND NOT A SLOWER CONSTANT. A per-item delay computed from `tpm / items` would pace the FIRST
    request as if it were the last, and would need a tokenizer or a chars-per-token ratio to exist at all. The
    provider already tells us what each request cost (`usage.prompt_tokens` + `usage.completion_tokens`), so the
    schedule is built from the only measurement in the conversation (D-3273). The window SLIDES, which is
    deliberately more conservative than a provider's fixed-minute bucket: a sliding window always contains the
    peak minute, so it can throttle more than the provider would, never less.

    Args:
        limit: the declared tokens-per-minute for this rung.
        window_s: the window length (every published limit here is per minute).
        clock: injected so the controls can drive time without sleeping.
    """

    def __init__(self, limit: int, window_s: float = WINDOW_S, clock: Callable[[], float] = time.time) -> None:
        if int(limit) <= 0:
            raise Refusal("REFUSED (" + WRITER + "): a token window needs a POSITIVE tpm; "
                          + str(limit) + " is not a budget")
        self.limit = int(limit)
        self.window_s = float(window_s)
        self._clock = clock
        self._seen: list[tuple[float, int]] = []

    def _prune(self, now: float) -> None:
        """Forget the entries that have aged out of the window."""
        self._seen = [(t, n) for t, n in self._seen if now - t < self.window_s]

    def spent(self) -> int:
        """Tokens inside the window right now, as far as the provider has told us."""
        self._prune(self._clock())
        return sum(n for _, n in self._seen)

    def wait_seconds(self, next_tokens: int) -> float:
        """Seconds to wait before `next_tokens` fits inside the window; 0.0 when it already does.

        Args:
            next_tokens: the tokens the next request is expected to spend.

        Returns:
            The wait, in seconds.

        Raises:
            Refusal: one request alone exceeds the whole window, so no schedule can make it fit.
        """
        if int(next_tokens) > self.limit:
            raise Refusal("REFUSED (" + WRITER + "): one request is estimated at " + str(next_tokens)
                          + " tokens against a declared tpm of " + str(self.limit) + ", so pacing cannot make it "
                          "fit - this fixture cannot be sat on this rung at any speed")
        now = self._clock()
        self._prune(now)
        excess = self.spent() + int(next_tokens) - self.limit
        if excess <= 0:
            return 0.0
        wait = 0.0
        for taken_at, tokens in self._seen:
            wait = (taken_at + self.window_s) - now
            excess -= tokens
            if excess <= 0:
                break
        return max(0.0, round(wait, 2))

    def record(self, tokens: int) -> None:
        """Charge the window with what a request ACTUALLY spent."""
        self._seen.append((self._clock(), max(0, int(tokens))))

    def cool_down_seconds(self) -> float:
        """Seconds until the window is EMPTY - what a 429 is telling us, since it means a window was spent."""
        now = self._clock()
        self._prune(now)
        if not self._seen:
            return 0.0
        return max(0.0, round(max(taken_at for taken_at, _ in self._seen) + self.window_s - now, 2))


def plan(surface_path: Path | None = None, integrity_path: Path | None = None, *, rung_id: str,
         fixture: str, baseline: list[str] | None, model: str | None = None) -> dict[str, Any]:
    """Resolve and return everything a sitting would do, without measuring anything.

    Args:
        surface_path: the policy surface (the controls pass an invented one).
        integrity_path: the fixture surface.
        rung_id: the free rung to prove.
        fixture: the seat fixture to sit.
        baseline: the local model(s) the rung would DISPLACE. Required: which local model a rung replaces is a
            judgement about the work, and an instrument that picked it would be choosing its own opponent.
        model: the rung's model id, defaulting to the rung's own first declaration.

    Returns:
        A plan mapping: tier, model, baselines, fixture, items, ifp, pacing, token estimate, timeout, user agent.

    Raises:
        Refusal: any precondition fails. Nothing is measured on a refused plan.
    """
    doc = surface(SURFACE_REL, surface_path)
    ladder = doc.get(LADDER_KEY)
    if not isinstance(ladder, dict):
        raise Refusal("FATAL (" + WRITER + "): " + SURFACE_REL + "#" + LADDER_KEY + " is ABSENT or not a mapping")
    licence = ladder.get(LICENCE_KEY) if isinstance(ladder.get(LICENCE_KEY), dict) else {}
    integrity = surface(INTEGRITY_REL, integrity_path)
    lawful = permitted_fixtures(integrity)
    if fixture not in lawful:
        raise Refusal("REFUSED (" + WRITER + "): '" + fixture + "' is not a DECLARED seat fixture "
                      "(" + ", ".join(sorted(lawful)) + "). C3 outranks C1: this door may send only INVENTED "
                      "material, and a fixture that is not in the PUBLIC-ANALOGUE family may carry book text, "
                      "repo content or owner data")
    tier = resolve_rung(ladder, rung_id)
    chosen = resolve_model(tier, model)
    bases = [str(b) for b in (baseline or []) if str(b).strip()]
    if not bases:
        raise Refusal("REFUSED (" + WRITER + "): no --baseline given. The baseline is the LOCAL model this rung "
                      "would DISPLACE, and choosing it for you would be the instrument picking its own opponent "
                      "(D-3277). Name it, e.g. --baseline <the local model that serves this seat today>.")
    builder = SUITES.get(fixture)
    if builder is None:
        raise Refusal("REFUSED (" + WRITER + "): no builder is registered for suite '" + fixture + "'")
    try:
        items = builder()
    except Exception as exc:  # noqa: BLE001 - a fixture that cannot be BUILT is the error (C16)
        raise Refusal("REFUSED (" + WRITER + "): fixture '" + fixture + "' failed to BUILD: "
                      + type(exc).__name__ + " " + str(exc)[:160]) from exc
    if not items:
        raise Refusal("REFUSED (" + WRITER + "): fixture '" + fixture + "' built ZERO items")
    probe = ladder.get(PROBE_KEY) if isinstance(ladder.get(PROBE_KEY), dict) else {}
    if "timeout_s" not in probe or "user_agent" not in probe:
        raise Refusal("REFUSED (" + WRITER + "): " + SURFACE_REL + "#" + LADDER_KEY + "." + PROBE_KEY
                      + " declares no timeout_s/user_agent, and a per-request ceiling is not a default here")
    ifp = _instrument_fp(fixture)
    if not ifp:
        raise Refusal("REFUSED (" + WRITER + "): suite '" + fixture + "' carries NO instrument fingerprint, so "
                      "the two halves could not be shown to have sat the same task (BUG-1123)")
    return {"tier": tier, "model": chosen, "baselines": bases, "fixture": fixture, "items": items, "ifp": ifp,
            "pacing_s": pacing_seconds(tier), "timeout_s": int(probe["timeout_s"]),
            "user_agent": str(probe["user_agent"]),
            "tokens_ceiling": token_ceiling(items), "tokens_per_item": token_estimate(items),
            "token_window": token_window_for(tier),
            "quota": tier.get("quota") or {}, "may_only_narrow": bool(licence.get("may_only_narrow"))}


def report_plan(planned: dict[str, Any]) -> None:
    """Print what a sitting would do, so the decision is made on a reading rather than on a hope.

    Args:
        planned: a mapping from `plan`.
    """
    tier = planned["tier"]
    quota = planned["quota"]
    print("sitting plan (" + WRITER + ")")
    print("  rung          : " + str(tier.get("id")) + " (FREE, cost_usd_per_m="
          + str(tier.get("cost_usd_per_m")) + ", superiority=" + str(tier.get("superiority")) + ")")
    print("  rung model    : " + planned["model"])
    print("  local baseline: " + ", ".join(planned["baselines"]))
    print("  fixture       : " + planned["fixture"] + "  (" + str(len(planned["items"])) + " invented item(s), "
          "ifp " + str(planned["ifp"]) + ")")
    print("  pacing        : " + str(planned["pacing_s"]) + " s/request (the rpm floor, quota.rpm="
          + str(quota.get("rpm")) + ")")
    print("  budget        : " + str(planned["timeout_s"]) + " s/request; cell CEILING "
          + str(planned["tokens_ceiling"]) + " tokens (every item at its full declared budget) against tpm="
          + str(quota.get("tpm")))
    if planned.get("token_window") is None and quota.get("tpm") is None:
        # BUG-1556: an ABSENT window is neither zero nor a ceiling (D-2957). The pace is the published rpm and a
        # throttle is absorbed by waiting - which is what a rung whose provider publishes no tpm can honestly do.
        print("  token pace    : the provider publishes NO tpm for this rung (tpm_source="
              + str(quota.get("tpm_source") or "undeclared") + "), so no token window can be derived: the pace is "
              "the rpm floor and a 429 is WAITED OUT (bounded), never recorded as an unanswered item on sight")
    if planned.get("token_window") is not None:
        # BUG-1554: the tpm is the BINDING limb on any fixture whose prompts are not tiny, and until this line it
        # was declared and read by nothing. The pace is now stated as what it will actually be.
        seed = int(planned["tokens_per_item"]) + max((int(it.get("max_tokens", 512)) for it in planned["items"]),
                                                    default=0)
        tpm_s = round(seed / int(quota["tpm"]) * WINDOW_S, 1)
        print("  token pace    : at most " + str(seed) + " tokens/request against tpm=" + str(quota["tpm"])
              + " -> the window alone needs " + str(tpm_s) + " s between requests; the effective pace is the "
              "MAX of that and the rpm floor, enforced by a sliding token bucket fed by usage.prompt_tokens")
        if planned["tokens_ceiling"] > int(quota["tpm"]):
            print("  NOTE          : the cell CEILING exceeds the tpm, so this cell takes more than one window - "
                  "that is expected and paced, not throttled (a 429 is now waited out, MAX_CONTENDED_WAITS="
                  + str(MAX_CONTENDED_WAITS) + ")")


def readings(rows: list[dict[str, Any]], fixture: str, models: list[str]) -> dict[str, Any]:
    """Price every cell through the READER's own score/median functions - never a second arithmetic.

    Args:
        rows: the rows written (or about to be).
        fixture: the suite name.
        models: the model ids to price, in order.

    Returns:
        model -> {"n", "score", "median_s", "applicable"}.
    """
    out: dict[str, Any] = {}
    for model in models:
        cell = cell_rows(rows, fixture, model)
        out[model] = {"n": len(cell), "score": score(cell), "median_s": median_secs(cell),
                      "applicable": len(cell)}
    return out


def verdict(reading: dict[str, Any], bases: list[str], model: str) -> list[str]:
    """State, in the licence's own vocabulary, whether a claim COULD be made - and if not, why not.

    This is not the gate. `scripts/check_free_tier_superiority.py` is the gate, and it re-reads the receipt. This
    is the door telling its operator what it just produced, so a refusal is a sentence rather than a silence.

    Args:
        reading: the output of `readings`.
        bases: the baseline model ids.
        model: the rung's model id.

    Returns:
        Lines to print. Empty when every limb holds.
    """
    notes: list[str] = []
    mine = reading.get(model) or {}
    if not mine.get("n"):
        return ["the rung produced NO applicable row: no claim is possible"]
    for base in bases:
        theirs = reading.get(base) or {}
        if not theirs.get("n"):
            notes.append("baseline " + base + " produced no row, so there is nothing to have beaten")
            continue
        if mine["n"] != theirs["n"]:
            notes.append("DENOMINATOR: the rung answered " + str(mine["n"]) + " item(s) and " + base + " answered "
                         + str(theirs["n"]) + " - two different rulers (the reader's fault (v))")
            continue
        if mine["score"] < theirs["score"]:
            notes.append("BETTER: NO. " + model + " reads " + str(mine["score"]) + " against " + base + "'s "
                         + str(theirs["score"]) + " - a rung that is worse is refused whatever its speed")
        if mine["median_s"] is None or theirs["median_s"] is None:
            notes.append("FASTER: unmeasured - a cell carries no wall time")
        elif mine["median_s"] >= theirs["median_s"]:
            notes.append("FASTER: NO. median " + str(mine["median_s"]) + " s is not under " + base + "'s "
                         + str(theirs["median_s"]) + " s - a tie is not superiority (LOCAL_KEEPS_SEAT)")
    return notes


def selftest() -> int:
    """Known-answer controls: every refusal this door can emit is SEEN to fire offline.

    A guard never observed refusing is a comment. These controls need no network, no engine and no credential, and
    they build their subjects from invented declarations rather than editing the live config (D-3036).

    Returns:
        EXIT_OK when every control fires, EXIT_FAULTS otherwise.
    """
    failures: list[str] = []
    checks = 0

    def expect(name: str, got: Any, want: Any) -> None:
        nonlocal checks
        checks += 1
        if got != want:
            failures.append(name + " -> " + repr(got) + " (wanted " + repr(want) + ")")

    def refuses(name: str, fn: Callable[[], Any], needle: str = "") -> None:
        nonlocal checks
        checks += 1
        try:
            fn()
        except Refusal as exc:
            if needle and needle not in str(exc):
                failures.append(name + " -> refused for the WRONG reason: " + str(exc)[:160])
            return
        failures.append(name + " -> did NOT refuse")

    integrity = {SEAT_FIXTURES_KEY: {"invented_one": {"suite": "invented_suite", "seat": "fast_substep"}}}
    expect("the lawful fixture family is read from its DECLARED home", sorted(permitted_fixtures(integrity)),
           ["invented_suite"])
    refuses("a block with no seat_fixtures refuses (there would be no lawful subject)",
            lambda: permitted_fixtures({}), "no declared seat fixture")

    paid = [{"id": "F3_paid", "cost_usd_per_m": 0.66, "models": ["m"], "superiority": "UNPROVEN"}]
    free = [{"id": "F0_free", "cost_usd_per_m": 0.0, "models": ["a"], "superiority": "UNPROVEN"}]
    refuses("a PAID rung is not a subject of this licence",
            lambda: resolve_rung({"tiers": paid + free}, "F3_paid"), "not a FREE tier")
    expect("a free rung resolves", resolve_rung({"tiers": paid + free}, "F0_free")["id"], "F0_free")
    refuses("a model outside the rung's own list refuses (the reader's fault (x), same wording)",
            lambda: resolve_model(free[0], "not_declared"), "not in rung")
    expect("the rung's own first model is the default", resolve_model(free[0], None), "a")
    refuses("a rung declaring NO models refuses",
            lambda: resolve_model({"id": "F0_free", "models": []}, None), "declares NO models")

    refuses("an ABSENT credential refuses and names the carriers it checked",
            lambda: credential("__MAXWELL_CONTROL_ABSENT__", shell={}), "NO carrier")
    refuses("a PLACEHOLDER credential refuses (a stand-in is not a credential)",
            lambda: credential("__MAXWELL_CONTROL_STANDIN__", shell={"__MAXWELL_CONTROL_STANDIN__": "placeholder"}),
            "STAND-IN")
    expect("a durable carrier value is returned WITH the carrier named",
           credential("__MAXWELL_CONTROL_OK__", shell={"__MAXWELL_CONTROL_OK__": "abc123"})[1], "~/.zshrc")

    refuses("a rung with no positive rpm refuses (no schedule can be derived)",
            lambda: pacing_seconds({"id": "F0_free", "quota": {"rpm": 0}}), "no schedule")
    expect("pacing is DERIVED from the declared rpm", pacing_seconds({"quota": {"rpm": 30}}), 2.0)

    # ── BUG-1554: the tpm is the BINDING limb on any fixture that is not tiny, and it was read by NOTHING ──
    # MEASURED 2026-11-16: summarisation_fidelity is 16,750 tokens against F0's 8,000 tpm; the door paced 12
    # requests in 24 s from rpm alone and the provider answered 4 PASS then 8 x NA:CONTENDED - the instrument
    # shrank its own ruler and the reader then had to REFUSE the cell. These controls hold the bucket to account.
    now = [1000.0]

    def clock() -> float:
        """A hand-driven clock, so a pacing control spends no wall time (and cannot flake on a slow host)."""
        return now[0]

    window = TokenWindow(8000, clock=clock)
    expect("an empty window waits for nothing", window.wait_seconds(1414), 0.0)
    window.record(6000)
    expect("a charged window prices the next request at its share of the minute",
           window.wait_seconds(3000) > 0, True)
    expect("and it names WAIT, not 429: the pace the declared tpm implies",
           window.wait_seconds(3000), round(60.0 - 0.0, 2))
    now[0] += 61.0
    expect("the window SLIDES: a minute later the budget is whole again", window.wait_seconds(3000), 0.0)
    window.record(7000)
    now[0] += 10.0
    expect("a spent window cools down by the age of its newest charge",
           window.cool_down_seconds(), round(50.0, 2))
    refuses("a request bigger than the whole window refuses rather than pacing forever",
            lambda: TokenWindow(100, clock=clock).wait_seconds(101), "cannot be sat")
    # And the two-sided half: a cell that FITS the window must not be slowed by the bucket.
    small = TokenWindow(8000, clock=clock)
    small.record(400)
    expect("a small cell is paced by rpm and NOT by the token window", small.wait_seconds(500), 0.0)
    expect("token_estimate reads the WIDEST prompt in the cell, so the pace is set by the worst item",
           token_estimate([{"user": "x" * 400}, {"user": "x" * 40}]), 100)
    # ── BUG-1556: an UNPUBLISHED tpm must not become a hard cap on what the rung can be sat on ──
    # MEASURED 2026-11-16: F1 declared `tpm: 8000` under `quota_source: PROVIDER_PUBLISHED_OWNER_READ` while the
    # provider publishes no tpm at all, so a 12k-token request REFUSED before a byte was sent - and 1M context is the
    # ONLY reason that rung is held. An absent window is neither zero nor a ceiling (D-2957).
    expect("a rung declaring a MEASURED tpm gets a token window", token_window_for({"quota": {"tpm": 8000}}) is not None,
           True)
    expect("a rung declaring NO tpm gets NO window, so nothing is capped by a number nobody published",
           token_window_for({"quota": {"tpm": None}}), None)
    expect("an undeclared tpm is the same absence, not a zero budget", token_window_for({"quota": {}}), None)
    expect("and a zero/negative tpm is ABSENCE, not an empty window", token_window_for({"quota": {"tpm": 0}}), None)

    body = request_body("m", "s", "u", 7)
    expect("the payload samples at 0.0 (R7)", body["temperature"], 0.0)
    expect("the payload carries the ITEM's budget, never a door default", body["max_tokens"], 7)
    # BUG-1567: the thinking control belongs to the RUNG, and ABSENT must mean absent.
    expect("a rung's declared request_extra reaches the payload",
           request_body("m", "s", "u", 7, {"reasoning_effort": "low"}).get("reasoning_effort"), "low")
    expect("NO request_extra leaves the payload byte-identical to the pre-Cerebras shape (every other rung's "
           "evidence stays exactly as measured)", request_body("m", "s", "u", 7),
           {"model": "m", "temperature": 0.0, "max_tokens": 7,
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]})

    item = {"id": "i-0", "system": "s", "user": "u", "max_tokens": 16,
            "grader": lambda pred: (pred == "GOOD", "exact")}

    def good(*, model: str, system: str, user: str, max_tokens: int, timeout_s: int) -> dict[str, Any]:
        return {"text": "GOOD", "finish_reason": "stop", "completion_tokens": 2, "prompt_tokens": 2,
                "class": "OK", "secs": 0.5, "detail": ""}

    rows = sit_cell([item], "m", good, suite="s", min_interval_s=0.0, timeout_s=5,
                    extra={"provider": "p", "carrier": "~/.zshrc"})
    expect("a good answer is a PASS row", rows[0]["ok"], True)
    expect("every row carries measured_utc, so 'same day' is decidable", bool(rows[0].get("measured_utc")), True)
    expect("the row binds to the imported instrument fingerprint", rows[0]["ifp"], _instrument_fp("s"))
    expect("the row is a SUPERSET of the harness shape",
           [k for k in CORE_ROW_KEYS if k not in rows[0]], [])

    def throttled(*, model: str, system: str, user: str, max_tokens: int, timeout_s: int) -> dict[str, Any]:
        return {"text": "", "finish_reason": None, "completion_tokens": None, "prompt_tokens": None,
                "class": "CONTENDED", "secs": 0.1, "detail": "HTTP 429"}

    na_rows = sit_cell([item], "m", throttled, suite="s", min_interval_s=0.0, timeout_s=5, extra={})
    expect("a THROTTLE is recorded as na, never scored as a wrong answer", na_rows[0].get("na"), True)
    expect("a throttle names its class on the row", na_rows[0].get("na_reason"), "CONTENDED")
    expect("a throttled item is EXCLUDED from the cell (so a shrunk ruler cannot be read as a worse model)",
           len(cell_rows(na_rows, "s", "m")), 0)

    # ── BUG-1551: the door now hands the classifier the BODY it received, and a body-carried fault is `na` ──
    expect("a 2xx carrying a provider error envelope is a FAULT, not an answer (BUG-1551)",
           classify(200, '{"code":500,"msg":"404 NOT_FOUND","success":false}'), CLASS_ERROR)
    expect("and an EMPTY completion at 2xx is still a MEASUREMENT - the OTHER side of that control",
           classify(200, '{"choices":[{"message":{"content":""},"finish_reason":"length"}]}'), CLASS_OK)

    def envelope(*, model: str, system: str, user: str, max_tokens: int, timeout_s: int) -> dict[str, Any]:
        """The measured 200-carried fault, as the door would return it (BUG-1551)."""
        return {"text": "", "finish_reason": None, "completion_tokens": None, "prompt_tokens": None,
                "class": CLASS_ERROR, "secs": 0.2, "detail": '{"code":500,"msg":"404 NOT_FOUND"}'}

    env_rows = sit_cell([item], "m", envelope, suite="s", min_interval_s=0.0, timeout_s=5, extra={})
    expect("a body-carried fault is recorded na, never scored against the model", env_rows[0].get("na"), True)
    expect("and it is EXCLUDED from the cell, so a wrong PATH cannot shrink a rung's score",
           len(cell_rows(env_rows, "s", "m")), 0)

    def truncated_once(*, model: str, system: str, user: str, max_tokens: int, timeout_s: int) -> dict[str, Any]:
        if max_tokens <= 16:
            return {"text": "", "finish_reason": "length", "completion_tokens": 16, "prompt_tokens": 2,
                    "class": "OK", "secs": 0.3, "detail": ""}
        return {"text": "GOOD", "finish_reason": "stop", "completion_tokens": 3, "prompt_tokens": 2,
                "class": "OK", "secs": 0.4, "detail": ""}

    retry_rows = sit_cell([item], "m", truncated_once, suite="s", min_interval_s=0.0, timeout_s=5, extra={})
    expect("a TRUNCATED answer is re-asked at double the budget (BUG-1114), and then graded",
           (retry_rows[0]["attempts"], retry_rows[0]["ok"]), (2, True))
    expect("the RETRY budget is recorded, so a changed budget cannot hide", retry_rows[0]["budget_tokens"],
           16 * TRUNCATION_RETRY_FACTOR)

    bad_shape = dict(rows[0])
    bad_shape.pop("prompt_tokens")
    refuses("a row that is a SUBSET of the harness shape refuses to be written",
            lambda: assert_row_shape(bad_shape), "subset row")
    no_stamp = dict(rows[0])
    no_stamp["measured_utc"] = ""
    refuses("a row with no measured_utc refuses (the same-day limb would be unenforceable)",
            lambda: assert_row_shape(no_stamp), "no measured_utc")

    # ── BUG-1562: one cell, one session; a day is coarser than a sitting ──────────────────────────────────────
    expect("a cell stamps ONE session on every row it takes",
           len({row.get(SESSION_KEY) for row in rows}), 1)
    expect("and that session is non-empty, so 'which run' is answered by the evidence",
           bool(str(rows[0].get(SESSION_KEY) or "")), True)
    expect("the session IS the sitting's own start stamp, not a per-item one",
           all(row.get(SESSION_KEY) == rows[0].get(SESSION_KEY) for row in rows), True)
    no_session = dict(rows[0])
    no_session.pop(SESSION_KEY)
    refuses("a NEW row with no session refuses - else two sittings on one day stay indistinguishable",
            lambda: assert_row_shape(no_session), "COARSER than a sitting")
    bad_session = dict(rows[0], **{SESSION_KEY: 7})
    refuses("a session that is not a string refuses (a selector that cannot be compared selects nothing)",
            lambda: assert_row_shape(bad_session), "must be a string stamp")

    priced = readings(rows + [{**rows[0], "model": "b", "ok": False, "secs": 2.0}], "s", ["m", "b"])
    expect("readings are priced by the READER's own functions", (priced["m"]["score"], priced["b"]["score"]),
           (1.0, 0.0))
    expect("a rung that is worse is refused on quality even when quicker",
           bool([n for n in verdict({"m": {"n": 1, "score": 0.0, "median_s": 0.1},
                                     "b": {"n": 1, "score": 1.0, "median_s": 5.0}}, ["b"], "m")
                 if n.startswith("BETTER: NO")]), True)
    expect("a TIE on speed is not superiority",
           bool([n for n in verdict({"m": {"n": 1, "score": 1.0, "median_s": 1.0},
                                     "b": {"n": 1, "score": 1.0, "median_s": 1.0}}, ["b"], "m")
                 if n.startswith("FASTER: NO")]), True)
    expect("a DENOMINATOR mismatch is named as two rulers",
           bool([n for n in verdict({"m": {"n": 9, "score": 1.0, "median_s": 1.0},
                                     "b": {"n": 12, "score": 1.0, "median_s": 2.0}}, ["b"], "m")
                 if n.startswith("DENOMINATOR")]), True)
    expect("a clean pairing says nothing", verdict({"m": {"n": 12, "score": 0.9, "median_s": 0.5},
                                                    "b": {"n": 12, "score": 0.8, "median_s": 4.0}}, ["b"], "m"),
           [])

    for line in failures:
        print("FAIL " + line)
    print(("ok" if not failures else "FAILED") + " free-tier sitting door: " + str(checks - len(failures))
          + "/" + str(checks) + " known-answer control(s) fire")
    return EXIT_OK if not failures else EXIT_FAULTS


def main(argv: list[str] | None = None) -> int:
    """Run one paired sitting, or print the plan and refuse to act.

    Args:
        argv: the command line (the controls may pass one).

    Returns:
        EXIT_OK when the sitting was taken (whatever it measured), EXIT_FAULTS on a refusal or a fault.
    """
    parser = argparse.ArgumentParser(description="Sit one FREE rung and its LOCAL baseline on the same invented "
                                                 "fixture, in one day, and write the rows the superiority licence "
                                                 "resolves against.")
    parser.add_argument("--rung", required=False, help="the free tier id, e.g. F0_groq_free")
    parser.add_argument("--fixture", required=False, help="the DECLARED seat fixture, e.g. substep_plan")
    parser.add_argument("--baseline", action="append", default=None,
                        help="the LOCAL model this rung would displace (repeatable)")
    parser.add_argument("--model", default=None, help="the rung's model id (default: the rung's own models[0])")
    parser.add_argument("--apply", action="store_true", help="write the rows; without it this is a dry run")
    parser.add_argument("--selftest", action="store_true", help="run the offline known-answer controls")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()
    if not args.rung or not args.fixture:
        parser.print_usage()
        print(WRITER + ": --rung and --fixture are both required (there is no default rung and no default fixture: "
              "both are declarations, not conveniences)")
        return EXIT_FAULTS
    try:
        planned = plan(rung_id=args.rung, fixture=args.fixture, baseline=args.baseline, model=args.model)
    except Refusal as exc:
        print(str(exc))
        return EXIT_UNREADABLE
    report_plan(planned)
    tier = planned["tier"]
    try:
        key, source = credential(str(tier.get("api_key_env") or ""))
    except Refusal as exc:
        print(str(exc))
        return EXIT_UNREADABLE
    print("  credential    : " + str(tier.get("api_key_env")) + " from " + source
          + " (" + fingerprint(key) + ")")
    if not args.apply:
        print("\nDRY RUN: nothing was measured and nothing was written. Add --apply to sit the cells.")
        return EXIT_OK

    base_url = str(tier.get("base_url") or "")
    if not base_url:
        print("REFUSED (" + WRITER + "): rung declares no base_url")
        return EXIT_UNREADABLE
    rows: list[dict[str, Any]] = []
    for base in planned["baselines"]:
        status = "VALID"
        try:
            status = _cell_status(base, planned["fixture"], planned["items"])
        except Exception as exc:  # noqa: BLE001 - the preflight gate is not allowed to pass silently (C16)
            print("REFUSED (" + WRITER + "): the local preflight gate is UNUSABLE for " + base + ": "
                  + type(exc).__name__ + " " + str(exc)[:160])
            return EXIT_FAULTS
        if status != "VALID":
            print("REFUSED (" + WRITER + "): the LOCAL baseline " + base + " is not admissible on "
                  + planned["fixture"] + " (preflight " + status + "). Measuring the rung against a baseline the "
                  "engine cannot even hold would price it against nothing")
            return EXIT_UNREADABLE
        print("\n=== LOCAL baseline " + base + " on " + planned["fixture"]
              + " (" + str(len(planned["items"])) + " items)")
        rows.extend(sit_cell(planned["items"], base, local_call, suite=planned["fixture"],
                             min_interval_s=0.0, timeout_s=planned["timeout_s"],
                             extra={"provider": "omlx", "carrier": "local engine"}))
    print("\n=== FREE rung " + str(tier.get("id")) + " (" + planned["model"] + ") on " + planned["fixture"])
    rows.extend(sit_cell(planned["items"], planned["model"],
                         lambda **kw: cloud_call(base_url=base_url, key=key, user_agent=planned["user_agent"],
                                                 request_extra=dict(tier.get("request_extra") or {}) or None,
                                                 **kw),
                         suite=planned["fixture"], min_interval_s=planned["pacing_s"],
                         timeout_s=planned["timeout_s"],
                         token_window=planned.get("token_window"),
                         extra={"provider": str(tier.get("provider") or ""), "carrier": source}))

    for row in rows:
        _append_jsonl(CKPT, row)
    print("\nwrote " + str(len(rows)) + " row(s) -> " + str(CKPT.relative_to(ROOT)))
    priced = readings(rows, planned["fixture"], [planned["model"]] + planned["baselines"])
    print("\nreadings (the reader's own arithmetic):")
    for model, reading in priced.items():
        print("  " + model[:40].ljust(40) + " n=" + str(reading["n"]) + "  score=" + str(reading["score"])
              + "  median=" + str(reading["median_s"]) + " s")
    notes = verdict(priced, planned["baselines"], planned["model"])
    print("\nwhat this sitting does and does not license:")
    if notes:
        for note in notes:
            print("  REFUSED: " + note)
    else:
        print("  both limbs hold against every named baseline. Declaring `superiority: PROVEN` is a ROUTING "
              "decision and is deliberately NOT made here - mint it with the cell that names this fixture, this "
              "model and this baseline, then let scripts/check_free_tier_superiority.py re-read the receipt.")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
