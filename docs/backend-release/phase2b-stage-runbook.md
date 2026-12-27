# Phase 2B staging runbook

Target: resolv-staging, project `ivoguqhmqfpjaobhardk`, session pooler `aws-1-eu-west-1.pooler.supabase.com:5432`, database `postgres`, observed PostgreSQL17.12. Workspace `/home/venkat/projects/D2C-backend-release`, branch `feat/backend-release`. No deployment is performed by these commands.

## Private configuration and roles

Owner-authorized bootstrap created `resolv_migrator` and `resolv_app`, each NOSUPERUSER/NOBYPASSRLS/NOCREATEDB/NOCREATEROLE/NOREPLICATION. Independent random passwords are stored only under Git-ignored `artifacts/backend-release/staging` (directory0700/files0600). Administrator secret input arrived through T3 private delivery; never paste it into chat or command arguments. Administrator pgpass is for authorized export only, not ordinary application queries.

Runtime profile: `artifacts/backend-release/staging/resolv_app.env`, contains DATABASE_URL only. Migration profile: `resolv_migrator.env`, contains MIGRATION_DATABASE_URL only. Do not source both into an API or worker. No original D2C .env was copied. Application encryption/session secrets are independent generated staging secrets.

Actual supported settings: APP_ENV=production, DB_CONNECTION_MODE=session, DB_SSLMODE=verify-full, DB_SSLROOTCERT points to supplied prod-ca-2021.crt, DB_POOL_SIZE=2, **DB_MAX_OVERFLOW=0** (not DB_POOL_MAX_OVERFLOW), DB_POOL_TIMEOUT_SECONDS=10, DB_CONNECT_TIMEOUT_SECONDS=10, DB_STATEMENT_TIMEOUT_MS=20000. The engine initializes timeout after connection because hosted startup options were ignored. TOOLS_MODE=mock; LIVE_REFUNDS_ENABLED=0. Mock provider construction also requires the repository's SHOPIFY_API_VERSION=2026-07; no Shopify traffic is authorized. Model invocation is blocked/doubled during qualification.

## Authorized lifecycle and repeat safety

```bash
cd /home/venkat/projects/D2C-backend-release
# Read-only, fixed-endpoint inspection. Password file is owner-only.
uv run --frozen python -m evaluation.inspect_supabase_staging \
  --password-file /absolute/private/password-file \
  --ca-file artifacts/backend-release/staging/prod-ca-2021.crt \
  --output docs/backend-release/evidence/phase2b/inspection.json

# Explicit migration identity; ordered migration replay and grants.
uv run --frozen python -m evaluation.supabase_stage migrate \
  --project-ref ivoguqhmqfpjaobhardk --authorize-staging-writes

# Synthetic application checks, isolated tenant prefix p2b_<nonce>.
uv run --frozen python -m evaluation.qualify_supabase_phase2b \
  --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-writes
```

Bootstrap is intentionally one-shot and refuses populated public schema or existing roles; do not rerun it. The owner-approved `global-policies` action is also one-shot; do not rerun CREATE POLICY against an already corrected schema. It applies only the exact reviewed `deployments/supabase-staging-global-policies.sql`. Existing tenant/parent policies and the provider event trigger remain untouched. Runtime grants/replay use the operation-specific grant file plus function/sequence hardening supplements.

The three named backing sequences grant USAGE only. Four trigger functions deny PUBLIC/anon/authenticated/service_role execution and future migration-owned functions revoke global PUBLIC execute defaults. Per-schema default revocation alone did not remove PostgreSQL's global function default; this is explicitly corrected.

## Hosted RLS correction

Staging's existing postgres-owned `ensure_rls` event trigger enables RLS on every public table. It initially made schema_migrations unreadable and blocked startup. Owner separately approved role-specific, operation-specific policies on the ledger plus six intentional global/pre-auth tables. See evidence/phase2b/global-table-justification.md and global-policies.json. No RLS is disabled; FORCE RLS is used. These tables support pre-auth lookups/global coordination; they are protected from merchant/customer callers by authenticated FastAPI services, not by tenant columns they do not have.

## Recovery

A separately approved local PostgreSQL17 container `resolv-phase2b-restore` binds only127.0.0.1:55433, database `d2c_phase2b_restore`. Credentials are distinct and owner-only. `evaluation.recover_supabase_phase2b` refuses an occupied target and an existing export archive; it never overwrites staging. The pg_dump client-only container exports public application records; pg_restore selection includes only migration-owned application objects and excludes the existing provider helper rls_auto_enable. Managed auth/storage/realtime/vault objects are not restored.

```bash
uv run --frozen python -m evaluation.recover_supabase_phase2b \
  --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-export-restore
```

Do not blindly rerun a failed restore against partial state or overwrite its archive. Inspect recovery.json and the exact disposable target before a controlled retry. Source/restore evidence, row counts, active versions, RLS and startup must pass; an export alone is not recovery qualification. External object-store backup and production RTO/RPO are outside this drill.

## Qualification boundaries

Database and API persistence are real PostgreSQL17. Model graph output and read-only workflow tool results are deterministic doubles. Worker startup/heartbeat/scan execute, while delivery dispatch is held by a test double; SMTP is blocked. Buffered replies remain buffered. No real refunds, merchant actions, paid model requests, customer mail, frontend/research changes, push or deployment are authorized.

Use two connections per API/worker process, overflow0; budget process counts explicitly. Observed max_connections60 is not the provider's complete client/server quota allocation. WSL-to-EU latency includes many round trips; this is functional qualification, not production latency/capacity certification. Synthetic rows/archives are retained for review. Do not delete source data or containers without a scoped cleanup decision.
