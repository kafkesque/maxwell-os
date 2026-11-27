# Market Research — MCP 2.0 (Model Context Protocol) for Maxwell OS

**Date:** 2026-11-27 · **Method:** spec reading + protocol-mechanics assessment against C1/C2/C3/C22/C25/C27 · **Verdict:** ADAPT (protocol mechanics; cloud-facing features are explicit opt-in only)

## Scope correction (grounding)

"MCP 2.0" means the **2026-07-28 specification**, not the earlier 2025-06-18 revision. The assessment
below is against that spec surface.

## Adopt (serve Maxwell's principles, remove complexity)

| Feature | What it does | Why it serves Maxwell |
|---|---|---|
| **Stateless core** | `initialize`/`initialized` handshake + `Mcp-Session-Id` removed from the core | Fewer session-reconstruction bugs; C27 (protocols first, no dead ends) |
| **`server/discover` RPC** | machine-readable server capability discovery | C25 (agent-agnostic) — a client learns the surface without a bespoke adapter |
| **`_meta` versioning** | every object carries a schema version | Mirrors R14 (stamp schema_version on every persistent object) |
| **STDIO first-class** | transport formalised for subprocess I/O | C1/C3 — local, no network surface |
| **Streamable HTTP standard** (HTTP+SSE deprecated) | single HTTP transport, no SSE legacy | Cleaner localhost transport; C21 (swappable) |
| **subscriptions / `listen`** | server-push streaming | Pipeline progress events without polling |
| **Multi Round-Trip Requests (MRTR)** | replaces roots/sampling/elicitation | Cleaner human-gate/owner-approval loop (the owner lane) |
| **structured output JSON Schema 2020-12 + `structuredContent`** | typed tool results | C12 (config-first, no magic values) — typed contracts end-to-end |
| **cacheable lists (`ttlMs`/`cacheScope`)** | server declares list cache lifetime | Token/cost reduction (C1) on tool listings |
| **tasks extension (poll-based)** | long-running async tool results | Survives BUG-1181 (no blocking a resident model mid-request) |
| **OpenTelemetry trace in `_meta`** | standard tracing | Observability for the pipeline monitor |

## Reject / guard (cloud surface — violates C1/C3/C22)

| Feature | Why rejected |
|---|---|
| OAuth 2.1 / PKCE / DCR / CIMD remote auth | remote auth surface = vendor control plane, C2/C3 risk |
| Cloud OAuth gateways | a third party in the local loop |
| Remote registries / Server Cards `.well-known` | discovery-by-DNS = external dependency |
| MCP Apps (server-rendered UI) | server-rendered UI bloat, C28 (bloat is opt-in) |
| Deprecated Roots / Sampling / Logging | superseded by MRTR + OTel; keep the archaeology, close the path |

## Decisive reason

MCP 2.0 is **open and vendor-neutral** (C2), **STDIO-first** (C3 sovereign local), carries **structured
output** (C12) and **MRTR** (clean owner gates). Adopting the *mechanics* while treating every cloud-facing
feature as an explicit opt-in keeps Maxwell local-first (C22) without paying the remote-auth surface.

## What this means concretely

- Treat MCP 2.0 as the **transport/protocol vocabulary** for any future tool surface, not a mandate to add
  a network server.
- If/when Maxwell exposes a tool door, it is STDIO or localhost Streamable HTTP only; no `.well-known`, no
  OAuth, no remote registry.
- `_meta` versioning and `structuredContent` are already Maxwell's own R14/C12 shape — no new ceremony.
