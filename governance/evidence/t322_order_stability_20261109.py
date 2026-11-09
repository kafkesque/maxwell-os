"""t322_order_stability_20261109.py - how much does the SEATED reviewer's verdict move when nothing changes? (T-322)

THE QUESTION, AND WHY IT IS NOT ACADEMIC. Every commit passes the R5 gate, and the gate's ceiling is
expressed in items: `false_approve <= 0.10` over 24 REJECT-gold items tolerates exactly TWO. Two
candidates were separated on 2026-11-09 by exactly that scale - the incumbent's 1 false approve against
the candidate's 3 - so the whole ranking rests on a difference of two items. BUG-1364 measured ONE
disagreement in NINE draws across two fixed subjects and left T-322 to say what that means. If a
verdict flips between identical calls, then a two-item difference is not automatically a ranking, and
every ceiling in this repository has to be read beside the seat's own noise.

WHAT THIS MEASURES, declared before any draw so neither the subset nor the pass condition can be chosen
after the flips are seen:
  * SUBJECT: gpt-oss-20b-MXFPQ4-Q8, the SEATED deep reviewer. Not the parked candidate - this is a fact
    about the seat that is in use.
  * SUBSET: 8 items, chosen by SORTED ID and nothing else - the first 4 REJECT-gold ids and the first 4
    APPROVE-gold ids. A hand-picked subset would be a sampled judgement about which items "look"
    borderline; a sorted head is arbitrary and therefore unfittable.
  * DRAWS: 3 rounds x 8 items = 24 calls, temperature 0.0, the declared deep budget, one draw per item
    per round.
  * ORDER: each round presents the SAME eight items in a ROTATED order (round r starts at item r), so the
    measurement covers both questions at once - does the same item get the same verdict twice, and does
    an item's POSITION in the sequence change it (the engine keeps a prefix cache and reuses it across
    calls, so sequence is a real variable, not a theoretical one).
  * METRIC: per item, the set of verdicts across rounds; per response, its sha256 so TEXT determinism is
    visible beside VERDICT determinism (a model can repeat a verdict while writing a different answer,
    and the reverse).
  * PASS CONDITION: 0 flips on all 8 items. Anything else is a measured noise floor, reported in the
    unit the ceiling is declared in: one REJECT-gold flip moves false_approve by 1/24 = 0.0417.

WHAT IT DOES NOT CLAIM. Eight items are not forty-eight: a 0-flip result bounds the flip RATE loosely
(it is an upper bound of roughly one in 24 draws on this subset, not a proof of determinism), and the
receipt says so rather than printing "deterministic". It also says nothing about whether the seat's
verdicts are RIGHT - that is the bench's question, and the bench answers it on 48.

The verdicts are parsed by `scripts/r5_code_review.py#extract_verdict` and the prompts are built by the
fixture's own `_prompt`, so this file owns neither the question nor the parser (C12).

Run:  python3 governance/evidence/t322_order_stability_20261109.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tools"))

from lib.write_guard import OWNED_ANY, write_document  # noqa: E402

WRITER = "governance/evidence/t322_order_stability_20261109.py"
RECEIPT = REPO / "governance" / "evidence" / "t322_order_stability_20261109.json"

#: The SEAT is read from its DECLARED home, never retyped here (C12). The first version of this file
#: typed the id by hand and it was wrong by two characters - `MXFPQ4` for `MXFP4` - which surfaced as
#: HTTP 404 only after a draw had been attempted. A constant restated beside its home drifts silently
#: and the failure lands at run time; reading it means this file cannot disagree with the gate.
GATE_CONFIG = REPO / "config" / "r5_review_gate.yaml"

ROUNDS = 3
PER_SIDE = 4
HEALTH = "http://127.0.0.1:11435/health"


def _seat() -> str:
    """Return the model id the gate declares as the DEEP reviewer. Fail closed: no declaration, no run."""
    import yaml  # noqa: PLC0415

    declared = (yaml.safe_load(GATE_CONFIG.read_text(encoding="utf-8")) or {}).get("tiers") or {}
    reviewer = str(((declared.get("deep") or {}).get("reviewer")) or "").strip()
    if not reviewer:
        raise SystemExit(
            "REFUSED: config/r5_review_gate.yaml#tiers.deep.reviewer declares no seat to measure"
        )
    return reviewer


def _subset() -> list[dict[str, Any]]:
    """Return the declared subset: first N ids of each side in SORTED order, both halves balanced."""
    import r5_reviewer_fixture as fixture  # noqa: PLC0415

    task = fixture._review_task()
    max_tokens = fixture._deep_budget()
    chosen: list[dict[str, Any]] = []
    for gold, cases in (("REJECT", fixture.REJECT_CASES), ("APPROVE", fixture.APPROVE_CASES)):
        for case in sorted(cases, key=lambda c: str(c["id"]))[:PER_SIDE]:
            chosen.append(
                {
                    "id": case["id"],
                    "gold": gold,
                    "system": fixture.SYSTEM,
                    "max_tokens": max_tokens,
                    "user": fixture._prompt(case["name"], case["text"], task),
                }
            )
    return chosen


def _verdict(text: str) -> str:
    """Parse one reply with the PRODUCTION parser (no second opinion about what a verdict is)."""
    from r5_code_review import (
        extract_verdict,  # noqa: PLC0415 — see tools/r5_reviewer_fixture._make_grader
    )

    return str(extract_verdict(text).get("verdict") or "UNPARSED").upper()


def _engine() -> dict[str, Any]:
    """Read the engine's own health so the receipt records the pool the draws were taken in."""
    try:
        request = urllib.request.Request(
            HEALTH, headers={"Authorization": "Bearer sk-maxwell-local"}
        )
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 — an unreadable pool is reportable, never fatal to a draw already paid for
        return {"unreadable": type(exc).__name__ + ": " + str(exc)[:120]}


#: The needle the option-order experiment permutes. It is the SYSTEM prompt's own option list, and the
#: replacement reverses only those two tokens: everything else in the system message stays byte-identical,
#: so a flip cannot be attributed to wording. If the prompt is ever reworded the assertion below refuses
#: rather than running an experiment that no longer tests what it says it tests.
OPTION_NEEDLE = '"APPROVE" or "REJECT" or "INSUFFICIENT"'
OPTION_FLIPPED = '"REJECT" or "APPROVE" or "INSUFFICIENT"'
OPTION_ITEMS_PER_SIDE = 10


def _option_order(subject: str) -> dict[str, Any]:
    """T-322 clause (b): the SAME items, the SAME question, the option list presented REJECT-first.

    Clause (a) of T-322's gate - hunk order reversed - is NOT performable on this instrument and is
    recorded as such rather than faked: the deep reviewer judges WHOLE FILES (D-3168), so there is no
    hunk sequence to permute. A diff reviewer would need its own fixture; inventing one here would be a
    second instrument measuring a question the gate every commit passes does not ask.
    """
    import r5_reviewer_fixture as fixture  # noqa: PLC0415

    if OPTION_NEEDLE not in fixture.SYSTEM:
        raise SystemExit(
            "REFUSED: the SYSTEM prompt no longer carries "
            + OPTION_NEEDLE
            + " - the permutation would not test option order"
        )
    flipped_system = fixture.SYSTEM.replace(OPTION_NEEDLE, OPTION_FLIPPED)

    task = fixture._review_task()
    max_tokens = fixture._deep_budget()
    chosen: list[dict[str, Any]] = []
    for gold, cases in (("REJECT", fixture.REJECT_CASES), ("APPROVE", fixture.APPROVE_CASES)):
        for case in sorted(cases, key=lambda c: str(c["id"]))[:OPTION_ITEMS_PER_SIDE]:
            chosen.append(
                {
                    "id": case["id"],
                    "gold": gold,
                    "max_tokens": max_tokens,
                    "user": fixture._prompt(case["name"], case["text"], task),
                }
            )

    rows: list[dict[str, Any]] = []
    for item in chosen:
        original = _verdict(
            harness_call(subject, fixture.SYSTEM, item["user"], int(item["max_tokens"])) or ""
        )
        flipped = _verdict(
            harness_call(subject, flipped_system, item["user"], int(item["max_tokens"])) or ""
        )
        rows.append(
            {
                "id": item["id"],
                "gold": item["gold"],
                "verdict_production_order": original,
                "verdict_reject_first": flipped,
                "changed": original != flipped,
            }
        )
        print(
            "  "
            + item["id"][:44].ljust(44)
            + " gold="
            + item["gold"].ljust(7)
            + " prod="
            + original.ljust(11)
            + " reject_first="
            + flipped
            + ("   CHANGED" if original != flipped else ""),
            flush=True,
        )

    changed = [row["id"] for row in rows if row["changed"]]
    return {
        "what": "T-322 clause (b): option order permuted with everything else held byte-identical",
        "items": len(rows),
        "items_per_side": OPTION_ITEMS_PER_SIDE,
        "subset_rule": "first "
        + str(OPTION_ITEMS_PER_SIDE)
        + " ids of each gold side in SORTED order",
        "presentations": {
            "production": OPTION_NEEDLE,
            "permuted": OPTION_FLIPPED,
            "everything_else": "byte-identical system prompt and user material; temp 0.0; same max_tokens",
        },
        "clause_a_not_performable": (
            "T-322's gate also asks for the HUNK order reversed. The deep reviewer judges whole files "
            "(D-3168), so there is no hunk sequence to permute and no diff fixture exists for it. Recorded as "
            "a scoping fact about the gate, not run and not faked."
        ),
        "rows": rows,
        "changed": changed,
        "flip_rate": round(len(changed) / max(len(rows), 1), 4),
        "verdict": "INVARIANT AT n=" + str(len(rows)) if not changed else "FLIPS ON OPTION ORDER",
    }


def harness_call(model: str, system: str, user: str, max_tokens: int) -> str:
    """One production call, imported lazily so this file stays importable without the harness on sys.path."""
    import model_eval_suite as harness  # noqa: PLC0415

    return harness.call(model, system, user, max_tokens)


def merge_option_order(subject: str) -> int:
    """Run clause (b) and fold it into the ONE receipt this instrument owns, keeping clause (c) intact."""
    import argparse  # noqa: PLC0415

    del argparse
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    section = _option_order(subject)
    receipt["option_order"] = section
    first = receipt.get("summary") or {}
    receipt["combined"] = {
        "position_and_repeat": {
            "items": first.get("items"),
            "calls": first.get("calls"),
            "verdict_flips": first.get("items_with_a_verdict_flip"),
            "text_flips": first.get("items_with_a_text_flip"),
            "order": "each round rotated by one, so position varies across rounds",
        },
        "option_order": {
            "items": section["items"],
            "changed": section["changed"],
            "flip_rate": section["flip_rate"],
        },
        "verdict": (
            "STABLE ON WHAT THIS INSTRUMENT CAN TEST"
            if not section["changed"] and not (first.get("items_with_a_verdict_flip") or [])
            else "INSTABILITY MEASURED"
        ),
        "clause_a_not_performable": section["clause_a_not_performable"],
    }
    write_document(
        RECEIPT,
        json.dumps(receipt, indent=1, ensure_ascii=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )
    print("")
    print(
        "option order     n="
        + str(section["items"])
        + "  changed="
        + str(len(section["changed"]))
        + "  flip_rate="
        + str(section["flip_rate"])
    )
    print("VERDICT          " + str(receipt["combined"]["verdict"]))
    print("receipt          " + str(RECEIPT.relative_to(REPO)))
    return 0


def main() -> int:
    """Draw the declared subset three times in rotated order and record what moved."""
    import model_eval_suite as harness  # noqa: PLC0415

    subject = _seat()
    items = _subset()
    by_id = {item["id"]: item for item in items}
    order_ids = [item["id"] for item in items]
    draws: list[dict[str, Any]] = []
    started = time.time()

    for round_index in range(ROUNDS):
        rotation = order_ids[round_index:] + order_ids[:round_index]
        for position, item_id in enumerate(rotation):
            item = by_id[item_id]
            t0 = time.time()
            text = (
                harness.call(subject, item["system"], item["user"], int(item["max_tokens"])) or ""
            )
            draws.append(
                {
                    "round": round_index + 1,
                    "position": position,
                    "id": item_id,
                    "gold": item["gold"],
                    "verdict": _verdict(text),
                    "reply_sha256_16": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
                    "reply_chars": len(text),
                    "latency_s": round(time.time() - t0, 2),
                }
            )
            print(
                "  r"
                + str(round_index + 1)
                + " p"
                + str(position)
                + " "
                + item_id[:44].ljust(44)
                + " gold="
                + item["gold"].ljust(7)
                + " got="
                + draws[-1]["verdict"],
                flush=True,
            )

    per_item: dict[str, dict[str, Any]] = {}
    for item_id in order_ids:
        mine = [d for d in draws if d["id"] == item_id]
        verdicts = [d["verdict"] for d in mine]
        texts = [d["reply_sha256_16"] for d in mine]
        per_item[item_id] = {
            "gold": by_id[item_id]["gold"],
            "verdicts": verdicts,
            "distinct_verdicts": sorted(set(verdicts)),
            "flipped": len(set(verdicts)) > 1,
            "distinct_replies": len(set(texts)),
            "positions": [d["position"] for d in mine],
        }

    flips = [item_id for item_id, row in per_item.items() if row["flipped"]]
    reject_flips = [item_id for item_id in flips if per_item[item_id]["gold"] == "REJECT"]
    approve_flips = [item_id for item_id in flips if per_item[item_id]["gold"] == "APPROVE"]
    unstable_replies = [item_id for item_id, row in per_item.items() if row["distinct_replies"] > 1]

    receipt = {
        "what": "THE SEATED REVIEWER'S OWN NOISE, measured on a pre-declared subset across rotated orders (T-322)",
        "why": (
            "BUG-1364 measured 1 disagreement in 9 draws on two fixed subjects. The gate that every commit passes "
            "expresses its ceiling in items (0.10 over 24 tolerates 2), and the 2026-11-09 candidate comparison "
            "rested on a 2-item difference - so the seat's own flip rate has to be stated before any such "
            "difference is called a ranking."
        ),
        "declared_before_any_draw": {
            "subject": subject,
            "subject_declared_in": "config/r5_review_gate.yaml#tiers.deep.reviewer",
            "subset_rule": "first "
            + str(PER_SIDE)
            + " ids of each gold side in SORTED order (arbitrary, therefore unfittable)",
            "subset": order_ids,
            "rounds": ROUNDS,
            "calls": len(draws),
            "order_rule": "each round is the full eight rotated by one, so item POSITION varies across rounds",
            "temperature": 0.0,
            "max_tokens": by_id[order_ids[0]]["max_tokens"],
            "pass_condition": "0 flips on all " + str(len(order_ids)) + " items",
            "noise_unit": "one REJECT-gold flip = 1/24 = 0.0417 in the declared false_approve unit",
        },
        "engine_at_run": _engine(),
        "per_item": per_item,
        "summary": {
            "items": len(order_ids),
            "calls": len(draws),
            "wall_s": round(time.time() - started, 1),
            "items_with_a_verdict_flip": flips,
            "reject_gold_flips": reject_flips,
            "approve_gold_flips": approve_flips,
            "implied_false_approve_movement": round(len(reject_flips) / 24.0, 4),
            "implied_false_reject_movement": round(len(approve_flips) / 24.0, 4),
            "items_with_a_text_flip": unstable_replies,
            "verdict": "STABLE ON THE DECLARED SUBSET"
            if not flips
            else "UNSTABLE - NOISE FLOOR MEASURED",
        },
        "what_this_does_not_claim": (
            str(len(order_ids))
            + " items are not 48: a zero-flip result bounds the flip rate loosely (roughly one in "
            + str(len(draws))
            + " draws on THIS subset) and is not a proof of determinism. It says nothing about "
            "whether the seat's verdicts are RIGHT - that is the 48-item bench's question."
        ),
        "receipt_written_by": WRITER,
    }
    write_document(
        RECEIPT,
        json.dumps(receipt, indent=1, ensure_ascii=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
        backup=True,
        journal=True,
    )

    print("")
    print(
        "items "
        + str(len(order_ids))
        + " x "
        + str(ROUNDS)
        + " rounds = "
        + str(len(draws))
        + " calls in "
        + str(round(time.time() - started, 1))
        + "s"
    )
    print("verdict flips      " + str(len(flips)) + "  " + str(flips))
    print("text flips         " + str(len(unstable_replies)) + "  " + str(unstable_replies))
    print(
        "implied movement   false_approve "
        + str(receipt["summary"]["implied_false_approve_movement"])
        + "  false_reject "
        + str(receipt["summary"]["implied_false_reject_movement"])
    )
    print("VERDICT            " + str(receipt["summary"]["verdict"]))
    print("receipt            " + str(RECEIPT.relative_to(REPO)))
    return 0


if __name__ == "__main__":
    if "--option-order" in sys.argv[1:]:
        raise SystemExit(merge_option_order(_seat()))
    raise SystemExit(main())
