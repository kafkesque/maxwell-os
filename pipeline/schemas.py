"""
schemas.py — Pydantic v2 boundary contracts for Maxwell OS v3.0 pipeline.
=========================================================================
Authority: CONSTITUTION.md §3, §4

Every pipeline stage reads/writes typed objects.
Pydantic Literal types make invalid labels structurally impossible (C10, D1058).

Inter-stage contracts (8 stages — Stage 3 removed per D2120):
    Segment     — Stage 1 output: text chunk + provenance
    SegmentMeta — Stage 0.5 output: author/title/year
    Cluster     — Stage 1.5 output: Louvain community (D2168) + source_ids (D2176)
    Principle   — Stage 2 output: Qwen3-Coder-extracted principle (1:N, D2176)
    FB          — Stage 4 output: Merged Foundation Block + classification
    VerifiedFB  — Stage 5 output: FB + BORP/NLI/LLM verification + epistemic_status (D2176)
    FBRecord    — Stage 6 output: Canonical DB row

All objects stamped: schema_version, gen_model, pipeline_commit (R14).
"""

import json
import re
from pathlib import Path
import unicodedata
from datetime import datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field, field_validator

# ═══════════════════════════════════════════════════════════════════════════
# Taxonomy Literal Types — extracted from config/taxonomy.yaml
# Invalid labels are structurally impossible at the Pydantic boundary.
# ═══════════════════════════════════════════════════════════════════════════

# D2425: DOMAIN_LITERAL / DISCIPLINE_LITERAL removed. These hardcoded Literal enums
# drifted from config/taxonomy.yaml (26/48 vs 35/71 canonicals) and are dead code:
# the pydantic models below are never instantiated at runtime. Canonical validation
# uses is_valid_domain()/is_valid_discipline() -> load_taxonomy() (single source of
# truth per C12). Field annotations are plain str/list[str] to avoid re-introducing
# a hardcoded, drift-prone taxonomy copy.
DEPTH_LITERAL = Literal["universal", "cross-domain", "domain", "specialized"]
EVIDENCE_LITERAL = Literal["cited", "axiomatic"]
DIFFICULTY_LITERAL = Literal["beginner", "intermediate", "expert"]
TEMPORAL_LITERAL = Literal["timeless", "contemporary", "era-specific"]
ACCESSIBILITY_LITERAL = Literal["self-evident", "prerequisite"]
INTIMACY_LITERAL = Literal["public", "selective", "private"]
CONTEXT_LITERAL = Literal["business", "design", "system", "academic", "personal", "general"]
PROVENANCE_LITERAL = Literal[
    "human_verbatim",
    "llm_extracted_from_source",
    "llm_hypothesis",
    # D-2947 (BUG-725): a label DERIVED by deterministic rule (reroute_content_type / D2417
    # form default), never LLM-classified (D-343). NOT-APPLICABLE is deliberately NOT a member:
    # it is an ABSENCE sentinel (the axis was never derived for a deterministically-routed
    # non-principle row), not a provenance METHOD — it is declared in config/label_provenance.yaml
    # and recognized by pipeline/label_traceability.py, never admitted into the C29 vocabulary.
    "deterministic",
]
VERIFICATION_STATUS = Literal["PASS", "FLAG", "QUARANTINE", "PENDING"]

# ═══════════════════════════════════════════════════════════════════════════
# Base — every persistent object carries these stamps (R14, C10)
# ═══════════════════════════════════════════════════════════════════════════

class StampedRecord(BaseModel):
    """Base mixin: every persistent pipeline record carries these stamps."""
    schema_version: str = Field(default="3.0")  # D2184: was "2.0" — stale default corrected
    gen_model: str | None = Field(default=None)
    pipeline_commit: str = Field(default="v3.0")  # D2184: was "v2.0-init" — stale default corrected
    pipeline_run_id: str | None = Field(
        default=None,
        description="UUID identifying a single pipeline run. All records from the same run share this ID."
    )
    # BUG-1657: an empty default, NOT "v5.0". A row whose version was never stamped must read as a HOLE (C16),
    # never as a confident claim about a menu it may never have been classified against. Every writer path stamps
    # the live value through pipeline.stamp.stamp_record().
    taxonomy_version: str = Field(default="")
    manifest_hash: str | None = Field(
        default=None,
        description="Config+prompt manifest fingerprint (D2282), stamped by stamp_record().",
    )
    created_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat() + "Z"
    )


# ═══════════════════════════════════════════════════════════════════════════
# Stage 1: Chunk — MD text → Segments
# ═══════════════════════════════════════════════════════════════════════════

class Segment(StampedRecord):
    """A single text chunk from a markdown book, with SHA-256 dedup."""
    segment_id: str = Field(description="SHA-256 hash of text (dedup key)")
    text: str = Field(description="The chunk text", min_length=20)
    source_book: str = Field(description="Source book filename or path")
    char_start: int = Field(description="Character offset start in source")
    char_end: int = Field(description="Character offset end in source")
    word_count: int = Field(description="Word count of this segment", ge=0)

    @field_validator("text")
    @classmethod
    def text_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Segment text must not be empty")
        return v.strip()

    @field_validator("segment_id")
    @classmethod
    def segment_id_is_hex(cls, v: str) -> str:
        if len(v) != 64:
            raise ValueError(f"segment_id must be 64-char SHA-256 hex, got {len(v)}")
        return v.lower()


# ═══════════════════════════════════════════════════════════════════════════
# Stage 2: Extract — Segments → Principles (Qwen3-Coder-30B)
# ═══════════════════════════════════════════════════════════════════════════

class Principle(StampedRecord):
    """A single principle extracted by Qwen3-Coder-30B from one or more segments."""
    principle_id: str = Field(description="SHA-256 hash of principle text (dedup key)")
    principle_text: str = Field(description="The extracted principle")
    content_type: str = Field(
        default="principle",
        description="Type: 'principle' (reusable concept), "
                    "'process_template' (repeatable how-to method), "
                    "'process_instance' (concrete case study of a template in action), "
                    "'tool_instruction' (tool-specific command), "
                    "'growth_edge' (speculative insight)"
    )
    source_segments: list[str] = Field(
        description="List of segment_ids that generated this principle"
    )
    source_books: list[str] = Field(
        description="List of source book filenames"
    )
    minhash_signature: str | None = Field(
        default=None, description="MinHash signature for near-dedup (hex)"
    )

    @field_validator("principle_text")
    @classmethod
    def principle_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Principle text must not be empty")
        return v.strip()


# ═══════════════════════════════════════════════════════════════════════════
# Stage 1.5: Cluster — Segments → Clusters (FAISS R-NN + Louvain)
# (Stage 3/HDBSCAN removed per D2120. Cluster model now describes S1.5 output.)
# ═══════════════════════════════════════════════════════════════════════════

class Cluster(StampedRecord):
    """A semantic cluster of related segments (Louvain community detection on R-NN graph)."""
    cluster_id: int = Field(description="Sequential cluster ID")
    principle_ids: list[str] = Field(description="Principle IDs in this cluster")
    centroid_text: str = Field(description="Most central principle text")
    cohesion: float = Field(
        description="Mean pairwise cosine similarity", ge=0.0, le=1.0
    )
    size: int = Field(description="Number of principles in cluster", ge=1)
    distinct_books: int = Field(
        description="Number of distinct source books", ge=1
    )


# ═══════════════════════════════════════════════════════════════════════════
# Stage 4: Merge + Classify — Clusters → FBs (Qwen3-Coder + GPT-OSS)
# ═══════════════════════════════════════════════════════════════════════════

class FB(StampedRecord):
    """A Foundation Block: merged principles + classification.

    Classification fields use Pydantic Literal types — hallucinated labels
    are structurally impossible (caught at construction, not post-hoc).
    """
    fb_id: str = Field(description="SHA-256 hash of name + definition")
    name: str = Field(description="Canonical concept name", min_length=3)
    definition: str = Field(
        description="3-4 sentence definition. S1: name+what. S2: mechanism. S3-4: constraint.",
        min_length=30,
    )
    # ── D2337: D2323 two-axis ontology + mechanism/boundary/consequence ─────
    # Was produced by S2 and carried by S4 dicts but absent from the Pydantic
    # contract AND SQLite — a silent data-loss path if the Pydantic boundary is
    # enforced. Added so schema/SQLite/Pydantic stay aligned.
    content_type: str = Field(
        default="principle",
        description="D2323 role axis: principle|process_template|process_instance|tool_instruction|growth_edge",
    )
    extraction_type: str = Field(
        default="",
        description="D2323 epistemic axis: causal_mechanism|descriptive_model|normative_heuristic|empirical_pattern",
    )
    mechanism: str = Field(
        default="",
        description="Causal mechanism (S2): X→Y because Z. Core epistemic content.",
    )
    boundary: str = Field(
        default="",
        description="Where the mechanism stops applying. Core epistemic content.",
    )
    consequence: str = Field(
        default="",
        description="What follows when the mechanism holds. Core epistemic content.",
    )
    application: str = Field(
        description="When [situation] → do [action]. One concrete example.",
        min_length=10,
    )
    failure_mode: str = Field(
        description="How this principle fails in practice. 1-3 sentences.",
        min_length=10,
    )
    elaboration: str = Field(
        description="Deeper explanation with edge cases and nuance. 3-5 sentences.",
        min_length=20,
    )
    keywords: str = Field(description="3-5 key terms, comma-separated")
    jargon: str | None = Field(
        default=None,
        description="Specialized terminology explanation. None if no jargon.",
    )

    # ── Classification (Literal types enforce validity at construction) ──
    # D316: Multi-label applies to DOMAINS only (max 7). Discipline is ALWAYS singular.
    # D2066 amendment: discipline was incorrectly made multi-label; reverted per D316 original.
    domains: list[str] = Field(  # type: ignore[valid-type]
        description="1-7 canonical domains (D150: max 7). Validated via synonym matching; 'emerging' if no match.",
        min_length=1,
        max_length=7,
    )
    discipline: str = Field(  # type: ignore[valid-type]
        description="Single canonical discipline from 48-discipline taxonomy. Validated; 'emerging' if no match."
    )

    # ── Raw classification — LLM output preserved FOREVER (never overwritten) ──
    # Authority: governance/domain_labelling.md §1 (D1055-FIX Channel B)
    domains_raw: list[str] | None = Field(
        default=None,
        description="LLM's original domain labels before canonical validation. Preserved for taxonomy expansion."
    )
    discipline_raw: str | None = Field(
        default=None,
        description="LLM's original discipline before canonical validation. Preserved for taxonomy expansion."
    )

    depth: DEPTH_LITERAL = Field(  # type: ignore[valid-type]
        description="universal | cross-domain | domain | specialized"
    )
    evidence: EVIDENCE_LITERAL = Field(  # type: ignore[valid-type]
        description="cited (from source text) | axiomatic (self-evident)"
    )
    is_specialized: bool = Field(  # type: ignore[valid-type]
        default=False,
        description="DERIVED (D2485): depth == 'specialized'. Not LLM-classified — "
                    "deterministic mirror of `depth` so the Anytype consumer (stage6b) "
                    "never reads a silently-false value (BUG-186).",
    )

    # ── Anytype properties (v1 schema parity) ─────────────────────────────
    context: str | None = Field(
        default=None,
        description="Comma-separated multi-select: business, design, system, academic, personal, general (unmatched domains). Never free text."
    )
    accessibility: ACCESSIBILITY_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="self-evident: immediately graspable. prerequisite: requires prior concept."
    )
    intimacy_boundary: INTIMACY_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="Space routing: public (Knowledge base), selective, private (private space)."
    )
    provenance: PROVENANCE_LITERAL = Field(  # type: ignore[valid-type]
        default="llm_extracted_from_source",
        description="Provenance tier (C29): human_verbatim | llm_extracted_from_source | llm_hypothesis | deterministic."
    )

    # D2439: structural evidence tier (convergence axis) — must survive S4→S6 so
    # retrieval can distinguish "2+ books independently agree" from "1 book asserts".
    # Orthogonal to `provenance` (C29 extraction honesty) above: provenance says
    # WHERE the text came from; is_convergent/origin says HOW MANY sources agree.
    is_convergent: bool = Field(
        default=False,
        description="True if this FB came from a cross-source convergent cluster (>=2 distinct canonical sources)."
    )
    origin: str = Field(
        default="single_source",
        description="Structural evidence tier: convergent | single_source | singleton."
    )

    # ── Source text for verification ──────────────────────────────────────
    source_text: str | None = Field(
        default=None,
        description="Concatenated source paragraph text(s) this FB was extracted from. "
                    "Preserved for verification without re-reading source books."
    )

    # ── Agentic metadata (D2130) ──────────────────────────────────────────
    difficulty_level: DIFFICULTY_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="beginner | intermediate | expert — derived from depth + domain cardinality (config-first, D2410)"
    )
    temporal_scope: TEMPORAL_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="timeless | contemporary | era-specific — is this FB likely to decay?"
    )
    confidence_score: float | None = Field(
        default=None, ge=0.0, le=1.0,
        description="Aggregated verification confidence (BORP + NLI + consensus). Populated by Stage 5."
    )
    prerequisite_fbs: list[str] | None = Field(
        default=None,
        description="FB IDs that should be understood before this one. Dependency graph edges."
    )
    procedural_skill: str | None = Field(
        default=None,
        description="Agent tool/function name this FB enables (e.g., 'frame_price_as_loss_avoidance')."
    )
    contradicts_fbs: list[str] | None = Field(
        default=None,
        description="FB IDs known to conflict with this one. Anti-pattern pairs."
    )
    related_fbs: list[dict] | None = Field(
        default=None,
        description="Related FBs with edge type and similarity score (P1.4 relationship edges)."
    )

    # ── Utilization tracking ──────────────────────────────────────────────
    usage_count: int = Field(default=0, ge=0, description="Times retrieved/used by agents")
    last_retrieved_at: str | None = Field(default=None, description="ISO timestamp of last retrieval")
    feedback_score: float | None = Field(default=None, ge=0.0, le=1.0, description="Aggregated agent feedback (0=useless, 1=essential)")
    feedback_count: int = Field(default=0, ge=0, description="Number of feedback ratings received")
    fb_version: int = Field(default=1, ge=1, description="FB version number (increments on significant update)")

    # ── Provenance (simplified — bloat removed per D2130) ─────────────────
    source_clusters: list[str] = Field(default_factory=list, description="Cluster IDs that formed this FB (hash strings post-D2120)")
    source_books: list[str] = Field(description="Distinct source books")
    # D2376: canonical source identity (SHA-256 author|title, D2176). Emitted by
    # S1.5 clusters and S2 FBs; previously dropped at S4 (0/180 canary FBs kept it).
    # source_diversity/epistemic counting depends on these canonical hashes, NOT
    # filenames (same book, different edition/filename would otherwise inflate).
    source_ids: list[str] = Field(
        default_factory=list,
        description="Canonical source IDs (SHA-256 author|title) for BORP/epistemic counting (D2176)."
    )
    # ── S2 provenance carry-through (F1) ────────────────────────────────────
    # citation/source_authors/source_diversity/primary_source are emitted by S2
    # but were dropped at S4 → silently lost from SQLite/Parquet. Carried now so
    # agents can cite + rank sources by epistemic diversity without re-reading books.
    citation: str | None = Field(
        default=None,
        description="Bibliographic citation string (S2 provenance, e.g. 'Author (Title)')."
    )
    source_authors: list[dict] | None = Field(
        default=None,
        description="Per-source {book, author, title, year} entries (S2 provenance)."
    )
    source_diversity: int | None = Field(
        default=None,
        description="Distinct-source count (S2 epistemic diversity)."
    )
    primary_source: dict | None = Field(
        default=None,
        description="{book, reason} for the earliest/most-canonical source (S2 provenance)."
    )
    source_principle_ids: list[str] = Field(
        default_factory=list,
        description="Principle IDs from Stage 2. Source texts retrieved on-demand, not embedded (D2130: was source_principles)."
    )
    # D2496/BUG-187: fields S4 emitted for years but were absent from the contract
    # (C27 future-tax). Re-added so schema/SQLite/Pydantic stay aligned.
    source_segments: list[str] = Field(
        default_factory=list,
        description="Segment IDs that sourced this FB (D2352/BUG-110 provenance, carried by S4).",
    )
    evidence_passages: list[str] = Field(
        default_factory=list,
        description="Verbatim source passages this FB is grounded in (S5 NLI premise, BUG-181).",
    )
    evidence_passages_shown: list[str] = Field(
        default_factory=list,
        description="Subset of evidence_passages actually shown to the S2 LLM.",
    )
    is_summary: bool = Field(
        default=False,
        description="True if S2 judged the passage a pure restatement (no extractable principle, D2352/BUG-112).",
    )
    classification_errors: list[str] | None = Field(
        default=None,
        description="Label validation errors. None if classification was clean."
    )
    classification_error: str | None = Field(
        default=None,
        description="Singular classification failure reason (D2351), e.g. invalid depth fallback.",
    )
    classification_status: str = Field(
        default="CLEAN",
        description="Classification outcome: CLEAN (canonical match), FALLBACK (synonym mapped), FAILED (quarantined)."
    )
    taxonomy_match_method: str | None = Field(
        default=None,
        description="D2310/D2337/D2485: how the canonical discipline/domain was matched — "
                    "exact | synonym | emerging_real | emerging_unmapped.",
    )
    classify_model: str | None = Field(
        default=None,
        description="Classifier model that labelled this record (D2476, gpt-oss-20b). "
                    "Distinct from gen_model per R5.",
    )

    # ── R1 provenance (D-279) — closed-menu traceability + per-axis label provenance ──
    # menu_hash + *_source are the binding prerequisite for `min_human_share` (F-44):
    # a label without a menu_hash is untraceable, and a label without a *_source tier
    # cannot contribute to the human share. *_source reuses the C29 provenance
    # vocabulary (human_verbatim | llm_extracted_from_source | llm_hypothesis).
    # None until R1 stamps them — the corpus currently has ZERO human-derived labels
    # (D-277), so everything is post-hoc `llm_extracted_from_source` by default.
    content_type_source: PROVENANCE_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="C29 provenance tier for content_type (D-279). human_verbatim | "
                    "llm_extracted_from_source | llm_hypothesis | deterministic (deterministic "
                    "reroute, D-343/BUG-725).",
    )
    discipline_source: PROVENANCE_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="C29 provenance tier for discipline (D-279); may carry the NOT_APPLICABLE "
                    "absence sentinel for deterministically-routed non-principle rows (BUG-725).",
    )
    extraction_type_source: PROVENANCE_LITERAL | None = Field(  # type: ignore[valid-type]
        default=None,
        description="C29 provenance tier for extraction_type (D-279); includes deterministic "
                    "(D2417 form default, BUG-725).",
    )
    menu_hash: str | None = Field(
        default=None,
        description="SHA-256 of the closed menu this FB was classified against (R1/D-279). "
                    "Traceability stamp for `min_human_share` (F-44).",
    )

    @field_validator("domains")
    @classmethod
    def domains_unique_and_sorted(cls, v: list) -> list:
        seen = set()
        unique = []
        for d in v:
            if d not in seen:
                seen.add(d)
                unique.append(d)
        return sorted(unique)

    @field_validator("depth")
    @classmethod
    def depth_consistent_with_labels(cls, v: str, info) -> str:
        """D2130: Warn if depth is inconsistent with domain cardinality.

        Depth hierarchy: universal (≥3 domains) > cross-domain (≥2) > domain (1..N
        adjacent-cluster, bounded by MAX_DOMAINS_PER_FB) > specialized (1 narrow).
        Note: 'domain' deliberately carries NO cardinality warning — a principle
        may span several design-adjacent domains and still be 'domain' (D2393:
        depth is NOT domain count). Discipline is singular so no cardinality
        check is needed there.
        """
        data = info.data
        n_domains = len(data.get("domains", []))
        if v == "specialized" and n_domains > 1:
            import warnings
            warnings.warn(f"FB depth='specialized' but has {n_domains} domains — consider 'domain'")
        if v == "universal" and n_domains < 3:
            import warnings
            warnings.warn(f"FB depth='universal' but only {n_domains} domains — consider 'cross-domain'")
        if v == "cross-domain" and n_domains < 2:
            import warnings
            warnings.warn(f"FB depth='cross-domain' but only {n_domains} domain(s) — consider 'domain'")
        return v


# ═══════════════════════════════════════════════════════════════════════════
# FeedbackRecord — Agent utilization feedback (D2130 self-improvement loop)
# ═══════════════════════════════════════════════════════════════════════════

class FeedbackRecord(BaseModel):
    """Agent feedback on FB utilization quality.

    After an agent retrieves and uses an FB, it (or a human) rates it.
    These ratings accumulate into fb.feedback_score and inform:
      - Retrieval ranking (higher-rated FBs surface first)
      - FB retirement (persistently low-rated FBs get flagged)
      - Pipeline improvement (low-rated FBs signal extraction quality issues)
    """
    fb_id: str = Field(description="FB being rated")
    agent_id: str | None = Field(default=None, description="Agent that used the FB")
    task_id: str | None = Field(default=None, description="Task context for the rating")
    rating: float = Field(ge=0.0, le=1.0, description="0.0=useless, 0.5=adequate, 1.0=essential")
    was_correct: bool | None = Field(default=None, description="Was the FB factually correct for this task?")
    was_actionable: bool | None = Field(default=None, description="Did the FB lead to a concrete action?")
    was_timely: bool | None = Field(default=None, description="Was the FB relevant to the current context?")
    notes: str | None = Field(default=None, description="Free-text feedback for improvement")
    created_at: str = Field(default_factory=lambda: __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat())


# ═══════════════════════════════════════════════════════════════════════════
# Stage 5: Verify — FBs → Verified FBs (Phi-4-mini + BORP)
# ═══════════════════════════════════════════════════════════════════════════

class VerificationResult(BaseModel):
    """Result of a single verification check."""
    check_name: str = Field(description="Name of the check (e.g., 'BORP', 'factual')")
    passed: bool = Field(description="Did the check pass?")
    score: float = Field(description="Score 0.0-1.0", ge=0.0, le=1.0)
    detail: str | None = Field(default=None, description="Explanation of result")


class VerifiedFB(FB):
    """An FB after verification — adds verification results."""
    verification_results: list[VerificationResult] = Field(
        default_factory=list, description="All verification check results"
    )
    status: VERIFICATION_STATUS = Field(  # type: ignore[valid-type]
        default="PENDING",
        description="PASS | FLAG | QUARANTINE | PENDING",
    )
    needs_human_review: bool = Field(
        default=False, description="True if FLAG or QUARANTINE"
    )
    verifier_model: str | None = Field(
        default=None, description="Model that performed verification"
    )
    s5_reason: str | None = Field(
        default=None, description="Typed S5 verdict reason (serving gate)"
    )
    epistemic_status: str | None = Field(
        default=None, description="S5 tier: corroborated|source-supported|cross-source-unverified|speculative"
    )
    verification_method: str | None = Field(
        default=None, description="S5 verification method"
    )
    isor: dict | None = Field(
        default=None, description="Full ISOR scores from S5 (JSON in DB)"
    )
    practicality: str | None = Field(
        default=None, description="D2622 advisory applicability tier: immediately-applicable|context-dependent|abstract"
    )


# ═══════════════════════════════════════════════════════════════════════════
# Stage 6: Commit — SQLite row representation
# ═══════════════════════════════════════════════════════════════════════════

class FBRecord(VerifiedFB):
    """Canonical DB record — VerifiedFB + DB-specific fields."""
    rowid: int | None = Field(default=None, description="SQLite rowid")
    committed_at: str = Field(
        default_factory=lambda: datetime.utcnow().isoformat() + "Z"
    )


# ═══════════════════════════════════════════════════════════════════════════
# Helper: Load taxonomy canonical values for runtime validation
# ═══════════════════════════════════════════════════════════════════════════

def load_taxonomy():
    """Load taxonomy from config/taxonomy.yaml.

    Returns (domains: list[str], disciplines: list[str], domain_to_group: dict).
    """
    from pathlib import Path

    import yaml

    config_path = Path(__file__).resolve().parent.parent / "config" / "taxonomy.yaml"
    with open(config_path, encoding='utf-8') as f:
        taxa = yaml.safe_load(f)

    domains = [d["canonical"] for d in taxa.get("domains", [])]
    disciplines = [d["canonical"] for d in taxa.get("disciplines", [])]
    domain_to_group = {d["canonical"]: d.get("group", "") for d in taxa.get("domains", [])}

    domains.append("emerging")
    disciplines.append("emerging")

    return domains, disciplines, domain_to_group


# Cache at import time
CANONICAL_DOMAINS, CANONICAL_DISCIPLINES, DOMAIN_TO_GROUP = load_taxonomy()


def is_valid_domain(domain: str) -> bool:
    """Check if a domain label is canonical (including 'emerging')."""
    return domain in CANONICAL_DOMAINS


def is_valid_discipline(discipline: str) -> bool:
    """Check if a discipline label is canonical (including 'emerging')."""
    return discipline in CANONICAL_DISCIPLINES


_AXIS_CONTRACT_CACHE: dict | None = None


def _axis_contract() -> dict:
    """Load the label-axis contract from config (C12). Missing config => no exceptions.

    Failing toward STRICTER is deliberate: if the contract cannot be read we must not assume
    a collision is allowed. See `config/eval_integrity.yaml::label_axes`.
    """
    global _AXIS_CONTRACT_CACHE
    if _AXIS_CONTRACT_CACHE is None:
        try:
            import yaml

            path = Path(__file__).resolve().parent.parent / "config" / "eval_integrity.yaml"
            _AXIS_CONTRACT_CACHE = (yaml.safe_load(path.read_text(encoding='utf-8')) or {}).get("label_axes") or {}
        except Exception:  # noqa: BLE001 — a missing/!parsable contract must not become a pass
            _AXIS_CONTRACT_CACHE = {}
    return _AXIS_CONTRACT_CACHE


def _norm_label(value: object) -> str:
    """Normalise a label for cross-vocabulary comparison (case + punctuation insensitive).

    Normalisation is required because the live collision is `research methodology` vs
    `research & methodology` — identical words, different punctuation. An exact-string
    comparison cannot see it.
    """
    import re

    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def parse_domains(value: object) -> list[str]:
    """Parse the `domains` column/sidecar into a clean list of labels.

    WHY THIS IS SHARED (2026-09-17): the column is JSON text (`["graphic design", "web & ui"]`),
    but hand-written parsers in this repo used `strip("[]").replace("'", "")` — which strips
    PYTHON repr quotes, not JSON double quotes. The result was that every domain looked
    non-canonical (17,247 false flags in `audit_taxonomy_disjointness.py` on first run) and any
    comparison that depended on it silently compared garbage. One parser, one behaviour.

    Handles: JSON list, comma-separated text, single/double/unquoted items, None, empty.
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(x).strip() for x in value if str(x).strip()]
    text = str(value).strip()
    if not text or text in ("[]", "null", "None"):
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:  # noqa: BLE001 — fall back to splitting; never raise on a label cell
        pass
    parts = text.strip("[]").split(",")
    return [p.strip().strip('"').strip("'").strip() for p in parts if p.strip().strip('"').strip("'").strip()]


def validate_discipline_domain(discipline: str | None, domains: list[str] | None) -> list[str]:
    """D2620/BUG-197 — discipline<->domain NON-CONTAMINATION guard (fail-closed, strengthened).

    The 61 disciplines and 43 domains are DISJOINT vocabularies. Crossing them — emitting a
    DOMAIN as the singular discipline, or a DISCIPLINE inside the domain set — is a hard
    labelling error that classifiers MUST never emit. Call this on every label write
    (S4, relabel harness, P5 review, merge, anchor review) and fail closed on a non-empty
    result.

    STRENGTHENED 2026-09-17. The original version validated MEMBERSHIP, not DISJOINTNESS: it
    only fired when a label was missing from its own vocabulary, so a label that existed in
    BOTH passed clean. The docstring above asserted disjointness that nothing verified — and
    the assertion was false (`research methodology` was a canonical discipline while
    `research & methodology` was a canonical domain, together on 909 live rows). Now:
      * names are compared NORMALISED, so punctuation/case cannot hide a collision;
      * every collision must be DECLARED in `config/eval_integrity.yaml::label_axes`
        (`shared_labels` for documented catch-alls, `known_collisions` for recorded debt);
      * an UNDECLARED collision is a hard error.

    SPLIT 2026-09-19 (D273b / G18). This is the ROW-LEVEL guard: it fails closed ONLY on
    genuinely illegal labels (domain-as-discipline, discipline-as-domain, non-canonical, and
    UNDECLARED axis collisions). A DECLARED collision (D-271a) is a ruling, not an error, so it
    no longer produces a flag here — reported instead, never rejected, by
    `lint_discipline_domain_vocabulary()`. This makes `validate_discipline_domain('research
    methodology', <anything>)` empty (the D-271a legal label can be written again).

    Flag forms (empty list = clean):
      - "domain-as-discipline: '<x>'"
      - "discipline-as-domain: '<x>'"
      - "non-canonical-discipline: '<x>'"
      - "non-canonical-domain: '<x>'"
      - "undeclared-axis-collision: discipline '<a>' collides with domain '<b>'"

    Declared collisions and shared catch-alls are reported by the lint companion, not here.
    """
    flags: list[str] = []
    contract = _axis_contract()
    shared = {_norm_label(x) for x in (contract.get("shared_labels") or [])}
    declared = [
        (_norm_label(c.get("discipline")), _norm_label(c.get("domain")))
        for c in (contract.get("known_collisions") or [])
    ]
    dom_norm = {_norm_label(d): d for d in CANONICAL_DOMAINS}
    disc_norm = {_norm_label(d): d for d in CANONICAL_DISCIPLINES}

    if discipline and discipline not in CANONICAL_DISCIPLINES:
        if discipline in CANONICAL_DOMAINS:
            flags.append(f"domain-as-discipline: '{discipline}'")
        else:
            flags.append(f"non-canonical-discipline: '{discipline}'")
    for dom in domains or []:
        if dom not in CANONICAL_DOMAINS:
            if dom in CANONICAL_DISCIPLINES:
                flags.append(f"discipline-as-domain: '{dom}'")
            else:
                flags.append(f"non-canonical-domain: '{dom}'")

    # Collision pass: a label that is CANONICAL FOR ITS OWN AXIS but is also a member of the
    # other axis. Labels that fail the membership check above are skipped here so one error is
    # reported once, with the most specific flag.
    key = _norm_label(discipline)
    if discipline and discipline in CANONICAL_DISCIPLINES and key not in shared and key in dom_norm:
        other = dom_norm[key]
        if not any(key == a and _norm_label(other) == b for a, b in declared):
            flags.append(f"undeclared-axis-collision: discipline '{discipline}'"
                         f" collides with domain '{other}'")
    for dom in domains or []:
        key = _norm_label(dom)
        if dom in CANONICAL_DOMAINS and key not in shared and key in disc_norm:
            other = disc_norm[key]
            if not any(_norm_label(other) == a and key == b for a, b in declared):
                flags.append(f"undeclared-axis-collision: discipline '{other}' collides with"
                             f" domain '{dom}'")
    seen: set[str] = set()
    unique: list[str] = []
    for flag in flags:
        if flag not in seen:
            seen.add(flag)
            unique.append(flag)
    return unique


def lint_discipline_domain_vocabulary(
    discipline: str | None = None,
    domains: list[str] | None = None,
) -> list[str]:
    """Vocabulary lint (D273b / G18): report DECLARED collisions WITHOUT rejecting.

    The split companion to `validate_discipline_domain()`. The row guard fails closed
    only on genuinely illegal labels; a DECLARED collision (D-271a) is a ruling and
    therefore LEGAL — but it should still be REPORTED so the config-hygiene signal is
    not lost. This returns the declared-collision flags for a given label; it is NEVER
    wired to a fail-closed call site.
    """
    flags: list[str] = []
    contract = _axis_contract()
    shared = {_norm_label(x) for x in (contract.get("shared_labels") or [])}
    declared = [
        (_norm_label(c.get("discipline")), _norm_label(c.get("domain")))
        for c in (contract.get("known_collisions") or [])
    ]
    declared_note = {}
    for _c in (contract.get("known_collisions") or []):
        _txt = str(_c.get("decision") or "").strip() or "declared in config/eval_integrity.yaml"
        _short = _txt.split(".")[0].split(" \u2014 ")[0].strip()
        declared_note[(_norm_label(_c.get("discipline")), _norm_label(_c.get("domain")))] = _short
    dom_norm = {_norm_label(d): d for d in CANONICAL_DOMAINS}
    disc_norm = {_norm_label(d): d for d in CANONICAL_DISCIPLINES}

    key = _norm_label(discipline)
    if discipline and discipline in CANONICAL_DISCIPLINES and key not in shared and key in dom_norm:
        other = dom_norm[key]
        if any(key == a and _norm_label(other) == b for a, b in declared):
            flags.append(f"DECLARED: declared-axis-collision: discipline '{discipline}' vs domain"
                         f" '{other}' ({declared_note.get((key, _norm_label(other)), 'declared debt')})")
    for dom in domains or []:
        key = _norm_label(dom)
        if dom in CANONICAL_DOMAINS and key not in shared and key in disc_norm:
            other = disc_norm[key]
            if any(_norm_label(other) == a and key == b for a, b in declared):
                flags.append(f"DECLARED: declared-axis-collision: discipline '{other}' vs domain"
                             f" '{dom}' ({declared_note.get((_norm_label(other), key), 'declared debt')})")
    seen: set[str] = set()
    unique: list[str] = []
    for flag in flags:
        if flag not in seen:
            seen.add(flag)
            unique.append(flag)
    return unique


# ═══════════════════════════════════════════════════════════════════════════
# D2616 Phase 0 — runtime content_type / depth boundary (BUG-148 + C6).
# The Pydantic models above were documentation-only (never instantiated at
# runtime — forensic finding C6). This function is the actual runtime guard:
# it validates the two S4 semantic axes against the config ontology and is
# wired into S6 commit (stage6_commit.insert_fb) to fail-closed on invalid
# labels instead of silently persisting a hallucinated enum. C12: enums come
# from pipeline.content_types (config-driven), never re-declared here.
# ═══════════════════════════════════════════════════════════════════════════

def validate_fb_content_type(content_type: str | None) -> str | None:
    """Return the content_type if valid (or empty), else None (invalid).

    Valid values are the 5 roles + 2 dispositions (principle, process_template,
    process_instance, tool_instruction, growth_edge, noise_drop, quarantine)
    sourced from config/content_types.yaml via pipeline.content_types (C12).
    An empty/None content_type is tolerated here (upstream may still be pre-
    classification); the caller decides whether empty is acceptable.
    """
    if content_type is None:
        return None
    ct = (content_type or "").strip()
    if ct == "":
        return ""
    from pipeline.content_types import CONTENT_TYPES_ALL
    if ct not in CONTENT_TYPES_ALL:
        return None
    return ct


def validate_fb_depth(depth: str | None) -> str | None:
    """Return the depth if valid (or empty), else None (invalid)."""
    if depth is None:
        return None
    d = (depth or "").strip()
    if d == "":
        return ""
    if d not in get_args(DEPTH_LITERAL):
        return None
    return d


# ═══════════════════════════════════════════════════════════════════════════
# Synonym Index — built from taxonomy.yaml raw aliases + synonym_map.yaml
# Used by stage4 to match LLM labels to canonical labels before falling back
# to "emerging". Reduces data loss and provides richer raw label accumulation.
# ═══════════════════════════════════════════════════════════════════════════

_SYNONYM_INDEX = None  # Lazy-built cache (flat, backward compat)
_SYNONYM_INDEX_BY_KIND: dict[str, dict[str, str]] = {}

_COMPOUND_SPLIT_RE = re.compile(r"\s*(?:&|\band\b)\s*", re.IGNORECASE)

# D2515/BUG-212: NFKC does NOT collapse dash/hyphen variants (U+2010/U+2011/U+2013
# stay non-ASCII). Canonical labels use ASCII hyphen-minus (U+002D), so fold every
# hyphen-like dash to it before comparing. This is what actually makes
# "human‑computer interaction" (U+2011) ≡ "human–computer interaction" (U+2013) ≡
# "human-computer interaction" (U+002D).
_DASH_FOLD = str.maketrans({
    "\u2010": "-",  # HYPHEN
    "\u2011": "-",  # NON-BREAKING HYPHEN
    "\u2012": "-",  # FIGURE DASH
    "\u2013": "-",  # EN DASH
    "\u2014": "-",  # EM DASH
    "\u2015": "-",  # HORIZONTAL BAR
    "\u2212": "-",  # MINUS SIGN
})


def normalize_label(s: str) -> str:
    """NFKC-fold → dash-fold → strip → lowercase a taxonomy label.

    D2515/BUG-212 (Drift G): NFKC collapses most compatibility variants, then
    `_DASH_FOLD` collapses every hyphen-like dash to ASCII U+002D so
    "human‑computer interaction" (U+2011) and "human–computer interaction"
    (U+2013) both resolve to the canonical "human-computer interaction"
    (U+002D), and "e‑commerce" (U+2011) resolves like "e-commerce". Without it
    the same label accumulates as N separate taxonomy_counts rows and never
    matches. Idempotent and pure — safe for keys and query labels alike.
    """
    return unicodedata.normalize("NFKC", s or "").translate(_DASH_FOLD).strip().lower()


def split_compound(label: str) -> list[str]:
    """Split a compound domain label into its components.

    D2515: "marketing & advertising" / "marketing and branding" are
    co-occurrence artifacts (one FB spanning two domains), NOT clean categories.
    They decompose into their constituent canonicals rather than being promoted
    as a new canonical. Non-compound labels return a single-element list.
    """
    parts = [p.strip() for p in _COMPOUND_SPLIT_RE.split(label or "") if p.strip()]
    return parts if len(parts) > 1 else [label or ""]


def _build_synonym_index(kind: str | None = None) -> dict[str, str]:
    """Build {synonym_lower: canonical} lookup from taxonomy + synonym_map.

    Args:
        kind: "domain", "discipline", or None for the flat combined index.
            When kind is given, only entries whose canonical belongs to that
            kind's canonical list are included — this resolves collisions where
            the same raw label (e.g. "robotics", "cloud computing") exists in
            both disciplines and domains and the flat index would resolve to
            the wrong kind (D2133).

    Returns:
        dict[str, str]: lowercase raw label → canonical label.
    """
    from pathlib import Path

    import yaml

    config_root = Path(__file__).resolve().parent.parent / "config"
    lookup = {}

    # Constrain canonicals to the requested kind when provided
    valid_canonicals: set[str] | None = None
    if kind == "domain":
        valid_canonicals = {normalize_label(c) for c in CANONICAL_DOMAINS}
    elif kind == "discipline":
        valid_canonicals = {normalize_label(c) for c in CANONICAL_DISCIPLINES}

    def _accept(canonical: str) -> bool:
        return valid_canonicals is None or normalize_label(canonical) in valid_canonicals

    # D2422/BUG-200: prevent cross-kind SOURCE-alias pollution. A raw alias whose
    # lowercase form is a canonical of the OPPOSITE kind must NOT register in this
    # kind's index — otherwise match_to_canonical() silently COERCES a discipline
    # label into a domain canonical (e.g. 'typography' → 'graphic design') instead
    # of returning None → "emerging". The flat index (kind=None) stays combined and
    # is verified downstream in match_to_canonical()/map_to_canonical_with_fallback().
    forbidden_keys: set[str] = set()
    if kind == "domain":
        forbidden_keys = {normalize_label(c) for c in CANONICAL_DISCIPLINES}
    elif kind == "discipline":
        forbidden_keys = {normalize_label(c) for c in CANONICAL_DOMAINS}

    # 1. Taxonomy raw aliases (both domains and disciplines)
    tax_path = config_root / "taxonomy.yaml"
    if tax_path.exists():
        with open(tax_path, encoding='utf-8') as f:
            taxa = yaml.safe_load(f)
        for entry in taxa.get("domains", []) + taxa.get("disciplines", []):
            canonical = entry["canonical"].strip()
            if not _accept(canonical):
                continue
            lookup[normalize_label(canonical)] = canonical
            for raw in entry.get("raw", []):
                raw_clean = raw.strip()
                if raw_clean and normalize_label(raw_clean) not in forbidden_keys:
                    lookup[normalize_label(raw_clean)] = canonical

    # 2. Synonym_map.yaml (domain synonyms, keywords, patterns)
    syn_path = config_root / "synonym_map.yaml"
    if syn_path.exists():
        with open(syn_path, encoding='utf-8') as f:
            syn_map = yaml.safe_load(f)
        for _key, entry in syn_map.get("synonyms", {}).items():
            canonical = entry.get("canonical", "").strip()
            # D2394: synonym_map.yaml is DOMAIN-only. Apply the same kind filter as
            # step 1 so domain synonyms never pollute the discipline index (and vice
            # versa). Previously this step ran unfiltered, so "organizational
            # psychology" / "leadership" / "team dynamics" (all domain synonyms) were
            # written into the DISCIPLINE index → wrong-kind canonical (D2133 regression).
            if not canonical or not _accept(canonical):
                continue
            lookup[normalize_label(canonical)] = canonical
            for syn in entry.get("synonyms", []):
                syn_clean = syn.strip()
                if syn_clean and normalize_label(syn_clean) not in forbidden_keys:
                    lookup[normalize_label(syn_clean)] = canonical
            # keywords are also useful for matching
            for kw in entry.get("keywords", []):
                kw_clean = kw.strip()
                if kw_clean and normalize_label(kw_clean) not in lookup and normalize_label(kw_clean) not in forbidden_keys:
                    lookup[normalize_label(kw_clean)] = canonical

    # 3. alias_map.yaml layer RETIRED (D-2814, 2026-10-09): the definition-anchored
    #    closed menu (stage4.definition_anchored_menu_enabled: true) constrains the
    #    classifier to verbatim canonical labels, so the 999-rule raw→canonical
    #    compensating control (D2566) is redundant on the S4 classify path and is
    #    removed here (shrink-then-remove, C1). The post-S4 fix scripts
    #    (remap_emerging.py / apply_enrichment.py) still read alias_map.yaml directly
    #    for the legacy free-gen checkpoint until the D-2727 rerun re-classifies it.

    # 4. same_axis_fallthrough (D-2814/BUG-630): curated same-axis homes. A raw label
    # canonical on the OPPOSITE axis but with a ratified home on THIS axis (e.g. 'marketing'
    # → domain 'marketing & communications') is a DECLARED homonym, not pollution. Overlay
    # LAST so it wins over the forbidden_keys filter above; kind-constrained only (the flat
    # index stays combined and is verified downstream).
    if kind is not None:
        from pipeline.pipeline_paths import S4_SAME_AXIS_FALLTHROUGH  # noqa: PLC0415
        for raw, home in (S4_SAME_AXIS_FALLTHROUGH.get(kind, {}) or {}).items():
            lookup[normalize_label(raw)] = str(home).strip()

    return lookup


def get_synonym_index(kind: str | None = None) -> dict[str, str]:
    """Return the cached synonym → canonical lookup dict.

    Args:
        kind: "domain" or "discipline" for a kind-constrained index
            (D2133: resolves cross-kind collisions), or None for the flat
            combined index (backward compatible).

    Returns:
        dict[str, str]: lowercase raw label → canonical label.
    """
    global _SYNONYM_INDEX
    if kind is not None:
        if kind not in _SYNONYM_INDEX_BY_KIND:
            _SYNONYM_INDEX_BY_KIND[kind] = _build_synonym_index(kind)
        return _SYNONYM_INDEX_BY_KIND[kind]
    if _SYNONYM_INDEX is None:
        _SYNONYM_INDEX = _build_synonym_index(None)
    return _SYNONYM_INDEX


def match_to_canonical(label: str, kind: str = "domain") -> str | None:
    """Try to match a label to a canonical taxonomy label via synonyms.

    Args:
        label: The label string from the LLM (e.g., "Visual Communication")
        kind: "domain" or "discipline" — constrains which canonical list to check against

    Returns:
        Canonical label string if matched, None otherwise.
    """
    if not label or not label.strip():
        return None

    label_lower = normalize_label(label)
    canonical_list = CANONICAL_DOMAINS if kind == "domain" else CANONICAL_DISCIPLINES

    # BUG-200/D2422: a label that is canonical on the OPPOSITE axis must never
    # resolve on this axis — prevents silent cross-kind coercion via the flat
    # index/synonym_map (e.g. 'software engineering' → 'engineering practice').
    opposite = CANONICAL_DISCIPLINES if kind == "domain" else CANONICAL_DOMAINS
    if label_lower in {normalize_label(c) for c in opposite}:
        # D-2814/BUG-630: the opposite-axis guard is LOAD-BEARING but must retry a
        # declared SAME-axis home before abstaining (mirrors map_to_canonical_with_fallback).
        # 'marketing' (a discipline canonical) is also a declared DOMAIN alias for
        # 'marketing & communications' — the curated home resolves, never coerces.
        from pipeline.pipeline_paths import S4_SAME_AXIS_FALLTHROUGH  # noqa: PLC0415
        home = (S4_SAME_AXIS_FALLTHROUGH.get(kind, {}) or {}).get(label_lower)
        if home:
            for c in canonical_list:
                if normalize_label(c) == normalize_label(home):
                    return c
        return None

    # 1. Direct canonical match (case-insensitive)
    for c in canonical_list:
        if label_lower == normalize_label(c):
            return c

    # 2. Synonym index lookup — kind-aware first (D2133: resolves cross-kind
    #    collisions like "robotics" → discipline vs domain), flat as fallback.
    synonym_index = get_synonym_index(kind)
    matched = synonym_index.get(label_lower)
    if matched:
        # Kind-constrained index guarantees the canonical belongs to this kind
        return matched

    synonym_index_flat = get_synonym_index(None)
    matched = synonym_index_flat.get(label_lower)
    if matched:
        # Verify matched canonical is in the right list
        matched_lower = normalize_label(matched)
        for c in canonical_list:
            if matched_lower == normalize_label(c):
                return c
        # Matched a canonical from the wrong list (e.g., matched a domain
        # when looking for a discipline). Don't return it; let caller fall back.
        return None

    return None


def match_domains_to_canonical(labels: list[str]) -> list[str]:
    """Match a list of domain labels to canonical via synonyms.

    Returns list of canonical labels. Unmatched labels are omitted.

    D2515: compound labels ("marketing & advertising", "marketing and branding")
    are decomposed into their constituent canonicals (a single FB can legitimately
    span two domains) rather than left unmatched → "emerging".
    """
    results = []
    for label in labels:
        matched = match_to_canonical(label, kind="domain")
        if matched:
            results.append(matched)
            continue
        parts = split_compound(label)
        if len(parts) > 1:
            for part in parts:
                m = match_to_canonical(part, kind="domain")
                if m:
                    results.append(m)
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for r in results:
        if r not in seen:
            seen.add(r)
            unique.append(r)
    return unique


# ═══════════════════════════════════════════════════════════════════════════
# Golden set schema + validator (D2206)
# ────────────────────────────────────────────────────────────────────────────
# Formalizes config/golden/stage2_fewshot_convergent.yaml. D2206: expected_fb
# is FB | list[FB] — 1:N extraction is a documented pipeline capability
# (meta.expected_coverage: one_to_n_extraction). validate_golden_set() turns
# the golden-set invariants from the D2206 cross-examination into executable
# spec: meta counts, route/should_extract consistency, verbatim evidence.
# ═══════════════════════════════════════════════════════════════════════════

class GoldenFB(BaseModel):
    """One Foundation Block as represented in a golden few-shot example.

    Lenient by design: negatives use route NULL with empty fields, and early
    positives (CONV-001..007) omit optional properties. Literal route makes
    route/should_extract contradictions structurally catchable.
    """
    is_summary: bool = False
    route: Literal["FB", "NULL"] = "FB"
    name: str = ""
    definition: str = ""
    mechanism: str = ""
    boundary: str = ""
    consequence: str = ""
    extraction_type: str = ""  # D2231: causal_mechanism, descriptive_model, normative_heuristic, empirical_pattern
    evidence_passages: list[str] = Field(default_factory=list)
    depth: str = ""
    evidence: str = ""
    jargon: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    application: str = ""
    elaboration: str = ""
    prerequisite_fbs: list[str] = Field(default_factory=list)
    contradicts_fbs: list[str] = Field(default_factory=list)
    related_fbs: list[str] = Field(default_factory=list)
    procedural_skill: str = ""
    failure_mode: str = ""


class GoldenExample(BaseModel):
    """One golden few-shot example (D2206: 1:N via list expected_fb)."""
    id: str
    domain: str
    discipline: str | None = None
    source_books: list[str] = Field(default_factory=list)
    cluster_segments: list[dict] = Field(default_factory=list)
    is_convergent: bool = False
    should_extract: bool = False
    expected_fb: GoldenFB | list[GoldenFB]
    rationale: str = ""


def validate_golden_set(path: str) -> list[str]:
    """Validate a golden-set YAML against semantic invariants (D2206).

    Checks:
      1. meta counts match actual should_extract/negative counts
      2. route/should_extract consistency (route FB ⇔ should_extract true)
      3. evidence_passages are whitespace-normalized verbatim substrings of
         some cluster segment (no elision, no abbreviation, no fabrication)
      4. 1:N expected_fb lists must all be route FB

    Args:
        path: Path to golden set YAML.

    Returns:
        List of violation strings. Empty list == valid.
    """
    import re

    import yaml

    with open(path, encoding='utf-8') as f:
        doc = yaml.safe_load(f)

    violations: list[str] = []
    meta = doc.get("meta", {})
    examples = doc.get("examples", [])

    def norm(s: str) -> str:
        return re.sub(r"[\s\-–—]+", " ", str(s)).lower().strip()

    # 1. Meta counts
    actual_pos = sum(1 for e in examples if e.get("should_extract"))
    actual_neg = len(examples) - actual_pos
    if meta.get("convergent_positives") != actual_pos:
        violations.append(
            f"meta.convergent_positives={meta.get('convergent_positives')} != actual {actual_pos}"
        )
    if meta.get("hard_negatives") != actual_neg:
        violations.append(
            f"meta.hard_negatives={meta.get('hard_negatives')} != actual {actual_neg}"
        )
    if meta.get("total_examples") != len(examples):
        violations.append(
            f"meta.total_examples={meta.get('total_examples')} != actual {len(examples)}"
        )

    # 2-4. Per-example invariants
    for ex in examples:
        eid = ex.get("id", "?")
        should = bool(ex.get("should_extract"))
        fb = ex.get("expected_fb", {})
        fbs: list[dict] = fb if isinstance(fb, list) else [fb]
        for fb_item in fbs:
            route = str(fb_item.get("route", "")).strip().upper()
            if should and route != "FB":
                violations.append(f"{eid}: should_extract=true but route={route!r}")
            if not should and route != "NULL":
                violations.append(f"{eid}: should_extract=false but route={route!r}")
        if isinstance(fb, list) and len(fbs) > 1:
            for fb_item in fbs:
                if str(fb_item.get("route", "")).strip().upper() != "FB":
                    violations.append(f"{eid}: 1:N expected_fb item route != FB")

        # 3. Verbatim evidence (only meaningful for positives with segments)
        if not should:
            continue
        segment_texts = [norm(c.get("text", "")) for c in ex.get("cluster_segments", [])]
        for fb_item in fbs:
            for p in fb_item.get("evidence_passages", []) or []:
                np_ = norm(p)
                if np_ and not any(np_ in st for st in segment_texts):
                    violations.append(f"{eid}: evidence_passage not verbatim: {p[:70]!r}")

    return violations
