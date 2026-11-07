---
name: workflow-audit
description: Maxwell OS tool and extension CENSUS — measures which doors and servers actually answer before anything is adopted, then writes a verdict table with a reason per row. Use when asked to audit tools, find a tool for a problem, or before adopting ANY skill or extension.
---

# Workflow Tool Audit — Maxwell OS (repaired 2026-11-07, BUG-1339 step 3)

The original file could never load: it had no frontmatter, it named a recipe that does not exist
(`just health-check`), it wrote to a directory that does not exist (`audit/workflow-scan/`), and two of
its five scan doors are measured dead. A dead file written in the imperative present tense is worse than
a missing one, so it is rewritten against readings rather than intentions.

## Trigger

On demand only: "audit tools" / "find a tool for X" / "should we adopt Y". goose loads a skill when a
request matches its description, so this file makes no claim to run automatically.

## The rule this skill exists to enforce

**CENSUS BEFORE ADOPTION.** A capability added to a layer that has not been counted is how `feed.opml`
reached 69 declared subscriptions with no consumer (`BUG-1337`) and how the skill layer itself reached
2-of-6 files that can never load (`BUG-1339`). Count first; adopt second; classify always.

**A DECLARATION IS NOT A READING.** Every door in the list below carries the measurement that puts it
there. Do not add a row without one, and do not trust a row older than the thing it describes.

## Live doors — measured 2026-11-07 from this machine, unauthenticated (BUG-1340)

| door | shape | reading |
|---|---|---|
| `hn.algolia.com/api/v1/search?query=...` | query | 200 / 9,203 B — keyless, answers today |
| `api.stackexchange.com/2.3/search/advanced` | query | 200 / 21,032 B — keyless |
| `github.com/<owner>/<repo>/releases.atom` | listing | 200, 8 live feeds already declared in `feed.opml` |
| `bing.com/news/search?format=rss` | listing | 200 / 8,489 B |
| `reddit.com/r/<sub>/.rss` | listing | 200 / 122,770 B — **one request per 40 s** (`x-ratelimit-reset: 40`) |
| `public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed` | listing | 200 / 29,704 B — keyless |
| `goose-docs.ai/servers.json` | census | 200 / 29,571 B — the 57-server extension catalogue, machine-readable |
| `goose-docs.ai/llms.txt` | index | 200 / 5,588 B — every docs page as a `.md` twin |

**Refused by measurement, not by preference:** `reddit.com/r/<sub>/search.json` 403; Bluesky `searchPosts`
403 (an HTML WAF page, not a JSON error); `x.com` free mirrors 451/403/503; YouTube results pages and
`github.com/topics/<x>` are HTML, NOT feeds. An anonymous client is served a LISTING of a publisher it
can already name and refused a QUERY it composes — that asymmetry decides which machine to build.

## The procedure

1. **Name the problem in one sentence**, and check `governance/buglog.md` for an existing entry. A tool
   found for a problem nobody logged is a solution looking for a defect.
2. **Census what is already installed** before adding anything: `python3 scripts/goose_profile.py --check`
   (28 declared extensions, 9 profiles, every one classified with a `why`), and `python3 scripts/measure_extension_cost.py`
   for the per-request token cost in `governance/evidence/`.
3. **Probe the candidate's door** with `curl -sS -m 20 -o /dev/null -w '%{http_code} %{size_download}\n' <url>`
   and record the numbers. No row without a reading.
4. **Score it against the iron rules**, not against its README: paid or non-local (C1/C3), a second home
   for a fact this tree already stores (`memory`/`knowledge_graph_memory`/`beads` are all REFUSED as a
   third knowledge store next to SQLite+Parquet), or a rival implementation of a rail that already exists
   (`gov-check-sync` was retired for exactly this, `BUG-1339`).
5. **Adopt only by the sanctioned route**: `python3 scripts/goose_profile.py --adopt` registers an arrival
   into QUARANTINE granting NOTHING; the classification (`always` / `on_demand` / `never`) with a `why` is
   a decision, and a quarantined extension is refused by every profile until one is written (D-3060).
6. **Write the verdict where it is read**: an ACCEPTED tool needs a decision record (D-number) and its
   `config/extension_profiles.yaml` entry; a scan that finds nothing is recorded in `temp/`, never in a
   governance file.

## Report shape

```
# Tool census — YYYY-MM-DD
| candidate | door | reading | iron-rule verdict | decision |
```
Then: accepted (with the D-number), deferred (with what would change it), refused (with the rule that
refused it). A refusal with a reason is the most valuable row in the table — it stops the next sitting
from re-litigating it.

## Guardrails

- **Never auto-apply.** Classification is an owner act (D-3060).
- **Never add a door without a 200.** A dead door in a census file is the `feed.opml` defect.
- **Never restate a measured number in a second place.** Point at the receipt (`governance/evidence/`)
  instead of copying the value; a cost that lives in two places is wrong in one of them (C12).
- **No paid-only tool** without an explicit owner decision, and none at all while the balance is the
  binding constraint.
