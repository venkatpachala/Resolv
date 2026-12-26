# Phase4A reproduced baseline

Full accepted baseline reproduced:346 tests,297 scoped release-gate tests and10 scenarios; optional HTTP/multi/retrieval scopes remain skipped. Baseline logs and command wall times are in evidence/phase4a. Existing PostgreSQL16 container was absent (restorePG17 container remained stopped); an existing local postgres:16 image was used to recreate only the dedicated disposable d2c_test service on127.0.0.1:55432.

A real fresh-bootstrap issue was diagnosed: migration004 creates role-specific policies only for roles already provisioned; the old checker created its app role after migrations. The first reset test therefore failed closed under RLS. Only this phase's new synthetic d2c_test was reinitialized after role creation. evaluation/check_postgres.py now provisions the restricted fixture role before migrations; no accepted migration or RLS predicate was weakened. Initial failed evidence remains private/sanitized and local-baseline-deviation.json records the cause. Subsequent actual restricted-role/security/migration regressions pass.

SQLite development and PostgreSQL production behavior are separate. Production uses durable shared rate limits; development uses existing in-process limits. Early development-mode PostgreSQL observations are retained as exploratory, not substituted for production-behavior comparisons. An initial production benchmark setup lacked the explicit mock Shopify API-version setting; it was corrected without provider access. Distinct synthetic peers avoid unrelated benchmark processes sharing one testclient IP bucket; limit values/checks remain unchanged.

Phase3A reference was38.348s/94SQL/34transactions for new chat and33.174s/77SQL/30transactions for existing chat. Current before runs reproduce the high-overhead pattern and existing30-transaction path, not identical historical wall time. Minute-window rate inserts and initial lease creation change statement counts. Model/tool behavior is deterministic, corpus is identical, sessions are server generated, and first chat/case creation excludes earlier session-capability issuance/fixture setup.

First-use and warm observations are separate. First-use follows imports/fixtures and is not a cold OS/database server. Dedicated cold_connection_pool probes discard idle client connections before the measured request; they do not evict hosted database caches or emulate cold deployment. New independent primary staging repeats supplement the eleven-workload pilot. Sample counts are explicit; small-sample P95 is descriptive, no reliable P99/SLA/production throughput claim.

| Environment | Operation | Warm N before/after | P50 before s | P50 after s | SQL before/after | Transactions before/after |
| --- | --- | --- | --- | --- | --- | --- |
| sqlite | new_conversation | 3/3 | 0.109 | 0.087 | 47/40 | 32/26 |
| sqlite | existing_conversation | 3/3 | 0.092 | 0.079 | 40/35 | 28/24 |
| sqlite | knowledge_retrieval | 3/3 | 0.002 | 0.002 | 2/1 | 1/1 |
| sqlite | authentication | 3/3 | 0.038 | 0.015 | 18/4 | 3/1 |
| sqlite | dashboard | 3/3 | 0.042 | 0.026 | 27/12 | 6/3 |
| sqlite | inbox | 3/3 | 0.048 | 0.029 | 42/9 | 6/3 |
| local | new_conversation | 3/3 | 0.142 | 0.12 | 90/77 | 34/28 |
| local | existing_conversation | 3/3 | 0.195 | 0.142 | 77/68 | 30/26 |
| local | knowledge_retrieval | 3/3 | 0.006 | 0.003 | 3/2 | 1/1 |
| local | authentication | 3/3 | 0.037 | 0.012 | 21/5 | 3/1 |
| local | dashboard | 3/3 | 0.081 | 0.021 | 33/15 | 6/3 |
| local | inbox | 3/3 | 0.07 | 0.02 | 48/12 | 6/3 |
| staging | new_conversation | 1/1 | 32.701 | 24.346 | 92/77 | 34/28 |
| staging | existing_conversation | 1/1 | 29.732 | 22.386 | 81/68 | 30/26 |
| staging | knowledge_retrieval | 1/1 | 0.897 | 0.916 | 3/2 | 1/1 |
| staging | authentication | 1/1 | 4.55 | 1.222 | 21/5 | 3/1 |
| staging | dashboard | 1/1 | 10.03 | 4.022 | 33/15 | 6/3 |
| staging | inbox | 1/1 | 10.655 | 3.404 | 42/12 | 6/3 |
| staging-primary | existing_conversation | 2/2 | 32.851 | 23.25 | 79/70 | 30/26 |
| staging-primary | new_conversation | 2/2 | 34.591 | 25.989 | 92/78 | 34/28 |
| staging-final | authentication | 1/1 | 4.55 | 1.232 | 21/5 | 3/1 |
| staging-final | existing_conversation | 1/1 | 29.732 | 26.827 | 81/68 | 30/26 |
| staging-final | new_conversation | 1/1 | 32.701 | 29.795 | 92/77 | 34/28 |

Machine-readable before-after.json/csv, request-metrics.json/csv, stage-metrics.csv and benchmark-run-inventory.json are authoritative computed records. Every raw benchmark.json preserves per-request wall/CPU/query/stage data. The loaded canonical baseline is the accepted Phase3A checkpoint, not a silently reverted worktree.
