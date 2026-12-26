> Phase2A update: actual local PostgreSQL qualification now passed; see [current results](phase2a-qualification.md). Statements below describing unexecuted PostgreSQL reflect the earlier Phase2 audit. Supabase remains unconnected.

# Migration lifecycle and evidence

Lifecycle: 001_pilot -> 002_conversation_provenance -> 003_integrity_and_documents. Existing applied SQL001/Python002 were not rewritten. 003 folds in old tenant-column and nullable-interaction repairs, adds stable document/version tables and backfills each historical snapshot as a distinct document. It adds query indexes and provenance checks/immutability; PostgreSQL also gets parent-integrity and immutable-content triggers and expanded RLS.

`db/migrate.py`: explicit ledger, rejection of unknown revisions and non-prefix histories, serialized execution (SQLite BEGIN IMMEDIATE; PostgreSQL advisory transaction lock), transaction around the migration run, rollback on failure. Fresh bootstrap creates ORM tables and runs the retained SQL001 artifact under migration authority. Metadata bootstrap is retained for a new database; future migrations must remain forward revisions. No production startup create_all/repair execution. Migration CLI verifies schema after application; application startup verifies and fails for incomplete/incompatible schema.

`tests/platform/test_phase2_migrations.py` executed fresh SQLite, upgrades from synthetic 001 and 002, replay, failed migration rollback/retry, concurrent migration attempts using independent engines and incomplete/future revision rejection. Historical provenance remains LEGACY. These fixtures represent supported previous schemas, not a backup of customer data.

PostgreSQL fresh install, upgrades, failed DDL rollback, concurrent migration, trigger validation and restricted startup have NOT EXECUTED. Prepared CI runner is evaluation/check_postgres_phase2.py; it exercises actual restricted-role APIs/concurrency when infrastructure exists, but does not yet cover every requested PostgreSQL migration/restore scenario. No claim that every PostgreSQL migration case is implemented or passed.

Historical invalid case/session or workflow/case associations and invalid provenance cause migration failure for explicit reconciliation; no rows are silently relabeled or discarded. Backfill queries need an authorized migration role with RLS bypass for the data migration; never grant that role to API or frontend. PostgreSQL application privileges are independently checked at startup.
