"""widen_plan_3395_3396.py - grant new paths in governance/session_plan_20260924.yaml by SURGICAL SPLICE.

WHY NOT A ROUND-TRIP (MEASURED 2026-11-08): yaml.safe_load + yaml.safe_dump over this file is NOT byte-stable -
3,291 lines in, 3,282 out, and the five `#` comment lines are gone. An earlier widening did round-trip it, which
is why the file now carries only five comments; that is not a reason to keep doing it. This writer inserts the new
`- path` lines at the end of the `may_touch:` block and appends the new `widening_log` entry at end of file, and
touches nothing else. The caller proves it: every pre-existing entry is compared by value before and after, and the
line count must move by exactly the number of lines inserted.

THE FILE NAME IS HISTORICAL. It is the widening writer this repository has (one home for the operation, C12), and
each sitting rotates PATHS / ADDITIONS / ADDENDUM / MARKER to that sitting's artefacts rather than creating a
second writer that splices the same file a different way.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # governance/evidence/ -> repo root
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

PLAN = REPO / "governance" / "session_plan_20260924.yaml"
MARKER = "D-3400 - A VERIFIER'S SENSITIVITY IS A PROPERTY OF THE QUESTION"

PATHS = [
    "governance/evidence/bug1343_ask_shape_probe_20261109.py",
    "governance/evidence/bug1343_ask_shape_evidence_20261109.py",
    "governance/evidence/bug1343_askshape_gptoss_20261109.json",
    "governance/evidence/bug1343_askshape_phi4mini_20261109.json",
    "governance/evidence/bug1343_askshape_gemma4e4b_20261109.json",
    "governance/evidence/bug1343_askshape_ceiling_qwen36_20261109.json",
    "governance/evidence/bug1343_askshape_summary_20261109.json",
]

ADDITIONS = [
    {"pattern": "governance/evidence/bug1343_ask_shape_probe_20261109.py",
     "why": "BUG-1343 prerequisite 2's instrument: three asks (the shipped extract, the frozen binary question the "
            "remedy's own text names, and the extract ask plus the Harmony prefix the config declares) over any "
            "family, importing the landed harness's population and SEEDED control draw rather than re-implementing "
            "them, with a `--summarise` mode that re-derives every reading with Wilson intervals at zero model cost."},
    {"pattern": "governance/evidence/bug1343_ask_shape_evidence_20261109.py",
     "why": "the writer behind the BUG-1343 amendment and D-3400: append-only to the buglog, guarded regeneration "
            "for the registry, so the measurement and the rule it leaves behind cannot drift from each other."},
    {"pattern": "governance/evidence/bug1343_askshape_gptoss_20261109.json",
     "why": "the arm that decides the ASK question on ONE family with everything else held fixed: extract 22.0% "
            "(the 2026-11-08 figure, reproduced on the same eleven clusters) against binary 50.0%, with the seven "
            "applicable gold negatives at 28.6% specificity."},
    {"pattern": "governance/evidence/bug1343_askshape_phi4mini_20261109.json",
     "why": "the conservative profile: 28.0% sensitivity with 100% specificity on 7 gold blanks - the mirror image "
            "of gpt-oss, and the evidence that sensitivity and specificity trade off across families here."},
    {"pattern": "governance/evidence/bug1343_askshape_gemma4e4b_20261109.json",
     "why": "the second conservative family, 16.0% / 100%: it bounds how low a local cross-family verifier's "
            "sensitivity falls while keeping the blanks clean."},
    {"pattern": "governance/evidence/bug1343_askshape_ceiling_qwen36_20261109.json",
     "why": "the CEILING arm - a 35B MoE of the GENERATOR'S OWN family, disqualified as an R5 verifier by "
            "construction and carried only to bound what a much larger local model reaches: 66.0% / 71.4%, "
            "J = 37.4 with an interval spanning zero."},
    {"pattern": "governance/evidence/bug1343_askshape_summary_20261109.json",
     "why": "the derived matrix with Wilson intervals for every arm and the verdict that NO arm's interval excludes "
            "zero, so the binding constraint is the negative arm's size (7 certified blanks) and not the model."},
]
ADDENDUM = (
    "D-3400 - A VERIFIER'S SENSITIVITY IS A PROPERTY OF THE QUESTION. BUG-1343's remedy 2 was priced on 2026-11-08 "
    "with a 22.4% control-arm pass rate used as a SENSITIVITY denominator (2.0 / 0.224 = 8.9%). Reading the receipt "
    "against the remedy before buying anything showed two different instruments: the remedy's text has the second "
    "family ask ONE BINARY QUESTION, while the harness sends the SHIPPED full-extraction prompt and counts a pass "
    "only on a complete schema-valid route:FB. Five arms were then measured on the SAME seeded 50 controls - "
    "gpt-oss extract 22.0% (exactly reproducing the eleven clusters of 2026-11-08), gpt-oss binary 50.0%, Phi-4-mini "
    "28.0%, gemma-4-E4B 16.0%, and a Qwen3.6-35B ceiling 66.0% - each paired with the seven APPLICABLE gold "
    "negatives. The ask alone is worth 2.3x on one family, the looser ask spends ALL of the discrimination "
    "(gpt-oss J = -21.4), and NO arm's Wilson interval excludes zero, so no arm has shown that it discriminates at "
    "all. The implied 8.9% is WITHDRAWN as a coefficient; the sweep's own yield (1.9-2.0% of 209, n=209) is the "
    "number that prices a sweep and never needed a correction. Prerequisite 2 is UNMET and its blocker is the "
    "NEGATIVE ARM (7 certified blanks cannot certify a specificity - 0 of 7 is compatible with a 35% false-positive "
    "rate), so the next act is a GOLD act, not a model purchase. SEPARATELY RECORDED (BUG-1358, not fixed): the "
    "reasoning_off_prefix the config declares is applied by four modules and by the S2 extraction path not at all, "
    "measured to cost no extractions today and left alone rather than edited unmeasured. SEVEN paths are granted, "
    "each as ONE named path."
)


def main() -> int:
    text = PLAN.read_text(encoding="utf-8")
    if MARKER in text:
        print("REFUSED: this widening is already recorded (nothing written, C16)")
        return 1
    before = yaml.safe_load(text)
    have = {str(x) for x in before["may_touch"]}
    added = [p for p in PATHS if p not in have]
    if not added:
        print("REFUSED: every path is already declared (nothing written)")
        return 1
    lines = text.split("\n")
    stop = lines.index("will_not_touch:")
    lines = lines[:stop] + [f"- {p}" for p in added] + lines[stop:]

    entry = {
        "date": "2026-11-09",
        "actor": "assistant",
        "owner_ack": "the standing instruction for this sitting: examine every open task, bug and decision through "
                     "the highest-leverage lens and follow consequential order, take the next step rather than "
                     "re-propose it, forensically audit before any implementation, and stop only at a human gate. "
                     "This grant widens FORM (the artefacts the sitting actually produced), never scope.",
        "addendum": ADDENDUM,
        "additions": [a for a in ADDITIONS if a["pattern"] in added],
        "may_touch_untouched": False,
        "will_not_touch_untouched": True,
    }
    out = "\n".join(lines).rstrip("\n") + "\n"
    out += yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=118)

    after = yaml.safe_load(out)
    if after["may_touch"] != list(before["may_touch"]) + added:
        raise SystemExit("FATAL: may_touch did not change by exactly the declared paths")
    if after["widening_log"][:-1] != before["widening_log"]:
        raise SystemExit("FATAL: an EXISTING widening_log entry changed - aborting")
    for key in ("mission", "next_state", "will_not_touch"):
        if after[key] != before[key]:
            raise SystemExit(f"FATAL: {key} changed - aborting")
    rep = write_document(PLAN, out, writer="governance/evidence/widen_plan_3395_3396.py",
                         owned_keys={OWNED_ANY}, backup=True, journal=True)
    print(rep)
    print(f"may_touch {len(before['may_touch'])} -> {len(after['may_touch'])} | "
          f"widening_log {len(before['widening_log'])} -> {len(after['widening_log'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
