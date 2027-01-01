# M3-B native retention-FK and downstream diagnostic — rolled back

Reviewed implementation: `cf5858c33cda3ba2f2372400a44b23dfd51d97a3`.
Executed **2027-01-01 09:04:46–09:04:47 UTC**, under the owner's explicit
authorization for one additional rollback-only diagnostic. The directory label
`20270101T0907Z` was chosen before execution; the actual timestamps above come
from the diagnostic record. This is **not migration or M3-B acceptance**.

## Execution boundary and rollback evidence

- Generated and validated fresh administrative evidence with the unchanged,
  installed operator capsule pinned to `4b4074af512483c3727328fee96232b6400bcb1d`.
  Preserved the prior reports. Revalidated freshness immediately before DDL.
- Connected independently as venkat to resolv_be02_m3_fresh on port 55433.
  The existing preflight certified this exact backend PID and fresh nonce on the
  operator's pinned session against system identifier `7725449361572733740`.
- Executed existing 001–008 step functions in one explicit transaction with
  driver autocommit disabled. No apply_migrations(), ledger writes or one-shot
  qualification tests. The engine's commit listener raises on any commit call;
  **zero commit attempts** occurred.
- Each independent assertion/capture used a savepoint and always rolled it back.
  Registry assertions were extracted unchanged from the reviewed function into
  diagnostic-only wrappers. Function definitions, triggers and routine privileges
  were similarly split into independent checks. Actual catalogs and installed
  reflection code were used throughout; no filtered/fake catalog, monkeypatch,
  changed policy or production-verifier bypass was introduced.
- The outer finally block explicitly rolled back. No fatal diagnostic error
  occurred. A subsequent READ ONLY transaction captured the post-state and was
  also explicitly rolled back.
- **Exactly one transaction executed migration DDL. It was not repeated.**

Captured logical pre/post state compared exactly equal, including application
namespace ownership/ACLs, all application relations and attributes, constraints,
indexes, triggers, native types, policies, routine owners/ACLs/bodies/search_path,
default ACLs, extensions, database ownership/ACL, relevant role flags/expiry,
all memberships, role settings and large-object inventory. Before and after:
zero application relations, constraints, indexes, triggers or policies; one
application namespace (public); 118 extension routines; six native extension
type rows; four default ACL entries; two extensions. There was no private schema.
The ledger was absent before, during and after the diagnostic.

Canonical snapshot SHA256, equal before and after:

`4e404ed87368dbb07313534c649962f9d153a531ce13a7a6d43f0fec1f39f5da`

This is equality of the captured logical catalog state. It excludes physical
WAL/statistics/OID allocation counters and is not a claim of a physical cluster
image comparison.

Separate pinned administrative READ ONLY snapshots on **both** databases were
compared with the pre-diagnostic read-only inspection. Each captured snapshot
compared exactly equal. Both databases remain empty, with no migration ledger,
private schema/routines, worker policies or residual temporary object grants.
Public schema ACLs and default ACLs are unchanged; pgvector 0.8.1 remains in public;
zero large objects; reader lo_creat(integer) execution is denied. The upgrade
database received read-only connections only. No reset is needed on this evidence.

## Exact root cause — cross-schema FK reflection

The installed dialect's default schema is **public**. With
`postgresql_ignore_search_path=True`, get_multi_foreign_keys() replaces a target
schema equal to that default with the supplied **source schema**. For reflection
of knowledge_security.worker_bindings, it reports the actual public.tenants FK
as knowledge_security.tenants.

verify_registry() then compares that reflected schema/table/ordered-column set
with the correct expected tuple and raises `008 registry retention FK mismatch`.
Its NO ACTION defaults do not cause this rejection. This is a **reflection-derived
schema identity error**, not changed FK actions, column order or an actual DDL
retention defect in this diagnostic.

| Constraint | Expected native target | Actual native target | SQLAlchemy reflected target |
|---|---|---|---|
| worker_bindings_tenant_id_fkey | public.tenants(id) | public.tenants(id) | knowledge_security.tenants(id) |
| worker_bindings_tenant_id_predecessor_login_oid_fkey | knowledge_security.worker_bindings(tenant_id, login_oid) | knowledge_security.worker_bindings(tenant_id, login_oid) | knowledge_security.worker_bindings(tenant_id, login_oid) |

Both source relations are exactly knowledge_security.worker_bindings, resolved
through pg_constraint relation identities and pg_class/pg_namespace joins. The
native catalog has exactly **two** foreign keys, with these exact names.

Expected and actual native source columns:

- tenant FK: `(tenant_id)`, conkey `[3]`; target `(id)`, confkey `[1]`.
- predecessor FK: `(tenant_id, predecessor_login_oid)`, conkey `[3,5]`;
  target `(tenant_id, login_oid)`, confkey `[3,1]`.

For **both** FKs, expected equals actual for every captured semantic property:

| Property | Expected and actual |
|---|---|
| ON UPDATE | NO ACTION (`a`) |
| ON DELETE | NO ACTION (`a`) |
| MATCH | SIMPLE (`s`) |
| DEFERRABLE | false |
| Initially deferred | false |
| Validated / enforced | true / true |
| Local / inheritance count | true / 0 |
| NO INHERIT catalog flag | true |

Exact native pg_get_constraintdef() output:

```sql
FOREIGN KEY (tenant_id) REFERENCES tenants(id)
FOREIGN KEY (tenant_id, predecessor_login_oid) REFERENCES knowledge_security.worker_bindings(tenant_id, login_oid)
```

The deparser omits public because it is on search_path and omits default action,
MATCH and deferral clauses. Native target identity and action/match/deferral flags
above establish their actual semantics; no equivalence is inferred from omitted
text. SQLAlchemy returns empty options dictionaries for these defaults.

## Complete independent findings

**58 diagnostic operations: 56 completed successfully, 2 failed.** These are
not pytest passes. They comprise 11 native capture operations, 4 reflection
capture calls, and **43 verifier assertion calls (41 pass, 2 fail)**.
Reflection capture success means it returned data, not that its data was correct.

Only one underlying mismatch was observed: the FK reflection error. It fails
both the isolated registry FK assertion and the complete worker verifier, which
stops at the same FK assertion. All other isolated assertions completed; the
previously hidden post-FK registry assertions were actually executed this time.

| Independent invariant | Actual result / comparison |
|---|---|
| Native registry columns | Pass: all 14 ordered names, pg_catalog base types, typmods, nullability and dropped status match; NAME stays NAME |
| Primary key | Pass: worker_bindings_pkey on login_oid |
| Unique constraints | Pass: exactly the three reviewed ordered column keys |
| Foreign keys | Native identities/semantics match DDL; production reflection-based comparison fails as described above |
| Index assertion | Pass: reviewed tenant/state index is present and correct |
| Native index inventory audit | All five exact indexes match; valid, ready, immediate btree; expected keys and uniqueness; no included/expression/partial columns |
| CHECK assertion | Pass: exact ck_kwb_1–ck_kwb_9 names; native expressions captured and reviewed against DDL below |
| Constraint validation | Pass: no unvalidated constraints; all 25 native constraints are enforced and validated |
| Ownership / RLS | Pass: registry owned by resolv_knowledge_security_owner; ENABLE and FORCE true |
| Registry policies | Pass: exact binding_owner and binding_self inventory, roles, commands, modes and native expressions |
| Public policy composition | All 14 pass: closed historical A/B or A/A originals and exact restrictive authenticated worker policies |
| Legacy 006 and 007 structures | Both complete forward verifier entry points pass |
| Function definitions | Pass independently: exact inventory, owners, bodies, signatures, search_path, security mode and other existing function flags |
| Guard triggers | Pass independently: exact enabled user trigger inventory, types and function names |
| Routine permissions | Pass independently: existing effective EXECUTE checks for reader and all nine pilot logins, including blocked catalog routines |
| Private/login roles | Both independent existing assertions pass |
| Effective relation/column privileges | Reader plus all nine fresh-database pilot logins pass independently; full effective matrices captured |
| Schema privileges | Captured matrix matches migration: private owner UC; helper/reader/pilots U without C; venkat/resolv_app no private U/C |
| Default privileges | Existing independent assertion passes |
| Final migration authority | Pass independently: current_user/session_user venkat; private USAGE/CREATE false; helper EXECUTE false; raw registry SELECT false |

### Native registry inventory

Exactly 25 constraints: one primary key, three unique, two foreign keys, nine
CHECK and ten PostgreSQL 18 NOT NULL constraints. Exact PK/unique definitions:

```sql
PRIMARY KEY (login_oid)
UNIQUE (login_name)
UNIQUE (tenant_id, login_oid)
UNIQUE (tenant_id, binding_generation)
```

The NOT NULL constraints correspond exactly to login_oid, login_name, tenant_id,
binding_generation, issue_reason, change_ref, created_at, created_by, valid_until,
and state. Their names are worker_bindings_<column>_not_null. No unexpected
constraint was observed; native metadata and names are preserved in private raw
evidence. The following five index definitions are exact native output:

```sql
CREATE INDEX ix_worker_bindings_tenant_state ON knowledge_security.worker_bindings USING btree (tenant_id, state);
CREATE UNIQUE INDEX worker_bindings_login_name_key ON knowledge_security.worker_bindings USING btree (login_name);
CREATE UNIQUE INDEX worker_bindings_pkey ON knowledge_security.worker_bindings USING btree (login_oid);
CREATE UNIQUE INDEX worker_bindings_tenant_id_binding_generation_key ON knowledge_security.worker_bindings USING btree (tenant_id, binding_generation);
CREATE UNIQUE INDEX worker_bindings_tenant_id_login_oid_key ON knowledge_security.worker_bindings USING btree (tenant_id, login_oid);
```

Native CHECK definitions (all match the reviewed declarations; IN lists deparse
as ANY/ARRAY, implicit text casts appear, and 24 hours deparses as 24:00:00):

**ck_kwb_1**

```sql
CHECK (binding_generation > 0)
```

**ck_kwb_2**

```sql
CHECK (issue_reason = ANY (ARRAY['initial'::text, 'rotation'::text]))
```

**ck_kwb_3**

```sql
CHECK (change_ref::text ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$'::text)
```

**ck_kwb_4**

```sql
CHECK (state = ANY (ARRAY['active'::text, 'revoked'::text]))
```

**ck_kwb_5**

```sql
CHECK (tenant_id::text ~ '^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$'::text)
```

**ck_kwb_6**

```sql
CHECK (login_name::text ~ '^resolv_m3[fu]_([ab][1-9][0-9]{0,2}|unbound)$'::text)
```

**ck_kwb_7**

```sql
CHECK (valid_until > created_at AND valid_until <= (created_at + '24:00:00'::interval))
```

**ck_kwb_8**

```sql
CHECK (issue_reason = 'initial'::text AND predecessor_login_oid IS NULL OR issue_reason = 'rotation'::text AND predecessor_login_oid IS NOT NULL AND predecessor_login_oid <> login_oid)
```

**ck_kwb_9**

```sql
CHECK (state = 'active'::text AND revoked_at IS NULL AND revoked_by IS NULL AND revoke_reason IS NULL OR state = 'revoked'::text AND revoked_at IS NOT NULL AND revoked_by IS NOT NULL AND revoked_at >= created_at AND revoke_reason IS NOT NULL AND (revoke_reason = ANY (ARRAY['rotation_complete'::text, 'owner_revoked'::text, 'credential_expired'::text, 'tenant_paused'::text, 'tenant_purging'::text, 'qualification_cleanup'::text])))
```

The existing CHECK verifier validates names rather than expression semantics;
the existing index assertion checks the required index, not an exhaustive drift
manifest. This diagnostic additionally captured/reviewed their actual clean DDL
and audited exact constraint/index inventory offline. It does **not** establish
those existing assertions reject every possible adversarial definition change.
No further native mismatch requiring a first-error correction was observed.

### Functions, triggers, policies and permissions

- guard_worker_binding_v1: expected/actual owner resolv_knowledge_security_owner,
  SECURITY INVOKER, VOLATILE, no arguments, trigger result; exact reviewed body.
- worker_scope_v1: expected/actual owner resolv_knowledge_binding_reader,
  SECURITY DEFINER, STABLE, no arguments, reviewed TABLE result/signature/body.
- Both retain `search_path=pg_catalog, pg_temp`; all existing leakproof,
  parallelism, overload and signature checks pass.
- binding_row_guard: enabled O, tgtype 31, BEFORE INSERT/UPDATE/DELETE, row trigger.
  binding_truncate_guard: enabled O, tgtype 34, BEFORE TRUNCATE, statement trigger.
  Both resolve to the exact private guard function. Internal RI triggers were
  captured separately and were not confused with the user guard inventory.
- binding_owner: PERMISSIVE ALL to the private registry owner, true/true.
  binding_self: PERMISSIVE SELECT to the helper owner, WITH CHECK NULL; its native
  authenticated login-name/OID/state predicate passes unchanged. All native
  expressions and all 14 public policy pairs remain in private evidence.
- Effective worker table-wide write/maintenance/storage permissions remain denied.
  Column SELECT matches the existing metadata allowlists. No worker role, LOGIN,
  credential, persistent permission or provider setting was changed.

## Recommended consolidated correction — not implemented

1. Replace **only the registry FK reflection dependency** with exact native
   pg_constraint/pg_class/pg_namespace/pg_attribute verification. Resolve source
   and target relation identities through OIDs, preserve ordered columns, compare
   exact two-name/multiplicity inventory, NO ACTION codes, MATCH SIMPLE,
   nondeferrable/initially-immediate, validated/enforced/local properties.
   Do not accept knowledge_security.tenants, RESTRICT/CASCADE, reordered composite
   keys, additional/duplicate constraints or deferred/not-valid substitutes.
2. Add offline fixtures from these native definitions and negative cases for
   wrong names/schemas/relations/columns/actions/MATCH/deferral/validation/inventory.
   Add a source-derived regression showing why the installed reflection option
   must not define the expected native identity. Prepare real-server positive and
   rolled-back negative gates without running them in the correction turn.
3. Preserve all other verifier branches and accepted history. Current evidence
   supports no DDL change, retention-constraint change, worker grant or broader
   deparser normalizer. No additional first-error fix is evidenced downstream.
   Coverage hardening beyond exact FK semantics should be reviewed separately.
4. After owner review, separately authorize the focused implementation and
   offline regression work. A later native one-shot rerun requires its own
   authorization and fresh attestation; never reset either database or rerun a
   successful one-shot gate implicitly.

Verifier-only FK work does not require a new operator capsule if its three pinned
source modules, exporter/dependency lock and attestation contract remain unchanged.
No capsule source or installed capsule was replaced during this investigation.

## Evidence locations and qualification limits

Raw native evidence and the executed diagnostic runner are mode 0600 inside a
mode-0700 directory outside Git:

`~/.local/state/resolv-m3b-diagnostics/cf5858c-fk-downstream-20270101T0907Z/`

Raw downstream-diagnostic.json SHA256:

`998a49374bfb1fb176de159d2aacf549838b01b6807c1587ca0e0b0a914cdfcd`

The private offline-catalog-audit.json records exact FK/constraint/index inventory
comparisons and equality of both read-only administrative snapshots. Its SHA256:

`7831080996d436dc256c377cff1e25e2eae9aae90c4acce52dcc07b384e366c5`

Prior evidence/report artifacts are preserved. No raw evidence, attestation or
credential is added to Git. Only investigation documentation is uncommitted;
implementation/historical migrations/security definitions/tests remain identical
to the reviewed implementation. No commit, push, merge or deployment occurred.

Remaining qualification is substantial: the full worker verifier still fails;
no committed fresh migration, injected-exception rollback qualification, serialized
concurrent migration/replay, populated 007 upgrade/preservation, authenticated
worker behavior, controlled bindings, denial/tamper tests or lifecycle/concurrency/
revocation/prepared-statement/snapshot scenarios were qualified. Diagnostic
catalog observations are not runtime acceptance. No M3-C/M4–M9 work was started.

Stop for owner review. No correction or additional migration execution is authorized
by this report.
