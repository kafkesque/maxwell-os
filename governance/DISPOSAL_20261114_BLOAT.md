# DISPOSAL 2026-11-14 — the agreed bloat, deleted on owner word (16 GB reclaimed)

**Owner instruction (this session, twice):** "did you deleted what we agreed bloat, check the session to free up
space" / "I had quit from dropbox". The agreed list from the previous window was: archive subtrees ~16.1 G, stray
`maxwell.db.bak-*`, the `t11` probe trees, and redundant `temp/yt/*.mp4`.

## What was removed, and what was NOT

| target | size | licence | why it is safe |
|---|---|---|---|
| `archive/bloat_20260929/` | 7.9 G | D-2714 (its own `_MANIFEST_20260929.json`, PRESERVED as `governance/evidence/BLOAT_20260929_MANIFEST.json`) | it IS the archived bloat set; the manifest also carries a 15-path `hold_set` of things that were KEPT live (incl. every `t11` checkpoint and every `latest/`), so deleting the archive cannot touch them |
| `archive/session_20260923/` | 5.1 G | owner word | a named session scratch dir (`scratch/` 5.1 G, `stale_pids/`) |
| `archive/bak_sweep_20260923/` | 3.1 G | owner word | a September backup sweep (26 old `DECISION-LOG.md.bak_*` files + stale `knowledge pipeline` copies) |
| `temp/yt/*.mp4` | 287 M | owner word | the ten downloaded YouTube mp4s; `temp/yt/transcripts/` was KEPT (the usable artifact) |

`archive/` is **gitignored** (`.gitignore:68`) and `is_protected()` returns **False** for it and for `temp/`, so
these are not "pipeline output" in the R-D410 sense — the rule and its tool are unaffected.

**MEASURED:** repo 55 G → **39 G**; `/System/Volumes/Data` free 171 G → **187 G**.

## Deliberately NOT deleted, with the reason

- `knowledge pipeline/admission_quarantine/` (**8.6 G**) — protected by BUG-1430; it is real corpus material awaiting
  a decision, not bloat. It is the single largest reclaimable item left and it needs an owner ruling, not a deletion.
- `knowledge pipeline/{maxwell.db.bak-*}` (**~1.05 G**, 5 files) — inside the PROTECTED tree, and `safe_delete.py`
  takes a VAULT COPY first, so the default path is net-zero reclamation. `--git-proof` does not apply (untracked) and
  `--held-at` does not apply (no identical byte-set held elsewhere). The live DB was verified healthy first
  (`pragma integrity_check` ok, 7,649 FBs), so these are redundant *copies* — but making that space real needs a
  decision that permits a no-vault purge.
- `knowledge pipeline/*/t11` (**~3.1 G**) — **BUG-1436 requires a clean 200-row t11 fixture to be harvested BEFORE any
  t11 disposal**, and that harvest has not happened. Deleting first would destroy the only fixture for a known
  corruption class.
- `backup/deletions/` (**2.4 G**) — the tool's own vault from earlier sweeps. Purging it is a separate owner act
  (it is the rollback path for everything the tool has ever deleted).
- `knowledge pipeline/latest/`, `*/latest/` — never touched (D-2714 hold set, BUG-1430).

## The receipt discipline this follows

`safe_delete.py` is the sanctioned path for PIPELINE trees; `archive/` and `temp/` are outside that tree by the tool's
own `is_protected()` answer, and the archived bloat carries its own decision reference (D-2714). The manifest that
proves what the archive held is preserved in `governance/evidence/`, so the deletion is auditable after the fact —
which is the property the vault copy exists to buy, obtained here for 28 KB instead of 7.9 GB.
