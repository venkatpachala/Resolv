# M3-B dedicated pilot provisioning — owner review, NOT executed

Owner update: the dedicated cluster, roles, databases/HBA and credentials are reported provisioned on port 55433, pinned to **7725449361572733740**. Do not repeat the creation sections against this existing cluster. Provisioning was performed by the owner, not by the implementation agent. Attestation generation is addressed below; **PostgreSQL migration 008 execution still requires separate owner authorization**. Port 55432 and all existing lab/schema-test/M2/developer databases remain excluded.

## 1. Collision and platform checks

Use the isolated checkout `/home/venkat/projects/D2C-be02-m3b`. Review/pin its local security/test commits first. The existing frozen interpreter is `/home/venkat/projects/D2C-backend-integration/.venv/bin/python` for venkat qualification only. It is not accessible to the postgres OS account; the [isolated operator capsule](003-m3b-attestation-operator-environment.md) uses a separate minimal system-Python environment outside the private home. Host inspection found PostgreSQL 18 tools, but actual cluster/extension compatibility is unqualified.

Owner-only read checks; stop on any collision. Never drop/recreate/stop an existing cluster to satisfy them:

```bash
set -euo pipefail
M3_PROVISIONING_OPTIONS='-c statement_timeout=60000 -c lock_timeout=45000 -c idle_in_transaction_session_timeout=30000 -c transaction_timeout=180000'
command -v pg_createcluster pg_ctlcluster pg_conftool psql
pg_lsclusters
test -z "$(ss -H -ltn 'sport = :55433')"
test ! -e /etc/postgresql/18/resolv_be02_m3
test ! -e /var/lib/postgresql/18/resolv_be02_m3
test ! -e /var/run/postgresql/.s.PGSQL.55433
```

Require zero listening-port output, no matching cluster name and all three absence checks passing. Existing names/paths/port usage require an owner decision, not cleanup. Cluster-wide role/database collision checks below run only against the newly created port 55433 cluster, never against 55432.

## 2. Create/configure NEW cluster only

```bash
set -euo pipefail
test ! -e /etc/postgresql/18/resolv_be02_m3
test ! -e /var/lib/postgresql/18/resolv_be02_m3
test -z "$(ss -H -ltn 'sport = :55433')"
sudo pg_createcluster 18 resolv_be02_m3 --port=55433 --start-conf=manual -- --auth-local=peer --auth-host=scram-sha-256
# Fresh-cluster setup only. The owner's current cluster is already corrected.
sudoedit /etc/postgresql/18/resolv_be02_m3/postgresql.conf
```

In that dedicated configuration file, use these exact assignments (one single-quote pair around string/unit values):

```text
listen_addresses = '127.0.0.1'
max_connections = 32
password_encryption = 'scram-sha-256'
statement_timeout = '2s'
lock_timeout = '250ms'
idle_in_transaction_session_timeout = '5s'
transaction_timeout = '5s'
```

Owner-resolved provisioning issue: unquoted address/unit values prevented startup, and passing literal quote characters through `pg_conftool` resulted in triple-quoted values. Targeted correction of these assignments resolved startup. Do not nest SQL/configuration quotes inside tool arguments or run a broad replacement over the file. Do not rerun/reload/restart the now-correct existing cluster as part of the attestation launcher fix. Runtime privileges, HBA and the reviewed worker limits are unchanged.

Before starting, put this **complete** first-match HBA in `/etc/postgresql/18/resolv_be02_m3/pg_hba.conf`, postgres owner/group, mode 0640. No preceding include/trust/allow rule. It is the exact manifest used by `expected_hba()`:

```text
local all postgres peer
local all venkat peer
local all +resolv_knowledge_reader reject
local all all reject
host resolv_be02_m3_fresh resolv_m3f_a1,resolv_m3f_a2,resolv_m3f_a3,resolv_m3f_a4,resolv_m3f_b1,resolv_m3f_b2,resolv_m3f_b3,resolv_m3f_b4,resolv_m3f_unbound 127.0.0.1/32 scram-sha-256
host resolv_be02_m3_upgrade resolv_m3u_a1,resolv_m3u_a2,resolv_m3u_a3,resolv_m3u_a4,resolv_m3u_b1,resolv_m3u_b2,resolv_m3u_b3,resolv_m3u_b4,resolv_m3u_unbound 127.0.0.1/32 scram-sha-256
host all +resolv_knowledge_reader 0.0.0.0/0 reject
host all +resolv_knowledge_reader ::/0 reject
host all all 0.0.0.0/0 reject
host all all ::/0 reject
```

```bash
sudo chown postgres:postgres /etc/postgresql/18/resolv_be02_m3/pg_hba.conf
sudo chmod 0640 /etc/postgresql/18/resolv_be02_m3/pg_hba.conf
sudo pg_ctlcluster 18 resolv_be02_m3 start
sudo -u postgres env PGOPTIONS="$M3_PROVISIONING_OPTIONS" psql -X -h /var/run/postgresql -p 55433 -U postgres -d postgres -v ON_ERROR_STOP=1
```

Worker defaults remain 2-second statement / 250-ms lock / 5-second transaction timeouts. They are not suitable for migration/catalog verification or deliberate coordination. The `PGOPTIONS` above applies only to operator provisioning connections; migrations use a separately authenticated venkat connection with the same bounded long profile. Do not change worker role privileges, global worker defaults or use postgres for migration execution.

| Connection purpose | Statement | Lock | Idle in transaction | Transaction | External bound |
| --- | --- | --- | --- | --- | --- |
| Ordinary synthetic worker | 2s | 250ms | 5s | 5s | 5s connect |
| Migration / full local verification / operator provisioning | 60s | 45s | 30s | 180s | Migration concurrency futures 240s |
| Operator lifecycle / backend proof / attestation collector | 30s | 10s | 30s | 120s | Operator process 150s |
| Test-only inventory / prepared / old-snapshot coordination probes | 15s | 5s | 30s | 90s | Barrier 10s; no production profile change |

The migration profile permits advisory-lock serialization and complete catalog scans. Its lock timeout is below statement timeout; transaction timeout covers the whole sequence. The coordination profile has idle allowance above the 10-second barrier and allows revocation/termination probes to finish. These are bounded qualification settings, not performance guarantees. An exceeded bound is a measured failure, never a reason to add privileges or remove guards. The short preflight query transaction is rolled back before waiting for the operator subprocess.

In this operator connection, verify identity and collision absence:

```sql
SELECT current_user,session_user,current_database(),current_setting('port'),version();
SELECT file_name,line_number,error FROM pg_hba_file_rules WHERE error IS NOT NULL;
SELECT rolname FROM pg_roles WHERE rolname IN ('venkat','resolv_app')
 OR rolname LIKE 'resolv_knowledge_%' OR rolname LIKE 'resolv_m3%';
SELECT datname FROM pg_database WHERE datname IN ('resolv_be02_m3_fresh','resolv_be02_m3_upgrade');
```

Require postgres/postgres/postgres/55433, PostgreSQL 18, and no collision/error rows. HBA/file inspection is administrative evidence, not worker privilege; no permission fallback or HBA widening is allowed.

## 3. Explicit new-cluster roles, never inherited administrator authority

Run as operator postgres in new cluster only. All worker identities start NOLOGIN. The `resolv_app` NOLOGIN role is a **new-cluster legacy-permission qualifier**, never inherited by workers; no existing production/runtime role is altered.

```sql
CREATE ROLE venkat LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_app NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_reader NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_security_owner NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE resolv_knowledge_binding_reader NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
GRANT resolv_knowledge_security_owner,resolv_knowledge_binding_reader TO venkat
 WITH INHERIT FALSE, SET TRUE, ADMIN FALSE;
DO $roles$
DECLARE prefix text; suffix text; identity_name text;
BEGIN
 FOREACH prefix IN ARRAY ARRAY['resolv_m3f_','resolv_m3u_'] LOOP
  FOREACH suffix IN ARRAY ARRAY['a1','a2','a3','a4','b1','b2','b3','b4','unbound'] LOOP
   identity_name:=prefix||suffix;
   IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname=identity_name) THEN
    RAISE EXCEPTION 'worker identity collision';
   END IF;
   EXECUTE format('CREATE ROLE %I NOLOGIN INHERIT NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION CONNECTION LIMIT 2',identity_name);
   EXECUTE format('GRANT resolv_knowledge_reader TO %I WITH INHERIT TRUE, SET FALSE, ADMIN FALSE',identity_name);
  END LOOP;
 END LOOP;
END;
$roles$;
REVOKE CONNECT,TEMPORARY ON DATABASE postgres,template0,template1 FROM PUBLIC;
```

No role membership gives workers SET/ADMIN authority. Private owners have no parent roles. The migration runs as independently authenticated `venkat`, never as postgres with SET ROLE to simulate it. Its INHERIT FALSE memberships require explicit SET LOCAL ROLE for private ownership operations.

## 4. NEW databases and ACL/default prerequisites

```bash
sudo -u postgres env PGOPTIONS="$M3_PROVISIONING_OPTIONS" createdb -h /var/run/postgresql -p 55433 -U postgres -T template0 -O venkat resolv_be02_m3_fresh
sudo -u postgres env PGOPTIONS="$M3_PROVISIONING_OPTIONS" createdb -h /var/run/postgresql -p 55433 -U postgres -T template0 -O venkat resolv_be02_m3_upgrade
sudo -u postgres env PGOPTIONS="$M3_PROVISIONING_OPTIONS" psql -X -h /var/run/postgresql -p 55433 -U postgres -d resolv_be02_m3_fresh -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION vector WITH SCHEMA public;'
sudo -u postgres env PGOPTIONS="$M3_PROVISIONING_OPTIONS" psql -X -h /var/run/postgresql -p 55433 -U postgres -d resolv_be02_m3_upgrade -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION vector WITH SCHEMA public;'
```

Require pgvector >=0.8.1. Do not install packages/extensions on another cluster as a fallback. In postgres admin connection:

```sql
REVOKE ALL ON DATABASE resolv_be02_m3_fresh,resolv_be02_m3_upgrade FROM PUBLIC,resolv_knowledge_reader;
GRANT CONNECT ON DATABASE resolv_be02_m3_fresh TO resolv_m3f_a1,resolv_m3f_a2,resolv_m3f_a3,resolv_m3f_a4,resolv_m3f_b1,resolv_m3f_b2,resolv_m3f_b3,resolv_m3f_b4,resolv_m3f_unbound;
GRANT CONNECT ON DATABASE resolv_be02_m3_upgrade TO resolv_m3u_a1,resolv_m3u_a2,resolv_m3u_a3,resolv_m3u_a4,resolv_m3u_b1,resolv_m3u_b2,resolv_m3u_b3,resolv_m3u_b4,resolv_m3u_unbound;
```

As postgres, execute the following in **each new database**, before running any application migration/qualification:

```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO venkat,resolv_app;
REVOKE EXECUTE ON ALL ROUTINES IN SCHEMA public FROM PUBLIC,resolv_knowledge_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE venkat REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE venkat IN SCHEMA public GRANT EXECUTE ON ROUTINES TO resolv_app;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_knowledge_security_owner REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE resolv_knowledge_binding_reader REVOKE EXECUTE ON ROUTINES FROM PUBLIC;
```

PostgreSQL's default PUBLIC access to large-object functions can allow mutations through SELECT, independently of table DML grants. In each NEW database, the operator must also apply this narrowly enumerated catalog-routine prerequisite. It preserves preexisting PUBLIC-derived legacy-role execution explicitly; migration 008 never executes as superuser or edits catalog function ACLs itself.

```sql
DO $large_objects$
DECLARE routine record;
BEGIN
 FOR routine IN
  SELECT p.oid,format('%I.%I(%s)',n.nspname,p.proname,pg_get_function_identity_arguments(p.oid)) AS signature,
   EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
           WHERE a.grantee=0 AND a.privilege_type='EXECUTE') AS public_execution
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname='pg_catalog' AND p.proname IN
   ('lo_create','lo_creat','lo_from_bytea','lo_put','lo_get','lo_open','loread','lowrite','lo_close',
    'lo_lseek','lo_lseek64','lo_tell','lo_tell64','lo_truncate','lo_truncate64','lo_unlink','lo_import','lo_export')
 LOOP
  IF routine.public_execution THEN
   EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO venkat,resolv_app',routine.signature);
  END IF;
  EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC,resolv_knowledge_reader',routine.signature);
 END LOOP;
END;
$large_objects$;
```

No worker direct routine grant, large-object ACL or payload storage is permitted. The local verifier checks effective execution denial for the group and every home-database pilot login, and requires no large objects. Other built-ins retain their internal privilege checks; this is not a general CPU/resource sandbox.

The explicit legacy-role execution grant preserves access previously inherited from PUBLIC (including vector constraint routines), without exposing it to workers. No PUBLIC/worker relation/sequence/default grants, foreign servers, unreviewed schemas/overloads/large-object ACLs. Verify effective catalog privileges, not only these command texts. Do not rerun blanket reader revocations after 008 column grants. Current unrelated DBs must have no worker CONNECT/CREATE/TEMP; exact HBA independently denies other/future databases even if an accidental future PUBLIC CONNECT appears.

## 5. Interactive credentials and administrative evidence

Credentials remain outside tracked files and DSN literals. Use independently generated secret-manager material (>=32 random bytes per login), enter using psql `\password LOGIN_NAME` interactively, and keep workers NOLOGIN until the controlled gates issue their immutable binding. No credentials are printed here. At minimum prepare fresh a1/a2/a3/a4/b1/unbound for the staged suite; unused identities remain NOLOGIN without credentials. Future upgrade authentication tests require corresponding u identities to be separately provisioned, never credential reuse.

Set an explicit <=24-hour validity (e.g. 23 hours) before binding; prepared tests reset expiry/LOGIN attributes via an **explicitly authorized operator action**, never CREATE ROLE or password changes. The issuance guard requires NOLOGIN during insertion and SERIALIZABLE isolation. The prepared suite requires separate `M3B_OPERATOR_ACK=1` and operator-approved noninteractive sudo access to run only the new-cluster psql lifecycle/termination steps. If that operator access is absent, the suite blocks; do not give venkat CREATEROLE/superuser or change HBA to compensate. Review the test's bounded `operator_sql()` commands before authorizing them. All migrations still execute through venkat's non-superuser connection.

To supply test authentication, use a protected operator-managed libpq PGPASSFILE outside the checkout, or interactively read/export `M3B_PASSWORD_RESOLV_M3F_A1` and analogous per-login environment variables. Do not put plaintext values in shell history, tracked files, command-line DSNs, logs or reports. The runbook does not create a plaintext credential file. A wildcard-database entry in an operator-managed passfile can support negative cross-database authentication probes; HBA must reject those before password validation.

Operator read-only attestation (after provisioning, before qualification; report must be <15 minutes old):

Follow the exact [isolated operator-environment and evidence handoff commands](003-m3b-attestation-operator-environment.md). The previous command attempted to execute the private-home uv/venv interpreter as postgres and failed before Python started. Do not change home/repository/venv permissions or grant database privileges to venkat to bypass peer authentication.

The replacement exports the pinned **4b4074a** collector/security modules (collector unchanged; security manifest now includes `lo_creat`) and pinned minimal dependencies into a root-owned capsule outside `/home/venkat`, executes it as postgres with isolated Python and a clean environment, and hands a mode-0600 report back to venkat. Preserve the explicit owner pin **7725449361572733740**; never silently repin from a query/result. The collector still checks its port/database/current+session user/system identity and refuses an existing output path. Regenerate into a new evidence directory after 15 minutes, without overwriting old evidence.

The six existing `M3B_PASSWORD_RESOLV_M3F_*` variables stay in the owner's interactive terminal. Export them by name only and later launch qualification directly from that terminal; the clean operator collector receives none of them. The handoff document gives the exact checks without printing values. No credential file or tracked password is introduced.

Stop after report validation for explicit owner authorization before migration 008. Report metadata is trusted operator-delivered evidence, not a self-authenticating token. Normal runtimes still receive no administrative catalog permissions.

## 6. Exact staged qualification — future authorization required

**None of the commands below is authorized by the correction pass.** After owner provisioning and explicit PostgreSQL execution authorization, run from `/home/venkat/projects/D2C-be02-m3b` with the reviewed correction commit checked out. No direct/unpinned `python -m db.migrate` invocation is part of this runbook.

Set these non-secret controls only after authorization; provide per-login secrets interactively as described above:

```bash
export BE02_M3B_PG=1
export M3B_OPERATOR_ACK=1
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
M3_TEST=tests/platform/test_knowledge_worker_security_postgres.py
```

Every selected gate requires a fresh valid operator report. If more than 15 minutes have elapsed, collect a new report into a **new** path using the same pinned `M3B_CLUSTER_ID`, then update `M3B_CLUSTER_ATTESTATION`; do not overwrite evidence or silently repin. All operator calls use the explicit Unix socket/port/postgres database. They set bounded session timeouts, check current/session user, port, database and `pg_control_system().system_identifier`, then perform the action **on that same psql session**, with ON_ERROR_STOP. A failed pin executes no requested action.

Each migration/reader physical connection has a fresh `application_name` marker. Before test SQL, the harness reads its own PID/identity, ends that preflight transaction, and asks the pinned operator to match PID + marker + login + database in `pg_stat_activity`. A different cluster or reused PID without that marker fails. This is qualification-only verification, not a worker session implementation or a grant of administrative visibility to readers.

Run stages in this exact order, with `-x` to stop on the first unexpected result:

```bash
# One-shot: both databases must be NEW/empty. Requires explicit migration acknowledgment.
BE02_M3B_APPLY=1 M3B_STAGE=migration "$M3_PY" -m pytest "$M3_TEST" -q -x

# One-shot: fresh binding registry must be empty. Creates only controlled synthetic fixtures.
M3B_STAGE=bindings "$M3_PY" -m pytest "$M3_TEST" -q -x

# Repeatable read-only/negative-authentication catalog gates, using persistent B1/unbound fixtures.
M3B_STAGE=read-only "$M3_PY" -m pytest "$M3_TEST" -q -x

# Repeatable permission/immutability denials; all attempted writes must fail/roll back.
# Run full negative stage while A1 and B1 are still active.
M3B_STAGE=negative "$M3_PY" -m pytest "$M3_TEST" -q -x

# Repeatable administrative DDL tampering within rolled-back transactions; NOT read-only.
M3B_STAGE=tamper "$M3_PY" -m pytest "$M3_TEST" -q -x

# One-shot, ordered: generations 2–4, revocation, prepared statement and termination probes.
M3B_STAGE=lifecycle "$M3_PY" -m pytest "$M3_TEST" -q -x
```

The explicit `M3B_STAGE` is mandatory: omitting it fails before a connection or process is opened; tests outside the selected stage are skipped. The common administrative evidence gate is repeated in every stage. No stage is reported executed in this correction pass.

| Stage | Safely rerunnable? | State requirements / effects |
| --- | --- | --- |
| `migration` | No, not on successfully migrated DBs | Fresh/upgrade rollback/replay/concurrency and preservation. Refuses populated starts; never clears/recreates a database. |
| `bindings` | No | Empty registry; issues initial A1/B1 bindings and synthetic owned metadata. Requires explicitly provisioned credentials; never creates roles or resets passwords. |
| `read-only` | Yes within credential/evidence validity | B1 and unbound login remain usable; pure schema/scope/default-timeout checks and refused cross-database connections. No binding lifecycle changes. |
| `negative` | Yes before lifecycle | Expected DML/DDL/LOB/authority/immutability denials. A1/B1 positive tenant fixtures must still be active. |
| `tamper` | Yes | Real DDL within outer transactions that roll back; NOT a read-only operation. Do not run simultaneously with other gates. |
| `lifecycle` | No | Consumes generations 2–4 and revokes A bindings; A4 is NOLOGIN at completion. Retained tombstones are intentional. |

After successful lifecycle completion, B1 remains the repeatable positive principal. Safe follow-up commands, with fresh evidence/valid B1 credentials:

```bash
M3B_STAGE=read-only "$M3_PY" -m pytest "$M3_TEST" -q -x
M3B_STAGE=negative "$M3_PY" -m pytest "$M3_TEST" -q -x -k 'not test_20 or b1'
M3B_STAGE=tamper "$M3_PY" -m pytest "$M3_TEST" -q -x
```

The selector excludes only the A1-positive case from `test_20`; A1 is deliberately revoked after lifecycle, so rerunning that positive test would be invalid. No registry cleanup, expiry rewrite, password reset or reactivation is a rerun mechanism. A failed one-shot stage may leave committed preceding fixtures: stop and inspect; request new owner-approved disposable resources if needed. Do not silently restart a stateful stage.

The long snapshot probes and multi-query negative inventories use the explicit coordination profile only for those test connections. `test_26_default_worker_timeouts_remain_short` separately asserts ordinary worker sessions still report `2s`, `250ms`, `5s`. There are no privilege/role/global-setting changes to achieve longer coordination windows.

No worker loop, source payload, provider execution, claims, leases, accounting, finalization, purge implementation or activation is enabled. M3-C remains unimplemented and requires separate authorization. After owner review of these corrections, the next planned action is provisioning and these PostgreSQL qualification stages, not another architecture redesign.
