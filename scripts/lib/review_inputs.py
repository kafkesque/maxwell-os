#!/usr/bin/env python3
"""review_inputs - the ONE builder of "what the reviewer is told the subject MEANS".

WHY (T-453; BUG-1531 measured twice on ONE digest). A reviewer judging a change is asked a question about
INTENT, and this tree hands it the change and nothing else. MEASURED 2026-11-16: `scripts/hardware_calibrate.py`
@sha256_16=64457037bb6087ad was REJECTED with "the script writes to external files ... but does not verify that
the writes succeeded beyond relying on the atomic-write helpers ... the script will continue and report success".
The concern was FALSE ABOUT THE FILE and TRUE ABOUT A CALLEE the reviewer could not see: `lib.write_guard`
verifies every write and raises at four sites. Handed that callee's own source - nothing else changed - the SAME
reviewer APPROVED the SAME digest. The verdict was a fact about the PROMPT, never about the bytes.

The same measurement, earlier and cleaner: `ast.get_docstring` for the subject itself flipped an INSUFFICIENT to
an APPROVE on digest b709a0165fb2b440 - the file states what it is for, in its own words, and was not asked.

WHAT THIS MODULE IS. Three inputs, each a DECLARATION the subject already carries, so none of them is a summary
and none is written by the agent being reviewed:
  (1) INTENT      the subject's own module docstring, verbatim (`ast.get_docstring`), truncated at a declared cap
  (2) CONTRACTS   for the names the change USES and does not DEFINE, the defining module's signature + docstring,
                  plus the source itself when it fits - because the BUG-1531 flip needed the four `raise` sites,
                  not a paraphrase of them
  (3) SKIPPED     every name that could NOT be resolved, NAMED WITH ITS REASON (C16): a silently absent input is
                  the defect this module exists to remove, so it may never be the defect this module introduces

WHAT IT IS NOT. It does not judge, review, rank, or ask a model anything (0 model calls, ever). It does not
decide whether an input is worth sending; the caps in config are the only opinion, and they are declared.

C12: every number here comes from `config/r5_review_gate.yaml#review_inputs`; this file hardcodes no budget.

Self-test (known answers, no model, no network):  python3 scripts/lib/review_inputs.py --selftest
"""
from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path
from typing import Any

#: The first-party package roots a name may resolve through. A module imported from anywhere else is a
#: DEPENDENCY, whose contract is the dependency's to declare and not this tree's to paste into a prompt.
LOCAL_ROOTS = ("lib", "pipeline", "scripts", "tools")

_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def intent(text: str, max_chars: int) -> tuple[str, str]:
    """(the module docstring, why it is absent) - verbatim, truncated at `max_chars` with a NAMED cut.

    PURE. The docstring is not summarised: a summary would be a SECOND author writing about the first, and the
    reviewer would be judging the summariser. The cut is marked so a reviewer can tell a short docstring from a
    truncated one (BUG-1531's lesson at the level of the prompt itself).
    """
    try:
        doc = ast.get_docstring(ast.parse(text), clean=False)
    except SyntaxError as exc:
        return "", "the subject does not parse (" + type(exc).__name__ + "), so it declares no intent"
    if not doc or not doc.strip():
        return "", "the subject declares no module docstring, so it states no intent in its own words"
    if max_chars > 0 and len(doc) > max_chars:
        return doc[:max_chars] + f"\n[... DECLARED CUT at {max_chars} chars of {len(doc)}]", ""
    return doc, ""


def imported_names(text: str) -> dict[str, str]:
    """{local name: the module it came from} for every name bound by an import, PURE.

    Only names whose module LOOKS first-party are kept; a third-party import (`import yaml`) is dropped here and
    never reaches a prompt, because this module cannot know a dependency's contract and must not pretend to.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if root not in LOCAL_ROOTS:
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                out[alias.asname or alias.name] = mod
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] in LOCAL_ROOTS:
                    out[alias.asname or alias.name.split(".")[0]] = alias.name
    return out


def used_names(region: str, candidates: dict[str, str]) -> list[str]:
    """The imported names that the CHANGED REGION actually mentions, in declaration order. PURE.

    WHY THE REGION AND NOT THE FILE: a contract attached for a name the change never touches is prompt budget
    spent on a question nobody asked. A whole-file review passes the file as its own region.
    """
    seen = set(_IDENT.findall(region))
    return [n for n in candidates if n in seen]


def used_attributes(region: str, module_name: str) -> list[str]:
    """The attributes reached through an imported MODULE in the region (`write_guard.write_document`), in order.

    PURE. WHY THIS EXISTS, AND WHY IT WAS FOUND ON A REAL FILE RATHER THAN IN A CONTROL: `from lib import
    write_guard` binds a MODULE, and the thing a reviewer needs is an ATTRIBUTE of it. MEASURED on the BUG-1531
    subject (2026-11-16): the first draft of this module attached `scripts/hardware_calibrate.py`'s docstring and
    NO contract at all, because the file writes through `write_guard.write_document` and never imports that name.
    A control built from my own fixture would have passed forever; the dry run on the file that actually drew the
    REJECT is what found it. The selftest now covers both shapes.
    """
    return list(dict.fromkeys(re.findall(r"\b" + re.escape(module_name) + r"\.([A-Za-z_][A-Za-z0-9_]*)", region)))


def _targets(region: str, local: dict[str, str], root: Path) -> list[tuple[str, str, str]]:
    """[(label, module, member)] for the contracts the region can justify, module-qualification included. PURE.

    A name that RESOLVES AS A MODULE is expanded to the attributes the region reaches through it; a name that does
    not is the member itself. Getting this order wrong is invisible in a prompt: it merely attaches the wrong thing.
    """
    out: list[tuple[str, str, str]] = []
    for name in used_names(region, local):
        mod = local[name]
        if resolve_module(f"{mod}.{name}", root) is not None:
            out += [(f"{mod}.{name}.{attr}", f"{mod}.{name}", attr) for attr in used_attributes(region, name)]
        else:
            out.append((f"{mod}.{name}", mod, name))
    return out


def _find_def(path: Path, name: str) -> ast.AST | None:
    """The top-level def/class node called `name` in `path`, or None. Reads and parses; never guesses."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, UnicodeDecodeError):
        return None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            return node
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == name for t in node.targets):
            return node
    return None


def resolve_module(mod: str, root: Path) -> Path | None:
    """The file a first-party module string names, or None if it cannot be located. PURE apart from reading."""
    parts = [p for p in mod.split(".") if p]
    if not parts:
        return None
    for base in (root / "scripts", root):
        cand = base.joinpath(*parts).with_suffix(".py")
        if cand.is_file():
            return cand
        pkg = base.joinpath(*parts) / "__init__.py"
        if pkg.is_file():
            return pkg
    return None


def contract(path: Path, name: str, per_chars: int) -> tuple[str, str]:
    """(the contract text, why it could not be read) - signature + docstring, and the SOURCE when it fits.

    PURE apart from reading. The source is what flips a verdict (BUG-1531 needed the `raise` sites, not a
    description of them), so it is preferred whenever it fits inside `per_chars`; the signature + docstring is the
    fallback for a body too large to attach, and the cut says which of the two the reviewer is looking at.
    """
    node = _find_def(path, name)
    if node is None:
        return "", f"`{name}` is imported from {path.name} but is not DEFINED there at its top level"
    try:
        src = ast.get_source_segment(path.read_text(encoding="utf-8"), node) or ""
    except (OSError, UnicodeDecodeError):
        src = ""
    if src and (per_chars <= 0 or len(src) <= per_chars):
        return src, ""
    head = ast.unparse(node).splitlines()[0] if hasattr(ast, "unparse") else ""
    #: MEASURED 2026-11-24 (BUG-1731's fix could not be reviewed): `_find_def` also resolves an imported CONSTANT,
    #: and `ast.get_docstring` raises TypeError on an `Assign` ("'Assign' can't have docstrings"), which crashed the
    #: whole context build for any subject that imports a module-level constant (e.g. CREATE_FBS_TABLE). A constant
    #: has no docstring by definition, so the guard is a type test, never a try/except - a blanket except here would
    #: have swallowed the same failure for a function whose docstring genuinely could not be read.
    doc = ""
    if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        doc = ast.get_docstring(node) or ""
    body = (head + ("\n" + doc.splitlines()[0] if doc else "")).strip()
    if not body:
        return "", f"`{name}` in {path.name} has no signature that can be read"
    return body + f"\n[... DECLARED CUT: body is {len(src)} chars, over the {per_chars}-char contract cap]", ""


def build(subject_text: str, *, subject_path: Path, region: str, cfg: dict[str, Any],
          root: Path) -> tuple[str, dict[str, Any]]:
    """The assembled context body and its own census. PURE apart from reading the callee modules.

    The census is the half that makes the body trustworthy: `attached` names every input that IS there and
    `skipped` names every input that is NOT, with its reason. A receipt that records only the attached set cannot
    tell "nothing was needed" from "nothing was found", which is BUG-457 read at the level of the prompt.
    """
    intent_cfg = dict(cfg.get("intent") or {})
    con_cfg = dict(cfg.get("contracts") or {})
    parts: list[str] = []
    census: dict[str, Any] = {"attached": [], "skipped": [], "chars": 0}

    if intent_cfg.get("enabled", True):
        body, why = intent(subject_text, int(intent_cfg.get("max_chars") or 0))
        (census["attached"] if body else census["skipped"]).append(
            {"input": "intent", "name": "module docstring", "chars": len(body), "why": why})
        if body:
            parts.append("## THE SUBJECT'S OWN DECLARED INTENT (its module docstring, verbatim)\n\n" + body)

    #: AN ABSENT DECLARATION IS NAMED, NEVER OBEYED (C16). MEASURED 2026-11-16 while wiring this module: with no
    #: `review_inputs` key in config, `max_names` read as 0 and the whole contract input was SILENTLY switched off -
    #: the run on the real BUG-1531 subject attached its docstring and nothing else, and looked exactly like a file
    #: that needed no contract. Silence must not be able to disable an input, so the empty declaration is a NAMED
    #: skip and never an empty loop.
    max_names = int(con_cfg.get("max_names") or 0)
    total = int(con_cfg.get("total_chars") or 0)
    per = int(con_cfg.get("per_contract_chars") or 0)
    if con_cfg.get("enabled", True) and (max_names <= 0 or total <= 0):
        census["skipped"].append(
            {"input": "contracts", "name": "ALL",
             "why": "config/r5_review_gate.yaml#review_inputs.contracts declares no max_names/total_chars, so this "
                    "input is OFF BY OMISSION - declare the caps or set enabled: false, which says so out loud"})
    elif con_cfg.get("enabled", True):
        #: THE CENSUS MAY NOT NAME WHAT THE REVIEWER WILL NOT SEE. The reviewer truncates every context input to its
        #: own slice, so a body longer than `max_total_chars` would be cut AFTER this module counted it - a receipt
        #: true about itself and false about the world, which is the defect this arc exists to remove. The clamp
        #: shrinks the CONTRACT budget to fit what the intent already spent.
        clamp = int(cfg.get("max_total_chars") or 0)
        budget = min(total, clamp - sum(len(p) for p in parts)) if clamp else total
        if budget <= 0:
            census["skipped"].append(
                {"input": "contracts", "name": "ALL",
                 "why": f"the declared max_total_chars ({clamp}) is already spent by the intent, so no contract can "
                        f"be attached without being cut unseen; raise max_total_chars or lower intent.max_chars"})
            budget = 0
        local = imported_names(subject_text)
        for name, mod, member in _targets(region, local, root)[:max_names]:
            target = resolve_module(mod, root)
            if target is None:
                census["skipped"].append({"input": "contract", "name": name,
                                          "why": f"`{mod}` does not resolve to a first-party file under {root.name}/"})
                continue
            body, why = contract(target, member, per)
            if not body:
                census["skipped"].append({"input": "contract", "name": name, "why": why})
                continue
            #: THE SECTION, NOT THE BODY, IS WHAT COSTS BUDGET. MEASURED 2026-11-16: counting only the body let the
            #: real subject produce a 6,146-char input against a 5,800-char cap, because five headers, five fences
            #: and their separators went uncounted - the census then named inputs the reviewer would never see. A
            #: budget that does not measure the thing it ships is not a budget.
            section = (f"## THE CONTRACT OF `{name}` (the subject USES it and does not define it)\n\n```python\n"
                       f"{body}\n```")
            if total and len(section) > budget:
                census["skipped"].append({"input": "contract", "name": name,
                                          "why": f"{len(section)} chars would exceed the declared budget "
                                                 f"({budget} left of {total}); attach it by name with --context-file"})
                continue
            budget -= len(section)
            census["attached"].append({"input": "contract", "name": name, "chars": len(section), "why": ""})
            parts.append(section)

    body = "\n\n".join(parts)
    census["chars"] = len(body)
    census["note"] = ("DERIVED BY scripts/lib/review_inputs.py from declarations the subject already carries - the "
                      "docstring it wrote about itself and the source of the names it calls. Neither is written by "
                      "the reviewer's subject matter; neither is a summary.")
    return body, census


def _selftest() -> int:
    """Known-answer controls: both directions of every rule, no model, no network, no repo state."""
    import tempfile

    failures = 0

    def check(label: str, ok: bool, got: object) -> None:
        nonlocal failures
        print(("  ok   " if ok else "  FAIL ") + label + ("" if ok else "  -> " + repr(got)))
        failures += 0 if ok else 1

    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "scripts" / "lib").mkdir(parents=True)
        (root / "scripts" / "lib" / "__init__.py").write_text("", encoding="utf-8")
        helper = root / "scripts" / "lib" / "helper.py"
        helper.write_text(
            '"""helper - a callee whose CONTRACT is the thing the reviewer cannot see."""\n\n\n'
            "def write_it(path, text) -> None:\n"
            '    """Verify the write and RAISE at four sites when it did not land."""\n'
            "    if not path:\n"
            "        raise ValueError('empty path')\n"
            "    Path(path).write_text(text)\n",
            encoding="utf-8")
        subject = root / "subject.py"
        subject_text = (
            '"""subject - it DELEGATES its write, and that is the whole question."""\n'
            "from lib.helper import write_it\n"
            "from yaml import safe_load\n\n\n"
            "def go(p, t):\n    write_it(p, t)\n")
        subject.write_text(subject_text, encoding="utf-8")

        cfg = {"intent": {"enabled": True, "max_chars": 4000},
               "contracts": {"enabled": True, "max_names": 12, "per_contract_chars": 4000, "total_chars": 20000}}
        region = "def go(p, t):\n    write_it(p, t)\n"
        body, census = build(subject_text, subject_path=subject, region=region, cfg=cfg, root=root)

        check("the subject's OWN docstring is attached VERBATIM, not summarised",
              "it DELEGATES its write" in body and "verbatim" in body, body[:200])
        check("the callee's SOURCE is attached, so its raise sites are VISIBLE (the BUG-1531 flip)",
              "raise ValueError('empty path')" in body, body)
        check("the callee is NAMED with the module it came from", "lib.helper.write_it" in body,
              [a["name"] for a in census["attached"]])
        check("a THIRD-PARTY import never reaches the prompt (this module cannot know its contract)",
              "safe_load" not in body and "yaml" not in body, body)
        check("the census counts what it attached, by name and by size",
              [a["input"] for a in census["attached"]] == ["intent", "contract"], census["attached"])
        check("a name the region never mentions costs no prompt budget",
              used_names(region, imported_names(subject_text)) == ["write_it"],
              used_names(region, imported_names(subject_text)))

        #: THE SHAPE THE REAL FILE USES: `from lib import helper` binds a MODULE and the contract lives on an
        #: ATTRIBUTE of it. A control built only from name-imports would have missed this forever (see
        #: used_attributes' docstring: the dry run on the BUG-1531 file is what found it).
        attr_text = '"""attr - it reaches the write through a MODULE."""\nfrom lib import helper\n\n\n' \
                    "def go(p, t):\n    helper.write_it(p, t)\n"
        attr_body, attr_census = build(attr_text, subject_path=subject, region="    helper.write_it(p, t)\n",
                                       cfg=cfg, root=root)
        check("a contract reached through an imported MODULE is attached by its ATTRIBUTE (BUG-1531's real shape)",
              "lib.helper.write_it" in attr_body and "raise ValueError" in attr_body,
              [a["name"] for a in attr_census["attached"]])
        check("... and the module-import itself is NOT reported as a missing definition (no spurious skip row)",
              [s for s in attr_census["skipped"] if "helper" in str(s.get("name"))] == [], attr_census["skipped"])

        unused_body, unused = build(subject_text, subject_path=subject, region="x = 1\n", cfg=cfg, root=root)
        check("no contract is attached for a region that uses none, and the absence is SILENT-but-accounted",
              "CONTRACT OF" not in unused_body and unused["attached"][0]["input"] == "intent", unused)

        cut, cut_why = intent('"""' + "a" * 50 + '"""', 20)
        check("a truncated docstring says WHERE it was cut and how much was withheld",
              "DECLARED CUT at 20 chars of 50" in cut and not cut_why, cut)
        empty, empty_why = intent("x = 1\n", 4000)
        check("a subject with NO docstring is NAMED as stating none, never silently sent without intent",
              not empty and "declares no module docstring" in empty_why, empty_why)
        bad, bad_why = intent("def (:\n", 4000)
        check("a subject that does not PARSE is named, not guessed at", not bad and "does not parse" in bad_why,
              bad_why)

        absent, absent_why = contract(helper, "no_such_name", 4000)
        check("a name imported but not DEFINED there is NAMED with that reason (C16)",
              not absent and "not DEFINED there" in absent_why, absent_why)
        tiny, tiny_why = contract(helper, "write_it", 40)
        check("a body over the per-contract cap degrades to signature+docstring and SAYS the body is withheld",
              "DECLARED CUT" in tiny and "write_it" in tiny, (tiny, tiny_why))
        unresolved, _u = build("from lib.ghost import thing\nthing()\n",
                               subject_path=subject, region="thing()\n", cfg=cfg, root=root)
        check("an unresolvable first-party module is a NAMED skip with its module, never a silent omission",
              "CONTRACT OF" not in unresolved
              and any(s["input"] == "contract" and "does not resolve" in str(s["why"]) for s in _u["skipped"]),
              (unresolved, _u["skipped"]))
        capped, capped_census = build(subject_text, subject_path=subject, region=region,
                                      cfg={**cfg, "contracts": {**cfg["contracts"], "total_chars": 5}},
                                      root=root)
        check("the declared TOTAL budget refuses an input too large for it, and names the alternative",
              "CONTRACT OF" not in capped and "(5 left of 5)" in str(capped_census["skipped"])
              and "--context-file" in str(capped_census["skipped"]), capped_census["skipped"])
        off, off_census = build(subject_text, subject_path=subject, region=region,
                                cfg={"intent": {"enabled": False}, "contracts": {"enabled": False}}, root=root)
        check("both inputs can be switched OFF by declaration, and then NOTHING is attached",
              off == "" and off_census["attached"] == [], (off, off_census))
        fitting, fitting_census = build(subject_text, subject_path=subject, region=region,
                                        cfg={**cfg, "max_total_chars": 300}, root=root)
        check("the WHOLE input is clamped to max_total_chars, so the census never names what the reviewer cannot see",
              len(fitting) <= 300 and "CONTRACT OF" not in fitting
              and any("budget" in str(s["why"]) or "exceed" in str(s["why"]) or "max_total_chars" in str(s["why"])
                      for s in fitting_census["skipped"]),
              (len(fitting), fitting_census["skipped"]))
        _silent, silent_census = build(subject_text, subject_path=subject, region=region,
                                       cfg={"contracts": {"enabled": True}}, root=root)
        check("an enabled input with NO declared caps is a NAMED skip, never silently switched off (C16)",
              any(s["input"] == "contracts" and "OFF BY OMISSION" in str(s["why"])
                  for s in silent_census["skipped"]), silent_census["skipped"])

    print("selftest: ok - every control fired" if not failures else f"selftest: {failures} FAILED")
    return 0 if not failures else 1


def main(argv: list[str] | None = None) -> int:
    """CLI: `--selftest` (offline known answers) or `--explain <file>` (what WOULD be attached, 0 model calls)."""
    ap = argparse.ArgumentParser(description="build the reviewer's declared-intent and callee-contract inputs")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--explain", metavar="FILE", default=None, help="print the census for FILE; nothing is sent")
    ap.add_argument("--region", default=None, help="the changed region (defaults to the whole file)")
    args = ap.parse_args(argv)
    if args.selftest:
        return _selftest()
    if not args.explain:
        ap.error("exactly one of --selftest | --explain is required")
    import yaml
    root = Path(__file__).resolve().parents[2]
    cfg = (yaml.safe_load((root / "config" / "r5_review_gate.yaml").read_text(encoding="utf-8")) or {})
    path = Path(args.explain)
    text = path.read_text(encoding="utf-8")
    body, census = build(text, subject_path=path, region=args.region or text,
                         cfg=dict(cfg.get("review_inputs") or {}), root=root)
    print(f"review_inputs: {census['chars']} chars, attached={len(census['attached'])}, "
          f"skipped={len(census['skipped'])}")
    for row in census["attached"]:
        print("  attach  " + str(row["name"]) + "  " + str(row["chars"]) + " chars")
    for row in census["skipped"]:
        print("  skip    " + str(row["name"]) + "  " + str(row["why"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
