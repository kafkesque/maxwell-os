#!/usr/bin/env bash
# Install RAIL 3 (recalibration pins) + rail 4 (session-plan) + RAIL 0 (repo integrity) as a PRE-COMMIT hook,
# so a violation is REFUSED instead of reported (BUG-445). Rationale: a post-hoc check cannot un-commit.
# The hook path is resolved from GIT, never assumed: after the BUG-500 fix '.git' is a one-line pointer FILE,
# so 'cat > .git/hooks/pre-commit' would fail or write into the wrong place (audited 2026-09-25).
#
# THIS FILE IS THE HOOK'S ONLY HOME (BUG-526). The installed hook is a DERIVED artifact: `--check` re-derives
# it and byte-compares. Until this was added the strongest gates in the repository lived OUTSIDE version
# control and outside the worktree, where no rail could see them drift - hand-editing the installed hook, or
# leaving behind an older one, silently changed what the repository enforces. Same rule as
# scripts/check_bug_status.py: a derived artifact must equal its own re-derivation.
set -euo pipefail
cd "$(dirname "$0")/.."
git rev-parse --absolute-git-dir >/dev/null 2>&1 || { echo "FAIL install-git-hooks: git dir does not resolve"; exit 1; }
# THE HOOK'S PATH IS GIT'S OWN ANSWER (D-2687), never "$git_dir/hooks" - a PATH SHAPE. git decides with
# core.hooksPath (and a linked worktree's hooks live in the COMMON dir), so joining the git dir here can
# install a hook git never runs while --check confirms its bytes. MEASURED 2026-09-27. check_rail_registry.py
# puts the SAME question to git, so the installer and its verifier cannot disagree about WHERE the boundary is.
hook="$(git rev-parse --git-path hooks/pre-commit)"
case "$hook" in /*) ;; *) hook="$PWD/$hook" ;; esac   # git answers relative to the caller; the caller is the repo root
mkdir -p "$(dirname "$hook")"

render_hook() {
cat <<'HOOK'
#!/usr/bin/env bash
# BUG-1000 - the rails below shell a bare `python3`, so the interpreter they get is decided by PATH ORDER.
# MEASURED 2026-10-25: with PATH=/usr/bin:/bin the FIRST rail died on `No module named 'yaml'` and the commit
# was refused for the WRONG reason. This prelude prepends the directory of the interpreter the repository already
# PINNED (config/pipeline_config.yaml#run.python_bin) and PROVES it can import what the rails need; if it cannot,
# the diagnostic names the key, the value and the remedy. THE DECLARED LINES STAY BYTE-IDENTICAL on purpose:
# config/rail_registry.yaml#commit_boundary.must_contain names them literally, and rewriting them to "$PY" would
# turn that rail RED - a fix that breaks a checker is not a fix, so this prelude keeps both true at once.
PYDIR="$(sh scripts/resolve_python.sh --dir)" || exit 1
export PATH="$PYDIR:$PATH"
# RAIL 0 - refuse to commit THROUGH a repository whose git metadata a sync client has renamed (P0-A, BUG-400),
# or whose git dir still sits inside a sync domain (BUG-500). Strict on purpose: exit 2 (owner-owed conflict
# copies) also blocks, because a commit is the one act that makes a conflicted tree permanent.
python3 scripts/check_repo_integrity.py || exit 1
# RAIL 3 - refuse a commit that would make a digest-pinned measurement UNREPRODUCIBLE (BUG-526). The pin rule
# and its digests have ONE home (config/recalibration_pins.yaml via scripts/verify_recalibration_pins.py); this
# is that same home at the WRITE moment. It does NOT overreach: a commit naming no pinned artifact is tolerated
# even while the tree is RED - only the commit that MOVES a pinned artifact is refused.
python3 scripts/verify_recalibration_pins.py --staged || exit 1
# RAIL 5 - refuse a commit set that SPLITS a declaration from the only code that reads it (D-2669/BUG-562).
# The required lines of this hook are DECLARED in config/rail_registry.yaml#commit_boundary, so a line someone
# deletes is caught by check_rail_registry.py - this hook lives outside the synced tree (BUG-500), where no diff
# and no backup would show it.
python3 scripts/check_declaration_consumers.py --staged || exit 1
# RAIL 6 - refuse a commit that lands a deep-tier file with no cross-family reviewer APPROVE (R5, BUG-1106).
# The LLM call is a PRE-STEP the agent runs (python3 scripts/r5_review_gate.py --file <rel>); this rail only
# VERIFIES the verdict exists in governance/r5_reviews.jsonl, so a commit never blocks on a model being served.
python3 scripts/check_r5_verdicts.py --staged || exit 1
# RAIL 7 - refuse a commit that lands the decisions registry with no governed-write receipt (BUG-796). An
# in-place edit outside write_guard changes the registry's bytes without leaving a post-image in the mutation
# journal, so the handoff attribution control reddens - but only AFTER the fact. This rail asks the AUTHORITY
# (handoff.last_governed_write) whether the registry's LIVE bytes carry a receipt, and refuses the commit when
# they do not: the bypass is stopped at the door instead of diagnosed a day later.
python3 scripts/check_registry_receipt.py --staged || exit 1
# RAIL 8 - refuse a commit whose live task gate names a command that does not exist, or prices work with no
# receipt (T-367 / BUG-1363). The reader is scripts/check_gate_oracle.py; the README-shaped version of this fix
# is a rail that runs only when a human remembers, which is what BUG-482 names. It acts only when
# config/task_register.yaml is staged (the condition lives in the script, where a selftest proves it), its NOTES
# never fail a commit, and its tolerated-fault ceiling is declared in config/gate_oracle.yaml where the reader
# refuses to let it be RAISED. Measured before wiring: 0 faults over 78 live rows.
python3 scripts/check_gate_oracle.py --staged || exit 1
# RAIL 9 - refuse a commit that would PUBLISH a registry which is not its own canonical rendering (BUG-1390).
# The ladder already ran `write_guard.py --check-style` and `task_register.py --check`, so four commits landed a
# re-rendered config/task_register.yaml and the fault was diagnosed twenty minutes later, after publication. The
# subject here is the STAGED blob and not the file on disk (D-3273): the bytes a commit publishes are the index
# bytes, so a worktree reading would pass a registry re-rendered on disk but never re-staged - this bug's own shape
# one layer over. The population (config/artifact_ownership.yaml#document_style.checked) and the comparison
# (write_guard.checked_style_faults) are READ, never restated (C12/C21).
python3 scripts/check_registry_style.py --staged || exit 1
# RAIL 10 - refuse a commit whose ROWS ENTERING config/task_register.yaml no instrument can read (D-3521/BUG-1506).
# MEASURED 2026-11-15: 32 rows with a gate the birth gate REFUSES got in anyway, each verified at its own commit,
# because the writer's gate is invisible to the register's second route (the editor). The birth gate was real for
# the caller and absent for the file, so the debt rose 61 -> 94 against a SHRINK-ONLY ceiling of 61 and no lawful
# act could satisfy it. This asks the DELTA only - a NEW row must pass the same PURE predicate the writer asks, and
# a row present in both may not lose a command - never the corpus, which is the ceiling's own judgement (D-3518).
python3 scripts/check_task_decidability.py --staged || exit 1
# RAIL 11 - refuse a commit that would change a file's REVIEW CLASS and not say so (T-461/D-3561). MEASURED
# 2026-11-18: D-3560 grew scripts/resolve_route.py 91,107 -> 102,224 bytes, past the deep-tier WHOLE-FILE review cap
# of 100,000 chars, so its verdict could only be drawn with `--scope diff` - and the commit landed anyway. The tree
# learned it at the NEXT ladder run, one act later, from a rail that had existed since T-461/BUG-1543 and ran only
# there. THE SAME ACT THEN SPLIT THE FILE (76,922 bytes, class back to whole-file), so the number above is the record
# of what this line was built to refuse, not the file a reader will find. The subject is the INDEX (the blobs a
# commit publishes, D-3273), the cap and the declarations are READ from
# config/r5_review_gate.yaml (C12), and it writes nothing: a declared `cause: cap` is rc 0 and prints its why, so
# this refuses a SILENT class change and never a DECLARED one.
python3 scripts/check_review_class.py || exit 1
# RAIL 12 - refuse a commit that DECLARES a door point/hook/call_site in config/*.yaml whose caller by SYMBOL does
# not exist in any .py file (BUG-1669/BUG-1675). The ingest door declared two screening points and ZERO were wired,
# so the strong post-S0.5 identity screen never ran and no instrument noticed. This line is the JOIN BUG-1675
# ordered: a declaration naming a caller that does not exist is a FAULT at the door, not a document. It reads the
# WORKTREE (a whole-tree invariant, like check_repo_integrity), not the staged index.
python3 scripts/check_declared_call_points.py || exit 1
# RAIL 13 - refuse a commit that breaches the C12 shrink-only ceiling (config/pipeline_config.yaml
# #config_audit.unchecked_hardcoded: ceiling 0) — the instrument (pipeline/config_audit.py --check-unchecked
# --strict) ran on the LADDER but not at the door, so a new hardcoded value landed green (BUG-1674). The wrapper
# forwards the strict check and propagates a non-zero instrument exit: a RED instrument is a RED boundary.
python3 scripts/check_config_audit.py || exit 1
# RAIL 14 - refuse a commit whose claim surfaces cite a D-/BUG-/T- token that resolves in NO canonical register
# (D-2978/D-2986/BUG-761). The ID-slop audit that reported "26 D-numbers cited-but-nowhere" measured with a
# dash-requiring regex that read config/decisions.yaml as 1,045 records when it holds 1,736 (691 hyphenless
# `id: D2000` records were invisible), so 21 of the 26 were a MEASUREMENT defect, not debt. The census is now
# ZERO dangling citations (config/id_resolution.yaml#report_only: false), so a new dangling citation is FATAL
# (D-3034); the flip to FATAL was a one-line config edit (C12). Reads the WORKTREE (a whole-tree invariant, like
# check_repo_integrity), not the staged index.
python3 scripts/check_id_resolution.py || exit 1
# RAIL 4 - refuse a commit whose staged paths are outside the session plan. Never bypass with --no-verify.
exec python3 scripts/check_session_plan.py --staged
HOOK
}

if [ "${1:-}" = "--check" ]; then
  tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
  render_hook > "$tmp"
  [ -f "$hook" ] || { echo "FAIL git-hooks: $hook is NOT installed - run: bash scripts/install_git_hooks.sh"; exit 1; }
  if cmp -s "$tmp" "$hook"; then echo "ok git-hooks: the installed pre-commit hook equals its re-derivation"; exit 0; fi
  echo "FAIL git-hooks: $hook DIFFERS from scripts/install_git_hooks.sh - the installed enforcement is not the declared one:"
  diff "$tmp" "$hook" | head -20 || true
  echo "   -> re-install: bash scripts/install_git_hooks.sh   (then re-run this check)"
  exit 1
fi

render_hook > "$hook"
chmod +x "$hook"
# SELF-VERIFY (R5, world-acting script): the hook is a derived artifact living OUTSIDE the synced tree (BUG-500),
# so a silent partial write or a lost exec bit would disarm the commit boundary with no diff and no backup to show
# it. Re-derive and byte-compare the just-written hook, and prove the exec bit, before announcing success.
render_hook | cmp -s - "$hook" || { echo "FAIL install-git-hooks: the hook write does not equal its re-derivation - a partial write would silently disarm the commit boundary"; exit 1; }
[ -x "$hook" ] || { echo "FAIL install-git-hooks: the hook is not executable - git silently skips a hook it may not execute (D-2687)"; exit 1; }
echo "installed $hook"
python3 scripts/check_session_plan.py --staged
