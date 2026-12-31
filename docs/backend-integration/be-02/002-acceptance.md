# BE-02.02 local qualification acceptance record

Owner acceptance recorded: **2026-12-31**.

> Accept BE-02.02 for local database infrastructure qualification, subject to its documented production and runtime limitations.

Implementation: `d2128d640eba6defe15bc231decf8869ac31e836` on `feat/be-02-knowledge-infrastructure`. Baseline before the increment: `b3983b0b0b9891e28350096080cd09a6299202cc`.

## Accepted scope and evidence

Four canonical tenant-scoped derived knowledge tables, migration `006_knowledge_infrastructure`, composite relational integrity, pgvector storage, PostgreSQL RLS/grants, SQLite test adapter, schema verification and database regression tests. Existing canonical documents/versions/snapshots/contents and publication lifecycle remain authoritative.

The [qualification report](002-qualification.md) records commands and detailed evidence:

- Full implementation-stage regression: **720 passed, 1 skipped**.
- The previously skipped fresh PostgreSQL/restricted-role gate subsequently passed: **1 passed**, no failures or skips. It covers fresh migration, injected rollback, migration serialization and replay, ledger verification and restricted-role CRUD/RLS.
- Post-provisioning SQLite/migration/lifecycle run: **133 passed**, including the original 32 knowledge lifecycle tests.
- Earlier PostgreSQL/module gate: **11 passed**, with the initial fresh-role gate still skipped at that time. These are separate executions, not counts to sum into a claimed single run.
- Owner-provisioned PostgreSQL 18.7 / pgvector 0.8.1 on port 55432; `resolv_be02_schema_test` now at 006. Restricted test role NOSUPERUSER/NOBYPASSRLS; explicit INHERIT FALSE / SET TRUE membership allowed local SET ROLE qualification.
- Existing `resolv_be02_lab` remains at migration 005. Developer database, historical migrations and the owner's untracked diagnostic test were verified unchanged. No hosted database or production credentials were modified.

## Limits retained by acceptance

This is not production rollout approval, separate runtime-login/password or connection-pooling qualification, native Windows/container/hosted CI qualification, semantic retrieval quality or provider qualification. The restricted-role gate used SET LOCAL ROLE on a locally migration-authenticated connection. Production must use separate runtime credentials.

No worker loop, provider calls, retrieval redesign, serving-index association or publication/restore/delete/undo changes were accepted as implemented by this increment. Existing diagnostic embedding/chunking/retrieval defects remain open. Cross-table readiness completeness, immutable ready artifacts, worker privilege discovery and derived-artifact purge integration require subsequent design/implementation/testing.

No push, merge or deployment was performed. Follow-up qualification/acceptance documentation is maintained separately from the implementation commit; this record does not claim another BE-02.02 schema implementation commit exists.

## Next authorization boundary

At BE-02.02 acceptance the owner authorized BE-02.03 design/review documentation only. Subsequently D0 was accepted in principle and **M1 pure contracts/configuration/protocols/offline mock only** was authorized; see [003-processing-design.md](003-processing-design.md). M2–M9, migrations and worker/runtime integration still require further review. This does not expand the accepted BE-02.02 schema scope.
