# M3-B dedicated pilot provisioning — owner review, NOT executed

This is a proposed operator runbook. **Do not execute it until provisioning and PostgreSQL migration execution are separately authorized.** No cluster, roles, databases or credentials have been provisioned by M3-B. Port 55432 and all existing lab/schema-test/M2/developer databases are excluded.

## 1. Collision and platform checks

Use the isolated checkout `/home/venkat/projects/D2C-be02-m3b`. Review/pin its local security/test commits first. The existing frozen interpreter is `/home/venkat/projects/D2C-backend-integration/.venv/bin/python`; no dependency installation is required. Host inspection found PostgreSQL 18 tools, but actual cluster/extension compatibility is unqualified.

Owner-only read checks; stop on any collision. Never drop/recreate/stop an existing cluster to satisfy them:

```bash
set -euo pipefail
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
sudo pg_conftool 18 resolv_be02_m3 set listen_addresses 127.0.0.1
sudo pg_conftool 18 resolv_be02_m3 set max_connections 32
sudo pg_conftool 18 resolv_be02_m3 set password_encryption scram-sha-256
sudo pg_conftool 18 resolv_be02_m3 set statement_timeout 2s
sudo pg_conftool 18 resolv_be02_m3 set lock_timeout 250ms
sudo pg_conftool 18 resolv_be02_m3 set idle_in_transaction_session_timeout 5s
sudo pg_conftool 18 resolv_be02_m3 set transaction_timeout 5s
```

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
sudo -u postgres psql -X -h /var/run/postgresql -p 55433 -U postgres -d postgres -v ON_ERROR_STOP=1
```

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
sudo -u postgres createdb -h /var/run/postgresql -p 55433 -U postgres -T template0 -O venkat resolv_be02_m3_fresh
sudo -u postgres createdb -h /var/run/postgresql -p 55433 -U postgres -T template0 -O venkat resolv_be02_m3_upgrade
sudo -u postgres psql -X -h /var/run/postgresql -p 55433 -U postgres -d resolv_be02_m3_fresh -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION vector WITH SCHEMA public;'
sudo -u postgres psql -X -h /var/run/postgresql -p 55433 -U postgres -d resolv_be02_m3_upgrade -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION vector WITH SCHEMA public;'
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
   ('lo_create','lo_from_bytea','lo_put','lo_get','lo_open','loread','lowrite','lo_close',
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

```bash
sudo -u postgres env PYTHONPATH=/home/venkat/projects/D2C-be02-m3b /home/venkat/projects/D2C-backend-integration/.venv/bin/python -m db.knowledge_worker_attestation --output /tmp/resolv-m3b-cluster-attestation.json
```

Refuses an existing output file. It records safe role/membership/database ACL/HBA/server identity metadata, never passwords. Pin its `system_identifier` separately as `M3B_CLUSTER_ID` from operator evidence; set `M3B_CLUSTER_ATTESTATION` to its path. This trusted operator report is not a self-authenticating credential/token. Normal schema verification does not read HBA/control-system catalogs or grant their access to applications/workers. Missing/malformed/expired/incomplete administrative evidence blocks qualification.

## 6. Separate future execution authorization

**The following command is not authorized by completing M3-B.** It both applies migrations on the new DBs and runs controlled role-lifecycle/negative/concurrency tests. Owner must separately authorize PostgreSQL execution, review the prepared source and supply administrative evidence/credentials first:

```bash
BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 /home/venkat/projects/D2C-backend-integration/.venv/bin/python -m pytest tests/platform/test_knowledge_worker_security_postgres.py -q
```

Run from the isolated checkout. First gate validates operator evidence; fresh/upgrade gates refuse populated databases. Tests are a staged one-shot lifecycle through generations 1–4 and retained tombstones, not a resettable fixture. Some final bindings are revoked/NOLOGIN; do not rerun the whole file on that state or delete rows to recover it. Request new disposable provisioning if another initial qualification is needed. No old lab/database is a substitute.

No worker loop, source payload, provider execution, claims, leases, accounting, finalization, purge implementation or activation is enabled. Pool adapter/reset implementation remains M3-C and requires another authorization after M3-B and database qualification review.
