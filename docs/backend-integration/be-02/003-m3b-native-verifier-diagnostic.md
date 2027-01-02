# M3-B native verifier diagnostic — rollback only

Implementation: `8573076805e271ea190cb8a854a96c77d9d9b2ff`.
Executed 2026-12-31, 19:53:22–19:53:23 UTC, under the owner's authorization for
**one controlled rollback-only diagnostic**, not a qualification rerun.
No implementation correction is made by this report. Stop for owner review.

## Authority, execution and rollback

- Used the actual frozen application interpreter and independently authenticated
  `venkat` connection to **resolv_be02_m3_fresh**, port **55433**.
- Validated the existing operator report using the unchanged attestation
  validator. It was 750.47 seconds old at diagnostic start, within 15 minutes;
  freshness was rechecked before entering the write transaction.
- Used the existing qualification connection certification: owner identity,
  database/port, backend PID and fresh application-name nonce were matched on
  the operator's same session to system identifier **7725449361572733740**.
- Executed the existing 001–008 migration functions directly in one explicit
  SQLAlchemy/PostgreSQL transaction with driver autocommit disabled. No
  `apply_migrations()` call, ledger creation/insertion or one-shot pytest gate.
- A diagnostic-only SQLAlchemy commit listener rejected any attempted commit.
  No commit was attempted. A `finally` block performed explicit ROLLBACK.
- Queried actual PostgreSQL catalogs. Each independent verifier check ran in a
  rolled-back savepoint so one failure did not hide the other entry points.
  No fake/filtered catalog adapter, policy edit or verifier bypass was used.
- No connection was made to the upgrade database, ports 5432/55432, providers or
  hosted databases. No credential, role membership or LOGIN state was changed.

Before execution the fresh database had no application relations, policies,
private security schema or ledger. Pgvector 0.8.1 was installed. After rollback
that state was restored. The complete captured logical catalog snapshot compared
**equal** before and after, including public/private namespace ACLs, relation
inventories/owners/ACLs, public/private routine inventories/owners/ACLs, policies,
database ACL, extension version/namespace, restricted role flags and memberships.

Both canonical snapshot SHA256 values:

`6cebfe0f7eefd45efe9779d3324a7153787c5687954f0ba3c68caa5d2a45c77d`

This is logical catalog equality, not a claim that PostgreSQL WAL/statistics/OID
allocation counters are physically unchanged. No ledger existed at any point.
The 008 temporary schema USAGE correction completed without the prior error.

Private raw evidence is preserved outside Git at
`~/.local/state/resolv-m3b-diagnostics/8573076-20261231T195322Z/native-policy-diagnostic.json`
(mode 0600 in a private directory). It is not an attestation replacement or
published artifact. Its SHA256 is:

`241d729cb50e3d4f04603a5f85693b549aa8feb61f175cf8c07a32d1869bfe97`

A preliminary read-only snapshot attempt hit a psycopg2 percent-formatting error
before any migration step. The wrapper was corrected to use SQLAlchemy `text()`;
that aborted artifact is retained separately. Exactly **one** transaction executed
migration DDL; it is the completed transaction described above.

## First root cause: wrong historical policy family

The failure is the `original['with_check']` comparison in `verify_policies()`.
It compares **every** original policy to migration 006's `PREDICATE` in both USING
and WITH CHECK. This is incorrect for the four legacy relations.

Historical migration 003 invokes `db.rls.apply_tenant_rls()`. For these four
relations, its USING contains the non-empty-tenant guard, while WITH CHECK is
only tenant equality. Migrations 006 and 007 create ten new policies with the
non-empty guard in both fields. Revisions 001/002 and 004/005 do not replace this
legacy distinction. Migration 008 adds a restrictive policy and does not alter
any original policy: **all 14 captured original catalog rows were exactly equal
before and after 008**.

This is a substantive difference between the historical definitions, not a
parenthesis/cast/alias issue. Missing tenant context still fails the original
USING predicate, while the older WITH CHECK lacks an independent non-empty
check. Do not silently strengthen or replace it in a verifier correction.

### Exact native expression A — guarded tenant predicate

```sql
((current_setting('app.tenant_id'::text, true) <> ''::text) AND ((tenant_id)::text = current_setting('app.tenant_id'::text, true)))
```

### Exact native expression B — legacy WITH CHECK

```sql
((tenant_id)::text = current_setting('app.tenant_id'::text, true))
```

The current verifier incorrectly expects A/A for all tables. The authoritative
native representations are A/B for four legacy relations and A/A for ten newer
relations. Every original policy has mode **PERMISSIVE**, roles **[public]**,
command **ALL**; both ENABLE and FORCE RLS are true.

| Relation | Exact original policy name | Native WITH CHECK (USING is A) | Current combined verifier |
|---|---|---|---|
| knowledge_chunks | d2c_tenant_knowledge_chunks | A | Passed |
| knowledge_contents | d2c_tenant_knowledge_contents | B | Rejected: wrong expected WITH CHECK |
| knowledge_documents | d2c_tenant_knowledge_documents | B | Rejected: wrong expected WITH CHECK |
| knowledge_embedding_artifacts | d2c_tenant_knowledge_embedding_artifacts | A | Passed |
| knowledge_embeddings | d2c_tenant_knowledge_embeddings | A | Passed |
| knowledge_index_run_builds | d2c_tenant_knowledge_index_run_builds | A | Passed |
| knowledge_index_runs | d2c_tenant_knowledge_index_runs | A | Passed |
| knowledge_processing_attempts | d2c_tenant_knowledge_processing_attempts | A | Passed |
| knowledge_processing_budget_reservations | d2c_tenant_knowledge_processing_budget_reservations | A | Passed |
| knowledge_processing_job_state | d2c_tenant_knowledge_processing_job_state | A | Passed |
| knowledge_processing_jobs | d2c_tenant_knowledge_processing_jobs | A | Passed |
| knowledge_processing_requests | d2c_tenant_knowledge_processing_requests | A | Passed |
| knowledge_snapshots | d2c_tenant_knowledge_snapshots | B | Rejected: wrong expected WITH CHECK |
| knowledge_versions | d2c_tenant_knowledge_versions | B | Rejected: wrong expected WITH CHECK |

The existing 006 normalizer already removes the observed parentheses, whitespace
and `::text` casts. Normalization cannot manufacture the missing guarded clause;
broadening normalization would not repair the wrong per-table expectation.

## Restrictive policies: native output accepted

Each of the 14 relations also has exactly one `knowledge_worker_bound_v1` policy:
mode **RESTRICTIVE**, roles **[resolv_knowledge_reader]**, command **ALL**.
All 14 share exactly the following native USING and WITH CHECK:

```sql
(((tenant_id)::text = (( SELECT s.tenant_id
   FROM knowledge_security.worker_scope_v1() s(tenant_id, login_oid, binding_generation)))::text) AND ((tenant_id)::text = NULLIF(current_setting('app.tenant_id'::text, true), ''::text)))
```

The current binding-policy alias/cast normalizer accepts the ten complete policy
checks that reach it. Captured binding expressions and metadata are identical on
the other four relations, whose combined checks fail earlier on the original
WITH CHECK. No restrictive policy change is indicated by this evidence.

## Second root cause: lossy NAME reflection in registry type checks

Independent `verify_registry()` failed with:

`008 registry columns/types/nullability mismatch`

The registry DDL declares `login_name`, `created_by` and `revoked_by` as native
PostgreSQL **name**. The verifier expects their SQLAlchemy-compiled reflected
representation to be `NAME`. The installed SQLAlchemy PostgreSQL `ischema_names`
maps `name` to `sqlalchemy.sql.sqltypes.String`, which compiles as **VARCHAR**.
The driver mapping was reproduced offline after rollback:

| Native type in authoritative DDL | Verifier expects | Installed reflection mapping compiles as |
|---|---|---|
| `name` | `NAME` | `VARCHAR` |
| `oid` | `OID` | `OID` |
| `text` | `TEXT` | `TEXT` |

Changing the expected type to VARCHAR would weaken the native schema check:
it would fail to distinguish an actual varchar replacement from the required
native name type. Recommended correction: inspect `pg_attribute`/`pg_type` by
relation OID, compare exact native type identity, typmod and nullability, and
continue rejecting domains/substituted types and length changes.

The complete reflected registry-column dictionary was not captured before
rollback. The observed native verifier failure and installed NAME mapping prove
this incompatibility, but other column differences have not been independently
excluded. The remaining registry checks after this first failure did not execute;
do not count them as passing or claim every possible downstream mismatch is known.

The two native registry policies were captured. Their independent pure policy
comparison passed after rollback:

- `binding_owner`: PERMISSIVE, ALL, role
  `resolv_knowledge_security_owner`, USING `true`, WITH CHECK `true`.
- `binding_self`: PERMISSIVE, SELECT, role
  `resolv_knowledge_binding_reader`, WITH CHECK NULL, exact native USING:

```sql
((state = 'active'::text) AND (login_name = SESSION_USER) AND (login_oid = ( SELECT r.oid
   FROM pg_roles r
  WHERE (r.rolname = SESSION_USER))))
```

## Independent verifier results

**22 checks: 17 passed and 5 failed.** These are diagnostic check calls, not
pytest passes or full M3-B qualification.

- Four original-policy family failures, listed above.
- `verify_registry`: failed at columns/types/nullability.
- Passed: ten derived-table policy checks, `verify_legacy_006`,
  `verify_legacy_007`, `verify_private_roles`, `verify_functions`,
  `verify_worker_columns`, `verify_default_privileges`, `verify_login_roles`.
- Guard/helper ownership, bodies, signatures/configuration and callable routine
  ACL checks passed at this point. No further deparser mismatch was observed in
  those completed entry points.
- Registry constraints/indexes and remaining registry checks after its type
  failure remain unqualified, except the separately evaluated captured policy
  comparison. Guard trigger checks within `verify_functions` did pass.
- Full `verify_worker_security()` and the one-shot qualification tests were not
  run; no worker binding fixture, worker authentication, concurrency/revocation
  scenario or injected-failure qualification was executed.

## Recommended next controlled correction

After owner review, authorize a narrowly scoped forward-verifier correction:

1. Use an exact, closed per-table original-policy expectation: A/B for the four
   legacy relations, A/A for the ten 006/007 relations. Unknown relations fail
   closed. Preserve exact policy inventory, roles, commands, modes and FORCE RLS.
2. Validate the registry's native type identities through PostgreSQL catalogs,
   preserving all existing column/nullability/constraint/ownership requirements.
3. Add tests using these actual native expressions for all 14 relations, plus
   changed predicates, missing/additional policies, roles/commands/modes and
   substituted registry types. Do not weaken injected-exception expectations.
4. Preserve historical migrations 001–007, 008 security definitions and existing
   grants. Verifier-only changes do not require a new immutable operator capsule
   unless its pinned source modules or dependencies are also changed.
5. Obtain fresh administrative evidence before any later authorized native gate.
   This report does not authorize another write diagnostic, one-shot migration,
   database reset, push, merge, deployment or M3-C/M4–M9 work.

No runtime/source correction or commit was created during this diagnostic.
Stop for owner review.
