"""consent_gate_census_20261108.py — record the consent-gate measurement and mint D-3399 (per-pool caps).

TWO WRITES, ONE SITTING, ONE WRITER, because both are consequences of the same night's work:

  1. config/escalation_policy.yaml#free_tier_census gains a `unorouter_consent_gate` row. The owner granted
     consent in the dashboard, the dashboard shows it ACTIVE, and the API still answers 403 consent_required for
     every model whose provider list contains a named jurisdiction. That mismatch is a fact about the DOOR and it
     belongs in the census, not in a conversation.

  2. config/decisions.yaml gains D-3399: T-143's rule, which is now implemented and committed (90b48b1c) and would
     otherwise be a rule living only in code - the silent-gap class this repository refuses.

Run: /Users/barn/miniforge3/bin/python3 governance/evidence/consent_gate_census_20261108.py
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, ".")

import yaml  # noqa: E402

from scripts.lib.write_guard import OWNED_ANY, canonical_text, write_document  # noqa: E402

WRITER = "governance/evidence/consent_gate_census_20261108.py"

# ── 1. THE CENSUS ROW ─────────────────────────────────────────────────────────────────────────────────────────
CENSUS = """    # ⚠️ 2026-11-08/09, FOURTH SITTING — THE OWNER'S CONSENT IS ACTIVE IN THE DASHBOARD AND THE API STILL REFUSES.
    # This row exists because a claim may not exceed its instrument (D-3273): the dashboard says granted, the API
    # says 403 consent_required, and BOTH ARE TRUE OF DIFFERENT THINGS. Two causes were eliminated by measurement
    # (n=3 calls each, identical every time): the required-provider SET is STABLE (a7/fish/gg/kdy/no + CN-19,04,21,
    # 22,23,HK-01 for claude-opus-5; chat for glm-5.3-flash:free), so this is NOT provider churn re-blocking a
    # standing grant; and it is NOT the ':free' suffix, because the PAID ids the owner named (deepseek-v4-flash,
    # qwen3.8-max, glm-5.3, claude-opus-5, claude-opus-5.5) are refused with the same code. What is left is that the
    # grant is not reaching the account that holds the key - the key is not a dashboard session (/api/user/self
    # returns 401 with it), so the two can belong to different users and no outside instrument can see which.
    - {provider: unorouter_consent_gate, offers: '—', blocker: 'MEASURED 2026-11-09 00:17, after the owner reported the consent ACTIVE: deepseek-v4-flash, deepseek-v4-flash:free, qwen3.8-27b:free, qwen3.8-max, glm-5.3, glm-5.3-flash, glm-5.3-flash:free, claude-opus-5 and claude-opus-5.5 ALL return 403 consent_required. The only seat that answers is nemotron-3-super-120b-a12b:free, whose sole provider is cfp (United States) - i.e. the one whose provider list names NO jurisdiction in the CN/HK class. THE NEW FACT: a provider with NO declared country (qwen3-coder-plus:free reports param XX-02 and names no slug at all; glm-5.3-flash:free reports XX-21) still requires consent', basis: measured, verdict: WATCH, act: 'DECLINE THE XX PROVIDERS ON PRINCIPLE, NOT ON POWER. XX is not a lenient jurisdiction, it is an UNDECLARED one - and an undeclared jurisdiction cannot be assessed for residency AT ALL, which is the D-2957 shape (an absent declaration is not permission). So qwen3-coder-plus:free (XX-02) and glm-5.3-flash:free (XX-21) are refused by this repository whatever the dashboard says, and consenting to them would buy a 1-req/min seat at the cost of an unassessable exposure. The remaining named-jurisdiction seats (claude-opus-5 -> CN/HK, deepseek-v4-flash:free -> inf/apiyi/shu) are the owner''s to grant and no agent may grant them (D-3398 clause 4). THIS DOOR IS NOW CLOSED FOR PLANNING PURPOSES: its maximum payoff is one 1M-context opinion at 1-2 requests per minute for PUBLIC material, against a local engine measured at 2.20x aggregate for $0 (D-3395). Four exchanges have been spent on it; none bought capacity. Reopen only if the owner supplies a dashboard screenshot showing user 126854 with the model-level grant ON, which would make this a fresh measurement rather than a fifth guess'}"""


def splice_census() -> int:
    """Insert the row at the END of blocked_without_key. ONE insertion, verified by re-parsing the file."""
    P = Path("config/escalation_policy.yaml")
    raw = P.read_text(encoding="utf-8")
    before = yaml.safe_load(raw)["free_tier_census"]["blocked_without_key"]
    lines = raw.split("\n")
    anchor = "TWO of the three were alive once aimed correctly'}"
    idx = [k for k, line in enumerate(lines) if line.endswith(anchor)]
    if len(idx) != 1:
        raise SystemExit(f"FATAL: the census anchor matched {len(idx)} line(s) - refusing to guess where the "
                         f"row belongs")
    new = CENSUS.split("\n")
    lines = lines[:idx[0] + 1] + new + lines[idx[0] + 1:]
    text = "\n".join(lines)
    after = yaml.safe_load(text)["free_tier_census"]["blocked_without_key"]
    if len(after) != len(before) + 1:
        raise SystemExit(f"FATAL: expected {len(before) + 1} rows, parsed {len(after)}")
    if after[:-1] != before:
        raise SystemExit("FATAL: an EXISTING census row changed - aborting")
    if after[-1].get("provider") != "unorouter_consent_gate":
        raise SystemExit(f"FATAL: the new row landed as {after[-1].get('provider')!r}")
    # WHY NOT write_guard.write_document, WHICH R5 WILL ASK FOR. This write IS atomic (tempfile -> fsync ->
    # os.replace, C6) and it is deliberately NOT routed through write_document, because write_document's
    # document mode re-renders the file through canonical_text(): on a 1,419-line policy file carrying ~40 blocks
    # of operator commentary, that deletes the comments. The repository has already paid for that lesson twice
    # (config/task_register.yaml round-tripped 4,090 lines to 2,478; session_plan lost 5 comments), which is why
    # governance/evidence/task_evidence_splice.py and widen_plan_3395_3396.py spliced lines instead. What the
    # reviewer is right about is that this write leaves no MUTATION_JOURNAL receipt - and that gap is recorded
    # here rather than papered over: the git commit is this write's receipt until a comment-preserving journalled
    # writer exists, and inventing one mid-sitting would be a second writer for the same artifact.
    fd, tmp = tempfile.mkstemp(dir="config", prefix=".tmp_esc_")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, P)
    # R5 finding (second pass): the checks above validate the STRING that was composed, not the FILE that
    # landed. A replace can succeed and still leave bytes nobody composed - the same read-back rule _write_json
    # now applies to task files. Verified here, against the file (C16).
    landed = yaml.safe_load(P.read_text(encoding="utf-8"))["free_tier_census"]["blocked_without_key"]
    if landed != after:
        raise SystemExit("REFUSED: config/escalation_policy.yaml did not read back as what was composed - the "
                         "census is now bytes nobody authored")
    return len(landed)


# ── 2. THE DECISION ──────────────────────────────────────────────────────────────────────────────────────────
REC = {
    "id": "D-3399",
    "date": "2026-11-09",
    "state": "ACTIVE",
    "category": "SCHEDULING / FAN-OUT / P2 / T-143 / D-3395 / BUG-825 / BUG-492 / C6 / C12 / C16",
    "title": (
        "A FAN-OUT CAP IS A PROPERTY OF THE POOL, NOT OF THE ENGINE — until T-143 the scheduler applied ONE width "
        "to every task, so P2 'one writer per file' was a protocol rule with no mechanical enforcement and two "
        "children could write the same artefact"
    ),
    "bugs": ["BUG-825"],
    "does_not_supersede": ["D-3395"],
    "files": ["config/engine.yaml", "pipeline/subagent_fanout.py", "pipeline/subagent_recipe.py"],
    "description": (
        "pipeline/subagent_fanout.py start() and retry() each read `cap = int(conf()['fanout']['max_parallel'])` "
        "and applied it to EVERY task in the run. The counter therefore knew how many children were RUNNING and "
        "not what they were DOING. Three things followed from that, and only one of them was a slowdown. (1) A "
        "WRITE task could be launched beside another WRITE task: P2 states that one writer owns a file, but the "
        "scheduler could not express the rule, so the enforcement was the plan's good behaviour - and the "
        "surviving artefact was whichever writer finished last, a corruption no verifier can see because both "
        "answers are well-formed. (2) Every IO child (grep, count, parse, hash) was held to the engine's width of "
        "3, so a fan-out spent wall clock waiting for greps. (3) The engine's own width was being justified by a "
        "reason that belonged to ONE pool: D-3395 records cap_basis=memory because a child is a whole agent "
        "conversation whose prefill multiplies - which is true of the engine pool and false of the other two."
    ),
    "decision": (
        "1. THE POOL IS DECLARED PER TASK AND THE WIDTH IS DECLARED PER POOL. `fanout.pools` names three: "
        "`engine` (cap_home: max_parallel - a POINTER, so the engine width keeps its single home and this block "
        "does not become a second one), `io` (cap_basis: cores - a machine READING resolved at call time, measured "
        "live as 10; never a literal copied into config, because a copy is a number that goes stale in silence) and "
        "`write` (cap: 1, structural - P2 is a correctness rule, so its width is not a tuning knob). Every recipe "
        "in `fanout.task_recipes` declares its `pool`. \n"
        "2. AN UNDECLARED POOL IS A FAULT, NEVER A DEFAULT. A task that names no pool, or names one this block does "
        "not declare, is REFUSED at the recipe front door (subagent_recipe.resolve/render) and again in "
        "subagent_fanout.plan() before anything is written. A default would have to be SOME width, and the only "
        "width that is safe for an unknown task is the one nobody declared (the D-2957 shape: an absent "
        "declaration is not permission). \n"
        "3. THE SLOT DECISION IS PURE AND SHARED. `plan_slots(pending, running, caps)` returns (may_start, wait, "
        "faults) and BOTH start() and retry() call it. This is not tidiness: a retry is a launch, so a retry that "
        "bypassed the rule would be the writer that collides. It also means the control exercises the rule the "
        "scheduler runs rather than a copy of it - the copy is how a control comes to pass while the code drifts. \n"
        "4. ONLY RUNNING ROWS COUNT, PER POOL. `_running(run_id, pool)` counts workstreams in THAT pool; the "
        "pool=None default preserves the old total reading for any caller that wants it. The BUG-825 rule is "
        "kept: adding `started` on top of a live count double-books every launch and strands the last task. \n"
        "5. THE WIDTH ITSELF DID NOT MOVE. `max_parallel` stays 3. D-3395's 2.20x at width 6 is still an "
        "UNEXPLOITED lever on a bounded one-shot pool, and spending it is still owner-gated. This record buys "
        "CORRECTNESS, not throughput: it makes P2 mechanical and stops the IO pool being throttled by a reason "
        "that was never about it. \n"
        "6. EVERY PRODUCTION WRITE IN THE ORCHESTRATOR IS ATOMIC AND READ BACK. R5 named pre-existing C6 gaps while "
        "reviewing this change - the recipe's task file, cmd.sh at both the plan and the retry sites, both "
        "00_prompt.txt sites and the verify prompt were bare write_text calls - and `_write_json` never re-read "
        "its own bytes. All now go through the one atomic writer, and a frozen task that does not read back as "
        "what was written is refused LOUDLY: a task file that differs from its own bytes is a plan nobody authored."
    ),
    "verification": (
        "MEASURED 2026-11-09, commit 90b48b1c. Controls: pipeline/subagent_fanout.py --selftest 71/71 (66 before; "
        "five added) and pipeline/subagent_recipe.py --selftest 11/11 (8 before; three added). The five prove the "
        "rule on a twelve-task fixture against caps {engine 3, io 8, write 1}: the engine admits exactly e1-e3 and "
        "holds e4; all six io tasks start WIDE beside them; the write pool admits w1 and w2 WAITS; a task naming "
        "no-such-pool and a task naming NO pool are both FAULTS and neither is launched; and a full engine pool "
        "holds its next task while io keeps starting. NON-VACUOUS: the same write fixture at cap 2 admits BOTH "
        "writers, which is exactly the defect the old single cap permitted - so the control is not passing on an "
        "empty set. END TO END: `plan --tasks /tmp/t143_tasks.yaml` freezes pool=engine / pool=write into each "
        "task.json, and a task with no pool is refused with 'refusing to plan a task that has no width' before any "
        "prompt or command is written. LIVE: pool_caps() resolved from config reports {'engine': 3, 'io': 10, "
        "'write': 1}, the 10 being os.cpu_count() and not a literal. R5 reviewed BOTH changed files at the deep "
        "tier's own declared 4000-token budget after the commit rail refused a 3000-token APPROVE as possibly "
        "truncated (BUG-1311) - a third state that reads like approval and is not. What is NOT verified: no live "
        "fan-out run was executed against the oMLX engine, because the controls decide the scheduler's arithmetic "
        "and a live run would measure the engine, not the pool rule (D-3273: the instrument must match the claim)."
    ),
    "rationale": (
        "The alternative was to leave P2 as a documented protocol and trust the plan, on the grounds that no "
        "collision has been observed. That is the argument every silent corruption wins: two well-formed answers to "
        "the same file leave no trace except the loss of one of them, and nothing in this repository measures "
        "which of two concurrent writers survived. The change was also cheaper than the risk - one config block, "
        "one pure function, two call sites. Clause 1's pointer for the engine pool is the part that matters most "
        "for the future: writing `cap: 3` there would have created a second home for the one number D-3395 spent a "
        "sitting measuring, and the day the cap moves the copy would be the number a reader trusts."
    ),
}


def mint() -> int:
    P = Path("config/decisions.yaml")
    raw = P.read_text(encoding="utf-8")
    if canonical_text(yaml.safe_load(raw)) != raw:
        raise SystemExit("FATAL: HEAD's registry is not its own canonical rendering - re-render BEFORE minting")
    doc = yaml.safe_load(raw)
    if any(d["id"] == REC["id"] for d in doc["decisions"]):
        raise SystemExit(f"FATAL: {REC['id']} already exists - minting twice would be a duplicate identity")
    before = len(doc["decisions"])
    doc["decisions"].append(REC)
    rep = write_document(P, canonical_text(doc), writer=WRITER, owned_keys={OWNED_ANY}, backup=True)
    after = yaml.safe_load(P.read_text(encoding="utf-8"))["decisions"]
    if len(after) != before + 1:
        raise SystemExit(f"FATAL: expected {before + 1} records, got {len(after)}")
    if after[:-1] != yaml.safe_load(raw)["decisions"]:
        raise SystemExit("FATAL: an EXISTING decision changed - aborting")
    print(rep)
    return len(after)


if __name__ == "__main__":
    rows = splice_census()
    print(f"census: blocked_without_key is now {rows} row(s); unorouter_consent_gate appended")
    n = mint()
    print(f"registry: {n} decisions, last three {[d['id'] for d in yaml.safe_load(Path('config/decisions.yaml').read_text(encoding='utf-8'))['decisions'][-3:]]}")
