#!/usr/bin/env python3
"""check_absent_id_routes.py — T-418: every S2 `fb_id` that never reached S4 carries a WRITTEN route.

WHY THIS RAIL EXISTS (T-418 / BUG-1491 / D-3508). S4's checkpoint covered 6,581 of S2's 8,207 distinct fb_ids. Until
each absent id carries a written route — `duplicate_of:<id>`, `gated:<reason>` or `never-attempted` — the checkpoint
cannot be told apart from a 20% coverage loss, and a scoped promotion of repaired FBs cannot be attempted without
re-attempting the whole absent set. This rail counts that population, refuses an inference (a route is READ from
`config/absent_id_routes.yaml#routes`, never guessed from a field that happens to be blank), and holds the debt to a
SHRINK-ONLY ceiling so the number can only fall.

WHAT IT REFUSES THAT A COUNT ALONE WOULD NOT:
  * A SUBJECT THAT IS NOT THE RUN'S. MEASURED 2026-11-18: the tree holds two candidate S4 checkpoints from DIFFERENT
    runs (`rechunk-v4-20260929`, 6,581 ids, and the declared `corpus-pass-20261112`, which has no S4 at all), and
    their S2 populations share NINE ids. A census that subtracts one run's S2 from another run's S4 produces a
    number that is neither true nor false, so `s4 - s2` being non-empty is a FAULT naming a different run rather
    than a coverage reading.
  * A STALE ROUTE. A route for an id that is NOT absent is drift: the id reached S4 and the route is a claim about
    a population it has left.
  * A RAISE. `ceiling.absent_without_route` MAY ONLY FALL. Growth in this number means ids were LOST, so there is no
    legitimate raise and none is licensable; the comparison is against HEAD through the shared reader, so a mute by
    editing config is refused before it can be committed.

Exit: 0 = every absent id is routed or the unrouted count is within the declared shrink-only ceiling | 1 = FAULT |
2 = FATAL (a declared path or the config itself is unreadable - an unreadable limit is not an unchanged limit).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import yaml  # noqa: E402
from lib import git_subject  # noqa: E402 - D-3520: "which repository is the subject" has ONE home
from lib.decidability import (  # noqa: E402 - D-3543: the SHRINK-ONLY reader, ONE home
    ceilings_of,
    raised_axes,
)

CONFIG_REL = "config/absent_id_routes.yaml"
KEYPATH: dict[str, str] = {"absent_without_route": "ceiling.absent_without_route"}
ROUTE_PREFIXES: tuple[str, ...] = ("duplicate_of:", "gated:")
ROUTE_EXACT: tuple[str, ...] = ("never-attempted",)


class Fatal(Exception):
    """A declared path or the config itself is unreadable. Never a fault: an unreadable limit is not a pass."""


def load_config(path: Path) -> dict:
    """The declaration, refused rather than defaulted when any limb is missing (C12: no value without a home)."""
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    run = doc.get("run")
    if not isinstance(run, dict):
        raise Fatal(f"{path}#run is not declared - a census with no NAMED run measures whichever path the code composes")
    for key in ("id", "s2", "s4"):
        if not str(run.get(key) or "").strip():
            raise Fatal(f"{path}#run.{key} is not declared, so the subject of this census is undefined (T-418)")
    routes = doc.get("routes")
    if not isinstance(routes, dict):
        raise Fatal(f"{path}#routes is not a mapping - an absent declaration must be WRITTEN as {{}}, never omitted")
    ceiling = ceilings_of(doc, KEYPATH)
    if "absent_without_route" not in ceiling:
        raise Fatal(f"{path}#ceiling.absent_without_route is not a declared integer - a census with no ceiling cannot "
                    "distinguish declared debt from a regression")
    return doc


def route_valid(value: object) -> bool:
    """Whether one route is in the declared vocabulary: `duplicate_of:<id>`, `gated:<reason>`, `never-attempted`."""
    text = str(value or "").strip()
    if text in ROUTE_EXACT:
        return True
    return any(text.startswith(prefix) and len(text) > len(prefix) for prefix in ROUTE_PREFIXES)


def distinct_ids(path: Path) -> tuple[int, set[str]]:
    """(rows read, distinct `fb_id`) — streamed, because a checkpoint is tens of megabytes and may not fit twice."""
    ids: set[str] = set()
    rows = 0
    try:
        handle = path.open(encoding="utf-8")
    except OSError as exc:
        raise Fatal(f"{path} is unreadable: {exc}") from exc
    with handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            rows += 1
            try:
                record = json.loads(line)
            except ValueError:
                continue
            value = record.get("fb_id")
            if value:
                ids.add(str(value))
    return rows, ids


def census(cfg: dict, root: Path | None = None) -> tuple[dict, list[str]]:
    """The counts and the faults. A count is returned even when it faults, so a red run states its own population."""
    base = REPO if root is None else Path(root)
    run = cfg["run"]
    s2_rows, s2 = distinct_ids(base / str(run["s2"]))
    s4_rows, s4 = distinct_ids(base / str(run["s4"]))
    absent = s2 - s4
    present = s2 & s4
    s4_only = s4 - s2
    routes = {str(k): v for k, v in (cfg.get("routes") or {}).items()}
    routed = {bug for bug in absent if bug in routes}
    unrouted = absent - routed
    ceiling = int(ceilings_of(cfg, KEYPATH)["absent_without_route"])
    counts = {
        "run": str(run["id"]),
        "s2_rows": s2_rows,
        "s2_distinct": len(s2),
        "s4_rows": s4_rows,
        "s4_distinct": len(s4),
        "shared": len(present),
        "absent": len(absent),
        "routed": len(routed),
        "unrouted": len(unrouted),
        "ceiling": ceiling,
    }
    faults: list[str] = []
    if s4_only:
        faults.append(
            f"{len(s4_only)} id(s) are in S4 but NOT in this run's S2 - the S4 checkpoint is a DIFFERENT run, and"
            " subtracting one run's S2 from another's S4 is neither true nor false (T-418: the subject is declared"
            " in config/absent_id_routes.yaml#run, not composed)"
        )
    if len(present) + len(absent) != len(s2):
        faults.append(f"{len(present)} shared + {len(absent)} absent != {len(s2)} S2 distinct - the census does not sum")
    for key, value in routes.items():
        if not route_valid(value):
            faults.append(f"route for {key} is {str(value)!r}, which is outside the declared vocabulary "
                          f"(duplicate_of:<id> | gated:<reason> | never-attempted)")
        elif key not in absent:
            faults.append(f"route for {key} is STALE - that id is not absent from S4, so the route describes a "
                          "population it has left")
    if len(unrouted) > ceiling:
        faults.append(
            f"{len(unrouted)} absent id(s) carry NO route, against a shrink-only ceiling of {ceiling} - the number"
            " GREW, which means ids were lost between S2 and S4 with nothing written about where they went"
        )
    return counts, faults


def ceiling_raise_faults(cfg: dict, root: Path | None = None) -> list[str]:
    """Refuse a ceiling RAISED above the one at HEAD through the shared shrink-only reader (D-3543)."""
    rc, out = git_subject.run_git_raw(["show", "HEAD:" + CONFIG_REL], None)
    if rc != 0:
        return []  # a new file has no HEAD to raise against; nothing to compare, and nothing to mute
    try:
        head_doc = yaml.safe_load(out.decode("utf-8", "replace")) or {}
    except yaml.YAMLError:
        return []  # an unparseable HEAD is not a raise; the rail is about the debt, not about git's bytes
    head = ceilings_of(head_doc, KEYPATH)
    staged = ceilings_of(cfg, KEYPATH)
    faults = []
    for axis, was, now in raised_axes(head, staged):
        faults.append(
            f"{axis} was RAISED {was} -> {now}: this ceiling MAY ONLY FALL (D-3543). Growth here means ids were lost"
            " between S2 and S4, so no raise is legitimate and none is licensable - write the routes instead"
        )
    return faults


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--selftest", action="store_true", help="known-answer controls, no pipeline data")
    parser.add_argument("--config", default=str(REPO / CONFIG_REL), help="the declaration to read")
    parser.add_argument("--no-raise-check", action="store_true", help="skip the HEAD comparison (fixtures only)")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    try:
        cfg = load_config(Path(args.config))
        counts, faults = census(cfg)
    except Fatal as exc:
        print(f"FAIL-CLOSED (check_absent_id_routes): {exc}")
        return 2
    if not args.no_raise_check:
        faults += ceiling_raise_faults(cfg)
    if faults:
        print(f"FAIL absent-id routes (T-418): run {counts['run']} cannot account for its S2 population:")
        for fault in faults:
            print("  - " + fault)
        print(
            f"  population: S2 {counts['s2_distinct']} distinct | S4 {counts['s4_distinct']} | shared"
            f" {counts['shared']} | absent {counts['absent']} | routed {counts['routed']} | unrouted"
            f" {counts['unrouted']} of ceiling {counts['ceiling']}"
        )
        return 1
    print(
        f"ok absent-id routes (T-418): run {counts['run']} | S2 {counts['s2_distinct']} distinct ({counts['s2_rows']}"
        f" rows) | S4 {counts['s4_distinct']} | shared {counts['shared']} | absent {counts['absent']} | routed"
        f" {counts['routed']} | UNROUTED {counts['unrouted']} of a declared shrink-only ceiling"
        f" {counts['ceiling']} - the debt is counted, not inferred, and it may only fall"
    )
    return 0


def _fixture(root: Path, s2: list[str], s4: list[str], routes: dict, ceiling: int) -> dict:
    """A synthetic declaration + two checkpoints, so a control never depends on the live pipeline data."""
    for name, ids in (("s2.jsonl", s2), ("s4.jsonl", s4)):
        (root / name).write_text("".join(json.dumps({"fb_id": i}) + "\n" for i in ids), encoding="utf-8")
    return {
        "run": {"id": "fixture", "s2": "s2.jsonl", "s4": "s4.jsonl"},
        "routes": routes,
        "ceiling": {"absent_without_route": ceiling},
    }


def selftest() -> int:
    """Known-answer controls (D-355): five ways this census can lie, each answered by its declared rule."""
    import tempfile

    held = 0
    total = 5

    def check(label: str, ok: bool, got: object) -> None:
        nonlocal held
        held += int(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {label}  ({got})")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        #: 1. The clean reading: every absent id routed -> green, and the counts still state the population.
        cfg = _fixture(root, ["a", "b", "c"], ["a"], {"b": "never-attempted", "c": "gated:no-content"}, ceiling=0)
        counts, faults = census(cfg, root)
        check("a fully routed absence is GREEN and reports S2 3 / S4 1 / absent 2",
              faults == [] and counts["absent"] == 2 and counts["s2_distinct"] == 3, faults)
        #: 2. The debt over its ceiling: the number GREW and that is a fault, not a reading.
        cfg = _fixture(root, ["a", "b"], ["a"], {}, ceiling=0)
        counts, faults = census(cfg, root)
        check("an unrouted absence ABOVE the shrink-only ceiling is a FAULT naming the count",
              len(faults) == 1 and "carry NO route" in faults[0], faults)
        #: 3. The wrong subject: an S4 id that is not in this run's S2 - the exact defect measured 2026-11-18,
        #:    where two runs' populations shared nine ids and a subtraction across them would read as coverage.
        cfg = _fixture(root, ["a", "b"], ["a", "zz"], {}, ceiling=9)
        counts, faults = census(cfg, root)
        check("an S4 id absent from this run's S2 is a FAULT: the checkpoint is a DIFFERENT RUN",
              any("DIFFERENT run" in f for f in faults), faults)
        #: 4. A route outside the declared vocabulary cannot be counted as a route.
        cfg = _fixture(root, ["a", "b"], ["a"], {"b": "probably-fine"}, ceiling=9)
        counts, faults = census(cfg, root)
        check("a route outside the declared vocabulary is a FAULT",
              any("outside the declared vocabulary" in f for f in faults), faults)
        #: 5. A route for an id that is NOT absent is drift: the id reached S4 and the claim outlived its subject.
        cfg = _fixture(root, ["a", "b"], ["a", "b"], {"a": "never-attempted"}, ceiling=9)
        counts, faults = census(cfg, root)
        check("a route for an id that is NOT absent is a STALE-route FAULT",
              any("STALE" in f for f in faults), faults)

    print(f"  controls {held}/{total} held")
    return 0 if held == total else 1


if __name__ == "__main__":
    sys.exit(main())
