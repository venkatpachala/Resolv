> Pre-authorization investigation record. See the [completed authorized diagnostic](003-m3b-retention-fk-native-diagnostic.md) for final native findings and rollback evidence.

# M3-B retention FK investigation — awaiting diagnostic authorization

Implementation remains `cf5858c33cda3ba2f2372400a44b23dfd51d97a3`.
The owner reports test_00 passed and test_01 failed before its injected exception
with `008 registry retention FK mismatch`. Test_02 was not reported executed.
This is not full migration or M3-B PostgreSQL qualification.

No verifier/security correction, qualification gate, migration, additional write
diagnostic, push, merge or deployment has been performed in this investigation.

## Current pinned read-only evidence

At 2027-01-01 08:46:27 UTC, each database was independently inspected in an
explicit repeatable-read READ ONLY transaction as postgres. Each connection
checked current/session identity, exact database name, port 55433 and system
identifier `7725449361572733740` before collecting catalog evidence, then rolled
back. Both resolv_be02_m3_fresh and resolv_be02_m3_upgrade have:

- No public/private relations and no migration ledger.
- No knowledge_security schema, private routines or worker policies.
- No residual private-schema grants or temporary registry/helper privileges:
  those objects do not exist. Public schema ownership remains pg_database_owner,
  with its original owner UC and PUBLIC U ACL entries; venkat has public USAGE
  and CREATE. Four default ACL entries are present in each database;
  their presence alone is not evidence of failed-migration residue.
- Pgvector 0.8.1 in public; zero large objects.
- Reader effective execution of lo_creat(integer) is false.

This is consistent with complete rollback of the failed migration and leaves
both databases suitable for the intended empty-start migration paths on this
observation. Do not reset them. Recheck state if anything executes before a retry.

Private evidence is preserved outside Git in
`~/.local/state/resolv-m3b-diagnostics/cf5858c-fk-20270101T084627Z/`.
No raw metadata, credentials or attestation is included in this report.

## Exact failing comparison and source-derived cause

`verify_registry()` builds a set of reflected FK targets and compares it with:

1. public.tenants: source (tenant_id), target (id).
2. knowledge_security.worker_bindings: source (tenant_id,
   predecessor_login_oid), target (tenant_id, login_oid).

Both have ON DELETE/UPDATE NO ACTION. The source uses
`get_foreign_keys(..., schema='knowledge_security',
postgresql_ignore_search_path=True)`. In the installed dialect's
`get_multi_foreign_keys()`, that option uses the source schema when a target's
actual schema equals `default_schema_name`. Thus, with default schema public,
the real public.tenants target is represented as knowledge_security.tenants.
The verifier then rejects the schema tuple. Default NO ACTION clauses are
omitted from reflected options and restored by the verifier's default; that
omission alone does not cause this failure.

An offline, source-derived two-row fixture executed the installed dialect method
and reproduced these outputs:

| FK | Expected target schema/table | Reflected fixture target |
|---|---|---|
| worker_bindings_tenant_id_fkey | public.tenants | knowledge_security.tenants |
| worker_bindings_tenant_id_predecessor_login_oid_fkey | knowledge_security.worker_bindings | knowledge_security.worker_bindings |

This fixture proves the reflection branch, **not the failed transaction's actual
native FK definition**. Both live databases are now empty, so native FK rows no
longer exist. No actual DDL defect has been excluded without a new authorized
rollback-only recreation. Do not treat the fixture as a native pass.

## Required native expected-versus-actual inventory

Reviewed REGISTRY_SQL declares the following two foreign keys:

- Source knowledge_security.worker_bindings(tenant_id) references
  public.tenants(id).
- Source knowledge_security.worker_bindings(tenant_id,predecessor_login_oid)
  references knowledge_security.worker_bindings(tenant_id,login_oid).

Expected actions: confupdtype/confdeltype `a`/`a` (NO ACTION); MATCH SIMPLE (`s`),
not DEFERRABLE, not initially deferred, validated. The DDL does not explicitly
name the constraints; the native default names must be captured and checked
against the reviewed definition, not inferred from reflection alone. Capture
source/referenced relation OIDs and namespaces, ordered conkey/confkey columns,
all FK names and exact multiplicity, native definition text, validation and
inheritance/locality metadata. No additional or substituted FK is acceptable.

Current FK verification does not compare names, MATCH, deferrability, initial
state or exact multiplicity. These are verification coverage gaps, not evidence
that the live DDL actually differs. Native catalog verification should preserve
all required semantics without accepting the mislabelled reflection tuple.

## Comprehensive diagnostic prepared, not executed

A separate explicit authorization request is pending for one transaction on the
fresh database only. The upgrade database will receive read-only inspection only.
The diagnostic script is prepared outside Git. Its required procedure is:

1. Validate fresh administrative attestation against the literal pin; independently
   certify the authenticated venkat backend on the same pinned cluster.
2. Capture logical pre-state and assert the fresh database is empty.
3. Disable autocommit, prohibit COMMIT with an engine listener, and execute existing
   001–008 step functions inside one explicit transaction. Never invoke
   apply_migrations(), create a migration ledger or run one-shot pytest gates.
4. Capture native catalogs and run each existing registry assertion independently
   inside its own always-rolled-back savepoint. This extracts the unchanged
   assertions for diagnosis; it does not patch production verification or permit
   any commit past a failure.
5. Always explicitly roll back the outer transaction on success/error/exception.
   Compare canonical logical pre/post snapshots, including namespace/object ACLs,
   owners, relations, routines, policies, default ACLs, roles/memberships,
   extensions, database ACL and large-object inventory. WAL/statistics/OID
   allocation counters are excluded from logical equality.

The independent inventory is:

- Native ordered columns and exact types/typmods/nullability/dropped status.
- Primary key; all unique constraints; each FK property above and exact inventory.
- All indexes: names, key order, uniqueness, primary/exclusion flags, access
  methods/definitions, predicate/expression, readiness/validity, opclasses,
  collation, sort options and included attributes.
- Nine named CHECK constraints, native expressions and all constraint validation.
  Capture PostgreSQL 18 native NOT NULL constraints too; do not mistake them for
  unexplained additional FK/CHECK constraints.
- Registry ownership, ENABLE/FORCE RLS and exact policy definitions/roles/modes.
- Guard trigger definitions/status and independently checked function definitions,
  ownership, signatures, SECURITY DEFINER/INVOKER, search_path and effective EXECUTE.
- Original/restrictive policy composition on all 14 public relations; historical
  006/007 structural invariants; private roles; login roles; default privileges.
- Effective schema privileges, per-relation/per-column permissions for the reader
  and each fresh-database pilot login, and final migration-authority removal.

No downstream checks in this list are yet claimed passed in the new diagnostic.
A later report must enumerate every independently observed mismatch, not only
the result of full verify_registry()/verify_worker_security(), which short-circuit.

## Proposed correction and regression scope, pending evidence and review

If native catalogs confirm the expected DDL, replace only the FK reflection-based
comparison with exact pg_constraint/pg_class/pg_namespace/pg_attribute identity
checks. Compare ordered columns, action codes, MATCH, deferrability, initial state,
validation, relation identity and exact constraint names/inventory/multiplicity.
Never accept knowledge_security.tenants as equivalent to public.tenants; never
edit a retention FK to accommodate reflection. Preserve original migrations and
all security/permission boundaries. Any other correction needs its own evidenced
native mismatch in the comprehensive report.

Prepared regression specification:

- Accept both correct native FKs, including composite column order and default
  NO ACTION/SIMPLE/nondeferred/validated metadata.
- Reject same-named target relations in another schema, changed relation identity,
  missing/extra/duplicate FKs and incorrect constraint names.
- Reject reordered, omitted or substituted source/referenced columns.
- Reject CASCADE, RESTRICT, SET NULL/DEFAULT, MATCH FULL, DEFERRABLE, INITIALLY
  DEFERRED and NOT VALID substitutions, including semantically plausible ones.
- Capture native PostgreSQL default-action representation without using lossy
  SQLAlchemy output as the expected native identity.
- Preserve registry PK/unique/index/CHECK/policy/owner/trigger/function/privilege
  tests, and add regression cases for every separately evidenced downstream error.
- Prepare actual-server comparisons in existing separately authorized gates;
  preserve injected-failure, rollback, replay/concurrency and upgrade expectations.

No production correction or executable regression change has been made before
owner review. The new write diagnostic remains gated on explicit authorization.


Read-only evidence file SHA256 values:

- Fresh: `e896457a2985f40a16387624e7c9eb717aff017dad3aec21a5838568974eb400`.
- Upgrade: `0cf9eca1ed202f980f7adf1f1f985d72e7ba1a7cb62e96aaae2a313bde159563`.
