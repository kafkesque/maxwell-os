#!/usr/bin/env python3
"""cloud_route_health.py — which cloud tier can answer RIGHT NOW, measured, not assumed.

WHY (D-3109 / D-3273). "We can switch to a free model when the paid balance runs out" is a claim, and until
this script existed nothing in the repo could test it. A vendor page says a model is free; an account page
says a key exists; the harness config says `configured: true` for six providers while three of them are DEAD
(measured 2026-11-01: Moonshot balance 0 with a negative cash balance, HuggingFace HTTP 402 no credits, Z.AI
paid models HTTP 429 "Insufficient balance"). A declaration that does not RESOLVE is not a route (D-3034).
This is the instrument that resolves it.

(REWORDED 2026-11-01: this docstring spelled the harness config's absolute path, which is a CLIENT HOME string,
so check_agent_surface R2 read a PROSE mention as an undeclared client BINDING and refused the commit - correctly,
by its own rule: a path in the bytes is a path in the bytes. The instrument reads config/escalation_policy.yaml
and the keyring service declared THERE, never a client path of its own, so the string was removed rather than the
rail being told a docstring is a binding.)

WHAT IT MEASURES, AND ONLY THAT. For every tier declared in
config/escalation_policy.yaml#free_cloud_ladder that carries a base_url, an api_key_env and a model list, it
sends ONE real tool-calling request per model until one produces a valid tool call, and records the HTTP class,
the wall time and the provider's own token counters. It does NOT claim a tier is "good" — it claims whether a
tool call came back, which is the quantity an agentic route needs.

TRI-STATE EXIT (BUG-457):
    0  a FREE tier answered a valid tool call   -> cost can be eradicated for this class right now
    1  every probeable tier recorded a breaker  -> the PAID rung is required (a real, actionable state)
    2  the ladder or the secret store is unreadable/undeclared -> the instrument refuses to guess

    python3 scripts/cloud_route_health.py --probe      # network: read the ladder, report the live tier
    python3 scripts/cloud_route_health.py --probe --record   # the same, and append a receipt row
    python3 scripts/cloud_route_health.py --selftest   # offline known-answer controls, touches nothing

Every path, timeout, model id and key name is READ from config — this file restates no value of its own (C12).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from scripts.lib.write_guard import append_lines  # noqa: E402

WRITER = "scripts/cloud_route_health.py"
SURFACE_REL = "config/escalation_policy.yaml"
LADDER_KEY = "free_cloud_ladder"
SPEND_INSTRUMENT = ("pricing", "spend_instrument", "secret_store")
TIER_PROBE_KEYS: tuple[str, ...] = ("base_url", "api_key_env", "models")
ROW_SCHEMA = "1"

VERDICT_FREE_LIVE, VERDICT_PAID_REQUIRED, VERDICT_UNKNOWN = 0, 1, 2

PROMPT = "Use the get_weather tool to look up the weather in Vienna, Austria. Call the tool."
TOOLS = [{
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get current weather for a city",
        "parameters": {"type": "object",
                       "properties": {"city": {"type": "string"}, "country": {"type": "string"}},
                       "required": ["city"]},
    },
}]

HTTP_UNAUTHORISED = 401
HTTP_FORBIDDEN = 403
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429
HTTP_PAYMENT_REQUIRED = 402

HTTP_SERVER_ERROR_FLOOR = 500
HTTP_SERVER_ERROR_CEIL = 600
FINISH_LENGTH = "length"

CLASS_OK = "OK"
CLASS_CONTENDED = "CONTENDED"
CLASS_NO_CREDIT = "NO_CREDIT"
CLASS_NOT_ENABLED = "NOT_ENABLED"
CLASS_AUTH = "AUTH"
CLASS_TIMEOUT = "TIMEOUT"
CLASS_UNREACHABLE = "UNREACHABLE"
CLASS_SERVER_ERROR = "SERVER_ERROR"
CLASS_TRUNCATED = "TRUNCATED"
CLASS_UNKNOWN = "UNKNOWN"
#: BUG-1551, MEASURED 2026-11-16: a provider can answer 2xx and put the fault in the BODY.
#: `POST https://api.z.ai/api/anthropic/messages` (one segment short of the real path) answered
#: `200 {"code":500,"msg":"404 NOT_FOUND","success":false}`, so a status-line reader scored a DEAD URL as a LIVE
#: route whose model produced nothing. That is the worst direction of error: it does not lose a reading, it
#: MANUFACTURES one against a model (D-3273). So a 2xx is not evidence of an answer; the BODY is.
CLASS_ERROR = "ERROR"

HTTP_OK_FLOOR = 200
HTTP_OK_CEIL = 300
CLASS_OPENAI_CHOICES = "choices"
CLASS_ANTHROPIC_TYPE = "message"

#: The evidence a provider error envelope carries, most specific first: (lowercased token, the class it names).
#: These are the providers' OWN words, mapped rather than flattened - a wallet fault must stay a wallet fault
#: whether it arrives as 429 or as `success: false`. Anything an envelope carries that is NOT listed here is
#: CLASS_ERROR, notably `404 NOT_FOUND` for a URL that does not exist: no class covers it because it is a fault
#: of the CALLER, not of the route, and naming it as anything else is how BUG-1551 did its damage.
ENVELOPE_FAULT_TOKENS: tuple[tuple[str, str], ...] = (
    ("not found for account", CLASS_NOT_ENABLED),
    ("insufficient balance", CLASS_NO_CREDIT),
    ("no remaining credit", CLASS_NO_CREDIT),
    ("no resource package", CLASS_NO_CREDIT),
    ("overloaded", CLASS_CONTENDED),
    ("rate limit", CLASS_CONTENDED),
    ("too many requests", CLASS_CONTENDED),
    ("unauthorized", CLASS_AUTH),
    ("unauthorised", CLASS_AUTH),
    ("forbidden", CLASS_AUTH),
    ("invalid api key", CLASS_AUTH),
    ("authentication", CLASS_AUTH),
)

# A class is RETRYABLE when the reading says nothing about the ROUTE: the provider broke for a moment, or the
# instrument itself ran out of output budget. MEASURED 2026-11-01, the day this line was written: three
# consecutive probes of nvidia/nemotron-3-ultra-550b-a55b returned 200/200/**500 "Internal server error"**,
# and `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` returned 200/200/**finish=length**, i.e. it spent the
# whole 200-token budget reasoning and never reached the tool call. An instrument that reads either of those as
# "the route is broken" declares a LIVE free tier dead — a rail failing on correct behaviour, which spends its
# own authority (D-3273). So: retry what says nothing about the route, and NEVER retry a verdict
# (CONTENDED / NO_CREDIT / NOT_ENABLED / AUTH are all answers).
RETRYABLE_CLASSES: tuple[str, ...] = (CLASS_SERVER_ERROR, CLASS_TRUNCATED)
#: CLASS_ERROR is deliberately ABSENT from RETRYABLE_CLASSES (BUG-1551): the measured instance is a URL that does
#: not exist, and retrying a wrong path spends a free tier's cap to learn nothing. A non-retryable fault costs at
#: most one lost reading; a retried one costs quota and can still be read as the model's own failure.


def config() -> dict[str, Any]:
    """Read the policy surface; an unreadable surface is the error, never an empty default (D-2644)."""
    path = ROOT / SURFACE_REL
    if not path.is_file():
        raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL} is ABSENT — it is the declared home of the ladder")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def ladder(cfg: dict[str, Any]) -> dict[str, Any]:
    """Read the DECLARED ladder block fail-closed."""
    block = cfg.get(LADDER_KEY)
    if not isinstance(block, dict):
        raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{LADDER_KEY} is ABSENT or not a mapping")
    for key in ("probe", "tiers"):
        if key not in block:
            raise SystemExit(f"FATAL ({WRITER}): {SURFACE_REL}#{LADDER_KEY}.{key} is ABSENT (C16)")
    return block


def secret_store(cfg: dict[str, Any]) -> dict[str, str]:
    """Resolve the ONE secret home declared under pricing.spend_instrument.secret_store."""
    node: Any = cfg
    for step in SPEND_INSTRUMENT:
        node = (node or {}).get(step) if isinstance(node, dict) else None
    if not isinstance(node, dict) or "service" not in node or "account" not in node:
        raise SystemExit(f"FATAL ({WRITER}): {'#'.join(SPEND_INSTRUMENT)} is undeclared — no second secret home")
    return {"service": str(node["service"]), "account": str(node["account"])}


def read_secrets(store: dict[str, str]) -> dict[str, str]:
    """Read goose's own keyring blob (BUG-1161: never a second secret home, never a plaintext file)."""
    proc = subprocess.run(["security", "find-generic-password", "-s", store["service"],
                           "-a", store["account"], "-w"], capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"FATAL ({WRITER}): the secret store did not resolve "
                         f"(service={store['service']!r} rc={proc.returncode})")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"FATAL ({WRITER}): the secret store is not JSON: {exc}") from exc


def probeable(tier: dict[str, Any]) -> bool:
    """A tier is PROBEABLE only if it declares all of base_url, api_key_env and a non-empty model list.

    A tier that instead points at a paid block (`reaches: '@escalation'`) declares no endpoint of its own and
    must NOT be probed here: re-declaring that route is a second home, and probing half a declaration is how
    an instrument reports on a thing it did not read (D-3273).
    """
    return all(key in tier for key in TIER_PROBE_KEYS) and bool(tier.get("models"))


def response_object(body: str) -> dict[str, Any] | None:
    """Parse a response body as a JSON OBJECT, or None. Never raises: a body that is not one is a fact.

    One parser for both readers (C21): `response_fault` decides what a 2xx body MEANS and `call()` needs the same
    object afterwards, so a second `json.loads` with its own failure mode would be a second home for "is this a
    JSON body".

    Args:
        body: the raw response text.

    Returns:
        The parsed mapping, or None when the body is empty, not JSON, or JSON of another shape.
    """
    text = (body or "").strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def answered(payload: dict[str, Any]) -> bool:
    """Whether a 2xx JSON body actually CARRIES a completion, on either wire this tree has measured.

    A body with no completion in it is not evidence about the route, however healthy its status line. `choices`
    is the OpenAI shape (a tool call arrives inside `choices[0].message.tool_calls`, so a valid tool-calling
    probe passes this test too); `type: message` with `content` is the anthropic shape, MEASURED from Z.ai on
    2026-11-16 on the path that exists.
    """
    if isinstance(payload.get(CLASS_OPENAI_CHOICES), list) and payload[CLASS_OPENAI_CHOICES]:
        return True
    return (str(payload.get("type") or "").lower() == CLASS_ANTHROPIC_TYPE and "content" in payload)


def is_envelope(payload: dict[str, Any]) -> bool:
    """Whether a 2xx JSON body is a provider ERROR ENVELOPE rather than a completion (BUG-1551).

    The measured shape is `{"code":500,"msg":"404 NOT_FOUND","success":false}`: a `success` flag turned off, a
    `code` outside 2xx, the anthropic `type: error`, or an `error` node. `code: 0` and any 2xx `code` are NOT
    evidence - providers echo their own status there on healthy bodies.
    """
    if payload.get("success") is False:
        return True
    if payload.get("error"):
        return True
    if str(payload.get("type") or "").lower() == "error":
        return True
    code = payload.get("code")
    if isinstance(code, bool):
        return False
    if isinstance(code, int):
        return code != 0 and not HTTP_OK_FLOOR <= code < HTTP_OK_CEIL
    digits = str(code).strip() if code is not None else ""
    if digits.isdigit():
        return int(digits) != 0 and not HTTP_OK_FLOOR <= int(digits) < HTTP_OK_CEIL
    return False


def response_fault(body: str) -> str | None:
    """Name the fault a 2xx response carried in its BODY; None when the body is a completion (BUG-1551).

    TWO-SIDED ON PURPOSE, and the second side is the whole reason this is not a one-line "is it empty" test. A
    generic "a non-conforming body is an error" rule would refuse LEGITIMATE EMPTY COMPLETIONS: MEASURED on this
    same rung, a 16-token budget was consumed by `reasoning_content` and the completion came back `content: ""`
    with `finish_reason: length` - that is a MEASUREMENT (TRUNCATED) and retrying it at double budget is the
    correct act. So the test is not "is the body empty", it is "did the body carry a completion at all":
      * a non-empty `choices` list, or an anthropic `type: message`, is the wire ANSWERING -> None;
      * a provider envelope, or any other 2xx object that carries neither, is the wire REFUSING while claiming
        200 -> a fault class;
      * a body that is not a JSON object at all is also a fault: both wires answer JSON, so what returns HTML
        or prose under 2xx is a proxy or gateway page, never a completion.
    Empty is NOT a fault here on its own: `classify(200, "")` still reads OK, because the callers that pass no
    body are reading a status line and nothing else; a caller that DID receive a body passes it (BUG-1551's
    second half is that `call()` and the sitting door passed `""` while holding the body - a signal nobody read).

    A STREAMING wire must be assembled into its message by its own reader first: an SSE frame stream is not a
    JSON body, so teaching this door the anthropic wire (BUG-1222) must assemble, not extrapolate.

    Args:
        body: the raw response text.

    Returns:
        A class name from this module's vocabulary, or None when the body carries a completion.
    """
    text = (body or "").strip()
    payload = response_object(text)
    if payload is not None and answered(payload):
        return None
    lowered = text.lower()
    for token, cls in ENVELOPE_FAULT_TOKENS:
        if token in lowered:
            return cls
    if payload is not None or text:
        return CLASS_ERROR
    return None


def classify(http: int | None, body: str) -> str:
    """Name the HTTP class that actually came back. A breaker is a CLASS, never a sentence."""
    lowered = (body or "").lower()
    if http is None:
        return CLASS_TIMEOUT if "time" in lowered or "temporar" in lowered else CLASS_UNREACHABLE
    if http == HTTP_PAYMENT_REQUIRED:
        return CLASS_NO_CREDIT
    if http == HTTP_TOO_MANY_REQUESTS:
        # Z.AI distinguishes overload from an empty wallet with the same status code: 1113 is a wallet,
        # everything else (1305 'overloaded') is contention. Reading only the status would conflate them.
        return CLASS_NO_CREDIT if "insufficient balance" in lowered else CLASS_CONTENDED
    if http == HTTP_NOT_FOUND:
        return CLASS_NOT_ENABLED if "not found for account" in lowered else CLASS_UNKNOWN
    if http in (HTTP_UNAUTHORISED, HTTP_FORBIDDEN):
        return CLASS_AUTH
    if HTTP_SERVER_ERROR_FLOOR <= http < HTTP_SERVER_ERROR_CEIL:
        return CLASS_SERVER_ERROR      # the provider broke for a moment: says nothing about the route
    if HTTP_OK_FLOOR <= http < HTTP_OK_CEIL:
        # BUG-1551: the status line is not the answer. A 2xx whose BODY is a provider error envelope is the
        # body's class, so a wrong PATH can never be scored as a model that produced nothing.
        return response_fault(body) or CLASS_OK
    return CLASS_UNKNOWN


def state_of(tool_call: str | None, choice: dict[str, Any]) -> str:
    """Name what a 2xx response actually was: a tool call, a truncated generation, or prose.

    A TRUNCATED answer is the INSTRUMENT running out of budget, not the model refusing to call a tool —
    MEASURED 2026-11-01 on nemotron-3-nano-omni (finish=length at max_tokens=200). Calling that UNKNOWN
    would let a budget mistake be read as a route verdict (D-3273), so it is named and then retried with a
    larger budget rather than judged.
    """
    if tool_call:
        return CLASS_OK
    if str(choice.get("finish_reason") or "") == FINISH_LENGTH:
        return CLASS_TRUNCATED
    return CLASS_UNKNOWN


def headers_for(key: str, user_agent: str) -> dict[str, str]:
    """The exact headers one probe sends. PURE, so the User-Agent claim is provable offline (BUG-1175).

    MEASURED two-sided 2026-11-01: `api.groq.com` answers **403 `error code: 1010`** with no User-Agent and
    **200 + the full catalogue** with one. Four LIVE free routes were read as AUTH by a probe that sent
    none, i.e. the instrument reported a verdict about the ROUTE from a header it had chosen. Extracting
    the header set as a pure function is what makes "we send the declared UA" a checkable claim instead of
    a comment (the same move that made provider_state() provable in the census).
    """
    if not user_agent.strip():
        raise ValueError("an EMPTY User-Agent is a request the edge may refuse: declare one (C12/BUG-1175)")
    return {"Content-Type": "application/json", "Authorization": f"Bearer {key}",
            "User-Agent": user_agent}


def call(base_url: str, key: str, model: str, timeout_s: int, max_tokens: int,
         user_agent: str) -> dict[str, Any]:
    """One tool-calling request. Returns a receipt; a transport fault is a measurement, not a crash.

    `max_tokens` is REQUIRED and read from the policy surface by every caller (C12): a 200-token ceiling
    silently starved a reasoning model, and a hidden default is how that defect hid for a day.
    `user_agent` is REQUIRED for the same reason (BUG-1175): a missing one made four live Groq routes read
    AUTH, and a defaulted one would have hidden which header the reading depended on.
    """
    body = {"model": model, "max_tokens": max_tokens, "temperature": 0,
            "messages": [{"role": "user", "content": PROMPT}],
            "tools": TOOLS, "tool_choice": "auto"}
    request = urllib.request.Request(f"{base_url.rstrip('/')}/chat/completions",
                                     data=json.dumps(body).encode(),
                                     headers=headers_for(key, user_agent),
                                     method="POST")
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            raw = response.read().decode()
            http = response.status
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode()[:300]
        return {"http": exc.code, "wall_s": round(time.time() - started, 2), "tool_call": None,
                "class": classify(exc.code, detail), "detail": detail}
    except Exception as exc:  # noqa: BLE001 - the transport fault IS the reading
        note = f"{type(exc).__name__}: {exc}"
        return {"http": None, "wall_s": round(time.time() - started, 2), "tool_call": None,
                "class": classify(None, note), "detail": note}
    wall = round(time.time() - started, 2)
    # BUG-1551: THE BODY IS THE EVIDENCE. This line used to parse the body and then classify the empty string,
    # so the ONE function that owns the class vocabulary was handed nothing to read on the only branch that
    # matters. A 2xx carrying `{"code":500,"msg":"404 NOT_FOUND","success":false}` reached `state_of`, which
    # called a wrong PATH a model that produced no tool call.
    fault = response_fault(raw)
    if fault:
        return {"http": http, "wall_s": wall, "tool_call": None, "class": fault, "detail": raw[:300]}
    payload = response_object(raw) or {}
    choice = (payload.get("choices") or [{}])[0]
    calls = (choice.get("message") or {}).get("tool_calls") or []
    name = ((calls[0].get("function") or {}).get("name") if calls else None) or None
    return {"http": http, "wall_s": wall, "tool_call": name,
            "class": state_of(name, choice), "detail": "",
            "finish": choice.get("finish_reason"), "usage": payload.get("usage") or {},
            "model_echo": payload.get("model")}


def probe_tier(tier: dict[str, Any], secrets: dict[str, str], timeout_s: int, max_tokens: int,
               retries: int, user_agent: str) -> dict[str, Any]:
    """Try each declared model in order; a model that answers a tool call makes the tier LIVE.

    A RETRYABLE class is retried up to `retries` times — a 5xx at the same budget, a truncation at DOUBLE
    the budget (a reasoning model that never reached the call because it was still thinking). A VERDICT
    class (CONTENDED / NO_CREDIT / NOT_ENABLED / AUTH / TIMEOUT) is never retried: it already answered.
    """
    key = str(secrets.get(str(tier["api_key_env"]), ""))
    attempts: list[dict[str, Any]] = []
    if not key:
        return {"tier": tier["id"], "state": "NO_SECRET", "attempts": attempts,
                "detail": f"{tier['api_key_env']} is absent from the secret store"}
    for model in tier["models"]:
        budget = max_tokens
        for attempt in range(1 + max(0, retries)):
            row = call(str(tier["base_url"]), key, str(model), timeout_s, budget, user_agent)
            row["model"] = str(model)
            row["attempt"] = attempt + 1
            attempts.append(row)
            if row["tool_call"]:
                return {"tier": tier["id"], "state": CLASS_OK, "live_model": str(model), "attempts": attempts}
            if row["class"] not in RETRYABLE_CLASSES:
                break          # a verdict: step past this model
            if row["class"] == CLASS_TRUNCATED:
                budget *= 2    # the instrument was starved, not the route
    return {"tier": tier["id"], "state": attempts[-1]["class"] if attempts else CLASS_UNKNOWN,
            "attempts": attempts, "detail": attempts[-1]["detail"] if attempts else ""}


def verdict(results: list[dict[str, Any]]) -> int:
    """0 a free tier is live; 1 every probeable tier refused; 2 nothing was probeable at all."""
    if not results:
        return VERDICT_UNKNOWN
    return VERDICT_FREE_LIVE if any(r["state"] == CLASS_OK for r in results) else VERDICT_PAID_REQUIRED


def do_probe(record: bool) -> int:
    """Probe the declared ladder in order and report the first tier that answers a tool call."""
    cfg = config()
    block = ladder(cfg)
    probe = block["probe"] or {}
    timeout_s = int(probe.get("timeout_s") or 0)
    max_tokens = int(probe.get("max_tokens") or 0)
    retries = int(probe.get("retries") or 0)
    user_agent = str(probe.get("user_agent") or "")
    if timeout_s <= 0 or max_tokens <= 0:
        raise SystemExit(f"FATAL ({WRITER}): {LADDER_KEY}.probe.timeout_s and .max_tokens must be positive")
    if not user_agent.strip():
        raise SystemExit(f"FATAL ({WRITER}): {LADDER_KEY}.probe.user_agent is ABSENT — a probe with no "
                         f"User-Agent reads a live edge-protected tier as AUTH (BUG-1175)")
    secrets = read_secrets(secret_store(cfg))
    tiers = [t for t in block["tiers"] if isinstance(t, dict)]
    probes = [t for t in tiers if probeable(t)]
    results: list[dict[str, Any]] = []
    # EVERY probeable rung is measured, not only the first that answers. Stopping at the first live tier
    # leaves the FALLBACK unproven precisely when it is needed — the day F1 starts refusing, a ladder that
    # never tested F2 would have to guess. The live tier is the FIRST rung that answered, in declared order.
    for tier in probes:
        results.append(probe_tier(tier, secrets, timeout_s, max_tokens, retries, user_agent))
    live = next((r["tier"] for r in results if r["state"] == CLASS_OK), None)
    code = verdict(results)
    print(f"cloud route health — ladder {SURFACE_REL}#{LADDER_KEY} (probe timeout {timeout_s}s)")
    for result in results:
        head = f"  {result['tier']:22s} {result['state']:<11s}"
        if result["state"] == CLASS_OK:
            print(f"{head} LIVE via {result['live_model']}")
        else:
            print(f"{head} {str(result.get('detail'))[:110]}")
        for attempt in result["attempts"]:
            usage = attempt.get("usage") or {}
            print(f"      {attempt['model']:38s} http={attempt['http']} {attempt['wall_s']:>6.2f}s "
                  f"class={attempt['class']:<11s} tool={attempt['tool_call']} "
                  f"in={usage.get('prompt_tokens')} out={usage.get('completion_tokens')}")
    named = [t["id"] for t in tiers if not probeable(t)]
    if named:
        print(f"  not probed (declared elsewhere, not re-read here): {named}")
    if code == VERDICT_FREE_LIVE:
        print(f"\nVERDICT free tier LIVE ({live}) — a cloud_eligible class can escalate at $0 right now")
    elif code == VERDICT_PAID_REQUIRED:
        print("\nVERDICT no free tier answered — the PAID rung is required (F3); top up or stay local")
    else:
        print("\nVERDICT UNKNOWN — no tier was probeable; the ladder declares no endpoint")
    if record:
        ledger = ROOT / str(block.get("ledger", "")).lstrip("@")
        if not block.get("ledger"):
            print("   NOT RECORDED: the ladder declares no ledger")
            return code
        ledger.parent.mkdir(parents=True, exist_ok=True)
        ledger.touch(exist_ok=True)
        row = {"schema_version": ROW_SCHEMA, "taken_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "verdict": code, "live_tier": live, "results": results, "gen_model": "none",
               "pipeline_commit": "n/a", "writer": WRITER}
        append_lines(ledger, [json.dumps(row, sort_keys=True)], writer=WRITER)
        print(f"  RECORDED -> {ledger.relative_to(ROOT)}")
    return code


def selftest() -> int:
    """Offline known-answer controls. Every control names the mistake it would catch."""
    failures = 0
    total = 0

    def control(name: str, got: Any, want: Any, why: str) -> None:
        nonlocal failures, total
        total += 1
        if got == want:
            print(f"  ok   {name}")
        else:
            failures += 1
            print(f"  FAIL {name}: got {got!r} want {want!r} — {why}")

    control("429 overload is CONTENDED", classify(429, '{"error":{"code":"1305","message":"overloaded"}}'),
            CLASS_CONTENDED, "conflating contention with a dead route makes the ladder skip a live tier")
    control("429 empty wallet is NO_CREDIT", classify(429, 'Insufficient balance or no resource package'),
            CLASS_NO_CREDIT, "a wallet fault must not be retried as contention")
    control("404 account-scoped is NOT_ENABLED",
            classify(404, 'Function abc: Not found for account xyz'), CLASS_NOT_ENABLED,
            "a catalogue model missing for THIS account is not a dead provider")
    control("402 is NO_CREDIT", classify(402, "no remaining credits"), CLASS_NO_CREDIT,
            "the HuggingFace signature must be named, not generalised")
    control("401 is AUTH", classify(401, "bad key"), CLASS_AUTH, "an auth fault must never look like contention")
    control("200 is OK", classify(200, ""), CLASS_OK, "the happy path must classify as OK")
    control("timeout is TIMEOUT", classify(None, "TimeoutError: read operation timed out"), CLASS_TIMEOUT,
            "a cold load must be one class, not UNKNOWN")
    control("probeable requires all three keys",
            probeable({"id": "x", "base_url": "u", "api_key_env": "K"}), False,
            "a tier missing `models` declares nothing to probe")
    control("paid pointer tier is not probeable", probeable({"id": "F3", "reaches": "@escalation"}), False,
            "the paid rung must not be probed from a block that declares no endpoint")
    control("live tier => FREE_LIVE", verdict([{"state": CLASS_OK}]), VERDICT_FREE_LIVE, "the happy ladder")
    control("all refused => PAID_REQUIRED", verdict([{"state": CLASS_CONTENDED}, {"state": CLASS_TIMEOUT}]),
            VERDICT_PAID_REQUIRED, "every free rung refused is a PAID state, not an UNKNOWN")
    control("nothing probed => UNKNOWN", verdict([]), VERDICT_UNKNOWN,
            "an empty ladder is unknowable, never a PAID claim")
    # ── the 2026-11-01 correction, in controls: a transient fault and a starved budget are not verdicts ──
    control("500 is SERVER_ERROR, not UNKNOWN",
            classify(500, '{"error":{"message":"Internal server error","code":500}}'), CLASS_SERVER_ERROR,
            "MEASURED: a live free rung read 0/3 because three probes hit a transient 500 and were believed")
    control("503 is SERVER_ERROR", classify(503, "upstream unavailable"), CLASS_SERVER_ERROR,
            "every 5xx is the provider breaking, never the route refusing")
    control("a starved 2xx is TRUNCATED, not UNKNOWN", state_of(None, {"finish_reason": "length"}),
            CLASS_TRUNCATED, "MEASURED: a reasoning model spent a 200-token budget thinking and read as broken")
    control("a 2xx with a tool call is OK", state_of("get_weather", {"finish_reason": "tool_calls"}),
            CLASS_OK, "the happy path must stay OK after the correction")
    control("server error is retryable", CLASS_SERVER_ERROR in RETRYABLE_CLASSES, True,
            "a momentary provider fault says nothing about the route")
    control("truncation is retryable", CLASS_TRUNCATED in RETRYABLE_CLASSES, True,
            "the instrument may grow its budget; the route did not refuse")
    control("contention is NOT retryable", CLASS_CONTENDED in RETRYABLE_CLASSES, False,
            "a 429 already answered: retrying it spends the wall clock and changes nothing")
    control("a timeout is NOT retryable here", CLASS_TIMEOUT in RETRYABLE_CLASSES, False,
            "a cold load is retried by the CENSUS (which has a cold_retry budget); the ladder is a fast "
            "decision instrument and must not spend 300 s deciding")
    # ── BUG-1175: the header set is a CLAIM, so it gets controls that fail on the mistake ──
    control("the probe sends the declared User-Agent", headers_for("k", "agent/1").get("User-Agent"),
            "agent/1", "MEASURED: with no User-Agent Groq answers 403 code 1010; four live routes read AUTH")
    control("the probe sends a bearer token", headers_for("k", "agent/1").get("Authorization"), "Bearer k",
            "an auth header dropped by a refactor would read as AUTH on every tier")
    try:
        headers_for("k", "   ")
        empty_ua_refused = False
    except ValueError:
        empty_ua_refused = True
    control("an EMPTY User-Agent is refused", empty_ua_refused, True,
            "a blank UA is the exact defect this control exists for: refusing beats sending nothing")
    # ── BUG-1551: a 2xx is NOT the answer, the BODY is - and the control is TWO-SIDED on purpose ──
    # The first body is the MEASURED one, verbatim, from the path one segment short of Z.ai's real endpoint.
    control("a 2xx carrying an error envelope is NOT OK",
            classify(200, '{"code":500,"msg":"404 NOT_FOUND","success":false}'), CLASS_ERROR,
            "MEASURED 2026-11-16: this exact body came back 200 from a URL that does not exist, so a "
            "status-line reader scored a WRONG PATH as a model that produced nothing (D-3273)")
    control("a 2xx carrying a wallet envelope keeps its class",
            classify(200, '{"code":1113,"msg":"Insufficient balance or no resource package","success":false}'),
            CLASS_NO_CREDIT, "a wallet fault must stay a wallet fault whether it arrives as 429 or as 200")
    control("a 2xx carrying an auth envelope keeps its class",
            classify(200, '{"success":false,"msg":"Unauthorized: invalid api key"}'), CLASS_AUTH,
            "an auth fault inside a 200 must never read as a model failure")
    control("a 2xx carrying an account-scoped envelope is NOT_ENABLED",
            classify(200, '{"success":false,"msg":"Function abc: Not found for account xyz"}'), CLASS_NOT_ENABLED,
            "the catalogue fault must survive the envelope path with its own name")
    control("a 2xx carrying the anthropic error type is a fault",
            classify(200, '{"type":"error","error":{"type":"not_found_error","message":"no such path"}}'),
            CLASS_ERROR, "the anthropic wire names its own fault shape; it must not need a second reader")
    control("a bare `detail` object under 2xx is a fault",
            classify(200, '{"detail":"Not Found"}'), CLASS_ERROR,
            "the FastAPI shape carries NO envelope key at all: an envelope-key test alone would score it as an "
            "empty answer, which is the same defect in a different costume")
    control("a non-JSON 2xx body is a fault", classify(200, "<html>502 Bad Gateway</html>"), CLASS_ERROR,
            "both wires answer JSON, so HTML under 2xx is a proxy page, never a completion")
    control("an EMPTY completion under 2xx is a MEASUREMENT, not a fault",
            classify(200, '{"choices":[{"message":{"content":""},"finish_reason":"length"}]}'), CLASS_OK,
            "MEASURED on this same rung: a 16-token budget was spent on reasoning_content and content came back "
            "empty - retrying that at double budget is CORRECT, so calling it a fault would lose a real reading")
    control("a real completion under 2xx is OK",
            classify(200, '{"choices":[{"message":{"content":"Vienna"}}]}'), CLASS_OK,
            "the happy path must still be the happy path")
    control("an anthropic message under 2xx is OK",
            classify(200, '{"type":"message","content":[{"type":"text","text":"Vienna"}]}'), CLASS_OK,
            "MEASURED 2026-11-16: this is the body the path that EXISTS returns, so the wire must read as answered")
    control("a 2xx with no body is still OK", classify(200, ""), CLASS_OK,
            "a caller that received no body is reading a status line; emptiness alone is not a fault claim")
    control("a body-carried fault is NOT retryable", CLASS_ERROR in RETRYABLE_CLASSES, False,
            "retrying a wrong path spends a free tier's cap to learn nothing (BUG-1551)")
    print(f"cloud_route_health selftest: {total - failures}/{total} controls")
    return 0 if failures == 0 else 1


def main(argv: list[str]) -> int:
    """CLI: exactly one of --probe / --selftest, with --record as an extra on --probe."""
    parser = argparse.ArgumentParser(description="Which cloud tier can answer right now, measured.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--probe", action="store_true", help="network: probe the declared ladder")
    group.add_argument("--selftest", action="store_true", help="offline known-answer controls")
    parser.add_argument("--record", action="store_true", help="append a receipt row to the declared ledger")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return do_probe(args.record)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
