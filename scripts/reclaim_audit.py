#!/usr/bin/env python3
"""reclaim_audit.py — WHAT MAY LEAVE THE DISK, AND ON WHOSE WORD. Read-only: this file deletes nothing.

THE QUESTION IT ANSWERS, AND WHY A DIRECTORY LISTING CANNOT. "The folder is cluttered, free up space" is not
answerable by size, because the biggest trees in this repository are the ones that must not move: a 26 GB archive
that is the only copy of what was removed from the tree, a 4.3 GB set of DB snapshots that is the only rollback
point, and a 5.4 GB pre-image store that R-D410 makes evidence. Sorting by size would propose deleting the
evidence first. So the audit sorts by a READING instead - four of them, declared in config/retention.yaml:

  REGENERABLE  the bytes are a pure function of a command that reruns in seconds            -> deletable
  GIT_DUPLEX   the bytes duplicate a pre-image git already holds in its object store        -> rotatable
  SOLE_COPY    the bytes exist nowhere else in this tree                                    -> owner word
  CITED        the name appears in a register, a decision or a bug                          -> never automatic

and CITED outranks every other class, because a register that names a byte is that byte's only claim to being
evidence (D-3013: retire the NAME first, delete the BYTES second).

WHAT IT REFUSES TO DO.
  * It does not delete, move or truncate anything. There is no --apply and no code path that would reach one.
    The act is a separate receipted step taken AFTER the owner's word, so the instrument that recommends can
    never be the instrument that executes (D-3013, D-2713 -> D-2714).
  * It does not propose an UNKNOWN as deletable. A pre-image whose git-tracked subject cannot be identified
    DOWNGRADES to SOLE_COPY (owner word), because the fail-safe direction for a deletion guard is to keep.
  * It does not read a disk floor from config: the free-space reading is taken live, because a floor copied
    into a file is a number that goes stale in silence (C12's own rule, D-3399 clause 1).

Usage:
    python3 scripts/reclaim_audit.py                 # the table, and the proposal text
    python3 scripts/reclaim_audit.py --receipt       # also write governance/evidence/reclaim_audit_<date>.json
    python3 scripts/reclaim_audit.py --selftest      # 21 known answers over SYNTHETIC entries, no filesystem

EXIT: 0 the audit ran | 1 a fault (an unreadable config, a home that does not exist) | 2 the config is unusable.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG_PATH = ROOT / "config" / "retention.yaml"
RECEIPT_DIR = ROOT / "governance" / "evidence"

#: A name shorter than this is not searched for in the citation surfaces: a three-character filename occurs in
#: prose by accident, so a hit would be noise rather than evidence. 12 is a declared constant, not a measurement.
MIN_CITABLE_NAME = 12

#: Directory names that occur THROUGHOUT the tree rather than at one declared path. Declared, not sniffed: a
#: name is on this list because the config names it as a home, never because it looked scattered.
SCATTERED_DIRNAMES = frozenset({"__pycache__", ".pytest_cache", ".ruff_cache"})

ROUTE_DELETE = "regenerable"
ROUTE_ROTATE = "git_duplex"
ROUTE_OWNER = "sole_copy"
CITED = "cited"


def _load_cfg(path: Path = CFG_PATH) -> dict:
    """Read the declaration of record. FAIL CLOSED: an absent or unparseable policy is exit 2, never a default."""
    import yaml  # local import so --selftest runs without site-packages yaml being importable first

    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # noqa: BLE001 - the interpreter/config distinction is the point (BUG-1134)
        raise SystemExit(
            f"FATAL: cannot read {path}: {exc} - the retention policy is the audit's only authority"
        ) from exc
    for key in ("homes", "keep", "citation_surfaces"):
        if key not in doc:
            raise SystemExit(
                f"FATAL: {path} declares no '{key}' - an audit with no policy must not guess one"
            )
    return doc


def _bytes_of(path: Path) -> int:
    """Bytes of a file or a directory tree, symlinks NOT followed (a followed link double-counts its target)."""
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for child in path.rglob("*"):
        if child.is_symlink() or not child.is_file():
            continue
        try:
            total += child.stat().st_size
        except OSError:
            continue
    return total


def _decode_surface(rel: str, raw: bytes) -> str:
    """Decode one declared CITATION SURFACE, strict, NAMING it when it cannot be decoded (C16/BUG-511).

    WHY STRICTER THAN EVERY OTHER READ HERE (D-2642, paid in code 2026-11-10). `_cited_names` decides whether an
    archive row is CITED, and the ROUTE follows from that verdict. A repair (`errors="replace"`) does not crash - it
    turns the bad byte into U+FFFD - so a name can move in or out of a substring test, and the consequence is not a
    misreported count: it can mis-route a DELETION. 0xD1 is an em dash in Mac Roman and 'N-tilde' in cp1252
    (BUG-511), so neither a guess nor a repair is detectably wrong downstream. A citation surface is an artifact
    whose encoding is a declared fact, therefore it is decoded strictly and the failure names the surface.
    """
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SystemExit(f"FATAL: citation surface {rel} is not valid UTF-8 ({exc.reason} at byte {exc.start}) - "
                         f"a repaired byte can move a name in or out of the CITED test that decides a deletion "
                         f"route (C16/BUG-511)") from exc


def _cited_names(cfg: dict) -> tuple[str, list[str]]:
    """(the CONCATENATED text of every declared citation surface, the FAULTS) - one read, then substring tests.

    A DECLARED SURFACE THAT CANNOT BE READ IS A FAULT, NOT A GAP (D-3445). The first version skipped an absent or
    unreadable surface with `continue`, and the consequence is the worst direction this file can fail in: the CITED
    class is computed by substring test against this blob, so an unreadable register EMPTIES it, and every entry
    that register names routes to `git_duplex` and becomes rotatable - i.e. a permissions change or a rename would
    silently convert EVIDENCE into a rotation candidate, with the audit still exiting 0. The same file already
    refuses a mere ENCODING error loudly (`_decode_surface`); the asymmetry was the tell.
    """
    blob: list[str] = []
    faults: list[str] = []
    for rel in cfg["citation_surfaces"]:
        p = ROOT / rel
        if not p.is_file():
            faults.append(
                f"{rel}: declared as a citation surface and ABSENT - the CITED class is computed against these "
                "files, so a missing one silently makes the entries it names look rotatable (D-3445)"
            )
            continue
        try:
            blob.append(_decode_surface(rel, p.read_bytes()))
        except OSError as exc:
            faults.append(f"{rel}: declared as a citation surface and UNREADABLE ({exc}) - the CITED class cannot "
                          "be computed, so no entry may be routed as if it had been (D-3445)")
    return "\n".join(blob), faults


def _tracked_basenames() -> set[str]:
    """Basenames of every git-tracked path - the object store's own answer to 'is there another copy?'."""
    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False
        )
    except OSError:
        return set()
    return {Path(line).name for line in out.stdout.splitlines() if line.strip()}


def _git_duplex_subject(name: str) -> str:
    """The tracked basename a pre-image duplicates, or '' when the name does not encode one.

    `decisions.PRE_d3405_..._20261109T113454029751Z.yaml` duplicates `decisions.yaml`: the writer puts the
    original stem first and keeps the extension LAST, so the subject is stem + the final extension. Getting this
    wrong is not cosmetic - a miss sends a git-redundant copy to the owner-word class, which is the safe
    direction, but it also means the audit silently stops finding the 883 MB it was built to find.
    """
    if ".PRE_" not in name:
        return ""
    stem, _, rest = name.partition(".PRE_")
    ext = rest.rsplit(".", 1)[-1] if "." in rest else ""
    return f"{stem}.{ext}" if ext else stem


def _rel(path: Path) -> str:
    """The repo-relative spelling git answers in, or '' when the entry sits outside the repository."""
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return ""


def _git_holds(paths: list[Path]) -> dict[str, str]:
    """The repo-relative paths whose EXACT BYTES git already holds - the object store asked once per BYTE.

    WHY THE BYTE IS THE UNIT (D-3444). The class this feeds is called GIT_DUPLEX and its claim is about CONTENT:
    "the bytes duplicate a pre-image git already holds in its object store". The first version of this test asked a
    NAME (`git ls-files` basenames) instead, and a name is a PROXY for that fact: a pre-image is taken from the
    WORKING TREE, so a pre-image taken while its subject was DIRTY holds bytes that were never committed.
    MEASURED 2026-11-11 on `backups/`: 412 of 1,048 pre-images (0.53 GiB) are exactly that, and the name test
    called every one of them rotatable - a proposal to delete the only copy. A proxy standing in for the fact is
    the BUG-1397/BUG-1398 class: the count's unit was not the unit asked for.

    IT RETURNS {repo-relative path: blob sha} for the REACHABLE blobs only, because the sha is the licence
    a later act must present (BUG-1402): a boolean here would force the executor to re-derive the fact it
    was handed, which is a second home for the class's own premise.

    THREE git calls for the whole population, never three per file: `hash-object --stdin-paths`, then
    `cat-file --batch-check`, then `rev-list --objects --all` - because PRESENCE is not REACHABILITY, and only a
    reachable blob survives the next `git gc` (BUG-1402). A hash or a check that does not answer for EVERY input returns NOTHING, because an
    unreadable object store is UNKNOWN and UNKNOWN must never read as "redundant" (the fail-closed direction,
    D-2644/BUG-1083).
    """
    #: ONLY FILES. A home may hold DIRECTORIES (`backups/` holds three), and `hash-object --stdin-paths` answers
    #: NOTHING for one - so a single directory in the batch made the count disagree and blanked the whole class,
    #: turning 636 rotatable pre-images into owner-word debt. A fact is asked per BYTE, so the population is
    #: exactly the things that have bytes.
    rel = [r for r in (_rel(p) for p in paths if p.is_file()) if r]
    if not rel:
        return {}
    try:
        hashed = subprocess.run(
            ["git", "hash-object", "--stdin-paths"],
            cwd=ROOT,
            input="\n".join(rel) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
        shas = [s for s in hashed.stdout.split() if s]
        if len(shas) != len(rel):
            return {}
        checked = subprocess.run(
            ["git", "cat-file", "--batch-check"],
            cwd=ROOT,
            input="\n".join(shas) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return {}
    answers = checked.stdout.splitlines()
    if len(answers) != len(shas):
        return {}
    present: dict[str, str] = {}
    for name, answer in zip(rel, answers, strict=True):
        parts = answer.split()
        if len(parts) >= 2 and parts[1] == "blob":
            present[name] = parts[0]
    return _held_blobs(present, _reachable_objects())


def _held_blobs(present: dict[str, str], reachable: set[str]) -> dict[str, str]:
    """{path: blob-sha} for the subset that is REACHABLE - the licence, in the form an act can present.

    `_held_from` is the same fact collapsed to its keys. Both exist because the two readers want different
    things: the CLASSIFIER only asks "is it held" (a set), and the EXECUTOR must NAME the blob it verified
    (a mapping). Deriving one from the other keeps the reachability rule in exactly one place.
    """
    return {name: sha for name, sha in present.items() if sha in reachable}


def _held_from(present: dict[str, str], reachable: set[str]) -> set[str]:
    """The subset of `present` ({path: blob-sha}) whose blob is REACHABLE - the only licence a rotation may take.

    WHY PRESENCE IS NOT ENOUGH (BUG-1402, MEASURED 2026-11-11). `git cat-file -e <sha>` answers "is this object in
    the store", not "will it still be there tomorrow". MEASURED over the whole pre-image population: 638 blobs are
    present, 627 are reachable from a ref, and **11 are present but UNREACHABLE** - `git gc --prune` may remove
    them. A licence granted on presence can therefore lose bytes at the next housekeeping run, and the loss would
    be invisible: the deletion was licensed, the pre-image is gone, and the store no longer has it either.

    Written as a pure function so the control can prove the distinction without a git repository, and so the
    direction is visible in one place: an unreachable blob DOWNGRADES its file to owner word, never to "redundant".
    """
    return {name for name, sha in present.items() if sha in reachable}


def _reachable_objects() -> set[str]:
    """Every object reachable from any ref - ONE call for the whole population. UNREADABLE returns the EMPTY set,
    which downgrades every candidate to owner word (fail-closed: nothing is redundant if git cannot say what it
    holds)."""
    try:
        rev = subprocess.run(
            ["git", "rev-list", "--objects", "--all"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return set()
    if rev.returncode != 0:
        return set()
    return {line.split(" ", 1)[0] for line in rev.stdout.splitlines() if line}


def classify(
    name: str, declared_route: str, cited_blob: str, tracked: set[str], in_git: bool
) -> str:
    """The ONE judgment. Returns one of CITED / ROUTE_DELETE / ROUTE_ROTATE / ROUTE_OWNER.

    ORDER MATTERS AND IT IS THE WHOLE POINT: a citation outranks the declared route, and a git-duplex claim that
    git cannot substantiate DOWNGRADES to owner-word. Both directions point at KEEPING.

    `in_git` is a REQUIRED argument, not a default, because it is the class's own premise: a rotation licence is
    granted only when the bytes are recoverable, and a caller that has not measured that cannot claim it. Two
    facts are needed and neither substitutes for the other - `tracked` says the SUBJECT is versioned, `in_git`
    says THESE BYTES are in the object store. MEASURED 2026-11-11: 412 of 1,048 pre-images in `backups/` pass
    the name test and fail the byte test, which is why the name test alone proposed deleting sole copies.
    """
    if len(name) >= MIN_CITABLE_NAME and name in cited_blob:
        return CITED
    if declared_route == ROUTE_DELETE:
        return ROUTE_DELETE
    if declared_route == ROUTE_ROTATE:
        subject = _git_duplex_subject(name)
        if not (subject and subject in tracked):
            return ROUTE_OWNER
        return ROUTE_ROTATE if in_git else ROUTE_OWNER
    return ROUTE_OWNER


def _entries_for(home: Path) -> list[Path]:
    """The entries of a declared home. Two shapes, and telling them apart is the whole function.

    A NAMED HOME (`backups`, `knowledge pipeline/backups`, `backup/deletions`) is enumerated by its own children.
    A SCATTERED DIRNAME (`__pycache__`) is a name that appears throughout the tree, so it is globbed.

    MEASURED 2026-11-09, on the audit's own first live run: the previous version required `home.parent == ROOT`,
    so every NESTED home fell through to the glob branch and came back as ITSELF - `knowledge pipeline/backups`
    was reported as one 2.86 GiB row called `backups`, and `backup/deletions` as one 2.41 GiB row called
    `deletions`. Fourteen DB snapshots and nineteen vault directories were therefore invisible inside two rows,
    and the totals still looked plausible. A count that is right by coincidence is worse than a count that is
    wrong, because nothing prompts a second look.
    """
    if home.name in SCATTERED_DIRNAMES:
        return sorted(ROOT.glob(f"**/{home.name}"), key=lambda p: str(p))
    if home.is_dir():
        return sorted(home.iterdir(), key=lambda p: p.name)
    return sorted(ROOT.glob(f"**/{home.name}"), key=lambda p: str(p))


def audit(cfg: dict, cited_blob: str, tracked: set[str]) -> dict:
    """Classify every entry of every declared home. Pure enough to be driven by the selftest's own inputs."""
    rows: list[dict] = []
    faults: list[str] = []
    #: A REFUSED SURFACE MUST STAY REFUSED (D-3444). `citation_surfaces_refused` exists so the ledger that names
    #: every artefact it creates cannot be re-admitted by the next reader's intuition - but a declaration with no
    #: caller is a comment (BUG-482), so the refusal is ASSERTED here: a path that is both refused and declared is
    #: a contradiction that would put 961 entries into CITED while the file says they are not evidence.
    declared = set(cfg.get("citation_surfaces") or [])
    for entry in cfg.get("citation_surfaces_refused") or []:
        rel = (entry or {}).get("path") if isinstance(entry, dict) else entry
        if rel in declared:
            faults.append(
                f"{rel}: declared as a citation surface AND as a refused ledger - a ledger cannot make one of the "
                "artefacts it names evidence (D-3444)"
            )
    for home in cfg["homes"]:
        base = ROOT / home["path"]
        found = _entries_for(base)
        if not found:
            #: AN ABSENT REGENERABLE HOME IS THE CLEAN STATE, NOT A BLINDSPOT. Measured the hard way: deleting
            #: `.ruff_cache` in the same sitting made the next run report "a home nothing owns" over the very
            #: absence the act was meant to produce - an instrument that faults on its own success teaches the
            #: reader to ignore its faults. Only a home that is supposed to hold EVIDENCE can go missing.
            if {c["route"] for c in home["classes"]} == {ROUTE_DELETE}:
                continue
            faults.append(
                f"{home['path']}: declared home does not exist - a home nothing owns is a blindspot"
            )
            continue
        #: A HOME MAY DECLARE A SELECTOR. Without one, declaring a shared directory (the data root) would pull the
        #: LIVE database and the corpus into the audit and offer the mission as a candidate; with one, the audit
        #: sees exactly the entries the home is about. The filter runs BEFORE classification, so a selector can
        #: never widen a route.
        sel = home.get("select")
        if sel:
            found = [e for e in found if sel in e.name]
            if not found:
                continue
        multi = len(home["classes"]) > 1
        plan: list[tuple[Path, dict]] = []
        for entry in found:
            cls = home["classes"][0]
            if multi:
                for cand in home["classes"]:
                    if cand.get("match") and cand["match"] in entry.name:
                        cls = cand
                        break
            plan.append((entry, cls))
        #: ONE batched reading of the object store for this home's rotation candidates, so the class's premise is
        #: measured per byte instead of asserted per name (D-3444). Only rotate-candidates are hashed: a route that
        #: does not claim git redundancy has no reason to look.
        candidates = [e for e, c in plan if c["route"] == ROUTE_ROTATE]
        git_ok = _git_holds(candidates)
        if candidates and not git_ok:
            #: AN UNREADABLE OBJECT STORE MUST NOT READ AS A MEASURED ZERO. `_git_holds` returns {} when git cannot
            #: answer for every input (fail-closed, so every row downgrades to owner word), and the proposal would
            #: then print "ROTATE: 0 of 0" - indistinguishable from "nothing is rotatable". The direction is safe
            #: and the REPORT is a lie, which is the half that teaches a reader to trust a silence (D-3445).
            faults.append(
                f"{home['path']}: {len(candidates)} git-duplex candidate(s) but git answered NOTHING for their "
                "bytes - the object store is unreadable or the batch was refused, so every one of them has been "
                "downgraded to owner word and NO rotation can be proposed"
            )
        for entry, cls in plan:
            rel = _rel(entry)
            route = classify(entry.name, cls["route"], cited_blob, tracked, rel in git_ok)
            rows.append(
                {
                    "home": home["path"],
                    "name": entry.name,
                    "class": cls["name"],
                    "bytes": _bytes_of(entry),
                    "mtime": datetime.fromtimestamp(entry.stat().st_mtime).strftime("%Y-%m-%d"),
                    "route": route,
                    #: THE LICENCE TRAVELS (BUG-1402): a git-duplex row names the blob whose presence AND
                    #: reachability licensed it, so the executing act verifies a FACT rather than re-deriving
                    #: one. Every other route carries None, because no other route claims git redundancy.
                    "git_blob": git_ok.get(rel) if route == ROUTE_ROTATE else None,
                }
            )
    return {"homes": len(cfg["homes"]), "rows": rows, "faults": faults}


def declared_floor(cfg: dict) -> tuple[float | None, str]:
    """The ONE declared free-space floor, read from the file that declares it - never copied into retention.yaml.

    WHY THIS FUNCTION EXISTS. `config/retention.yaml` said "a floor copied into config is a number that goes stale
    in silence" and then copied one, as `150`, while this host's declared floor is `15`
    (`config/bench_preflight.yaml` -> environment.bench_min_free_gb). The typo stood in a receipt and in a minted
    decision for one sitting (D-3409). A declaration that NAMES its source cannot drift from it; a declaration
    that repeats the number always eventually does.

    Returns:
        (floor, note). `floor` is None when the named key cannot be resolved, and the note says which key and why:
        the audit REPORTS an unresolved floor rather than inventing one, because a made-up floor is a reading that
        cannot be contradicted.
    """
    import yaml  # local import, same reason as _load_cfg: --selftest must run without site-packages yaml

    spec = cfg.get("disk_floor") or {}
    src, key = spec.get("declared_at"), spec.get("declared_key")
    if not src or not key:
        return None, "floor UNRESOLVED: retention.yaml#disk_floor names no declared_at/declared_key"
    try:
        doc: object = yaml.safe_load((ROOT / str(src)).read_text(encoding="utf-8")) or {}
        for part in str(key).split("."):
            doc = doc[part]
        return float(doc), ""
    except (OSError, KeyError, TypeError, ValueError) as exc:
        return None, f"floor UNRESOLVED: {src}#{key} ({exc}) - not inventing one"


def inventory(res: dict) -> dict:
    """WHAT IS THERE, BEFORE ANYTHING LEAVES. One record per entry that a deletion could touch.

    WHY THIS EXISTS. A deletion that is safe for DISK is not automatically safe for RECORD: 16 GB of the archive
    carries no manifest at all, so removing those bytes would destroy the only account of what was in them. The
    inventory is the futureproofing step, and it is deliberately a LISTING - path, size, mtime, and which
    registers name it - because that is the most a directory can prove. It does not hash: a listing establishes
    what existed and how big it was, and claiming more than that from a walk would be a claim exceeding its
    instrument (D-3273).

    Only SOLE_COPY and CITED entries are inventoried. A regenerable cache needs no record and a git-duplex
    pre-image already has one, in the object store.
    """
    rows = [r for r in res["rows"] if r["route"] in (ROUTE_OWNER, CITED)]
    out = []
    for r in rows:
        path = ROOT / r["home"] / r["name"]
        files: list[dict] = []
        if path.is_dir():
            for f in sorted(path.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    try:
                        files.append(
                            {
                                "rel": str(f.relative_to(path)),
                                "bytes": f.stat().st_size,
                                "mtime": datetime.fromtimestamp(f.stat().st_mtime).strftime(
                                    "%Y-%m-%d"
                                ),
                            }
                        )
                    except OSError:
                        continue
        out.append(
            {
                **r,
                "path": f"{r['home']}/{r['name']}",
                "n_files": len(files) if files else 1,
                "files": files or None,
            }
        )
    return {
        "schema_version": "1",
        "authority": "D-3407",
        "measured": date.today().isoformat(),
        "note": "A listing proves existence and size, never content identity: no hash is taken.",
        "entries": out,
    }


def summarise(rows: list[dict]) -> dict[str, dict[str, int]]:
    """Bytes and counts per route, then per class inside each route - the two axes a decision needs."""
    out: dict[str, dict[str, int]] = {}
    for r in rows:
        bucket = out.setdefault(r["route"], {"bytes": 0, "n": 0})
        bucket["bytes"] += r["bytes"]
        bucket["n"] += 1
        key = f"class:{r['class']}"
        bucket[key] = bucket.get(key, 0) + 1
    return out


#: The LAST timestamp a pre-image name carries, as a sortable string. Declared here rather than inline so the
#: control can name the exact shape it claims.
STATE_STAMP_RE = re.compile(r"(?<!\d)(\d{8})(?:T|_)(\d{6})(?!\d)")


def _state_stamp(name: str) -> str:
    r"""The state a pre-image name pins, as `YYYYMMDDHHMMSS` - or "" when the name carries no timestamp.

    THE BOUNDARIES ARE LOAD-BEARING: a first draft used `(\d{8})[T_]?(\d{6})`, which matched the FIRST eight
    digits of `20260101_20260101T000000Z` against the following six (`202601`), so the last match was a fragment
    and the order it produced was arbitrary - the same class of bug as sorting on the label, one layer down. The
    lookahead/lookbehind force a whole 14-digit state with a real separator.

    A name may carry SEVERAL timestamps (an act's own stamp and the sitting's); the LAST one is the moment the
    bytes were taken, which is what "newest" means. A name with none sorts BELOW every stamped name, so an
    unparseable pre-image is never mistaken for the newest state.
    """
    found = STATE_STAMP_RE.findall(name or "")
    return "".join(found[-1]) if found else ""


def rotation_targets(rows: list[dict], keep: dict) -> list[dict]:
    """The git-duplex entries the declared keep-rule leaves surplus - the ONE home of that computation.

    WHY IT IS A FUNCTION AND NOT A SENTENCE (BUG-1402). The rule is "keep the newest N per subject", and it was
    computed inline inside `proposal()` - i.e. inside the RECOMMENDER. The act that would honour it lives in
    another file (`scripts/apply_reclaim.py`), so its first draft would have re-implemented the grouping, and two
    implementations of a keep-rule disagree on the first name that does not split cleanly. The audit's whole
    discipline is that a rule has one home (D-2646); a keep-rule an executor restates is a keep-rule that will
    drift from the sentence the owner read.

    The grouping key is the SUBJECT (the name before `.PRE_`), because "newest per name" is about the file the
    pre-images are pre-images OF, never about the pre-image's own timestamped name.

    ORDERED BY THE STATE, NOT BY THE LABEL (D-3445, MEASURED 2026-11-11). The first version sorted on the WHOLE
    name, and a pre-image name is `<subject>.PRE_<label>_<timestamp>`: the LABEL sorts BEFORE the timestamp, so
    `decisions.PRE_a_20260101` outranks `decisions.PRE_z_20251231` and "the newest two" were chosen by the label's
    spelling. Measured on the 541 rows the first live rotation removed: **16 of 18 subjects kept a state OLDER
    than one they rotated** - no bytes were lost (every row was git-reachable), but the in-place rollback set was
    weaker than the policy promised. The key is now the LAST timestamp in the name, with the name as the
    tie-break, so two states of the same second keep a total order.
    """
    rot = [r for r in rows if r["route"] == ROUTE_ROTATE]
    keep_n = int((keep.get(ROUTE_ROTATE) or {}).get("keep_newest_per_name", 0))
    if keep_n < 1:
        #: A ZERO HERE DELETES THE NEWEST STATE OF EVERY SUBJECT, and `_load_cfg` only proves the KEY `keep`
        #: exists - so a one-line config edit could turn this into "rotate everything" with no fault anywhere.
        raise SystemExit(
            f"FATAL: keep.git_duplex.keep_newest_per_name is {keep_n!r} - a keep-rule of zero makes EVERY "
            "pre-image surplus, including the newest state of every subject. Refusing to compute a surplus "
            "against a rule that keeps nothing (D-3445)"
        )
    groups: dict[str, list[dict]] = {}
    for r in rot:
        groups.setdefault(r["name"].split(".PRE_")[0], []).append(r)
    return [
        r
        for g in groups.values()
        if len(g) > keep_n
        for r in sorted(g, key=lambda x: (_state_stamp(x["name"]), x["name"]), reverse=True)[keep_n:]
    ]


def proposal(rows: list[dict], keep: dict) -> list[str]:
    """The sentence the owner needs, per route. Rotation targets honour `keep_newest_per_name`; nothing else does."""
    lines: list[str] = []
    rot = [r for r in rows if r["route"] == ROUTE_ROTATE]
    keep_n = int((keep.get(ROUTE_ROTATE) or {}).get("keep_newest_per_name", 0))
    if rot:
        surplus = rotation_targets(rows, keep)
        freed = sum(r["bytes"] for r in surplus)
        lines.append(
            f"ROTATE (no owner word needed: git holds THESE BYTES, measured): {len(surplus)} of {len(rot)} "
            f"git-duplex pre-image(s), {freed / 2**30:.2f} GiB, keeping the newest {keep_n} per name"
        )
    dels = [r for r in rows if r["route"] == ROUTE_DELETE]
    if dels:
        lines.append(
            f"DELETE (declared regenerable): {len(dels)} entr(ies), "
            f"{sum(r['bytes'] for r in dels) / 2**20:.0f} MiB"
        )
    own = [r for r in rows if r["route"] == ROUTE_OWNER]
    if own:
        lines.append(
            f"OWNER WORD REQUIRED (sole copy): {len(own)} entr(ies), "
            f"{sum(r['bytes'] for r in own) / 2**30:.2f} GiB - this is the only class that is a decision"
        )
    cit = [r for r in rows if r["route"] == CITED]
    if cit:
        lines.append(
            f"CITED (never automatic): {len(cit)} entr(ies), {sum(r['bytes'] for r in cit) / 2**30:.2f} GiB"
        )
    return lines


def selftest() -> int:
    """Twenty-one known answers over synthetic entries: no filesystem, no git, no model call."""
    tracked = {"decisions.yaml", "buglog.md"}
    blob = "\n".join(
        [
            "see maxwell.db.bak_origin_20261021_192156 for the byte proof",
            "anchor_adjudication_workbook_20260924.csv is the owner's raw sheet",
        ]
    )
    ctblob = "the pre-image decisions.PRE_20260101T000000.yaml was kept by the writer"
    cases: list[tuple[str, str, str, str, str]] = [
        (
            "a cited pre-image is CITED even though git could rotate it",
            "decisions.PRE_20260101T000000.yaml",
            ROUTE_ROTATE,
            ctblob,
            CITED,
        ),
        (
            "a pre-image of a TRACKED subject may rotate",
            "decisions.PRE_20260101T000000.yaml",
            ROUTE_ROTATE,
            "no hits",
            ROUTE_ROTATE,
        ),
        (
            "a pre-image of a TRACKED subject whose BYTES git does not hold is OWNER WORD - a dirty pre-image is "
            "the only copy of those bytes, and the name test alone called it rotatable (D-3444)",
            "decisions.PRE_20260101T000000.yaml",
            ROUTE_ROTATE,
            "no hits",
            False,
            ROUTE_OWNER,
        ),
        (
            "a pre-image of an UNTRACKED subject DOWNGRADES to owner word (fail-safe)",
            "mystery.PRE_20260101T000000.yaml",
            ROUTE_ROTATE,
            "no hits",
            ROUTE_OWNER,
        ),
        (
            "a name with no PRE_ marker encodes no subject, so it cannot claim git duplex",
            "mystery_20260101.yaml",
            ROUTE_ROTATE,
            "no hits",
            ROUTE_OWNER,
        ),
        (
            "a db snapshot stays owner-word even when a tracked file shares its stem",
            "maxwell.db.bak_20260101",
            ROUTE_OWNER,
            "no hits",
            ROUTE_OWNER,
        ),
        (
            "a db snapshot named in a register is CITED",
            "maxwell.db.bak_origin_20261021_192156",
            ROUTE_OWNER,
            blob,
            CITED,
        ),
        (
            "an owner workbook named in a register is CITED",
            "anchor_adjudication_workbook_20260924.csv",
            ROUTE_OWNER,
            blob,
            CITED,
        ),
        (
            "bytecode is deletable and cites nothing",
            "__pycache__",
            ROUTE_DELETE,
            "no hits",
            ROUTE_DELETE,
        ),
        ("scratch is deletable", "fanout_20261015i", ROUTE_DELETE, "no hits", ROUTE_DELETE),
        (
            "a short name is NOT searched - no accidental citation",
            "a.py",
            ROUTE_OWNER,
            "see a.py for the thing",
            ROUTE_OWNER,
        ),
        ("a tombstone is owner-word", "bloat_20260929", ROUTE_OWNER, "no hits", ROUTE_OWNER),
    ]
    fails = 0
    for label, name, route, b, *rest in cases:
        #: A case is (label, name, route, cited-blob, expect) - the byte fact defaults to TRUE so every control
        #: written before D-3444 keeps its meaning - or (..., in_git, expect) when the control is ABOUT that fact.
        expect = rest[-1]
        in_git = rest[0] if len(rest) > 1 else True
        got = classify(name, route, b, tracked, in_git)
        if got != expect:
            fails += 1
            print(f"  !! FAIL {label}: classify -> {got}, expected {expect}")
    # a keep-rule control: rotation must leave the newest N standing
    rows = [
        {
            "name": f"decisions.PRE_{i:04d}.yaml",
            "route": ROUTE_ROTATE,
            "bytes": 10,
            "class": "pre_image",
            "home": "backups",
            "mtime": "2026-01-01",
        }
        for i in range(5)
    ]
    #: THE KEEP ORDER IS BY STATE, NOT BY LABEL (D-3445). Two pre-images of ONE subject whose LABELS sort the
    #: other way round: the newest two must survive, and a control that merely counted would pass on the bug.
    mixed = [
        {"home": "backups", "name": "x.PRE_a_20260101_20260101T000000Z.yaml", "route": ROUTE_ROTATE,
         "bytes": 1, "class": "pre_image", "mtime": "2026-01-01"},
        {"home": "backups", "name": "x.PRE_z_20251231_20251231T000000Z.yaml", "route": ROUTE_ROTATE,
         "bytes": 1, "class": "pre_image", "mtime": "2025-12-31"},
        {"home": "backups", "name": "x.PRE_b_20251201_20251201T000000Z.yaml", "route": ROUTE_ROTATE,
         "bytes": 1, "class": "pre_image", "mtime": "2025-12-01"},
    ]
    kept_labels = {r["name"].split("_")[1] for r in mixed} - {
        r["name"].split("_")[1] for r in rotation_targets(mixed, {ROUTE_ROTATE: {"keep_newest_per_name": 2}})}
    if kept_labels != {"a", "z"}:
        fails += 1
        print(f"  !! FAIL the newest two states must survive whatever their labels sort like, kept={kept_labels}")
    if _state_stamp("s.PRE_x_20260101_20260101T000000Z.yaml") != "20260101000000":
        fails += 1
        print("  !! FAIL _state_stamp must read the LAST timestamp in the name")
    #: A KEEP-RULE OF ZERO MUST REFUSE, not compute "everything is surplus".
    try:
        rotation_targets(mixed, {ROUTE_ROTATE: {"keep_newest_per_name": 0}})
    except SystemExit as exc:
        if "keeps nothing" not in str(exc):
            fails += 1
            print(f"  !! FAIL the zero-keep refusal must say why, got: {exc}")
    else:
        fails += 1
        print("  !! FAIL a keep-rule of 0 was accepted - every newest state would become surplus")
    #: A DECLARED CITATION SURFACE THAT IS ABSENT MUST FAULT (both directions: a present one must not).
    _, absent_faults = _cited_names({"citation_surfaces": ["governance/__not_a_file__.md"]})
    _, present_faults = _cited_names({"citation_surfaces": ["config/retention.yaml"]})
    if not absent_faults or present_faults:
        fails += 1
        print(f"  !! FAIL an ABSENT citation surface must fault and a present one must not: "
              f"absent={absent_faults} present={present_faults}")
    line = proposal(rows, {ROUTE_ROTATE: {"keep_newest_per_name": 2}})[0]
    if "3 of 5" not in line:
        fails += 1
        print(f"  !! FAIL rotation must leave 2 of 5 standing, got: {line}")
    # a READ control (D-2642, paid in code 2026-11-10): a citation surface whose bytes are not UTF-8 must be REFUSED
    # BY NAME, never repaired - a repaired byte can move a name in or out of the CITED test that decides a deletion
    # route (BUG-511). BOTH directions: a refusal alone would also pass if the reader refused EVERYTHING.
    try:
        _decode_surface("governance/x.md", b"see \xff the thing")
    except SystemExit as exc:
        if "governance/x.md" not in str(exc):
            fails += 1
            print(f"  !! FAIL the UTF-8 refusal must NAME the surface, got: {exc}")
    else:
        fails += 1
        print("  !! FAIL a non-UTF-8 citation surface was REPAIRED instead of refused (C16/BUG-511)")
    if _decode_surface("governance/x.md", "em dash \u2014 here".encode()) != "em dash \u2014 here":
        fails += 1
        print("  !! FAIL a valid UTF-8 surface did not decode unchanged (strict is not ASCII)")
    #: BOTH DIRECTIONS on the refused-ledger fault (D-3444): a path that is REFUSED and also DECLARED must fire, and
    #: a refusal naming an undeclared path must stay quiet - a fault that fires on everything proves nothing.
    contradiction = audit(
        {"homes": [], "citation_surfaces": ["a.md"], "citation_surfaces_refused": [{"path": "a.md"}]}, "", set()
    )["faults"]
    clean = audit(
        {"homes": [], "citation_surfaces": ["a.md"], "citation_surfaces_refused": [{"path": "b.jsonl"}]}, "", set()
    )["faults"]
    #: PRESENCE IS NOT REACHABILITY (BUG-1402): a blob that is in the store but reachable from no ref can be removed
    #: by `git gc --prune`, so a licence granted on it can lose bytes silently. BOTH DIRECTIONS: an unreachable blob
    #: must NOT be held, and a reachable one must be - a control that only forbids would also pass if nothing were
    #: ever held.
    held_reachable = _held_from({"a.PRE_x.yaml": "sha_a"}, {"sha_a"})
    held_unreachable = _held_from({"a.PRE_x.yaml": "sha_b"}, {"sha_a"})
    if held_reachable != {"a.PRE_x.yaml"} or held_unreachable:
        fails += 1
        print(
            "  !! FAIL a reachable blob must be held and a PRESENT-BUT-UNREACHABLE one must NOT (git gc can prune "
            f"it): reachable={held_reachable} unreachable={held_unreachable}"
        )
    if not contradiction or clean:
        fails += 1
        print(
            "  !! FAIL the refused-ledger fault must fire on a contradiction and stay quiet on a clean config: "
            f"fired={contradiction} clean={clean}"
        )
    print(f"reclaim-audit --selftest: {len(cases) + 9 - fails}/{len(cases) + 9} known answers")
    return 0 if fails == 0 else 1


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description="What may leave the disk, and on whose word (read-only)."
    )
    ap.add_argument(
        "--receipt", action="store_true", help="write governance/evidence/reclaim_audit_<date>.json"
    )
    ap.add_argument(
        "--inventory",
        action="store_true",
        help="also write governance/evidence/reclaim_inventory_<date>.json (what is there, before it goes)",
    )
    ap.add_argument("--selftest", action="store_true", help="known answers over synthetic entries")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()

    cfg = _load_cfg()
    cited_blob, cited_faults = _cited_names(cfg)
    res = audit(cfg, cited_blob, _tracked_basenames())
    res["faults"] = cited_faults + res["faults"]
    summ = summarise(res["rows"])
    free_gib = shutil.disk_usage(ROOT).free / 2**30
    floor, floor_note = declared_floor(cfg)

    print(
        f"reclaim audit: {res['homes']} declared home(s), {len(res['rows'])} entr(ies), "
        f"{free_gib:.1f} GiB free" + (f" (floor {floor:g})" if floor else f" ({floor_note})")
    )
    for route in (ROUTE_DELETE, ROUTE_ROTATE, ROUTE_OWNER, CITED):
        if route in summ:
            s = summ[route]
            print(f"  {route:<12} {s['n']:>4} entr(ies)  {s['bytes'] / 2**30:>7.2f} GiB")
    for line in proposal(res["rows"], cfg["keep"]):
        print("  -> " + line)
    for f in res["faults"]:
        print("  !! " + f)
    if args.receipt:
        RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
        out = RECEIPT_DIR / f"reclaim_audit_{date.today():%Y%m%d}.json"
        payload = {
            "schema_version": "1",
            "authority": "D-3406",
            "measured": date.today().isoformat(),
            "free_gib": round(free_gib, 1),
            "summary": summ,
            "faults": res["faults"],
            "rows": [{**r, "bytes": r["bytes"]} for r in res["rows"]],
        }
        # THE RECEIPT GOES THROUGH THE GOVERNED WRITER, not out.write_text: the R5 reviewer refused the first
        # draft of this file for exactly that (2026-11-09), and it was right - an artifact written outside
        # write_guard leaves no mutation-journal receipt, so a later reader cannot attribute the bytes.
        from lib.write_guard import OWNED_ANY, write_document  # noqa: E402,I001 - scripts/ is sys.path[0]

        rep = write_document(
            out,
            json.dumps(payload, indent=1) + "\n",
            writer="scripts/reclaim_audit.py",
            owned_keys={OWNED_ANY},
        )
        print(f"  receipt: {out.relative_to(ROOT)} ({rep.mode})")
    if args.inventory:
        from lib.write_guard import OWNED_ANY, write_document  # noqa: E402,I001 - scripts/ is sys.path[0]

        inv = inventory(res)
        inv_path = RECEIPT_DIR / f"reclaim_inventory_{date.today():%Y%m%d}.json"
        rep = write_document(
            inv_path,
            json.dumps(inv, indent=1) + "\n",
            writer="scripts/reclaim_audit.py",
            owned_keys={OWNED_ANY},
        )
        total = sum(e["bytes"] for e in inv["entries"])
        print(
            f"  inventory: {inv_path.relative_to(ROOT)} - {len(inv['entries'])} entr(ies), "
            f"{sum(e['n_files'] for e in inv['entries'])} file(s), {total / 2**30:.2f} GiB recorded ({rep.mode})"
        )
    return 1 if res["faults"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
