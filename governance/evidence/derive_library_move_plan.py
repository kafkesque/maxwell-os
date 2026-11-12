#!/usr/bin/env python3
"""derive_library_move_plan.py — READ-ONLY: derive a library-move plan from the DECLARED arrangement (D-3450).

WHAT IT DOES. Reads `config/ingest_identity_gate.yaml#source_library.roots` and `#placement.homes`, takes one
(from_root, kind, to_root) triple, and writes a plan of rows {source, target, bytes, sha256, why}. The target of a
row is the DESTINATION root's own axis folder followed by the file's OWN path below its present kind folder - so
the topic is INHERITED from the file's arrangement and is never decided here (`admission.target_rule`: "a topic is
never decided by an engine").

WHAT YOU DO NOT GET. No name is derived, changed or sanitised (that is `plan_source_rename.py`, and a row whose
basename would change is refused by the act). No file is touched: this reader WRITES ONE PLAN and nothing else.

WHY A PLAN FILE AT ALL. Because the act that spends it must be able to prove each row against the disk, and a
row that exists only as a shell loop cannot be proved, diffed, cited or reversed (BUG-1408's finding: a lane with
a plan and no act; the mirror image here would be an act with no readable plan).

CLI
  python3 governance/evidence/derive_library_move_plan.py --from-root books --kind md --to-root journals_notes \\
      --owner-word '2026-11-12 (verbatim): "..."' --why 'a .md in the notes home is a reading note, not a work'
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
#: this reader lives under governance/evidence/, so the tree's own modules (`pipeline.io_guard`) are not on the
#: path by default: the bootstrap is here rather than in the writer, so the ATOMIC WRITE is the same one every
#: other plan in this tree uses (plan_source_rename.py's `safe_write` finding, BUG-1411's sibling).
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
_POLICY = _PROJECT_ROOT / "config" / "ingest_identity_gate.yaml"
PLAN_PREFIX = "governance/LIBRARY_MOVE_PLAN_"
CHUNK = 1 << 20


class DeriveError(SystemExit):
    """Fail-closed: an undeclared root, axis or home is a fault, never an empty plan (C16/D-795)."""


def _config() -> dict[str, Any]:
    doc = yaml.safe_load(_POLICY.read_text(encoding="utf-8"))
    if not isinstance(doc, dict):
        raise DeriveError(f"FATAL: {_POLICY.name} does not parse as a document")
    return doc


def _roots(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The declared roots by id, expanded; an absent root is fatal (an absent root is never a count of zero)."""
    out: dict[str, dict[str, Any]] = {}
    for entry in (doc.get("source_library") or {}).get("roots") or []:
        path = Path(str(entry.get("path") or "")).expanduser()
        if not path.is_dir():
            raise DeriveError(f"FATAL: the declared root {entry.get('id')!r} does not resolve ({path})")
        out[str(entry.get("id"))] = {"path": path.resolve(), "kinds": [str(k).lower().lstrip(".")
                                                                      for k in entry.get("kinds") or []],
                                     "admits_to": entry.get("admits_to")}
    if not out:
        raise DeriveError(f"FATAL: {_POLICY.name}#source_library.roots is empty")
    return out


def _axis(doc: dict[str, Any], root_id: str) -> dict[str, Any]:
    """A root's declared placement axis; a root with none cannot be asked where a file belongs (D-3038)."""
    homes = ((doc.get("source_library") or {}).get("placement") or {}).get("homes") or {}
    home = homes.get(root_id)
    if not isinstance(home, dict) or not home.get("axis"):
        raise DeriveError(f"FATAL: placement.homes declares no axis for the root {root_id!r} - this reader will "
                          f"not guess where a file belongs (D-3038)")
    return home


def _corpus_domains(doc: dict[str, Any]) -> set[str]:
    """The DOMAIN names the corpus MATERIALISES - read from its own immediate subdirectories, never restated."""
    home = ((doc.get("source_library") or {}).get("arrangement") or {}).get("corpus_home")
    if not home:
        raise DeriveError("FATAL: arrangement.corpus_home is not declared")
    corpus = (_PROJECT_ROOT / str(home)).resolve()
    if not corpus.is_dir():
        raise DeriveError(f"FATAL: the corpus home does not resolve ({corpus})")
    return {path.name for path in corpus.iterdir() if path.is_dir()}


def _corpus_subtopics(doc: dict[str, Any], domain: str) -> set[str]:
    """The subtopics a DOMAIN materialises - read from its own subdirectories, never restated (D-3062).

    A placement may pick a subtopic the owner's tree already carries. It may never INVENT one: the vocabulary
    below the axis is the owner's arrangement, and a reader that spells a new one has widened the ontology by
    the act of placing a file (D-3062/D-3453).
    """
    home = ((doc.get("source_library") or {}).get("arrangement") or {}).get("corpus_home")
    if not home:
        raise DeriveError("FATAL: arrangement.corpus_home is not declared")
    axis = (_PROJECT_ROOT / str(home)).resolve() / domain
    if not axis.is_dir():
        raise DeriveError(f"FATAL: the DOMAIN {domain!r} does not resolve under the corpus home ({axis})")
    return {path.name for path in axis.iterdir() if path.is_dir()}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def derive(doc: dict[str, Any], from_root: str, kind: str, to_root: str) -> list[dict[str, Any]]:
    """PURE over the arguments: every OUT-OF-FOLDER file of `kind` under `from_root`, mapped into `to_root`.

    RETURNS (rows, settled): `rows` are the moves; `settled` are the derived files whose destination the disk
    already occupies, classified by BYTES (identical = a duplex, different = an owner word). Neither list touches
    a file.

    THE RULE, AND WHY IT IS THIS ONE. The class being corrected is `refused_not_in_its_kind_folder` - the files
    whose KIND is not the folder they sit in. So the population is NOT "every .md under books/md" (that folder is
    where they BELONG; MEASURED 2026-11-12: 852 `.md` there, every one a work the corpus already holds) but "every
    .md under the books root that is NOT under books/md". MEASURED the same hour, that is exactly 24 - the owner's
    reading notes, mis-filed under `pdf/DOMAIN 2 Design/communication+design/`. A derivation that mapped the whole
    kind folder would have moved 852 WORKS into the notes home; this reader was written wrong once in exactly that
    way and the first `--dry-run` said so (852 row(s) derived), which is why a plan is printed before it is spent.

    The target is the DESTINATION's own axis folder plus the file's path with its WRONG kind-folder segment dropped,
    so the topic is INHERITED from the owner's arrangement and never decided here:
      books/pdf/DOMAIN 2 Design/communication+design/X.md -> journals:notes/DOMAIN 2 Design/communication+design/X.md
      books/pdf/DOMAIN 2 Design/X.epub                    -> books/epub/DOMAIN 2 Design/X.epub   (the 29, same rule)
    """
    roots = _roots(doc)
    if from_root not in roots or to_root not in roots:
        raise DeriveError(f"FATAL: {from_root!r} or {to_root!r} is not a declared root ({sorted(roots)})")
    axis = _axis(doc, to_root)
    kind = kind.lower().lstrip(".")
    if kind not in roots[from_root]["kinds"]:
        raise DeriveError(f"FATAL: the root {from_root!r} does not declare the kind {kind!r}")
    declared_kinds = set(roots[from_root]["kinds"])
    domains = _corpus_domains(doc) if axis["axis"] == "domain" else set()
    if axis["axis"] not in ("domain", "kind"):
        raise DeriveError(f"FATAL: the destination root {to_root!r} declares an axis this reader was never taught "
                          f"({axis['axis']!r}) - a folder nobody declared is how a class gets invented (BUG-973)")
    in_place = roots[from_root]["path"] / kind
    rows: list[dict[str, Any]] = []
    #: rows that are DERIVED but NOT MOVES: a target the disk already occupies (see the branch below)
    settled: list[dict[str, Any]] = []
    for path in sorted(roots[from_root]["path"].rglob(f"*.{kind}")):
        if not path.is_file() or path.name.startswith("."):
            continue
        if in_place.is_dir() and path.is_relative_to(in_place):
            continue  #: already in its OWN kind folder: it is not out of place and this rule is not about it
        rel = path.relative_to(roots[from_root]["path"])
        tail = rel.parts[1:] if (rel.parts and rel.parts[0] in declared_kinds) else rel.parts
        tail_path = Path(*tail) if tail else Path(path.name)
        if axis["axis"] == "domain":
            domain = tail_path.parts[0] if len(tail_path.parts) > 1 else ""
            if domain not in domains:
                raise DeriveError(f"FATAL: {path} would land under {domain!r}, which the corpus does NOT "
                                  f"materialise as a DOMAIN - it would reach the corpus TOP LEVEL and silently WIDEN "
                                  f"the domain vocabulary (D-3062).")
            target = roots[to_root]["path"] / tail_path
        else:
            target = roots[to_root]["path"] / kind / tail_path
        size = path.stat().st_size
        digest = _sha256(path)
        #: A TARGET THE DISK ALREADY OCCUPIES IS NOT A MISPLACEMENT THIS ACT MAY CORRECT (measured 2026-11-12: 1 of
        #: 55 rows). Identical bytes mean the file IS the work the target already holds - a DUPLEX - and placing it
        #: would require an overwrite, which no act in this tree performs (R-D410: nothing is deleted). Different
        #: bytes mean two works claim one path, which is an OWNER word. Both are REPORTED and neither becomes a row,
        #: so a plan can never carry a row the act would have to refuse (the act still refuses, independently).
        if target.exists():
            same = target.is_file() and target.stat().st_size == size and _sha256(target) == digest
            settled.append({
                "source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                "class": "duplex_identical_bytes" if same else "target_occupied_by_different_bytes",
                "why": ("the destination already holds a BYTE-IDENTICAL copy: one work under two paths, so there is "
                        "nothing to place and nothing an arrangement act may overwrite (BUG-1403's class - only "
                        "CONTENT dedup sees it; the retention duplex reading is its route, not this one)"
                        if same else
                        "the destination holds DIFFERENT bytes under this name: two works claim one path, which is an "
                        "OWNER word (which copy is the work) and never an arrangement decision"),
            })
            continue
        rows.append({"source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                     "why": f".{kind} OUT of its kind folder -> {to_root} on its {axis['axis']} axis; "
                            f"the topic is INHERITED from the owner's own arrangement, never decided here"})
    return rows, settled


def derive_pen(doc: dict[str, Any], pen_id: str, domain: str, subtopic: str) -> tuple[
        list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    """THE PEN LANE (D-3453): every file in a declared pen whose BYTES its own declared probe proves.

    WHAT IS DIFFERENT FROM `derive` AND WHY IT IS A DIFFERENT POPULATION. `derive` corrects an arrangement defect:
    the file is in the wrong folder of a tree that DOES arrange, so the topic is INHERITED and never decided here.
    A pen has no arrangement to inherit from - it is a queue of arrivals - so this reader must ASK the owner for the
    topic (--domain, --subtopic) and must ASK THE BYTES for the kind. Both questions are answered ONCE PER BATCH,
    which is the honest shape: the subtopic below the axis is the owner's arrangement and is never enumerated here.

    THE RULE, in the owner's words (2026-11-12): "in a declared pen, a file's extension - ONCE THE CONTAINER PROBE
    PROVES THE BYTES MATCH IT - decides its kind folder; I choose the topic." Hence the four lists this returns:
      rows    - placeable: `admit_to/<kind>/<domain>/<subtopic>/<name>`, carrying the `topic` the act re-checks
      settled - the destination the disk already occupies, classified BY BYTES (the `derive` rule, unchanged)
      refused - the file's suffix proves nothing (the probe did not open it): NAMED, never moved on its name
      outside - the suffix is not a kind the destination DECLARES (a .jpg, a .txt): counted, never a row and never
                a refusal, because the declaration does not cover it and this reading will not call it wrong
    NOTHING IS MOVED OR CREATED HERE. The plan is the intent; the act is the proof (both re-probe the file).
    """
    roots = _roots(doc)
    pens = (((doc.get("source_library") or {}).get("placement") or {}).get("pens")) or {}
    pen = pens.get(pen_id)
    if not isinstance(pen, dict) or not pen.get("path"):
        raise DeriveError(f"FATAL: {pen_id!r} is not a declared pen ({sorted(pens)})")
    admit_to = str(pen.get("admit_to") or "")
    if admit_to not in roots:
        raise DeriveError(f"FATAL: the pen {pen_id!r} admits to {admit_to!r}, which is not a declared root "
                          f"({sorted(roots)}) - a pen whose destination is unnamed is a queue with no drain")
    domains = _corpus_domains(doc)
    folder_topics = pen.get("folder_topics") or {}
    if folder_topics:
        #: OWNER WORD 2026-11-12 (decision to be minted): a pen may declare its topic PER FOLDER, once, in config - the owner's own arrangement, mapped
        #: onto the declared vocabulary. Measured 2026-11-12: the unsorted pen carries 14 topical folders whose
        #: names are the owner's, NOT the corpus's 54 subtopics, while contENT classification is not good enough
        #: to place them (bge-m3 nearest-centroid: 72.1% domain / 62.2% subtopic top-1 over 1,493 labelled works).
        #: Mapping 14 names ONCE is the smallest human input that is still the OWNER'S ontology, and every later
        #: batch is then deterministic - no classifier, no guess, no per-batch word.
        if not isinstance(folder_topics, dict):
            raise DeriveError(f"FATAL: pens.{pen_id}.folder_topics must be a mapping of folder -> [domain, subtopic]")
        for folder, pair in folder_topics.items():
            if not (isinstance(pair, (list, tuple)) and len(pair) == 2 and all(str(x).strip() for x in pair)):
                raise DeriveError(f"FATAL: pens.{pen_id}.folder_topics.{folder} must be [domain, subtopic], got "
                                  f"{pair!r} - an unmapped cell would compose a topic nobody declared")
            declared_domain, declared_subtopic = str(pair[0]), str(pair[1])
            if declared_domain not in domains:
                raise DeriveError(f"FATAL: pens.{pen_id}.folder_topics.{folder} names the DOMAIN "
                                  f"{declared_domain!r}, which the corpus does not materialise ({sorted(domains)})")
            if declared_subtopic not in _corpus_subtopics(doc, declared_domain):
                raise DeriveError(f"FATAL: pens.{pen_id}.folder_topics.{folder} names the subtopic "
                                  f"{declared_subtopic!r}, which {declared_domain!r} does not carry - the owner may "
                                  f"place a file INTO a declared subtopic and may never invent one (D-3062)")
    if (not domain or not subtopic) and not folder_topics:
        raise DeriveError("FATAL: a pen plan must NAME the topic - either --domain and --subtopic for the whole "
                          "batch, or a `folder_topics` declaration on the pen in config. A pen file has no "
                          "arrangement to inherit one from, and an unnamed topic would compose `corpus/<name>.md` "
                          "- the corpus TOP LEVEL - silently widening the domain vocabulary (D-3062/D-3453)")
    if domain and domain not in domains:
        raise DeriveError(f"FATAL: {domain!r} is not a DOMAIN the corpus materialises ({sorted(domains)}). The "
                          f"owner may place a file INTO a declared domain and may never invent one by placing a "
                          f"file (D-3062)")
    if domain and not subtopic:
        raise DeriveError(f"FATAL: the DOMAIN {domain!r} was named without a subtopic - a batch topic is a PAIR")
    kinds = set(roots[admit_to]["kinds"])
    destination = roots[admit_to]["path"]
    pen_root = Path(str(pen["path"])).expanduser()
    if not pen_root.is_dir():
        raise DeriveError(f"FATAL: the declared pen {pen_id!r} does not resolve ({pen_root})")
    from pipeline.container_integrity import is_readable, probes_from

    #: THE DOOR'S OWN KEY AND INDEX, imported and never re-spelled (C12/D-3045): the question "does the corpus already
    #: hold this WORK" has exactly one answer in this repository and it is `scripts/plan_admission.key_of`.
    from scripts.plan_admission import corpus_index, key_of
    corpus_home = str(((doc.get("source_library") or {}).get("arrangement") or {}).get("corpus_home") or "")
    if not corpus_home:
        raise DeriveError("FATAL: source_library.arrangement.corpus_home is not declared - the pen lane cannot ask "
                          "whether an arrival is already held without naming the tree that would hold it")
    held_index = corpus_index(_PROJECT_ROOT / corpus_home)
    block = ((doc.get("source_library") or {}).get("admission") or {}).get("container_integrity") or {}
    probes = {k.lower().lstrip("."): v for k, v in probes_from({"container_integrity": block}, DeriveError).items()}
    rows: list[dict[str, Any]] = []
    settled: list[dict[str, Any]] = []
    seen_targets: dict[Path, Path] = {}
    refused: list[dict[str, Any]] = []
    outside: list[dict[str, str]] = []
    for path in sorted(pen_root.rglob("*")):
        if not path.is_file() or path.name.startswith("."):
            continue
        kind = path.suffix.lower().lstrip(".")
        if kind not in kinds:
            outside.append({"source": str(path), "suffix": kind,
                            "why": f".{kind} is not a kind {admit_to!r} declares ({sorted(kinds)})"})
            continue
        if not is_readable(path, probes[kind]):
            refused.append({"source": str(path), "class": "probe_disagrees_with_extension",
                            "why": f"the declared probe for .{kind} does not open these bytes - the suffix is not "
                                   f"corroborated, so this file is NOT placed on its name (D-3045/D-3453)"})
            continue
        #: AN ARRIVAL THE CORPUS ALREADY HOLDS IS NEVER A PLACEMENT (owner word 2026-11-12: "would it not be more
        #: logically straightforward to prevent conversion for books that are already converted"). A pen is a queue
        #: of ARRIVALS, and an arrival is often a SECOND COPY of a work the pipeline already read. MEASURED
        #: 2026-11-12 on education/inbox: 5 of its 17 files are already held - 2 byte-identical (the byte index
        #: sees those) and 3 RE-DOWNLOADED with different bytes, which no byte index can ever see and which would
        #: otherwise be converted a second time into a twin (BUG-780) with its own chunk set. The question is the
        #: DOOR's, asked with the door's own key, and the answer is REPORTED as a settled row: this lane keeps no
        #: identity of its own and decides no name (D-3045).
        held_key = key_of(path.stem)
        if held_key in held_index:
            settled.append({"source": str(path), "target": held_index[held_key][0],
                            "bytes": path.stat().st_size, "sha256": _sha256(path),
                            "class": "the_work_is_already_held_by_the_corpus",
                            "why": "the door's own comparison key already resolves in the corpus home, so this "
                                   "arrival is a second copy of a work the pipeline HAS - placing it would put "
                                   "one work under two paths and converting it would mint a twin; the "
                                   "duplication reading is its route, not this lane"})
            continue
        #: The topic is the pen FOLDER's declaration when the pen declares one, and the batch topic
        #: otherwise. An unmapped folder with no batch topic is NAMED, never guessed: a guess here would place a
        #: work in a domain nobody chose (D-3062), which is the one mistake a placement may not make.
        row_domain, row_subtopic = domain, subtopic
        why_topic = "the topic the owner named for this batch"
        if folder_topics:
            #: The key is the first path component inside the pen, or - for a file sitting AT the pen root, which a
            #: queue like `education/inbox` is made of - the file's OWN NAME. One mechanism, two spellings of
            #: "where the owner already said what this is": a folder he arranged, or a file he named.
            rel = path.relative_to(pen_root).parts
            folder = rel[0] if len(rel) > 1 else path.name
            if folder in folder_topics:
                row_domain, row_subtopic = str(folder_topics[folder][0]), str(folder_topics[folder][1])
                why_topic = (f"the pen folder {folder!r} declares this topic "
                             f"(config#source_library.placement.pens.{pen_id}.folder_topics)")
            elif not (domain and subtopic):
                refused.append({"source": str(path), "class": "pen_folder_names_no_topic",
                                "why": f"{folder!r} sits in the pen and "
                                       f"{pen_id}.folder_topics does not map, and no batch topic was named - an "
                                       f"unmapped folder is NAMED here, never guessed (D-3062)"})
                continue
        target = destination / kind / row_domain / row_subtopic / path.name
        size = path.stat().st_size
        digest = _sha256(path)
        #: TWO ARRIVALS THAT COMPOSE ONE TARGET (MEASURED 2026-11-12 on the real pen: 2 pairs - the same PDF under
        #: `social engineering/` and under `social engineering/military industrial complex/`, and again under
        #: `climatechange/`). The composition is `kind/DOMAIN/subtopic/<name>` and the pen's own nesting has no
        #: declared place in it, so two paths can legitimately flatten onto one name. The act would refuse the
        #: second row MID-BATCH (`target_already_exists`), leaving a batch that says it ran and did 164 of 166 -
        #: the partial-batch class, discovered by the operator instead of the plan. Naming it here is the plan
        #: doing its own arithmetic.
        first_for_target = seen_targets.get(target)
        if first_for_target is not None:
            settled.append({
                "source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                "class": "two_arrivals_compose_one_target",
                "why": f"this arrival composes the SAME target as {first_for_target.name!r}, which sits at "
                       f"{first_for_target.parent.relative_to(pen_root)} - one of the two would be refused "
                       f"mid-batch, so BOTH are held here and the OWNER says which one is the work"})
            continue
        if target.exists():
            same = target.is_file() and target.stat().st_size == size and _sha256(target) == digest
            settled.append({
                "source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                "class": "duplex_identical_bytes" if same else "target_occupied_by_different_bytes",
                "why": ("the destination already holds a BYTE-IDENTICAL copy - one work under two paths (BUG-1403); "
                        "the duplication reading is its route, not this one" if same else
                        "the destination holds DIFFERENT bytes under this name: an OWNER word, never a placement")})
            continue
        seen_targets[target] = path
        rows.append({"source": str(path), "target": str(target), "bytes": size, "sha256": digest,
                     "topic": {"domain": row_domain, "subtopic": row_subtopic},
                     "why": f"a declared pen arrival whose BYTES its own probe proves: .{kind} -> {admit_to}/"
                            f"{kind}/{row_domain}/{row_subtopic} - {why_topic}"})
    return rows, settled, refused, outside


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Derive a library-move plan from the declared arrangement.")
    parser.add_argument("--from-root")
    parser.add_argument("--from-pen", help="derive the PEN lane's plan (D-3453): a declared pen -> its admit_to root "
                                          "by PROVEN kind + the topic named here. Requires --domain and --subtopic")
    parser.add_argument("--domain", help="(pen lane) the DOMAIN the OWNER names - must be materialised in the corpus")
    parser.add_argument("--subtopic", help="(pen lane) the subtopic below that axis, as the OWNER spells it")
    parser.add_argument("--kind", help="one kind; omit it and name --all-kinds to repair a whole root")
    parser.add_argument("--all-kinds", action="store_true",
                        help="every kind the FROM root declares - one plan for the whole class, because the class "
                             "IS 'any file outside its own kind folder' and splitting it would split one reading")
    parser.add_argument("--to-root", help="(arrangement repair) the destination root; NOT used by the pen lane, "
                                          "whose destination is the pen's own declared admit_to")
    parser.add_argument("--owner-word", required=True)
    parser.add_argument("--why", required=True)
    parser.add_argument("--skip-kind", help="a kind to leave alone in an --all-kinds repair")
    parser.add_argument("--dry-run", action="store_true", help="print the rows, write no plan")
    args = parser.parse_args(argv)

    if bool(args.from_pen) == bool(args.from_root):
        raise DeriveError("FATAL: name EXACTLY ONE of --from-root (an ARRANGEMENT repair, where the topic is "
                          "INHERITED) or --from-pen (the PEN lane, where the topic is NAMED) - this reader derives "
                          "one population and will not guess which (C16/D-3453)")
    doc = _config()
    refused: list[dict[str, Any]] = []
    outside: list[dict[str, str]] = []
    topic: dict[str, str] = {}
    if args.from_pen:
        rows, settled, refused, outside = derive_pen(doc, str(args.from_pen), str(args.domain or ""),
                                                     str(args.subtopic or ""))
        topic = {"domain": str(args.domain), "subtopic": str(args.subtopic)}
        rule = (f"every file in the declared pen {args.from_pen!r} whose SUFFIX is a kind its admit_to root "
                f"declares AND whose BYTES its own declared probe proves -> <admit_to>/<kind>/"
                f"<the DOMAIN the owner named: {args.domain}>/<the subtopic the owner named: {args.subtopic}>, "
                f"the owner's basename PRESERVED. Identity key = the container probe; the topic is the owner's")
    else:
        if not args.to_root:
            raise DeriveError("FATAL: an ARRANGEMENT repair must name --to-root (the pen lane does not: its "
                              "destination is the pen's own declared admit_to)")
        if not args.kind and not args.all_kinds:
            raise DeriveError("FATAL: name --kind <k> or --all-kinds - this reader derives one of two populations "
                              "and will not guess which (C16)")
        kinds = ([k for k in _roots(doc)[args.from_root]["kinds"] if not args.skip_kind or k != args.skip_kind]
                 if args.all_kinds else [str(args.kind)])
        rows = []
        settled = []
        for kind in kinds:
            got, held = derive(doc, args.from_root, kind, args.to_root)
            rows.extend(got)
            settled.extend(held)
        rule = (f"every file of a kind {args.from_root!r} DECLARES, sitting UNDER {args.from_root} but OUTSIDE "
                f"{args.from_root}/<its own kind> -> {args.to_root} on that root's declared axis, with the wrong "
                f"kind-folder segment dropped and the owner's own subtopic PRESERVED"
                if args.all_kinds else
                f"every .{args.kind} file under {args.from_root} but OUTSIDE {args.from_root}/{args.kind} -> "
                f"{args.to_root} on its declared axis, with the wrong kind-folder segment dropped and the owner's "
                f"own subtopic PRESERVED")
    rows.sort(key=lambda row: row["source"])
    settled.sort(key=lambda row: row["source"])
    if not rows:
        if args.from_pen:
            #: an EMPTY PEN IS A READING, NOT A FAULT: a queue with nothing placeable in it is the answer the owner
            #: asked for, and a FATAL here would make an unattended pen sweep fail on a good day (C16 is about
            #: silence, not about exits). The counts below are the reading.
            print(f"0 row(s) placeable in the pen {args.from_pen!r}: {len(refused)} refused (bytes do not prove "
                  f"the suffix), {len(outside)} outside the declaration (suffix is not a declared kind), "
                  f"{len(settled)} already at their destination")
            print("nothing was written")
            return 0
        raise DeriveError("FATAL: the derivation is EMPTY - an empty plan is a permission with nothing to spend, "
                          "and a silent zero here would read as 'nothing is mis-filed'")
    plan = {
        "act": ("D-3453 pen placement (the pen lane's plan)" if args.from_pen else
                "D-3450 library move (the arrangement's plan)"),
        "authority": "D-3453" if args.from_pen else "D-3450",
        "generated": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "owner_word": args.owner_word,
        "why": args.why,
        "rule": rule,
        "derived_by": "governance/evidence/derive_library_move_plan.py",
        "rows": rows,
        #: derived but NOT moves: the destination is already occupied (identical bytes = duplex, different = owner
        #: word). Present so a reader can never conclude the class was 55 rows when 54 were placeable.
        "not_moved": settled,
    }
    if args.from_pen:
        #: the pen lane's OWN three lists: a topic the act re-checks, a refusal per unproven suffix, and a count of
        #: what the declaration does not cover - so "224 of a probed kind" can never again read as "224 placeable".
        plan["topic"] = topic
        plan["refused"] = refused
        plan["outside_the_declaration"] = outside
    for row in rows:
        print(f"  {Path(row['source']).name}\n      {row['target']}")
    for row in settled:
        print(f"  NOT MOVED [{row['class']}] {Path(row['source']).name}\n      {row['target']}")
    for row in refused:
        print(f"  REFUSED  [{row['class']}] {Path(row['source']).name}")
    if outside:
        counts: dict[str, int] = {}
        for row in outside:
            counts[row["suffix"]] = counts.get(row["suffix"], 0) + 1
        print(f"  OUTSIDE THE DECLARATION (not a kind the destination declares, counted not placed): {counts}")
    print(f"{len(rows)} row(s) derived, {len(settled)} derived but NOT a move, {len(refused)} refused by bytes, "
          f"{len(outside)} outside the declaration")
    if args.dry_run:
        print("nothing was written (--dry-run)")
        return 0
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    out = _PROJECT_ROOT / f"{PLAN_PREFIX}{stamp}.json"
    from pipeline.io_guard import safe_write
    safe_write(out, json.dumps(plan, indent=2, ensure_ascii=False) + "\n")
    print(f"plan written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
