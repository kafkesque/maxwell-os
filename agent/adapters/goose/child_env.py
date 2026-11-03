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
is a placeholder the tap accepts because the tap is not a provider. A reader that wants the endpoint reads where
it is written down; nothing here restates a configured number.

WHAT IT IS NOT. It does not launch anything, does not read the client's registry and does not decide whether a
child may be born — the door (scripts/check_free_tier_delegate.py) owns all three.
"""
from __future__ import annotations

#: goose's OpenAI-compatible provider reads these three names from the environment (measured 2026-11-03: with
#: all three set and no provider entry in a scrubbed HOME, `goose run --provider openai` reached the tap).
KEY_VAR = "OPENAI_API_KEY"
HOST_VAR = "OPENAI_HOST"
BASE_URL_VAR = "OPENAI_BASE_URL"

#: The wire path goose appends to the root it is given. Declared once so a caller cannot invent a second form.
WIRE_PATH = "/v1"

#: The credential a TAP accepts: a tap answers every request, so the value only has to be non-empty.
TAP_KEY = "tap"


def openai_wire_env(root: str, key: str = TAP_KEY) -> dict[str, str]:
    """Return the environment overlay that points a goose child at an OpenAI-wire endpoint `root`.

    `root` is the endpoint's origin (scheme, host, port) with NO wire path; the wire path is added here so the
    two forms goose reads cannot drift apart. The caller merges the result over its own environment.
    """
    trimmed = root.rstrip("/")
    return {KEY_VAR: key, HOST_VAR: trimmed, BASE_URL_VAR: f"{trimmed}{WIRE_PATH}"}
