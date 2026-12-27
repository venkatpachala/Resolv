# Phase 2A qualification — local PostgreSQL and staging preparation

Date: 2026-12-24. Workspace `/home/venkat/projects/D2C-backend-release`, branch `feat/backend-release`, HEAD `6754fbaa32c168d4b216d61741ccdd0c77ae6722` plus preserved Phase1/2 working changes. Original D2C research checkout, frontend, model artifacts and production infrastructure remain untouched. No paid AI/provider calls, financial execution, push, merge or deployment.

## Current status

- Implementation: **PARTIAL** — local qualification/corrections and staging preparation complete; remote application integration awaits the owner's explicit approval.
- Local PostgreSQL16.16: **PASS** for the bounded synthetic matrix.
- Supabase17.12 connectivity, verify-full TLS and read-only session-pooler probe: **PASS**.
- Supabase application qualification: **NOT EXECUTED / UNQUALIFIED** — no remote schema or role changes authorized/executed yet.
- Production release: **UNQUALIFIED**. Phase3 has not started.

## Findings and corrections

1. The original provenance failure was a correctly rejected synthetic cross-tenant association. The negative checker handled only database exceptions and missed the exact expected ORM ValueError. The checker now independently proves ORM rejection, restricted-role SQL rejection and valid same-tenant success. RLS/provenance controls were retained. See [root cause](phase2a-root-cause.md) and [PostgreSQL results](phase2a-postgres-results.md).
2. Actual Supabase inspection exposed a timeout defect: the session pooler yielded2min despite a20s libpq startup option. `db/session.py:65` now configures/commits the timeout on the established connection. Remote SQLAlchemy pooling reports20s before/after reuse; transaction-local tenant context resets. A real local restricted-role cancellation/rollback/reuse test checks57014.
3. Reply qualification now asserts persisted outbox/message/receipt rows, injects a failure after enqueue, proves complete rollback, and retries successfully. Queued email is not delivered email; no delivery was attempted.

## Actual test results

| Command/scope | Outcome |
|---|---|
| `uv run --frozen pytest -q -rs` | **224 passed**,3087 warnings,6.60s pytest time;7.853s command wall time |
| `uv run --frozen python -m evaluation.release_gate` | **175 passed**,2119 warnings,5.51s scoped pytest time;8.028s total command wall time |
| Deterministic workflow scenarios | **10/10 PASS**, unauthorized_side_effect=0, GATE PASS |
| Optional HTTP goldens/multi-turn/retrieval evaluations | **SKIPPED**, not claimed as passed |
| `python -m evaluation.check_postgres_phase2` | Exit0; restricted-role RLS, associations, deadline cancellation, API races, reply rollback/outbox and real EXPLAIN |
| `python -m evaluation.qualify_postgres_phase2a` | Exit0; fresh/001/002 upgrades to003, replay, migration rollback/retry/concurrency, persisted TEST restart, active retrieval and actual backup/restore |
| `python -m evaluation.inspect_supabase_staging ...` | Exit0; verify-full, read-only catalog/privileges and actual application-engine pool probe |

The full suite uses isolated synthetic SQLite; PostgreSQL runs are separate actual database execution. Zero test failures were observed. Optional gate scopes above remain explicitly unexecuted. A21-check local results matrix, commands and limitations are in [PostgreSQL results](phase2a-postgres-results.md). Remote unexecuted scopes are listed in [Supabase results](phase2a-supabase-results.md).

Latest synthetic backup: **129,546 bytes**, backup**0.187s**, restore**0.592s**; archive `artifacts/backend-release/phase2a/8664af2b-synthetic.dump`. Counts, digests, active pointers, provenance/relationships and restored restricted-role schema startup/isolation matched. Source database was preserved. This is not a production RTO/RPO guarantee.

## Deliverables and code references

- `evaluation/check_postgres.py:48`: negative ORM/database distinction and positive control.
- `evaluation/check_postgres_phase2.py:29`: actual SQL deadline regression; reply/outbox rollback and synchronized API races follow.
- `evaluation/qualify_postgres_phase2a.py:21`: dedicated-local guards and new disposable migration/recovery databases; unchanged in this continuation.
- `db/session.py:23`: bounded engine/TLS configuration; established-session timeout at65.
- `evaluation/inspect_supabase_staging.py:1`: fixed-project read-only inspection, permission-checked private input, catalog and engine reuse probes.
- `tests/platform/test_database_timeout.py:1`: timeout initialization regression.
- `deployments/supabase.env.example:1`: session pooler, role-specific URLs, bounded configuration, verify-full.
- `deployments/supabase-staging-bootstrap.sql:1`: owner-review-only role/schema privileges proposal, project approval guard, no passwords; NOT EXECUTED.
- `deployments/supabase-staging-roles.sql:1`: existing proposed explicit object grants, NOT EXECUTED.
- `phase2a-postgres-results.md`, `phase2a-supabase-results.md`, `phase2a-environment-guide.md`: execution matrix, actual staging findings, exact configuration and approval procedure.

New sanitized logs/catalog/command timings are under `evidence/phase2a-staging/`. Previous qualification and staging-plan text are preserved there. Existing original-failure/initial-state evidence remains under `evidence/phase2a/`. The latest local runner JSON is copied into the new evidence directory. `artifacts/backend-release/staging` is Git-ignored/owner-only and contains a no-password inspection profile, template and uploaded CA; it is not committed or a deployed configuration.

## Required owner decision

Review the exact staged procedure in [environment guide](phase2a-environment-guide.md), then authorize creation of `resolv_migrator`/`resolv_app`, application migrations001–003 and explicit grants in **only** resolv-staging's postgres database, followed by synthetic PostgreSQL17 application tests. Managed Supabase schemas remain untouched. Part3 and Part4 of the owner's request explicitly require this confirmation before remote schema/role changes; a privately supplied password is connectivity access, not approval for these mutations.

Until approval, no remote migrations, RLS application tests, API/worker startup or production readiness are claimed. Stop for Venkat's review.
