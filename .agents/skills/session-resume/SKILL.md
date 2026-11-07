---
name: session-resume
description: "Resume a Maxwell OS session after a token limit hit or interruption. Handles TWO cases: clean handoff exists (reads it), or unlogged crash (reconstructs from filesystem traces, temp logs, running processes, and pipeline checkpoints). Just say 'continue' to pick up exactly where you left off."
---

# Session Resume — Maxwell OS

Resume after a token-limit hit, crash, interruption, or context reset. Handles both clean and unlogged interruptions so you never have to re-explain context.

## Trigger

Just say: **"continue"** or **"resume"** or **"pick up where we left off"**

The agent detects the case automatically — no need to specify.

---

## Case A — Clean Handoff Exists

If the previous agent wrote a handoff file before interruption:

```sh
LATEST=$(ls -t handoff/AI-HANDOFF-*.md 2>/dev/null | head -1)
echo "=== LATEST HANDOFF ===" && cat "$LATEST"
```

Then: read `session_seed.yaml`, `DRIFT-CHECK.md`, `CURRENT-STATE.md`, run health check, and present a 3-line summary.

---

## Case B — Unlogged Interruption (no handoff)

This happens when the agent hits the token limit or crashes mid-work. **No handoff file was written.** Reconstruct context from filesystem traces instead:

### Step 1 — Check for running processes

Look for anything that was mid-execution:

```sh
# Pipeline scripts
ps aux | grep -E "python3.*pipeline|python3.*extract|python3.*dedup|python3.*summarize|python3.*prepare|python3.*generate|python3.*validate|python3.*dag|python3.*hallucination" | grep -v grep

# Any python3 scripts running more than 30s
ps aux | grep python3 | grep -v grep | grep -v "omlx\|ollama\|chroma\|n8n\|letta\|anytype\|Dropbox"
```

If a pipeline script is **still running** → DO NOT TOUCH any pipeline data. Let it finish.

### Step 2 — Check temp logs for partial output

Pipeline scripts write progress to `/tmp/`:

```sh
ls -lt /tmp/*pipeline* /tmp/*s3* /tmp/*hallucination* /tmp/*extract* /tmp/*dedup* /tmp/*validate* 2>/dev/null
```

Read the most recent ones. They show what was being processed and which batch was current.

### Step 3 — Check last-modified files in pipeline

Find what was touched most recently:

```sh
find "knowledge pipeline" -mmin -120 -not -path "*/quarantine/*" -not -name ".DS_Store" -not -path "*/.git/*" 2>/dev/null | head -20
```

The newest files tell you what batch was being worked on.

### Step 4 — Check checkpoint files

```sh
find "knowledge pipeline" -name "*.checkpoint" -o -name "_extract_checkpoint*" -o -name "manifest.json" 2>/dev/null
```

### Step 5 — Read session_seed.yaml

Contains the last known active task, open drift items, and pipeline state. If it's stale (session wasn't properly closed), note that.

### Step 6 — Run health + verify

```sh
just health-check
just context-check
python3 -c "from tools.cost_tracker import status_line; print(status_line())"
just verify
```

### Step 7 — Reconstruct and present

Tell the user (in one paragraph):
1. **What was being worked on** — reconstructed from recent files + session seed + process listing
2. **What's still running** — any active processes
3. **What's incomplete** — what needs attention
4. **One recommended next action** — no options menu

---

## Session Seed Update

After confirming with the user, update `session_seed.yaml`:
- Set `session.id` to new session ID
- Set `session.status` to "active"
- Update `active_context.current_task` to what you're about to work on
- Remove resolved drift items from `open_drift`
- If old session had no handoff, add note: `unlogged_recovery: true`

## Session-End Protocol (prevents Case B)

Before hitting any token limit OR when the user indicates the session is ending:

1. **Write handoff file** — `handoff/AI-HANDOFF-{date}-{model}.md` — even if you're mid-task. Include:
   - What was being worked on (exact file paths)
   - What's running (PIDs, what they do)
   - Last command given
   - What's pending
2. **Update `session_seed.yaml`** with current state
3. **Update `DECISION-LOG.md`** with any new decisions
4. **Run `bash tools/backup_guardian.sh`**
5. **Update `DRIFT-CHECK.md`** with unresolved items

## Files Referenced

| File | Purpose |
|------|---------|
| `session_seed.yaml` | Active session state, task, open drift list |
| `CURRENT-STATE.md` | Frozen state at last regeneration |
| `DRIFT-CHECK.md` | Open drift/blockers |
| `DECISION-LOG.md` | Decision history |
| `handoff/AI-HANDOFF-*.md` | Session continuity (Case A — clean) |
| `/tmp/*.log` | Temp logs from running scripts (Case B — unlogged) |
| `.rules` | Locked decisions, protocols |
| `agent/maxwell.md` | Human constitution |
| `agent/agent.md` | Agent identity |
| `~/.maxwell_os/cost_tracker.json` | Live cost balance |
| `~/.maxwell_os/token_tracker.json` | Context windows |

## Constitution Reminder (always)

- Hand back ONE decision. No brainstorming. No option menus.
- Apply CRIBS gate: Confusing→analogy, Repetitive→cut, Boring→concrete stake, Surprising→ship, Interesting→extend only if retention requires
- Obey `agent/maxwell.md` + `agent/agent.md` — they are sovereign
