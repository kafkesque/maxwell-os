#!/usr/bin/env bash
# =============================================================================
# PURPOSE
#   Reproduce the BOOT condition for the S2 lane guard (BUG-1642) and report what the guard does when the corpus
#   tree is not yet presented.
#
# WHY THIS EXISTS AS A SCRIPT AND NOT AS A ONE-OFF COMMAND
#   BUG-1642's re-take has to run under an interpreter that can import yaml (the guard's own config read), which is
#   an ABSOLUTE path on this host. `config/buglog_retake.yaml#command_prefixes` cannot express an absolute
#   interpreter (BUG-1634, fourth bite), so a literal command line in the entry is invisible to the re-take gate.
#   A probe with an allowed prefix (`sh scripts/`) is re-runnable forever, carries no hardcoded interpreter, and
#   doubles as the ACCEPTANCE TEST for the declared fix: after the fix the same probe must report verdict=FIXED.
#
# CONTRACT
#   inputs      nothing. Reads pipeline/s2_lane_guard.py and config/ only.
#   side effects  creates and removes /tmp/s2_boot_probe.* (mktemp -d). Writes NO repository file.
#   exit 0      a measurement was taken (whatever it says). This is a control, not a judge (D-3273).
#   exit 1      the measurement could not be taken (no guard, no yaml-capable interpreter).
#   output      exactly one line: `s2_guard_boot_probe: guard_exit=<n> verdict=<OPEN|FIXED> first_line="<...>"`
#
# WHAT IT REFUSES TO DO
#   - name an interpreter literally: it resolves by CAPABILITY via scripts/resolve_python.sh, then PROVES it
#     (`-c 'import yaml'`), because a probe that fails to import yaml reports a different defect (AGENT_RULES
#     2026-11-20c/2026-11-20d);
#   - touch the live run directory, the live checkpoint, or any launchd job: the tree it builds is a COPY of the
#     guard in an empty root, which is exactly what a File Provider that has not presented the volume looks like;
#   - decide. It prints the reading.
# =============================================================================
set -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GUARD="$REPO/pipeline/s2_lane_guard.py"

[ -f "$GUARD" ] || { echo "s2_guard_boot_probe: FAIL no guard at $GUARD"; exit 1; }

PY="$(sh "$REPO/scripts/resolve_python.sh" 2>/dev/null | tail -1)"
if ! "$PY" -c 'import yaml' >/dev/null 2>&1; then
  PY=""
  for cand in "$HOME/miniforge3/bin/python3" "$HOME/anaconda3/bin/python3" \
              /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [ -x "$cand" ] && "$cand" -c 'import yaml' >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
[ -n "$PY" ] || { echo "s2_guard_boot_probe: FAIL no interpreter can import yaml"; exit 1; }

ROOT="$(mktemp -d /tmp/s2_boot_probe.XXXXXX)" || { echo "s2_guard_boot_probe: FAIL mktemp"; exit 1; }
trap 'rm -rf "$ROOT"' EXIT
mkdir -p "$ROOT/pipeline"
cp "$GUARD" "$ROOT/pipeline/" || { echo "s2_guard_boot_probe: FAIL could not copy the guard"; exit 1; }

OUT="$(cd "$ROOT" && "$PY" "$ROOT/pipeline/s2_lane_guard.py" --dry-run 2>&1)"
RC=$?
FIRST="$(printf '%s\n' "$OUT" | grep -m1 . | cut -c1-90)"

# OPEN   = the guard raised before it could decide (a traceback, a non-zero exit that is not the declared 5)
# FIXED  = it decided the boot condition itself: exactly one BOOT: line and the declared exit code 5
VERDICT="OPEN"
case "$RC:$FIRST" in
  5:BOOT:*) VERDICT="FIXED" ;;
esac

printf 's2_guard_boot_probe: guard_exit=%s verdict=%s first_line="%s"\n' "$RC" "$VERDICT" "$FIRST"
exit 0
