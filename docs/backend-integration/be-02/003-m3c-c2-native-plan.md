# M3-C C2 — isolated native provisioning and execution plan

**Historical proposal, superseded for execution.** The owner requested evaluation
of namespace-local clients; [the explicit decision](003-m3c-c2-namespace-decision.md)
selects that arrangement without a host proxy. Use only the new
[review-pending executable runbook](003-m3c-c2-native-runbook.md) after separate
authorization. The original proposal below is retained as provenance.

Status: **PROPOSED FOR OWNER REVIEW; NOT EXECUTED**. 2027-01-02.
No namespace, OS account, role, database, credential, proxy or PostgreSQL service
has been provisioned. No native C2 test/harness is advertised as runnable yet.

## 1. Exact proposed isolation and endpoint contract

| Resource | Proposed exact identity / invariant |
|---|---|
| Network namespace | New `resolv_c2`; loopback only, no veth route to host/external services. |
| PGDATA | New `/var/lib/postgresql/resolv_c2_qualification`, owned by postgres, mode 0700. Must not exist before provisioning. Never reuse a 55432/55433 cluster directory. |
| Admin socket directory | New `/run/resolv-c2`, not `/var/run/postgresql`. Admin peer authentication only; workers explicitly rejected on sockets. |
| PostgreSQL server | PG18.7 + pgvector0.8.1 prerequisite, listen_addresses='127.0.0.1', internal namespace port 55433. Existing host port 55433 remains untouched. |
| Worker endpoint | Host 127.0.0.1:55434 via an operator-owned local TCP proxy into namespace loopback:55433. Only this reviewed forward is admitted. |
| System identifier | **New value unknown until provisioning**. Operator reads pg_control_system() on the new namespace server and rejects the old 7725449361572733740 pin. No invented pin, target manifest or native approval exists now. |
| Home DBs | `resolv_be02_m3_fresh`, `resolv_be02_m3_upgrade` **inside this separate cluster only**. Existing host DBs with those names are not selected. |
| Worker roles | Same immutable 008 namespace: resolv_m3f_a1..a4,b1..b4,unbound and corresponding resolv_m3u_*; all are NEW roles in NEW PGDATA, not modifications to existing roles. |
| Metadata tenant fixtures | New c2-tenant-a / c2-tenant-b, synthetic IDs/content only, no imported owner/customer records. |
| Authority profile | Per-login ReviewedLocalWorkerProfile with fresh profile/authority UUIDs, observed new cluster pin, own OID, exact home DB, tenant, binding generation and credential reference/epoch. Explicit bootstrap allowlist; no default native selection. |

The isolation is necessary because immutable migration 008, its guard/helper and
verifier require the reviewed *server* port, database names and role prefixes.
Simply applying 008 to a new ordinary host port or differently named DB would
fail; changing 008 or bypassing preflight is forbidden. An isolated namespace
preserves those semantics while excluding the original cluster physically.

This local proxy is trusted operator transport, not production TLS authentication.
SCRAM authenticates the independent worker login; a configured system pin or
returned port is not cryptographic production server identity. The worker never
queries control catalogs and receives no administrator callback.

## 2. Provisioning sequence requiring separate owner authorization

The following is a reviewed sequence proposal, not authority to run it. Abort
on *any* path/name/port collision; never silently choose another endpoint or delete
an existing resource. Verify required PostgreSQL binaries, pgvector and iproute2/
socat availability first; no implicit package installation/download is permitted.
All operator commands must be adapted into a separately reviewed namespace-only
launcher before execution. No existing M3-B operator_sql or one-shot gate is used.

1. Owner verifies namespace resolv_c2 absent, proposed PGDATA/socket paths absent,
   and host TCP55434 unused. Record existing host cluster identities/services as
   preservation evidence without migrating or logging into their worker roles.
2. Create the new namespace and enable *only* its loopback. Create new PGDATA and
   socket paths with appropriate postgres ownership. Initialize with PG18 initdb,
   peer local administrative authentication and SCRAM host authentication.
3. Write the new cluster configuration with literal correctly quoted values:

   ```conf
   port = 55433
   listen_addresses = '127.0.0.1'
   unix_socket_directories = '/run/resolv-c2'
   password_encryption = 'scram-sha-256'
   statement_timeout = '30s'
   lock_timeout = '10s'
   idle_in_transaction_session_timeout = '30s'
   transaction_timeout = '120s'
   ```

   These are operator provisioning/verification limits, not worker limits. Start
   pg_ctl inside resolv_c2 against only this new PGDATA. Do not call pg_createcluster
   against the host service registry or change systemd's existing clusters.
4. In that namespace, postgres provisions new migration identity venkat with
   NOSUPERUSER/NOBYPASSRLS/NOCREATEDB/NOCREATEROLE and two new owned databases.
   Enable pgvector in public as operator. Provision all 18 worker identities and
   the three private roles with the exact reviewed 008 role flags/membership:
   reader/private owners NOLOGIN/NOINHERIT; worker INHERIT, connection limit2,
   NOSUPERUSER/NOBYPASSRLS/NOCREATEDB/NOCREATEROLE/NOREPLICATION; reader membership
   INHERIT TRUE / SET FALSE / ADMIN FALSE. Migration identity SET TRUE/INHERIT FALSE
   only to the two private owners. Preserve restricted application runtime grants.
5. Render the exact ten HBA rules from unchanged
   db.knowledge_worker_attestation.expected_hba(): postgres/venkat local peer,
   reader local reject, all local reject, two exact per-home-DB SCRAM allowlists,
   then reader/all IPv4+IPv6 rejection. No HBA include, mapping, broad trust,
   caller host or unrestricted worker CONNECT/TEMP/CREATE privilege.
6. Revoke effective PUBLIC/default capabilities in the *new cluster only*, including
   every BLOCKED_CATALOG_ROUTINES overload and lo_creat. Restrict all five new
   database ACLs and schema/default privileges exactly as in the accepted pilot
   specification. Capture effective/transitive rights, not just direct ACL text.
7. New worker passwords are synthetic, entered interactively with psql \password
   inside the new namespace operator channel, never shell literals/tracked SQL.
   Issue bounded expiry <=24h. Enable only the newly approved A1/B1/unbound logins
   needed for each home DB; others remain NOLOGIN. No existing credential variable,
   binding or password is reset/reused. Secret references/epochs are fresh IDs.
8. Independently authenticate as migration venkat using peer authentication through
   `/run/resolv-c2` *inside the namespace*. It is not SET ROLE qualification.
   Operator obtains/records the new system identifier, pg18/vector versions and
   actual server port on that same pinned cluster. New operator evidence must pass
   the unchanged attestation validator with the **new explicit pin**.
9. Apply unchanged 001–008 only to the new DBs, using explicit
   through_revision='008_knowledge_worker_security'. Fresh and populated-upgrade
   preparation may be separate new DB paths as in the accepted plan; never reuse
   old one-shot evidence/tests. Capture before/after ledgers and schema verification.
   SQLAlchemy schema/catalog verification uses independently authenticated venkat;
   administrative HBA/cluster evidence stays a separate read-only channel.
10. Operator captures and reviews full native CHECK definitions and full pg_index/
    index-definition inventory, including uniqueness, predicates, expressions,
    included columns, validity/readiness and classes. The current verifier's pass
    is insufficient for those follow-ups. Any unexpected drift stops qualification.
11. Seed complete synthetic canonical graphs as owner, flushing deferred integrity
    constraints before changing tenant context. Issue initial binding generation1
    through the existing SERIALIZABLE guard semantics, with exact new role OID,
    validity and home association. Create private immutable profile evidence with
    actual OIDs/pin/UUIDs and exact reviewed scope; never substitute unit-test pins.
12. Start the independently reviewed, process-bounded operator TCP forward listening
    only on host127.0.0.1:55434 and connecting only to namespace127.0.0.1:55433.
    Namespace entry belongs to operator plumbing, never to worker code. Pin the
    forward's namespace, PID, PGDATA and target; reject endpoint/namespace changes.
    Direct host bridge networking would alter source-HBA semantics and is not an
    interchangeable substitute. Then validate from the *host worker endpoint* with
    genuinely independent TCP SCRAM logins and explicit private secret resolution.

Every step needs an exact new-resource launcher and collision/pin checks reviewed
before provisioning authorization. Existing runbook shell commands target the
preserved host cluster and **must not be copied/executed unchanged**. The unchanged
attestation collector/validator may be reused in the new operator environment;
the old launcher/operator_sql fixed socket and M3B environment gates may not.
No runtime worker gets access to either operator launcher or control catalogs.

## 3. Staged native execution matrix

Future test module proposal: tests/platform/test_knowledge_worker_sessions_postgres.py.
It is not implemented or executed in this increment. Collection must be inert;
execution must require explicit owner acknowledgement, NEW namespace/PID/pin,
exact profile file, fresh operator attestation (<15min), exact host 55434 endpoint,
reviewed complete CHECK/index evidence and separately approved credential handles.
Absence of any evidence skips/refuses safely; there is no default M3-B URL/env.

| Stage | Required actual native assertions |
|---|---|
| N0 admission | Namespace/PGDATA/endpoint pin, fresh attestation, exact008 ledger, full schema/grant/RLS/default/routine checks, independently authenticated venkat vs operator evidence. |
| N1 positive | Independent A/B TCP SCRAM, current_user=session_user exact own OID, fresh helper generation/tenant, READ COMMITTED READ ONLY, local GUC, metadata on every allowed relation; immutable detached complete results and physical backend close. |
| N2 negative | Wrong password/login/OID/epoch/home DB/pin/profile; Unix worker rejection; missing/unbound/expired/revoked scope; forged GUC; cross-tenant reads/forbidden columns; DML/DDL/functions/LOB access denied independently of facade. |
| N3 bounds | Empty/exact limit/limit+1; oversized single projected metadata row; aggregate bytes; UTF-8/escaping; named cursor fetch1 and server-side row/byte guards; explicit errors with no partial results; no unbounded fetchall. |
| N4 failures | Connect failure/no retry; role/permission drift; parsing/result-shape failures; server statement/transaction timeout, lock timeout, mid-read disconnect; rollback/close errors deny output. Record libpq actual timeout granularity and uninterruptible-driver limits. |
| N5 isolation | Concurrent same-epoch calls produce one backend and bounded admission failure; fresh authentication/scope every next read; independent A/B factories no authority leakage; disposed factory denies new work. |
| N6 lifecycle | New-resource-only operator expiry/revocation between reads denies the next fresh scope; no old fixture reactivation. Cursor/statement retained-snapshot semantics remain explicit, not instantaneous revocation. |
| N7 cleanup | New factories closed; every used backend gone; zero commits by adapter; operator observes final ledgers/tombstones/grants and original resource preservation. |

Test code must compare backend observations through the newly approved operator
channel only during qualification, not insert an administrator callback in runtime.
No QueuePool, DISCARD ALL reuse, async cancellation API or C3 implementation.
Existing M3-B stage results remain historical and are never counted as C2 evidence.

## 4. Credential lifecycle and retention/cleanup

Use private mode0600 ephemeral references/credentials outside Git, and mode0700
evidence directories. Do not print connection kwargs, DSNs, capability repr or raw
driver tracebacks. The runtime holds secret values only transiently at connect;
Python strings do not provide guaranteed memory zeroization, which remains a
credential-lifetime limitation for native review.

Only operator authority can issue/revoke in the NEW registry; preserve immutable
bindings/tombstones. On planned cleanup revoke new bindings, NOLOGIN new worker
identities and dispose adapters; independently observe no surviving worker backend.
Stop only the task-owned proxy and new pg_ctl service, then retain PGDATA/evidence
for owner review. Namespace/path deletion requires an explicit retention decision;
no global prune, host cluster stop, old tombstone cleanup or credential reset.

## 5. Blocking decisions before execution

Owner must approve the proposed namespace/proxy/provisioning surface, actual
new cluster pin and profile evidence after provisioning, full CHECK/index review,
namespace-aware operator launcher/attestation delivery and native test code/commands.
None is implicitly authorized by this preparation report. If the required local
tools/namespace isolation are unavailable, stop and propose an alternative for
review; do not fall back to host 55433, broaden HBA or weaken migration preflight.
