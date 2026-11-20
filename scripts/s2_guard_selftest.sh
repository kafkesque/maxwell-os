#!/usr/bin/env bash
# =============================================================================
# PURPOSE
#   Run pipeline/s2_lane_guard.py's own mutant controls with the interpreter that can actually import them,
#   and print one line a register entry can cite (BUG-1643, BUG-1637, BUG-1639).
#
# WHY THIS IS A SCRIPT
#   The guard's controls need the repo interpreter (yaml, plistlib-in-stdlib, socket). Naming that interpreter in a
#   register entry would hardcode a user path (C12) and be invisible to the re-take gate
#   (`config/buglog_retake.yaml#command_prefixes` cannot express an absolute interpreter -- BUG-1634). A `sh scripts/`
#   invocation is prefix-allowed, carries no literal interpreter, and works from any shell.
#
# CONTRACT
#   inputs      nothing. Reads pipeline/s2_lane_guard.py and config/ only.
#   side effects  none beyond the guard's own selftest, which uses tempfile scratch and opens a loopback listener.
#                 It does NOT decide, PAUSE, RESUME or START anything: --selftest returns before _cfg().
#   exit 0      every declared control passed.
#   exit 1      at least one control failed, or no interpreter could import the guard.
#   output      `s2_guard_selftest: CONTROLS <passed>/<total>` plus the guard's own per-control lines.
# =============================================================================
set -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GUARD="$REPO/pipeline/s2_lane_guard.py"
[ -f "$GUARD" ] || { echo "s2_guard_selftest: FAIL no guard at $GUARD"; exit 1; }

PY="$(sh "$REPO/scripts/resolve_python.sh" 2>/dev/null | tail -1)"
if ! "$PY" -c 'import yaml' >/dev/null 2>&1; then
  PY=""
  for cand in "$HOME/miniforge3/bin/python3" "$HOME/anaconda3/bin/python3" \
              /opt/homebrew/bin/python3 /usr/local/bin/python3; do
    if [ -x "$cand" ] && "$cand" -c 'import yaml' >/dev/null 2>&1; then PY="$cand"; break; fi
  done
fi
[ -n "$PY" ] || { echo "s2_guard_selftest: FAIL no interpreter can import yaml"; exit 1; }

OUT="$(cd "$REPO" && "$PY" "$GUARD" --selftest 2>&1)"
RC=$?
printf '%s\n' "$OUT" | grep -E "^  (✅|❌)"
LINE="$(printf '%s\n' "$OUT" | grep -E "controls passed" | tail -1)"
echo "s2_guard_selftest: CONTROLS ${LINE:-<no control summary printed>}"
exit "$RC"
