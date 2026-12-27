> Phase2A update: actual local PostgreSQL qualification now passed; see [current results](phase2a-qualification.md). Statements below describing unexecuted PostgreSQL reflect the earlier Phase2 audit. Supabase remains unconnected.

# Phase 2 qualification

Implementation PARTIAL. PostgreSQL NOT EXECUTED. Supabase NOT EXECUTED. Production UNQUALIFIED.

Phase1 preservation evidence: phase1-preserved.patch includes tracked and new backend/test code; phase1-inventory.json hashes accepted files. Migration002 and SQL001 history preserved. Accepted API/fixture/coverage artifacts archived before updates. Original D2C research checkout and model environments were not modified. No new clone, package install, Docker reconfiguration, staging provisioning, push, merge or deployment.

## Reproduced baseline

207 full-suite tests passed (baseline-pytest.log); release gate 158 scoped tests plus ten deterministic scenarios PASS (baseline-gate.log). HTTP goldens, multi-turn HTTP and retrieval skipped. No Resolv Edge tests in this workspace. No paid model evaluations or live financial actions.

## Implemented and tested locally

Ordered migration ledger, serialized SQLite application, rollback/replay, schema verification and forward003 migration. Provenance inheritance/immutability and separate-process TEST resume. Stable knowledge identity/version models, failed/successful PDF and text replacement, restore/deactivation, active-only retrieval, tenant version denial. Persistent setup acceptance/skip and signature invalidation. Case row locks and revision compare-and-swap added for PostgreSQL execution. Typed chat/inbox/detail/settings contracts and updated OpenAPI security documentation. Test fixtures for explicitly mocked LIVE provider calls now establish explicit live_provenance; assertions were not removed or weakened.

Final command counts/durations are recorded in evidence/phase2/full-pytest.log and release-gate.log; warnings are retained. New targeted migration/lifecycle run: 10 passed. SQLite-only backup smoke recorded actual sizes/durations/row counts separately. No SQLite outcome is substituted for PostgreSQL role, RLS, concurrency, plans or recovery evidence.

## Unexecuted / blockers

- PostgreSQL version/database/roles unavailable: Docker WSL integration missing, no psql/postgres/pg_ctl, no listeners on 5432/55432. Exact owner commands in phase2-supabase-runbook.md.
- Actual PostgreSQL migration upgrades/failure recovery/concurrency, restricted-role RLS, pool reuse, triggers, foreign-association rejection, query plans, transactional API races and backup/restore not qualified. Prepared checker/CI code itself remains unexecuted.
- Supabase direct TLS, CA trust, role provisioning, connection budget/session pooler behavior and recovery not tested.
- Full constraint coverage across all legacy tables and complete global/worker/ops DB privilege separation remain partial. No blanket RLS claim for pre-auth/global tables.
- Knowledge ingestion is synchronous; durable Uploaded/Processing job states are not implemented. Historical missing evidence stays unavailable. Snapshot list compatibility and stricter activation preconditions require Pritam review; no frontend modified.
- SQLite cannot prove production row locking. Parent validation broader than provenance is partly ORM/service-level there. Actual PG behavior must be checked before release.
- Installation verifier remains absent; skipped install is explicitly unverified. Setup acceptance is merchant confirmation backed by a TEST record, not model-quality certification.

## Exact Phase3 proposal (not started)

First finish real PostgreSQL/Supabase qualification and resolve any failing Phase2 checks. Then audit session expiry/revocation, CSRF/origin controls, owner recovery, ops login lockout/logout, merchant-vs-ops authorization and global internal API exposure. Qualify least-privilege grants, masking and evidence/contact access; add cross-tenant denial cases per endpoint. Implement privileged request-decision operations only behind distinct ops authority with actor/reason audit. Keep financial execution disabled. Venkat acceptance required before advancing.

## Final recorded results and review navigation

Full suite: **223 passed**, 3087 warnings, **6.12 seconds**; no failures/skips/xfails/xpasses reported. Gate summary is in evidence/phase2/release-gate.log and was rerun after the final SMTP guard. All saved logs are actual executions. Supplemental transport guards now reject unqualified direct SMTP and Gmail delivery and tools lacking a qualified mock. TEST-key /v1/sessions capabilities cannot be reused through raw LIVE chat.

- [phase2-database-architecture](phase2-database-architecture.md)
- [phase2-migration-report](phase2-migration-report.md)
- [phase2-schema-and-constraints](phase2-schema-and-constraints.md)
- [phase2-rls-qualification](phase2-rls-qualification.md)
- [phase2-provenance-qualification](phase2-provenance-qualification.md)
- [phase2-knowledge-versioning](phase2-knowledge-versioning.md)
- [phase2-supabase-runbook](phase2-supabase-runbook.md)
- [phase2-recovery-report](phase2-recovery-report.md)

Artifacts: phase2-openapi.json, phase2-response-fixtures.json, capability-manifest.json; accepted Phase1 artifacts archived under evidence/phase2/accepted-*.json/md. Exact Phase2 changed-file hashes: evidence/phase2/phase2-changes.json. Implementation symbol line references: evidence/phase2/source-index.json.

Final deterministic gate: 174 passed, 2119 warnings in 5.19s. Scenarios S001–S010 PASS, unauthorized_side_effect=0; HTTP goldens/multi/retrieval SKIPPED. PostgreSQL/Supabase/pg_dump recovery remain NOT EXECUTED.
