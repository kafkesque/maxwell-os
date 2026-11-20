#!/usr/bin/env bash
# =============================================================================
# PURPOSE
#   Move the corpus-lane guard OUT of the GUI login session and into the SYSTEM domain.
#   This is the repair for BUG-1637:  pipeline/s2_lane_guard.py was installed as a LaunchAgent in
#   gui/501, and a LOGOUT destroys gui/501 — so the guard died with the lane it was built to
#   resurrect. MEASURED 2026-11-19/20: logout at 23:57:39 -> lane SIGTERM at 23:58:52 (exit -15) ->
#   launchd "Could not find job with label com.maxwellos.s2-lane" at 01:00:51, 03:57:48, 07:00:51,
#   10:00:51 -> the guard next ran at login, 10:19:37, and resumed the lane. 9 h 20 m lost, and the
#   guard was absent for exactly the window it exists for.
#
#   A guard must live in a domain that SURVIVES the failure it guards against. Logout and reboot are
#   the two failures; gui/<uid> survives neither, user/<uid> survives logout only and cannot be
#   bootstrapped without root (MEASURED 2026-11-20: `launchctl bootstrap user/501 <plist>` ->
#   "Bootstrap failed: 5: Input/output error / Try re-running the command as root"). The system
#   domain survives both. Hence sudo, once, by hand.
#
# CONTRACT
#   inputs      config/pipeline_config.yaml :: stage2_lane_guard.interval_seconds (C12; no default here),
#               run.default_id, the interpreter from scripts/resolve_python.sh, and this repo's root
#               derived from the script's own location.
#   exit 0      the daemon answered a TCC probe, is loaded in the system domain, and `launchctl print
#               system/<label>` shows it. The GUI agent is retired (moved aside, not deleted).
#   exit 1      any step failed, OR the TCC probe failed. On a failed probe NOTHING is changed: the GUI
#               agent stays exactly as it was. A smaller capability is better than a broken one.
#   side effects  writes /Library/LaunchDaemons/com.maxwellos.s2-lane.plist and, on success only,
#               renames ~/Library/LaunchAgents/com.maxwellos.s2-lane.plist to *.retired-<stamp> so a
#               login cannot reload it. TWO HOMES WOULD BE TWO GUARDS, and two guards can both decide
#               DEAD in the same second (BUG-802's shape on one checkpoint).
#
# WHAT IT REFUSES TO DO
#   - install before the probe passes. A LaunchDaemon runs with a DIFFERENT TCC subject than a GUI
#     agent; MEASURED 2026-11-19 under gui/501: `ls` of the repo root is denied but importing repo
#     modules, running a repo .py by absolute path, listdir/glob of the run dir and writing into it all
#     succeed (BUG-940 was about exec, not reads). That measurement does NOT transfer to the system
#     domain, so it is re-measured here rather than assumed (D-3273: a verdict may not claim more than
#     its instrument).
#   - start a lane unconditionally. The daemon runs the same guard, which answers ALIVE if EITHER a lane
#     process exists OR the checkpoint moved inside the supervisor's own kill bar, and PAUSED first.
#   - keep the GUI agent alive "just in case". That is the double-start race this file exists to end.
#
# MANUAL INSTRUCTION (the one thing a human must do)
#   From the repo root:
#       sudo bash pipeline/install_s2_lane_daemon.sh
#   Read the probe block it prints. `PROBE: PASS` may proceed; `PROBE: FAIL` means this tree cannot be
#   reached from the system domain and the daemon must NOT be installed — send me the JSON it prints.
# =============================================================================
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="com.maxwellos.s2-lane"
PROBE_LABEL="com.maxwellos.s2-lane-probe"
DAEMON_PLIST="/Library/LaunchDaemons/$LABEL.plist"
#: RUN_USER FIRST: everything below depends on it. Under `sudo` the environment is not the owner's.
RUN_USER="${SUDO_USER:-$(id -un)}"
#: THE OWNER'S HOME, NOT $HOME. Under `sudo`, $HOME is /var/root, so a path written to "$HOME/Library/..." would
#: land in /var/root/Library — a directory the daemon cannot write its log into, and NOT the place the real agent
#: plist lives, so the old home would never be retired. Measured hazard, fixed before the first privileged run.
RUN_HOME="$(eval echo "~$RUN_USER" 2>/dev/null || true)"
[ -n "$RUN_HOME" ] && [ -d "$RUN_HOME" ] || RUN_HOME="$HOME"
AGENT_PLIST="$RUN_HOME/Library/LaunchAgents/$LABEL.plist"
LOGDIR="$RUN_HOME/Library/Logs/maxwell"
GUARD="$REPO/pipeline/s2_lane_guard.py"
CFG="$REPO/config/pipeline_config.yaml"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

say() { printf '%s\n' "$*"; }
die() { printf '❌ %s\n' "$*" >&2; exit 1; }
#: Run a command as the lane's user. `sudo -u` is only used when we are actually root, so --dry-run as the owner
#: does not stop at a password prompt (measured: the first real run reached line 78 and could not go further).
as_user() { if [ "$(id -u)" -eq 0 ] && [ "$(id -un)" != "$RUN_USER" ]; then sudo -u "$RUN_USER" "$@"; else "$@"; fi; }

# ---- 0. --dry-run: prove every non-root step WITHOUT root --------------------
# Added after the first real run failed at the config read on bash 3.2. A script whose failure can only be
# discovered by typing a password is a script that has not been tested. This mode runs the same code path up to
# the first privileged act and then stops: no bootout, no /Library write, no probe daemon.
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    -h|--help) say "usage: sudo bash pipeline/install_s2_lane_daemon.sh [--dry-run]"; exit 0 ;;
    *) die "unknown argument: $arg (only --dry-run is accepted)" ;;
  esac
done

# ---- 0b. root, or say plainly what to type -----------------------------------
if [ "$DRY_RUN" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
  die "this installer must run as root (it writes /Library/LaunchDaemons). Run: sudo bash pipeline/install_s2_lane_daemon.sh"
fi
if [ "$DRY_RUN" -eq 0 ] && [ "$RUN_USER" = "root" ]; then
  die "SUDO_USER is root; refusing to guess whose repository this is. Run it with sudo from your own account."
fi

# ---- 1. the interpreter first: /usr/bin/python3 has no yaml, and under sudo the PATH is not yours ----
PY="$("$REPO/scripts/resolve_python.sh" | tail -1)"
[ -x "$PY" ] || PY="$(command -v python3 || true)"
[ -x "$PY" ] || die "no interpreter resolved"
#: The resolved interpreter MUST be able to import yaml, or the daemon dies at its first config read. Under sudo
#: the PATH is root's secure PATH, so `resolve_python.sh` can legitimately answer /usr/bin/python3, which has no
#: third-party packages. Measured: that is exactly the class of failure that stopped the first run at line 78.
if ! "$PY" -c 'import yaml' >/dev/null 2>&1; then
  for cand in "$RUN_HOME/miniforge3/bin/python3" "$RUN_HOME/anaconda3/bin/python3" /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [ -x "$cand" ] && "$cand" -c 'import yaml' >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
"$PY" -c 'import yaml' >/dev/null 2>&1 || die "the resolved interpreter ($PY) cannot import yaml — the daemon would fail at its first config read; pass a working python3 in PATH"
[ -f "$GUARD" ] || die "guard missing: $GUARD"

# ---- 1b. every value comes from one home (C12) -------------------------------
# BASH 3.2: macOS ships /bin/bash 3.2.57, and `sudo bash` resolves to it (root's secure PATH does not include
# /opt/homebrew/bin). `mapfile`/`readarray` are bash 4 builtins and DO NOT EXIST here — measured 2026-11-20 on
# this host: `mapfile: command not found`. So this reads with a command substitution and `sed`, which are 3.2-safe.
[ -f "$CFG" ] || die "config missing: $CFG"
CFG_OUT="$("$PY" - "$CFG" <<'PYEOF'
import sys, yaml
cfg = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
block = cfg.get("stage2_lane_guard") or {}
if "interval_seconds" not in block:
    sys.exit("config/pipeline_config.yaml has no stage2_lane_guard.interval_seconds")
print(int(block["interval_seconds"]))
print(str((cfg.get("run") or {}).get("default_id", "")))
PYEOF
)" || die "could not read stage2_lane_guard.interval_seconds / run.default_id from $CFG (is $PY able to import yaml?)"
INTERVAL_SECONDS="$(printf '%s\n' "$CFG_OUT" | sed -n '1p')"
RUN_ID="$(printf '%s\n' "$CFG_OUT" | sed -n '2p')"
[ -n "$INTERVAL_SECONDS" ] && [ -n "$RUN_ID" ] || die "empty config values (interval='$INTERVAL_SECONDS' run_id='$RUN_ID') — check stage2_lane_guard.interval_seconds and run.default_id in $CFG"
case "$INTERVAL_SECONDS" in ''|*[!0-9]*) die "interval_seconds is not an integer: '$INTERVAL_SECONDS'";; esac

say "repo      $REPO"
say "user      $RUN_USER (the daemon runs as this user, so file ownership stays barn:staff)"
say "interp    $PY"
say "run_id    $RUN_ID"
say "interval  ${INTERVAL_SECONDS}s"

# ---- 2. the guard must pass its own controls before it may run unattended ----
say ""
say "== guard selftest (21 controls, incl. the engine-refusal pair) =="
as_user "$PY" "$GUARD" --selftest || die "the guard failed its own controls — refusing to install"

if [ "$DRY_RUN" -eq 1 ]; then
  say ""
  say "🟡 DRY-RUN: stopping before the first privileged act. Nothing was written, booted out, or installed."
  say "   would write:    $DAEMON_PLIST"
  say "                   UserName=$RUN_USER  StartInterval=${INTERVAL_SECONDS}s  Program=$PY $GUARD"
  say "   would retire:   $AGENT_PLIST -> *.retired-$STAMP (one home only, in the same transaction)"
  say "   would probe:    TCC from inside the system domain, and REFUSE to install on a failed probe"
  say "   would load:     launchctl bootstrap system $DAEMON_PLIST"
  exit 0
fi

# ---- 3. TCC probe, IN the system domain, before anything is adopted ----------
say ""
say "== probe: can a system-domain job reach this tree? =="
PROBE_JSON="/tmp/maxwell_s2_daemon_probe.json"
PROBE_PY="/tmp/maxwell_s2_daemon_probe.py"
rm -f "$PROBE_JSON" "$PROBE_PY"
cat > "$PROBE_PY" <<'PYEOF'
import json, os, pathlib, subprocess, sys
repo = pathlib.Path(sys.argv[1]); run = pathlib.Path(sys.argv[2]); out = pathlib.Path(sys.argv[3])
# BUG-1641: the FIRST version of this probe imported pipeline/stamp.py by file path WITHOUT putting the repo on
# sys.path, so `from pipeline.x import y` inside it raised ModuleNotFoundError and the probe reported
# `PROBE: FAIL -> import_stamp` — a false refusal that said "the system domain cannot reach this tree" when in
# fact it could read, list and write it. The repo goes on sys.path BEFORE anything is imported.
sys.path.insert(0, str(repo))
r = {"uid": os.getuid(), "repo": str(repo), "run": str(run),
     "xpc_service": os.environ.get("XPC_SERVICE_NAME", ""), "sys_path_head": sys.path[0]}
def rec(k, fn):
    try: r[k] = fn()
    except BaseException as e: r[k] = "ERR %s: %s" % (type(e).__name__, e)
rec("repo_exists", lambda: repo.exists())
rec("repo_listdir", lambda: len(os.listdir(repo)))
rec("run_listdir", lambda: len(os.listdir(run)))
rec("ckpt_bytes", lambda: (run / "checkpoint.jsonl").stat().st_size)
rec("segids_bytes", lambda: (run / "checkpoint.jsonl.segids").stat().st_size)
def _import_guard():
    import importlib.util
    spec = importlib.util.spec_from_file_location("s2_lane_guard_probe", repo / "pipeline" / "s2_lane_guard.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return True
rec("import_guard", _import_guard)
def _guard_dryrun():
    # THE SUBJECT, not a proxy: run the exact command the daemon will run, as this domain's process.
    p = subprocess.run([sys.executable, str(repo / "pipeline" / "s2_lane_guard.py"), "--dry-run"],
                       cwd=str(repo), capture_output=True, text=True, timeout=120)
    head = (p.stdout or p.stderr or "").strip().splitlines()
    return {"rc": p.returncode, "head": head[0][:160] if head else ""}
rec("guard_dryrun", _guard_dryrun)
def _write():
    t = run / ("PROBE_DAEMON_%d.tmp" % os.getpid())
    t.write_text("probe\n"); n = t.stat().st_size; t.unlink(); return n
rec("write_run_dir", _write)
rec("caffeinate", lambda: __import__("shutil").which("caffeinate"))
out.write_text(json.dumps(r, indent=1))
PYEOF
cat > "/tmp/$PROBE_LABEL.plist" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$PROBE_LABEL</string>
  <key>UserName</key><string>$RUN_USER</string>
  <key>ProgramArguments</key><array>
    <string>$PY</string><string>$PROBE_PY</string>
    <string>$REPO</string><string>$REPO/knowledge pipeline/stage2_extract/$RUN_ID</string>
    <string>$PROBE_JSON</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>/tmp/maxwell_s2_daemon_probe.out</string>
  <key>StandardErrorPath</key><string>/tmp/maxwell_s2_daemon_probe.err</string>
</dict></plist>
PLIST_EOF
launchctl bootout "system/$PROBE_LABEL" 2>/dev/null || true
launchctl bootstrap system "/tmp/$PROBE_LABEL.plist" || die "could not bootstrap even the probe daemon"
for _ in $(seq 1 30); do [ -f "$PROBE_JSON" ] && break; sleep 1; done
launchctl bootout "system/$PROBE_LABEL" 2>/dev/null || true
rm -f "/tmp/$PROBE_LABEL.plist" "$PROBE_PY"
if [ ! -f "$PROBE_JSON" ]; then
  say "PROBE: FAIL — the daemon never produced a result. stderr:"
  cat /tmp/maxwell_s2_daemon_probe.err 2>/dev/null | head -20 || true
  die "nothing was changed; the GUI agent is still in place"
fi
say "probe said:"; cat "$PROBE_JSON"; say ""
PROBE_RC=0
as_user "$PY" - "$PROBE_JSON" <<'PYEOF' || PROBE_RC=$?
import json, sys
r = json.load(open(sys.argv[1]))
need = {"ckpt_bytes": int, "run_listdir": int, "write_run_dir": int, "import_guard": bool}
bad = [k for k, t in need.items() if not isinstance(r.get(k), t)]
if r.get("caffeinate") is None: bad.append("caffeinate")
gd = r.get("guard_dryrun")
if not isinstance(gd, dict) or gd.get("rc") not in (0, 3):
    bad.append("guard_dryrun(rc=%s)" % (gd.get("rc") if isinstance(gd, dict) else gd))
print("PROBE: PASS" if not bad else "PROBE: FAIL -> " + ", ".join(bad))
if not bad:
    print("  the guard itself ran in the system domain: rc=%s  %s" % (gd["rc"], gd["head"]))
sys.exit(0 if not bad else 4)
PYEOF
if [ "$PROBE_RC" -ne 0 ]; then
  say ""
  say "The system domain cannot reach this tree as $RUN_USER. Not installing: a guard that cannot read"
  say "the checkpoint would answer DEAD forever and start a second lane (BUG-802's shape)."
  say "The GUI agent is untouched. Send the JSON above for a decision on the next home."
  exit 1
fi

# ---- 4. retire the GUI agent, ONE home only ---------------------------------
say ""
say "== retiring the GUI agent (it dies with a logout — that is the defect) =="
launchctl bootout "gui/$(id -u "$RUN_USER")/$LABEL" 2>/dev/null || true
if [ -f "$AGENT_PLIST" ]; then
  mv "$AGENT_PLIST" "$AGENT_PLIST.retired-$STAMP"
  say "   moved aside: $AGENT_PLIST.retired-$STAMP"
fi
if launchctl print "gui/$(id -u "$RUN_USER")/$LABEL" >/dev/null 2>&1; then
  die "the GUI agent is still loaded after bootout — two homes would be two guards; stopping here so you can inspect"
fi

# ---- 5. install the daemon (C6: temp -> fsync -> rename, then read back) -----
mkdir -p "$LOGDIR"
chown "$RUN_USER" "$LOGDIR" 2>/dev/null || true
TMP_PLIST="$(mktemp "$DAEMON_PLIST.XXXXXX")"
cat > "$TMP_PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<!-- BUG-1637 repair. A guard must live in a domain that survives the failure it guards against.
     Logout destroys gui/<uid>; the system domain survives logout AND reboot. Installed $STAMP by
     pipeline/install_s2_lane_daemon.sh; interval and run_id are read from config/pipeline_config.yaml
     at install time (C12), never hardcoded in the guard. -->
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>UserName</key><string>$RUN_USER</string>
  <key>GroupName</key><string>staff</string>
  <key>ProgramArguments</key><array>
    <string>$PY</string><string>$GUARD</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>RunAtLoad</key><true/>
  <key>StartInterval</key><integer>$INTERVAL_SECONDS</integer>
  <key>ThrottleInterval</key><integer>60</integer>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOGDIR/s2-lane.out.log</string>
  <key>StandardErrorPath</key><string>$LOGDIR/s2-lane.err.log</string>
</dict></plist>
PLIST_EOF
chown root:wheel "$TMP_PLIST"; chmod 644 "$TMP_PLIST"
sync; mv -f "$TMP_PLIST" "$DAEMON_PLIST"
grep -q "<string>$GUARD</string>" "$DAEMON_PLIST" || die "C6 read-back failed: $DAEMON_PLIST does not name the guard"

# ---- 6. load and verify ------------------------------------------------------
launchctl bootout "system/$LABEL" 2>/dev/null || true
launchctl bootstrap system "$DAEMON_PLIST" || die "bootstrap failed — inspect: launchctl print system/$LABEL"
sleep 3
launchctl print "system/$LABEL" | sed -n '1,12p'
say ""
say "== last guard lines =="
tail -6 "$LOGDIR/s2-lane.out.log" 2>/dev/null || say "   (no output yet — the first run may still be starting)"
say ""
say "✅ installed: system/$LABEL (survives logout and reboot)"
say "   re-take (run as $RUN_USER, no sudo):"
say "     launchctl print system/$LABEL | head -12"
say "     launchctl list | grep s2-lane"
say "     python3 pipeline/s2_lane_guard.py --dry-run; echo rc=\$?   # 0=ALIVE 3=DEAD"
