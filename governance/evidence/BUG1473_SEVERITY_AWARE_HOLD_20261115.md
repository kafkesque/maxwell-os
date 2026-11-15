# BUG-1473 — severity-aware source gate: design + measured blast radius (2026-11-15)

**Status: NOT APPLIED. Awaiting R5.** Exact patch below; nothing landed.

## 1. The defect, stated precisely

`pipeline/source_quality.py::load_census` keeps **one field per book**: `rec["class"]`. It never reads
`severity` or `lossy`. `classify()` then holds a bundle only when every resolved class is in
`reconcile.materially_corrupted = [STUB, SCRAMBLED]`. A `DIRTY_LOSSY` book has **class `DIRTY`**
(severity is the second axis), so it is not in that set and its bundle is stamped `SERVABLE`.

The two axes are orthogonal by design: *class* says which rule fired, *severity* says how much damage
the firing represents. A gate that reads only the first axis cannot see the second, so "characters were
irreplaceably destroyed" and "there are 11 markup lines" are indistinguishable to it.

## 2. Measured blast radius (S1.5 checkpoint `corpus-pass-20261112`, 17,905 clusters with sources)

Applying the severity-aware rule to the same data, no re-run:

| transition | clusters |
|---|---|
| `SERVABLE` → `SERVABLE_LABELLED` (only-DIRTY sources: served, labelled, not certifying) | **5,432** |
| `SERVABLE` → `SERVABLE_CERTIFIED` (a CLEAN/CLEAN_MINOR source is present) | 3,879 |
| `MIXED_SOURCE` → `SERVABLE_CERTIFIED` | 926 |
| **`SERVABLE` → `HELD_ALL_CORRUPT`** | **202** |
| `MIXED_SOURCE` → `HELD_ALL_CORRUPT` | 12 |
| `SERVABLE` → `MIXED_SOURCE` | 9 |
| unchanged (`UNRESOLVED`, already held) | 7,445 |

**Verified cause of the 202:** every one of them has a source-severity profile of exactly
`('DIRTY_LOSSY',)` — 100 % of their sources carry irreversible character loss, and all of them are
served today. (Example: `cluster_1465`–`1471`, all from *Advanced Typography — From Knowledge to
Mastery*.) So the leak is not theoretical and it is not small: **202 clusters of destroyed-character
text are live as trusted knowledge.**

The 5,432 `SERVABLE_LABELLED` rows are a *label* change, not a hold: they keep serving, but stop
counting as certifying.

## 3. The rule (three-level lattice, no threshold, no tunable)

Certifying is a property of a single source; certification of a bundle is a set predicate. There is no
ratio to fit, which is why this cannot drift with corpus size (the reason the current predicate is
already a set predicate):

| severity of one source | is it certifying? | why |
|---|---|---|
| `CLEAN`, `CLEAN_MINOR` | **yes** | artifacts are cosmetic (≤ 10 hits); characters intact |
| `DIRTY` (non-lossy, > 10 hits) | **no, but servable** | measurable artifacts, characters intact → may serve, may not certify |
| `DIRTY_LOSSY` | **no** | characters irreplaceably destroyed |
| `SCRAMBLED` | **no** | reading order unknown; the text may say the opposite of what it appears to say |
| `STUB` | **no** | there is no content |

Bundle states: any certifying source → `SERVABLE_CERTIFIED`; else any uncertifiable source →
`MIXED_SOURCE`; else all uncertifiable → `HELD_ALL_CORRUPT`; no source resolved → `UNRESOLVED`
(served, D-2957: absent is not zero).

`SERVABLE_LABELLED` is a **new value** and must be added to `config/source_quality_census.yaml →
gate.values` (C12 — never hardcode it).

## 4. Exact patch — `pipeline/source_quality.py`

```diff
@@ def load_census
-def load_census(cfg: dict[str, Any], fold: Callable[[str], str]) -> dict[str, str]:
-    """Load {folded_book_key: class} from the census report (BOM-tolerant, one JSON object per line)."""
+def load_census(cfg: dict[str, Any], fold: Callable[[str], str]) -> dict[str, str]:
+    """Load {folded_book_key: SEVERITY} from the census report.
+
+    BUG-1473: this used to keep `rec["class"]` only, so a DIRTY_LOSSY book (class DIRTY) was
+    indistinguishable from a book with 11 markup lines, and 202 clusters of destroyed-character text
+    were stamped SERVABLE. Severity is the axis that says how much damage the class represents, so
+    severity is what the gate must read. `rec.get("severity") or rec["class"]` keeps an old census
+    readable (fail-safe: an old row still gates on its class) without a silent default.
+    """
     ...
     out: dict[str, str] = {}
     with open(path, encoding="utf-8-sig") as f:
         for line in f:
             ...
             rec = json.loads(line)
-            out[fold(os.path.basename(rec["rel_path"]))] = rec["class"]
+            out[fold(os.path.basename(rec["rel_path"]))] = rec.get("severity") or rec["class"]
     return out
@@ def classify
-    if all(cls in corrupt for cls in resolved):
-        return values["held"], basis
-    if any(cls in corrupt for cls in resolved):
+    if any(sev in certifying for sev in resolved):
+        return values["servable"], basis                      # a certifying source present
+    if all(sev in uncertifiable for sev in resolved):
+        return values["held"], basis                          # nothing may certify
+    if any(sev in uncertifiable for sev in resolved):
         return values["mixed"], basis
-    return values["servable"], basis
+    return values["labelled"], basis                          # all DIRTY: served, never certifying
```

with, read from config at the call site (C12 — no literal sets in the module):

```yaml
# config/source_quality_census.yaml
gate:
  certifying:    [CLEAN, CLEAN_MINOR]
  uncertifiable: [STUB, SCRAMBLED, DIRTY_LOSSY]
  values:
    servable: SERVABLE                 # legacy value, still emitted for SERVABLE_CERTIFIED callers
    labelled: SERVABLE_LABELLED        # NEW: characters intact, artifacts present
    mixed: MIXED_SOURCE
    held: HELD_ALL_CORRUPT
    unresolved: UNRESOLVED
```

## 5. Callers that must change in the same commit

| caller | change |
|---|---|
| `pipeline/stage4_merge.py:~1514` | the fourth value must be handled: `SERVABLE_LABELLED` serves but must not be written to the certified tier, and must not count as independent corroboration |
| `pipeline/stage5_verify.py` evidence-eligibility | an FB whose only sources are `SERVABLE_LABELLED` is verified, never certified |
| `config/source_quality_census.yaml` | add `certifying`, `uncertifiable`, `values.labelled` |
| any receipt/summary that counts `SERVABLE` | must count `SERVABLE_CERTIFIED` and `SERVABLE_LABELLED` separately, or the receipt silently changes meaning |

## 6. Acceptance tests

1. A bundle whose sources are all `DIRTY_LOSSY` → `HELD_ALL_CORRUPT` (the 202-cluster case).
2. A bundle with one `CLEAN` + one `SCRAMBLED` → `SERVABLE_CERTIFIED` (one source certifies — unchanged
   in spirit from today's predicate).
3. A bundle with one `SCRAMBLED` + one `DIRTY` → `MIXED_SOURCE` + `SERVABLE_LABELLED` is **not**
   returned; `MIXED_SOURCE` wins, because a scrambled source may invert meaning.
4. A bundle with sources all `DIRTY` → `SERVABLE_LABELLED`, and the row is **not** counted as certified.
5. A census row with no `severity` key → falls back to `class`, and a `SCRAMBLED` old row still holds.
6. Re-running the gate on the same clusters produces the same counts as §2 (5,432 / 3,879 / 926 / 202 /
   12 / 9) — the receipt that the patch implemented the measured rule, not a lookalike.

## 7. What this deliberately does NOT do

- It does **not** repair anything. 202 clusters become held, not fixed; holding is recoverable (D-2630:
  held rows go to a sidecar, nothing is deleted).
- It does **not** re-run S4. The gate is re-evaluated on the next S4 pass over the affected clusters.
- It does **not** decide whether `DIRTY` should serve at all. That is a separate, larger question
  (`SERVABLE_LABELLED` is deliberately the conservative middle: serve, but never certify).
- It does **not** fix the upstream cause: 19 of the 24 DIRTY_LOSSY books can be re-extracted losslessly
  (D-3488/BUG-1478), and that is the *repair*; this gate is only the *containment*.
