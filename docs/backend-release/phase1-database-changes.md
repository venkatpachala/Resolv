# Phase 1 persistence changes

Base: 6754fbaa32c168d4b216d61741ccdd0c77ae6722. No existing customer database or production infrastructure used. Run `uv run --frozen python -m db.migrate` with an authorized migration role against an explicitly selected database before API/worker startup. Do not run migrations from the frontend or app user. Existing legacy create_all/001/repair behavior remains; full migration modernization belongs to Phase 2.

## Ordered migration 002_conversation_provenance

`db/migrate.py:51` adds ordered migration dispatch backed by schema_migrations; `db/migrations_v2.py` applies 002. One transaction per migration; PostgreSQL advisory transaction lock serializes new migration execution. It adds non-null VARCHAR(16) provenance plus indexes to customer_sessions, sessions, cases, messages, interactions, workflow_runs and delivery_outbox. Existing rows receive LEGACY, never an assumed LIVE/TEST label. The migration checks column existence and creates indexes IF NOT EXISTS; ledger prevents repeated execution. Fresh ORM tables have the column, upgrade adds it; tests cover old synthetic rows and replay. PostgreSQL syntax and actual execution remain unqualified.

`db/models.py` uses LIVE ORM defaults for new records; db/session.py registers before_flush assignment from server-only provenance scope (controlplane/provenance.py). Production startup now checks migration 002 is recorded. TEST scope is set only by authenticated test entry points. Session/case reuse is filtered by current provenance (memory/service.py); test customer references are isolated. TEST delivery enqueue is suppressed and drain excludes TEST. Reset expires exactly the selected TEST capability, retaining historical evidence and LIVE records.

LIVE dashboard excludes LEGACY and TEST cases. Inbox exposes LEGACY with an explicit provenance field for review, not a claim they are LIVE. Historical DailyUsageRow has no provenance; dashboard labels historical usage unverified. New TEST requests bypass the existing live daily counter and use separately counted TEST interactions. No retroactive rewriting of historical quota rows.

## Existing stores reused

- PlatformTenantRow.config_json.brand_settings: website, hours/timezone, greeting, colour, position alongside legacy settings. No parallel tenant configuration store. Unsafe logo upload/storage not implemented.
- PlatformTenantRow.config_json.policy_assistant_active: independent policy state; never stamps live_enabled_at or sandbox_passed_at. Tenants using this new flag cannot gain legacy live tools through tenant_tools_live.
- CaseRow.tool_results_summary.handoff: id, unverified contact/order reference, reason, timestamp, request id. Does not modify order_id or authentication.
- OperatorCaseRow, MessageRow, PlatformEventRow: existing takeover/reply/resolution and audit attribution.
- ChatReceiptRow: namespaced reply idempotency receipt; body hash and committed response in same transaction as message/outbox. Legacy clients without Idempotency-Key remain non-idempotent.
- IntakeRequestRow: merchant pending read-only order-check request; deterministic tenant-scoped primary identity handles duplicate creation. No privileged approval endpoint implemented.
- KnowledgeSnapshotRow/KnowledgeContentRow: text uses existing normalized chunks and durable corpus, pdf=b'' marks a non-PDF source. Metadata identifies source_type=text/category. Reingestion of text explicitly refuses before deleting active content. Immutable versions/restore are not implemented.
- InteractionRow.metadata.retrieval_evidence: available server retrieval metadata; merchant projection verifies tenant, snapshot and chunk against stored content. Historical strings remain unstructured, without invented identifiers.

## Outstanding integrity qualification

SQLite handoff concurrent updates, operator claim/release races, parent-provenance inheritance outside request scope, direct worker resumes, data-retention behavior, and PostgreSQL role/RLS/DDL/pooling need further qualification. Test notifications are suppressed, but this does not certify every legacy transport and worker crash scenario. No check constraints or composite tenant foreign keys added in this phase. Startup legacy repairs remain a Phase 2 migration task. Supabase Auth, Storage, Realtime and pgvector unchanged.
