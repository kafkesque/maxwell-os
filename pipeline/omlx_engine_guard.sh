#!/usr/bin/env bash
# =============================================================================
# PURPOSE
#   Keep the oMLX engine UP across reboots WITHOUT ever starting a second server.
#
# CONTRACT
#   inputs      engine host / port / bundle from config/engine.yaml, or the rendered
#               OMLX_ENGINE_* environment when launchd runs this copy outside the repo
#               (BUG-940: the Dropbox path is unreadable under TCC from launchd).
#   exit 0      the engine answers $URL - either it already did (nothing started) or this
#               run brought it up and it answered within WAIT_S.
#   exit 1      the engine still does not answer within WAIT_S. The caller must retry; the
#               launchd job declares KeepAlive {SuccessfulExit: false} for exactly this.
#   side effects  reads /health; when the port is silent it may terminate the app process
#               (only if it is ALIVE with no server, BUG-1373) and reopen the app. It never
#               writes a repository file and never edits the app's settings document.
#
# WHAT IT REFUSES TO DO
#   - start a server by any route other than the app itself (a blind "omlx-cli start" spawns a
#     duplicate managed server, BUG-802), so the app stays the single source;
#   - treat "app process alive" as "engine up" - the server runs inside the app and can be dead
#     while the app lives (BUG-1373);
#   - name a host, port, path or app name as a literal: every one of them is read from
#     config/engine.yaml or derived from it (C12).
# =============================================================================
# BUG-802 remedy, GUARDED. The engine must survive a reboot - but it must not be started
# TWICE. D2455/D2456 record that a blind start (omlx-cli restart / a bare "omlx start" while a
# managed server is already running) spawns a DUPLICATE managed server; guard_stacks_single_source.py
# exists to catch exactly that. A launchd job that always starts the engine would be that bug,
# wearing a LaunchAgent as a disguise.
#
# So the job runs THIS: if the engine already answers its own /health, the job exits 0 and does
# nothing at all. Only when nothing answers does it bring the engine up - through the app, which
# is the engine's single source on this machine (server.auto_start_on_launch = true).
#
# Exit 0 = the engine is up (or was already). Non-zero = it is not, and the job SHOULD be
# retried by launchd (the plist declares KeepAlive {SuccessfulExit: false} for exactly this).
#
# C12: no path, port or timeout is hardcoded here - everything comes from config/engine.yaml.
set -o pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"

# BUG-1538, MEASURED 2026-11-16: this read SWALLOWED its own failure. The heredoc `python3` died on a missing
# PyYAML, `read_cfg` returned the empty string for host, port AND bundle, and the guard then composed
# `URL="http://:/health"`, waited the full WAIT_S (120 s) and printed `FAIL: http://:/health did not answer within
# 120s` - a verdict about the ENGINE, arriving two minutes later, about a fault that was in THIS function. The engine
# was UP the whole time. So the read FAILS CLOSED now (C16): a non-zero child status or an empty value is a refusal
# that names the interpreter and prints the child's own stderr, and the CALLER checks it - an `exit` inside the
# `"$(read_cfg ...)"` subshell would only leave the outer script holding an empty variable, which is this same bug
# wearing a different hat.
# The interpreter is `python3` by default with an explicit override, the same shape as MAXWELL_ENGINE_WAIT_S below.
# It is NAMED in the failure message because the whole point is that the operator is told WHICH interpreter could not
# read this file; the path and the key still come from the arguments (C12: no second copy of either).
read_cfg() {
  local key="$1" py="${MAXWELL_PYTHON:-python3}" value err rc
  err="$(mktemp -t omlx_cfg)"
  value="$("$py" - "$REPO/config/engine.yaml" "$key" 2>"$err" <<'PY'
import sys, yaml
with open(sys.argv[1], encoding="utf-8") as handle:
    node = yaml.safe_load(handle)["engine"]
for part in sys.argv[2].split("."):
    node = node[part]
print(node)
PY
)"
  rc=$?
  if [ "$rc" -ne 0 ] || [ -z "$value" ]; then
    {
      echo "FAIL-CLOSED (C16, BUG-1538): could not read config/engine.yaml#$key with '$py' (rc=$rc)."
      echo "  This guard will NOT compose a URL out of an empty field: an empty host and port once produced"
      echo "  'http://:/health' and a 120 s wait, reported as a TIMEOUT of the ENGINE (BUG-1538)."
      echo "  The interpreter's own output follows - if it names no module, that interpreter cannot read YAML:"
      sed 's/^/    /' "$err"
    } >&2
    rm -f "$err"
    return 1
  fi
  rm -f "$err"
  printf '%s\n' "$value"
}

# BUG-940 fix: when launchd launches this script it lives OUTSIDE the repo (in ~/.omlx/), so the
# repo-relative config read would resolve to $HOME/config/engine.yaml (wrong) and any read of the
# repo's Dropbox path fails under TCC (Operation not permitted, exit 126). The installer renders the
# engine facts into EnvironmentVariables; when present they are authoritative and the repo is never
# read at runtime. The config-file fallback stays for a MANUAL run from inside the repo (the one home
# that owns these facts: config/engine.yaml).
if [ -n "${OMLX_ENGINE_HOST:-}" ] && [ -n "${OMLX_ENGINE_PORT:-}" ] && [ -n "${OMLX_ENGINE_BUNDLE:-}" ]; then
  ENGINE_HOST="$OMLX_ENGINE_HOST"
  ENGINE_PORT="$OMLX_ENGINE_PORT"
  ENGINE_BUNDLE="$OMLX_ENGINE_BUNDLE"
else
  # Each read is CHECKED: a refusal here must stop the guard, never hand it an empty field to compose a target from.
  ENGINE_HOST="$(read_cfg host)" || exit 1
  ENGINE_PORT="$(read_cfg port)" || exit 1
  ENGINE_BUNDLE="$(read_cfg bundle)" || exit 1
fi

# DEFENCE IN DEPTH (BUG-1538): the env-var branch validates its own three variables, so this check can only fire on a
# path that reached here empty - and if it ever does, the guard refuses instead of asking the network about a target
# that cannot exist. An empty component is not a default; it is a missing fact.
if [ -z "${ENGINE_HOST}" ] || [ -z "${ENGINE_PORT}" ] || [ -z "${ENGINE_BUNDLE}" ]; then
  echo "FAIL-CLOSED (C16, BUG-1538): engine host/port/bundle is empty (host='${ENGINE_HOST}' port='${ENGINE_PORT}' bundle='${ENGINE_BUNDLE}') - refusing to probe or start anything" >&2
  exit 1
fi

URL="http://${ENGINE_HOST}:${ENGINE_PORT}/health"
WAIT_S="${MAXWELL_ENGINE_WAIT_S:-120}"
GUI_APP="${ENGINE_BUNDLE%/Contents}"

if curl -s -o /dev/null -m 3 "$URL"; then
  echo "ok: the engine already answers $URL - nothing started (single-source preserved)"
  exit 0
fi

echo "engine is down ($URL silent) - bringing up $GUI_APP"
# BUG-1373, MEASURED 2026-11-09: the server runs INSIDE the menubar app process, so `open` on an app that
# is ALREADY RUNNING is a no-op - it activates the app and starts nothing. `POST /admin/api/server/restart`
# (supervisor=menubar) stops the server and leaves the app alive, so this guard retried `open` until its
# 120 s deadline, exited 1, was retried by launchd, and the engine stayed DOWN for 8 minutes until the app
# process was terminated and relaunched by hand (up in 6 s). Detect that shape by name and clear it.
# The process name is DERIVED from the bundle in config/engine.yaml; no app name is hardcoded (C12).
APP_PROC="$(basename "${GUI_APP%.app}")"
APP_PID="$(pgrep -x "$APP_PROC" 2>/dev/null || true)"
if [ -n "$APP_PID" ]; then
  echo "note: $APP_PROC is ALIVE (pid $APP_PID) with no server on $URL - terminating it so the relaunch can start one (BUG-1373)"
  kill -TERM $APP_PID 2>/dev/null || true
  for _ in $(seq 1 20); do
    pgrep -x "$APP_PROC" >/dev/null || break
    sleep 1
  done
fi
# BUG-941 restart route: `open -a <name>` is flaky; `open <full path>` reliably spawns the server.
open "$GUI_APP" || { echo "FAIL: could not open $GUI_APP"; exit 1; }
deadline=$(( $(date +%s) + WAIT_S ))
while [ "$(date +%s)" -lt "$deadline" ]; do
  if curl -s -o /dev/null -m 3 "$URL"; then
    echo "ok: the engine answers $URL after bringing up $GUI_APP"
    exit 0
  fi
  sleep 3
done
echo "FAIL: $URL did not answer within ${WAIT_S}s"
exit 1
