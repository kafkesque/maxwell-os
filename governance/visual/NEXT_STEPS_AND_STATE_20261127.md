# Maxwell OS — Corrected State + Consequential Next Steps (2026-11-27)

> Visual summary to cut cognitive load. Grounded in live files this turn (verify-not-recall).

```mermaid
flowchart TD
    subgraph GOV["Governance (IN SYNC — no drift)"]
        R1["config/decisions.yaml<br/>1736 records"] --> GS["scripts/gov_sync.py<br/>--check PASSES"]
        R2["config/bug_status.json<br/>1593 total / 426 open"] --> GS
        R3["config/task_register.yaml<br/>286 total / 120 open"] --> GS
        GS --> F["derived .md faces"]
        WJ["MUTATION_JOURNAL.jsonl<br/>append-only receipts"] -.guards.-> GS
    end

    subgraph T390["T-390 source_quality consumer"]
        A["limb (a) S5<br/>verify_record.py:328<br/>DONE ✓"] 
        B["limb (b) S6 column<br/>OWNER-DEFERRED<br/>2026-11-18"]
    end

    subgraph T396["T-396 provenance stamp"]
        C["source_provenance.py<br/>+ stage0_convert.py:42<br/>LANDED, needs final proof"]
    end

    subgraph ORDER["Consequential next-step order"]
        S1["1. T-396 finish<br/>provenance stamp"]
        S2["2. T-390 limb(b)<br/>DEFERRED — skip"]
        S3["3. T-393 + T-412<br/>refuse garbage + scrambled"]
        S4["4. Arm R5<br/>Skywork-Critic-70B + MiniCheck"]
        S5["5. T-375+T-380+T-413<br/>additive corpus pass"]
        S6["6. T-399 → 7. T-418/424 → 8. T-398<br/>→ 9. gov EXTEND → 10. T-207/468/C1"]
        S1 --> S2 --> S3 --> S4 --> S5 --> S6
    end

    T390 --> ORDER
    T396 --> ORDER
```

## Corpus alignment — the noobproof answer

```mermaid
flowchart LR
    Q["445 source files<br/>redownload?"] --> N["NO — already have .md<br/>beside-artefacts"]
    Q2["what IS missing?"] --> M1["1,096 distinct bytes<br/>never converted (T-375)"]
    Q2 --> M2["555 works never<br/>chunked (T-380)"]
    Q2 --> M3["only 5 books need<br/>real re-download (T-399)"]
    FIX["FIX = additive pass<br/>separate run id, merge at S6<br/>NEVER re-chunk"]
    M1 --> FIX
    M2 --> FIX
```

## The one-line correction this turn surfaced

**T-390 was not "wide open"** — its S5 consumer (`verify_record.py`) is already live; only the S6 store
column remains, and the owner deferred it. The register's `--amend` machinery cannot express
"limb (a) done + limb (b) deferred" (it only narrows *faulted* cells), so the T-390 gate text is stale
by a mechanism limitation, not by neglect.
