# Phase 2 database architecture

Working branch feat/backend-release, base 6754fbaa32c168d4b216d61741ccdd0c77ae6722. Phase1 diff, hashes and change inventory are preserved in evidence/phase2/phase1-preserved.patch and phase1-inventory.json. Original D2C/Resolv Edge workspace was not modified. Canonical lockfile and environment unchanged. Only applicable AGENTS.md is web/AGENTS.md; frontend-specific instructions were reviewed in Phase0 and frontend implementation remains unchanged.

Reproduced accepted baseline: 207 full-suite passes; deterministic release-gate 158 scoped passes plus ten synthetic scenarios. Baseline logs are separate from final logs. No paid model calls, live financial execution, deployment, push or merge.

`db/migrate.py` is the explicit migration authority. `db/session.py` builds API/worker connections from DATABASE_URL; migration CLI uses MIGRATION_DATABASE_URL if supplied. Production ensure_schema verifies revisions/tables/columns and rejects PostgreSQL superuser, BYPASSRLS, table ownership (including inherited ownership), schema CREATE and database CREATE privileges. It does not execute DDL. Development startup may initialize its explicitly configured local database.

`db/migrations_v3.py` is forward revision 003. SQL001 and migration002 are unchanged. Former unversioned repairs now execute once inside 003. Provenance uses authoritative persisted parents; no-origin operations are LEGACY. Stable document identities point to immutable snapshots/versions; retrieval follows tenant-scoped active pointers. Existing SQLAlchemy/FastAPI/RLS architecture retained. No Supabase Auth/Storage/Realtime/pgvector.

Database transaction boundaries cannot establish exactly-once external effects. Phase2 adds parent row locks around operator/customer case mutations and compare-and-swap version activation. PostgreSQL concurrency, roles, triggers, pooling and query plans have NOT EXECUTED locally. SQLite results do not qualify those properties.

Actual infrastructure: Docker shim reports unavailable WSL integration; psql/postgres/pg_ctl not installed; no listener found on 5432/55432. No staging project supplied. No system package installation, Docker configuration change or paid infrastructure provisioning performed. See Supabase runbook for exact owner setup steps.
