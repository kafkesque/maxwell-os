#!/usr/bin/env python3
"""scripts/check_registry_receipt.py - THE REGISTRY-RECEIPT COMMIT RAIL (BUG-796).

WHY. The decisions registry (config/decisions.yaml) is written by write_guard, which records a post-image
digest into governance/MUTATION_JOURNAL.jsonl every time it writes. An IN-PLACE edit outside write_guard (sed,
an editor, any writer that is not the guard) changes the bytes WITHOUT leaving that receipt, so the handoff
attribution control (scripts/lib/handoff.py) reports RED - but only AFTER the fact, which is why BUG-796 has
reddened three times. Nothing REFUSED the bypass at the moment it became permanent.

WHAT THIS IS. A COMMIT-BOUNDARY rail (deterministic, ZERO LLM calls, ZERO journal writes): when
config/decisions.yaml is STAGED (about to be committed), it asks the AUTHORITY - handoff.last_governed_write -
whether the registry's LIVE bytes ARE the post-image of a governed write. If no receipt attributes them, the
commit is REFUSED: the bypass is stopped at the door instead of diagnosed a day later. The join is by CONTENT
(the receipt's post_sha16 IS the digest of the bytes), read from the ONE home of receipts
(handoff.mutation_journal() = write_guard.JOURNAL), never re-implemented here (D-2642/D-3034).

WHAT IT MEASURES vs WHAT IT CLAIMS (D-3273). The instrument is handoff.last_governed_write over the WORKING
TREE bytes of the registry: it measures "do the live bytes carry a governed-write receipt". The verdict it
promotes is exactly that - "the live registry bytes are unattributed" - the SAME condition the attribution
control reports, promoted to a gate. It does NOT claim anything about a STAGED blob that differs from the
worktree (partial staging is out of scope): it guards the act of committing the LIVE tree, which is the act
BUG-796 names.

EXIT: 0 the registry is not staged, or its live bytes carry a governed-write receipt | 1 the registry is staged
and its live bytes are unattributed (refuse the commit, fail closed, C16).
--selftest: known-answer controls, no git, no LLM, no network (BUG-492).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

# ONE home for the receipt join (D-2646/D-3034): handoff.last_governed_write already answers "are these bytes
# a journalled post-image", and handoff.governed_subject() already names the registry from its declaration (C12).
from lib import handoff  # noqa: E402


def staged_paths() -> list[str]:
    """The STAGED added/copied/modified/renamed paths (never deletions), read from git's own answer."""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
        capture_output=True, text=True,
    )
    if proc.returncode != 0:
        raise SystemExit("FAIL-CLOSED: git diff --cached failed: " + (proc.stderr or "").strip())
    return [p for p in proc.stdout.splitlines() if p.strip()]


def verdict(rec: dict | None) -> tuple[str, str]:
    """('ok' | 'refuse', reason) - the ONE decision, pure (both modes share it, D-3036)."""
    if rec is None:
        return ("refuse", "the live bytes are not the post-image of any governed write")
    return ("ok", "writer=" + str(rec.get("writer")) + " stamp=" + str(rec.get("stamp"))
            + " post_sha16=" + str(rec.get("post_sha16")))


def check_staged() -> int:
    """The live commit-boundary reading: a staged registry must carry a governed-write receipt."""
    subject = handoff.governed_subject()  # 'config/decisions.yaml', read from its declaration (C12)
    staged = staged_paths()
    if subject not in staged:
        print("ok registry-receipt commit rail: " + subject + " is not staged (nothing to refuse)")
        return 0
    state, reason = verdict(handoff.last_governed_write(subject))
    if state == "refuse":
        print("FAIL registry-receipt commit rail: staged " + subject + " but " + reason
              + " (BUG-796: an in-place edit outside write_guard).")
        print("  Remedy: write the registry through write_guard (scripts/recompute_decision_summary.py, or the "
              "mint path), which journals its post-image; then stage and re-commit. Never hand-edit the registry.")
        return 1
    print("ok registry-receipt commit rail: staged " + subject + "'s live bytes carry a governed-write receipt ("
          + reason + ")")
    return 0


def selftest() -> int:
    """Known-answer controls (D-355): a control must assert the state it is in. No git, no LLM, no network."""
    results: list[bool] = []

    def check(label: str, ok: bool, got: object) -> None:
        results.append(ok)
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    # The ONE home for the subject is the declaration, never a hardcoded path (C12).
    check("the governed subject is the decisions registry, read from its declaration (C12)",
          handoff.governed_subject() == "config/decisions.yaml", handoff.governed_subject())

    # verdict is the pure decision shared by both modes.
    check("an unattributed registry (no receipt) is 'refuse'",
          verdict(None) == ("refuse", "the live bytes are not the post-image of any governed write"),
          verdict(None))
    check("a receipted write is 'ok'",
          verdict({"writer": "scripts/recompute_decision_summary.py", "stamp": "s", "post_sha16": "d"})[0] == "ok",
          verdict({"writer": "scripts/recompute_decision_summary.py", "stamp": "s", "post_sha16": "d"}))

    # The authority's ABSENT subject (declared in handoff.py) must be unattributed: no such bytes, no receipt.
    check("the declared absent subject is unattributed (no receipt for bytes that do not exist)",
          handoff.last_governed_write(handoff.ATTRIBUTION_ABSENT_SUBJECT) is None,
          handoff.last_governed_write(handoff.ATTRIBUTION_ABSENT_SUBJECT))

    # The LIVE registry is currently GREEN: its bytes carry a governed-write receipt. This asserts the control
    # is in the state BUG-796's restore (D-3272) left it, so a future bypass turns THIS control RED, not silent.
    rec = handoff.last_governed_write(handoff.governed_subject())
    check("the LIVE registry is attributed (its bytes are a journalled post-image)", rec is not None, rec)

    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")
    return 0 if all(results) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--staged", action="store_true", help="the commit-boundary reading (staged registry)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls, no git, no LLM")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.staged:
        ap.error("one of --staged or --selftest is required")
    return check_staged()


if __name__ == "__main__":
    sys.exit(main())
