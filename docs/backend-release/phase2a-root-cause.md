# Phase 2A: reproduced failure and correction

Original reproduction: evidence/phase2a/original-failure.log. Initial state was inspected first (initial-state.txt): PostgreSQL16.16, dedicated d2c_test, revisions001/002/003, one session/case from the previous attempted fixture. No cleanup/reset was performed. New checker fixtures use fresh UUIDs, so existing synthetic rows were preserved.

## Diagnosis before correction

At evaluation/check_postgres.py's original lines51–58, current authenticated transaction tenant is A. The new CaseRow deliberately declares tenant B but points at tenant A's session. That session is visible to the restricted application role in tenant A's transaction. controlplane/provenance.py:55 compares the proposed child's tenant B against the persisted parent's tenant A and raises `ValueError('Cross-tenant parent association')` during before_flush, before INSERT reaches PostgreSQL.

This is an intentional forbidden association, not a corrupt positive fixture or a legitimate operation rejected by RLS. RLS does not hide the required parent in this particular test. The checker incorrectly catches only DBAPIError, so the correct ORM rejection escapes and aborts the suite before its intended database assertion. The earlier same-tenant session/case/message fixture successfully committed.

## Correction

Only qualification/test code changed; provenance validation and application authorization were not relaxed. The negative assertion now requires exactly the expected ORM ValueError. Separate SQLAlchemy Core INSERTs bypass only ORM before_flush, retaining restricted-role PostgreSQL RLS and triggers:

1. Tenant-B child attached to tenant-A parent in tenant-A context is rejected by the database. SQLSTATE must be42501/P0001 with the expected RLS/parent diagnostic, not an arbitrary database error.
2. Valid tenant-A Core INSERT with matching parent/customer/provenance commits and is readable.
3. Tenant-B context inserting its own child attached to tenant-A's RLS-hidden parent fails with P0001 `invalid case parent`.
4. Cross-tenant session INSERT independently requires42501 row-level-security denial. Read and UPDATE checks retain their zero-row assertions.

This separates application rejection, database rejection and valid-operation success. No RLS disabling, provenance bypass, role elevation or assertion removal occurred. Migration001/002/003 artifacts and application services were unchanged in Phase2A.

The concurrency runner now starts paired operations behind a barrier and additionally verifies persisted handoff/event identities, receipt/message counts, intake count and final approval attribution. Existing quota/evidence/version row-count checks remain. See postgres-final.log for actual execution.
