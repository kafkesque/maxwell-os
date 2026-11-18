# Topic sweep: `topic:ai-security` and `topic:bug-bounty` (2026-11-18)

Owner question, verbatim: *"have you in my previous query checked all the link what should/must be
adapted, utilized and or referenced among those as well: github.com/topics/ai-security,
github.com/topics/bug-bounty"*

**Honest answer: no.** The previous turn measured both populations and added SIZED ranked-query
feeds to `feed.opml`, and that is all it did. It read the topic pages' star counts and did not read
a single repository. This note is the missing read. Two of the verdicts below changed because of it.

Authority: D-3575 (REFERENCE-DO-NOT-ADOPT for the offensive-security bundle family),
BUG-1501 / D-3161 / D-3509 (a topic feed must carry its measured population).

## 1. The populations, measured (not the page)

| topic | total_count | a topic page shows | share |
|---|---|---|---|
| `ai-security` | 7,704 | 20 | 0.26% |
| `bug-bounty` | 4,138 | 20 | 0.48% |

Both are SAMPLES BY CONSTRUCTION, which is why `feed.opml` carries each as a RANKED QUERY
(`sort=stars&order=desc&per_page=30`) with the population in the title, never the topic URL.

## 2. `topic:ai-security` — top 18 by stars, read on 2026-11-18

| repo | stars | verdict | why |
|---|---|---|---|
| usestrix/strix | 76,501 | REJECT | autonomous pentest agent; no subject in a knowledge pipeline (C28) |
| KeygraphHQ/shannon | 52,046 | REJECT | AI pentester; same |
| The-Art-of-Hacking/h4cker | 30,252 | REJECT | list of offensive resources; no instrument |
| **NVIDIA/SkillSpector** | 26,799 | **REFERENCE** | pre-install scanner for agent SKILLS: malicious patterns, prompt injection, data exfiltration, supply chain. Maxwell's analogue is the `workflow-audit` skill (a census of doors) — same shape, so nothing to adopt, but it validates the gate order: scan BEFORE adoption |
| openai/codex-security | 14,094 | REJECT | CLI/SDK for source vulnerability scanning; Maxwell has no application code to scan |
| elementalsouls/Claude-BugHunter | 11,170 | already ruled (D-3575) | one pattern adopted: `config/defect_classes.yaml` |
| We5ter/Scanners-Box | 9,219 | REJECT | scanner index |
| **beenuar/AiSOC** | 8,225 | **REFERENCE** | "a replayable decision ledger for every agent step", MITRE ATT&CK triage, no API keys. Maxwell already keeps `r5_reviews.jsonl`, `receipts`, `MUTATION_JOURNAL` — the transferable property is REPLAYABILITY, and this repo is the cheapest published statement of what that requires |
| **Tencent/AI-Infra-Guard** | 7,547 | **REFERENCE** | agent/skill/MCP scan + jailbreak eval. Independent confirmation that the skill+tool surface is where agent risk concentrates |
| FlorianBruniaux/claude-code-ultimate-guide | 6,475 | REJECT | vendor-specific guide |
| qybaihe/bla | 6,132 | REJECT | unexplained |
| awarexone/Agentic-Bug-Hunter | 5,991 | REJECT | same family as D-3575's subject |
| **Giskard-AI/giskard-oss** | 5,955 | **REFERENCE** | evaluation & testing library for LLM AGENTS, incl. `rag-evaluation`. Maxwell's eval surface is `config/eval_integrity.yaml` + `model_eval_suite`; this is the vocabulary to borrow when a suite needs a named failure mode |
| **nolabs-ai/nono** | 5,043 | **REFERENCE** | zero-trust agent runtime sandboxing, MCP-aware |
| microsoft/PyRIT | 4,941 | REFERENCE (weak) | automated AI red-teaming scans; the *falsifiability* lesson (below), not the attack content |
| theori-io/copy-fail-CVE-* | 4,092 | REJECT | single CVE write-up |
| **yvgude/lean-ctx** | 3,955 | **REFERENCE** | context gateway: select task-relevant context, inspect recorded evidence, MCP/hook/proxy paths. Directly maps to Maxwell's token economy |
| CyberStrikeus/CyberStrike | 3,631 | REJECT | offensive platform |

## 3. `topic:bug-bounty` — top repos by stars, read on 2026-11-18

| repo | stars | verdict | why |
|---|---|---|---|
| Hack-with-Github/Awesome-Hacking | 125,930 | REJECT | an index of indexes |
| swisskyrepo/PayloadsAllTheThings | 82,762 | REJECT | payload catalogue; attack content (C28) |
| maurosoria/dirsearch | 15,095 | REJECT | web path scanner |
| nahamsec/Resources | 12,354 | REJECT | link list |
| yogeshojha/rengine | 8,955 | REJECT | recon automation |
| six2dez/reconftw | 8,388 | REJECT | recon automation |
| LasCC/HackTools | 7,124 | REJECT | toolkit index |
| Awesome-OSINT-List | 4,676 | REJECT | link list |
| skerkour/black-hat-rust | 4,468 | REJECT | offensive book/code |
| afrog | 4,462 | REJECT | scanner |
| pry0cc/axiom | 4,442 | REJECT | distributed scan infrastructure |
| samugit83/redamon | 3,436 | REJECT | autonomous exploitation; the ONE transferable idea (surface→graph) is already D-3117's shape |
| Armur-Ai/Pentest-Swarm-AI | 3,260 | REJECT | swarm orchestration; Maxwell's delegate fanout is not a security subject |
| dwisiswant0/awesome-oneliner-bugbounty | 3,218 | REJECT | link list |
| danieldurnea/FBI-tools | 2,746 | REJECT | OSINT tool list |

**`topic:bug-bounty` yields ZERO adoptions and zero references.** The topic is defined by the
subject (a bounty programme), and Maxwell has no bounty programme. The one genuinely transferable
idea in the whole topic — a *catalogue of defect classes*, triage gates, dedup against known
reports — was already taken from the one repo in the other topic that organises by failure shape
(D-3575). Sweeping 4,138 repos for a second statement of the pattern Maxwell already adopted is the
cost without the benefit.

## 4. The three transferable patterns, checked against what Maxwell already has

| pattern | source | Maxwell's existing instrument | adopt? |
|---|---|---|---|
| scan an agent skill/tool BEFORE adoption | SkillSpector, AI-Infra-Guard | `workflow-audit` skill (a census of doors) | no - already present, same shape |
| a replayable decision ledger for every step | AiSOC | `r5_reviews.jsonl`, `governance/receipts/`, `MUTATION_JOURNAL.jsonl`, `write_guard` journals | no - present, but NOT audited for replayability |
| a context gateway that selects task-relevant context and inspects evidence | lean-ctx | `stage5` retrieval, bge-m3 + RRF (D2176) | no - a different layer; the measurable part is token cost |

So: **0 adoptions, 3 already-covered patterns, 4 references worth reading once each.** The refusal
reason is the same in all three cases: Maxwell does not lack the mechanism, it lacks the
MEASUREMENT that the mechanism is doing its job. That is also the whole content of BUG-1604 filed
alongside this note.

## 5. The one thing this sweep suggests that is cheap and new

`AiSOC`'s ledger and `lean-ctx`'s gateway both sell *auditability of what context was handed to the
model*. Maxwell has never measured **the token cost of its own boot surface**: `CONSTITUTION.md` +
`governance/AGENT_RULES.md` + project hints are read at session start, every session, and nobody
knows their size. That is a measurement, not an adoption, and it is the honest version of what
these two repos are selling. Recorded as a candidate, not taken — it has no owner and no bug yet,
and this note does not mint a decision for it.

## 6. What this note deliberately does NOT do

It does not mint a decision. D-3575 already holds the family ruling (REFERENCE, DO NOT ADOPT) and
the AGENT_RULES rule at line 99 says extending an entry is preferred to minting one. A sweep that
found nothing to adopt should leave the register's decision count unchanged — a decision is a
commitment, and "we looked and declined" is a note, not a commitment.
