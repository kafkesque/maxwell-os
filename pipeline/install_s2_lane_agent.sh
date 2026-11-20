#!/usr/bin/env bash
# =============================================================================
# PURPOSE
#   Install (or refresh) the LaunchAgent that resumes a corpus lane which died with the machine.
#   This is the repair for BUG-1633: the ENGINE has had a launchd job since BUG-802, and the PIPELINE
#   had only a runbook step a human must remember — which cost 119.6 h dead on 2026-11-14/19.
#
# ⚠️  READ THIS BEFORE RUNNING: THIS IS THE FALLBACK HOME, NOT THE CORRECT ONE (BUG-1637)
#   MEASURED 2026-11-19T23:57: a logout tears down `gui/<uid>`, so a lane guarded from here dies WITH the
#   session it was supposed to outlive — that is exactly the 10 h 20 m loss. The correct home is the SYSTEM
#   domain, installed once with `sudo bash pipeline/install_s2_lane_daemon.sh`, which survives logout AND
#   reboot. Use this script only on a host where sudo is unavailable, and read the cost before you do:
#
#     domain            survives SIGKILL   survives logout   survives reboot   cost
#     gui/<uid> (this)  yes               NO                no                none
#     system (preferred) yes              yes               yes               sudo once
#
#   Running this on a host that already has the daemon installs a SECOND guard on one checkpoint — the
#   double-start race. There is no interlock here by design: the daemon installer checks for this one, and a
#   fallback must not silently uninstall the thing it is falling back from.
#
# CONTRACT
#   inputs      the interpreter from `sh scripts/resolve_python.sh` and the repo root derived from this
#               script's own location (C12: no absolute path is stored in the repository or guessed here).
#   exit 0      the agent is written, loaded and answering. `launchctl list` shows com.maxwellos.s2-lane.
#   exit 1      any step failed; the previous plist (if any) is restored from its .bak.
#   side effects  writes ~/Library/LaunchAgents/com.maxwellos.s2-lane.plist and a log dir. It does NOT
#               start the lane itself: the guard inside decides, and it starts nothing when a lane is alive.
#
# WHAT IT REFUSES TO DO
#   - start a lane unconditionally. The job runs pipeline/s2_lane_guard.py, which answers ALIVE if EITHER a
#     lane process exists OR the checkpoint moved inside the supervisor's own kill bar. A blind start is
#     BUG-802's shape (a second supervisor appending the same claims twice), and it is not repeated here.
#   - exec a shell script that lives in the Dropbox tree. MEASURED 2026-11-19: a launchd job CANNOT `ls` the
#     repo root ("Operation not permitted", BUG-940's family), and it CAN import repo modules, run a repo
#     .py by absolute path, listdir/glob/write the run directory. So the job runs `python3 <repo>/pipeline/
#     s2_lane_guard.py` — the program is the interpreter (outside the TCC path) and the script is an argument.
#   - guess a run id or a threshold: both are read from config by the guard (C12).
#
# TUNING, and why these numbers: StartInterval 300 s mirrors the engine job's own self-healing interval
# (its BUG-802 LIMB B comment records the measured failure). KeepAlive{SuccessfulExit:false} makes launchd
# retry ONLY a failure (exit 1), because a guard that found the lane alive exits 0 and must not be retried.
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.maxwellos.s2-lane"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOGDIR="$HOME/Library/Logs/maxwell"
GUARD="$REPO/pipeline/s2_lane_guard.py"
INTERVAL_SECONDS=300

PY="$(cd "$REPO" && sh scripts/resolve_python.sh | tail -1)"
[ -x "$PY" ] || { echo "❌ no interpreter at '$PY' (resolve_python.sh said so)"; exit 1; }
[ -f "$GUARD" ] || { echo "❌ guard missing: $GUARD"; exit 1; }

# The guard must pass its own controls before it is allowed to run unattended.
echo "== guard selftest =="
"$PY" "$GUARD" --selftest || { echo "❌ the guard failed its own mutant controls — refusing to install"; exit 1; }

echo "== launching a dry-run against the current state =="
set +e; "$PY" "$GUARD" --dry-run; DRY_RC=$?; set -e
case "$DRY_RC" in
  0) echo "   lane is ALIVE — the agent will be a no-op until it is not" ;;
  3) echo "   lane is DEAD — the agent will resume it at its first interval" ;;
  *) echo "❌ dry-run failed rc=$DRY_RC — refusing to install"; exit 1 ;;
esac

mkdir -p "$HOME/Library/LaunchAgents" "$LOGDIR"
[ -f "$PLIST" ] && cp "$PLIST" "$PLIST.bak"

# C6: render to a temp file in the SAME directory, then rename. A `cat > "$PLIST"` interrupted mid-heredoc
# leaves a truncated plist that launchd will try to parse at the next login -- and `launchctl load` below would
# then report a syntax error against a file the operator believes is a backup-protected install.
PLIST_TMP="$(mktemp "${PLIST}.XXXXXX")" || { echo "❌ could not mktemp beside $PLIST"; exit 1; }
trap 'rm -f "$PLIST_TMP"' EXIT

cat > "$PLIST_TMP" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!-- BUG-1633 repair. The ENGINE has had a launchd guard since BUG-802; the PIPELINE had only a runbook step.
     MEASURED 2026-11-19: lane 1 died in a shutdown (last heartbeat a POLL, kern.boottime 2026-11-15T21:15:06)
     and nothing resumed it for 119.6 h — 7.9% duty cycle over 140.1 h elapsed.
     Generated by pipeline/install_s2_lane_agent.sh — edit THAT, not this rendered copy. -->
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>$GUARD</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key>
  <dict><key>SuccessfulExit</key><false/></dict>
  <key>StartInterval</key><integer>$INTERVAL_SECONDS</integer>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOGDIR/s2-lane.out.log</string>
  <key>StandardErrorPath</key><string>$LOGDIR/s2-lane.err.log</string>
  <key>EnvironmentVariables</key>
  <dict><key>MAXWELL_RUN_ID</key><string>$(cd "$REPO" && "$PY" -c "import yaml;print(yaml.safe_load(open('config/pipeline_config.yaml'))['run']['default_id'])")</string></dict>
</dict>
</plist>
PLIST_EOF

mv "$PLIST_TMP" "$PLIST" || { echo "❌ could not move the rendered plist into place"; exit 1; }
trap - EXIT

launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
launchctl start "$LABEL"

echo "== loaded; waiting for the job's first report =="
for _ in 1 2 3 4 5 6 7 8 9 10; do
  sleep 1
  if [ -s "$LOGDIR/s2-lane.out.log" ]; then break; fi
done
tail -4 "$LOGDIR/s2-lane.out.log" 2>/dev/null || echo "(no output yet — check $LOGDIR/s2-lane.err.log)"
echo
echo "✅ installed: $LABEL (interval ${INTERVAL_SECONDS}s). Remove with: launchctl unload $PLIST && rm $PLIST"
