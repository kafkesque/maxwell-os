"""decisions_registry_mint_3395_3396.py - mint D-3395 and D-3396 THROUGH write_guard.

Same path as governance/evidence/decisions_registry_mint_20261108.py, and for the same reason: the
registry-receipt commit rail (BUG-796) refuses bytes that are not the post-image of a journalled write, so
a record appended by hand is a record with no attribution. This renders the whole registry through
write_guard.canonical_text (the DECLARED width from config/artifact_ownership.yaml, so BUG-1149's
width-120 re-render cannot repeat) and writes it with OWNED_ANY, which is what a whole-file regeneration
must declare (D-401). The assertion below proves HEAD's registry is already canonical, so the diff this
produces is the two new records and nothing else.
"""
import sys
from pathlib import Path

sys.path.insert(0, ".")
import yaml

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document

P = Path("config/decisions.yaml")
raw = P.read_text(encoding="utf-8")
doc = yaml.safe_load(raw)
before = canonical_text(yaml.safe_load(raw))
assert raw == before, "HEAD's registry is NOT its own canonical rendering - re-render it BEFORE minting"

D3395 = {
    "id": "D-3395",
    "date": "2026-11-08",
    "state": "ACTIVE",
    "category": "ENGINEERING / ENGINE / FAN-OUT / BUG-492 / BUG-1357 / D-3005 / D-3034 / D-3273 / T-143 / C12 / C16 / C24",
    "title": "THE FAN-OUT CAP'S SCHEDULING MODE IS A MEASUREMENT NOW — this host BATCHES (2.20x aggregate at width 6, 1.26x at width 3), so the cap of 3 is kept for MEMORY and the width-6 gain is recorded as an UNEXPLOITED LEVER rather than spent",
    "bugs": ["BUG-1357"],
    "does_not_supersede": ["D-3005"],
    "files": [
        "config/engine.yaml",
        "scripts/check_engine_batching.py",
        "governance/engine_batching.jsonl",
        "justfile",
        "config/task_register.yaml",
    ],
    "description": (
        "engine.fanout.max_parallel has been 3 since it was written and NOBODY measured what it buys. The two "
        "possible worlds license opposite caps: under CONTINUOUS BATCHING concurrent requests share decode steps, "
        "so a wider wave is the only aggregate-throughput lever the engine has and the cap exists for RAM; under a "
        "SERIAL QUEUE a wider wave takes proportionally longer and buys nothing but latency and prefill pressure. "
        "The repository carried a prior for the second world and its evidence was a single figure - a 3.88x "
        "WALL-CLOCK reading on a three-wide local wave - which is an observation about latency, not about "
        "throughput. MEASURED 2026-11-08 with a purpose-built control (scripts/check_engine_batching.py, fixture "
        "Qwen3-4B-Instruct-2507-4bit, 192 tokens per request, identical work on both legs, warm-up discarded, four "
        "runs): a three-wide wave returns 1.23-1.30x the aggregate throughput of the same three requests run one "
        "at a time (576 tok in 11.7-12.1 s serial against 9.1-9.7 s concurrent), and a six-wide wave returns "
        "2.17-2.27x (1152 tok in 23.8-25.1 s serial against 10.6-11.0 s concurrent). A serial queue returns about "
        "1.00x at EVERY width, so 2.24x is decisive: this host batches. The declared mode was `serial` and it was "
        "WRONG. The instrument itself was wrong on its first run in a way worth keeping: two rounds read 1.56x and "
        "1.23x, their median 1.40x was reported as a clean `continuous`, and one of those two readings was inside "
        "the undecided band - a verdict assembled out of a direction the instrument never observed, and the 1.56x "
        "was the model still warming. Both defects are now mechanisms: one discarded warm-up call, and a rule that "
        "EVERY round must land on the same side of the band or the instrument answers CANNOT DECIDE."
    ),
    "decision": (
        "1. THE MODE IS DECLARED AND HAS ONE HOME. config/engine.yaml#engine.batching declares `mode` (serial | "
        "continuous), the implemented `modes` list, `cap_home` (a POINTER at fanout.max_parallel, never a second "
        "copy of 3) and `cap_basis`, which NAMES the reason the cap has its value so a measurement can contradict "
        "it (D-3034). A mode read anywhere else is a defect.\n"
        "2. THE MODE IS AN EXISTENTIAL CLAIM AND THE CAP IS A SEPARATE ONE. Does concurrency pay HERE at ANY width "
        "- one decisive width settles it, because a queue cannot fake 2.24x. Does the DECLARED width pay - that is "
        "judged from the rounds taken AT the cap. Conflating them is how a 1.26x reading at width 3 was read as "
        "`this engine queues` while width 6 returns 2.24x.\n"
        "3. THE CAP IS NOT RAISED, AND THE REASON IS NAMED. cap_basis: memory. A fan-out child is a whole agent "
        "CONVERSATION, not a completion, so widening the wave multiplies the COMPUTE-BOUND half (prefill) and the "
        "adaptive prefill throttle that evicts residents (BUG-803, BUG-950). The 2.20x therefore belongs to a "
        "BOUNDED-CALL pool (a task recipe with `mode: oneshot`) and may not be spent on the conversation pool. "
        "Only `cap_basis: throughput` makes a machine-checkable claim, and only that claim can red.\n"
        "4. THE CONTROL IS THE ONLY THING THAT MAY MOVE THE CAP, AND IT REDS IN BOTH DIRECTIONS. Declared serial "
        "with a batching measurement is a STALE DECLARATION (D-3034); declared continuous with a queueing "
        "measurement is the same defect mirrored. Between the two thresholds the answer is CANNOT DECIDE (exit 2), "
        "loud and not red, because a gate forced to a verdict on an undecided ratio invents a reading (D-3273).\n"
        "5. A READING IS BUILD-SCOPED AND AGE-SCOPED. Every receipt carries the engine build (0.7.3, 3574 at this "
        "writing) and the control reports a previous reading as HISTORICAL - not citable - when the build moved or "
        "the reading is older than the declared age. An engine app install invalidates the reading by itself, which "
        "is the same mechanism BUG-1016 built for the architecture oracle.\n"
        "6. THE READING RATIO IS VOID WHEN THE LEGS DID UNEQUAL WORK. Composite tokens on the two legs must agree "
        "within a declared tolerance or the instrument answers CANNOT DECIDE: a ratio over unequal work is "
        "arithmetic on nothing."
    ),
    "verification": (
        "selftest PASS on every branch of the verdict rule (a queue, a batch, both contradictions, the undecided "
        "band, both band edges INCLUSIVE, cap_basis memory never reds, cap_basis throughput reds on a paying wave, "
        "a cap with no reading cannot decide, side_of reads direction without guessing). SEEN TO FAIL IN THE "
        "DIRECTION THAT MATTERS: with `mode` mutated to `serial` the live control exited 1 - 'declared serial but "
        "measured continuous at 2.24x - the declaration has gone STALE' - and the config was restored "
        "byte-identically afterwards (cmp clean) and the selftest re-read PASS. Repeatability MEASURED across four "
        "consecutive runs: width 3 = 1.23, 1.25, 1.26, 1.27, 1.28, 1.30x; width 6 = 2.17, 2.20, 2.24, 2.27x. "
        "Wired as `just engine-batching` (deliberately NOT in the health recipe: it spends about 2 minutes of "
        "engine wall clock and writes a receipt, so it belongs where its reading is visible - BUG-492)."
    ),
    "rationale": (
        "The alternative was to raise the cap to 6 on the strength of 2.20x and call it a fast-track. That would "
        "have been a MEASUREMENT SPENT ON THE WRONG RESOURCE: the ratio was taken with a small model and short "
        "prompts, while the thing the cap governs is a wave of agent contexts whose prefill is what evicts "
        "residents. The number is real and it is recorded precisely so it can be spent LATER, by a pool that is "
        "bounded by construction, behind the memory gate T-143 exists to build. Recording an unexploited lever is "
        "not the same act as ignoring one, and the difference is that this record can be checked."
    ),
}

D3396 = {
    "id": "D-3396",
    "date": "2026-11-08",
    "state": "ACTIVE",
    "category": "GOVERNANCE / COST / FREE TIER / SOVEREIGNTY / ROLE ASSIGNMENT / D-3350 / D-3351 / D-3109 / D-3161 / D-3284 / C3 / C12 / C27",
    "title": "ONE OF THE THREE DOORS IS REAL AND NONE OF THEM FAST-TRACKS THE REPO WORKLOAD — a free tier may carry only what a SOURCE can vouch for, so it buys the market-research lane and a PRIVACY-lane continuation past 2026-12-06, and the clock does not reset when the vendor does",
    "bugs": ["BUG-1340"],
    "does_not_supersede": ["D-3109", "D-3350", "D-3351"],
    "files": [
        "config/escalation_policy.yaml",
        "config/engine.yaml",
        "scripts/check_engine_batching.py",
        "governance/engine_batching.jsonl",
    ],
    "description": (
        "The owner asked a second time whether the three owner-supplied keys can become extra free rungs and what "
        "they can be used FOR together with the three most capable free models already identified. The CENSUS "
        "stands as measured and is not restated here (config/escalation_policy.yaml#free_tier_census."
        "blocked_without_key: blazeapi authenticates at https://api.blazeapi.org/paid/v1 with 19 genuinely free "
        "ids; xkiro authenticates on its Free plan with a small Mistral/Cohere line and no Qwen anywhere in its "
        "69-id catalogue; the novita-class key answers 401 on every door tried and 403 on its own balance endpoint, "
        "so it is not a novita key; unrouter does not resolve to a gateway at all). What is NEW here is the "
        "ALLOCATION question, and the answer turns on a fact that is not about capability: of the workload still "
        "open, the material that is PUBLIC is a small minority. The corpus, the golden rows, the buglog, the session "
        "plans and the code are all proprietary, and task_class_routing already puts code_generation, code_review, "
        "classification, execution and delegation in local_mandatory. So the free tier cannot touch the bulk of "
        "the remaining workload at any price, and the only lever that does move that bulk was measured in the same "
        "sitting: 2.20x aggregate throughput from local batching (D-3395), against 10-60 s per free-tier call."
    ),
    "decision": (
        "1. THE DOORS ARE SEATS, NOT RANKINGS. Per door, the most capable FREE model is named for the seat it can "
        "actually hold: blazeapi / free/qwen3.8-max (10-27 s, correct on both discriminative probes) as the "
        "deep_analysis model with the best latency, free/glm-5.2 (43-63 s) as the stronger QUALITY model when the "
        "answer is the deliverable, free/deepseek-v3.2 (56-59 s) as the R5 CROSS-FAMILY second opinion, and "
        "free/minimax-m3.1-flash (3.9-9.5 s) as the fast rung; xkiro / mistralai/mistral-large-2512 (1.1-1.8 s) as "
        "a fast deep_analysis rung on its Free plan; F0 groq / gpt-oss-20b (0.16 s) stays the fast_substep rung; F1 "
        "nvidia / nemotron-3-ultra-550b (7.57 s, 1M ctx) stays the strongest and fastest free deep_analysis and the "
        "only long_context rung. These are SEATS: one probe per id is not a capability measurement (D-3295), and no "
        "door receives a rung on latency alone.\n"
        "2. THE BOUNDARY DECIDES THE ALLOCATION, NOT THE CATALOGUE. A free tier is assumed to retain and may "
        "train, so it may carry ONLY non-proprietary material (free_cloud_ladder.sovereignty_rule). The remaining "
        "work that qualifies is exactly: market research over public sources, technique and benchmark comparison, "
        "generic second opinion on public documentation. The work that does NOT qualify is every repo-derived "
        "artefact, including the re-anchor goldens and every bug or task record. A plan that routes any of the "
        "second list to a free rung is re-pricing C3 as C1, and C3 outranks C1.\n"
        "3. NO RUNG IS WIRED UNTIL THE KEY IS READABLE BY AN INSTRUMENT. A tier declared without a resolvable "
        "secret is reported NO_SECRET by scripts/cloud_route_health.py and may never be counted as capacity "
        "(BUG-492/D-3273). MEASURED 2026-11-08: the owner-supplied keys exist in no file this repository can read "
        "- .env carries DEEPSEEK_API_KEY and BRAVE_API_KEY only, and the declared secret home is a keychain blob "
        "whose `-w` reveal does not return in a non-interactive child (BUG-1351). So the wiring step is a "
        "credential step, and it is the OWNER's.\n"
        "4. THE EXPIRY IS A PROPERTY OF THE PERMISSION, NOT OF A VENDOR. D-3350's exception lapses 2026-12-06 and "
        "the standing lane underneath it does not: after that date scripts/lib/free_fanout_plan.free_tier_lane "
        "returns PRIVACY, which admits only provenance a SOURCE can vouch for and REFUSES an assertion-only brief. "
        "A new door therefore does NOT reset the clock - blaze and xkiro are new accounts holding the same "
        "class of permission, and reading a vendor swap as a renewal would be the exact drift the date exists to "
        "prevent. Continuing the WINDOW lane past the date needs a NEW owner word, not a new key.\n"
        "5. THE FAST-TRACK ORDER IS LOCAL FIRST, AND IT IS MEASURED. For the remaining workload: local width "
        "(D-3395, 2.20x at $0) then local model seats then the paid conductor then, last and only for public "
        "material, the free tier. The free tier is a CONTINUITY and CONTENT reserve, not a throughput reserve: its "
        "median call is 10-60 s against 1-5 s for the same probe on the local engine, and its quota is already "
        "partly spent on this account (free/glm-5.3 answers upstream_error asking the owner to replenish).\n"
        "6. WHAT SURVIVES 2026-12-06 IS NAMED, so nobody has to re-derive it: the PRIVACY lane (source-vouched "
        "non-proprietary material - which IS the market-research lane, because a feed or a paper is a source), the "
        "local engine at $0, and the paid conductor. What does not survive is a hand-authored brief and any "
        "repo-adjacent prose."
    ),
    "verification": (
        "The census readings are the ones already on the register and were taken 2026-11-08 at temperature 0.0 on "
        "two probes (a discriminative KV-cache question and a strict-JSON one); free/deepseek-v4.1-flash and "
        "free/claude-haiku-4.5 FAILED the strict-JSON probe and are therefore not named as seats. The post-expiry "
        "behaviour is already mechanised and fixture-tested on both sides of the date (T-346: "
        "scripts/free_tier_delegate_selftest.py drives free_tier_lane with a literal clock, including the "
        "undeclared-lane and unparseable-date faults). The NO_SECRET path is declared in "
        "scripts/cloud_route_health.probe_tier and returns a row, never a crash and never a green. The local "
        "comparison figure is D-3395's live receipt (governance/engine_batching.jsonl)."
    ),
    "rationale": (
        "The owner is not wrong that three more doors are usable - one of them is, and two are not, and that was "
        "already measured. The thing worth saying plainly is that wiring them would NOT move the remaining "
        "workload, because the remaining workload is repo work and repo work is what the boundary forbids. Saying "
        "yes to the doors and no to the inference ('yes, we can use them; no, not for this') is the only answer "
        "that survives contact with the next reader, and it is also the only one that does not spend the owner's "
        "time on a credential step that buys 10-60 s per call against a local engine that just measured 2.20x."
    ),
}

doc["decisions"].extend([D3395, D3396])
assert [d["id"] for d in doc["decisions"]][-2:] == ["D-3395", "D-3396"], "the two records are not the tail"
text = canonical_text(doc)
rep = write_document(P, text, writer="governance/evidence/decisions_registry_mint_3395_3396.py",
                     owned_keys={OWNED_ANY}, backup=True)
print(rep)
