# Phase 2A environment and approval guide

Scope: `/home/venkat/projects/D2C-backend-release`, branch `feat/backend-release`. Original research checkout is untouched. No production environment has been changed.

## Local PostgreSQL qualification

Existing authorized disposable container: `resolv-phase2-postgres`, PostgreSQL 16.16, `127.0.0.1:55432`, administrator `testadmin`, primary checker database `d2c_test`. Keep the existing disposable test credentials in owner-only configuration. No customer database is permitted.

```bash
cd /home/venkat/projects/D2C-backend-release
# POSTGRES_TEST_ADMIN_URL must point to the authorized local d2c_test database.
uv run --frozen python -m evaluation.check_postgres_phase2
uv run --frozen python -m evaluation.qualify_postgres_phase2a
uv run --frozen pytest -q -rs
# Use a fresh temporary SQLite DATABASE_URL and mock tools for the gate.
uv run --frozen python -m evaluation.release_gate
```

The local guard is unchanged. The recovery runner allocates fresh `d2c_test_p2a_*` databases; it retains source databases and restores into a different new database. Never substitute the Supabase URL into either local runner.

## Staging connection configuration

Project: `resolv-staging`, ref `ivoguqhmqfpjaobhardk`. Session pooler: `aws-1-eu-west-1.pooler.supabase.com:5432`, database `postgres`. Owner administrator login: `postgres.ivoguqhmqfpjaobhardk`. Server confirmed PostgreSQL 17.12. Administrator credentials are for inspection/bootstrap only, never API/worker configuration.

Ignored local directory `artifacts/backend-release/staging` is mode0700. It contains an owner-only `inspection.env`, `application.env.template`, and the supplied CA. These contain no password. The template remains unusable until separately provisioned role passwords replace placeholders. Do not source a migration URL into an API or worker process.

Tracked template: `deployments/supabase.env.example`. Application login is proposed `resolv_app.ivoguqhmqfpjaobhardk`; migration login is proposed `resolv_migrator.ivoguqhmqfpjaobhardk`. Neither role has been created. The underlying PostgreSQL role names omit the project suffix.

Required application settings:

- `APP_ENV=production`, `DB_CONNECTION_MODE=session`.
- `DB_SSLMODE=verify-full`, absolute `DB_SSLROOTCERT` path to supplied CA.
- Pool size2, overflow0, pool timeout10s, connect timeout10s, statement timeout20000ms.
- `TOOLS_MODE=mock`, `LIVE_REFUNDS_ENABLED=0`.

CA validity: 2021-04-28 through 2031-04-26. SHA256 fingerprint: `80:70:25:AD:50:D4:ED:21:9D:2C:9C:7D:29:9C:00:4F:82:4E:B0:0C:F7:F6:5A:FE:F6:07:D0:7B:72:E6:CA:FA`. Hostname and certificate verification succeeded without an OS CA bundle workaround or TLS downgrade.

The observed server `max_connections` is60; eight connections were visible during inspection. This is not proof of the subscription's pooler-client limit or reserved capacity. A proposed single API process and single worker with pools2/overflow0 would reserve at most four application connections; leave migration/inspection headroom and verify the provider dashboard budget before deployment. No deployment was performed.

## Owner-only password delivery

Use T3's private secret card. Never paste a password into chat, a shell command argument, Git, screenshots, logs or an issue. The private file path, not its contents, is passed to inspection. Alternatively, create a local mode0600 file without echoing input:

```bash
umask 077
python3 - <<'PY'
from getpass import getpass
from pathlib import Path
p = Path('artifacts/backend-release/staging/admin.password')
with p.open('x') as handle:
    handle.write(getpass('Staging administrator password: '))
p.chmod(0o600)
PY
```

`open('x')` prevents overwriting an existing secret. Delete only an owner-created temporary password file after use; do not copy secrets into evidence. The supplied private-delivery file is managed by T3, not committed or duplicated here.

Read-only runner:

```bash
uv run --frozen python -m evaluation.inspect_supabase_staging \
  --password-file /absolute/owner-only/password-file \
  --ca-file artifacts/backend-release/staging/prod-ca-2021.crt \
  --output docs/backend-release/evidence/phase2a-staging/supabase-readonly.json
```

The runner pins project endpoint/database/administrator login; validates secret ownership/permissions; uses read-only transactions for catalog reads; never calls application initialization or migration code. It also verifies the real SQLAlchemy engine's session timeout and rollback reset with ephemeral session settings. Connection failure logs omit driver text to avoid credential disclosure. Application-role execution is a later distinct test.

## Concrete remote change plan — NOT EXECUTED

Owner approval is required by Part3/Part4 of the request before the following persistent remote changes:

1. Recheck project-pinned connection, empty public schema, existing roles, privilege/default-grant catalog; refuse unexpected contents. Preserve a prechange catalog/backup where applicable. Do not touch managed auth/storage/realtime/vault/system schemas.
2. Review `deployments/supabase-staging-bootstrap.sql`: create dedicated `resolv_migrator` and `resolv_app`, both NOSUPERUSER/NOBYPASSRLS, no role/database creation; grant only migrator CREATE in public; revoke public/application CREATE; remove proposed migrator defaults exposing new backend objects to Data API roles. The bootstrap requires an explicit approved project GUC and is not an executable authorization bypass.
3. Set separate random role passwords using private input. Verify pooler logins and effective flags; do not assume hosted postgres's BYPASSRLS can be granted to a new role. Migrator also remains NOBYPASSRLS. Future data migrations under FORCE RLS require reviewed per-tenant handling.
4. Authenticate as migrator and apply ordered001/002/003 via `db.migrate.apply_migrations` with explicit target engine, locking and ledger checks. Reapply to verify replay. Do not use development startup migration behavior or local destructive checkers against Supabase.
5. As the object-creating migrator, review/apply explicit grants in `deployments/supabase-staging-roles.sql`. Confirm no app ownership/membership/schema DDL; verify table RLS/FORCE and triggers; check anon/authenticated/service_role have no new backend object grants. Do not edit Supabase-managed objects or provider-owned defaults.
6. Run separately guarded PostgreSQL17 restricted-role tenant/provenance/parent-integrity and bounded concurrency tests with unique synthetic tenant prefixes; verify knowledge lifecycle, API/worker schema startup and actual pool reuse. Compare actual migrated schema/indexes with local schema. This remote mutation/qualification runner must be reviewed before execution; the current runner is intentionally read-only.
7. Record every remote outcome and stop on mismatch. No automatic destructive rollback/cleanup of staging or application deployment. Take separate approval for any unexpected permission workaround.

This proposal changes only the identified staging database and dedicated Resolv roles. It does not authorize production or Phase3.
