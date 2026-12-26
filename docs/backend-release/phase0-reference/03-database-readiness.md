# Database and Supabase readiness

Supabase is planned managed PostgreSQL only. Retain SQLAlchemy, FastAPI authority, PostgreSQL RLS, local Docker and PostgreSQL CI. No Supabase Auth/Storage/Realtime/pgvector migration, and no deployment cleanup executed.

## Schema and revision

35 ORM tables, full columns/types/FKs/indexes/unique constraints in evidence/schema-models.json. Examples: cases → sessions FK (db/models.py:56); messages → sessions (:88); workflow_runs → cases (:273), steps → runs (:298). Tenant-customer uniqueness (:222), conversation session/case uniqueness (:245), API key hash uniqueness (:407), tenant/provider uniqueness (:468), tenant/day quota uniqueness (:486), tenant/order payment uniqueness (:601).

Disk migration only db/migrations/001_pilot.sql. Fresh in-memory synthetic database initialized successfully and reports `001_pilot`. Existing customer/production database revision was NOT queried. No assumption that it matches code. db/migrate.py:28 applies boot SQL only when migration row count is zero, then performs unversioned column modifications and RLS; this is not a general ordered migration runner. Pending V3 schema additions include setup progress, test/live data provenance, pause actor/reason, intake decisions, policy versions/restore and incidents. No migrations applied to customer databases.

## Roles and RLS

Session configuration db/session.py:18 uses create_engine(pool_pre_ping=True), default SQLAlchemy sizing; no explicit pool_size/max_overflow/pool_timeout or statement timeout. SQLite disables check_same_thread; FK PRAGMA is not enabled here. SQLite does not enforce PostgreSQL RLS. Tests passing SQLite do not establish role isolation, row locks, concurrent update or PostgreSQL DDL correctness.

Production ensure_schema checks required tables and rejects rolsuper/rolbypassrls (db/session.py:86). Migration and app roles are not independently configured in this module; migration owner must apply DDL/RLS, app must be NOSUPERUSER NOBYPASSRLS with least privilege. Inspect grants, schema access and owner role under selected Supabase connection mode before deployment. Transaction-local app.tenant_id is installed after_begin (:51), preserving pooled boundary on each transaction. Customer session lookup temporarily uses app.customer_session_id under RLS; inspect under real app role.

RLS list db/rls.py:15 covers cases, interactions, snapshots, connections, workflow_runs, human_tasks, tool_calls, evidence, platform_events, daily_usage, knowledge_contents, operator_cases, outbox, challenges, evidence_files, customer_sessions, sessions, platform conversations/customers/tenants, receipts, payments, budgets and reservations. Child messages/workflow_steps use parent predicates (:89). Lookup api_keys/owner_accounts intentionally excluded before tenant resolution. Tables outside list needing explicit threat/grant audit: tenants, webhook_endpoints, webhook_deliveries, intake_requests, execution_leases, rate_limit_buckets, worker_heartbeats. Some are global internal tables; absence of RLS is not automatically a vulnerability, but must not imply merchant access. Nullable intake tenant and contact PII require special authorization and retention. Composite tenant-parent foreign keys are not generally present; application checks plus RLS need adversarial FK tests.

## Transactions and concurrency

- Approvals conditional pending-state update and resume/cancel outbox insertion in same commit (workflows/approvals.py:168).
- Daily usage conditional update and unique tenant/day with insert-race retry (controlplane/quota.py:26).
- Execution lease gating/fencing in workflows/engine.py:147 and workflows/lease.py; needs killed-worker and multi-process PostgreSQL tests.
- Evidence count limit is count then insert (customer.py:143), possible concurrent exceedance.
- Operator owner creation/status transitions (desk.py:157,:184) have no advertised version precondition; simultaneous claim/reply/release needs definition.
- External side effects cross transaction boundaries; lease/outbox do not imply exactly-once payment execution. Financial actions remain excluded.

## Qualification blockers

Docker CLI resolves to Windows shim, but `docker info` says Docker unavailable in WSL; psql/local server not found. PostgreSQL checks NOT EXECUTED. Exact existing CI entry: `POSTGRES_TEST_ADMIN_URL=<dedicated d2c_test admin URL> uv run python -m evaluation.check_postgres` (evaluation/check_postgres.py:13); script refuses other DB names and creates limited d2c_test_app. It checks pooled tenant reset, parent/child read isolation, forbidden writes and session lookup. Never run against customer or production databases. .github/workflows/product-integration.yml retains PostgreSQL integration job. Supabase TLS/pooling connectivity, migrations, grants and restore are UNVERIFIED, not ready for production qualification.
