# M3-B final-state read-only verification plan

Status: **owner authorized; executed successfully on 2027-01-01**. Baseline
implementation `3140a5f73f292be0f3b2402e6f0846386d835468`, approved plan at
`ce1fe8ae2bdd9e0803da116e956b508e0202095f`. See the
[completed execution results](003-m3b-final-state-results.md).

The original plan body below is preserved as the reviewed specification; its
future-tense instructions and authorization request describe the pre-execution
state. Execution is complete, not authority to repeat queries or stages. Owner
acceptance and M3-C implementation remain separate decisions.

## Scope and admission

Only the existing dedicated cluster is in scope: Unix socket
`/var/run/postgresql`, port **55433**, system identifier
**7725449361572733740**; databases **resolv_be02_m3_fresh** and
**resolv_be02_m3_upgrade**. No port 5432/55432, hosted database, new role or DB.

After explicit approval, generate a fresh administrative report with the existing
root-owned capsule pinned to `4b4074af512483c3727328fee96232b6400bcb1d`, following
[the unchanged runbook](003-m3b-attestation-operator-environment.md). Use a new
private evidence directory, never overwrite old reports. Validate it through
`load_attestation()` and its literal cluster pin before inspection. It must remain
younger than 15 minutes. No password, PG auth file or credential-bearing URL enters
logs. No credential reset, role reactivation or binding issuance is permitted.

Owner coordination must stop all other qualification/provisioning activity during
the observation window. Use bounded READ ONLY transactions and a consistent
snapshot per database. There is no atomic snapshot across two databases: record
each start/end time and report interference rather than claim a global instant.

## Two separate observer channels

1. **Operator observation:** the existing postgres OS/database identity reads the
   pin, catalogs and bounded registry audit fields. Start with
   `default_transaction_read_only=on`, explicit READ ONLY transactions, 20-second
   statement and 2-second lock limits. Perform the pin check on that same session
   before reading data. Do not use this administrative visibility as evidence of
   ordinary worker RLS behavior.
2. **Non-superuser verification:** independently authenticated `venkat` connects
   directly to each exact pilot database. Reuse reviewed qualification backend
   certification (PID + fresh application nonce + identity matched by the pinned
   operator). Set default transaction read-only before the first statement. Check
   current_user=session_user=venkat and NOSUPERUSER/NOBYPASSRLS. Call only the
   existing schema/security verifiers, with explicit target 008. End in ROLLBACK
   and close/dispose on success or exception. No role grants or SET ROLE needed.

The certification operator channel reads only existing administrative metadata;
it never provisions, terminates sessions or mutates roles. No new worker login,
revoked-principal authentication attempt, source read or synthetic mutation test
is included in this request. Existing worker secrets need not be supplied to the
agent. If sudo access is missing, use the approved private mechanism; do not paste
secrets into chat or broaden permissions.

## Exact query/verification sequence

The following describes the reviewed query set for each database. Statements
are proposals, not commands already run. Connection targets are hardcoded to the
two names above, not an arbitrary DATABASE_URL or owner-supplied SQL string.

### A. Pin and transaction identity

Operator session, after starting READ ONLY:

```sql
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL statement_timeout='20s';
SET LOCAL lock_timeout='2s';
DO $pin$ BEGIN
 IF current_user<>'postgres' OR session_user<>'postgres'
 OR current_setting('port')<>'55433'
 OR current_database() NOT IN ('resolv_be02_m3_fresh','resolv_be02_m3_upgrade')
 OR (SELECT system_identifier::text FROM pg_catalog.pg_control_system())<>'7725449361572733740'
 THEN RAISE EXCEPTION 'Dedicated cluster identity mismatch'; END IF;
END $pin$;
SELECT current_user,session_user,current_database(),current_setting('port'),
       current_setting('transaction_read_only'),current_setting('server_version');
```

If any check fails, ROLLBACK and stop. Record the actual version; do not silently
repin or infer identity from the port alone. Every connection gets its own check.

### B. Migration ledger, extension and schema

```sql
SELECT version FROM public.schema_migrations ORDER BY version;
SELECT e.extversion,n.nspname
FROM pg_catalog.pg_extension e
JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace WHERE e.extname='vector';
SELECT nspname,pg_catalog.pg_get_userbyid(nspowner),nspacl
FROM pg_catalog.pg_namespace WHERE nspname IN ('public','knowledge_security');
SELECT count(*) FROM pg_catalog.pg_largeobject_metadata;
```

Require the exact supported ordered 001–008 ledger in **both** databases,
pgvector >=0.8.1 in public, the reviewed private schema owner and zero large
objects. No migration replay, schema repair or artifact cleanup is permitted.
If the observed state differs, preserve evidence and stop for review.

### C. Registry generations and retained tombstones

```sql
SELECT login_oid,login_name,tenant_id,binding_generation,predecessor_login_oid,
       state,valid_until,revoked_at,revoked_by,revoke_reason
FROM knowledge_security.worker_bindings
ORDER BY tenant_id,binding_generation;
SELECT tenant_id,binding_generation,count(*)
FROM knowledge_security.worker_bindings
GROUP BY tenant_id,binding_generation HAVING count(*)<>1;
SELECT tenant_id,count(*) FILTER (WHERE state='active') AS active_count
FROM knowledge_security.worker_bindings GROUP BY tenant_id;
```

Compare each binding's stored OID/name with pg_roles, immutable home database,
tenant, predecessor and generation chain. Compare role expiry with stored expiry,
and record expired values rather than resetting them. Verify terminal timestamps
and reasons, no unrevoking or reassignment, no more than two active bindings.

Expected **from test assertions, not yet observed here**: fresh tenant A has
generations 1–4 retained and revoked; B1 remains its positive-control binding.
Upgrade registry is expected empty from the executed upgrade-only path. Unexpected
rows are evidence requiring review, not permission to delete them. Do not assume
all revoked roles are NOLOGIN: the lifecycle specifically disables/terminates A4;
registry revocation separately denies other old identities.

Also record bounded per-tenant aggregate row counts for the exact 14 tables in
`WORKER_COLUMNS`, using only those trusted identifiers. Use the operator read-only
observer so FORCE RLS cannot hide another tenant's fixture. Do not read document
text, bytes, vector values, canonical payloads, auth records or arbitrary tables.
Compare these aggregates before/after observation; do not interpret a synthetic
running-job row as an enabled processing worker.

### D. Effective privileges, HBA/role envelope and policies

- Fresh validated operator report must still show the exact HBA inventory,
  private role flags/memberships and home-database CONNECT isolation. Read role
  names, OIDs, flags, expiry and membership options from pg_roles/pg_auth_members;
  **never query pg_authid/password hashes**. No ALTER ROLE or backend signaling.
- Read public/private relation ownership, ENABLE/FORCE flags and pg_policies
  for all 14 relations. Compare exact original names/roles/commands/modes and
  A/B versus A/A families, plus the single restrictive worker-bound policy.
- Use the existing effective column, table, sequence, routine, schema and default
  ACL verifiers for the reader and every home-database login, including revoked
  logins. Check PUBLIC/inherited/grant-option effects and all blocked large-object
  routines, including lo_creat. Grants can remain on a revoked login; the registry
  scope and login state are distinct controls.
- Inspect the existing native column/FK manifests, registry CHECK/index inventory,
  helper/guard definitions, ownership, security attributes and trigger metadata
  through the unchanged verifier. Do not claim exhaustive CHECK/index mutation
  coverage beyond its documented behavior.

### E. Existing schema verifier on independent venkat connections

After operator observation and fresh evidence validation, the following is the
proposed non-superuser verification block. It is shown for review and has **not
executed**. `M3B_CLUSTER_ATTESTATION`, the literal `M3B_CLUSTER_ID` and
`M3B_OPERATOR_ACK=1` must already be supplied through the reviewed owner channel.
The certification helper performs only pinned identity/catalog queries; its
operator capability must not be reused for any mutation command.

```python
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool
from db.migrate import verify_schema
from db.knowledge_worker_verification import verify_worker_security
from tests.knowledge_worker_pg_preflight import (
    load_attestation, qualification_nonce, attach_qualification_identity,
)

load_attestation()
for database in ('resolv_be02_m3_fresh', 'resolv_be02_m3_upgrade'):
    nonce = qualification_nonce()
    engine = create_engine(
        URL.create('postgresql+psycopg2', username='venkat', database=database,
                   query={'host':'/var/run/postgresql', 'port':'55433'}),
        poolclass=NullPool, hide_parameters=True,
        connect_args={'connect_timeout':5, 'application_name':nonce,
            'options':'-c default_transaction_read_only=on '
                      '-c statement_timeout=20000 -c lock_timeout=2000 '
                      '-c transaction_timeout=30000'})
    attach_qualification_identity(engine, login='venkat', database=database, nonce=nonce)
    @event.listens_for(engine, 'commit')
    def no_commit(connection):
        raise RuntimeError('Final-state observation cannot COMMIT')
    try:
        # verify_schema opens its own connection; defaults and certification
        # therefore apply at engine level on EVERY checkout.
        load_attestation()
        verify_schema(engine, through_revision='008_knowledge_worker_security')
        with engine.connect() as conn:
            try:
                conn.exec_driver_sql(
                    'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
                assert conn.execute(text('SELECT current_user,session_user')).one() == ('venkat','venkat')
                assert conn.exec_driver_sql('SHOW transaction_read_only').scalar_one() == 'on'
                assert conn.exec_driver_sql(
                    'SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user'
                ).one() == (False,False)
                verify_worker_security(conn)
            finally:
                conn.rollback()
        print(database, 'read-only schema and standalone security verification passed')
    finally:
        engine.dispose()
```

No processing test or historical one-shot gate is invoked. Unexpected failure
stops this procedure; it does not trigger migration, grant, pool or credential
repair. The bounded observer profile is separate from worker role settings.

### F. End and compare

ROLLBACK every observer transaction in finally and close/dispose connections;
reject any attempted COMMIT. Compare before/after structural/privilege/registry
snapshots, excluding observation timestamps and backend activity counters. Preserve
the comparison specification and hashes; this is not a physical WAL equality
claim. No `DISCARD`, DDL, GRANT/REVOKE, UPDATE, DELETE, INSERT, credential rotation,
termination, source payload or financial/provider operation is in this plan.

Keep raw output outside Git, mode 0600 under a new private directory. Append only
a sanitized result and evidence hashes to the closure report after owner review.
Failures remain evidence; no automatic reconciliation is authorized.

## Authorization requested

Authorize the preceding **read-only observation and verification only** on the
two pinned pilot databases, including fresh read-only administrative attestation
generation. No migration, binding, lifecycle, tamper or negative-stage rerun is
requested. Until that approval is received, all final-state entries remain
**planned/not executed**. M3-B acceptance and M3-C implementation require separate
decisions even if this observation passes.
