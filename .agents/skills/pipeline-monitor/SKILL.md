---
name: pipeline-monitor
description: Accumulates live metrics from all running pipeline scripts, analyzes health/failure/speed trends, and proposes improvements to Maxwell. Reads metrics files to detect degradation, cost anomalies, and quality drops.
---

# Pipeline Monitor — Maxwell OS

Reads live metrics files from all running pipeline scripts, analyzes trends, and proposes improvements. This is a **advisory-only** skill — it never modifies anything without approval.

## Trigger

Called:
- When Maxwell asks for a pipeline health report
- After a pipeline run completes or crashes
- Between pipeline steps during a batch run
- Or: user says "pipeline health" / "monitor" / "how's the pipeline"

## What It Does

### 1. Read All Live Metrics

```sh
cat knowledge pipeline/output/.s3_validate_metrics.json 2>/dev/null
cat knowledge pipeline/output/.extract_highlights_metrics.json 2>/dev/null
cat knowledge pipeline/output/.summarize_concepts_metrics.json 2>/dev/null
cat knowledge pipeline/output/.dedup_candidates_metrics.json 2>/dev/null
cat knowledge pipeline/output/.generate_fb_batch_metrics.json 2>/dev/null
```

Only read files that exist — scripts may not all be running.

### 2. Check Checkpoints

```sh
ls -la "knowledge pipeline/output/.s3_validate_checkpoint.json" 2>/dev/null
ls -la "knowledge pipeline/output/.extract_highlights_checkpoint.json" 2>/dev/null
```

If a checkpoint is stale (older than 30 min), flag the script as possibly stuck.

### 3. Analyze Quality Signals

From metrics, look for:

| Metric | Warning threshold | Indicates |
|--------|:-----------------:|-----------|
| s3_validate.pass_rate | < 80% | Hallucination risk — S3 model may need swap |
| s3_validate.avg_similarity | < 0.75 | Summaries diverging from source |
| generate_fb.error_rate | > 10% | API instability or prompt issue |
| extract_highlights.novelty_rate | < 10% | Chroma drift or stale KB |
| Any script.elapsed_seconds | > 2× estimate | Script may be stuck |

### 4. Compare Across Runs

If multiple metrics files exist with different timestamps, compare:

```sh
# Show trend if historical data exists
for f in knowledge pipeline/output/.*_metrics.json; do
  echo "=== $(basename $f) ==="
  cat "$f" | python3 -m json.tool 2>/dev/null | head -15
done
```

### 5. Propose Improvements

Based on analysis, suggest one of:

| Finding | Proposal |
|---------|----------|
| High hallucination rate | Swap S3 model, improve S1 pre-filtering, add verbatim-copy detection |
| Slow embeddings | Parallelize workers (current: N, suggest: N+2) |
| High API error rate | Add retry-with-backoff, switch fallback model |
| Low novelty rate | Check Chroma for stale embeddings, re-index |
| Pipeline stuck | Check checkpoint, suggest --resume or --pause |

### 6. Report Format

```
Pipeline Health Report — {date}

✅ Running: [scripts with recent metrics]
❌ Stale:   [scripts with old checkpoints]
⚠️ Issues:
  - S3 pass rate 72% → below 80% threshold → investigate hallucination
  - Extract stalled for 45min → check --resume
  - High API error (12%) → check API key balance

Proposals:
  1. [concrete suggested change]
  2. [second option if applicable]

One decision for Maxwell.
```

## Weekly GitHub Topic Scan — Tool Discovery

Each week (or on user request) scan GitHub topics for tools relevant to pipeline quality, safety, and efficiency. This keeps Maxwell OS from needing human pointing.

### Topics to Monitor

\`\`\`sh
# ── LLM & MODEL INFERENCE ──
https://github.com/topics/local-llm               # Local inference tools
https://github.com/topics/llm-inference           # Inference engines
https://github.com/topics/model-serving            # Model serving
https://github.com/topics/gguf                     # GGUF format tools
https://github.com/topics/mlx                       # Apple MLX
https://github.com/topics/onnx                     # ONNX format
https://github.com/topics/coreml                   # Apple CoreML

# ── VECTOR SEARCH & EMBEDDINGS ──
https://github.com/topics/vector-search           # Vector search engines
https://github.com/topics/nearest-neighbor-search  # ANN search
https://github.com/topics/vector-database          # Vector DBs
https://github.com/topics/quantization             # Quantization
https://github.com/topics/embeddings               # Embedding models
https://github.com/topics/ann-search               # Approximate NN
https://github.com/topics/similarity-search        # Similarity search
https://github.com/topics/vector-index             # Vector indexing
https://github.com/topics/faiss                    # FAISS alternatives

# ── PROMPT ENGINEERING ──
https://github.com/topics/prompt-engineering      # Prompt techniques
https://github.com/topics/prompt-testing           # Prompt evaluation
https://github.com/topics/prompt-optimizer         # Auto-optimization
https://github.com/topics/prompt-tuning            # Tuning approaches
https://github.com/topics/prompt-toolkit           # Toolkits

# ── LLM EVALUATION & SAFETY ──
https://github.com/topics/llm-evaluation          # Eval frameworks
https://github.com/topics/llm-observability        # Monitoring/tracing
https://github.com/topics/llm-security             # Safety tools
https://github.com/topics/llm-monitoring           # Monitoring
https://github.com/topics/hallucination-detection  # Hallucination
https://github.com/topics/fact-checking            # Fact checking
https://github.com/topics/ai-safety                # AI safety

# ── RAG & RETRIEVAL ──
https://github.com/topics/rag                      # RAG frameworks
https://github.com/topics/retrieval-augmented-generation  # RAG
https://github.com/topics/document-retrieval       # Doc retrieval
https://github.com/topics/hybrid-search            # Hybrid search
https://github.com/topics/semantic-search          # Semantic search
https://github.com/topics/full-text-search         # Full-text search

# ── AGENTS & ORCHESTRATION ──
https://github.com/topics/ai-agents               # Agent frameworks
https://github.com/topics/agent-framework          # Agent SDKs
https://github.com/topics/multi-agent              # Multi-agent
https://github.com/topics/autonomous-agents        # Autonomous
https://github.com/topics/workflow                 # Workflow
https://github.com/topics/pipeline                 # Pipeline
https://github.com/topics/data-pipeline            # Data pipeline
https://github.com/topics/etl                      # ETL tools

# ── KNOWLEDGE MANAGEMENT ──
https://github.com/topics/knowledge-graph         # Knowledge graphs
https://github.com/topics/knowledge-base           # Knowledge bases
https://github.com/topics/personal-knowledge-management  # PKM
https://github.com/topics/second-brain             # Second brain
https://github.com/topics/note-taking              # Note taking
https://github.com/topics/markdown                 # Markdown tools
https://github.com/topics/obsidian                 # Obsidian

# ── DATA PROCESSING ──
https://github.com/topics/ocr                      # OCR engines
https://github.com/topics/pdf-extraction           # PDF extraction
https://github.com/topics/document-parsing         # Doc parsing
https://github.com/topics/text-extraction          # Text extraction
https://github.com/topics/data-processing          # Data processing
https://github.com/topics/nlp                      # NLP tools
https://github.com/topics/text-classification      # Text classification
https://github.com/topics/text-analysis            # Text analysis

# ── DATABASE & STORAGE ──
https://github.com/topics/embedded-database       # Embedded DBs
https://github.com/topics/local-database           # Local databases
https://github.com/topics/sqlite                   # SQLite tools
https://github.com/topics/lmdb                     # LMDB / KV stores

# ── BENCHMARKING & TESTING ──
https://github.com/topics/benchmarking            # Benchmarking
https://github.com/topics/performance-testing     # Perf testing
https://github.com/topics/quality-assurance       # QA tools
https://github.com/topics/testing                  # Testing

# ── MONITORING & OBSERVABILITY ──
https://github.com/topics/system-monitoring       # System monitoring
https://github.com/topics/process-monitoring       # Process monitoring
https://github.com/topics/logging                  # Logging
https://github.com/topics/metrics                  # Metrics
https://github.com/topics/dashboard                # Dashboards

# ── CLI & AUTOMATION ──
https://github.com/topics/command-line            # CLI tools
https://github.com/topics/terminal-tools           # Terminal utils
https://github.com/topics/automation               # Automation
https://github.com/topics/dev-tools                # Dev tools
https://github.com/topics/just                     # Just / task runners

# ── BACKUP & SYNC ──
https://github.com/topics/backup                  # Backup tools
https://github.com/topics/sync                     # File sync
https://github.com/topics/version-control          # Version control

# ── SECURITY & SECRETS ──
https://github.com/topics/api-security            # API security
https://github.com/topics/secret-management        # Secret mgmt
https://github.com/topics/dotenv                   # Env management
https://github.com/topics/key-management           # Key management

# ── COGNITIVE & DESIGN ──
https://github.com/topics/cognitive-science       # Cognitive science
https://github.com/topics/decision-making          # Decision making
https://github.com/topics/systems-thinking         # Systems thinking
https://github.com/topics/mental-models            # Mental models
https://github.com/topics/design-systems           # Design systems
https://github.com/topics/design-tokens            # Design tokens
https://github.com/topics/typography               # Typography
https://github.com/topics/color-theory             # Color theory
https://github.com/topics/information-architecture # IA tools

# ── PRODUCTIVITY ──
https://github.com/topics/productivity            # Productivity
https://github.com/topics/workflow-automation      # Workflow auto
https://github.com/topics/task-management          # Task mgmt
https://github.com/topics/habit-tracking           # Habit tracking

# ── macOS ──
https://github.com/topics/macos                   # macOS dev
https://github.com/topics/macos-automation         # macOS auto
https://github.com/topics/homebrew                 # Homebrew
https://github.com/topics/launchd                  # Launchd
\`\`\`

### Selection Criteria

For each topic, fetch the top 20 repos sorted by stars. Evaluate each against:

| Criterion | Weight | Pass threshold |
|-----------|:------:|:--------------:|
| Active (updated <6mo) | Required | ✅ |
| Works with local/OMLX/Ollama | High | Prefer self-hostable |
| Python or CLI tool | High | Shell-friendly |
| Relevant to Maxwell OS pipeline | Medium | Fixes a known issue |
| No heavy infra requirements | Medium | Runs on M1 Max |

### If a tool passes

1. Read the repo's README + check LICENSE
2. Identify which pipeline problem it solves
3. Propose with concrete integration cost (time, dependencies, config)
4. Log proposal to DECISION-LOG.md
5. Tag: `tool-discovery`, `weekly-scan`

### If nothing new found

Log: "Weekly GitHub scan: no new tools worth integrating. Current stack covers all needs."

### Currently Approved Tools (from 2026-06-02)

| Tool | Purpose | Status |
|------|---------|:------:|
| **promptfoo** | A/B test S3 summarization prompts | ✅ Approved — evaluate integration |
| **prompt-optimizer** (shibing624) | Auto-tune S3 prompt from labeled data | 🟡 Deferred — needs labeled data (post first 10 FBs) |
| **dair-ai/Prompt-Engineering-Guide** | Prompt technique reference | ✅ Approved — integrate patterns into S3 prompt |
| **Helicone** | One-line API cost tracking | ❌ Dropped — pipeline is $0 local |

## Adaptive Failure-Decay Check

### When to Run
- At session start
- After any pipeline step completes (metrics file updated)
- Manual: `just monitor-adaptive`

### State File
`~/.maxwell_os/monitor_state.json` tracks:
- Current check interval (10 min initial, up to 120 min max)
- Clean hours since last failure
- Failure log (last 50 events)
- Frozen proposals: same failure 3x -> freeze, log to DECISION-LOG, stop proposing

### Interval Adjustment
```
Failure  -> interval = max(10 / severity, 5) min  (accelerate)
Clean    -> interval = min(10 * 2^(clean_hours), 120)  (decay)
```

### Failure Scoring
| Level | Example | Weight |
|:-----:|:--------|:------:|
| 1 | Single embedding timeout | 1x |
| 2 | Batch failed, script continued | 5x |
| 3 | Script crashed | 10x |

### Trend Detection
If failure rate increases 50%+ over 3 checks -> alert degradation trend.
Same failure 3x in a row -> freeze proposals for that issue.

### Recording
```sh
# Clean check:
python3 -c "from tools.monitor_state import MonitorState; ms = MonitorState.load(); ms.record_clean_check(); ms.save()"
# Failure:
python3 -c "from tools.monitor_state import MonitorState; ms = MonitorState.load(); ms.record_failure('script', level=1, count=5); ms.save()"
```

## Files Referenced

| File | Source |
|------|--------|
| `knowledge pipeline/output/.*_metrics.json` | Live metrics from each script |
| `knowledge pipeline/output/.*_checkpoint.json` | Checkpoint state |
| `s3_hallucination_report.json` | Final report from S3 validation |
| `book_metadata.json` | Source book metadata manifest |
| `~/.maxwell_os/monitor_state.json` | Adaptive monitor state + interval |
| `DECISION-LOG.md` | Past decisions for context |
| `CURRENT-STATE.md` | System state |

### Secondary Sources

In addition to GitHub topics, scan these sources for tool discovery:

#### 1. Hacker News — Show HN
```sh
# New tool posts (filter for AI/ML/vector/LLM related)
curl -s "https://hacker-news.firebaseio.com/v0/showstories.json?print=pretty" 2>/dev/null
# Then fetch individual posts and filter for keywords: vector, embed, quant, llama, rag, search
```
Check top 30 Show HN posts. Flag any that match: vector, quantization, embedding, FAISS, RAG, local LLM, hallucination, knowledge graph, semantic search.

#### 2. Papers With Code
```sh
# Recent papers with code for vector quantization / ANN search
curl -s "https://paperswithcode.com/search?q=vector+quantization+embedding" 2>/dev/null
```
Check for papers that have code implementations relevant to: vector quantization, ANN search, embedding compression, hallucination detection.

#### 3. Awesome Lists (GitHub — complement to topic scan)
Check these specific awesome lists for tools not surfaced by topic scan:
- awesome-vector-search
- awesome-local-llm 
- awesome-llm-hallucination
- awesome-rag
- awesome-embedding

#### 4. Product Hunt — AI Tools
Quick scan of top AI launches from the past week. Only flag tools that:
- Run locally (no cloud dependency)
- Solve a known Maxwell OS problem (vector search, hallucination, pipeline)
- Have Python bindings or CLI

#### 5. X/Twitter — Thought Leader Signals
Follow key AI infrastructure thinkers for non-tool insights (patterns, bottlenecks, architecture shifts that could save evaluation time). Fetch recent posts via:
```sh
# Use api.vxtwitter.com for tweet data (no auth needed)
curl -s "https://api.vxtwitter.com/{username}/status/{tweet_id}"
```
Key accounts to follow: @bibryam (patterns), @kepano (knowledge management), @karpathy (AI education), @patpcj (search agents).
Scan for: bottleneck patterns, architecture insights, tool critiques — not just tool announcements. If a 1-paragraph insight could make a tool-evaluation queue obsolete, surface it BEFORE evaluating tools.
