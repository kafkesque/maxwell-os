#!/usr/bin/env python3
"""THE ONE HOME of "how a goose CHILD is pointed at an OpenAI-compatible endpoint by environment".

WHY THIS FILE EXISTS (measured 2026-11-03, BUG-1220). `scripts/check_free_tier_delegate.py --probe` births a
real child and records the request it constructs by standing a local tap in front of it. Pointing that child at
the tap means naming goose's own environment knobs, and those names are HARNESS-SPECIFIC: the core may not learn
them. `config/agent_surface.yaml#adapter` states the rule this file satisfies — "a harness-specific file, path,
provider binding or env var belongs here or nowhere" (D-3037) — and `scripts/check_agent_surface.py` R2 enforced
it the moment the names appeared in a rail script: "BINDS a client and is neither inside a declared adapter root
nor in the register". The remedy the rail names first is to move the binding into the adapter root, which is what
this module is. The alternative — declaring the site `owed` against a task row — would have carried a permanent
debt marker for what is a legitimate, permanent mechanism (an instrument must be able to aim its subject).

WHAT IS DECLARED HERE AND WHAT IS NOT. The knob NAMES are goose's, so they live in the goose adapter and nowhere
else (C12: one home per fact). No VALUE is declared: the endpoint root arrives as an argument, and the credential
is a placeholder the tap accepts because the tap is not a provider. The WIRE a provider speaks is NOT declared
here either — that is a fact about the delegation policy and lives at
`config/escalation_policy.yaml#free_delegate_gate.tiers[].child_wire`, so a second copy here would be exactly the
two-homes defect this repository keeps paying for.

TWO PROVIDERS, MEASURED ONE CHILD EACH (2026-11-03, scrubbed HOME, tap in front, `--max-turns 1`):

  `--provider openai`  reads OPENAI_BASE_URL (and OPENAI_HOST) + OPENAI_API_KEY, posted /v1/chat/completions
  `--provider zai`     reads ZAI_BASE_URL + ZHIPU_API_KEY,              posted /v1/messages  (Anthropic shape)

The second line cost a failed birth to learn: the first attempt exported ZAI_API_KEY and the child answered
"missing required key ZHIPU_API_KEY". An env overlay that guesses is a door that cannot open, so the table below
records what the binary ASKED FOR rather than what the provider's name suggests.

THE ENVIRONMENT IS THE ONLY CREDENTIAL A SCRUBBED CHILD USES, and that is a reading, not a preference. MEASURED
2026-11-03, two sides of the same question, no model asked anything it could not answer:
  variable PRESENT and DELIBERATELY INVALID -> the request reaches the vendor, which answers 401 "Invalid API Key"
  variable ABSENT (`env -i`, scrubbed HOME)  -> goose stops BEFORE the network: "missing required key NVIDIA_API_KEY"
So the value this module overlays is the value that gets used, and an absent one does not fall back to the client's
own store. That is what makes an overlay authoritative — and why the door refuses to birth a child whose declared
variable is absent, empty, or is the instruction's own placeholder.

WHAT IT IS NOT. It does not launch anything, does not read the client's registry and does not decide whether a
child may be born — the door (scripts/check_free_tier_delegate.py) owns all three.
"""
from __future__ import annotations

#: The credential a TAP accepts: a tap answers every request, so the value only has to be non-empty.
TAP_KEY = "tap"

#: Per-provider env contract, measured. `base_url_path` is the path goose appends to the root it is given, and it
#: differs by wire: the OpenAI client appends /chat/completions to a `.../v1` base, the Anthropic client appends
#: /v1/messages to a bare origin. `host` exists only where goose reads a separate host variable.
WIRE_ENV: dict[str, dict[str, str]] = {
    "openai": {"base_url": "OPENAI_BASE_URL", "host": "OPENAI_HOST", "key": "OPENAI_API_KEY",
               "base_url_path": "/v1"},
    "zai": {"base_url": "ZAI_BASE_URL", "key": "ZHIPU_API_KEY", "base_url_path": ""},
}


def wire_env(provider: str, root: str, key: str = TAP_KEY) -> dict[str, str]:
    """Return the environment overlay that points a goose child using `provider` at an OpenAI/Anthropic endpoint.

    `root` is the endpoint's origin (scheme, host, port) with NO wire path. An unknown provider RAISES rather
    than returning a partial overlay: a child born with half its contract bound measures something nobody asked
    about, and the caller (the door) turns this into CANNOT MEASURE (C16).
    """
    declared = WIRE_ENV.get(provider)
    if not declared:
        raise KeyError(f"no measured env contract for provider '{provider}' "
                       f"(have {sorted(WIRE_ENV)}) - refusing to aim a child by guess")
    trimmed = root.rstrip("/")
    overlay = {declared["key"]: key, declared["base_url"]: f"{trimmed}{declared['base_url_path']}"}
    if declared.get("host"):
        overlay[declared["host"]] = trimmed
    return overlay
