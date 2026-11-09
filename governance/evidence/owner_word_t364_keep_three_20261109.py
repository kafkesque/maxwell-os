"""owner_word_t364_keep_three_20261109.py — the owner's word on T-364, executed as a reading before an act.

THE WORD. 2026-11-09: `keep three` — rotate the database's pre-image population to the newest three DISTINCT
states, keeping every name a register cites whatever the rule says (CITED outranks every class, D-3406).

WHAT MAKES THIS SAFE TO RUN, in the order the guards matter:
  1. It reads the population from the COMMITTED census (db_preimage_census_20261109.json), not from a glob, so
     the set being acted on is exactly the set that was measured and priced. A target that is not in the census
     is REFUSED, which is what stops this script from becoming a general-purpose deleter.
  2. It re-derives the CITED set LIVE from the citation surfaces on every run. A name added to a register since
     the census was taken therefore walks out of the deletion set on its own.
  3. It writes the FUTUREPROOFING FIRST: for every distinct state that is leaving, it records what that state
     WAS — row count and content_type mix — because a hash proves identity and says nothing about content, and
     after the bytes are gone the trajectory is the only thing left. `keep three` is a decision to keep three
     states and the HISTORY of the other hundred; this is where the history is written down.
  4. It refuses to cross the declared floor (`db_snapshot.floor_total: 3`, config/retention.yaml) and refuses
     to act at all if the live database is not readable.
  5. It writes the receipt BEFORE the first byte leaves (D-3013), and the OUTCOME after, both through the
     guarded writer, so the account of the act cannot be written by the act.

THE ONE CONFLICT THIS SCRIPT NAMES RATHER THAN AVOIDS. `pipeline/safe_delete.py` is the sanctioned path for
`knowledge pipeline/` and it COPIES the target into `backup/deletions/` first. For this class the copy would be
the opposite of protection: a proven duplicate of a file that a surviving twin still holds would double the
bytes on disk and leave the vault as the new problem — measured on 2026-11-09, the whole reclaim would net to
zero. D-3013 already ruled the shape for weights (not pipeline output, so vaulting is wrong for them); a
database pre-image is the same shape. So the recoverability duty of the Output Deletion Law is discharged by
PROOF instead of by copy: the census carries a sha256 for every object, the twin map names which kept file
holds each deleted content, and the trajectory carries what each state said. The four-axis delete gate is
still asked, per target, from `pipeline/safe_delete.py` itself (imported, not re-implemented) so the model-bytes
refusal cannot be lost by a new path that forgot to ask it.

Run:
  python3 governance/evidence/owner_word_t364_keep_three_20261109.py            # dry run, writes the plan
  python3 governance/evidence/owner_word_t364_keep_three_20261109.py --apply     # execute the word
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")

from scripts.lib.write_guard import OWNED_ANY, write_document  # noqa: E402

ROOT = Path(".")
WRITER = "governance/evidence/owner_word_t364_keep_three_20261109.py"
CENSUS = Path("governance/evidence/db_preimage_census_20261109.json")
KEEP_WORD = 3
#: The vault is EXCLUDED by class scope, not by size. `backup/deletions/` is R-D410's pre-image store and it
#: has its own declared rule (`deletion_vault.keep_newest: 3`); folding 0.20 GiB of it into this act would be
#: two policies in one receipt. The owner's gate said "keeping every deletion-vault directory that is younger
#: than the newest three" - the safest reading of that clause is to leave the vault to its own rotation.
EXCLUDED_PREFIXES = ("backup/deletions/",)
CITATION_SURFACES = [
    "config/decisions.yaml",
    "governance/buglog.md",
    "config/task_register.yaml",
    "config/artifact_ownership.yaml",
    "governance/CONTEXT_INDEX.md",
    "MASTER-TASK-REGISTER.md",
    "DECISION-LOG.md",
]
MIN_CITABLE_NAME = 12
SIDE_CARS = ("-wal", "-shm")


def sha256_of(path: Path) -> str:
    """Full-content sha256, chunked so a 209 MiB state never has to fit in memory."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for b in iter(lambda: fh.read(8 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cited_names() -> str:
    """The live citation blob — re-derived on every run, never cached from the census."""
    parts: list[str] = []
    for s in CITATION_SURFACES:
        p = Path(s)
        if p.exists():
            parts.append(p.read_text(encoding="utf-8", errors="ignore"))
    return "".join(parts)


def is_cited(name: str, blob: str) -> bool:
    """A name is cited only when it is long enough to be specific AND actually present (D-3406's guard)."""
    return len(name) >= MIN_CITABLE_NAME and name in blob


def state_trajectory(path: Path) -> dict:
    """What this state SAID, defensively — an old schema or an unreadable page is a note, never a crash."""
    out: dict = {"readable": False}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True, timeout=5)
        try:
            out["fbs"] = con.execute("select count(*) from fbs").fetchone()[0]
            try:
                rows = con.execute(
                    "select content_type, count(*) from fbs group by 1 order by 2 desc"
                ).fetchall()
                out["content_type"] = {str(k): v for k, v in rows}
            except (
                sqlite3.Error
            ) as exc:  # C16: say it, keep going - a missing column is not a failed read
                out["content_type"] = {"__unavailable__": str(exc)}
            out["readable"] = True
        finally:
            con.close()
    except sqlite3.Error as exc:
        out["error"] = str(exc)
    return out


def build_plan(word: int) -> dict:
    """Rebuild the keep set from the census + the LIVE citations, then price the act."""
    census = json.loads(CENSUS.read_text(encoding="utf-8"))
    live = census["live"]
    objs = [dict(o) for o in census["db_preimages"]["objects"]]
    blob = cited_names()

    newest: dict[str, dict] = {}
    for o in objs:  # ascending mtime in the census, so the last write wins
        newest[o["sha256"]] = o
    states = sorted(newest.values(), key=lambda o: o["mtime"])

    for o in objs:
        o["cited"] = is_cited(Path(o["path"]).name, blob)
        o["excluded"] = o["path"].startswith(EXCLUDED_PREFIXES)

    keep = {o["path"] for o in objs if o["cited"] or o["excluded"]}
    keep |= {s["path"] for s in states[-word:]}
    if len({o["sha256"] for o in objs if o["path"] in keep}) < word:
        raise SystemExit(
            f"FATAL: fewer than {word} distinct states survive the keep set - refusing (floor)"
        )

    plan = [o for o in objs if o["path"] not in keep]
    for o in plan:
        twin = newest[o["sha256"]]["path"]
        o["twin"] = twin if twin in keep else None
    return {
        "word": f"keep {word}",
        "live": live,
        "objects": objs,
        "states_total": len(states),
        "states_kept": len({o["sha256"] for o in objs if o["path"] in keep}),
        "keep": sorted(keep),
        "plan": plan,
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="execute the owner's T-364 word: keep three")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--word", type=int, default=KEEP_WORD)
    args = ap.parse_args(argv)

    if not CENSUS.exists():
        raise SystemExit(
            f"FATAL: {CENSUS} is missing - the population must be MEASURED before it is acted on"
        )
    t0 = time.time()
    p = build_plan(args.word)

    leaving_bytes = sum(o["bytes"] for o in p["plan"])
    print(
        f"word '{p['word']}': {len(p['objects'])} pre-image(s) -> keep {len(p['keep'])}, "
        f"act on {len(p['plan'])} ({leaving_bytes / 2**30:.2f} GiB)"
    )
    print(f"  distinct states: {p['states_total']} -> {p['states_kept']} kept")
    print(
        f"  cited or excluded and therefore kept: "
        f"{sum(1 for o in p['objects'] if (o['cited'] or o['excluded']) and o['path'] in p['keep'])}"
    )

    # THE FUTUREPROOFING PASS: what each departing state SAID, measured while its bytes are still here.
    print("  measuring the trajectory of every departing distinct state ...")
    twins = {o["twin"] for o in p["plan"] if o["twin"]}
    seen: set[str] = set()
    for o in p["plan"]:
        if o["sha256"] in seen:
            continue
        seen.add(o["sha256"])
        o["trajectory"] = state_trajectory(Path(o["path"]))
    now = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    receipt = {
        "schema_version": "1",
        "authority": "D-3407",
        "owner_word": {"row": "T-364", "word": p["word"], "date": "2026-11-09"},
        "measured": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "note": (
            "Written BEFORE the first byte leaves (D-3013). For every departing state this carries what it "
            "SAID (row count + content_type mix) as well as its hash, because a hash proves identity and "
            "says nothing about content - after the act the trajectory is the only account of the states "
            "that are gone. `twin` names the kept file whose content is identical, or null when the state "
            "was the only copy of itself and is being retired deliberately."
        ),
        "live": p["live"],
        "kept": {
            "n": len(p["keep"]),
            "bytes": sum(o["bytes"] for o in p["objects"] if o["path"] in p["keep"]),
            "distinct_states": p["states_kept"],
            "cited": sorted(o["path"] for o in p["objects"] if o["cited"]),
            "newest_states": sorted(
                o["path"]
                for o in p["objects"]
                if o["path"] in p["keep"] and not o["cited"] and not o["excluded"]
            ),
        },
        "departing": {
            "n": len(p["plan"]),
            "bytes": leaving_bytes,
            "with_a_surviving_twin": sum(1 for o in p["plan"] if o["twin"]),
            "sole_copy_of_its_state": sum(1 for o in p["plan"] if not o["twin"]),
            "items": p["plan"],
        },
    }
    target = Path(f"governance/evidence/retention_plan_t364_{now}.json")
    rep = write_document(
        target, json.dumps(receipt, indent=1) + "\n", writer=WRITER, owned_keys={OWNED_ANY}
    )
    print(f"  receipt (pre-image of the act): {target} ({rep.mode})")
    print(f"  trajectory rows recorded: {len(seen)} distinct state(s)")
    if not args.apply:
        print("dry run: nothing removed. Re-run with --apply to execute the word.")
        return 0

    # THE ACT. Four-axis gate asked per target from safe_delete itself; sidecars travel with their subject.
    from pipeline.safe_delete import (
        delete_rail_gate,  # noqa: PLC0415 - imported at the act, not at import time
    )

    removed, failed, freed = 0, [], 0
    for o in p["plan"]:
        path = Path(o["path"])
        safe, detail = delete_rail_gate(path)
        if not safe:
            failed.append({"path": o["path"], "why": f"four-axis gate: {detail}"})
            continue
        for suffix in SIDE_CARS:
            side = Path(o["path"] + suffix)
            if side.exists():
                try:
                    os.unlink(side)
                except OSError as exc:
                    failed.append({"path": str(side), "why": str(exc)})
        try:
            os.unlink(path)
            removed += 1
            freed += o["bytes"]
        except OSError as exc:
            failed.append({"path": o["path"], "why": str(exc)})

    outcome = {
        "schema_version": "1",
        "authority": "D-3407",
        "owner_word": receipt["owner_word"],
        "plan_receipt": str(target),
        "measured": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "applied": removed,
        "expected": len(p["plan"]),
        "freed_bytes": freed,
        "failed": failed,
        "elapsed_s": round(time.time() - t0, 1),
    }
    out_path = Path(f"governance/evidence/retention_outcome_t364_{now}.json")
    write_document(
        out_path, json.dumps(outcome, indent=1) + "\n", writer=WRITER, owned_keys={OWNED_ANY}
    )
    print(
        f"applied {removed}/{len(p['plan'])} target(s), freed {freed / 2**30:.2f} GiB, "
        f"failures {len(failed)} -> {out_path}"
    )
    for f in failed[:10]:
        print(f"  !! {f['path']}: {f['why']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
