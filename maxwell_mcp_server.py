#!/usr/bin/env python3
"""
maxwell_mcp_server.py — Maxwell OS MCP Knowledge Server
=========================================================
Authority: D2205 P2 (2026-08-06 RAG Architecture Roadmap)
Protocol: MCP (Model Context Protocol) — Anthropic 2024
Constitution: C25 (Agent-Agnostic, MCP exposure), C3 (sovereign),
              C1 ($0 marginal cost), C12 (no hardcoding)

Exposes Maxwell's FB knowledge store via MCP with 5 tools:
  1. query_knowledge — Hybrid + graph-aware + agentic search
  2. get_fb_detail — Full FB with evidence, contradictions, prerequisites
  3. get_fb_reliability — Execution history and trust metrics
  4. delegate_local — File-grounded local model delegation (BUG-063)
  5. recall_research — The retrievable evidence class (D-3349/T-344)

Usage:
    # Direct mode (stdio transport for MCP clients):
    python3 maxwell_mcp_server.py

    # Register with Claude Desktop:
    # { "mcpServers": { "maxwell": {
    #     "command": "python3",
    #     "args": ["maxwell_mcp_server.py"]
    # }}}

    # Test connectivity:
    python3 maxwell_mcp_server.py --test
"""

from __future__ import annotations

import asyncio
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

# Maxwell internal
sys.path.insert(0, str(Path(__file__).resolve().parent))
PROJECT_ROOT: Path = Path(__file__).resolve().parent  # BUG-220-MCP: containment root for delegate_local file guard
# MCP SDK
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from pipeline.corroboration import (
    corroboration_tuple,  # D-2993/T-107: the graded measure's ONE home (BUG-767)
)
from pipeline.feedback import feedback_wire, get_fb_feedback_stats
from pipeline.mcp2_boundary import (  # D-3645/T-479: the MCP 2.0 boundary, config-first, never re-typed here
    adopt_mechanics,
    protocol_version,
    refuse_cloud_surface,
    reject_surface,
    transports,
)
from pipeline.ollama_embed import (
    EmbeddingQuarantineError,  # D2196: engine-down raises this — the T-344 door catches-and-declares (semantic absent), never errors
)
from pipeline.omlx_delegate import (
    delegate_omlx,  # BUG-063: file-grounded local delegation (C25)
)
from pipeline.pipeline_paths import (
    CANONICAL_RUN,
    DB_PATH,
    EMBED_MODEL,
    MCP_DELEGATE_ALLOW_ABSOLUTE_PATHS,
    MCP_DELEGATE_ALLOWED_MODELS,
    MCP_DELEGATE_MAX_FILES,
    MCP_DELEGATE_MAX_SYSTEM_CHARS,
    RELEVANCE_ABSTENTION_FLOOR,  # BUG-1348/D-3273: the declared absence of a relevance floor
    RELEVANCE_ABSTENTION_REASON,
    RELEVANCE_ABSTENTION_RECEIPT,
)
from pipeline.rerank import (
    RERANK_MODEL,  # D-3273: a measurement names its instrument (the logit's model)
)
from pipeline.retrieve import (  # D-2980: the DISPATCHER, not the superseded RRF leg (D-2723/D-2724: vector+rerank
    # 0.900 recall vs hybrid-RRF 0.867). Declared in config/serving_call_sites.yaml.
    EvidencePack,
    agentic_search,
    graph_aware_search,
    relevance_of,
    search,
)
from pipeline.sqlite_vec_loader import (
    load_sqlite_vec,  # BUG-1346: the shared sqlite-vec loader (D-2915) — the door's connection must LOAD it or its hybrid is lexical
)
from pipeline.stamp import (
    get_git_commit,  # R14: stamp the recall payload with the commit it was ranked from
)
from scripts.research_recall import (  # T-344: the THIN binding to the retrievable evidence class (ONE door: `rank` — the scoring stays in the module)
    declared,
    rank,
    rows_from_ledgers,
)

#: D-3645/T-479: the MCP 2.0 protocol version this door declares — from config (never hardcoded, C12).
#: A client that cannot speak this spec must not be served by a surface that silently predates it (BUG-1753).
MCP_PROTOCOL_VERSION: str = protocol_version()
#: The ADAPT protocol mechanics behind C25 and the REJECT cloud surface (C1/C3/C22), both from config.
MCP_ADOPT_MECHANICS: tuple[str, ...] = tuple(adopt_mechanics())
MCP_REJECT_SURFACE: tuple[str, ...] = tuple(reject_surface())
MCP_TRANSPORTS: tuple[str, ...] = tuple(transports())


# ── Helpers ────────────────────────────────────────────────────────────

def _get_readonly_conn() -> sqlite3.Connection:
    """Get crash-safe readonly connection to Maxwell DB."""
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Maxwell DB not found: {DB_PATH}\n"
            f"Run the pipeline first: just smoke"
        )
    conn: sqlite3.Connection = sqlite3.connect(
        f"file:{DB_PATH}?mode=ro", uri=True
    )
    conn.row_factory = sqlite3.Row
    #: BUG-1346 (measured 2026-11-07): this connection is opened HERE, so it does not inherit the loader
    #: `pipeline/retrieve.py::connect` performs. Without this line the vec0 module is absent from the
    #: connection, `search_vector`'s `definition_embedding MATCH` raises "no such module: vec0", the raise is
    #: swallowed by its own `except Exception: pass`, and the door answers from FTS while the payload still
    #: says `graph_aware: true`. 7,649 x 512-d vectors sat unconsulted behind every agent-facing query.
    #: The fallback is C23-correct; the SILENCE was the defect (C16/D-3273), so it is now SAID — on stderr,
    #: because stdout is this server's JSON-RPC channel and a warning written there corrupts the stream.
    _vec = load_sqlite_vec(conn)
    if not _vec.loaded:
        print(f"  ⚠️  vector leg disabled ({_vec.method}): {_vec.error} — FTS only (C23)", file=sys.stderr)
    return conn


def _fb_to_dict(row: sqlite3.Row | dict) -> dict:
    """Convert DB row to clean dict, stripping internal fields."""
    if isinstance(row, dict):
        d = dict(row)
    else:
        d = dict(row)
    for k in list(d.keys()):
        if k.startswith("_"):
            del d[k]
    return d


# ── Tools ──────────────────────────────────────────────────────────────

async def _tool_query_knowledge(args: dict) -> list[TextContent]:
    """Search Maxwell's knowledge graph for Foundation Blocks."""
    query: str = str(args.get("query", ""))
    domain: str | None = args.get("domain")
    depth: str | None = args.get("depth")
    macro: str | None = args.get("macro")
    graph_aware: bool = bool(args.get("graph_aware", True))
    agentic: bool = bool(args.get("agentic", False))
    limit: int = min(int(args.get("limit", 10)), 50)

    conn: sqlite3.Connection = _get_readonly_conn()
    try:
        if agentic:
            pack: EvidencePack = agentic_search(
                conn, query, limit=limit, domain=domain, depth=depth, macro=macro,
                graph_aware=graph_aware,
            )
            results: list[dict] = pack.fbs
            agentic_meta: dict = {
                "iterations": pack.iterations,
                "exhausted": pack.exhausted,
                "total_fbs_found": pack.total_fbs_found,
            }
        elif graph_aware:
            results = graph_aware_search(
                conn, query, limit=limit, domain=domain, depth=depth, macro=macro,
            )
            agentic_meta = {}
        else:
            # D-2980: the DISPATCHER, not the superseded RRF leg (D-2723/D-2724: vector+rerank
            # 0.900 recall vs hybrid-RRF 0.867). Declared in config/serving_call_sites.yaml.
            results = search(
                conn, query, limit=limit, domain=domain, depth=depth, macro=macro,
            )
            agentic_meta = {}

        output: list[dict] = []
        for i, fb in enumerate(results[:limit]):
            entry: dict = {
                "rank": i + 1,
                "fb_id": fb.get("fb_id", fb.get("id", "")),
                "name": fb.get("name", ""),
                "definition": str(fb.get("definition", ""))[:500],
                "domains": fb.get("domains", ""),
                "depth": fb.get("depth", ""),
                "discipline": fb.get("discipline", ""),
                "discipline_macro": fb.get("discipline_macro") or "emerging",
                # D-2993/T-107: a fabricated 0.0 that every register called defective is GONE from the payload; the
                # GRADED measure (sources x convergent x independence, one home pipeline/corroboration.py) takes its
                # place, and the feedback signal publishes its absence EXPLICITLY rather than as a bare null.
                "corroboration": corroboration_tuple(fb),
                "feedback": feedback_wire(fb),
                "confidence_score": fb.get("confidence_score"),
                # BUG-1348/D-3273: WHAT WAS MEASURED about this row's relation to the query, beside the
                # leg that measured it. Before this field the payload published ONLY `confidence_score`
                # — a label-confidence that is NULL on 1,049 of 7,649 rows and is not a relevance measure
                # at all — so a caller had no field in which to find how close the query came, and an
                # unanswered query was indistinguishable from an answered one.
                "relevance": relevance_of(fb),
            }
            if graph_aware and "_graph" in fb:
                g = fb["_graph"]
                if g.get("contradicts"):
                    entry["contradicted_by"] = g["contradicts"]
                if g.get("prerequisites"):
                    entry["prerequisites"] = g["prerequisites"]
                if g.get("related"):
                    entry["related"] = [
                        r.get("fb_id") if isinstance(r, dict) else str(r)
                        for r in g["related"][:5]
                    ]
                entry["is_seed"] = fb.get("_is_seed", False)
            output.append(entry)

        response: dict = {
            "query": query,
            "total_results": len(output),
            "graph_aware": graph_aware,
            "agentic": agentic,
            #: BUG-1348/D-3273: a verdict names its instrument, and an ABSENCE names what it measured.
            #: `abstention.available` is derived from the declared floor, never asserted: the day a floor
            #: is measured the flag flips with it, and until then the door says so instead of letting a
            #: caller infer a confidence from a row's presence.
            "relevance_instrument": {
                "legs": sorted({str(entry["relevance"]["leg"]) for entry in output}),
                "scored_rows": sum(1 for entry in output if entry["relevance"]["scored"]),
                "rerank_model": RERANK_MODEL,
                "embed_model": EMBED_MODEL,
                "direction": {
                    "rerank_logit": "higher is more relevant — cross-encoder logit, per (query, row)",
                    "vector_distance": "lower is closer — sqlite-vec distance on the stored embedding",
                },
                "abstention": {
                    "available": RELEVANCE_ABSTENTION_FLOOR is not None,
                    "floor": RELEVANCE_ABSTENTION_FLOOR,
                    "reason": RELEVANCE_ABSTENTION_REASON,
                    "receipt": RELEVANCE_ABSTENTION_RECEIPT,
                },
            },
            "results": output,
        }
        if agentic_meta:
            response["agentic_meta"] = agentic_meta

        # D-3557: THE DEPLOYMENT IS RECORDED, and it is `output` that is recorded. The import is
        # DEFERRED to this line: this module imports AFTER `sys.path.insert` (so every top-level import
        # here is an E402), and the house rule is that the SEAM moves rather than the rule (C12).
        # `results` is the pre-`limit` rerank pool (RERANK_POOL_WIDTH wide), so a ledger fed from it
        # would count rows
        # the caller never saw and overstate every surface's reach - the BUG-1353/D-3273 defect one
        # field over, where a measure reports what was AVAILABLE as what was SERVED. `mode` names the
        # branch, because "graph_aware" and "agentic" retrieve differently and a count that cannot be
        # split by mode is a count of three different instruments added together.
        from pipeline.serving_events import record_served

        record_served(
            "mcp.query_knowledge",
            [entry["fb_id"] for entry in output],
            query=query,
            mode="agentic" if agentic else ("graph_aware" if graph_aware else "dispatcher"),
            returned=len(output),
        )

        return [TextContent(type="text", text=json.dumps(response, indent=2, default=str))]
    finally:
        conn.close()


async def _tool_get_fb_detail(args: dict) -> list[TextContent]:
    """Get complete details for a specific Foundation Block."""
    fb_id: str = str(args.get("fb_id", ""))
    include_evidence: bool = bool(args.get("include_evidence", True))
    include_graph: bool = bool(args.get("include_graph", True))

    conn: sqlite3.Connection = _get_readonly_conn()
    try:
        row = conn.execute(
            "SELECT * FROM fbs WHERE fb_id = ? AND pipeline_run_id = ?",
            (fb_id, CANONICAL_RUN),
        ).fetchone()
        if not row:
            return [TextContent(type="text", text=json.dumps({"error": f"FB not found: {fb_id}"}))]

        fb: dict = _fb_to_dict(row)
        output: dict[str, Any] = {
            "fb_id": fb.get("fb_id"),
            "name": fb.get("name"),
            "definition": fb.get("definition"),
            "domains": fb.get("domains"),
            "discipline_macro": fb.get("discipline_macro") or "emerging",
            "discipline": fb.get("discipline"),
            "depth": fb.get("depth"),
            "status": fb.get("status"),
            "classification_status": fb.get("classification_status"),
            # D-2993/T-107: the RETIRED scalar is gone from the wire; the GRADED measure takes its place (one home:
            # pipeline/corroboration.py). An agent can no longer read a fabricated 0.0 on a corroborated row.
            "corroboration": corroboration_tuple(fb),
            "confidence_score": fb.get("confidence_score"),
            "feedback": feedback_wire(fb),
            "usage_count": fb.get("usage_count"),
            "source_books": fb.get("source_books", []),
            "keywords": fb.get("keywords", []),
            "procedural_skill": fb.get("procedural_skill"),
            "fb_version": fb.get("fb_version"),
            "created_at": str(fb.get("created_at", "")),
        }

        if include_evidence:
            evidence = fb.get("evidence_passages_shown") or fb.get("evidence_passages")
            output["evidence_passages"] = evidence
            output["verification_results"] = fb.get("verification_results")
            output["source_clusters"] = fb.get("source_clusters", [])

        if include_graph:
            for field in ["related_fbs", "contradicts_fbs", "prerequisite_fbs"]:
                val = fb.get(field)
                if isinstance(val, str):
                    try:
                        val = json.loads(val)
                    except json.JSONDecodeError:
                        pass
                output[field] = val

        # D-3557: a NAMED read is a deployment, and the strongest kind — the caller already held the
        # id. Recorded only on the SUCCESS path: the `not row` return above is an abstention, and a
        # miss is not a deployment. No `query` and no `mode`: this surface was not asked a question.
        from pipeline.serving_events import record_served

        record_served("mcp.get_fb_detail", [str(fb.get("fb_id") or fb_id)], returned=1)

        return [TextContent(type="text", text=json.dumps(output, indent=2, default=str))]
    finally:
        conn.close()


async def _tool_get_fb_reliability(args: dict) -> list[TextContent]:
    """Get execution reliability history for a Foundation Block."""
    fb_id: str = str(args.get("fb_id", ""))

    conn: sqlite3.Connection = _get_readonly_conn()
    try:
        stats: dict = get_fb_feedback_stats(fb_id, DB_PATH)
        row = conn.execute(
            """SELECT fb_id, name, confidence_score,
               feedback_score, feedback_count, usage_count,
               last_retrieved_at, status, classification_status, discipline_macro
               FROM fbs WHERE fb_id = ? AND pipeline_run_id = ?""",
            (fb_id, CANONICAL_RUN),
        ).fetchone()

        if not row:
            return [TextContent(type="text", text=json.dumps({"error": f"FB not found: {fb_id}"}))]

        fb: dict = _fb_to_dict(row)
        output: dict[str, Any] = {
            "fb_id": fb.get("fb_id"),
            "name": fb.get("name"),
            "discipline_macro": fb.get("discipline_macro") or "emerging",
            "trust_metrics": {
                # D-2993/T-107: the graded corroboration tuple replaces the retired borp_score scalar, and the
                # feedback signal is published with its absence made EXPLICIT (D-2957) - a bare null could not be
                # told from a score of 0.0, the most damning value the scale has.
                "corroboration": corroboration_tuple(fb),
                "confidence_score": fb.get("confidence_score"),
                "feedback": feedback_wire(fb),
                "usage_count": fb.get("usage_count") or 0,
                # D-2957: absent is NULL, so `or ""` keeps this reader's emitted shape stable across the change.
                "last_retrieved_at": str(fb.get("last_retrieved_at") or ""),
                "status": fb.get("status"),
                "classification_status": fb.get("classification_status"),
            },
            "feedback_history": stats,
        }
        return [TextContent(type="text", text=json.dumps(output, indent=2, default=str))]
    finally:
        conn.close()


async def _tool_delegate_local(args: dict) -> list[TextContent]:
    """Delegate a file-grounded task to a local OMLX model (BUG-063 fix).

    Reads the named files with REAL filesystem access (unlike the
    Deno-sandboxed `delegate()` tool) and sends them with `prompt` to a
    local model. Exposes Maxwell's local inference via MCP (C25).

    BUG-220-MCP guard: restricts the model/system/files surface — no arbitrary
    remote model name, no path escape beyond PROJECT_ROOT, bounded system prompt
    and file count (C25 agent-agnostic + C22 hybrid-sovereignty fail-closed).
    """
    prompt: str = str(args.get("prompt", ""))
    if not prompt:
        return [TextContent(type="text", text=json.dumps({"error": "prompt is required"}))]

    # ── BUG-220-MCP: model allowlist (reject arbitrary/remote model names) ──
    model: str | None = str(args.get("model")) if args.get("model") else None
    if model and MCP_DELEGATE_ALLOWED_MODELS and model not in MCP_DELEGATE_ALLOWED_MODELS:
        return [TextContent(type="text", text=json.dumps({
            "error": f"model '{model}' is not in the delegate_local allowlist",
        }))]

    # ── BUG-220-MCP: system-prompt length bound ──
    system: str | None = str(args.get("system")) if args.get("system") else None
    if system and len(system) > MCP_DELEGATE_MAX_SYSTEM_CHARS:
        return [TextContent(type="text", text=json.dumps({
            "error": f"system prompt exceeds {MCP_DELEGATE_MAX_SYSTEM_CHARS} chars",
        }))]

    files: list[str] = [str(f) for f in (args.get("files") or [])]
    if len(files) > MCP_DELEGATE_MAX_FILES:
        return [TextContent(type="text", text=json.dumps({
            "error": f"too many files ({len(files)} > {MCP_DELEGATE_MAX_FILES})",
        }))]

    # ── BUG-220-MCP: path-containment guard (no read outside PROJECT_ROOT) ──
    _root: Path = PROJECT_ROOT.resolve()
    _resolved: list[str] = []
    for f in files:
        p = Path(f)
        if p.is_absolute() and not MCP_DELEGATE_ALLOW_ABSOLUTE_PATHS:
            return [TextContent(type="text", text=json.dumps({
                "error": f"absolute path not allowed: '{f}'",
            }))]
        _abs = p if p.is_absolute() else (_root / p)
        try:
            _abs.resolve().relative_to(_root)
        except ValueError:
            return [TextContent(type="text", text=json.dumps({
                "error": f"file '{f}' escapes project root",
            }))]
        _resolved.append(str(_abs.resolve()))
    files = _resolved

    kwargs: dict[str, Any] = {"files": files}
    if model:
        kwargs["model"] = model
    if system:
        kwargs["system"] = system
    if args.get("as_json"):
        kwargs["as_json"] = bool(args["as_json"])

    try:
        result: str = await asyncio.to_thread(delegate_omlx, prompt, **kwargs)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        return [TextContent(type="text", text=json.dumps({"error": str(exc)}))]

    return [TextContent(type="text", text=result)]


def _recall_row(row: dict[str, Any], index: int) -> dict[str, Any]:
    """Project one ranked evidence row for the agent.

    Serialization hygiene, NOT scoring: the embedder's derived `text` (title+why, or question+reading) is dropped
    because every part of it is already carried by `title`/`why`/`excerpt` — a pure token win with no information
    loss. Everything else (citation, provenance, score, components, coverage, superseded) flows through untouched so
    the projection cannot drift from the row schema.
    """
    projected: dict[str, Any] = dict(row)
    projected["rank"] = index + 1
    projected.pop("text", None)
    return projected


async def _tool_recall_research(args: dict) -> list[TextContent]:
    """Recall what the research lane already knows, with status and citation (D-3349/T-344).

    THE ONE DOOR to the retrievable evidence class. This handler owns NO scoring: it reads the ledgers
    (rows_from_ledgers), ranks them (rank — the module's single scoring rule), and serialises the rows the CLI
    already returns. A semantic component that cannot be measured is DECLARED absent and the lexical component still
    answers (D-2957): D2196 removed the zero-vector fallback, so an engine-down raises EmbeddingQuarantineError HERE
    and ONLY here — caught, declared, and re-ranked lexically rather than surfacing as a tool error.
    """
    query: str = str(args.get("query") or "").strip()
    if not query:
        return [TextContent(type="text", text=json.dumps({"error": "query is required"}))]

    top: int = min(max(int(args.get("top") or declared()["top"]), 1), 50)
    no_semantic: bool = bool(args.get("no_semantic"))

    rows, unreadable = rows_from_ledgers()
    if no_semantic:
        ranked = rank(rows, query, semantic=False)
        semantic = "absent (requested)"
    else:
        try:
            ranked = rank(rows, query, semantic=True)
            semantic = "measured"
        except EmbeddingQuarantineError:
            #: D2196: no zero-vector fallback. An engine-down must not silence the door — re-rank lexically and SAY
            #: SO (D-2957: absent is declared, never a fabricated score).
            ranked = rank(rows, query, semantic=False)
            semantic = "absent (engine down)"

    payload: dict[str, Any] = {
        "query": query,
        "embedder": EMBED_MODEL,
        "pipeline_commit": get_git_commit(),
        "semantic": semantic,
        "total_rows": len(ranked),
        "unreadable": unreadable,  #: measured, never hidden (D-3349)
        "rows": [_recall_row(row, i) for i, row in enumerate(ranked[:top])],
    }
    return [TextContent(type="text", text=json.dumps(payload, indent=2, default=str))]


# ── Tool registry ──────────────────────────────────────────────────────

TOOLS: list[Tool] = [
    Tool(
        name="query_knowledge",
        description=(
            "Search Maxwell's knowledge graph for Foundation Blocks. "
            "Supports hybrid retrieval (FTS5 + vector + keyword) with "
            "optional graph expansion for related/contradicting FBs and "
            "agentic critique loop for iterative retrieval."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural language search query"},
                "domain": {"type": "string", "description": "Optional domain filter (e.g., 'pricing')"},
                "macro": {"type": "string", "description": "D-2884(a): operative 3-way macro routing filter (Technical / Human & Design / Method & Business / emerging)"},
                "depth": {"type": "string", "enum": ["universal", "cross-domain", "domain", "specialized"]},
                "graph_aware": {"type": "boolean", "default": True, "description": "Enable graph expansion"},
                "agentic": {"type": "boolean", "default": False, "description": "Enable iterative critique loop"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["query"],
        },
    ),
    Tool(
        name="get_fb_detail",
        description=(
            "Get complete details for a Foundation Block including "
            "evidence passages, source books, verification results, "
            "and graph relationships."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "fb_id": {"type": "string", "description": "Foundation Block ID (e.g., 'FB-042')"},
                "include_evidence": {"type": "boolean", "default": True},
                "include_graph": {"type": "boolean", "default": True},
            },
            "required": ["fb_id"],
        },
    ),
    Tool(
        name="get_fb_reliability",
        description=(
            "Get execution reliability history for a Foundation Block. "
            "Maxwell's differentiating feature: empirical reliability from real outcomes."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "fb_id": {"type": "string", "description": "Foundation Block ID"},
            },
            "required": ["fb_id"],
        },
    ),
    Tool(
        name="delegate_local",
        description=(
            "Delegate a file-grounded task to a local OMLX model. Reads the "
            "named files with real filesystem access and sends them with the "
            "prompt to a local model (BUG-063 fix: avoids the Deno-sandboxed "
            "delegate() tool that cannot read project files)."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "Instruction/question for the model"},
                "files": {"type": "array", "items": {"type": "string"}, "description": "Optional file paths to inject as context"},
                "model": {"type": "string", "description": "Optional OMLX model name (default: generator from config)"},
                "system": {"type": "string", "description": "Optional system message"},
                "as_json": {"type": "boolean", "default": False, "description": "Parse the response as JSON"},
            },
            "required": ["prompt"],
        },
    ),
    Tool(
        name="recall_research",
        description=(
            "Recall what Maxwell's research lane already knows, with status and citation. "
            "A derived, read-only view over the research ledgers (verdicts + readings) — asks "
            "'what do I already know about X' before re-researching it. Ranked by a declared "
            "semantic + lexical score; a semantic component that cannot be measured is declared "
            "absent rather than scored zero."
        ),
        inputSchema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to recall, in words"},
                "top": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10,
                        "description": "How many ranked rows to return"},
                "no_semantic": {"type": "boolean", "default": False,
                                "description": "Skip the embedder and declare semantic absent (lexical only)"},
            },
            "required": ["query"],
        },
    ),
]

TOOL_HANDLERS: dict[str, Any] = {
    "query_knowledge": _tool_query_knowledge,
    "get_fb_detail": _tool_get_fb_detail,
    "get_fb_reliability": _tool_get_fb_reliability,
    "delegate_local": _tool_delegate_local,
    "recall_research": _tool_recall_research,
}


# ── Server ─────────────────────────────────────────────────────────────

server: Server = Server("maxwell-os-knowledge")


@server.list_tools()
async def list_tools() -> list[Tool]:
    """Register tools with MCP client."""
    return TOOLS


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Dispatch tool calls to handlers."""
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return [TextContent(type="text", text=json.dumps({"error": f"Unknown tool: {name}"}))]
    try:
        return await handler(arguments)
    except Exception as exc:
        return [TextContent(type="text", text=json.dumps({
            "error": str(exc), "tool": name
        }))]


# ── Entry point ────────────────────────────────────────────────────────

async def _run_server() -> None:
    """Run Maxwell MCP server via stdio transport."""
    refuse_cloud_surface()  # D-3645/T-479: fail-closed before the door opens (cloud surface refused in config)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )


def main() -> None:
    """Entry point with test mode support."""
    if "--test" in sys.argv:
        _run_test()
    else:
        asyncio.run(_run_server())


def _run_test() -> None:
    """Quick connectivity test — verifies DB exists and tools are registered."""
    print("=== Maxwell MCP Server — Connectivity Test ===\n")

    if not DB_PATH.exists():
        print(f"❌ DB not found: {DB_PATH}")
        print("   Run the pipeline first: just smoke")
        sys.exit(1)
    print(f"✅ DB found: {DB_PATH}")
    faults: list[str] = []

    for tool in TOOLS:
        name: str = tool.name
        registered: bool = name in TOOL_HANDLERS
        status: str = "✅" if registered else "❌"
        print(f"{status} Tool '{name}' registered")

    conn: sqlite3.Connection = _get_readonly_conn()
    count = conn.execute(
        "SELECT COUNT(*) as cnt FROM fbs WHERE pipeline_run_id = ?", (CANONICAL_RUN,)
    ).fetchone()
    print(f"✅ FBs in DB: {count['cnt']}")

    graph_cols = conn.execute(
        "SELECT COUNT(*) as cnt FROM fbs WHERE related_fbs IS NOT NULL AND pipeline_run_id = ?",
        (CANONICAL_RUN,),
    ).fetchone()
    print(f"✅ FBs with graph edges: {graph_cols['cnt']}")

    #: BUG-1346 (measured 2026-11-07): the vec0 module lives on the CONNECTION, not on the database, so a
    #: smoke test that never asks this question cannot notice that every answer this door gives is lexical.
    #: Asked here because `just mcp-test` already runs this function (BUG-492: a control nothing runs is a
    #: comment). A vec-less door is not a crash — it is a wrong ANSWER with a confident face (C23 + D-3273).
    try:
        n_vec: int = conn.execute("SELECT COUNT(*) AS cnt FROM vec_fbs").fetchone()["cnt"]
        print(f"✅ Vector leg: vec0 loaded on THIS connection — {n_vec} vector(s)")
    except sqlite3.OperationalError as exc:
        faults.append(f"vector leg: {exc} — every answer from this door is lexical (BUG-1346)")
        print(f"❌ Vector leg: {exc} — every answer from this door is lexical (BUG-1346)")
    conn.close()

    # T-344: the evidence-class door — verify the handler answers without the embedder (a smoke test must not depend
    # on the engine, so it is exercised on the lexical path; the engine-down fallback is the same code path).
    try:
        recall: list[TextContent] = asyncio.run(_tool_recall_research(
            {"query": "graph-based retrieval over knowledge graphs", "no_semantic": True, "top": 3}
        ))
        recall_payload: dict[str, Any] = json.loads(recall[0].text)
        print(f"✅ Tool 'recall_research' answers: {recall_payload['total_rows']} row(s) in class "
              f"(semantic: {recall_payload['semantic']}, returned: {len(recall_payload['rows'])})")
    except Exception as exc:  # noqa: BLE001 - a smoke test that raises must be REPORTED, not crash the test
        faults.append(f"recall_research: {exc}")
        print(f"❌ Tool 'recall_research' failed: {exc}")

    #: D-3273: "All checks passed" is a claim, so it may only be printed when every check DID. Before this
    #: line the function printed it after a ❌ — the sentence was true of nothing but the print statement.
    if faults:
        print(f"\n❌ {len(faults)} check(s) failed:")
        for f in faults:
            print(f"   - {f}")
        sys.exit(1)
    print("\n✅ All checks passed.")
    print("   Register with Claude Desktop or Goose:")
    print("   { 'mcpServers': { 'maxwell': {")
    print("       'command': 'python3',")
    print("       'args': ['maxwell_mcp_server.py']")
    print("   } } }")


if __name__ == "__main__":
    main()
