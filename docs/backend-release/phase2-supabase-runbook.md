> Phase2A update: actual local PostgreSQL qualification now passed; see [current results](phase2a-qualification.md). Statements below describing unexecuted PostgreSQL reflect the earlier Phase2 audit. Supabase remains unconnected.

# PostgreSQL/Supabase qualification runbook

Status: no PostgreSQL or Supabase execution. Intended first staging mode is direct PostgreSQL over verify-full TLS. Session pooling is an allowed configuration value but must be separately qualified; transaction pooling is rejected by DB_CONNECTION_MODE. Long-running SQLAlchemy API/worker processes have separate bounded pools. No claim of provider compatibility before staging execution.

## Minimum owner setup for disposable PostgreSQL16

Docker Desktop -> Settings -> Resources -> WSL Integration: enable this distro, Apply/Restart. This is an owner action; agent did not change Docker configuration or install system packages.

Then, in WSL, explicitly create a new disposable synthetic database:

```bash
cd /home/venkat/projects/D2C-backend-release
docker info
docker run --name resolv-phase2-postgres --rm -d \
  -e POSTGRES_USER=testadmin -e POSTGRES_PASSWORD=integration-only \
  -e POSTGRES_DB=d2c_test -p 127.0.0.1:55432:5432 postgres:16
docker exec resolv-phase2-postgres pg_isready -U testadmin -d d2c_test
POSTGRES_TEST_ADMIN_URL='postgresql+psycopg2://testadmin:integration-only@127.0.0.1:55432/d2c_test' \
  uv run --frozen python -m evaluation.check_postgres_phase2
```

The displayed password is disposable synthetic test-only material, not a staging credential. Do not reuse any existing customer/development database. If pg_isready is not ready, wait and retry that probe; do not start checks against a different database. Checker refuses names other than d2c_test. It creates restricted d2c_test_app for RLS/API tests; admin is used only for schema and test-role setup. Stop disposable service after evidence collection: `docker stop resolv-phase2-postgres`. Do not use docker prune or remove unrelated volumes.

Prepared CI .github/workflows/product-integration.yml runs the same checker against its PostgreSQL16 service. No pushed CI run was observed. Fresh/001/002 migration, failure recovery, backup/restore and all role cases still need actual PostgreSQL evidence beyond the prepared runner.

## Supabase staging checklist (manual, no provisioning performed)

1. Venkat supplies a dedicated disposable staging project/database, confirms it contains no customer data and approves staging actions. No paid provisioning by agent.
2. Obtain direct hostname, CA trust material and restricted application/migration role credentials through server secret delivery, not chat/front-end configuration.
3. Migration role owns intended schema and has explicitly authorized migration/backfill privileges. Application role: LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE, no membership inheriting migration ownership, no schema/database CREATE.
4. Migration role runs ordered migrations with MIGRATION_DATABASE_URL. API/worker receive only DATABASE_URL. Revoke CREATE on public from PUBLIC. Grant app CONNECT, schema USAGE and only service-required SELECT/INSERT/UPDATE/DELETE plus necessary sequence access; ledger SELECT only. No TRUNCATE/DDL grants. Verify lookup/global tables individually; current runtime needs leases/limits/heartbeat services. Do not blindly call this a separate ops DB boundary.
5. Apply equivalent default privileges for future migration-owned objects. Verify FORCE RLS policies and behavior as restricted app role, never superuser.
6. Use deployments/supabase.env.example: verify-full TLS/CA; pool_size=5,max_overflow=5,pool_timeout=10s,connect_timeout=10s,statement_timeout=20000ms. Values are per process; size API+worker total below staging connection budget. No real credentials in template.
7. Prove connect, migration replay, role denials, transaction-local GUC reuse, timeouts and concurrency on selected mode. Do not switch to session pooler merely to bypass direct-connect issues. If staging cannot provide dedicated d2c_test, agree a separately guarded staging runner; do not disable the database-name check.
8. Execute synthetic backup/restore drill into a separate target and compare row counts/relationships/active versions/RLS/startup. No deployment or production qualification until evidence is accepted.

Supabase Auth, Storage, Realtime and pgvector remain unused. Existing Docker/self-hosted deployment files retained.
