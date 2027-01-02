# M3-B upgrade fixture correction and explicit empty-006 resumption

Baseline: `127df48a28b40e63a133df7093576662fbe80f50`.
The owner accepted the [root-cause investigation](003-m3b-upgrade-fixture-investigation.md)
and authorized implementation and offline validation only. **No native execution
is authorized by this report.** Fresh migration qualification at the baseline is
preserved; populated-upgrade qualification remains pending.

## Changes and boundaries

- `tests/platform/test_knowledge_worker_security_postgres.py`: flush historical
  deferred constraints after each complete tenant graph, before switching the
  transaction-local tenant GUC. The fixture remains one atomic transaction.
  Extract the existing populated flow without changing its preservation,
  permission, 007 ledger, injected-008 rollback or final verification assertions.
  Normal `test_02` still requires a NEW empty database. `test_01` is unchanged.
- `tests/knowledge_worker_upgrade.py`: qualification-only explicit admission,
  pinned administrative READ ONLY evidence, concurrency locks, schema checks,
  same-session migration adapter, private evidence writer and commit rejection.
- `tests/knowledge_worker_pg_preflight.py`: separate `upgrade-fixture` and
  `upgrade-resume` stages. Neither is included in the normal migration stage.
- `tests/platform/test_knowledge_worker_upgrade_resume.py`: 81 offline cases
  covering admission, identity, authorization, schema/security drift, locking,
  private evidence, commit rejection and fixture orchestration.
- This report and the separate investigation report: evidence, limitations,
  measured validation and exact staged owner commands.

No migration 001–008, runtime model, integrity function, RLS policy, registry DDL,
verifier, grant plan, dependency pin, attestation contract or capsule source was
changed. Existing weaker CHECK-expression/index drift verification remains its
previously reviewed separate follow-up, not an unrelated hardening change here.

## Admission and concurrency

`test_03_resume_empty_006_populated_upgrade` requires the normal fresh validated
administrative attestation and owner acknowledgment plus explicit
`M3B_STAGE=upgrade-resume`, `M3B_UPGRADE_RESUME=1`, `BE02_M3B_PG=1`,
`BE02_M3B_APPLY=1`. The cluster pin must equal the literal
`7725449361572733740`; an arbitrary numeric replacement is rejected.
Only `resolv_be02_m3_upgrade` on port 55433 is admitted.

The existing connection certification independently matches the venkat backend
PID/nonce to the administrator's pinned server. Additional admission requires
current_user=session_user=venkat, no superuser/BYPASSRLS, and READ COMMITTED.

The session holds advisory lock 20261224 throughout fixture construction, 007,
injected-008 rollback and successful 008. The existing migration lifecycle uses
the same lock transactionally on the same backend, so it does not deadlock
itself. Other normal migration sessions serialize behind it across commits.

Before deciding emptiness, the fixture transaction obtains SHARE ROW EXCLUSIVE
locks on all 49 application tables and schema_migrations. These locks block
concurrent DML and conflicting changes to existing relations through the fixture
commit. A separate postgres process then opens a pinned repeatable-read READ ONLY
transaction and verifies the exact six-revision ledger, the lock-holding backend,
advisory/table locks, public-only application schema inventory, absence of 007/008
objects and zero counts on **every application table across every tenant**.
Counts do not use venkat's RLS visibility or an app.tenant_id filter. The
administrator's transaction always ends with ROLLBACK; venkat gains no privilege.

The existing 006 verifier is run on the locked migration connection, augmented
with exact table/column ordering, types, nullability, primary/foreign keys,
historical document function body/invoker configuration, deferred triggers and
legacy source-table RLS checks. Schema verification repeats after administrative
evidence and before seeding. New private schemas, sidecars, relations, views,
worker functions and worker policies are refused. Missing tables fail before
any fixture write. Unqualified FLOAT's native DOUBLE PRECISION spelling is the
only added type spelling equivalence; no registry type acceptance is changed.

These locks cover ordinary migration writers and existing-table DML/DDL.
As with the existing qualification process, operators must not concurrently run
uncoordinated administrative DDL, extension changes or role changes. No attempt
is made to override a superuser or change persistent admission permissions.

Administrative evidence, admitted state and the populated-007 baseline are saved
in a required owner-only directory **outside the checkout**. Every output file
has a unique name and mode 0600. The 007 baseline contains only the synthetic
fixture snapshot and existing runtime permission inventory. Historical raw
diagnostics and attestations are never overwritten or put in Git.

## Prepared native inventory — not executed

`test_04_rollback_only_upgrade_fixture_integrity` has six cases on the **empty 006
upgrade database only**:

| Case | Expected behavior |
| --- | --- |
| unflushed | Original two-tenant sequence rejects pending checks with P0001 / invalid version parent |
| flushed | Per-tenant flush succeeds; all eight fixture tables expose exactly one row per tenant |
| wrong-tenant | A version linked to B's document rejects with P0001 / invalid version parent |
| missing-parent | Missing document FK rejects with 23503, before the deferred trigger if applicable |
| invalid-active | Existing snapshot/version from another document rejects with P0001 / invalid active document version |
| concurrent-writer | An independent backend cannot obtain a conflicting relation write lock (55P03) |

The original pending queue is forced with `SET CONSTRAINTS ALL IMMEDIATE`
instead of attempting COMMIT. This executes the deferred checks while retaining
an unconditional rollback envelope. SQLAlchemy COMMIT and direct COMMIT/END/
PREPARE TRANSACTION statements are rejected. Each case records pre-state, rolls
back even on assertion/error, reacquires admission locks, confirms all-tenant
emptiness and exact logical catalog equality, records post-state, then rolls that
read/lock transaction back too. No migration is run. Lock acquisition uses an
initial lock-only transaction; there is no commit while fixture writes exist.
The independent writer probe also explicitly rolls back. Fresh is never opened.

After a successful native fixture stage the upgrade remains at empty committed
006. The separately authorized resume stage then builds the populated fixture,
commits 007, proves injected-008 rollback/preservation, applies 008 and verifies
the unchanged security/permission boundary. A successful result is explicitly
**a populated upgrade resumed from committed empty 006**, not a fresh migration.

If resumption fails after the fixture or 007 commits, preserve the actual state
and stop for pinned read-only inspection and owner review. The empty-006 guard
will refuse replay against populated 006, 007 or 008. Do not reset, delete rows,
skip assertions, or turn a partial run into a claimed pass.

## Executed offline validation

All live PostgreSQL flags and operator acknowledgment were explicitly zero.
No PostgreSQL connection, attestation collection, native diagnostic, native test
or migration was executed during implementation. Counts overlap across suites.

| Run | Executed | Passed | Failed | Skipped |
| --- | ---: | ---: | ---: | ---: |
| New admission plus existing preflight regressions | 96 | 96 | 0 | 0 |
| Focused admission/preflight plus previous native FK/registry/policy fixtures | 513 | 513 | 0 | 0 |
| Expanded M1/M2/M3-B offline regressions | 833 | 833 | 0 | 0 |
| Full offline Python suite | 1464 | 1464 | 0 | 104 |
| M3-B native collection only | 0 | 0 | 0 | 0 |

Native collection found **83 cases, zero collection errors**, including the six
rollback cases and one explicit resume gate. Collection is not execution and is
not reported as skipped qualification. The full run collected 1568 total cases;
104 gated cases were skipped. Existing deprecation warnings remain.

Final focused/expanded/full runs took 2.55s / 8.89s / 47.38s. An initial new-test
run exposed a private-evidence file-opening API error (73 passed, 1 failed);
it was corrected before the successful runs above. No native result is claimed.

Preservation checks: no diff from baseline under db/ or capsule/dependency
sources; all existing native gate functions other than explicitly refactored
test_02 are AST-identical to baseline. `git diff --check` passed. The original
read-only inventory remains historical evidence, not a new live inspection in
this implementation turn. Both databases and all port-5432/55432 databases were
left untouched. Nothing was pushed, merged, deployed or enabled.

## Exact owner commands — only after separate native authorization

Use Bash in the owner's existing terminal. Review the implementation commits and
clean worktree first. Preserve existing credential variables and earlier evidence.
These commands do not select test_01 or the normal one-shot test_02.

```bash
cd /home/venkat/projects/D2C-be02-m3b
git status --short
git log -3 --oneline
M3_PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python
M3_TEST=tests/platform/test_knowledge_worker_security_postgres.py
OP_ROOT=/opt/resolv-m3b-attestor-4b4074af512483c3727328fee96232b6400bcb1d
export M3B_CLUSTER_ID=7725449361572733740

m3b_fresh_attestation() {
  local op_uid op_gid evidence_root
  sudo -v
  op_uid=$(id -u)
  op_gid=$(id -g)
  evidence_root=$(sudo mktemp -d /var/tmp/resolv-m3b-evidence.XXXXXXXX)
  sudo chmod 0711 "$evidence_root"
  sudo install -d -o postgres -g postgres -m 0700 "$evidence_root/operator"
  sudo -u postgres /bin/sh -c 'cd /; umask 077; root=$1; pin=$2; output=$3; exec /usr/bin/env -i PATH=/usr/bin:/bin LANG=C.UTF-8 "$root/venv/bin/python" -I "$root/run_attestation.py" --expected-system-identifier "$pin" --output "$output"' \
    _ "$OP_ROOT" "$M3B_CLUSTER_ID" "$evidence_root/operator/report.json"
  sudo install -o "$op_uid" -g "$op_gid" -m 0600 \
    "$evidence_root/operator/report.json" "$evidence_root/report.json"
  export M3B_CLUSTER_ATTESTATION="$evidence_root/report.json"
  "$M3_PY" - <<'PY'
from tests.knowledge_worker_pg_preflight import load_attestation
load_attestation()
print('Fresh pinned administrative attestation validated; no migration executed')
PY
}
```

After explicit authorization for **rollback-only regressions**:

```bash
(
  set -euo pipefail
  umask 077
  cd /home/venkat/projects/D2C-be02-m3b
  m3b_fresh_attestation
  export M3B_UPGRADE_EVIDENCE_DIR
  M3B_UPGRADE_EVIDENCE_DIR=$(mktemp -d /home/venkat/.local/state/resolv-m3b-diagnostics/upgrade-fixture.XXXXXXXX)
  git rev-parse HEAD | tee "$M3B_UPGRADE_EVIDENCE_DIR/implementation.txt"
  BE02_M3B_PG=1 BE02_M3B_APPLY=0 M3B_OPERATOR_ACK=1 \
    M3B_STAGE=upgrade-fixture M3B_UPGRADE_FIXTURE_REGRESSIONS=1 M3B_UPGRADE_RESUME=0 \
    "$M3_PY" -m pytest \
    "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
    "$M3_TEST::test_04_rollback_only_upgrade_fixture_integrity" -q -x \
    | tee "$M3B_UPGRADE_EVIDENCE_DIR/pytest.txt"
)
```

Expected selected inventory: one common attestation check and six rollback-only
cases. Stop for owner review of this result and all six rollback records. Do not
run resumption automatically as a continuation of the same command.

After separate authorization for **guarded populated-upgrade resumption**:

```bash
(
  set -euo pipefail
  umask 077
  cd /home/venkat/projects/D2C-be02-m3b
  m3b_fresh_attestation
  export M3B_UPGRADE_EVIDENCE_DIR
  M3B_UPGRADE_EVIDENCE_DIR=$(mktemp -d /home/venkat/.local/state/resolv-m3b-diagnostics/upgrade-resume.XXXXXXXX)
  git rev-parse HEAD | tee "$M3B_UPGRADE_EVIDENCE_DIR/implementation.txt"
  BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 \
    M3B_STAGE=upgrade-resume M3B_UPGRADE_RESUME=1 M3B_UPGRADE_FIXTURE_REGRESSIONS=0 \
    "$M3_PY" -m pytest \
    "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
    "$M3_TEST::test_03_resume_empty_006_populated_upgrade" -q -x \
    | tee "$M3B_UPGRADE_EVIDENCE_DIR/pytest.txt"
)
```

Expected selected inventory: one common attestation check and one guarded resume
gate. Attestation must remain younger than 15 minutes; each administrative call
revalidates it. Existing capsule sources and installation are unchanged, so no
capsule replacement is required. Stop after the result; bindings, authenticated
read/negative/tamper/lifecycle qualification and M3-C/later work are not included.
