# M3-B native verifier correction — pending owner qualification

Base implementation: `8573076805e271ea190cb8a854a96c77d9d9b2ff`.
The owner accepted the [rollback diagnostic](003-m3b-native-verifier-diagnostic.md)
as sufficient evidence to authorize these verifier corrections. This is **not
M3-B PostgreSQL acceptance**. No native connection, migration, write diagnostic,
permission change or qualification gate was executed for this correction.

## Root causes and exact corrections

1. The original-policy verifier expected guarded USING and WITH CHECK on all
   relations. Historical migration 003 has guarded USING (A), but tenant-equality
   WITH CHECK (B), on knowledge_documents, knowledge_versions,
   knowledge_snapshots and knowledge_contents. The ten 006/007 relations use A/A.
   The new closed manifest explicitly names all 14 relations and their exact
   expression pair; unknown relations fail before catalog access. The diagnostic
   contains the native A/B text and per-table policy names. Existing narrow
   normalization is unchanged. Exact policy inventories, PUBLIC/PERMISSIVE/ALL
   originals, restrictive authenticated binding, roles, commands, ENABLE/FORCE
   RLS and all effective privilege checks are preserved.
2. SQLAlchemy reflection maps native PostgreSQL `name` to generic VARCHAR.
   Registry verification now joins pg_catalog.pg_class/pg_namespace to
   pg_attribute by the exact knowledge_security.worker_bindings relation OID,
   then joins pg_type and its namespace by type OID. It compares physical
   attribute order and contiguous attnum, exact column names, pg_catalog base
   type identity, typmod, not-null and dropped status. Native `name` is required
   for login_name, created_by and revoked_by; varchar/text/domain substitutes
   are rejected. Native oid, int8, text, varchar and timestamptz are checked too.
   varchar(64)/varchar(128) require typmod 68/132; other declared types require -1.
   Missing relations/non-tables, missing/extra/reordered/dropped/re-added columns,
   wrong namespaces/domains and changed types/nullability fail closed.

Remaining registry primary/unique/foreign keys, indexes, CHECK inventory, policies,
ownership, FORCE RLS and validated-constraint checks are unchanged. Their live
success is **not inferred** from correcting the earlier type check. No later
native mismatch is ruled out by offline tests.

## Separate security review follow-up

Open follow-up for the legacy A/B distinction: assess whether future migrations
should independently require non-empty tenant context in legacy WITH CHECK,
including empty-tenant and INSERT/UPDATE behavior under existing constraints and
restrictive worker policies. This is a historical semantic distinction, not a
normalization artifact. No policy strengthening, historical migration edit or
additional accepted expression is included here. Any policy change needs its own
review, migration and qualification.

## Evidence and preservation

The diagnostic report is committed separately. Private raw evidence remains
outside Git; its SHA256 was verified against the recorded digest:
`241d729cb50e3d4f04603a5f85693b549aa8feb61f175cf8c07a32d1869bfe97`.
No private evidence or attestation was staged. The reviewed diagnostic's logical
pre/post snapshot digest remains
`6cebfe0f7eefd45efe9779d3324a7153787c5687954f0ba3c68caa5d2a45c77d`.
That is historical rollback evidence, not a new observation of current databases.

Historical migrations 001–007, db/rls.py, migration 008 and all worker security
SQL/definitions remain byte-for-byte equal to the reviewed base. No database,
credential, grant, operator environment or original diagnostic was modified.

The operator exporter still pins `4b4074af512483c3727328fee96232b6400bcb1d`.
Its sources (db/__init__.py, knowledge_worker_security.py,
knowledge_worker_attestation.py), dependency lock, exporter and collector are
unchanged. knowledge_worker_verification.py is not a capsule source: **no new
capsule version or replacement is required**. Preserve installed capsules and
prior attestation reports; obtain fresh evidence before each future live gate.

## Prepared native coverage and remaining gates

The existing fresh and populated-upgrade migration gates now explicitly run the
native catalog column query and all 14 policy comparisons alongside the final
migration-authority removal assertions. The injected exception regex, rollback,
serialized concurrency/replay and preservation expectations are unchanged.
Eight additional tests in the separately gated tamper stage use real registry
DDL substitutions for varchar/text/domain-for-name, typmod, nullability,
unexpected/missing columns and dropped/re-added columns. They check the native
column verifier before and after tampering and after rollback, with rollback in
a finally block on every success/failure path. These tests are prepared only;
their DDL has not been executed or qualified. They do not run in the migration
stage.

Pending: actual catalog query execution, full registry verification after the
formerly blocking type check, injected-failure rollback, concurrent fresh
migration/replay, populated 007 upgrade/preservation, final privilege removal,
then separately authorized binding, read-only, negative, tamper and lifecycle
stages. No M3-C or later milestone is accepted or started.

## Owner rerun, staged and requiring separate authorization

Do not run these commands as part of this verifier-only correction. After owner
review and explicit native rerun authorization, use the existing owner terminal
with the six credential variables still exported. Never print credentials, put
secrets in command lines/files, use sudo -E or run pytest as postgres.

### 1. Confirm checkout and generate fresh pinned evidence

```bash
cd /home/venkat/projects/D2C-be02-m3b
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
M3_TEST=tests/platform/test_knowledge_worker_security_postgres.py
git status --short
git log -3 --oneline
export M3B_CLUSTER_ID=7725449361572733740
```

Use the already installed, reviewed capsule directory for OP_ROOT. Execute
[operator runbook section 3](003-m3b-attestation-operator-environment.md#3-generate-fresh-read-only-attestation-and-hand-it-to-venkat)
verbatim to generate and validate a **new** report and export
M3B_CLUSTER_ATTESTATION. Preserve all prior reports. Do not reinstall or silently
replace the capsule. Attestation must remain within its 15-minute freshness bound;
the gate revalidates the same cluster pin and session identity.

The last reviewed snapshots show empty pilot databases after rollback and intact
pgvector; no reset is needed on that evidence. If anything has run since that
snapshot, stop for pinned read-only state review before the one-shot gates.
Never rerun a successful one-shot gate merely to obtain another result.

### 2. Fresh database gate only

```bash
BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 M3B_STAGE=migration \
  "$M3_PY" -m pytest \
  "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
  "$M3_TEST::test_01_fresh_rollback_replay_serialized_migration" -q -x
```

Stop and review the result. A passing fresh gate commits its intended migrations;
do not run test_01 again against that database. On failure preserve evidence and
inspect rollback state before choosing any retry; never reset either database.

### 3. Populated-upgrade gate only

After fresh success, owner review and authorization to proceed, regenerate and
validate fresh evidence using section 3 above. Preserve the existing owner
terminal's credentials and M3_PY/M3_TEST/cluster pin, then run only:

```bash
BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 M3B_STAGE=migration \
  "$M3_PY" -m pytest \
  "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
  "$M3_TEST::test_02_populated_007_upgrade_preservation_and_rollback" -q -x
```

Stop for review before bindings or subsequent stages. Do not run the whole native
test module implicitly. Do not push, merge, deploy or enable workers.

## Changed file inventory

- `db/knowledge_worker_verification.py`: closed historical policy manifest and
  exact ordered native registry catalog comparison.
- `tests/platform/test_knowledge_worker_native_policies.py`: captured native
  expression fixtures and policy-family/metadata/security mutation regressions.
- `tests/platform/test_knowledge_worker_native_registry.py`: native attribute
  fixtures and type/domain/typmod/nullability/inventory mutation regressions.
- `tests/platform/test_knowledge_worker_security_postgres.py`: explicit real
  catalog/policy assertions in existing gates, plus prepared tamper cases.
- `tests/knowledge_worker_pg_preflight.py`: classify the new tests in the existing
  separately authorized tamper stage; no attestation or connection changes.
- This correction report and the separately committed diagnostic report.

## Offline validation

- Focused native-verifier and M3-B offline security/preflight/capsule tests:
  **387 passed** after splitting policy and registry tests into their own files.
- Expanded M1 contracts/embedding/isolation, M2 codecs/models/guards/migrations,
  006 SQLite infrastructure and M3-B offline tests: **674 passed**.
- Full final Python regression suite: **1,305 passed, 88 skipped**, 47.72 seconds.
  The eight new skips are the prepared native registry tamper cases.
- Native gate collection: **67 collected**, none executed (59 existing plus
  eight prepared native registry tamper cases).
- `git diff --check` passed; byte-for-byte preservation of migrations 001–007,
  migration 008, RLS/security definitions, capsule sources/exporter and uv.lock
  checked against the reviewed base. Raw evidence SHA256 reverified unchanged.

Counts overlap; do not add them. All PostgreSQL execution flags and operator
acknowledgment were explicitly set to zero in the full/expanded runs. The normal
test fixture uses a new temporary SQLite database and mocked provider calls.
No native PostgreSQL pass or current database state inspection is claimed.


Local evidence commit: `912dab9`. Local historical policy correction: `a118dc7`.
The separate native registry correction commit contains this report and its
native/offline coverage. Accepted history remains ancestral and was not rewritten.
