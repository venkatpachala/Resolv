# Phase 2A local PostgreSQL results

Date: 2026-12-24. Checkout: `/home/venkat/projects/D2C-backend-release`; branch `feat/backend-release`; committed base `6754fbaa32c168d4b216d61741ccdd0c77ae6722` plus preserved accepted uncommitted Phase1/2 implementation.

Environment: existing disposable Docker container `resolv-phase2-postgres`, PostgreSQL16.16 at127.0.0.1:55432. Admin `testadmin` is used for bootstrap/backup only. Actual isolation/API concurrency checks use `d2c_test_app` NOSUPERUSER/NOBYPASSRLS. No unrelated database accessed or reset.

## Root cause and regression

The original fixture deliberately tried to insert a tenantB case referencing a tenantA session while tenantA context was active. The visible parent is tenantA; the proposed child is tenantB. `controlplane/provenance.py:assign_provenance` correctly rejects this before SQL. The checker caught DBAPIError but not this exact expected ValueError. The resolver and RLS were correct; the negative-test expectation was incomplete.

`evaluation/check_postgres.py` now separately checks exact ORM rejection, direct restricted-role SQL rejection (bypassing ORM validation only), hidden-parent rejection, and positive same-tenant success. SQLSTATE/diagnostic assertions remain strict. Original reproduction: `evidence/phase2a/original-failure.log`; detailed explanation: `phase2a-root-cause.md`.

## Executed qualification matrix

| Check | Result |
|---|---|
|1 Fresh installation | PASS, ordered001/002/003 and schema verification |
|2 Upgrade001 to003 | PASS, representative historical data retained, LEGACY preserved |
|3 Upgrade002 to003 | PASS, document backfill/data retained |
|4 Replay and ledger | PASS, no duplicate versions |
|5 Failed migration rollback/retry | PASS, injected DDL/ledger rolled back; retry succeeds |
|6 Concurrent migrations | PASS, two independent engines/barrier, one ledger |
|7 Restricted application role | PASS, non-superuser/non-bypass, DDL denied |
|8 Tenant context and pooled reset | PASS, one-slot reuse, missing context fails closed |
|9 Cross-tenant read/write | PASS, invisible reads/zero updates/denied inserts |
|10 Parent integrity | PASS, ORM and independent raw-SQL negative tests, valid same-tenant control |
|11 Provenance | PASS, TEST persistence/restart/mock tools/no notifications; LIVE supported; historical LEGACY retained |
|12 Raw SQL bypass prevention | PASS for tenant-parent/provenance constraints tested; SQL cannot bypass ORM checks by changing a child association |
|13 Handoff concurrency | PASS, identical requests one event/id; conflicting contact200/409 |
|14 Reply idempotency/outbox atomicity | PASS, same key one message/receipt/pending email; changed payload409; injected failure after enqueue rolls back all rows; retry persists once |
|15 Quota | PASS, last slot consumed once, stored total2 |
|16 Evidence cap | PASS, four to five attachments, concurrent200/400 |
|17 Approval race | PASS,200/409, one persisted decision/actor/time; no real financial tool execution |
|18 Replacement race | PASS,200/409, revision2/two versions |
|19 Active-only retrieval | PASS, restricted authorized retrieval returns active version; text/PDF policies included |
|20 Query plan | PASS inspection executed, ix_cases_inbox_page selected on1000 synthetic cases; not a production performance guarantee |
|21 Backup/restore | PASS, new separate restore database; counts/digests/relationships/active pointers/isolation/schema startup verified |

Additional timeout regression: a restricted-role30ms SQL timeout cancels pg_sleep(0.2) with57014; pool remains reusable after rollback. Operator reply email jobs remain pending; no external delivery was attempted or claimed.

## Commands and evidence

- `POSTGRES_TEST_ADMIN_URL=<authorized local test URL> uv run --frozen python -m evaluation.check_postgres_phase2`: exit0; `evidence/phase2a-staging/local-api-postgres.log` (RLS, synchronized API races, deadline, rollback injection and EXPLAIN).
- Same environment, `uv run --frozen python -m evaluation.qualify_postgres_phase2a`: exit0; `evidence/phase2a-staging/migration-recovery-postgres.log` and `postgres-qualification.json` (fresh/upgrade/replay/recovery/restart). Overall command durations were not separately captured; measured backup/restore durations follow.
- Fresh allocation: d2c_test_p2a_8664af2b_fresh, d2c_test_p2a_8664af2b_upgrade001, d2c_test_p2a_8664af2b_upgrade002, d2c_test_p2a_8664af2b_rollback, d2c_test_p2a_8664af2b_concurrent, d2c_test_p2a_8664af2b_restored.
- Backup artifacts/backend-release/phase2a/8664af2b-synthetic.dump; 129546 bytes, backup 0.187 seconds, restore 0.592 seconds, SHA256 52798c996135f1ea1b21e9ef8690f5d6dedc244f8e2e7d242e1f43a50a16cda8. The source database was retained. Archive is ignored and contains synthetic records only.

These are bounded qualification tests, not exhaustive security/load guarantees. Upgrade fixtures are representative synthetic prior schemas, not customer backups. Supabase17 qualification is reported separately and is pending owner-approved changes.
