# GROKBOT FIELD NOTES — WHAT IS WORTH ADOPTING (owner-approved read, 2026-11-16)

Scope: the "GrokBot" ecosystem is xAI's *Grok Bot* platform plus a very large prompt/share-catalog tail (1,250
repos matched `github.com/search?q=grokbot`). Every repo named below was read through the GitHub API, not from
memory; star counts and push dates are as returned on 2026-11-16.

## The census, and the verdict per row

| repo | ★ | what it is (verified) | verdict |
|---|---|---|---|
| `najmuzzaman-mohammad/gawkbot` | 1,577 | Go, self-hosted agent teammates + microapps; "human approval gate on everything it sends"; runs local | **REJECT as architecture.** The approval-gate pattern is already stronger here (owner-gate register + the five doors). Nothing to import. |
| **`unicodef1wn/grokbot-field-notes`** | 710 | Rules, playbooks, and a **failure log** from a 72-hour live build; `ANTIPATTERNS.md` (20 KB, 34 named failures), `agents/VERIFICATION.md`, `AGENTS.md` | **ADOPT: the failure taxonomy only** (below). Authorship claims ("SpaceX engineers") are unverifiable and were not relied on. |
| `kydlikebtc/awesome-grokbot`, `sit-in/awesome-grokbot-playbooks`, `majiayu000/awesome-grok-bot` | 172–499 | Link/share catalogs ("1,894 live shares", "6,688 shares") | **REJECT.** No engineering content. |
| `cobusgreyling/grok-bot-templates` | 142 | Spec + **"Bot Ready score"** ("stop pasting vibes, design the bot") | **REFERENCE only.** A readiness score is the one thing the QUALIFIED/PROVISIONAL axis lacks. Adding a third scoring axis today is bloat; parked, not adopted. |
| `serenakeyitan/agent-org-chart` | 188 | Portable agent org charts | **REJECT.** `config/model_roles.yaml` is the same artifact, stricter. |
| `CelestoAI/celesto`, `runta-dev/errand`, `nickvasilescu/grokbot-clone`, `personalagentproxy/proxy` | 143–1,421 | Cloud-hosted agent runtimes | **REJECT.** Hosted compute by construction — direct C3 (sovereign) / C1 ($0 marginal) conflict. |

## What their 34 named antipatterns add to THIS repo's vocabulary

Read against our own class inventory (BUG-492 control-that-never-fires; D-3034 one-fact-two-homes; D-3273
remedy-reachable-from-the-red; BUG-1515 ruler asymmetry). Most of their list is already ours, and several are ours
in a stronger form. **Three are genuinely new to our vocabulary, and one of them indicts a red we already have:**

1. **"The launch-day path wasn't the tested path" (their #13).** We have exactly this red and have been treating it
   as one of twenty: `check_boundary_rehearsal.py` (53.5 s, rc 1) exists to exercise the WRITE BOUNDARY AT A REAL
   COMMIT. A rail green in a rehearsal and red in production is the failure they spent a day of a launch on. This
   re-ranks that red from "one of 17" to **a top-5 red**, on outside evidence.
2. **"'Urgent' makes agents skip steps" (their #3).** Not a rail — a rule. Our sitting has been a live example: the
   owner's urgency is highest precisely when a step gets skipped, and the two failed calibration runs (BUG-1519) are
   that antipattern with a timestamp. **Codified as a standing rule** (below), because no instrument can detect it.
3. **"Announced before it worked" (their #31).** The cure is already mechanical here (a claim is an rc, and rc=2 is
   loud-not-pass), but it is worth naming: a *message* is not evidence. Their launch-day version of this is why the
   note exists at all.
4. **"Too many bots" (their #6) — the one that argues AGAINST us.** 156 ladder subjects, 13 families, 1,619
   decisions, 1,360 bugs. A control surface that big is itself a failure mode: nobody holds the whole map, so each
   session re-derives a fraction. This is the third independent argument for **T-447 (tier the ladder)**, and the
   first from outside the repo.
5. Their **VERIFICATION.md** independently states our four oldest rules — deterministic CLI, exits non-zero on
   failure, prints what it did, safe to run repeatedly — plus one we should borrow verbatim: *"there is one command
   that puts the app in a known state"*. We have one command that puts the LADDER in a known state
   (`run_ladder --collect`) and it costs 1,218.6 s, which is why it is not in anyone's reflex. Same sentence, one
   layer down, still unpaid.

## Codified rules (standing, no rail can enforce them)

- **URGENCY DOES NOT LOWER THE BAR.** An urgent request is answered with the same measurement, or with an explicit
  statement of what was skipped and why. A remedy that names a command but not its SIZE is a skipped step wearing
  the costume of an instruction (BUG-1519).
- **A MESSAGE IS NOT EVIDENCE.** A fix is announced only with the rc and the reading that shows it, never with the
  intention that it now works.
- **A CONTROL SURFACE HAS A BUDGET.** Every new rail, role or register must name what it RETIRES or which tier it
  joins; growth without retirement is antipattern #6.

## Not adopted, and why that is deliberate

No governance framework, no agent platform, no scoring rubric, no playbook. The only durable engineering content in
that ecosystem for this repo's purposes is a failure log — which is the same artifact this repo already produces
1,360 times over, and which is only useful when the classes are mapped, not when they are copied.
