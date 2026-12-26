# Phase 2B qualification — owner review

Date: 2026-12-24. **Authorized Phase2B implementation COMPLETE; local PostgreSQL qualification PASS; Supabase application qualification PASS for the bounded synthetic matrix; production release UNQUALIFIED.** Accepted Phase1/2 limitations remain explicit. This is no approval or execution of Phase3.

Workspace `/home/venkat/projects/D2C-backend-release`, branch `feat/backend-release`, HEAD `6754fbaa32c168d4b216d61741ccdd0c77ae6722` plus preserved uncommitted accepted implementation. No branch switch, reset, stash, clean, commit, push, merge or deployment. No frontend or original D2C/Resolv Edge modifications. Lockfile/environment retained; commands use uv --frozen. Private prechange diff is retained under ignored owner-only staging artifacts; sanitized final inventory/evidence is under evidence/phase2b.

## Reproduced baseline and final regression

| Executed command/scope | Expected | Actual/status | Evidence | Limitations |
|---|---|---|---|---|
| Accepted Phase2A baseline: uv run --frozen pytest -q -rs | Existing224 tests pass | PASS,224 passed,3087 warnings,7.78s | evidence/phase2b/baseline-pytest.log | Independent backend environment, no research/SLM tests |
| Accepted local PG baseline: evaluation.check_postgres_phase2 | Restricted-role synthetic matrix passes | PASS, real PostgreSQL16.16 | baseline-local-postgres.log | Dedicated existing d2c_test only |
| Final uv run --frozen pytest -q -rs | Full backend suite including new guards | **PASS,228 passed**,3088 warnings,7.02s | full-pytest.log | Isolated synthetic SQLite; deprecation warnings retained |
| Final uv run --frozen python -m evaluation.release_gate | Scoped regressions plus deterministic scenarios | **PASS,179 tests**,2119 warnings,5.06s; **10/10 scenarios**, unauthorized_side_effect=0 | release-gate.log | HTTP goldens, multi goldens and retrieval evaluation SKIPPED, not passes |
| Final evaluation.check_postgres_phase2 | Real restricted-role/RLS/concurrency baseline | PASS,3.234s command wall | local-postgres.log | PostgreSQL16.16, no model/provider traffic |
| Final evaluation.qualify_postgres_phase2a | Fresh/001/002->003, replay, rollback/retry, concurrent migration, TEST restart, backup/restore | PASS,6.189s command wall | local-migration-recovery.log; local-recovery/postgres-qualification.json | New dedicated synthetic databases; accepted Phase2A evidence preserved |
| Pinned Supabase application runner | All declared integrity/API/concurrency groups | **PASS,10 groups**, actual PostgreSQL17.12 | p2b_0b77cbed84e2-qualification.json; supabase-qualification.log; supabase-qualification-resumed.log | Group checks are not additional pytest collection counts; scope details below |
| Actual20-second SQL cancellation |57014 and reusable connection | PASS,20.310s | runtime-20s-cancellation.json | Separate from50ms engine pool probe |
| PostgreSQL17 process restart | Persisted TEST dominates forged-live snapshot | PASS,21.104s | persisted-test-restart.json | Boundary step doubled, DB/scope/outbox real |
| Staging export + separate restore | Actual restore, counts/digests/RLS/retrieval/startup match | **PASS**, export178,053bytes/22.607s, restore0.396s | recovery.json; recovery.log | Small synthetic logical recovery, not hosted PITR or production RTO/RPO |

Final pytest/release durations are pytest-reported scope times; their latest whole-command wall durations were not instrumented. Earlier timed batch durations remain in regression-timed-batch.json. Local PostgreSQL command wall measurements are in regression-commands.json. No skipped scope is classified as passing.

## Database implementation and safety

Owner authorized remote changes only to resolv-staging ivoguqhmqfpjaobhardk/database postgres via verified session pooler. Separate roles resolv_migrator/resolv_app authenticate with independent random owner-only passwords, each NOSUPERUSER/NOBYPASSRLS/NOCREATEDB/NOCREATEROLE. Ordinary queries and API/worker startup use resolv_app. All38 application tables are migration-owned with ENABLE/FORCE RLS. Ledger is exactly001_pilot,002_conversation_provenance,003_integrity_and_documents; replay succeeded. Accepted migration artifacts were not rewritten.

The existing ensure_rls trigger automatically enabled RLS on intentionally global/pre-auth tables, blocking the ledger. Owner separately approved the scoped correction after a concrete proposal. Exact six tables/required operations were documented before execution; operation-specific runtime policies/grants and migrator ledger access now preserve FORCE RLS. Existing31 tenant/parent policies were compared and remain unchanged. The provider event trigger remains enabled; no managed auth/storage/realtime/vault objects changed.

New Resolv tables/sequences/functions have no effective PUBLIC/anon/authenticated/service_role access. Global default PUBLIC function EXECUTE and missing daily_usage sequence USAGE were corrected without changing migrations or tenant/provenance controls. Three backing sequences allow USAGE only; no runtime setval privilege. Runtime cannot assume migrator, create schema objects, mutate the ledger, or perform unneeded global-table operations. Detailed SQL and privilege evidence: [migrations](phase2b-supabase-migrations.md), [security](phase2b-security-qualification.md).

Configuration is Git-ignored/mode0600 under artifacts/backend-release/staging, separate runtime/migration files. Actual supported overflow key is **DB_MAX_OVERFLOW=0**. Production/session/verify-full, pool2, connect10s/pool10s and statement20s settings were verified. The CA certificate and hostname verification succeeded. No administrator/migrator URL is put in runtime/worker configuration. No original research .env or artifacts were copied.

## Actual integration results

A–F journeys passed: profile/knowledge/Test/acceptance/activation; shopper policy chat/handoff/claim/reply/history/resolve; successful/failed replacement/restore/active-only retrieval; Test evidence/reset/live isolation; persisted synthetic identity verification with mock order workflow; and order-check intake replay remaining disabled.

Restricted-role checks include cross-tenant read/update/insert denial, missing context, pooled GUC reset, ORM and raw-SQL parent rejection, immutable TEST/LIVE/LEGACY provenance, no TEST notifications, idempotent replies/outbox rollback, handoff/contact conflicts, quota/evidence caps, approval and document races. Worker production startup/schema/heartbeat/tenant scan passed, delivery dispatch held. Observed application connections2; server max_connections60. Comprehensive load/pooler quota qualification remains outstanding.

The concurrency rerun retained actually executed passing groups and corrected only an outbox fixture assumption: support-email configuration also legitimately queues a handoff notification. Exact outbox ids are compared before/after injected rollback; post-retry stored counts are two operator messages, two receipts and three expected jobs. Previous failures and the before-resume report are preserved, not hidden or recategorized as initial passes. Main JSON may retain historical failure locations alongside explicit resume metadata; final group statuses and process exit are PASS. See [integration results](phase2b-integration-results.md).

## Recovery and frontend artifacts

Actual private synthetic archive: `/home/venkat/projects/D2C-backend-release/artifacts/backend-release/staging/phase2b-staging-synthetic.dump`. Restored only application-owned objects into the separately approved local PostgreSQL17.12 database d2c_phase2b_restore/container resolv-phase2b-restore at127.0.0.1:55433. All38 row counts, active version pointers/revisions, content digests and case provenance/relationships matched. Restricted-role isolation, five active retrieval hits, migration replay and app startup/health passed. Source staging was retained. [Recovery report](phase2b-recovery-report.md).

phase2b-schema-inventory.json, phase2b-openapi.json, phase2b-response-fixtures.json and capability-manifest.json are available to Pritam. OpenAPI is structurally identical to accepted Phase2: no API contract/DTO semantics changed. The existing takeover action is `claim`; no parallel endpoint was added. Workflow coverage statuses are retained; database qualification metadata does not promote partial frontend features to complete.

## Remaining limitations and owner decision

- **Production remains UNQUALIFIED.** Later security/authorization/operations review and Phase4/5 reliability/delivery qualification have not been performed by this phase.
- Observed conversation evidence contains citation text but historical_unstructured projection, with no available structured document/chunk fields in this journey. This remains PARTIAL; no identifiers are fabricated.
- Buffered mocked chat turns took roughly30–36s over WSL-to-EU database round trips. No production latency/capacity SLA or model quality is established.
- SMTP/provider dispatch was blocked/held. Queued notifications are not delivered notifications. Challenge acquisition/email and live provider identity lookup are not qualified; E uses a seeded synthetic challenge.
- Real Shopify/Stripe, financial execution, paid AI, widget installation detection, external browser/deployment traffic, hosted Supabase PITR and external object-storage recovery are NOT EXECUTED. Order checks remain disabled pending separate provider/ops qualification.
- Source synthetic rows, private archive and disposable containers/databases are retained for review. Credentials remain private; a scoped cleanup/rotation decision can follow acceptance.

Owner runbook: [phase2b-stage-runbook.md](phase2b-stage-runbook.md). No further remote or production changes are started. Stop for Venkat's review.

## Files in this phase

New evaluators: evaluation/supabase_stage.py, qualify_supabase_phase2b.py, check_supabase_restart.py, recover_supabase_phase2b.py. Existing local qualify_postgres_phase2a.py adds an output-directory override to preserve accepted evidence; destructive target guards remain unchanged. New tests: tests/platform/test_supabase_stage_guards.py.

Deployment SQL: updated supabase-staging-roles.sql with operation-specific global grants; new supabase-staging-global-policies.sql, supabase-staging-function-privileges.sql and supabase-staging-sequences.sql. Existing owner-reviewed bootstrap applied unchanged. No application routing/auth/model/workflow source change was needed.

Documentation: six phase2b reports, phase2b OpenAPI/schema inventory/response fixtures, updated capability-manifest.json and sanitized evidence/phase2b (commands, timings, catalogs, failure attempts, recovery and change inventory). Private runtime/migration configuration and archive remain ignored. Full path/hash inventory is stored separately for review.

## Source anchors

- evaluation/supabase_stage.py:57 private role environments; :94 bootstrap; :129 explicit migration/replay; :162 approved global policies.
- evaluation/qualify_supabase_phase2b.py:129 schema/privileges; :174 isolation; :222 pool/deadline; :241 provenance; :263 API A/B/D; :311 knowledge; :336 concurrency/F; :408 mock verified workflow/E; :447 worker startup.
- evaluation/check_supabase_restart.py:7 actual separate-process TEST fixture/resumption.
- evaluation/recover_supabase_phase2b.py:14 pinned export/restore guards and actual drill.
- deployments/supabase-staging-global-policies.sql:1 exact approved operation-specific SQL; function-privileges.sql:1 and sequences.sql:1 narrow grant corrections.
- tests/platform/test_supabase_stage_guards.py:1 wrong-target/authorization/secret-permission/restore guards.

Final pytest execution:228 passed,0 failed,0 skipped,0 xfailed/XPASS; optional release-gate HTTP/retrieval scopes remain explicitly skipped.
