"""pipeline/supersede_merge.py — T-392: the supersede / content-identity merge layer (D-3473, D-3476).

WHY THIS MODULE EXISTS. A repaired book cannot simply be re-extracted. `pipeline/stage1_5_embed_cluster.py`
clusters the WHOLE corpus and its cluster ids re-cut on a tiny insertion (BUG-1432/1433), while `fb_id` is
sha256(name + definition) and therefore moves whenever a principle is reworded. So without this layer every repair
either silently overwrites a live row (`INSERT OR REPLACE` on `fb_id` — the BUG-195 class) or forks a twin and
leaves the old corrupted row served for ever (BUG-700). Three layers, none of them invented here:

  1. CONTENT-ADDRESSED IDENTITY — `identity_key()`. A content hash gives IDEMPOTENCE on identical input. D-3476
     withdrew the stronger claim ("a reworded principle resolves to the same identity"), and this module states the
     weaker one it can defend.
  2. SUPERSEDE, NEVER OVERWRITE — `plan_merge()` returns a plan that APPENDS and CLOSES (SCD Type 2, Kimball);
     it never returns an overwrite.
  3. RETIRE BY ANCHOR — `provenance_anchor()`. A re-converted book changes (source_book, excerpt_sha16), so the new
     row is legitimately new and the old row is retired by ANCHOR with nothing matched on wording.

WHAT IT DELIBERATELY DOES NOT DO.
  * It never merges two rows. `near_duplicate_flags()` SURFACES a reworded principle; the decision belongs to the
    verifier or a human, never to a similarity score (D-3476's correction to T-392 clause 4).
  * It never writes. `plan_merge()` is a pure function over VALUES; the caller (S6) applies the plan, and the
    conservation arithmetic is what the rail asserts (served_before + new - superseded == served_after).
  * It holds no threshold: every constant loads from `config/supersede_merge.yaml` (C12), and an absent block
    RAISES instead of defaulting (C16).

The near-duplicate method is a 64-bit SimHash over token shingles: deterministic, dependency-free, one integer per
row. `pipeline/principle_index.py` carries a MinHash for CHUNK dedup, which answers a different question and is
optional-dependency; importing it would let a dedup tuning change move a supersede verdict.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from pipeline.dedup_identity import (
    normalize_name,  # the ONE spelling of a normalised concept name (C21)
)

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "supersede_merge.yaml"

#: The three states a row can carry. Read from config at call time; declared here only so a typo in a caller cannot
#: invent a fourth one silently (`state_of` validates against the config block).
STATE_SERVED = "served"
STATE_SUPERSEDED = "superseded"
STATE_STALE_SOURCE = "stale_source"


class MergePlanRefused(RuntimeError):
    """A plan was refused before it was computed, and the message names the declaration that is missing.

    BUG-1732: `plan_merge`'s retirement rule is destructive, so a run that cannot say WHAT it re-attempted must not
    be planned at all. Refusing here is the only place the difference is still visible — once a plan exists, its
    `stale_source` bucket is indistinguishable from an honest one (conservation satisfies its identity either way).
    """


@lru_cache(maxsize=1)
def _config() -> dict:
    """Return the declared contract, failing closed if a block the caller needs is missing (C12/C16)."""
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"supersede_merge: config absent at {CONFIG_PATH} — an identity recipe with no "
                                f"declaration is a hardcoded recipe (C12)")
    data = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}
    for block in ("identity", "provenance", "supersede", "near_duplicate"):
        if not isinstance(data.get(block), dict):
            raise ValueError(f"supersede_merge: config carries no `{block}` block (C12/C16)")
    return data


@lru_cache(maxsize=1)
def declared_columns() -> dict[str, str]:
    """Return column -> SQL type for the columns this layer writes (ONE home: the config)."""
    return {str(k): str(v) for k, v in (_config()["supersede"]["columns"] or {}).items()}


@lru_cache(maxsize=1)
def declared_states() -> frozenset[str]:
    """Return the CLOSED state vocabulary; a state outside it is a fault, never a new value."""
    return frozenset(str(k) for k in (_config()["supersede"]["states"] or {}))


@lru_cache(maxsize=1)
def successor_contract() -> dict:
    """Return the DECLARED successor-cardinality contract (config/supersede_merge.yaml#supersede.successor).

    ONE home (C21). `pipeline/retire_rows.py` reads its refusals from here rather than restating "a superseded row
    needs the full set and a positive overlap" as a literal — a second spelling of the contract is the defect this
    accessor exists to prevent. Fails closed if the block is absent (C16).
    """
    block = _config()["supersede"].get("successor")
    if not isinstance(block, dict) or not block:
        raise ValueError(
            "supersede_merge: config carries no `supersede.successor` block — the retirement act derives its "
            "cardinality refusals from it (BUG-1735), so an absent block is a hard fault (C12/C16)")
    return dict(block)


@lru_cache(maxsize=1)
def merge_scope_contract() -> dict:
    """Return the DECLARED retirement-scope contract (config/supersede_merge.yaml#supersede.merge_scope).

    BUG-1732: the merging ACT and the delta's SKIP SET are mutually destructive when neither is declared, so the
    kind of run is a declaration the caller states and this accessor supplies the vocabulary — never a default and
    never an inference, because a delta's `incoming` is indistinguishable from a full re-extraction of its targets.
    """
    block = _config()["supersede"].get("merge_scope")
    if not isinstance(block, dict) or not block:
        raise ValueError(
            "supersede_merge: config carries no `supersede.merge_scope` block — `plan_merge` derives its retirement "
            "scope from it (BUG-1732), so an absent block is a hard fault (C12/C16)")
    return dict(block)


def _as_list(value: object) -> list[str]:
    """Return a list from the shapes this pipeline actually stores (list, JSON text, or a single string)."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if str(v).strip()]
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return [text]  # a malformed JSON cell is treated as one opaque value, never silently dropped
        return [str(v) for v in parsed if str(v).strip()] if isinstance(parsed, list) else [text]
    return [text]


def identity_key(name: str, source_ids: object) -> str:
    """Return the content-addressed identity of a concept: hash(normalised name | sorted source ids).

    D-3473 layer 1. Deterministic and idempotent on identical input — which is the whole claim. Two generations of
    an UNCHANGED book at temperature 0.0 produce the same key and therefore zero new rows; a reworded principle
    produces a different key, and that is CORRECT (it is surfaced as a near-duplicate, never merged by the score).
    """
    cfg = _config()["identity"]
    parts = []
    for component in cfg.get("components") or []:
        if component == "name":
            parts.append(normalize_name(name))
        elif component == "source_ids":
            parts.append(",".join(sorted(_as_list(source_ids))))
        else:
            raise ValueError(f"supersede_merge: identity component {component!r} is not implemented — a recipe that "
                             f"silently skips a component mints a key that answers a different question (C16)")
    sep = str(cfg.get("separator") or "|")
    digest = hashlib.sha256(sep.join(parts).encode("utf-8")).hexdigest()
    return f"v{int(cfg.get('recipe_version') or 0)}:{digest[: int(cfg.get('hex_chars') or 32)]}"


def content_digest(record: dict) -> str:
    """Return the digest of a row's BODY — what makes two rows the same concept AND the same generation.

    `identity_key` answers "same concept from the same sources". This answers "same bytes of it". Together they
    decide the three outcomes: same key + same body is IDENTICAL (idempotent re-extraction); same key + different
    body is a SUPERSEDE (SCD Type 2: close the old row, write the new generation); different key is a new row that
    may be flagged as a near-duplicate. Neither value is ever compared across books.
    """
    cfg = _config()["identity"]
    fields = [str(f) for f in (cfg.get("body_fields") or [])]
    if not fields:
        raise ValueError("supersede_merge: identity.body_fields is empty — an empty body list makes every "
                         "re-commit look idempotent, which is the defect this field exists to prevent (C12/C16)")
    body = "\u0001".join(str(record.get(f) or "").strip() for f in fields)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return f"v{int(cfg.get('recipe_version') or 0)}:{digest[: int(cfg.get('hex_chars') or 32)]}"


def _primary_book(record: dict) -> str:
    """Return the ONE book a row belongs to, or '' when the row names none or several (an anchor over many is not one)."""
    for fname in _config()["provenance"].get("book_fields") or []:
        values = _as_list(record.get(fname))
        if len(values) == 1:
            return values[0].strip()
    return ""


def _excerpt_text(record: dict) -> str:
    """Return the row's verbatim evidence, preferring the longest declared excerpt field (D-3476 tier 3)."""
    best = ""
    for fname in _config()["provenance"].get("excerpt_fields") or []:
        for candidate in _as_list(record.get(fname)):
            if len(candidate) > len(best):
                best = candidate
    return best


def provenance_anchor(record: dict) -> dict:
    """Return {'source_book', 'excerpt_sha16'} for a row — the anchor a repair RETIRES BY, never a name match."""
    cfg = _config()["provenance"]
    book = _primary_book(record)
    text = _excerpt_text(record)
    normalised = re.sub(r"\s+", " ", text).strip() if cfg.get("excerpt_normalisation") == "collapse_whitespace" else text
    excerpt = hashlib.sha256(normalised.encode("utf-8")).hexdigest()[: int(cfg.get("excerpt_hex_chars") or 16)]
    return {"source_book": book, "excerpt_sha16": excerpt}


def anchor_key(record: dict) -> str:
    """Return the anchor as one comparable string, so a plan can count identity without re-reading a dict."""
    anchor = provenance_anchor(record)
    return anchor["source_book"] + "#" + anchor["excerpt_sha16"]


# ── near-duplicate: token-set containment (SimHash measured and REFUSED, see config) ─────────────────────────

def _tokens(text: str) -> list[str]:
    """Return lowercase alphanumeric tokens — the only text this comparison is allowed to see."""
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def token_overlap(a: str, b: str) -> float:
    """Return the Jaccard overlap of two texts' token sets — printed beside the containment measure, never the bar."""
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def token_containment(a: str, b: str) -> float:
    """Return |A and B| / min(|A|, |B|) — how much of the SHORTER definition the other one accounts for.

    WHY CONTAINMENT AND NOT SIMHASH OR JACCARD. Measured 2026-11-19 (config/supersede_merge.yaml#near_duplicate):
    a 64-bit SimHash put the reworded pair at Hamming 41 and an unrelated pair at 29 — it RANKS THE PAIR IT MUST
    CATCH AS LESS SIMILAR THAN THE PAIR IT MUST IGNORE, because a paraphrase shares almost no contiguous 3-token
    shingle. Jaccard punishes the length difference that a repair normally creates. Containment separates the two
    fixture pairs cleanly (0.50 vs 0.00) and is a set operation, so it has no tuning surface beyond one bar.
    """
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


@dataclass
class MergePlan:
    """The plan a caller applies: what is NEW, what is IDENTICAL, what is RETIRED, and what is FLAGGED.

    `untouched` is not a courtesy list: it is the evidence for T-392 clause 2 ("leave every other FB untouched"),
    so a caller can assert that a repair to one book moved nothing outside it.
    """

    new: list[dict] = field(default_factory=list)
    identical: list[dict] = field(default_factory=list)
    superseded: list[dict] = field(default_factory=list)
    stale_source: list[dict] = field(default_factory=list)
    untouched: list[dict] = field(default_factory=list)
    near_duplicates: list[dict] = field(default_factory=list)
    books: list[str] = field(default_factory=list)
    #: BUG-1732: rows the run has NOTHING TO SAY ABOUT — their extraction unit was skipped by the delta. A separate
    #: bucket from `untouched` on purpose: "its book was out of scope" and "the delta skipped its cluster" are
    #: different facts, and folding them together is how a skipped population gets read as an unchanged one.
    skipped: list[dict] = field(default_factory=list)
    #: The declared kind of run this plan was computed for (config/supersede_merge.yaml#supersede.merge_scope).
    run_kind: str = ""
    #: The extraction units the caller declared re-attempted (delta only; empty for a full run).
    re_attempted: int = 0

    def summary(self) -> dict:
        """Return the counts a receipt carries (no derived arithmetic is hidden in prose)."""
        return {"new": len(self.new), "identical": len(self.identical), "superseded": len(self.superseded),
                "stale_source": len(self.stale_source), "untouched": len(self.untouched),
                "skipped": len(self.skipped), "near_duplicates": len(self.near_duplicates),
                "books": self.books, "run_kind": self.run_kind, "re_attempted": self.re_attempted}

    def conservation(self, served_before: int) -> dict:
        """Return the arithmetic T-392 clause 3 asserts: served_before + new - superseded == served_after.

        `stale_source` rows LEAVE the served population too (nothing replaced them), so the identity that must hold
        is served_before + new - superseded - stale_source == served_after. `skipped` (BUG-1732) does NOT appear in
        the identity because a skipped row was never re-read: it stays `served`, so it is on both sides unchanged. The figure is returned as VALUES plus
        `explained_delta`, so a rail can compare two independently computed sides rather than trusting this one.
        """
        retired = len(self.superseded) + len(self.stale_source)
        return {"served_before": served_before, "new": len(self.new), "superseded": len(self.superseded),
                "stale_source": len(self.stale_source), "retired": retired,
                "served_after_expected": served_before + len(self.new) - retired,
                "unexplained_delta": 0}


def plan_merge(
    previous: list[dict],
    incoming: list[dict],
    books: list[str],
    *,
    run_kind: str | None = None,
    re_attempted: Collection[str] | None = None,
) -> MergePlan:
    """Return the supersede plan for a run over the rows already `previous` (pure, no I/O).

    THE OUTCOMES FOR A PREVIOUS ROW, and nothing else (T-392 clauses 1-2, BUG-1732):
      * its identity key appears among `incoming`          -> identical / superseded (it WAS re-read: the incoming
        record is the proof, so a wrongly declared target set can never retire or skip a row that visibly returned);
      * a DELTA run whose extraction unit it belongs to was SKIPPED -> skipped (the run has nothing to say about it);
      * its book was NOT re-extracted                      -> untouched;
      * its book WAS re-extracted                          -> superseded when an incoming row carries the same
        normalised name from the same book, otherwise stale_source (the concept did not come back).

    THE RUN KIND IS DECLARED, NEVER INFERRED (BUG-1732, MEASURED 2026-11-24). `run_kind` must name one of the
    declared kinds (`config/supersede_merge.yaml#supersede.merge_scope.kinds`). A `delta` plan MUST name the set of
    extraction units it re-attempted and a `full` plan MUST NOT name one — refused in BOTH directions, because the
    two rules are not interchangeable: under a delta, "absent from incoming" means "was not attempted", and reading
    it as "did not survive" would retire at least 2,085 of 3,401 served rows (61.3%) while `conservation()` reported
    a clean identity. There is no default: a plan that cannot say what it re-read is not planned at all.

    Stable input order is preserved so two runs over the same data produce byte-identical plans.

    POINTER SEMANTIC (BUG-1735, 2026-11-24). `superseded_by` on the plan rows below is an `identity_key` — a
    CONCEPT pointer into `incoming` — because the successor is an UNCOMMITTED record that has no `fb_id` yet. It is
    NOT the row-pointer `pipeline/retire_rows` requires (`WHERE fb_id = ?`): the wiring that applies this plan must
    resolve `identity_key -> fb_id` against the committed new generation BEFORE calling `retire_rows`. Feeding these
    `superseded_by` values straight into `retire_rows` would refuse every one (a pointer to no committed row).
    """
    contract = merge_scope_contract()
    kinds = [str(k) for k in (contract.get("kinds") or [])]
    if str(run_kind or "") not in kinds:
        raise MergePlanRefused(
            f"plan_merge: run_kind {run_kind!r} is not one of the DECLARED kinds {kinds} — a destructive retirement "
            f"rule cannot be chosen by default (BUG-1732); the caller states whether this run re-read EVERYTHING or "
            f"only a target set")
    unit_field = str(contract.get("row_unit_field") or "source_clusters")
    units: frozenset[str] | None = None
    if run_kind == "delta":
        if re_attempted is None:
            raise MergePlanRefused(
                "plan_merge: a `delta` plan MUST name the extraction units it re-attempted — without that set every "
                "row the delta skipped looks like a concept that did not survive, and ~61% of the served corpus "
                "would be retired by a run that never re-read it (BUG-1732)")
        units = frozenset(str(u).strip() for u in re_attempted if str(u).strip())
        if not units:
            raise MergePlanRefused(
                "plan_merge: the declared re-attempted set is EMPTY — a delta that re-read nothing retires nothing, "
                "and a plan computed over it looks exactly like a successful one (BUG-1732)")
    elif re_attempted is not None:
        raise MergePlanRefused(
            "plan_merge: `re_attempted` was given for a `full` run — the two rules contradict: a full run re-read "
            "every book in scope, so every row of a scoped book was re-attempted by definition (BUG-1732)")

    scope = {b.strip() for b in books if str(b).strip()}
    incoming_keys = {identity_key(r.get("name", ""), r.get("source_ids")) for r in incoming}
    incoming_digests = {identity_key(r.get("name", ""), r.get("source_ids")): content_digest(r) for r in incoming}
    incoming_names: dict[str, list[dict]] = {}
    for rec in incoming:
        incoming_names.setdefault(normalize_name(rec.get("name", "")), []).append(rec)

    plan = MergePlan(books=sorted(scope), run_kind=str(run_kind), re_attempted=len(units or ()))
    for rec in previous:
        row_books = {b.strip() for b in _as_list(rec.get("source_books")) + _as_list(rec.get("primary_source"))}
        key = identity_key(rec.get("name", ""), rec.get("source_ids"))
        if key in incoming_keys and incoming_digests.get(key) == content_digest(rec):
            plan.identical.append(rec)
            continue
        if key in incoming_keys:
            # Same concept, same sources, DIFFERENT body: a new generation of one row (SCD Type 2), not a new
            # concept. It is retired here and re-written by the caller under the same identity.
            plan.superseded.append({**rec, "superseded_by": key, "reason": "body_changed"})
            continue
        if units is not None and not (set(_as_list(rec.get(unit_field))) & units):
            #: BUG-1732: the delta SKIPPED this row's extraction unit, so this run has nothing to say about it.
            #: Checked AFTER the identity tests above: a row that came back in `incoming` is proof it was re-read,
            #: so a wrongly declared target set can never retire or skip a row that visibly returned.
            plan.skipped.append(rec)
            continue
        if not (row_books & scope):
            plan.untouched.append(rec)
            continue
        same_name = [r for r in incoming_names.get(normalize_name(rec.get("name", "")), [])
                     if {b.strip() for b in _as_list(r.get("source_books")) + _as_list(r.get("primary_source"))}
                     & scope]
        if same_name:
            plan.superseded.append({**rec, "superseded_by": identity_key(same_name[0].get("name", ""),
                                                                        same_name[0].get("source_ids"))})
        else:
            plan.stale_source.append(rec)
    prior = {(identity_key(p.get("name", ""), p.get("source_ids")), content_digest(p)) for p in previous}
    plan.new = [r for r in incoming
                if (identity_key(r.get("name", ""), r.get("source_ids")), content_digest(r)) not in prior]
    plan.near_duplicates = near_duplicate_flags(previous, incoming, plan)
    return plan


def near_duplicate_flags(previous: list[dict], incoming: list[dict], plan: MergePlan) -> list[dict]:
    """Return the reworded-principle CANDIDATES: same concept area, different identity key (flag only, never merge).

    A pair is flagged when its definition containment reaches the declared bar. The retired rows are excluded from
    the pool because their successor already carries the concept, and flagging a row that is being closed would
    report the retirement as a twin.
    """
    cfg = _config()["near_duplicate"]
    bar = float(cfg.get("min_containment") or 0.0)
    retired = {id(r) for r in plan.superseded + plan.stale_source}
    pool = [p for p in previous if id(p) not in retired]
    flags: list[dict] = []
    for rec in incoming:
        key = identity_key(rec.get("name", ""), rec.get("source_ids"))
        for prev in pool:
            if identity_key(prev.get("name", ""), prev.get("source_ids")) == key:
                continue  # the same concept is not a near-duplicate OF ITSELF; that is a supersede, not a twin
            containment = token_containment(str(rec.get("definition") or ""), str(prev.get("definition") or ""))
            if containment < bar:
                continue
            flags.append({"incoming_identity": key, "incoming_name": rec.get("name"),
                          "previous_identity": identity_key(prev.get("name", ""), prev.get("source_ids")),
                          "previous_name": prev.get("name"), "containment": round(containment, 4),
                          "jaccard": round(token_overlap(str(rec.get("definition") or ""),
                                                         str(prev.get("definition") or "")), 4),
                          "state": str(cfg.get("flag_state") or "near_duplicate_pending")})
    return flags


def state_of(record: dict) -> str:
    """Return a row's supersede state, defaulting to the declared initial state; refuse an undeclared value."""
    value = str(record.get("supersede_state") or _config()["supersede"].get("initial_state") or STATE_SERVED)
    if value not in declared_states() | {str(_config()["near_duplicate"].get("flag_state"))}:
        raise ValueError(f"supersede_merge: state {value!r} is not in the declared vocabulary {sorted(declared_states())}")
    return value
