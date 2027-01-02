# M3-B independent native-stage canonical model initialization

Baseline: `2f7327ebbd5b1fbe443f0493cd03b22afadbc975`.
Recorded 2027-01-01. This is a test-initialization correction. No PostgreSQL
connection or native gate ran during implementation; M3-B remains pending.

## Owner evidence preserved

The owner reports complete read-only qualification at **2f7327e: 8 passed in
3.43 seconds**. Preserve that evidence; this task does not invalidate or rerun it.

The subsequent negative stage stopped at its first failure:
**1 passed, 1 failed, 10 stage-filtered skips**. The failure was
`test_20_independent_authenticated_forged_context_denial[a1-m3-tenant-a]`,
`KeyError: 'knowledge_documents'`, at `Base.metadata.tables[table].columns.keys()`.
Partial successful queries inside that failed test are not promoted to passes.

Earlier owner-reported results remain recorded separately:

| Stage | Implementation | Owner result |
|---|---|---|
| Fresh migration | 127df48 | Passed rollback, serialization, replay and verification |
| Rollback-only fixture regressions | f0ddb32 | 7 passed |
| Guarded populated upgrade | f0ddb32 | 2 passed |
| Worker bindings | f0ddb32 | 2 passed |
| Standalone verifier initialization | 463b6e6 | Independently passed against PostgreSQL |
| Complete read-only | 2f7327e | 8 passed, 3.43 seconds |
| Negative | 2f7327e | Failure described above; remaining cases pending |

Both databases remain owner-reported at committed migration 008. Existing
bindings, credentials and synthetic fixtures are not changed or inspected by
this implementation. Do not use old empty-database/resumption instructions.

## Exact import-order root cause

A fresh `python -I` subprocess imported only the native test module, with
`Engine.connect` forbidden. It reported `db.models` absent from `sys.modules`
and **10 registered tables**, then reproduced exactly:

```text
KeyError: 'knowledge_documents'
```

The module imports `db.migrate` and the worker verifier. Their imports register
006/007 derived models, but not the four legacy knowledge declarations from
`db.models`. Importing `Base` alone creates no missing table declarations.
The fixture controlling stage admission also did not register canonical models.

The prior runtime fix imports `db.models` inside `verify_worker_security()`.
The negative stage does not call that entry point before test 20's direct
metadata access: the read-only verifier test is stage-filtered, the binding
test's local canonical import is skipped, and prior CLI processes do not share
Python module state. Test 20's permitted-column SQL loop does not register ORM
models. The forbidden-column enumeration consequently fails before its native
permission-denial assertions can execute.

This is a confirmed qualification setup defect, not a demonstrated schema,
permission, RLS or authenticated tenant-binding defect.

## Minimal correction

Add `import db.models` inside `explicit_qualification_stage()`, **after** stage
classification, explicit operator acknowledgment, stage filtering and successful
administrative attestation validation. Eligible tests receive the canonical
metadata before their bodies; disallowed stages and invalid evidence still fail
or skip at their original boundaries.

The import populates the existing `db.session.Base`; no new registry, metadata,
model/table copies, fixture rows or DDL are introduced. Normal Python import
caching makes repeated setup idempotent, including candidate index registration.
The test 20 column loop and every permission-denial assertion remain unchanged.
The runtime standalone verifier correction is preserved unchanged.

## Focused audit of all remaining stages

| Stage/functions | Metadata or verification dependency | Finding |
|---|---|---|
| Negative: 20 | Direct `Base.metadata.tables` and canonical column inventory | Confirmed missing-registration path; fixed at shared native setup boundary. |
| Negative: 22, 25, 30 | Raw SQL, driver COPY, permission/error assertions, registry/purge-FK denials | No additional direct ORM initialization dependency found. |
| Tamper: 60 | Calls `verify_worker_security`, whose legacy verifiers resolve FK columns and candidate indexes | Existing standalone canonical registration is correct; shared setup also initializes it. No verifier change needed. |
| Tamper: 61, 62 | Native catalog column/FK verification entry points | Exact catalog manifests; no additional canonical metadata dependency found. |
| Lifecycle: 40, 41, 42, 50, 51 | SQL registry operations, helper calls, prepared statements, concurrency and revocation | No direct Base/FK/model relationship dependency found. Metadata now initialized consistently before their bodies. |

There is no other direct `ForeignKey.column`, candidate-index declaration or
canonical relationship traversal in these native test bodies. The indirect
legacy verifier paths already import canonical models through the corrected
standalone entry point. The upgrade admission helper independently imports
canonical models before metadata use; it is unchanged and outside this rerun.
No extra runtime, verifier or framework changes are justified by this audit.

Stage-specific collection inventory (not native execution):

| Stage | Test function cases | Attestation | Complete stage selection |
|---|---|---:|---:|
| Negative | 20: 2; 22: 14; 25: 4; 30: 1 | 1 | **22** |
| Tamper | 60: 22; 61: 8; 62: 9 | 1 | **40** |
| Lifecycle | 40/41/42/50/51: one each | 1 | **6** |

The entire native module still collects **83 cases**. Attestation is shared;
these stage totals must not be summed as a unique overall test count.

## Regression coverage and actual results

`tests/platform/test_knowledge_worker_stage_initialization.py` adds 16 cases:

- Twelve isolated subprocesses cover every function in negative, tamper and
  lifecycle independently. They invoke only stage setup, not any native test
  body, after substituting a pure attestation boundary probe. No catalog rows
  or PostgreSQL results are invented.
- Each starts with the same ten derived tables and no canonical models. It then
  verifies the shared Base identity, all **14 protected relations**, **23 FKs / 79
  column targets**, five unique candidate indexes, and canonical Session/Case
  relationship resolution. Repeated setup leaves counts and identity unchanged.
- Engine connections, psycopg2 connections, sockets, operator subprocesses,
  create_all, migration application and schema verification are forbidden in
  these probes. No earlier test or migration runs to prime metadata.
- Three admission cases preserve evidence failure, wrong-stage filtering and
  missing operator acknowledgment before model registration.
- One inventory test requires the probe list to cover every remaining stage
  function; future additions cannot silently escape the coverage inventory.

An initial new probe incorrectly reused the older 20-FK/76-target count for the
10 derived tables. It failed 12 cases (23 others passed). The corrected assertion
counts all 14 protected tables, including the three legacy FK relationships:
23 FKs and 79 targets. No existing assertion or production constraint changed.

All live PostgreSQL flags and operator acknowledgment were explicitly zero.

| Run | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Focused new + existing initialization regressions | 35 | 0 | 0 |
| Expanded knowledge/M1/M2/M3-B and migration regressions | 975 | 0 | 104 |
| Full offline Python suite | 1556 | 0 | 104 |

Focused, expanded and full runs took 11.43s, 19.93s and 57.71s. The 104 skips
are existing gated native cases, not evidence of a PostgreSQL pass. Entire
native collection found **83 cases**, and the exact negative command below
collected **22 cases**, without execution. Existing deprecation warnings remain.
Python and Bash syntax checks, AST preservation and `git diff --check` passed.


The focused command includes the 16 new cases and the existing 19 standalone
initialization/FK regression cases. Counts overlap across runs; do not add them.
Collection and setup probes are not native permission evidence.

## Changed files and preservation

- `tests/platform/test_knowledge_worker_security_postgres.py`: one local import
  and its comment in the stage setup fixture. Existing native test bodies remain
  structurally identical to 2f7327e.
- `tests/platform/test_knowledge_worker_stage_initialization.py`: offline probes.
- This root-cause/audit/qualification report and owner rerun instructions.

All migrations 001–008, runtime/ORM/security implementations, policy predicates,
SQL privilege definitions, attestation/preflight contracts, HBA matcher, capsule
sources, dependencies and existing stage classifications remain unchanged.
The original untracked diagnostic retains SHA256
`c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`.
No database contents, fixtures, credentials, grants, role flags or policies were
changed. No native stage, operator command, attestation generation, push, merge,
deployment or later milestone was executed.

## Exact complete negative rerun — after separate owner authorization

Review this correction and the clean checkout. Use the owner's existing Bash
terminal and credential environment; no password reset or secret export file is
needed. The unchanged capsule creates fresh evidence in a new directory. The
selection contains exactly the common attestation case plus all **21 negative
cases**, with migration, fixture and upgrade-resume controls disabled. It does
not select read-only, bindings, migration, tamper or lifecycle stages.

Run only after owner authorization. This block was syntax-checked, not executed:

```bash
(
  set -euo pipefail
  umask 077
  cd /home/venkat/projects/D2C-be02-m3b
  git status --short
  git log -1 --oneline
  M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
  M3_TEST=tests/platform/test_knowledge_worker_security_postgres.py
  OP_ROOT=/opt/resolv-m3b-attestor-4b4074af512483c3727328fee96232b6400bcb1d
  export M3B_CLUSTER_ID=7725449361572733740
  sudo -v
  OP_UID=$(id -u)
  OP_GID=$(id -g)
  OP_EVIDENCE=$(sudo mktemp -d /var/tmp/resolv-m3b-evidence.XXXXXXXX)
  sudo chmod 0711 "$OP_EVIDENCE"
  sudo install -d -o postgres -g postgres -m 0700 "$OP_EVIDENCE/operator"
  sudo -u postgres /bin/sh -c 'cd /; umask 077; root=$1; pin=$2; output=$3; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$root/venv/bin/python" -I "$root/run_attestation.py" --expected-system-identifier "$pin" --output "$output"' \
    _ "$OP_ROOT" "$M3B_CLUSTER_ID" "$OP_EVIDENCE/operator/report.json"
  sudo install -o "$OP_UID" -g "$OP_GID" -m 0600 \
    "$OP_EVIDENCE/operator/report.json" "$OP_EVIDENCE/report.json"
  export M3B_CLUSTER_ATTESTATION="$OP_EVIDENCE/report.json"
  "$M3_PY" - <<'PY'
from tests.knowledge_worker_pg_preflight import load_attestation
load_attestation()
print('Fresh pinned administrative attestation validated; no migration executed')
PY
  M3_NEG_EVIDENCE=$(mktemp -d /home/venkat/.local/state/resolv-m3b-diagnostics/negative-stage-init.XXXXXXXX)
  git rev-parse HEAD | tee "$M3_NEG_EVIDENCE/implementation.txt"
  BE02_M3B_PG=1 BE02_M3B_APPLY=0 M3B_OPERATOR_ACK=1 M3B_STAGE=negative \
    M3B_UPGRADE_RESUME=0 M3B_UPGRADE_FIXTURE_REGRESSIONS=0 \
    "$M3_PY" -m pytest \
    "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
    "$M3_TEST::test_20_independent_authenticated_forged_context_denial" \
    "$M3_TEST::test_22_worker_dml_and_maintenance_denied" \
    "$M3_TEST::test_25_large_object_catalog_calls_denied" \
    "$M3_TEST::test_30_registry_tombstones_immutability_and_purge_fk" -q -x \
    | tee "$M3_NEG_EVIDENCE/pytest.txt"
)
```

Keep the administrative report younger than 15 minutes. Preserve the new
implementation/result evidence directory. The negative tests intentionally
attempt operations expected to be denied inside the existing rollback/savepoint
boundaries; offline probes do not prove those denials. If any unexpected native
result occurs, preserve it and stop. Do not reset databases, rerun bindings or
migrations, change credentials, or run lifecycle operations to repair a failure.
A complete negative pass and the remaining tamper/lifecycle qualification cannot
be claimed until separately authorized native execution succeeds.
