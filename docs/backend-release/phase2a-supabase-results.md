# Phase 2A Supabase staging results

Date: 2026-12-24. Status: **CONNECTIVITY/TLS PASS; APPLICATION QUALIFICATION NOT EXECUTED**. Persistent remote changes: **none**. Owner approval is pending for schema/role creation, migration and synthetic remote writes.

## Executed read-only inspection

Command: `uv run --frozen python -m evaluation.inspect_supabase_staging --password-file <private-delivery-file> --ca-file artifacts/backend-release/staging/prod-ca-2021.crt --output docs/backend-release/evidence/phase2a-staging/supabase-readonly.json`.

Exact project-pinned endpoint/database/user are implemented in `evaluation/inspect_supabase_staging.py`. Catalog queries ran with transaction_read_only=on; no table data was read. Password arrived through T3 private secret delivery and was not printed or copied into configuration/evidence. Evidence: `evidence/phase2a-staging/supabase-readonly.json`, `supabase-inspection.log`. Catalog inspection duration4.260s excludes the subsequent SQLAlchemy probe.

| Observation/check | Actual outcome |
|---|---|
| Project endpoint | aws-1-eu-west-1.pooler.supabase.com:5432, explicit ref ivoguqhmqfpjaobhardk |
| Database/session actor | postgres / postgres; login uses postgres.project-ref |
| PostgreSQL | 17.12, observed from version(), independently of local16.16 |
| TLS | verify-full succeeded with supplied CA; client TLS in use |
| Read-only transaction | on |
| Administrator flags | NOSUPERUSER, BYPASSRLS, CREATEROLE, CREATEDB; unsuitable application identity |
| Proposed app/migrator roles | Neither exists |
| Public relations/policies | Empty; no Resolv migrations/schema present |
| Managed schemas | auth, storage, realtime, vault, graphql, extensions and provider/system schemas observed; untouched |
| Installed extensions | pg_stat_statements1.11, pgcrypto1.3, plpgsql1.0, supabase_vault0.3.2, uuid-ossp1.1; no pgvector installed by us |
| Connection budget | max_connections60; eight database connections observed; provider pooler quota/reservations not independently established |
| Default grants | Provider-owned public defaults can expose new objects to anon/authenticated/service_role; catalog retained, no defaults changed |
| Transaction-local tenant reset | PASS, after rollback reads unset/empty |
| Actual SQLAlchemy reuse | PASS, one-slot pool reused same backend pid14618 and cleared tenant GUC |
| Application timeout before fix | libpq startup option requested20000ms, actual SHOW returned2min |
| Application timeout after fix | PASS,20s before and after pool reuse |

The project identity is pinned through the owner-supplied endpoint and login suffix; the server catalog reports database/user, not an independent Supabase project-ref attestation. The administrator connection's successful reset does not prove restricted-role RLS or application startup.

## Correction

`db/session.py:build_database_engine` now initializes statement_timeout on the established DBAPI connection and commits that session setting before application transactions. The session pooler did not honor the prior startup `options` setting. TLS remains verify-full. No remote ALTER ROLE or other persistent change was needed for this correction.

Actual local restricted-role SQL cancellation uses a30ms deadline against pg_sleep(0.2), expects SQLSTATE57014 and verifies rollback/reuse; this complements the remote SHOW verification. No production load claim is made.

## Not executed — approval gate

The following remain **NOT EXECUTED**, not passes:

- Supabase role creation/password provisioning, migrations001/002/003 and replay.
- Application-owned schema/index comparison, FORCE RLS, triggers and restricted-role PostgreSQL17 isolation/integrity tests.
- Remote synthetic API journeys, outbox/provenance/knowledge lifecycle and concurrency checks.
- Application-role session-pooler behavior, connection budget under API/worker load, API/worker startup.
- Remote backup/restore or disaster-recovery qualification.

Owner-reviewable plan, private-input instructions and exact configuration: `phase2a-environment-guide.md`. Proposed bootstrap SQL: `deployments/supabase-staging-bootstrap.sql`; existing explicit object grants: `deployments/supabase-staging-roles.sql`. These files are proposals, not execution evidence. Part3 and Part4 explicitly require confirmation before remote schema/role changes. Production and Supabase application qualification remain UNQUALIFIED.
