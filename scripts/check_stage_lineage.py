#!/usr/bin/env python3
"""check_stage_lineage.py — the S4 -> S5 -> S6 lineage reading, for a NAMED pair of faces (T-410).

WHY THIS EXISTS (T-410, MUST, and its gate named this file before the file existed). The register says: "S4 was
rewritten a month after the stages derived from it, and no receipt records what the rewrite did, so the face must be
argued before it receives new rows." A register cannot argue a face; an instrument can only join one. This is the join.

WHAT IT CLAIMS, AND WHAT IT DOES NOT (D-3273 — a verdict may not claim more than its instrument).

  IT CLAIMS:  (a) the input face S5 NAMES in its own fingerprint is present and byte-identical to the digest S5
              declared; (b) every `fb_id` in S5 exists in that declared S4 face; (c) every `fb_id` in S6 exists in S5;
              (d) whether each face DECLARES an input at all.
  IT DOES NOT CLAIM: that S6's declared input (when one exists) is the right one, that the fields of a row were not
              rewritten underneath a stable `fb_id`, or that the faces differ only by the named delta. A field-level
              delta is T-410 clause (1) and is not measurable by a join; the instrument prints the counts a person
              needs to ask that question, and never the answer.

THE ONE THING IT REFUSES TO DO IS COMPARE TOTALS. `status.py` prints 3,411 merged / 3,411 verified / 3,411 committed.
Equal totals are compatible with a correct funnel, with a passthrough, and with two of the three faces being the same
file. Only an ID JOIN separates those, so the id join is the reading and a matching COUNT is never reported as a pass.

EXIT CODES (the repo's convention): 0 = every declared edge verified and every face joins; 1 = a defect (digest
mismatch, unjoined ids, or a face that declares no input); 2 = CANNOT MEASURE (a declaration is missing or unreadable).

Usage:
    python3 scripts/check_stage_lineage.py --s5 <stage5 dir> --s6 <stage6 dir>
    python3 scripts/check_stage_lineage.py --selftest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

#: The declaration files this reader joins on. BOTH are the pipeline's own; naming them here is a POINTER to the
#: writer's contract, never a second home for its content (C12).
S5_FP = "checkpoint.jsonl.input_fingerprint.json"
S6_FP = "checkpoint.jsonl.code_fingerprint"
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
    out: set[str] = set()
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"FAIL-CLOSED (C16): {path}:{n} is not JSON - {exc}") from exc
            fid = row.get("fb_id")
            if not fid:
                raise SystemExit(f"FAIL-CLOSED (C16): {path}:{n} carries no fb_id, so it cannot be joined to anything")
            out.add(str(fid))
    return out


def read_json(path: Path) -> dict:
    """Read one declaration, refusing an absent file by NAME rather than by traceback."""
    if not path.is_file():
        raise CannotMeasure(f"{path} is absent")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CannotMeasure(f"{path} is not JSON - {exc}") from exc


def rc(s5_dir: Path, s6_dir: Path) -> int:
    """`check`, with the cannot-measure path folded into the exit code instead of escaping as a traceback."""
    try:
        return check(s5_dir, s6_dir)
    except CannotMeasure as exc:
        print(f"CANNOT MEASURE (rc 2): {exc}")
        return 2


def check(s5_dir: Path, s6_dir: Path) -> int:
    """Join the declared chain S5 -> S4 and S6 -> S5. Returns 0, 1 or 2 per the module docstring."""
    fp = read_json(s5_dir / S5_FP)
    inp = fp.get("input") or {}
    declared_path = str(inp.get("s4_checkpoint") or "").strip()
    declared_sha = str(inp.get("s4_checkpoint_sha256") or "").strip()
    if not declared_path or not declared_sha:
        print(f"CANNOT MEASURE (rc 2): {s5_dir / S5_FP} declares no s4_checkpoint/s4_checkpoint_sha256")
        return 2

    s4 = Path(declared_path)
    print(f"S5 -> S4 declared: {s4}")
    if not s4.is_file():
        print(f"  DEFECT: the declared S4 face is ABSENT - the lineage cannot be read (rc 2)")
        return 2
    live = sha256_of(s4)
    edge_ok = live == declared_sha
    print(f"  declared sha256 {declared_sha[:16]} | live {live[:16]} | {'MATCH' if edge_ok else 'MISMATCH'}")

    s4_ids = fb_ids(s4)
    s5_ids = fb_ids(s5_dir / CKPT)
    s6_ids = fb_ids(s6_dir / CKPT)
    print(f"  ids: S4 {len(s4_ids)} | S5 {len(s5_ids)} | S6 {len(s6_ids)}")

    #: THE JOIN IS THE READING. Counts are printed as context and never as the verdict.
    not_in_s4 = sorted(s5_ids - s4_ids)
    not_in_s5 = sorted(s6_ids - s5_ids)
    print(f"  S5 ids absent from the DECLARED S4 face: {len(not_in_s4)}")
    for fid in not_in_s4[:5]:
        print(f"    - {fid[:24]}")
    print(f"  S6 ids absent from S5: {len(not_in_s5)}")
    for fid in not_in_s5[:5]:
        print(f"    - {fid[:24]}")

    #: A FACE THAT DECLARES NO INPUT IS THE DEFECT THIS INSTRUMENT EXISTS TO NAME (measured 2026-11-23: S6's
    #: code_fingerprint carries only {fingerprint_id, stage_key}, so the S6 -> S5 edge is undeclared, not wrong).
    s6_fp = read_json(s6_dir / S6_FP)
    s6_declares_input = any(k for k in s6_fp if "input" in k.lower() or "s5" in k.lower())
    print(f"S6 declares its input face: {s6_declares_input} (keys: {sorted(s6_fp)})")

    faults = []
    if not edge_ok:
        faults.append("the S4 face no longer matches the digest S5 declared")
    if not_in_s4:
        faults.append(f"{len(not_in_s4)} S5 id(s) do not exist in the S4 face S5 named")
    if not_in_s5:
        faults.append(f"{len(not_in_s5)} S6 id(s) do not exist in S5")
    if not s6_declares_input:
        faults.append("S6 declares no input face, so S6 -> S5 is undeclared rather than verified")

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

    def build(root: Path, s4_ids, s5_ids, s6_ids, *, tamper_sha=False, declare_s6_input=False) -> tuple[Path, Path]:
        s4 = root / "s4" / CKPT
        s4.parent.mkdir(parents=True)
        s4.write_text("".join(json.dumps({"fb_id": i}) + "\n" for i in s4_ids), encoding="utf-8")
        s5 = root / "s5"
        s5.mkdir()
        (s5 / CKPT).write_text("".join(json.dumps({"fb_id": i}) + "\n" for i in s5_ids), encoding="utf-8")
        declared = sha256_of(s4)
        if tamper_sha:
            declared = "0" * 64
        (s5 / S5_FP).write_text(json.dumps({"input": {"s4_checkpoint": str(s4),
                                                      "s4_checkpoint_sha256": declared}}), encoding="utf-8")
        s6 = root / "s6"
        s6.mkdir()
        (s6 / CKPT).write_text("".join(json.dumps({"fb_id": i}) + "\n" for i in s6_ids), encoding="utf-8")
        fp = {"fingerprint_id": "f", "stage_key": "stage6"}
        if declare_s6_input:
            fp["s5_input_sha256"] = "x"
        (s6 / S6_FP).write_text(json.dumps(fp), encoding="utf-8")
        return s5, s6

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        s5, s6 = build(root / "good", ["a", "b"], ["a", "b"], ["a", "b"], declare_s6_input=True)
        checks.append(("a fully declared, fully joining chain is GREEN", rc(s5, s6) == 0))

        s5, s6 = build(root / "counts", ["a", "b"], ["a", "b"], ["a", "b"], declare_s6_input=False)
        checks.append(("a face that declares NO input is a DEFECT (rc 1), never a quiet pass", rc(s5, s6) == 1))

        s5, s6 = build(root / "ids", ["a", "b"], ["a", "b"], ["c", "d"], declare_s6_input=True)
        checks.append(("SAME COUNTS and DIFFERENT IDS is refused (the shape a count-comparison passes)",
                       rc(s5, s6) == 1))

        s5, s6 = build(root / "sha", ["a"], ["a"], ["a"], tamper_sha=True, declare_s6_input=True)
        checks.append(("an S4 face that no longer matches the declared digest is refused", rc(s5, s6) == 1))

        s5, s6 = build(root / "subset", ["a", "b"], ["a"], ["a"], declare_s6_input=True)
        checks.append(("a strict subset that joins is GREEN (a face may drop rows, never invent them)",
                       rc(s5, s6) == 0))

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
    ap.add_argument("--s6", default=None, help="the stage6 face directory to join against it")
    ap.add_argument("--selftest", action="store_true", help="known-answer controls on synthetic faces")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if not args.s5 or not args.s6:
        #: NO DEFAULT FACE, ON PURPOSE. The newest run under a stage directory can be a SMOKE run (measured
        #: 2026-11-23: `smoke_live_cribs` was the newest stage4 entry), so a default would prove the lineage of a
        #: test. The pair is an argument or the instrument does not run.
        ap.error("--s5 and --s6 are both required (there is deliberately no default face)")
    return rc(Path(args.s5), Path(args.s6))


if __name__ == "__main__":
    raise SystemExit(main())
