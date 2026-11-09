"""db_preimage_census_20261109.py — the redundancy READING that a listing cannot give.

WHY THIS EXISTS, AND WHY IT IS NOT THE INVENTORY. `scripts/reclaim_audit.py --inventory` writes a LISTING
(path, size, mtime) and deliberately takes NO hash, because a listing proves existence and a size, never
content identity (D-3273: a claim may not exceed its instrument). That is the right instrument for "what is
there". It is the WRONG instrument for "which of these can never be missed", which is a question about
CONTENT. So this census takes the other reading.

WHAT IT ANSWERS, in one pass and with one hash per object:
  1. How many distinct DATABASE STATES exist among every `maxwell.db*` pre-image in the tree (the population
     the audit can only see partitioned by address)?
  2. Which pre-images are byte-identical to a newer one — i.e. redundant by CONTENT, not by age?
  3. How many distinct LOCALLY TRAINED model states are behind the 9 archived `model_state.pt` files? Those
     are the one object in the tree that cannot be re-downloaded: they are the product of local training runs,
     and the download doors are 403 in this jurisdiction (D-3403).

WHAT IT DOES NOT DO. It deletes nothing, moves nothing, retires nothing. It writes one receipt. The act
remains a separate receipted step behind the owner's word (D-3013: retire the NAME first, delete the BYTES
second).

Run: python3 governance/evidence/db_preimage_census_20261109.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

sys.path.insert(
    0, "."
)  #: the guarded writer lives under scripts/, which is not cwd-relative on this entrypoint

ROOT = Path(".")
LIVE = Path("knowledge pipeline/maxwell.db")
WRITER = "governance/evidence/db_preimage_census_20261109.py"
OUT = Path("governance/evidence/db_preimage_census_20261109.json")
SIDECAR = ("-wal", "-shm")
MODEL_GLOB = "archive/bloat_20260929/knowledge pipeline/classifier_*/model_state.pt"
#: The DECLARED stores (config/store_authority.yaml), read rather than restated (C12). A DIFFERENT database that
#: happens to be named maxwell.db is not a state of THIS one: `data/maxwell.db` is a 19-row legacy export that the
#: authority register already calls a `stale` wrong-answer hazard (BUG-524), so counting it as one of the live
#: store's 131 states would be an address reading wearing an object's clothes - the very defect this census exists
#: to end. Read from the declaration so the day the owner deletes it (D-2650 gate) nothing here has to change.
STORE_AUTHORITY = Path("config/store_authority.yaml")
CHUNK = 8 << 20


def sha256_of(path: Path) -> str:
    """Full-content sha256, chunked so a 209 MiB snapshot never has to fit in memory."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            b = fh.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def declared_other_stores() -> set[str]:
    """Paths the store-authority register declares as stores in their own right (hazard included)."""
    if not STORE_AUTHORITY.exists():
        return set()
    doc = yaml.safe_load(STORE_AUTHORITY.read_text(encoding="utf-8")) or {}
    return {s["path"].strip("/") for s in doc.get("stores", []) if s.get("path")}


def db_objects(exclude: set[str]) -> list[dict]:
    """Every `maxwell.db*` file that is not the live database, not a WAL sidecar and not a declared store."""
    out: list[dict] = []
    for p in ROOT.rglob("maxwell.db*"):
        if p.is_dir() or p == LIVE or str(p).lstrip("./") in exclude:
            continue
        if p.name.endswith(SIDECAR):
            continue
        st = p.stat()
        out.append(
            {
                "path": str(p),
                "bytes": st.st_size,
                "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
            }
        )
    return sorted(out, key=lambda r: (r["mtime"], r["path"]))


def model_objects() -> list[dict]:
    """The archived classifier generations — locally trained, therefore not downloadable."""
    out: list[dict] = []
    for p in sorted(ROOT.glob(MODEL_GLOB)):
        st = p.stat()
        out.append(
            {
                "path": str(p),
                "bytes": st.st_size,
                "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime)),
                "generation": p.parent.name,
            }
        )
    return out


def census(items: list[dict]) -> dict:
    """Attach a hash to each object and group the objects by hash."""
    for it in items:
        it["sha256"] = sha256_of(Path(it["path"]))
    groups: dict[str, list[str]] = defaultdict(list)
    for it in items:
        groups[it["sha256"]].append(it["path"])
    return groups


def main() -> int:
    t0 = time.time()
    other_stores = declared_other_stores()
    dbs = db_objects(other_stores)
    pts = model_objects()
    print(
        f"census: {len(dbs)} DB pre-image(s) {sum(d['bytes'] for d in dbs) / 2**30:.2f} GiB; "
        f"{len(pts)} archived model state(s) {sum(p['bytes'] for p in pts) / 2**30:.2f} GiB"
    )

    live_sha = sha256_of(LIVE)
    gdb = census(dbs)
    gpt = census(pts)

    live_size = LIVE.stat().st_size
    identical_to_live = [it for it in dbs if it["sha256"] == live_sha]
    newest_per_hash: dict[str, dict] = {}
    for it in dbs:  # ascending mtime, so the last write wins
        newest_per_hash[it["sha256"]] = it

    surplus = [it for it in dbs if newest_per_hash[it["sha256"]]["path"] != it["path"]]
    payload = {
        "schema_version": "1",
        "authority": "D-3407",
        "measured": "2026-11-09",
        "note": (
            "The inventory LISTS; this census HASHES. Each answers only the question it can answer "
            "(D-3273). A hash is what turns 'probably redundant' into 'measured redundant'."
        ),
        "live": {"path": str(LIVE), "bytes": live_size, "sha256": live_sha},
        "excluded_by_declaration": {
            "note": (
                "Not every file named maxwell.db is a state of this database. These are declared stores in "
                "config/store_authority.yaml and are excluded by READING that declaration (C12), not by a "
                "name test here."
            ),
            "paths": [p for p in other_stores if Path(p).name.startswith("maxwell.db")],
        },
        "db_preimages": {
            "n": len(dbs),
            "bytes": sum(d["bytes"] for d in dbs),
            "distinct_states": len(gdb),
            "identical_to_live": {
                "n": len(identical_to_live),
                "bytes": sum(d["bytes"] for d in identical_to_live),
                "paths": [d["path"] for d in identical_to_live],
            },
            "surplus_older_duplicate": {
                "n": len(surplus),
                "bytes": sum(d["bytes"] for d in surplus),
                "paths": [d["path"] for d in surplus],
            },
            "objects": dbs,
        },
        "archived_model_states": {
            "n": len(pts),
            "bytes": sum(p["bytes"] for p in pts),
            "distinct_states": len(gpt),
            "groups": {h: v for h, v in gpt.items()},
            "objects": pts,
        },
    }

    from scripts.lib.write_guard import (  # noqa: E402 - path fixed at module top
        OWNED_ANY,
        write_document,
    )

    rep = write_document(
        OUT,
        json.dumps(payload, indent=1, sort_keys=False) + "\n",
        writer=WRITER,
        owned_keys={OWNED_ANY},
    )
    print(f"receipt: {OUT} ({rep.mode})")

    print(
        f"\nDATABASE: {len(dbs)} pre-image(s), {sum(d['bytes'] for d in dbs) / 2**30:.2f} GiB, "
        f"{len(gdb)} DISTINCT state(s) of a {live_size / 2**20:.1f} MiB live database"
    )
    print(
        f"  byte-identical to the LIVE database: {len(identical_to_live)} "
        f"({sum(d['bytes'] for d in identical_to_live) / 2**30:.2f} GiB)"
    )
    print(
        f"  older duplicate of a newer state:    {len(surplus)} "
        f"({sum(d['bytes'] for d in surplus) / 2**30:.2f} GiB)"
    )
    print(
        f"  newest of each distinct state:       {len(newest_per_hash)} "
        f"({sum(v['bytes'] for v in newest_per_hash.values()) / 2**30:.2f} GiB)"
    )

    # THE DECLARED KEEP RULE, PRINTED FROM ITS DECLARATION (config/retention.yaml#keep.db_snapshot). This is what
    # keeps the owner's word a POLICY rather than a receipt: the number lives in YAML, this reader turns it into
    # the ladder it implies, and a future change to the number moves the ladder without an edit here (C12).
    depth = (
        (yaml.safe_load(Path("config/retention.yaml").read_text(encoding="utf-8")) or {})
        .get("keep", {})
        .get("db_snapshot", {})
        .get("keep_newest_distinct_states")
    )
    if isinstance(depth, int):
        states_sorted = sorted(newest_per_hash.values(), key=lambda o: o["mtime"])
        keep_paths = {s["path"] for s in states_sorted[-depth:]} if depth else set()
        kept = sum(it["bytes"] for it in dbs if it["path"] in keep_paths)
        print(
            f"  declared depth K={depth} (retention.yaml#keep.db_snapshot): newest-of-state only would free "
            f"{(sum(it['bytes'] for it in dbs) - kept) / 2**30:.2f} GiB and keep {len(keep_paths)}"
        )
        print("    (CITED names are kept on top of K, never instead of it - D-3406)")

    print(
        f"\nARCHIVED MODEL STATES: {len(pts)} file(s), {sum(p['bytes'] for p in pts) / 2**30:.2f} GiB, "
        f"{len(gpt)} DISTINCT state(s)"
    )
    for h, paths in sorted(gpt.items(), key=lambda kv: -len(kv[1])):
        if len(paths) > 1:
            print(f"  {h[:16]} x{len(paths)}: {', '.join(Path(p).parent.name for p in paths)}")

    print(f"\nelapsed {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
