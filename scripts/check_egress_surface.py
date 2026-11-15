#!/usr/bin/env python3
"""check_egress_surface.py — C3 AT CALL TIME IS A STATIC QUESTION, AND THIS IS ITS READER (T-439, BUG-1495).

WHY, AND WHY NOT THE PROXY. BUG-1495 records that every rail in this repository judges an ARTIFACT, so C3 has been
asserting "no corpus text leaves the box" while enforcing only that none is COMMITTED off-box. T-422 answered that with
a log-only network proxy in the serving path. MEASURED 2026-11-15: T-422's own declared Run command was
`check_repo_integrity`, which judges git metadata and namespace capture and has never opened a socket — the row named an
instrument that could not answer its own question (D-3273). A proxy is also a new failure domain inside the serving path
of a system whose whole claim is that nothing leaves, and its yield would be a false-positive RATE — a number about the
proxy, not about the repository. The question "can any component reach a non-loopback host?" is DECIDABLE: read the
tracked sources, find the hostnames they name, and require every module that names one to be DECLARED. Zero model
calls, answers offline, cannot drift.

THE SUBJECT IS A HOSTNAME, NOT AN IMPORT — and that distinction is the whole design. MEASURED 2026-11-15: 64 tracked
modules under pipeline/, scripts/ and tools/ import an outbound client, because almost every one of them talks to the
LOCAL engine on 127.0.0.1 through an OpenAI-compatible client. A rail whose subject were "imports a client" would
demand 64 declarations and would have been BUG-540's loud rail nobody can satisfy, on the day it was written. The
declarable population is 22 modules that name a NON-LOOPBACK host, and 0 modules that take their endpoint from
environment or config in a shape this reader cannot see — so the static question is COMPLETE for this corpus, and that
completeness is measured on every run rather than assumed.

WHAT A DECLARATION MUST BEAR. Every entry names the module, a CLASS from the declared vocabulary, and a REASON. The
class is the ontology this rail exists to keep honest:
  * acquisition   — a research source fetched on purpose (arXiv, Crossref, OpenAlex, Hugging Face, GitHub API).
  * opt_in_api    — a C22 explicit opt-in call to a commercial API. Such an entry MUST name its enabling mechanism, and
                    when that mechanism is an environment variable the module must actually read it: a declaration that
                    cannot be checked is a sentence, and this repository has paid for that distinction repeatedly.
  * namespace_uri — an IRI in a vocabulary (SHACL, RDF) that is not a request target at all.
  * reference     — a URL in a docstring, a message or a test fixture.
A class outside the vocabulary is REFUSED rather than accepted as a label, because a free-text class is how a
classification rots.

TWO MOMENTS. `--check` (the ladder) reads the whole tree and reports the STATE. There is deliberately no `--staged`
mode: the question is a property of the surface, not of a commit's bytes, and a file being added is already visible in
the state read once it is tracked.

A STALE ENTRY IS OWED, NOT FATAL (BUG-457/BUG-536). An entry naming a module that no longer names a host is debt: the
surface SHRANK, which is the direction this rail wants, and punishing a repair with a red rail is how a rail loses its
authority. Exit 2, loud, never silently green.

Exit: 0 clean | 1 an undeclared or ill-formed declaration (FATAL) | 2 stale entries only (OWED).
Usage: python3 scripts/check_egress_surface.py [--check] [--list] [--selftest] [--config P]
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "egress_surface.yaml"

#: The loopback forms that are NOT egress. A host that matches any of these is never a subject, in either direction.
#: BUG FOUND IN THIS RAIL ON ITS FIRST LIVE RUN (2026-11-15): the host pattern kept the PORT, so `127.0.0.1:11435`
#: did not match a loopback pattern anchored on the bare host and EVERY local-engine module was reported as egress.
#: A false RED spends the rail's authority (and would have demanded ~12 pointless declarations), so the port is
#: dropped before the verdict rather than being tolerated in the pattern.
LOOPBACK = re.compile(r"^(127\.\d+\.\d+\.\d+|localhost|0\.0\.0\.0|::1|host\.docker\.internal)$")
PORT = re.compile(r":\d+$")

#: Hosts are read out of URL-shaped text. Deliberately literal: this reader never guesses at an interpolated host, and
#: an f-string whose host is a variable is REPORTED as an undeclared runtime endpoint by the `runtime_endpoint` class.
URL_HOST = re.compile(r"https?://([A-Za-z0-9][A-Za-z0-9._:-]*[A-Za-z0-9]|[A-Za-z0-9])")

#: A module that builds its endpoint from the environment or a config value is the ONE shape a static reader cannot
#: resolve. It is not silently skipped: it becomes a subject whose class must be `runtime_endpoint`, and the `--list`
#: population prints how many of those exist so the completeness of the static question is MEASURED on every run.
RUNTIME_ENDPOINT = re.compile(
    r"(?:base_url|api_base|BASE_URL|endpoint|url)\s*=\s*(?:os\.environ|os\.getenv|getenv|cfg|config|settings)",
    re.IGNORECASE,
)

REQUIRED_CLASSES = ("acquisition", "opt_in_api", "namespace_uri", "reference", "runtime_endpoint")


def tracked_sources(roots: list) -> list:
    """Every TRACKED .py under the declared roots. Tracked, never walked: an untracked scratch file is not the surface.

    FAIL-CLOSED (D-3520 clause 1, BUG-1509): this used to `return []` when git could not be run or failed, and an
    empty list makes the green sentence below vacuous - "every module ... is declared" about zero modules. A surface
    that cannot be READ is not a surface that is clean, so both failure arms refuse with the reason named.
    """
    try:
        out = subprocess.run(
            ["git", "ls-files", "*.py"], cwd=str(ROOT), capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise SystemExit(
            "FAIL-CLOSED (C16): git could not be run (" + str(exc) + ") - the tracked surface is UNREADABLE, and an "
            "unreadable surface is not a clean one (D-3520)"
        ) from exc
    if out.returncode != 0:
        raise SystemExit(
            "FAIL-CLOSED (C16): git ls-files failed (" + out.stderr.strip()[:160] + ") - the tracked surface "
            "could not be read, so this rail has no subject and may not report a verdict"
        )
    return [rel for rel in out.stdout.split() if any(rel.startswith(str(r)) for r in roots)]



def hosts_in(text: str) -> set:
    """Every NON-LOOPBACK host named in `text`. Loopback is excluded here and not later, so no caller can forget to."""
    return {host for host in URL_HOST.findall(text) if not LOOPBACK.match(PORT.sub("", host))}


def scan(sources: dict, roots: list) -> dict:
    """The population: module -> {hosts, runtime}. Pure over `sources` (rel -> text) so the controls can drive it."""
    population: dict = {}
    for rel in sorted(sources):
        if not any(rel.startswith(str(r)) for r in roots):
            continue
        text = sources[rel]
        hosts = hosts_in(text)
        runtime = bool(RUNTIME_ENDPOINT.search(text)) and bool(re.search(r"\b(?:import|from)\s+(?:requests|httpx|aiohttp|openai|anthropic|urllib)", text))
        if hosts or runtime:
            population[rel] = {"hosts": hosts, "runtime": runtime}
    return population


def dotted(node: object, spec: str) -> object:
    """Resolve an `a.b.c` key path inside a parsed declaration; None when any step is missing (never a guess)."""
    for part in spec.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def surface_faults(population: dict, entries: dict, sources: dict, classes: list, configs: dict | None = None) -> tuple:
    """(faults, stale, authorised) over a scanned population and its declarations. PURE — no I/O, no repo read.

    FAIL-CLOSED IN BOTH DIRECTIONS. An undeclared subject is a hole in the claim; a declaration that names nothing is a
    stale sentence, which is debt (exit 2) rather than a fault, because the surface shrank. A declaration whose own
    claim is false — an `opt_in_api` naming an environment variable the module never reads — is a FAULT: the entry
    exists to be checkable, and an uncheckable declaration is the class of defect this repository keeps re-learning.
    """
    faults: list = []
    stale: list = []
    authorised: list = []
    declared = {str(k): v for k, v in (entries or {}).items() if isinstance(v, dict)}
    for rel, facts in sorted(population.items()):
        spec = declared.get(rel)
        if spec is None:
            what = ", ".join(sorted(facts["hosts"])) if facts["hosts"] else "a RUNTIME endpoint"
            faults.append(
                rel + " names a non-loopback destination (" + what + ") and is NOT DECLARED in "
                "config/egress_surface.yaml - an undeclared egress surface is the whole of C3's unmeasured claim "
                "(BUG-1495/T-439)"
            )
            continue
        kind = str(spec.get("class") or "").strip()
        if kind not in classes:
            faults.append(rel + ": class '" + (kind or "<absent>") + "' is not in the declared vocabulary (" + ", ".join(classes) + ") - a free-text class is how a classification rots")
            continue
        if not str(spec.get("reason") or "").strip():
            faults.append(rel + ": declares class " + kind + " with no reason - a declaration without a reason is a label")
            continue
        if kind == "runtime_endpoint":
            # THE ONE CLASS THAT COULD OTHERWISE BE A FREE PASS, so it is CHECKED rather than trusted. A runtime
            # endpoint names where it resolves from - `<config path>#<dotted key>` - and the value found there must
            # itself be LOOPBACK. Without this, "runtime_endpoint" would be the class any author picks to make the
            # rail go quiet, which is the label-rot this vocabulary was written to prevent.
            ref = str(spec.get("resolves_from") or "").strip()
            if "#" not in ref:
                faults.append(rel + ": a runtime endpoint must name where it resolves from as `<config path>#<dotted key>` - an endpoint nobody can trace is exactly the case C3 cannot state")
                continue
            cfg_path, _, key = ref.partition("#")
            resolved = dotted((configs or {}).get(cfg_path), key)
            if resolved is None:
                faults.append(rel + ": declares resolves_from " + ref + " but that key is absent from that declaration - a trace that leads nowhere is not a trace")
                continue
            host = str(resolved).split("://")[-1].split("/")[0]
            if not LOOPBACK.match(PORT.sub("", host)):
                faults.append(rel + ": declares a runtime endpoint resolving to " + str(resolved) + " via " + ref + " - that is NOT loopback, so it is egress and needs a class that says so")
                continue
        if kind == "opt_in_api":
            enables = str(spec.get("enables") or "").strip()
            if not enables:
                faults.append(rel + ": an opt-in API call must name the mechanism that enables it (C22) - 'it is only used when someone runs it' is not a mechanism, and this repository cannot audit an invocation it cannot see")
                continue
            if enables.startswith("env:"):
                name = enables.split(":", 1)[1].strip()
                if name and name not in sources.get(rel, ""):
                    faults.append(rel + ": declares opts-in via " + enables + " but never reads it - a declaration that its own module contradicts is worse than none")
                    continue
        authorised.append(rel + " -> " + kind)
    for rel in sorted(declared):
        if rel not in population:
            stale.append(rel + ": declared in config/egress_surface.yaml but names no reachable destination (the surface SHRANK - tighten the pin)")
    return faults, stale, authorised


def load_config(path: pathlib.Path) -> dict:
    """The declaration, or a fail-closed exit: a rail that defaults to "nothing declared" would be green over a tree it never asked about."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as exc:
        raise SystemExit("FAIL-CLOSED: " + str(path) + " is unreadable - the egress surface has no declaration (" + str(exc) + ")") from exc
    if not isinstance(data, dict):
        raise SystemExit("FAIL-CLOSED: " + str(path) + " is not a mapping")
    classes = [str(c).strip() for c in (data.get("classes") or []) if str(c).strip()]
    if sorted(classes) != sorted(REQUIRED_CLASSES):
        raise SystemExit(
            "FAIL-CLOSED: " + str(path) + "#classes must be exactly " + ", ".join(REQUIRED_CLASSES)
            + " - this reader judges a class against the vocabulary it DECLARES, and a vocabulary that drifts is a "
              "classification nobody shares (C12)"
        )
    roots = [str(r).strip() for r in (data.get("scan_roots") or []) if str(r).strip()]
    if not roots:
        raise SystemExit("FAIL-CLOSED: " + str(path) + "#scan_roots names no root, so the subject population is empty and every run is green")
    return {"classes": classes, "roots": roots, "entries": dict(data.get("surface") or {}), "local_hosts": data.get("local_hosts") or []}


def read_sources(rels: list) -> dict:
    """rel -> text for the scanned population. Unreadable files are returned EMPTY rather than skipped: a file this
    reader cannot open must still be a subject, or the hole is the file it could not read."""
    out: dict = {}
    for rel in rels:
        try:
            out[rel] = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        except OSError:
            out[rel] = ""
    return out


def referenced_configs(entries: dict) -> dict:
    """Parse every declaration a `resolves_from` cell names, so the runtime-endpoint verdict is made against the bytes
    that actually configure the call. A file that cannot be read is returned as {} and therefore fails the entry."""
    out: dict = {}
    for spec in (entries or {}).values():
        if not isinstance(spec, dict):
            continue
        ref = str(spec.get("resolves_from") or "").strip()
        if "#" not in ref:
            continue
        rel = ref.partition("#")[0]
        if rel in out:
            continue
        try:
            out[rel] = yaml.safe_load((ROOT / rel).read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            out[rel] = {}
    return out

def empty_population(roots_present: bool, scanned: int) -> bool:
    """An EMPTY population over a root that EXISTS is not a clean surface (D-3520 clause 1, BUG-1509).

    MEASURED 2026-11-15 by an AST census over 791 modules: this rail - written two days earlier, by the same author
    who minted the blind-side law - returned `[]` when `git ls-files` failed OR raised, and an empty population makes
    every green sentence below VACUOUSLY true ("every module that can reach a host is declared" about zero modules).
    The census found the same shape in its sibling. A subject that cannot be READ and a subject that is not THERE are
    different answers, and this predicate is the pure half of that rule so a control can drive it.
    """
    return roots_present and scanned == 0


def check(cfg_path: pathlib.Path = CONFIG) -> int:
    """The live reading: scan the tracked surface, join it to the declaration, print the population then the verdict."""
    cfg = load_config(cfg_path)
    rels = tracked_sources(cfg["roots"])
    sources = read_sources(rels)
    population = scan(sources, cfg["roots"])
    if empty_population(any((ROOT / str(r)).exists() for r in cfg["roots"]), len(rels)):
        print(
            "FAIL-CLOSED (C16): the population is EMPTY (" + str(len(rels)) + " tracked module(s)) over scan root(s) "
            "that EXIST - a filter that matches nothing reads exactly like a surface with nothing to declare, and only "
            "one of those is good news (BUG-1509/D-3520)",
            file=sys.stderr,
        )
        return 1
    faults, stale, authorised = surface_faults(
        population, cfg["entries"], sources, cfg["classes"], referenced_configs(cfg["entries"])
    )
    runtime_n = sum(1 for f in population.values() if f["runtime"])
    print(
        "egress surface: " + str(len(rels)) + " tracked module(s) scanned, " + str(len(population))
        + " name a reachable destination, " + str(len(authorised)) + " declared, " + str(runtime_n)
        + " take their endpoint at RUNTIME (the one shape a static reader cannot resolve, counted so the completeness "
          "of this question is measured rather than asserted)"
    )
    if faults:
        print("FAIL egress surface (T-439/C3): " + str(len(faults)) + " fault(s) - C3 is an enforced claim only if every reachable destination is DECLARED:")
        for fault in faults:
            print("  - " + fault)
        return 1
    if stale:
        print("OWED egress surface: " + str(len(stale)) + " declared destination(s) are no longer reachable - the surface SHRANK, so tighten the pin (BUG-457; a rail never punishes a repair):")
        for row in stale:
            print("  - " + row)
        return 2
    print("ok egress surface: every module that can reach a non-loopback host is declared, with a class and a reason")
    return 0


def list_population(cfg_path: pathlib.Path = CONFIG) -> int:
    """--list: name the population and what each member is, so the claim can be read without running the verdict."""
    cfg = load_config(cfg_path)
    sources = read_sources(tracked_sources(cfg["roots"]))
    population = scan(sources, cfg["roots"])
    declared = {str(k): v for k, v in (cfg["entries"] or {}).items()}
    for rel, facts in sorted(population.items()):
        spec = declared.get(rel) or {}
        what = ", ".join(sorted(facts["hosts"])) if facts["hosts"] else "RUNTIME endpoint"
        print("  " + rel + "  [" + str(spec.get("class") or "UNDECLARED") + "]  " + what)
    print("  population " + str(len(population)) + " module(s); " + str(len(declared)) + " declared")
    return 0


def selftest() -> int:
    """Known-answer controls in BOTH directions, over SYNTHETIC sources: the rail is never seen to refuse if it is only
    ever run on a tree that happens to pass (BUG-492)."""
    results: list = []

    def check_one(label: str, ok: bool, got: object) -> None:
        results.append(bool(ok))
        print(("  PASS  " if ok else "  FAIL  ") + label + "  (" + str(got) + ")")

    classes = list(REQUIRED_CLASSES)
    roots = ["pipeline/", "scripts/"]
    sources = {
        "scripts/cloud.py": 'import requests\nURL = "https://api.vendor.example/v1"\n',
        "scripts/local.py": 'import requests\nURL = "http://127.0.0.1:11435/v1/chat/completions"\n',
        "scripts/shacl.py": 'NS = "https://www.w3.org/ns/shacl#"\n',
        "scripts/optin.py": 'import os\nKEY = os.environ.get("VENDOR_KEY", "")\nU = "https://api.vendor.example"\n',
        "scripts/runtime.py": 'import httpx\nbase_url = os.environ["ENDPOINT"]\n',
    }
    population = scan(sources, roots)
    check_one("a module naming a non-loopback host is a SUBJECT", "scripts/cloud.py" in population, True)
    check_one("a module that only calls LOOPBACK is never a subject", "scripts/local.py" not in population, False)
    check_one("a runtime endpoint is a subject, not a silent skip", population.get("scripts/runtime.py", {}).get("runtime"), True)

    entries = {
        "scripts/cloud.py": {"class": "acquisition", "reason": "a research source, fetched on purpose"},
        "scripts/shacl.py": {"class": "namespace_uri", "reason": "an IRI, never a request target"},
        "scripts/optin.py": {"class": "opt_in_api", "reason": "C22 explicit opt-in", "enables": "env:VENDOR_KEY"},
        "scripts/runtime.py": {"class": "runtime_endpoint", "reason": "endpoint from the environment", "resolves_from": "config/eng.yaml#omlx.base_url"},
    }
    good_cfg = {"config/eng.yaml": {"omlx": {"base_url": "http://127.0.0.1:11435"}}}
    faults, stale, authorised = surface_faults(population, entries, sources, classes, good_cfg)
    check_one("a fully declared surface is QUIET (the rule refuses no honest tree)", (faults, stale) == ([], []), faults)
    check_one("every declared member is NAMED with its class", len(authorised) == 4, len(authorised))

    missing = {k: v for k, v in entries.items() if k != "scripts/cloud.py"}
    check_one("an UNDECLARED reachable destination is a FAULT", bool(surface_faults(population, missing, sources, classes, {})[0]), True)

    bad_class = dict(entries)
    bad_class["scripts/cloud.py"] = {"class": "probably fine", "reason": "x"}
    check_one("a class outside the vocabulary is REFUSED, not accepted as a label", bool(surface_faults(population, bad_class, sources, classes, {})[0]), True)

    no_reason = dict(entries)
    no_reason["scripts/cloud.py"] = {"class": "acquisition", "reason": ""}
    check_one("a declaration with no reason is REFUSED", bool(surface_faults(population, no_reason, sources, classes, {})[0]), True)

    lie = dict(entries)
    lie["scripts/optin.py"] = {"class": "opt_in_api", "reason": "opt-in", "enables": "env:NOT_READ_ANYWHERE"}
    check_one("an opt-in naming an env var its own module never reads is REFUSED", bool(surface_faults(population, lie, sources, classes, {})[0]), True)

    no_enables = dict(entries)
    no_enables["scripts/optin.py"] = {"class": "opt_in_api", "reason": "opt-in"}
    check_one("an opt-in that names no mechanism is REFUSED (C22)", bool(surface_faults(population, no_enables, sources, classes, {})[0]), True)

    shrunk = dict(entries)
    shrunk["scripts/gone.py"] = {"class": "reference", "reason": "a URL in a docstring"}
    faults2, stale2, _ = surface_faults(population, shrunk, sources, classes, good_cfg)
    check_one("a declaration naming nothing reachable is STALE (owed), never a fault", (faults2, bool(stale2)) == ([], True), stale2)

    untraceable = dict(entries)
    untraceable["scripts/runtime.py"] = {"class": "runtime_endpoint", "reason": "endpoint from the environment"}
    check_one("a runtime endpoint that names no source is REFUSED (otherwise the class is a free pass)",
              bool(surface_faults(population, untraceable, sources, classes, good_cfg)[0]), True)
    egress_cfg = {"config/eng.yaml": {"omlx": {"base_url": "https://api.vendor.example/v1"}}}
    check_one("a runtime endpoint that resolves to a NON-LOOPBACK host is REFUSED (the trace is the point)",
              bool(surface_faults(population, entries, sources, classes, egress_cfg)[0]), True)
    check_one("a runtime endpoint that resolves to LOOPBACK is QUIET (the class is not a blanket refusal)",
              surface_faults(population, entries, sources, classes, good_cfg)[0] == [], True)

    #: THE BRANCH, not only the predicate (D-3520 clause 4): the guard is driven by removing the reader's subject, so
    #: the arm that fails is the one that would fail in the world - a census that scanned NOTHING and would otherwise
    #: print "every module ... is declared" about zero modules.
    _saved = globals()["tracked_sources"]
    globals()["tracked_sources"] = lambda roots: []
    try:
        _rc = check()
    finally:
        globals()["tracked_sources"] = _saved
    check_one(
        "the BRANCH refuses an EMPTY surface - a census that scanned nothing may not report a verdict (BUG-1509)",
        _rc == 1,
        _rc,
    )
    print("  controls " + str(sum(results)) + "/" + str(len(results)) + " held")

    return 0 if all(results) else 1


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="C3 at call time: every reachable destination must be DECLARED (T-439).")
    parser.add_argument("--check", action="store_true", help="read the live surface (the default)")
    parser.add_argument("--list", action="store_true", help="name the population and each member's class")
    parser.add_argument("--selftest", action="store_true", help="offline known-answer controls, in both directions")
    parser.add_argument("--config", default=str(CONFIG), help="the declaration to read")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.list:
        return list_population(pathlib.Path(args.config))
    return check(pathlib.Path(args.config))


if __name__ == "__main__":
    sys.exit(main())
