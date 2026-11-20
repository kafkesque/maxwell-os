#!/usr/bin/env python3
"""audit_s4_fields.py — verify S4 output field completeness against the D2323 ontology.

Checks that every object-type-dependent segment (definition, application,
failure_mode, jargon, trigger, steps, done_condition, tool_name, syntax, etc.)
is present and non-empty where the content-type contract requires it.

C12: field requirements are read from config/content_types.yaml (single source
of truth), never re-declared here.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = REPO_ROOT / "config"


def _load_ontology() -> dict:
    import yaml
    with open(CONFIG_DIR / "content_types.yaml", encoding='utf-8') as f:
        return yaml.safe_load(f) or {}


def _load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return rows


def _nonempty(v) -> bool:
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (list, dict)):
        return len(v) > 0
    return v is not None


# ── WRITER STYLE (2026-11-20) ────────────────────────────────────────────────
# The four shapes are DECLARED in config/content_types.yaml#writer_style (C12) and are quoted there verbatim from
# `stage4_merge.CRIBS_ENRICHMENT_SYSTEM`. This module MEASURES conformance to them; it never invents one. A row that
# misses a shape is COUNTED, never refused — the floor is the owner's number and it is enforced only on request
# (`--enforce-style`), because refusing a good row over a one-clause sentence trades a precision defect for a recall
# defect and calls it rigour (D-3273: the receipt says what was measured, not more).

# ── OPTIONAL-FIELD YIELD (2026-11-20, BUG-1658) ──────────────────────────────
# An optional field can be empty for FOUR different reasons, and collapsing them into one "empty" counter is what
# let a batched prompt that omitted `jargon` on 23/23 rows report "ALL CONTENT TYPES HAVE INTACT REQUIRED FIELDS":
# `jargon` is OPTIONAL in the cardinality contract (D2123), so an unstated blank was indistinguishable from an
# honest "none". This limb measures the distinction. It never GATES on it, because a principle with no specialised
# term is legitimately jargon-free and a floor on an optional field would manufacture a defect (D-3273).
_YIELD_BUCKETS: tuple[str, ...] = ("stated", "explicit_none", "blank", "unstated")


def field_yield(rec: dict, field: str) -> str:
    """Classify one optional field's value into a bucket of `_YIELD_BUCKETS`.

    `unstated` (key absent, or null) is the ONLY bucket that means "the writer did not answer". An explicit `{}`
    is a written "none" and must never be summed with it — that sum is exactly the measurement BUG-1658 lost.
    """
    if field not in rec or rec.get(field) is None:
        return "unstated"
    v = rec.get(field)
    if isinstance(v, str):
        return "stated" if v.strip() else "blank"
    if isinstance(v, (list, dict, tuple)):
        return "stated" if len(v) else "explicit_none"
    return "stated"


def _sentences(text: str) -> int:
    """Count sentence ends in ``text`` (a run of terminators counts once: ``...``/``?!`` are one sentence)."""
    return len([m for m in re.finditer(r"[.!?]+(?=\s|$)", text.strip())])


def _style_cfg(onto: dict) -> dict:
    return (onto.get("writer_style") or {})


def _shape_faults(value, req: dict) -> list[str]:
    """Return the list of REQUIREMENTS a field value fails, each named (empty list = the shape holds)."""
    text = "" if value is None else str(value).strip()
    faults: list[str] = []
    if not text:
        return ["empty"]
    prefix = req.get("prefix") or {}
    if prefix.get("regex") and not re.search(prefix["regex"], text):
        faults.append("prefix")
    for tok in req.get("contains") or []:
        if str(tok.get("token", "")) not in text:
            faults.append(f"missing:{str(tok.get('token', '')).strip()}")
    # BUG-1652(b): a DECLARED FAMILY of equivalent markers, one of which must appear. MEASURED 2026-11-20 on the
    # 17 post-fix rows: `application` carried the literal " because " on 14/17 but carried SOME rationale marker
    # on 17/17 — the writer was complying and the instrument was counting one spelling of it. The anti-pattern the
    # shape exists to refuse is "a badge, not an application" (a noun phrase with no reason at all), so the test
    # must be "is there a reason", not "is the word because". A one-name-per-marker regex list keeps the check
    # declarative: adding a spelling is a config edit, never a code edit.
    groups = req.get("contains_any_regex") or []
    if groups:
        if not any(re.search(str(g.get("regex", "")), text) for g in groups):
            reason = str(req.get("contains_any_reason") or "rationale")
            faults.append(f"missing:{reason}")
    # BUG-1652(b): the three parts of a failure_mode are a SUBSTANCE requirement, so each part is named on its
    # own. Folding them into min_sentences would let a two-sentence answer with no consequence pass, and would
    # make "punctuation" and "missing content" indistinguishable in the receipt — which is exactly the reading
    # error this bug was filed for.
    for part, spec in (req.get("requires_all_regex") or {}).items():
        if not re.search(str(spec.get("regex", "")), text):
            faults.append(f"missing:{part}")
    if req.get("min_chars") and len(text) < int(req["min_chars"]):
        faults.append("too_short")
    if req.get("ends_with_period") and not text.rstrip().endswith((".", "!", "?")):
        faults.append("no_final_period")
    n_sent = _sentences(text)
    if req.get("min_sentences") and n_sent < int(req["min_sentences"]):
        faults.append(f"sentences<{req['min_sentences']}")
    if req.get("max_sentences") and n_sent > int(req["max_sentences"]):
        faults.append(f"sentences>{req['max_sentences']}")
    return faults


def style_faults(rec: dict, style: dict, ct: str = "principle") -> dict[str, dict]:
    """Per-field writer-style verdict for one record: {field: {"shapes": [...], "faults": [...]}}.

    A field passes when it matches AT LEAST ONE declared shape (an application may be prescriptive OR descriptive).
    Only fields that the content-type contract REQUIRES are judged: a `process_template` carries its own tailored
    segments (content_types.yaml#s2_body_fields) and grading it against the CRIBS shapes would be a fault about the
    wrong contract.
    """
    out: dict[str, dict] = {}
    if ct != "principle":
        return out
    for field, spec in (style.get("fields") or {}).items():
        value = rec.get(field)
        if field == "elaboration" and not _nonempty(value):
            out[field] = {"shapes": [], "faults": ["empty"]}
            continue
        per_shape = []
        best: list[str] | None = None
        for shape in (spec.get("shapes") or []):
            f = _shape_faults(value, shape.get("requires") or {})
            per_shape.append({"id": shape.get("id"), "faults": f})
            if not f:
                best = []
                break
            if best is None or len(f) < len(best):
                best = f
        out[field] = {"shapes": per_shape, "faults": best or []}
    return out


# D2323 ontology + D2475 + D2488: cardinality is read from content_types.yaml
# (single source of truth, C12) — NOT re-declared here. For `principle`:
#   shared_body             → REQUIRED non-empty (name, definition)
#   principle_only_body     → REQUIRED non-empty (mechanism, boundary, consequence)
#   principle_required_body → REQUIRED non-empty (application D2371, failure_mode
#                             D2488, elaboration) — S4 CRIBS, NOT optional.
#   principle_optional_body → OPTIONAL (jargon only, D2123 — omit if empty).
# Per-type non-principle extras come from s2_body_fields. Treating the ontology's
# `core_body` UNION as universal is the wrong model — it over-flags
# legitimately-empty fields on PT/PI/GE/TI.


def _cardinality(onto: dict) -> dict[str, list[str]]:
    """Return the body-field cardinality contract from content_types.yaml (C12)."""
    return {
        "shared": list(onto.get("shared_body", ["name", "definition"])),
        "principle_only": list(onto.get("principle_only_body", ["mechanism", "boundary", "consequence"])),
        "principle_required": list(onto.get("principle_required_body", ["application", "failure_mode", "elaboration"])),
        "principle_optional": list(onto.get("principle_optional_body", ["jargon"])),
    }


def _required_for(ct: str, s2_fields: dict, card: dict[str, list[str]]) -> list[str]:
    required = list(card["shared"]) + s2_fields.get(ct, [])
    if ct == "principle":
        required += card["principle_only"] + card["principle_required"]
    return required


def _optional_for(ct: str, card: dict[str, list[str]]) -> list[str]:
    return card["principle_optional"] if ct == "principle" else ["jargon"]


def audit_dir(in_dir: Path) -> dict:
    """Audit an S4 output dir (checkpoint.jsonl + PT/PI/GE/TI sidecars)."""
    onto = _load_ontology()
    s2_fields = onto.get("s2_body_fields", {})
    card = _cardinality(onto)

    results: dict[str, dict] = {}

    def _audit_rec(rec: dict, ct: str) -> None:
        results.setdefault(ct, {"n": 0, "missing": {}, "empty": {}, "optional_empty": {},
                                "yield": {}, "style": {}, "style_bad": 0})
        r = results[ct]
        r["n"] += 1
        for f in _required_for(ct, s2_fields, card):
            if f not in rec:
                r["missing"][f] = r["missing"].get(f, 0) + 1
            elif not _nonempty(rec.get(f)):
                r["empty"][f] = r["empty"].get(f, 0) + 1
        for f in _optional_for(ct, card):
            if f not in rec or not _nonempty(rec.get(f)):
                r["optional_empty"][f] = r["optional_empty"].get(f, 0) + 1
            bucket = field_yield(rec, f)
            tally = r["yield"].setdefault(f, {b: 0 for b in _YIELD_BUCKETS})
            tally[bucket] = tally.get(bucket, 0) + 1
        verdict = style_faults(rec, _style_cfg(onto), ct)
        if verdict:
            bad_field = False
            for field, v in verdict.items():
                bucket = r["style"].setdefault(field, {"n": 0, "spot_on": 0, "faults": {}})
                bucket["n"] += 1
                if v["faults"]:
                    bad_field = True
                    for fault in v["faults"]:
                        bucket["faults"][fault] = bucket["faults"].get(fault, 0) + 1
                else:
                    bucket["spot_on"] += 1
            if bad_field:
                r["style_bad"] += 1

    # Main checkpoint = principles only
    for rec in _load_jsonl(in_dir / "checkpoint.jsonl"):
        _audit_rec(rec, rec.get("content_type", "principle"))

    # Sidecars
    sidecar_map = {
        "process_templates.jsonl": "process_template",
        "process_instances.jsonl": "process_instance",
        "tool_instructions.jsonl": "tool_instruction",
        "growth_edges.jsonl": "growth_edge",
    }
    for fn, ct in sidecar_map.items():
        for rec in _load_jsonl(in_dir / fn):
            _audit_rec(rec, ct)

    return results


def _selftest() -> int:
    """Known-answer controls for the writer-style limb: 4 conformant shapes and 4 MUTANTS that must be refused.

    Each control states what it MEASURES. The two positive application shapes exist because the prompt declares two
    (prescriptive AND descriptive) - a control that only proved the prescriptive one would have left half the agreed
    contract unmeasured, which is the D-3273 class in a control instead of a verdict.
    """
    onto = _load_ontology()
    style = _style_cfg(onto)
    good_app_pres = ("When launching a product in a crowded market, identify an underserved niche and dominate it "
                     "before expanding, because concentrated resources create defensible momentum.")
    good_app_desc = ("When observing a power-law distribution in adoption data, adjust the forecast to the tail "
                     "rather than the mean, because the mean is set by the body and the outcome by the tail.")
    good_fm = ("The principle fails when the niche is too small to sustain a business. The concentration of "
               "resources creates overhead that cannot be recovered, and competitors ignore the market entirely.")
    good_elab = ("The claim holds only while the niche is defensible at the chosen price. Edge cases appear when the "
                 "cost of entry falls faster than the niche grows. Second-order effects include competitor "
                 "flight toward the same niche once it is proven. A counterargument is that niches invite "
                 "specialists who out-execute the first mover.")
    controls = [
        ("(1) prescriptive application shape passes",
         style_faults({"application": good_app_pres}, style)["application"]["faults"], []),
        ("(2) descriptive application shape passes (the SECOND declared shape)",
         style_faults({"application": good_app_desc}, style)["application"]["faults"], []),
        ("(3) failure_mode three-part shape passes", style_faults({"failure_mode": good_fm}, style)["failure_mode"]["faults"], []),
        ("(4) elaboration with 4 sentences passes", style_faults({"elaboration": good_elab}, style)["elaboration"]["faults"], []),
        ("(5) MUTANT: a bare noun phrase is NOT an application",
         style_faults({"application": "Strategic decision making"}, style)["application"]["faults"] != [], True),
        ("(6) MUTANT: an application with no REASON is refused",
         style_faults({"application": "When entering a new market, pick a niche and dominate it."}, style)["application"]["faults"] != [], True),
        ("(7) MUTANT: a one-sentence failure_mode is refused",
         style_faults({"failure_mode": "The principle fails when the market is small."}, style)["failure_mode"]["faults"] != [], True),
        ("(8) MUTANT: a non-principle record is NOT graded against the CRIBS shapes",
         style_faults({"application": "bad"}, style, ct="process_template"), {}),
        # BUG-1652(b): THIS control protects the INSTRUMENT from a design that was implemented, measured and
        # refused on 2026-11-20. It is a three-part failure_mode that names NO connective: condition,
        # why (unrecoverable overhead), consequence (competitors ignore it). A marker regex for "why" and
        # "what happens instead" rejected it — the same defect the bug is about, one level down. If a future
        # change reintroduces marker gating, this control reddens.
        ("(9) a three-part failure_mode that names NO connective still PASSES "
         "(a lexical marker must never gate substance)",
         style_faults({"failure_mode": good_fm.replace("creates overhead", "creates overhead")}, style)["failure_mode"]["faults"], []),
        # …and the second half of the same control: the RATIONALE family added for `application` must still
        # refuse a sentence with no reason at all, or "any marker" has become "any sentence".
        ("(10) MUTANT: an application whose only candidate marker is a bare 'to' is still refused",
         style_faults({"application": "When entering a new market, go to the niche and stay to the end."}, style)["application"]["faults"] != [], True),
        # BUG-1658: the yield limb. These four controls exist because the defect was not "jargon was empty" but
        # "empty had no taxonomy": a 0/23 omission read exactly like an honest none, so the loss had no instrument.
        ("(11) an ABSENT optional field is `unstated`, never an honest none", field_yield({}, "jargon"), "unstated"),
        ("(12) an explicit {} is `explicit_none` (the two must never be summed)", field_yield({"jargon": {}}, "jargon"), "explicit_none"),
        ("(13) a populated jargon object is `stated`", field_yield({"jargon": {"dpi": "dots per inch"}}, "jargon"), "stated"),
        ("(14) MUTANT: a null jargon is `unstated`, not `explicit_none`", field_yield({"jargon": None}, "jargon"), "unstated"),
    ]
    bad = 0
    for name, got, want in controls:
        ok = got == want
        print(("  ✅ " if ok else "  ❌ ") + name + ("" if ok else f"  (got {got!r}, want {want!r})"))
        bad += 0 if ok else 1
    print(f"\n{'✅' if not bad else '❌'} audit_s4_fields style selftest: {len(controls) - bad}/{len(controls)} controls held")
    return 0 if not bad else 1


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Audit S4 field completeness (D2440) and writer-style conformance.")
    ap.add_argument("--in-dir", type=Path, help="an S4 output dir (checkpoint.jsonl + sidecars)")
    ap.add_argument("--selftest", action="store_true", help="known-answer writer-style controls; no input read")
    ap.add_argument("--style-receipt", type=Path,
                    help="write the writer-style receipt (JSON) here - the artifact a profile cites")
    ap.add_argument("--enforce-style", action="store_true",
                    help="exit 1 when style conformance is BELOW config/content_types.yaml#writer_style.floor")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()
    if not args.in_dir:
        ap.error("--in-dir is required (or pass --selftest)")

    results = audit_dir(args.in_dir)

    if not results:
        print(f"❌ No S4 output found in {args.in_dir}")
        return 1

    print(f"=== S4 field-completeness audit — {args.in_dir} ===\n")
    all_ok = True
    for ct in sorted(results):
        r = results[ct]
        issues = []
        for f, n in sorted(r["missing"].items()):
            issues.append(f"missing:{f}({n})")
        for f, n in sorted(r["empty"].items()):
            issues.append(f"empty:{f}({n})")
        opt = ", ".join(f"{f}({n},opt)" for f, n in sorted(r["optional_empty"].items()))
        status = "✅" if not issues else "⚠️"
        if issues:
            all_ok = False
        line = f"{status} {ct:18s} n={r['n']:3d}  {', '.join(issues) if issues else 'all required fields intact'}"
        if opt:
            line += f"  [optional-empty: {opt}]"
        print(line)

    # ── WRITER STYLE (the owner's 4 shapes) ────────────────────────────────
    style = _style_cfg(_load_ontology())
    floor = float(style.get("floor", 0.0) or 0.0)
    style_payload: dict = {"schema_version": "1", "in_dir": str(args.in_dir),
                           "declared": style.get("declared"), "floor": floor, "types": {}}
    print("\n=== writer style (config/content_types.yaml#writer_style) ===\n")
    below_floor = False
    for ct in sorted(results):
        r = results[ct]
        if not r["style"]:
            continue
        n = r["n"]
        conforming = n - r["style_bad"]
        conf = (conforming / n) if n else 1.0
        if conf < floor:
            below_floor = True
        print(f"{'✅' if conf >= floor else '⚠️'} {ct:18s} n={n:3d}  record-conformant {conforming}/{n} "
              f"({conf:.1%}, floor {floor:.0%})")
        fields = {}
        for field, b in sorted(r["style"].items()):
            field_conf = (b["spot_on"] / b["n"]) if b["n"] else 1.0
            faults = ", ".join(f"{k}({v})" for k, v in sorted(b["faults"].items())) or "none"
            print(f"     {field:15s} shape-held {b['spot_on']:3d}/{b['n']:<3d} ({field_conf:.1%})  faults: {faults}")
            fields[field] = {"n": b["n"], "shape_held": b["spot_on"], "conformance": round(field_conf, 4),
                             "faults": b["faults"]}
        for field, tally in sorted((r.get("yield") or {}).items()):
            tot = sum(tally.values()) or 1
            parts = ", ".join(f"{b} {tally.get(b, 0)}" for b in _YIELD_BUCKETS)
            print(f"     {field:15s} yield {parts}  (n={tot}; an `unstated` blank is the writer not answering — "
                  f"never sum it with an explicit none, BUG-1658)")
        style_payload["types"][ct] = {"n": n, "record_conformant": conforming,
                                      "conformance": round(conf, 4), "fields": fields,
                                      "yield": {f: t for f, t in sorted((r.get("yield") or {}).items())}}
    if args.style_receipt:
        args.style_receipt.parent.mkdir(parents=True, exist_ok=True)
        args.style_receipt.write_text(json.dumps(style_payload, indent=2) + "\n", encoding="utf-8")
        print(f"\n   receipt -> {args.style_receipt}")

    print(f"\n{'✅ ALL CONTENT TYPES HAVE INTACT REQUIRED FIELDS' if all_ok else '⚠️ REQUIRED-FIELD GAPS FOUND — see above'}")
    if below_floor:
        msg = f"⚠️ WRITER-STYLE CONFORMANCE IS BELOW THE DECLARED FLOOR {floor:.0%} — see the per-field line above"
        print(msg)
        if args.enforce_style:
            return 1
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
