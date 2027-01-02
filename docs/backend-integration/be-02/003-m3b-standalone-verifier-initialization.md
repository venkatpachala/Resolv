# M3-B standalone verifier: canonical SQLAlchemy registration

Reviewed baseline: `f0ddb32bc5b0236377c6af0c86bab4dd220ccdad`.
Scope: one canonical model import at the standalone verifier boundary, offline
regressions, preservation of reported native evidence and a read-only rerun plan.
No native execution is authorized by this implementation approval.

## Root cause and clean-process evidence

The owner independently ran the read-only stage at the baseline. The result was
2 passed, 1 failed, 26 stage-filtered skips; execution stopped at the first
failure. Attestation and unbound-login scope passed. The standalone verifier test
failed in `verify_worker_security -> verify_legacy_006` while resolving
`elements[0].column.table.name`:

```text
sqlalchemy.exc.NoReferencedTableError:
Foreign key associated with column 'knowledge_processing_jobs.tenant_id'
could not find table 'knowledge_versions' with which to generate a foreign key
to target column 'tenant_id'.
```

This is an in-process expected-model registration failure, not evidence that a
database FK or parent table is absent. SQLAlchemy could not resolve the string
FK target in its own `Base.metadata` before comparing it to the reflected FK.

Source comparison:

- `db/session.py` defines the shared declarative Base and engine factory. Import
  creates an engine object but does not register canonical models or connect.
- `db/knowledge_models.py` registers the four 006 derived tables on that Base.
  Their source FKs name `knowledge_versions` by string.
- `db/knowledge_processing_models.py` registers six 007 sidecars with string FKs
  to source/derived tables. `register_candidate_indexes()` is defined there.
- `db/models.py` defines the source snapshot/document/version models, imports
  both derived modules, and invokes `register_candidate_indexes()` at its end.
- `db/knowledge_worker_verification.py` imports the derived modules for manifests
  at module load, but previously never imported `db.models` at its public entry
  point. That leaves ten tables registered, without the canonical FK parents or
  canonical candidate-index registration.
- `db/migrate.py::_bootstrap()` and `verify_schema()` explicitly import
  `db.models`. Historical 006/007 migration implementations likewise import it
  before building schema. Their verification helpers use the shared metadata
  without independently bootstrapping it. The copied legacy checks in 008
  inherited that assumption, while the standalone 008 entry point omitted the
  registration performed by the published migration verification path.

Before changing code, a fresh Python subprocess with
`DATABASE_URL=sqlite:///:memory:` imported only the verifier, inspected the 006
source FK and reproduced the exact exception. No database connection or
migration was needed. Observed output:

```text
canonical_imported: False
metadata_tables: 10
NoReferencedTableError: Foreign key associated with column
'knowledge_processing_jobs.tenant_id' could not find table 'knowledge_versions'
with which to generate a foreign key to target column 'tenant_id'
```

Migration qualification implicitly primed the metadata through the bootstrap or
schema-verification paths. Populated fixture/binding helpers also import the
canonical models. The independent read-only stage need not do any of those
things: its earlier scope check uses SQL directly. Full pytest collection can
also mask the issue by importing models in unrelated test modules.

## Minimal correction

Inside `verify_worker_security()`, after the unchanged PostgreSQL adapter guard
and before `verify_legacy_006()`, add:

```python
# Standalone callers must register canonical FK parents and candidate keys.
import db.models  # noqa: F401
```

Registration stays lazy at the public entry point. It uses the same canonical
registry as `verify_schema()`, rather than creating a second Base, reloading
modules, changing expected FK targets, catching resolution failures or modifying
the failing test. Importing the verifier alone may still leave partial metadata;
invoking the supported standalone entry point now completes registration before
the first legacy comparison. Repeated calls reuse Python's normal module cache.

No DDL is performed by this import. Every existing verification assertion and
its ordering is preserved. An AST comparison against the baseline, after removing
this single Import node, matches the entire verifier module exactly.

## Offline regressions and native limits

`tests/platform/test_knowledge_worker_initialization.py` adds 19 cases:

- Five `python -I` subprocess cases start with verifier-first, 006-first,
  007-first, migration-module-first and canonical-first import order. They do not
  inherit pytest's metadata. Engine connections and `MetaData.create_all` are
  forbidden, and migration execution is forbidden if the migration module is
  imported. The real public entry point reaches its 006 branch; a boundary probe
  stops at the first pgvector/database query, supplying no invented catalog rows.
  All 20 declared 006/007 FKs (76 column targets), 55 canonical tables and five
  candidate indexes resolve. Calling the entry point twice adds no duplicate
  candidate indexes. These are initialization tests, not full native passes.
- Fourteen actual in-memory SQLite schema/reflection cases exercise the unchanged
  copied 006/007 verifiers. Positive controls pass; missing FKs, wrong target
  relations/column order, CASCADE substitutions and incorrect 007 deferral states
  remain rejected. Separate metadata copies supply the altered database DDL;
  the canonical expected models remain intact. Original conditional DDL rules
  are restored on these copies because `Table.to_metadata()` does not preserve
  them. No ordered migrations or existing database are used.

SQLite reflection and the initialization boundary probe are explicitly offline
evidence. They do not substitute for actual native PostgreSQL qualification of
this correction. Existing real native checks are unchanged and still need their
separately authorized read-only rerun.

## Preserved qualification evidence

The following are owner-reported independent results, preserved without reruns
or a new live database inspection during this implementation:

| Stage | Revision | Accepted result |
| --- | --- | --- |
| Fresh migration | 127df48 | Passed, including rollback/serialization/replay/verification |
| Rollback-only fixture regressions | f0ddb32 | 7 passed |
| Guarded populated upgrade | f0ddb32 | 2 passed |
| Worker bindings | f0ddb32 | 2 passed |
| Read-only | f0ddb32 | Attestation and unbound scope passed; standalone verifier failed; remaining checks not reached |

Both databases are owner-reported at committed 008. Issued bindings and synthetic
fixtures remain preserved. Do not apply the older empty-006 admission instructions
to this state. No migration, fixture regression, upgrade resume or binding gate
is needed for this correction. Historical documents retain their original state
observations; this report records the later qualification results separately.

## Executed offline validation

All live PostgreSQL flags and operator acknowledgment were explicitly zero.
Final counts overlap across suites:

| Run | Executed | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| New focused registration/FK regressions | 19 | 19 | 0 | 0 |
| Expanded M1/M2/M3-B regressions | 852 | 852 | 0 | 0 |
| Full offline Python suite | 1483 | 1483 | 0 | 104 |
| Native PostgreSQL collection only | 0 | 0 | 0 | 0 |

The full suite collected 1587 cases. Native collection found **83 cases and zero
collection errors**; none executed. Final focused, expanded and full runs took
6.59s, 17.34s and 65.30s respectively. Existing deprecation warnings remain.
An initial new-test run had 5 passes and 14 test-DDL setup failures because copied
metadata lost conditional vector DDL rules. Restoring those original rules on
the test copies resolved them before the final runs; canonical metadata and the
single-import runtime correction were not changed for that test setup issue.

Preservation checks compare against f0ddb32: all migrations 001–008, canonical
models, session/migration lifecycle code, integrity/RLS/security definitions,
capsule/attestation/dependency sources and the native test module are unchanged.
Removing the one new import yields an identical verifier AST, preserving every
assertion, branch and call order. `git diff --check` passes. Only these three
files are changed: this report, the new initialization test module, and the
two-line import/comment addition in `db/knowledge_worker_verification.py`.

No PostgreSQL connection, read-only native stage, native migration, attestation
generation, binding operation, permission change or credential change ran during
this work. Existing private evidence and both committed-008 databases were left
untouched. No push, merge, deployment or later milestone work occurred.

## Exact owner read-only rerun — after separate native authorization

Review the correction commit and clean checkout first. Use the owner's existing
Bash terminal and credential environment. This block creates fresh pinned
administrative attestation through the unchanged installed capsule, then selects
only the common attestation test and the four read-only test functions (eight
selected cases including the HBA target parameterization). Existing HBA tests
attempt expected-denied worker connections to other databases on port 55433;
they do not modify them. No port-5432/55432 connection is configured.

The block must not run as part of this implementation approval:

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
  M3_READ_EVIDENCE=$(mktemp -d /home/venkat/.local/state/resolv-m3b-diagnostics/read-only-init.XXXXXXXX)
  git rev-parse HEAD | tee "$M3_READ_EVIDENCE/implementation.txt"
  BE02_M3B_PG=1 BE02_M3B_APPLY=0 M3B_OPERATOR_ACK=1 M3B_STAGE=read-only \
    M3B_UPGRADE_RESUME=0 M3B_UPGRADE_FIXTURE_REGRESSIONS=0 \
    "$M3_PY" -m pytest \
    "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
    "$M3_TEST::test_21_unbound_login_has_no_scope" \
    "$M3_TEST::test_23_database_local_verification_does_not_replace_admin_evidence" \
    "$M3_TEST::test_24_hba_rejects_other_databases_independent_of_client_admission" \
    "$M3_TEST::test_26_default_worker_timeouts_remain_short" -q -x \
    | tee "$M3_READ_EVIDENCE/pytest.txt"
)
```

The administrative report must remain younger than 15 minutes. Existing capsule
sources and its installation pin are unchanged; no capsule replacement or
credential reset is needed. Old evidence is not overwritten. Preserve any new
failure and stop for review instead of rerunning migrations/bindings or changing
database contents. A successful standalone native verifier and the remaining
read-only cases cannot be claimed until these selected tests actually pass.
Negative/tamper/lifecycle stages and M3-C/M4 remain outside this task.
