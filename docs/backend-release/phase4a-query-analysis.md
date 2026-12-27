# Phase4A query analysis

Ranked full fingerprints, calling source lines, execution counts, cumulative/median/max driver time, purpose/review and failures are in query-patterns-ranked.json/csv. These are observed distributions over the recorded workload mix; compare equal workloads before interpreting total time.

| Pattern | Executions | Driver cumulative s | Purpose | Action |
| --- | --- | --- | --- | --- |
| 75a919ac7f22a693 | 400 | 131.517 | transaction-local security context | RETAIN: reduce redundant transactions, never remove RLS GUC binding |
| a65a79592d1210f5 | 68 | 11.079 | application persistence/metadata | Inspect source; no blanket removal authorized |
| 94141074f3b2a5fe | 64 | 10.472 | transaction-local security context | RETAIN: reduce redundant transactions, never remove RLS GUC binding |
| 340072cf9c13f0c2 | 64 | 10.063 | application persistence/metadata | Inspect source; no blanket removal authorized |
| 6cf0145114aa616c | 48 | 9.491 | persisted authentication or account state | Consolidated internal reads; GET/HEAD snapshots only; fresh sensitive writes |
| 8cd48f63b6b86cb4 | 48 | 8.468 | persisted authentication or account state | Consolidated internal reads; GET/HEAD snapshots only; fresh sensitive writes |
| 01fa13b95946c8d2 | 42 | 6.935 | application persistence/metadata | Inspect source; no blanket removal authorized |
| 7227e05fc699aeca | 37 | 6.662 | application persistence/metadata | Inspect source; no blanket removal authorized |

## Measured root causes and changes

- Authentication resolved an owner session three times per GET, including duplicate disabled-state/account reads within each lookup. Request-local read reuse plus preloaded credential inputs reduces local production session lookup21→5 statements and3→1 transactions. Sensitive writes retain fresh persisted checks.
- Database-backed tenant config was loaded through three successive sessions, repeating tenant/platform reads. A single authorized join builds the same contract/settings snapshot. No cross-request tenant cache was added.
- create_session/create_case/log_chat_turn committed then refreshed rows, opening an additional transaction solely for return DTO materialization. Flush/DTO/commit now completes each operation in one short transaction with generated defaults available.
- Session metadata save and case-link insertion were separate transactions. They now share one UOW; an injected link failure verifies both metadata/link rollback while earlier case creation remains an intentional durable checkpoint.
- Inbox projected owner/latest message/latest workflow per case (3N). Three bounded page-association queries replace the fan-out; selected-case tenant checks, RLS and pagination remain. Tests match old/new projections and bound query growth over eleven cases. Workflow created_at ties now have deterministic id ordering.
- Successful active-version retrieval unnecessarily performed a separate managed-existence read. The active join proves existence; empty results still check managed state before any legacy fallback. Sparse/dense ranking algorithms are unchanged.

GUC initialization remains per transaction, provenance parent reads remain security-relevant, and quotas/receipts/leases/approvals/outbox checkpoints were retained. Five customer capability reads remain across established write boundaries: eliminating them without stale-authority/fencing changes is deliberately deferred. Bounded durable history is still read after the incoming message, not replaced by a lossy summary.

## Actual PostgreSQL plans

Runtime roles d2c_test_app and resolv_app executed safe EXPLAIN ANALYZE SELECTs for inbox, sessions, active knowledge and usage on synthetic data. Plan node/index names, estimated/actual rows, timing and buffer counts are saved in query-plans-local/queries.json and query-plans-staging/queries.json. Predicate literal values are excluded. Staging server execution was approximately0.045–0.124ms on this small fixture, while held-connection SELECT1 driver time was about0.146s median. This supports a repeated-interaction problem, not a demonstrated missing-index/server-scan bottleneck. No index was added blindly. Large-tenant/corpus plans remain unqualified.

Independent transport-probes.json records five TCP-connect samples: staging median0.1577s versus local about0.0001s. This frontdoor handshake sends no credentials or SQL and does not weaken runtime TLS. It is separate from SQL execution.

The held-connection probe includes server/driver/pooler/network; it is not isolated physical network RTT. Actual driver query, commit, rollback and acquisition timings distinguish costs without assigning one exclusive cause to networking. Pre-ping is retained.
