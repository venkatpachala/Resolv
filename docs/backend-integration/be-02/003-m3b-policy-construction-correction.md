# M3-B owner PostgreSQL failure: temporary policy-construction authority

Recorded 2026-12-31. This is a separate correction record, not M3-B acceptance.
No PostgreSQL migration was re-executed in this correction pass.

## Historical evidence and working baseline

The owner reported qualification at `dc11c50`:

- Capsule preparation, installation and actual postgres-user isolated import passed.
- Live pinned administrative attestation generation/validation passed.
- Six worker credential variables were supplied in the owner's terminal.
- `test_00_operator_attestation_required_before_any_migration`: passed.
- `test_01_fresh_rollback_replay_serialized_migration`: failed with SQLSTATE
  `42501`, `permission denied for schema knowledge_security`, while migration
  008 constructed the restrictive policies.
- Pytest stopped with **1 passed, 1 failed; 56 remaining tests unexecuted**.

These are owner results; they are not agent-executed PostgreSQL qualification.
Original acceptance and qualification records remain unchanged.

The actual clean checkout at the start of this correction was
`70c6aa9f4e4ad0583a38c2be6b2693feed5888e5` on
`feat/be-02-m3b-integration`. It contains the already-published PR 40 fixes
`4b4074a` and `70c6aa9`. Fetched main is `91017d0`. No merge, rebase, history
rewrite or push was performed during this correction. The existing history and
the explicit pilot opt-in are preserved.

## Root cause and minimum permissions

The independently authenticated migration login owns the 14 public relations,
but has INHERIT FALSE / SET TRUE membership in the two private owner roles.
After `RESET ROLE`, it therefore cannot resolve the schema-qualified helper
name in a `CREATE POLICY` expression.

PostgreSQL checks table ownership and transforms policy expressions at policy
creation. Qualified function lookup requires schema USAGE. It does not execute
the policy helper during construction; routine EXECUTE is needed by the later
querying worker, not by the policy author. References:
[PostgreSQL 18 policy construction](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/commands/policy.c),
[qualified function lookup](https://github.com/postgres/postgres/blob/REL_18_STABLE/src/backend/catalog/namespace.c).
This source review does not replace the pending native PostgreSQL rerun.

Migration 008 now:

1. Switches to the existing private schema owner, as before.
2. Revokes the helper owner's temporary schema CREATE, as before.
3. Grants only `USAGE ON SCHEMA knowledge_security TO SESSION_USER`.
4. Resets to the independently authenticated public-table owner and constructs
   the unchanged restrictive policies and column allowlist.
5. Switches back to the schema owner, revokes that temporary USAGE from
   `SESSION_USER`, and resets to the original identity before returning.

`SESSION_USER` is PostgreSQL's authenticated identity, unchanged by SET ROLE;
it is not caller-supplied configuration. No routine EXECUTE, registry SELECT,
schema CREATE, ownership, grant option, PUBLIC access, superuser or BYPASSRLS
authority is added. No helper-owner transition is required for this correction
because no routine ACL changes are needed.

GRANT/REVOKE run in the existing single serialized migration transaction.
Successful migration removes USAGE before commit. Any intermediate exception
propagates to `apply_migrations`, which rolls back the entire transaction,
including schema creation, temporary grants, policies and the ledger. It does
not attempt cleanup SQL inside an already-aborted transaction or commit early.

## Remaining ownership and verifier review

| Operation | Authority / final state |
|---|---|
| Create private schema | Migration identity explicitly assigns the private schema owner. |
| Registry, guard, triggers and registry policies | Schema/registry owner; no PUBLIC registry or guard access. |
| Create scope helper | Separate helper owner, with bounded SELECT and temporary private-schema CREATE. CREATE is revoked after definition. |
| Registry tenant FK | Temporary REFERENCES on tenant id for registry creation, then revoked. |
| Public restrictive policies / worker columns | Original public-table owner; temporary schema USAGE only. |
| Scope helper execution | Existing reader EXECUTE grant; helper remains SECURITY DEFINER with the same owner and fixed search path. |
| Final migration identity | Restored current_user=session_user; no effective private schema USAGE/CREATE or scope-helper EXECUTE. |
| Latest verifier | Unchanged. It reflects private metadata via catalog/OID queries, not source/registry SELECT or scope-helper execution. Native verifier operation after revocation remains a rerun gate. |

No other ownership-transition defect was identified by this focused static
review. That is not a claim that the remaining native migration/verifier gates
have passed. Prepared fresh and upgrade gates now assert final identity and
effective permission removal, including before injected failure verification.

## Executed read-only rollback diagnostics

After explicit owner authorization for diagnostics, the agent used a separate
postgres operator connection for each **port-55433** database. Every session
entered `BEGIN READ ONLY`, checked current/session user, database, port and the
literal system identifier **7725449361572733740** before catalog inspection,
and ended with ROLLBACK. This operator observation grants no migration/runtime
authority and is not a replacement for fresh administrative attestation.

| Observation | `resolv_be02_m3_fresh` | `resolv_be02_m3_upgrade` |
|---|---|---|
| Pinned cluster and transaction_read_only=on | Confirmed | Confirmed |
| Public table/view/sequence/foreign-table inventory | Empty | Empty |
| Migration ledger | Absent | Absent |
| `knowledge_security` schema / private routines | Absent / 0 | Absent / 0 |
| Worker restrictive policies | 0 | 0 |
| pgvector | 0.8.1 retained | 0.8.1 retained |
| Large objects | 0 | 0 |
| Owner role transitions | SET true / inherited USAGE false for both private owner roles | Same |
| Enabled synthetic worker logins (cluster-wide) | 0 | 0 |

The failed fresh migration left no persistent schema/ledger artifacts. The
upgrade database is still untouched and empty, as its gate requires. Both are
suitable for the one-shot fresh/upgrade tests without reset/drop/recreation,
**after** the prerequisite below is corrected and the owner authorizes rerun.
No port-55432 connection was opened and no credential, membership, role flag,
database ACL or source record was changed by these diagnostics.

### Outstanding prerequisite observed, not modified

Read-only effective-privilege inspection found `pg_catalog.lo_creat(integer)`
still callable by `resolv_knowledge_reader` in **both** pilot databases. The
published PR 40 correction already adds it to the revocation/verifier inventory.
Running current code before applying that operator prerequisite will fail the
verifier; do not remove the check or return to the incomplete manifest.

The following is a **proposed owner operation**, not executed or automatically
authorized by this report. It changes only the omitted function ACL in the two
named databases and preserves formerly PUBLIC-derived legacy execution. Review
and authorize it before execution; preserve the original provisioning evidence.

```bash
set -euo pipefail
for M3_DB in resolv_be02_m3_fresh resolv_be02_m3_upgrade; do
  sudo -u postgres psql -X -v ON_ERROR_STOP=1 \
    -h /var/run/postgresql -p 55433 -U postgres -d "$M3_DB" <<'SQL'
BEGIN;
SET LOCAL statement_timeout='10s';
SET LOCAL lock_timeout='2s';
DO $pinned_acl$
BEGIN
 IF current_user<>'postgres' OR session_user<>'postgres'
 OR current_setting('port')<>'55433'
 OR current_database() NOT IN ('resolv_be02_m3_fresh','resolv_be02_m3_upgrade')
 OR (SELECT system_identifier::text FROM pg_catalog.pg_control_system())<>'7725449361572733740'
 THEN RAISE EXCEPTION 'Dedicated cluster identity mismatch'; END IF;
 IF EXISTS (
   SELECT 1 FROM pg_proc p,
     LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   WHERE p.oid='pg_catalog.lo_creat(integer)'::regprocedure
     AND a.grantee=0 AND a.privilege_type='EXECUTE'
 ) THEN
   GRANT EXECUTE ON FUNCTION pg_catalog.lo_creat(integer) TO venkat,resolv_app;
 END IF;
 REVOKE EXECUTE ON FUNCTION pg_catalog.lo_creat(integer) FROM PUBLIC,resolv_knowledge_reader;
 IF has_function_privilege('resolv_knowledge_reader',
   'pg_catalog.lo_creat(integer)','EXECUTE') THEN
   RAISE EXCEPTION 'Reader still has effective lo_creat execution';
 END IF;
END $pinned_acl$;
SELECT NOT has_function_privilege('resolv_knowledge_reader',
 'pg_catalog.lo_creat(integer)','EXECUTE') AS reader_denied;
COMMIT;
SQL
done
```

## Capsule compatibility and safe rerun

This correction changes only `db/migrations_v8.py`, two test files and this
report. It changes **none** of the capsule's three pinned source modules,
lockfile, exporter, helper/guard definitions or attestation contract. It needs
no new capsule source version relative to current `70c6aa9`.

However, the owner's historical `dc11c50` procedure exported `1ca44af`, while
the current exporter already pins **4b4074af512483c3727328fee96232b6400bcb1d**
following PR 40. Follow the current
[capsule runbook](003-m3b-attestation-operator-environment.md) to install that
version into its own new directory if not yet installed. Preserve the old
capsule; never silently overwrite it. Generate a new mode-0600 administrative
report with the same literal cluster pin and current ACL evidence. Old reports
are retained as historical evidence; they must not be reused after their
15-minute freshness bound or the prerequisite ACL change.

After the owner reviews this local commit, explicitly authorizes the ACL
prerequisite and migration rerun, and generates/validates fresh evidence:

```bash
cd /home/venkat/projects/D2C-be02-m3b
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
M3_TEST=tests/platform/test_knowledge_worker_security_postgres.py
export M3B_CLUSTER_ID=7725449361572733740
# Set M3B_CLUSTER_ATTESTATION to the newly validated private report path.
# Keep the six existing password variables in this same owner terminal.
# Do not print them, export a dotenv file, use sudo -E or run pytest as postgres.
BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 M3B_STAGE=migration \
  "$M3_PY" -m pytest \
  "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
  "$M3_TEST::test_01_fresh_rollback_replay_serialized_migration" \
  "$M3_TEST::test_02_populated_007_upgrade_preservation_and_rollback" -q -x
```

These one-shot gates are safe to start from the observed empty databases, not
arbitrarily repeatable after partial success. If a later gate fails, inspect
state before choosing a targeted retry; never reset an already-committed fresh
or populated-upgrade database. Stop before bindings or subsequent stages for
owner review. M3-C and workers remain excluded.

## Local checks actually executed

- Focused permission/worker/SQLite/capsule regressions: **63 passed**.
- Expanded M1 contracts/embedding/isolation, M2 codecs/models/guards/migrations,
  006 SQLite infrastructure and worker/migration/capsule regressions:
  **343 passed**, 7.90 seconds. Includes the focused tests; do not add counts.
- PostgreSQL gate collection only: **59 tests collected**, no gate executed.
  The difference from the owner's historical 58 includes the already-published
  `lo_creat` negative case, not an additional owner pass.
- `git diff --check` passed. Historical migrations 001–007 unchanged.
- Owner diagnostic SHA256 remains
  `c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`.
- An initial new unit assertion matched SESSION_USER inside a combined helper
  body instead of the GRANT target; corrected to check `TO SESSION_USER`.
  The final focused and expanded runs passed; no existing assertion was removed.

The full Python suite was not rerun for this focused correction. PostgreSQL
migration execution, actual final-ACL assertions, concurrent migration replay,
restricted worker behavior and remaining native gates are **pending**. No push,
main merge, deployment, provider call or M3-C implementation occurred.
