"""The decisions register's routes, plans and controls - ONE WRITER, MANY PLANNERS.

`scripts/recompute_decision_summary.py` is the `writer_of_record` for config/decisions.yaml, its
derived census and config/decisions_policy.yaml (config/artifact_ownership.yaml), and its writer name
is DERIVED from its own path. A module that performed the write would derive a SECOND identity and the
declaration would stop being a proof. Therefore: modules here may READ the world and return a plan, a
problem list or a proof; the entry point performs every write, and --selftest asserts it.

THE CONTRACT IS DATA, NOT PROSE. `WRITES_ALLOWED` is the package's own statement that no module may
write, and the entry point's known-answer controls JOIN it: the control fails if a future edit flips it,
so the split cannot quietly re-acquire a second writer (T-221, BUG-1185).
"""
from __future__ import annotations

#: False, and read by a control: a module here may read the world and return a plan or a proof, but it
#: may NOT write. The write belongs to the one file whose own path derives `WRITER` (D-2693/BUG-583).
WRITES_ALLOWED: bool = False
