# Schema inventory and integrity

Machine inventory: evidence/phase2/schema-inventory.json. It records 37 ORM tables and the actual freshly migrated synthetic SQLite schema: keys, indexes, uniqueness, tenant/provenance fields, intended PostgreSQL RLS, purpose and retention notes. Actual PostgreSQL catalog inventory is NOT EXECUTED and must be compared before qualification. schema_migrations is the additional migration-owned ledger.

Classification:
- Tenant-owned: cases, sessions, interactions, workflow_runs, human_tasks, knowledge snapshots/contents/documents/versions, outbox, evidence, connections, payments/reservations/budgets, daily_usage, receipts and platform tenant/customer/conversation records.
- Parent-scoped: messages via sessions/cases; workflow_steps via workflow_runs.
- Pre-auth lookups: api_keys, owner_accounts, tenants. Customer sessions have a narrow opaque-capability lookup exception.
- Global internal: execution_leases, rate_limit_buckets, worker_heartbeats, schema_migrations. Required API/worker service access is not merchant/global authorization; no blanket tenant RLS applied.
- Mixed intake: tenant requests scoped by RLS; anonymous intake may INSERT null-tenant rows but cannot read them through an application tenant context. Ops processing remains privileged later work.

003 adds indexes for tenant/provenance/created/id inbox paging, case/id message history, tenant/status/created knowledge lookups, tenant/status/available outbox work and tenant/session/created receipts. Existing tenant/day uniqueness and pending-task indexes retained. PostgreSQL EXPLAIN on 1000 synthetic cases is prepared in the dedicated runner; no plan executed or performance improvement claimed locally.

New foreign keys: knowledge_documents.active_version_id -> snapshots.id; knowledge_versions.id -> snapshots.id; knowledge_versions.document_id -> documents.id. Existing core FKs retained. No composite tenant FKs were added blindly. ORM validation checks parent tenant/customer and provenance. PostgreSQL triggers enforce case/session, message/session/case and workflow/case ownership plus document/version associations; new provenance enum checks and immutable transitions protect raw SQL. SQLite provenance guards use triggers, while broader parent validation is ORM/service-level. Those are not equivalent database guarantees.

Remaining gaps: comprehensive composite constraints across every historical table, raw-SQL SQLite parent enforcement, global-role privilege qualification, retention schedule, representative PostgreSQL plans and all concurrency outcomes. Existing interaction text retention remains 90 days; other authorized purge/retention policies need owner confirmation. Historical citations with unavailable content remain unavailable; soft-deactivated version bytes are retained until authorized retention processing.
