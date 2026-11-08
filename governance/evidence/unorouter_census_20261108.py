"""unorouter_census_20261108.py — mint D-3398 (the third door) THROUGH write_guard.

WHY THIS FILE EXISTS AS A FILE. `config/decisions.yaml` is append_only, so a correction is a new record and never
an edit (D-2655, BUG-1149). The record's `files:` names the register it corrects; the RECEIPT names a writer, and a
receipt naming a writer that is not on disk is attribution to nothing (BUG-796). So the writer lives here.

WHAT IT RECORDS. One measured fact that changes a register and not a plan: the key this repository declared DEAD
under `novita` (sha8 7438ffac) authenticates at `https://api.unorouter.com/v1`, and the reason it read dead is that
the host had been written `unrouter` — one vowel short — while thirty OTHER hosts were scanned looking for it. The
census therefore moves from "two dead of three" to "three live of three". The ALLOCATION does not move, because the
first ceiling measured past authentication is a JURISDICTION consent gate, and consenting to where owner material is
processed is an owner act that no model may perform on the owner's behalf.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/unorouter_census_20261108.py
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

P = Path("config/decisions.yaml")
raw = P.read_text(encoding="utf-8")
assert canonical_text(yaml.safe_load(raw)) == raw, (
    "HEAD's registry is NOT its own canonical rendering - re-render it BEFORE minting, or this write would "
    "reformat records it does not own"
)

REC = {
    "id": "D-3398",
    "date": "2026-11-08",
    "state": "ACTIVE",
    "category": "GOVERNANCE / CENSUS CORRECTION / D-3273 / D-3396 / C3 / BUG-1175",
    "title": (
        "A KEY IS NOT DEAD UNTIL ITS OWN DOOR IS NAMED — sha8 7438ffac was declared DEAD after thirty hosts were "
        "probed, and the door was one vowel away (unorouter, not unrouter); the correction moves the CENSUS and not "
        "the ALLOCATION, because the first thing measured past authentication is a JURISDICTION consent gate and "
        "consent is the owner's act, not a model's"
    ),
    "bugs": ["BUG-1175"],
    "does_not_supersede": ["D-3396"],
    "files": ["config/escalation_policy.yaml", "config/decisions.yaml"],
    "description": (
        "config/escalation_policy.yaml#free_tier_census.blocked_without_key carried two rows that a single curl "
        "overturned. The `novita` row declared key sha8 7438ffac (51 chars) DEAD: 401 on a keyed chat call and 403 "
        "on novita's own balance endpoint, with the note that 'it is NOT a novita key, whatever its prefix "
        "suggests'. The `unrouter` row declared the provider itself nonexistent: api.unrouter.ai, unrouter.ai/api/v1 "
        "and api.unrouter.com all returned curl exit 000, and unrouter.com served an unrelated travel site. Both "
        "rows were right about their own evidence and wrong about the world, because the owner typed the host as "
        "`api.unorouter.com` — with the second 'o' — and that host answers 200, resolves, and AUTHENTICATES THE SAME "
        "KEY. Thirty hosts had been scanned to find a door that was one character away from a name already in the "
        "file. This is the second occurrence of one class: at blaze the door was named inside a 404 BODY; here it "
        "was named inside the owner's own sentence and was read as a typo to be normalised away."
    ),
    "decision": (
        "1. A CENSUS VERDICT OF DEAD IS A CLAIM ABOUT AN INSTRUMENT, NOT ABOUT A PROVIDER (D-3273). `DEAD` may be "
        "written only when the KEY was aimed at a door it declares. Where no door is declared the honest verdict is "
        "the one this file already has for the blaze key — UNMEASURABLE — because a key with no declared door cannot "
        "be falsified: it can only be missed. `blocked_without_key` is amended accordingly and both old rows are KEPT "
        "and marked SUPERSEDED rather than deleted, so a later reader can see that 'DEAD' once meant 'I could not "
        "find it' (D-3034). \n"
        "2. THE DOOR IS `https://api.unorouter.com/v1`, AND IT IS MEASURED, NOT READ. Auth was proved the only way it "
        "can be proved: a KEYED call with a model id that does not exist returns 404 model_not_found, which is "
        "checked before the model is resolved, whereas 401 does not discriminate (the BUG-1175 class — /v1/models "
        "answers 200 to a bogus key and to no Authorization header on several gateways). Catalogue: 342 ids, 182 "
        "carrying `:free`, including 1M-context seats, a free embedding shelf, a typesafe-decisions endpoint and "
        "search-grounded variants. \n"
        "3. THREE CEILINGS ARE MEASURED AND NONE OF THEM IS CAPACITY. RATE: response headers read ratelimit-limit 2, "
        "x-ratelimit-limit-minute 2, reset 46 s — 2 requests per MINUTE, 15x stricter than F0 groq's 30 rpm, so this "
        "door can carry no fan-out at any width (P4 permits one free child per rung; 2 rpm is tighter than the "
        "whole rung). LATENCY for one sentence: 3.11 s on gemini-3.6-flash:free (14.16 tok/s), 26.14 s on "
        "qwen3.5-9b:free (3.67 tok/s), 49.15 s on minimax-m3.1-flash:free (1.95 tok/s), against 0.16 s on F0 groq "
        "and 1–5 s on the local engine at $0. QUOTA: claude-haiku-5-5:free failed insufficient_user_quota with a "
        "NEGATIVE balance (-$0.001688), so the premium free lanes are already overdrawn and there is no per-key "
        "limits endpoint to schedule against (/v1/key, /v1/auth/key, /v1/credits, /v1/limits, /v1/me all 404). \n"
        "4. THE CONSENT GATE IS THE REAL FINDING, AND IT IS THE FIRST OF ITS KIND IN THIS REPOSITORY. unorouter names "
        "the JURISDICTION of the upstream that will actually serve the call: deepseek-v4-flash:free routes to "
        "inf/apiyi/shu (China); glm-5.3-flash:free to gkr, nvda (US) and chat (China); nemotron-3-ultra-550b-a55b:free "
        "to bm, kl (US), nvda (US) and trp (UK); claude-opus-5 to CN-19, CN-04, CN-21, CN-22, CN-23 and HK-01. "
        "Accepting one issues a BROAD, ONE-TIME grant that 'covers every model these providers serve'. That is a "
        "data-residency decision, and it binds the owner, so it is an OWNER ACT: no model may click it on the "
        "owner's behalf, because a signature that binds the owner belongs to the owner (the D-2898/D-2939 shape, "
        "applied to a consent URL instead of a golden anchor). Until the owner decides, the usable free surface on "
        "this door is gemini-3.6-flash:free ALONE. \n"
        "5. A DOOR IS NOT A FAMILY. gpt-oss-120b:free here is the same weights family as the local "
        "gpt-oss-20b-MXFP4-Q8 that holds the R5 gate seat, so it can never serve as R5's cross-family second "
        "opinion however different the invoice looks. R5 is a statement about WEIGHTS, not about hosts: routing a "
        "generator to a gateway and its verifier to the same weights over a different URL is the exact self-review "
        "the rule forbids, wearing a costume. \n"
        "6. THE CENSUS MOVES, THE ALLOCATION DOES NOT (D-3396 stands). Three live doors buy three seats that C3 "
        "forbids the repo workload to touch — a free tier is assumed to retain and may train, so it may carry only "
        "what a SOURCE can vouch for. Nothing on the critical path becomes faster: the remaining tasks still run on "
        "the LOCAL engine, whose measured lever is 2.20x aggregate at width 6 (D-3395), not on any of these. What "
        "this door adds is a SECOND source-vouched 1M-context seat for the market-research lane — a candidate "
        "recorded now and NOT wired until BUG-1340 builds that lane and its `measured:` door cell exists. \n"
        "7. A KEY SUPPLIED IN A SHAPE THAT NO DOOR ACCEPTS IS NOT A THIRD DOOR. A 28-character string containing a "
        "slash (sha8 b765e2ad) returns 401 invalid_api_key on unorouter and on blaze under BOTH Bearer and x-api-key, "
        "so it is a dashboard/session token or a different service. It is recorded as measured-and-rejected and NO "
        "HOST SCAN IS RUN to guess which service issued it: clause 1 is the reason, and guessing is what produced the "
        "row this record corrects."
    ),
    "verification": (
        "Every figure above is re-derivable in one command and none of it is remembered. AUTH: a keyed POST to "
        "/v1/chat/completions with model `__no_such_model__` returned HTTP 404 "
        "{\"error\":{\"code\":\"model_not_found\"}} with a request id, on host api.unorouter.com, while "
        "api.unrouter.ai, unrouter.ai/api/v1 and api.unrouter.com each returned curl exit 000. CATALOGUE: a keyed GET "
        "/v1/models returned 342 ids; 182 contain ':free' (180 end with it, 2 are ':free[1m]'). SEATS: twelve free "
        "seats were probed at temperature 0.0 with one fixed sentence-length question and max_tokens 96 — three "
        "answered 200 (gemini-3.6-flash:free 3.11 s, 23 in / 44 out; qwen3.5-9b:free 26.14 s, 28 in / 96 out; "
        "minimax-m3.1-flash:free 49.15 s, 196 in / 96 out), seven returned 403 consent_required naming provider "
        "jurisdictions, one returned 403 insufficient_user_quota with balance -$0.001688, one returned 429 "
        "channel:empty_response. RATE: the qwen3.5-9b:free response headers carried ratelimit-limit 2, "
        "ratelimit-remaining 1, ratelimit-reset 46, x-ratelimit-limit-minute 2. LIMITS ENDPOINTS: /v1/key, "
        "/v1/auth/key, /v1/credits, /v1/limits and /v1/me each returned 404 Invalid URL. THE SECOND STRING: "
        "sha8 b765e2ad returned 401 invalid_api_key on api.unorouter.com and api.blazeapi.org/paid/v1 under both "
        "header schemes. THE CENSUS: check_config_duplicate_keys reports 161 files scanned with no duplicate keys "
        "after the amendment, and the block still parses to 18 rows with `unrouter` DEAD, `unorouter` WATCH, "
        "`novita` DEAD-marked-superseded and `three_keys_recensus` WATCH. What this record does NOT verify is any "
        "CLAIM ABOUT CAPABILITY: one probe per id is not a capability measurement (D-3295), so no model on this door "
        "is called good or bad here — only reachable, priced at a latency, and gated."
    ),
    "rationale": (
        "The alternative was to leave the census as it stood and treat the owner's curl as a curiosity, on the "
        "grounds that the door was already declared dead and the workload does not need it. That is the shape this "
        "repository keeps paying for: a register that is confidently wrong is worse than one that is honestly "
        "unmeasured, because the next sitting reads the verdict and does not re-probe. The concrete cost of the old "
        "row is measurable — it caused a key to be counted as capacity LOST when it was capacity MISFILED, and it "
        "would have caused the same key to be reported dead to the owner a second time. Clause 1 is written as a "
        "rule about the WORD `DEAD` rather than as an apology because the failure was in the verdict's grammar, not "
        "in the probe: every individual reading in that row was correct. Clause 4 is deliberately NOT a decision to "
        "decline the door. It says who may accept the terms — the owner — because the terms are about where the "
        "owner's material is processed, and a model that accepts them has exercised a right it does not hold."
    ),
}

doc = yaml.safe_load(raw)
before = len(doc["decisions"])
doc["decisions"].append(REC)
text = canonical_text(doc)
rep = write_document(
    P,
    text,
    writer="governance/evidence/unorouter_census_20261108.py",
    owned_keys={OWNED_ANY},
    backup=True,
)
print(rep)
after = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
assert len(after) == before + 1, f"expected {before + 1} records, got {len(after)}"
assert after[:-1] == yaml.safe_load(raw)["decisions"], "an EXISTING decision changed - aborting"
print(len(after), [d["id"] for d in after[-3:]])
