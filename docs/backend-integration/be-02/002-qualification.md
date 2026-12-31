# BE-02.02 local qualification and reproduction

Date: 2026-12-31. Branch: `feat/be-02-knowledge-infrastructure`. Starting HEAD and fetched `origin/main`: `b3983b0b0b9891e28350096080cd09a6299202cc`. Migration 006 was free; no upstream knowledge schema conflict was present. No branch reconciliation or frontend modification was necessary. No applicable repository/ancestor AGENTS.md was found.

Read the [architecture decision](002-knowledge-infrastructure.md) for the schema, relational keys, compatibility choices and deferred activation boundary.

## Acceptance status

Accepted by the owner for local database infrastructure qualification on 2026-12-31, subject to documented production/runtime limitations; see the separate [acceptance record](002-acceptance.md). The owner provisioned the separate disposable database and restricted-role switching on 2026-12-31. The previously blocked fresh PostgreSQL installation, rollback/serialization and restricted-role CRUD/RLS gate now passed. This is not production deployment or runtime password/pool qualification. The existing lab remains at migration 005; the follow-up gate touched only `resolv_be02_schema_test`, now at migration 006.

No migrations were applied to hosted databases. No provider calls, embeddings, new retrieval path, worker, serving pointer, frontend, financial logic or production deployment was introduced. Existing embedding and chunking defects remain open.

## Files

| Status | File | Change |
|---|---|---|
| New | `db/knowledge_models.py` | Four canonical ORM models and database constraints/indexes. |
| New | `db/knowledge_types.py` | PostgreSQL/SQLite storage-expression compilation. |
| New | `db/migrations_v6.py` | Extension prerequisite, additive DDL, tenant RLS/grants, SQLite guards and schema verification. |
| Modified | `db/models.py` | Register/export models and tenant-qualified source candidate-key index. |
| Modified | `db/migrate.py` | Register 006, separate bootstrap from vector DDL, verify derived schema. |
| Modified | `pyproject.toml` | Add small `pgvector` Python SQLAlchemy adapter. |
| Modified | `uv.lock` | Pin adapter 0.4.2; retain existing resolved dependencies. |
| Modified | `requirements.txt` | Regenerate frozen hashed export. |
| New | `tests/platform/test_knowledge_infrastructure.py` | SQLite schema, migration and integrity tests with FK mode on/off. |
| New | `tests/platform/test_knowledge_infrastructure_postgres.py` | Guarded local PostgreSQL tests and explicit fresh/runtime gate. |
| Modified | `tests/platform/test_phase2_migrations.py` | Exclude 006 tables from the historical 001/002 fixture; preserve all existing assertions. |
| New | `docs/backend-integration/be-02/002-knowledge-infrastructure.md` | ADR and processor/publication boundaries. |
| New | `docs/backend-integration/be-02/002-qualification.md` | This evidence, inventory and reproduction guide. |

Excluded: pre-existing untracked `tests/api/test_be02_embedding_baseline.py`. It remains byte-for-byte unchanged and must not be staged. It observes unresolved defects; passing it does not prove they are fixed.

## Executed evidence

Environment: Python 3.12.16; SQLite 3.53.1; SQLAlchemy from the existing frozen lock; PostgreSQL 18.7 on local Unix socket, port 55432; operator-installed pgvector extension 0.8.1 in public; Python adapter 0.4.2. No GPU/model download or training was involved.

| Check | Actual outcome |
|---|---|
| First SQLite schema + existing migration run | 95 passed before fractional provenance/dimension cases were added. |
| Final focused schema/migration run, including transactional PostgreSQL lab | **112 passed, 1 skipped**. Includes 95 new SQLite cases, 11 PostgreSQL/module cases and 6 existing migration cases. |
| Existing knowledge suites + fetch tests | **70 passed**. The two API files contain the requested **32 existing knowledge tests**, all also included in the full run. |
| First full Python run | 703 passed; PostgreSQL test module was added subsequently. |
| Final full Python run with local PostgreSQL lab enabled | **720 passed, 1 skipped**, 39.72 s; 10,897 existing deprecation warnings. |
| Frozen dependency lock | `uv lock --check` passed. |
| Installed dependency compatibility | `uv pip check` passed, 126 packages checked. |
| Frozen requirements export | Dependency/hash body matched regenerated export; only the generated command header's output path differed. |
| Historical preservation | SHA256 comparison confirmed migrations 001–005, diagnostic scratch and `data/d2c_agent.db` unchanged. |
| PostgreSQL persistent state after lab tests | Four new tables absent; ledger still 001–005. All synthetic rows, DDL and new grants rolled back. |
| Native Windows / hosted CI / containers | Not executed or modified in this local increment. Existing PostgreSQL images require pgvector provisioning before adopting 006. |

Raw local logs are outside the repository under `/tmp/resolv-be0202-evidence/`; they are not publication artifacts. Counts above are fresh executions, not the audit's historical counts. The full suite includes the owner's 11 pre-existing diagnostic tests. Those assertions continue to observe the original behavior.

### SQLite coverage

- Fresh installation, ordered ledger and replay; concurrent `BEGIN IMMEDIATE` migration.
- 005 upgrade preserves exact source bytes, `chunks_json`, digest, versions, snapshot state, revision and active pointer; no derived backfill.
- Injected failure after 006 DDL rolls back tables, candidate-key index and ledger; recovery succeeds.
- Native composite FKs with `PRAGMA foreign_keys=ON`; equivalent new-table guards when legacy connections leave it off.
- Jobs, counters, leases, safe error enums and idempotency uniqueness.
- Sparse/hybrid configuration, hash syntax, dimension/counter bounds and multiple runs per source.
- Chunk ordering, provenance shapes, unknown mapping, invalid page/offset ranges and fractional counters/dimensions/provenance.
- Cross-tenant and mismatched source/run/chunk/model associations; parent restriction; duplicate embeddings; missing, invalid-length, nonnumeric, non-finite and zero vectors.
- Generated stored-text adapter and schema-verification failure on missing guard.

SQLite does not qualify PostgreSQL vector numeric behavior, full-text semantics, advisory locking or RLS.

### PostgreSQL evidence and limits

The enabled lab fixture connects only as non-superuser/non-BYPASSRLS `venkat` to **`resolv_be02_lab` on port 55432**. It checks the existing 005 ledger and takes the migration advisory lock. It seeds synthetic source data, flushes legacy deferred checks to emulate committed 005 data, builds 006 inside an outer transaction, verifies the schema and compares historical records/pointers. Fixture teardown rolls back the entire transaction and verifies that 006 tables and ledger entry did not persist.

Executed PostgreSQL cases cover vector storage and real `vector_dims`/non-finite/zero/dimension rejection, actual `TSVECTOR` query matching, multiple runs, FK association/uniqueness, forced-RLS tenant filtering and write denial **under the table owner**, legacy source immutability, absence of ANN indexes and fail-closed schema verification when RLS/FK/check/grant metadata is changed. There is also a controlled missing-extension prerequisite unit test. It is not a fresh database missing-extension integration test.

An initial test setup failed because PostgreSQL prohibits creating an index while seeded rows have pending deferred trigger events. The fixture now flushes those checks before migration, preserving normal constraint assertions and rolling the source fixture back afterward. Production upgrades operate on previously committed 005 rows; this was a fixture transaction issue, not a suppressed schema failure.

The initially skipped gate was `test_fresh_serialized_migration_rollback_replay_and_restricted_role`. It required an initially empty, separately named disposable database and permission to `SET LOCAL ROLE d2c_test_app`. At the initial run, `venkat` had neither CREATEDB nor that role membership, and existing synthetic test-password login was unavailable. The owner subsequently provisioned the database and granted INHERIT FALSE / SET TRUE membership; the gate has now passed. Owner-role forced-RLS checks were not substituted for restricted-role qualification.

The executed gate tested fresh failure rollback, two independent connections applying migrations with the advisory lock, ledger/replay, required schema verification, actual restricted-role flags and schema privileges, same-tenant CRUD, cross-tenant denial and absent tenant context. It uses SET LOCAL ROLE on a migration-authenticated local connection; it does not qualify runtime password authentication or production pooling.

## Post-provisioning follow-up: 2026-12-31

The existing local review commit remains `d2128d640eba6defe15bc231decf8869ac31e836`; no schema, migration or test code changed for this follow-up. Qualification documentation was updated locally without creating another implementation commit.

Verified database `resolv_be02_schema_test` was initially empty, owned by `venkat`, on port 55432 with pgvector 0.8.1. Confirmed `venkat` can SET ROLE `d2c_test_app`, membership has INHERIT FALSE and SET TRUE, and the restricted role remains NOSUPERUSER/NOBYPASSRLS.

Executed exactly:

```bash
BE02_PG_SCHEMA=1 uv run --frozen --no-sync pytest \
  tests/platform/test_knowledge_infrastructure_postgres.py::test_fresh_serialized_migration_rollback_replay_and_restricted_role \
  -q --disable-warnings
```

Result: **1 passed**, 9 warnings, 2.06 s; no failures or skips. This closes the previously skipped gate. The test exercised real restricted-role execution, not a mocked authorization result. It qualified same-tenant CRUD on all four new tables, tenant-scoped reads on all four tables, foreign-source and foreign-tenant run insert/update rejection, invisible foreign-row update/delete, and missing-context read/write denial. It did not exhaustively test every possible write payload against each table under the restricted role; the shared RLS policy and separate database integrity tests cover additional structural cases.

Post-run inspection confirmed ledger 001–006 and ENABLE/FORCE RLS on all four new tables in `resolv_be02_schema_test`. Synthetic fixtures remain there for owner inspection. Only read-only verification was performed against `resolv_be02_lab` in this follow-up: its ledger remains 001–005 and all four derived tables remain absent. Historical migration, diagnostic scratch and developer SQLite database fingerprints still match the pre-implementation baseline.

The previous full run remains **720 passed, 1 skipped**; it is not relabeled as a newly executed 721-test run. The formerly skipped test passed separately above. The fresh follow-up SQLite/migration and existing lifecycle run passed **133 tests**, 1,491 warnings, 16.28 s, with no failures or skips. Its command was `uv run --frozen --no-sync pytest tests/platform/test_knowledge_infrastructure.py tests/platform/test_phase2_migrations.py tests/api/test_batch3_knowledge.py tests/api/test_batch3_engineering_audit.py -q --disable-warnings`; it includes all 32 original knowledge lifecycle tests.

Remaining boundaries: runtime password authentication/connection pooling, native Windows, hosted CI/container pgvector provisioning, production rollout/capacity, worker execution, provider embedding calls, retrieval redesign and publication/index activation are not qualified by this schema increment. No hosted Supabase, production credentials, unrelated work or next-increment implementation was touched.

## Reproduction

From the integration checkout:

```bash
cd /home/venkat/projects/D2C-backend-integration
uv sync --frozen
uv lock --check
uv pip check

# Isolated SQLite regressions; conftest sets disposable DBs and disables paid calls.
uv run --frozen --no-sync pytest \
  tests/platform/test_knowledge_infrastructure.py \
  tests/platform/test_phase2_migrations.py -q --disable-warnings

# The original 32 knowledge lifecycle tests.
uv run --frozen --no-sync pytest \
  tests/api/test_batch3_knowledge.py \
  tests/api/test_batch3_engineering_audit.py -q --disable-warnings

# Transactional upgrade/integrity/owner-RLS checks; lab remains at 005 afterward.
BE02_PG_LAB=1 uv run --frozen --no-sync pytest \
  tests/platform/test_knowledge_infrastructure_postgres.py -q --disable-warnings

# Full suite, including available real PostgreSQL lab checks.
BE02_PG_LAB=1 uv run --frozen --no-sync pytest tests -q --disable-warnings
```

Without the explicit PostgreSQL flags, PostgreSQL-dependent cases are skipped with a reason. Do not report a default SQLite run as the complete PostgreSQL gate. Explicit flags cause connection/provisioning problems to fail, rather than silently skip.

### Owner provisioning for fresh-gate reproduction

The owner completed these administrative commands locally before the successful follow-up run. For reproduction, they target only the dedicated port-55432 cluster and a new disposable database; do not rerun database creation against the already populated test database. They neither repurpose the old script's `d2c_test` safety guard nor access hosted services.

```bash
sudo -u postgres createdb -p 55432 -O venkat resolv_be02_schema_test
sudo -u postgres psql -p 55432 -d resolv_be02_schema_test \
  -c 'CREATE EXTENSION vector WITH SCHEMA public;'
sudo -u postgres psql -p 55432 -d postgres \
  -c 'GRANT d2c_test_app TO venkat WITH INHERIT FALSE, SET TRUE;'
```

The dedicated restricted test role must already be NOSUPERUSER, NOBYPASSRLS, not a table owner or migration-role member and without schema CREATE. The test checks these privileges; it never elevates them. Membership above permits the local migration login to enter the *less privileged* test role without granting that role migration-owner authority. Use only for the local laboratory. After qualification, the owner may remove the test membership with `REVOKE d2c_test_app FROM venkat` if it was provisioned solely for this gate.

Then execute:

```bash
BE02_PG_LAB=1 BE02_PG_SCHEMA=1 uv run --frozen --no-sync pytest \
  tests/platform/test_knowledge_infrastructure_postgres.py -q --disable-warnings
```

The fresh gate refuses a database containing existing tables. Successful execution leaves its synthetic rows and 006 schema in **resolv_be02_schema_test** for inspection. To repeat fresh qualification, the owner must explicitly recreate **that disposable database only**, reinstall its extension, and rerun. Never drop or recreate `resolv_be02_lab`, a developer database or any hosted database to satisfy this gate.

### Migration operator contract

For an explicitly approved disposable PostgreSQL database with extension already provisioned:

```bash
MIGRATION_DATABASE_URL='postgresql+psycopg2://venkat@/resolv_be02_schema_test?host=/var/run/postgresql&port=55432' \
  uv run --frozen --no-sync python -m db.migrate
```

This example is for local operator use after owner review; it is not a production rollout command. Runtime application roles do not run migrations or install extensions. Production startup remains verification-only and must reject an unapplied 006 schema.

## Next increment proposal: BE-02.03

After owner review, define and qualify the processor/configuration/provenance interface and transactional indexing lifecycle. Design atomic job claims and fencing, bounded parsing/chunking, full count/dimension/hash validation and failure recovery before wiring any serving-index association. Publication/restore/delete/undo changes require one consistent transactional design and separate regression qualification. No BE-02.03 implementation has begun here.
