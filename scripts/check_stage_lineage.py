#!/usr/bin/env python3
"""check_stage_lineage.py — the S4 -> S5 -> S6 lineage reading, for a NAMED pair of faces (T-410).

WHY THIS EXISTS (T-410, MUST, and its gate named this file before the file existed). The register says: "S4 was
rewritten a month after the stages derived from it, and no receipt records what the rewrite did, so the face must be
argued before it receives new rows." A register cannot argue a face; an instrument can only join one. This is the join.

WHAT IT CLAIMS, AND WHAT IT DOES NOT (D-3273 — a verdict may not claim more than its instrument).

  IT CLAIMS:  (a) the input face S5 NAMES in its own fingerprint is present and byte-identical to the digest S5
              declared; (b) every `fb_id` in S5 exists in that declared S4 face; (c) every `fb_id` in S6 is either in
              S5 or in one of the run's DECLARED non-principle sidecars (D2590), and S6 declares WHICH S5 face it
              read and that face still hashes to what S6 declared; (d) whether each face DECLARES an input at all.
  IT DOES NOT CLAIM: that a row's FIELDS were not rewritten underneath a stable `fb_id`, or that a face differs from
              its predecessor only by a named delta. A field-level delta is T-410 clause (1) and is not measurable by
              a join; the instrument prints the counts a person needs to ask that question, never the answer.

THE ONE THING IT REFUSES TO DO IS COMPARE TOTALS. `status.py` prints 3,411 merged / 3,411 verified / 3,411 committed.
Equal totals are compatible with a correct funnel, with a passthrough, and with two of the three faces being the same
file. Only an ID JOIN separates those, so the id join is the reading and a matching COUNT is never reported as a pass.

THE NON-PRINCIPLE TIER IS DECLARED, NOT UNJOINED (D2590, corrected 2026-11-23). S6 appends S4-sidecar rows that by
declaration never pass S5 (`stage6_commit.py`: `fbs.extend(non_fb_rows)`), so they are S6-only BY CONSTRUCTION. The
first version of this file scored them as unjoined — MEASURED on rechunk-v4 that was 1,049 rows, which a reader would
have chased as a lineage defect when the receipt says D2590. A gate that reports a declared population as a fault is
a gate that trains its readers to ignore it, so the tier is now joined to the SIDECARS by id and must account for
every S6-only row. An S6-only row in NO sidecar stays a fault.

THE DECLARATION IS READ FROM ITS OWN STORE, AND THAT CORRECTION IS THE POINT. This file's first version looked for
S6's input declaration inside `checkpoint.jsonl.code_fingerprint`, a sidecar that by design carries only
{fingerprint_id, stage_key} — so it could never have found one, whatever S6 wrote. The declaration belongs in the
`*.input_fingerprint.json` that `scripts/verify_declared_inputs.py` already scans; the suffix and the writer are read
from that ONE home (C12), never spelled a second time here.

EXIT CODES (the repo's convention): 0 = every declared edge verified and every face joins; 1 = a defect (digest
mismatch, unjoined ids, an unattributed S6-only row, or a face that declares no input); 2 = CANNOT MEASURE (a
declaration is missing or unreadable).

Usage:
    python3 scripts/check_stage_lineage.py --s5 <stage5 dir> --s6 <stage6 dir>
    python3 scripts/check_stage_lineage.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

#: The repo root, so the ONE home of the sidecar names can be imported rather than re-spelled (C12).
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from pipeline.pipeline_paths import (  # noqa: E402 - the ONE home of the S4 sidecar names (C12)
    S4_GE_OUTPUT,
    S4_PI_OUTPUT,
    S4_PT_OUTPUT,
    S4_TI_OUTPUT,
)
from pipeline.stamp import (  # noqa: E402 - the ONE home of the declaration's path and payload (C12)
    stage_input_fingerprint_path,
)

#: The non-principle sidecars S6 appends under D2590, named by the config-owned constants, never by a literal here.
NON_FB_OUTPUTS: tuple[str, ...] = (S4_PT_OUTPUT, S4_PI_OUTPUT, S4_GE_OUTPUT, S4_TI_OUTPUT)
#: The checkpoint every stage face is written to.
CKPT = "checkpoint.jsonl"


class CannotMeasure(RuntimeError):
    """A declaration is absent or unreadable, so no verdict can be formed. NEVER rc 1 (a fault) and never rc 0.

    WHY AN EXCEPTION AND NOT `raise SystemExit("...")`: `SystemExit` with a STRING exits 1, which is the code that
    means "this is a defect". Measured 2026-11-23 by this file's own selftest: the cannot-measure control returned 1
    and the instrument lied about its own convention. The message is printed at the boundary; the VALUE exits 2.
    """


def sha256_of(path: Path) -> str:
    """Return the sha256 of `path`, read in chunks so a 77 MB face does not enter memory (C24)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fb_ids(path: Path) -> set[str]:
    """Return every `fb_id` in a checkpoint face. A row with no `fb_id` is a FAULT, never silently skipped (C16)."""
    return read_face(path)[0]


def read_face(path: Path) -> tuple[set[str], int, dict[str, int]]:
    """(distinct ids, lines, {id: repeats}) for one face. THE DEDUP IS REPORTED, NEVER SILENT (T-410 clause 3).

    THE JOIN IS A SET BY CONSTRUCTION, and that is exactly why the collapse must be MEASURED rather than assumed
    away: `fb_id` is NOT unique upstream (MEASURED: the S2 checkpoint holds 8,217 rows / 8,212 distinct), so a
    reader that silently set()-ed a face would report 6,000 ids for a 6,400-line face and the 400 lost rows would
    be invisible - the same "same counts, different ids" defect one level down. Every S4/S5/S6 face is one row per
    FB (S6's own `_assert_fb_id_unique` enforces it for S5), so a repeat HERE is a defect the caller must name.
    """
    out: set[str] = set()
    seen: dict[str, int] = {}
    lines = 0
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            lines += 1
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"FAIL-CLOSED (C16): {path}:{n} is not JSON - {exc}") from exc
            fid = row.get("fb_id")
            if not fid:
                raise SystemExit(f"FAIL-CLOSED (C16): {path}:{n} carries no fb_id, so it cannot be joined to anything")
            fid = str(fid)
            seen[fid] = seen.get(fid, 0) + 1
            out.add(fid)
    return out, lines, {k: v for k, v in seen.items() if v > 1}


def read_json(path: Path) -> dict:
    """Read one declaration, refusing an absent file by NAME rather than by traceback."""
    if not path.is_file():
        raise CannotMeasure(f"{path} is absent")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CannotMeasure(f"{path} is not JSON - {exc}") from exc


def nonfb_ids(s4_dir: Path) -> tuple[set[str], list[str]]:
    """Every `fb_id` the run's DECLARED non-principle sidecars hold, and the names of the ones that are present.

    THE SIDECARS ARE MUTABLE AND THAT IS ALLOWED HERE. They describe the run's current S4 output, not a historical
    snapshot of it, so the claim this supports is CONTAINMENT ("every S6-only row is a declared non-FB row") and
    never equality. A sidecar that gained a row after S6 ran makes the set a superset and costs nothing; a sidecar
    that LOST a row leaves an S6-only id unattributed and the instrument says so by id.
    """
    out: set[str] = set()
    present: list[str] = []
    for name in NON_FB_OUTPUTS:
        path = s4_dir / name
        if path.is_file():
            present.append(name)
            out |= fb_ids(path)
    return out, present


def rc(s5_dir: Path, s6_dir: Path) -> int:
    """`check`, with the cannot-measure path folded into the exit code instead of escaping as a traceback."""
    try:
        return check(s5_dir, s6_dir)
    except CannotMeasure as exc:
        print(f"CANNOT MEASURE (rc 2): {exc}")
        return 2


def check(s5_dir: Path, s6_dir: Path) -> int:
    """Join the declared chain S5 -> S4 and S6 -> S5. Returns 0, 1 or 2 per the module docstring."""
    if not (s5_dir / CKPT).is_file():
        raise CannotMeasure(f"{s5_dir / CKPT} is absent")
    if not (s6_dir / CKPT).is_file():
        raise CannotMeasure(f"{s6_dir / CKPT} is absent")

    fp = read_json(s5_dir / stage_input_fingerprint_path(CKPT))
    inp = fp.get("input") or {}
    declared_path = str(inp.get("s4_checkpoint") or "").strip()
    declared_sha = str(inp.get("s4_checkpoint_sha256") or "").strip()
    if not declared_path or not declared_sha:
        print(f"CANNOT MEASURE (rc 2): {s5_dir} declares no s4_checkpoint/s4_checkpoint_sha256")
        return 2

    s4 = Path(declared_path)
    print(f"S5 -> S4 declared: {s4}")
    if not s4.is_file():
        print("  DEFECT: the declared S4 face is ABSENT - the lineage cannot be read (rc 2)")
        return 2
    live = sha256_of(s4)
    edge_ok = live == declared_sha
    print(f"  declared sha256 {declared_sha[:16]} | live {live[:16]} | {'MATCH' if edge_ok else 'MISMATCH'}")

    s4_ids, s4_lines, s4_dups = read_face(s4)
    s5_ids, s5_lines, s5_dups = read_face(s5_dir / CKPT)
    s6_ids, s6_lines, s6_dups = read_face(s6_dir / CKPT)
    print(f"  ids: S4 {len(s4_ids)} | S5 {len(s5_ids)} | S6 {len(s6_ids)}")
    print(f"  lines vs distinct (the dedup the join performs): "
          f"S4 {s4_lines}/{len(s4_ids)} | S5 {s5_lines}/{len(s5_ids)} | S6 {s6_lines}/{len(s6_ids)}")
    dup_faces = [name for name, dups in
                 (("S4", s4_dups), ("S5", s5_dups), ("S6", s6_dups)) if dups]
    for name, dups in (("S4", s4_dups), ("S5", s5_dups), ("S6", s6_dups)):
        if dups:
            print(f"  {name} REPEATS {len(dups)} id(s); first: {sorted(dups)[:3]}")

    #: THE JOIN IS THE READING. Counts are printed as context and never as the verdict.
    not_in_s4 = sorted(s5_ids - s4_ids)
    not_in_s5 = sorted(s6_ids - s5_ids)
    print(f"  S5 ids absent from the DECLARED S4 face: {len(not_in_s4)}")
    for fid in not_in_s4[:5]:
        print(f"    - {fid[:24]}")
    print(f"  S6 ids absent from S5: {len(not_in_s5)}")

    #: The declared non-principle tier (D2590): S6-only BY CONSTRUCTION, joined to the sidecars by id.
    declared_side, side_names = nonfb_ids(s4.parent)
    attributed = sorted(set(not_in_s5) & declared_side)
    unattributed = sorted(set(not_in_s5) - declared_side)
    if not_in_s5:
        print(f"  of those, declared non-principle (D2590) rows: {len(attributed)} "
              f"from {len(side_names)} sidecar(s) {side_names}")
        print(f"  UNATTRIBUTED S6-only rows: {len(unattributed)}")
        for fid in unattributed[:5]:
            print(f"    - {fid[:24]}")

    #: S6 MUST DECLARE WHICH S5 FACE IT READ, in the sidecar the verifier already scans (C12) - never in the
    #: code fingerprint, which answers "which code wrote this" and carries no input by design.
    s6_fp_path = stage_input_fingerprint_path(s6_dir / CKPT)
    if not s6_fp_path.is_file():
        #: AN ABSENT DECLARATION IS A FAULT, NOT A CANNOT-MEASURE: the face exists and says nothing, which is the
        #: defect this instrument was built to name. Only an UNREADABLE one is rc 2 (no verdict can be formed).
        s6_doc: dict = {}
    else:
        s6_doc = read_json(s6_fp_path)
    s6_in = s6_doc.get("input") or {}
    s6_decl_path = str(s6_in.get("s5_checkpoint") or "").strip()
    s6_decl_sha = str(s6_in.get("s5_checkpoint_sha256") or "").strip()
    s6_declares_input = bool(s6_decl_path and s6_decl_sha)
    print(f"S6 declares its input face: {s6_declares_input} (keys: {sorted(s6_doc)})")
    s6_edge_ok = False
    if s6_declares_input:
        s5_live = sha256_of(s5_dir / CKPT)
        s6_edge_ok = s6_decl_sha == s5_live
        print(f"  declared s5 sha256 {s6_decl_sha[:16]} | live {s5_live[:16]} | "
              f"{'MATCH' if s6_edge_ok else 'MISMATCH'}")

    faults = []
    if dup_faces:
        faults.append(f"a face that must be one row per fb_id REPEATS ids ({', '.join(dup_faces)}), so the set "
                      f"join would silently absorb the duplicates")
    if not edge_ok:
        faults.append("the S4 face no longer matches the digest S5 declared")
    if not_in_s4:
        faults.append(f"{len(not_in_s4)} S5 id(s) do not exist in the S4 face S5 named")
    if unattributed:
        faults.append(f"{len(unattributed)} S6 id(s) are neither in S5 nor in a declared non-principle sidecar")
    if not s6_declares_input:
        faults.append("S6 declares no input face, so S6 -> S5 is undeclared rather than verified")
    elif not s6_edge_ok:
        faults.append("the S5 face no longer matches the digest S6 declared")

    if faults:
        print("DEFECT: " + "; ".join(faults))
        return 1
    print("ok lineage: every declared edge verified and every face joins by fb_id")
    return 0


def _selftest() -> int:
    """Known-answer controls, in BOTH directions, on synthetic faces (no pipeline read, no model).

    THE HARD NEGATIVE IS THE POINT (D-3613): a pair whose TOTALS MATCH and whose ids do not. A reader that compares
    counts passes it; this one must refuse it. A control validated only on the easy negative is a control that has
    never been asked the question it exists for.
    """
    checks: list[tuple[str, bool]] = []

    def write_jsonl(path: Path, ids) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps({"fb_id": i}) + "\n" for i in ids), encoding="utf-8")

    def build(
        root: Path,
        s4_ids,
        s5_ids,
        s6_ids,
        *,
        sidecar_ids=(),
        tamper_s4_sha=False,
        declare_s6_input=True,
        tamper_s6_sha=False,
    ) -> tuple[Path, Path]:
        s4 = root / "s4" / CKPT
        write_jsonl(s4, s4_ids)
        if sidecar_ids:
            write_jsonl(root / "s4" / NON_FB_OUTPUTS[0], sidecar_ids)
        s5 = root / "s5"
        write_jsonl(s5 / CKPT, s5_ids)
        declared = sha256_of(s4)
        if tamper_s4_sha:
            declared = "0" * 64
        stage_input_fingerprint_path(s5 / CKPT).write_text(
            json.dumps({"input": {"s4_checkpoint": str(s4), "s4_checkpoint_sha256": declared}}),
            encoding="utf-8",
        )
        s6 = root / "s6"
        write_jsonl(s6 / CKPT, s6_ids)
        if declare_s6_input:
            live_s5 = sha256_of(s5 / CKPT)
            stage_input_fingerprint_path(s6 / CKPT).write_text(
                json.dumps({
                    "stage_key": "stage6",
                    "input": {
                        "s5_checkpoint": str(s5 / CKPT),
                        "s5_checkpoint_sha256": "1" * 64 if tamper_s6_sha else live_s5,
                    },
                }),
                encoding="utf-8",
            )
        return s5, s6

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)

        s5, s6 = build(root / "good", ["a", "b"], ["a", "b"], ["a", "b"])
        checks.append(("a fully declared, fully joining chain is GREEN", rc(s5, s6) == 0))

        s5, s6 = build(root / "nodecl", ["a", "b"], ["a", "b"], ["a", "b"], declare_s6_input=False)
        checks.append(("a face that declares NO input is a DEFECT (rc 1), never a quiet pass", rc(s5, s6) == 1))

        s5, s6 = build(root / "ids", ["a", "b"], ["a", "b"], ["c", "d"])
        checks.append(("SAME COUNTS and DIFFERENT IDS is refused (the shape a count-comparison passes)",
                       rc(s5, s6) == 1))

        s5, s6 = build(root / "sha", ["a"], ["a"], ["a"], tamper_s4_sha=True)
        checks.append(("an S4 face that no longer matches the declared digest is refused", rc(s5, s6) == 1))

        s5, s6 = build(root / "subset", ["a", "b"], ["a"], ["a"])
        checks.append(("a strict subset that joins is GREEN (a face may drop rows, never invent them)",
                       rc(s5, s6) == 0))

        s5, s6 = build(root / "s6sha", ["a"], ["a"], ["a"], tamper_s6_sha=True)
        checks.append(("an S6 face whose declared S5 digest no longer matches is refused (the S5 face moved)",
                       rc(s5, s6) == 1))

        s5, s6 = build(root / "nonfb", ["a"], ["a"], ["a", "n1", "n2"], sidecar_ids=["n1", "n2"])
        checks.append(("S6-only rows that ARE declared non-principle sidecar rows are GREEN (D2590)",
                       rc(s5, s6) == 0))

        s5, s6 = build(root / "nonfb_gap", ["a"], ["a"], ["a", "n1", "ghost"], sidecar_ids=["n1"])
        checks.append(("an S6-only row in NO declared sidecar is refused BY ID, not by count", rc(s5, s6) == 1))

        s5, s6 = build(root / "dups", ["a"], ["a", "a"], ["a"])
        checks.append(("a face that REPEATS an fb_id is refused, never absorbed by the set join", rc(s5, s6) == 1))

        bad = root / "nofp"
        bad.mkdir()
        (bad / CKPT).write_text("", encoding="utf-8")
        checks.append(("a missing declaration is rc 2 (cannot measure), never rc 0", rc(bad, bad) == 2))

    for title, ok in checks:
        print(f"{'ok  ' if ok else 'FAIL'}  {title}")
    failed = sum(1 for _, ok in checks if not ok)
    print(f"{'ok' if not failed else 'FAILED'} lineage controls: {len(checks) - failed}/{len(checks)}")
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--s5", default=None, help="the stage5 face directory (declares its S4 input)")
    ap.add_argument("--s6", default=None, help="the stage6 face directory (declares its S5 input)")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls on synthetic faces")
    args = ap.parse_args(argv)

    if args.selftest:
        return _selftest()
    #: NO DEFAULT FACE (T-410). The newest stage4 entry in the tree was `smoke_live_cribs`, so a default would
    #: read a smoke fixture and report it as the production lineage - a wrong answer delivered confidently.
    if not args.s5 or not args.s6:
        ap.error("--s5 and --s6 are both required: the run must be NAMED, because a default face is a guess")
    return rc(Path(args.s5), Path(args.s6))


if __name__ == "__main__":
    sys.exit(main())
