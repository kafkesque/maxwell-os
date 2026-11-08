"""BUG-1335 acceptance test on the LIVE store: is the served answer's first k rows the first k
of a larger answer?

The defect: the served pool used to be sized FROM the caller's `limit`, so a k=10 ask searched a
50-wide candidate set and a k=20 ask searched a 100-wide one. A wider ask therefore searched a
SUPERSET and could promote a document the narrower ask never held, so top(10) was not
top(20)[:10] and recall@10 was a property of the harness's -k.

This drives the SERVED path (`pipeline.retrieve.search`) at several k on the same store and the
same golden set, and reports the prefix property per query. Zero model calls, zero network.
Writes temp/bug1335_prefix_<tag>.json so the measurement is a receipt, not a claim.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO: Path = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from pipeline.pipeline_paths import RERANK_POOL_WIDTH  # noqa: E402
from pipeline.retrieval_benchmark import GOLDEN_PATH, _load_golden  # noqa: E402
from pipeline.retrieve import get_conn, search  # noqa: E402

KS: tuple[int, ...] = (5, 10, 20)
TAG: str = sys.argv[1] if len(sys.argv) > 1 else "after"

if TAG == "before":
    # Re-install the PRE-D-3386 body so the same store, the same goldens and the same served path
    # are measured under the old instrument. Without this the "before" would be a memory, not a
    # measurement (D-3273), and the two receipts would not be device-matched.
    import pipeline.retrieve as _r

    _r._rerank_pool_size = lambda limit: min(max(limit * 5, 20), 100)  # type: ignore[assignment]
    print("MODE: before — the limit-coupled pool is re-installed for this process only")


def ids_at(conn, text: str, k: int) -> list[str]:
    """The served answer's fb_ids at `k`, in served order."""
    rows = search(conn, text, limit=k)
    return [str(r.get("fb_id") or r.get("id") or "") for r in rows]


def main() -> int:
    """Report the prefix property for every golden query at several k."""
    queries = _load_golden(GOLDEN_PATH)
    if not queries:
        print("golden set empty or unreadable")
        return 1
    qkey = "query" if "query" in queries[0] else next(
        (k for k in queries[0] if "quer" in k.lower() or "text" in k.lower()), None
    )
    print(f"golden: {len(queries)} quer(ies); text key = {qkey!r}; served pool width = {RERANK_POOL_WIDTH}")

    conn = get_conn()
    per_query: list[dict] = []
    violations: int = 0
    pairs: int = 0
    try:
        for i, q in enumerate(queries):
            text = str(q[qkey])
            got = {k: ids_at(conn, text, k) for k in KS}
            row: dict = {"i": i, "text": text, "lens": {str(k): len(v) for k, v in got.items()}}
            bad: list[str] = []
            for a in range(len(KS) - 1):
                for b in range(a + 1, len(KS)):
                    small, large = KS[a], KS[b]
                    pairs += 1
                    if got[small] != got[large][:small]:
                        bad.append(f"k={small} vs k={large}")
                        violations += 1
            row["violations"] = bad
            per_query.append(row)
            print(f"  [{i + 1}/{len(queries)}] {'OK  ' if not bad else 'FAIL'} {text[:56]!r}"
                  + ("" if not bad else f"  <-- {len(bad)} pair(s)"))
    finally:
        conn.close()

    out = REPO / "temp" / f"bug1335_prefix_{TAG}.json"
    out.write_text(json.dumps({
        "tag": TAG, "pool_width": RERANK_POOL_WIDTH, "ks": list(KS),
        "queries": len(queries), "pairs_checked": pairs, "violations": violations,
        "per_query": per_query,
    }, indent=2), encoding="utf-8")

    print(f"\nPREFIX PROPERTY: {pairs - violations}/{pairs} pair(s) hold; {violations} violation(s)")
    print(f"READING: {len(queries) - sum(1 for r in per_query if r['violations'])}/{len(queries)} quer(ies) "
          f"return a top-k that IS the prefix of a larger answer at width {RERANK_POOL_WIDTH}")
    print(f"receipt: {out.relative_to(REPO)}")
    return 0 if violations == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
