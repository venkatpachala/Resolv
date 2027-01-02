# M3-B HBA startup-error assertion correction

Baseline: `463b6e6f94accec30a8d57f91f4a57ca06c41844`.
Recorded 2027-01-01. This is a test-only correction, not acceptance of M3-B.
No PostgreSQL connection or operator command was executed during this work.

## Owner-reported native evidence

The owner independently reran the eight-case read-only selection at 463b6e6:
**3 passed, 1 failed, 4 not reached**.

- Administrative attestation passed.
- Unbound worker scope denial passed.
- Standalone security verifier passed. This independently qualifies the prior
  canonical-model registration correction against PostgreSQL.
- HBA target `postgres` failed only because the test required
  `denied.value.orig.pgcode == '28000'`. Actual pgcode was None.
- The underlying psycopg2 OperationalError explicitly reported
  `pg_hba.conf rejects connection` for host `127.0.0.1`, worker
  `resolv_m3f_b1`, database `postgres`, on both SSL and non-SSL attempts.
- The other three HBA targets and the timeout-profile case were not reached.

This evidence supports correcting the error assertion. It does not prove the
remaining native cases, and no failed/missing native result is converted to a
pass by the offline tests below.

Earlier independent qualification remains preserved:

| Stage | Implementation | Owner result |
|---|---|---|
| Fresh migration | 127df48 | Passed, including rollback, serialization, replay and verification |
| Rollback-only fixture regressions | f0ddb32 | 7 passed |
| Guarded populated upgrade | f0ddb32 | 2 passed |
| Worker bindings | f0ddb32 | 2 passed |
| Read-only | 463b6e6 | The three passes above; HBA postgres assertion failed; four cases not reached |

Both databases remain owner-reported at committed 008, with issued bindings and
synthetic fixtures. No fresh/upgrade, regression-fixture, resume or binding gate
should be rerun for this correction. Previous failure records remain unchanged.

## Root cause: startup failure is not a query-result diagnostic

The synchronous psycopg2 startup path checks libpq's `PQstatus()` after
`PQconnectdb()`. For `CONNECTION_BAD`, it raises OperationalError from
`PQerrorMessage()` text. This path does not attach a query PGresult carrying
structured SQLSTATE fields. See the upstream
[connection startup implementation](https://github.com/psycopg/psycopg2/blob/master/psycopg/connection_int.c).
That link is upstream source, not a claim that a particular installed wheel's
source bytes were audited.

Psycopg documents `pgcode` as None when unavailable. The owner-observed result
therefore does not imply HBA allowed the connection. SQLAlchemy preserves the
original driver exception in `.orig`; it does not manufacture missing SQLSTATE.
See [Psycopg exception fields](https://www.psycopg.org/docs/module.html#psycopg2.Error.pgcode)
and [SQLAlchemy original exceptions](https://docs.sqlalchemy.org/en/20/core/exceptions.html#sqlalchemy.exc.StatementError.orig).

The local offline environment reports psycopg2 **2.9.12**, loaded libpq
**170009**, and SQLAlchemy **2.0.51**. Reading these versions did not connect to a
server. No dependency changes or native failure reproduction was needed.

libpq may aggregate more than one transport attempt into a startup error. The
owner observed both SSL encryption and no encryption diagnostics. Retain both;
do not force sslmode=disable or treat the whole message as an arbitrary error.
The old assertion incorrectly required structured SQLSTATE on every startup
failure before examining its explicit HBA rejection evidence.

## Minimal correction and fail-closed contract

`tests/knowledge_worker_hba_assertions.py` introduces a test-only assertion:

1. Require an actual psycopg2 OperationalError (including its subclasses).
2. Require every available `pgcode` and `diag.sqlstate` to equal `28000`.
   None is permitted only in conjunction with the exact message checks below.
   Empty, conflicting or unrelated codes fail.
3. Match every nonempty line in full, rather than searching for a substring.
   Require the exact `FATAL: pg_hba.conf rejects connection for host ...`
   reason, host, worker login and target database.
4. Permit only the reviewed optional libpq connection prefix for the same host
   and port 55433, with an optional matching resolved address. Permit the known
   SSL/no-encryption suffixes or the bare fatal reason.
5. Require at least one matching line. Repeated diagnostics are allowed only
   if every line independently matches the same expected identity/reason.
   Mixed targets, password failures, timeouts, refusal, extra unrelated detail
   and unknown message forms remain failures.

The native test still uses `pytest.raises(DBAPIError)` around the attempted
connection. An unauthorized successful connection therefore fails before the
helper is reached. The engine is still disposed in `finally`.

The separate stage fixture still validates fresh pinned administrative evidence
and the exact HBA manifest. This text assertion cannot independently attest the
cluster or prove all HBA rules. Localized or unrecognized future libpq message
formats fail closed and require review. No assertion accepts pgcode=None alone.
No runtime authentication/error handler is changed.

## Changed files

- `tests/knowledge_worker_hba_assertions.py`: strict test-only startup evidence.
- `tests/platform/test_knowledge_worker_security_postgres.py`: import and replace
  only the two HBA error assertions with the strict helper call.
- `tests/platform/test_knowledge_worker_hba_assertions.py`: 57 offline cases.
- This correction report and owner rerun instructions.

All backend/runtime sources, historical migrations 001–008, RLS/security
principals, attestation and preflight helper, HBA inventory, operator capsule,
locks, dependencies, credentials and permissions remain unchanged. The existing
capsule version remains valid; no capsule replacement or credential reset is
required by this test correction.

## Offline regression scope and results

The 57 new cases cover SQLSTATE 28000, missing SQLSTATE, conflicting structured
fields, bare/prefixed messages, exact prefix address and port, combined SSL and
non-SSL rejection, all identity mismatches, unrelated authentication failures,
refused/timed-out connections, missing databases/roles, mixed diagnostics and
empty errors. Twelve cases call the actual native test function with a fake
engine to prove it fails on unauthorized success or an unrelated error and
always disposes the engine for every target. These are test-flow fixtures, not
mocked catalogs or substitutes for native HBA qualification.

All live flags were explicitly zero during offline execution. The existing
pytest isolation fixture uses disposable SQLite and disables paid providers.
The focused, expanded and full results overlap; do not add their counts.

| Run | Passed | Failed | Skipped |
|---|---:|---:|---:|
| New focused startup-error regressions | 57 | 0 | 0 |
| Expanded knowledge/M1/M2/M3-B and migration regressions | 959 | 0 | 104 |
| Full offline Python suite | 1540 | 0 | 104 |

The full suite collected 1644 cases. The expanded selection includes disabled
native cases; its 104 skips are not missing offline failures or native passes.
Whole native collection found **83 cases**, and collection of the exact read-only
rerun command found **8 cases**. Neither collection executed fixtures or database
connections. Focused, expanded and full runs took 1.11s, 13.48s and 52.47s.
Existing deprecation warnings remain.

Preservation comparison against 463b6e6 shows no changes under `db/` or
`controlplane/`, to the qualification preflight/attestation helper, operator
capsule exporter, pyproject or uv lockfile. The native test diff is one import
and the targeted two-assertion replacement; all other gates and assertions are
unchanged. `git diff --check` and Python/Bash syntax checks passed. The original
owner diagnostic retains SHA256
`c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`.


Useful reproduction commands (with the live PostgreSQL flags disabled):

```bash
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
BE02_M3B_PG=0 BE02_M3B_APPLY=0 BE02_M2_PG=0 BE02_PG_LAB=0 \
  BE02_PG_SCHEMA=0 M3B_OPERATOR_ACK=0 \
  "$M3_PY" -m pytest tests/platform/test_knowledge_worker_hba_assertions.py -q
BE02_M3B_PG=0 BE02_M3B_APPLY=0 BE02_M2_PG=0 BE02_PG_LAB=0 \
  BE02_PG_SCHEMA=0 M3B_OPERATOR_ACK=0 \
  "$M3_PY" -m pytest tests -q --disable-warnings
BE02_M3B_PG=0 M3B_OPERATOR_ACK=0 \
  "$M3_PY" -m pytest tests/platform/test_knowledge_worker_security_postgres.py --collect-only -q
```

## Exact complete read-only rerun — separate owner authorization required

Use the reviewed correction commit, the owner's existing Bash terminal and the
existing synthetic credential environment. This block first creates and
validates a fresh report using the unchanged installed capsule and literal pin.
It then selects exactly eight cases: attestation, unbound scope, standalone
verifier, four HBA targets and worker timeout profile. No migration or binding
stage is selected. The HBA cases intentionally attempt denied connections to
other databases on port 55433; they do not modify those databases.

This command block was syntax-checked, not executed:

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
  M3_READ_EVIDENCE=$(mktemp -d /home/venkat/.local/state/resolv-m3b-diagnostics/read-only-hba.XXXXXXXX)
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

Preserve the new evidence directory. Reports must be younger than 15 minutes.
Do not copy passwords into commands, chat, reports or tracked files. If any
credential is missing/expired, or a new error message is unrecognized, stop and
review it; do not accept a generic failed connection, reset credentials or rerun
migration/binding stages as part of this correction.

Native qualification of this test change remains pending owner review. No
PostgreSQL execution, attestation generation, database mutation, push, merge,
deployment, worker enablement or M3-C/M4 work occurred in this implementation.
