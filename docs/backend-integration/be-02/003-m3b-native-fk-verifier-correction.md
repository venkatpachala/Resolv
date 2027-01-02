# M3-B native foreign-key verifier correction — awaiting native qualification

Reviewed base: `cf5858c33cda3ba2f2372400a44b23dfd51d97a3`.
The owner authorized focused implementation using the accepted
[native retention-FK diagnostic](003-m3b-retention-fk-native-diagnostic.md).
The evidence reports were committed separately as `cf1d5fc`.
This is **not acceptance of M3-B PostgreSQL qualification**.

## Root cause and exact implementation

The accepted diagnostic proved that the native public.tenants FK is correct.
With postgresql_ignore_search_path=True, the installed SQLAlchemy dialect
reports a target in the default public schema using the source's private schema:
knowledge_security.tenants. The old verifier therefore rejected unchanged DDL.

verify_registry_foreign_keys() now resolves the exact ordinary relation OIDs for
knowledge_security.worker_bindings and public.tenants through
pg_catalog.pg_class/pg_namespace. Missing or identical identities fail closed.
It reads all foreign-key rows for that registry OID from pg_catalog.pg_constraint,
joins the actual source/target relation OIDs to their namespace/relation identity,
and resolves ordered conkey/confkey attributes through pg_catalog.pg_attribute
using WITH ORDINALITY. Missing/dropped attributes remain NULL and cannot silently
disappear from an accepted column list. There is no deparser, regclass/search_path
name resolution or SQLAlchemy FK reflection dependency.

The ordered row list must match exactly two constraints; a set or name-keyed
mapping cannot hide extra or duplicate rows:

| Constraint | Source | Target |
|---|---|---|
| worker_bindings_tenant_id_fkey | knowledge_security.worker_bindings(tenant_id) | public.tenants(id) |
| worker_bindings_tenant_id_predecessor_login_oid_fkey | knowledge_security.worker_bindings(tenant_id, predecessor_login_oid) | knowledge_security.worker_bindings(tenant_id, login_oid) |

Both require native ON UPDATE/DELETE NO ACTION (`a`/`a`), MATCH SIMPLE (`s`),
nondeferrable, initially immediate, validated, enforced and local. Required
inheritance metadata is coninhcount=0, connoinherit=true and conparentid=0.
The PostgreSQL 18 conenforced and inheritance fields are checked directly.
Wrong OIDs, namespaces, relation names/kinds, ordered columns, names or any of
these flags fail closed. No worker privilege or FK DDL was changed.

The only integration edit to verify_registry() replaces its old reflected FK
block with this helper call. All other verifier functions and the remaining
registry PK/unique/index/CHECK/policy/owner/validation checks are unchanged.

## Changed files and prepared gates

- db/knowledge_worker_verification.py: native helper and replacement of only
  the old registry FK block.
- tests/platform/test_knowledge_worker_native_foreign_keys.py: 78 offline tests
  using reviewed native metadata and synthetic relation OIDs. Covers valid
  cross-schema/self references, missing/substituted identities, schema/relation/
  column-order/name changes, action codes, MATCH, deferral, validation/enforcement,
  inheritance and missing/additional/duplicate inventory. An offline fixture
  executes the installed dialect to reproduce its schema mislabelling.
- tests/platform/test_knowledge_worker_security_postgres.py: explicit positive
  helper calls in existing fresh/upgrade authority-removal assertions; nine
  prepared rollback-only self-FK tamper cases (test_62). No injected-failure,
  replay, concurrency, rollback or upgrade expectations were changed.
- tests/knowledge_worker_pg_preflight.py: assign test_62 to the existing tamper
  stage; no attestation, identity or operator behavior change.
- This qualification correction report. The prior investigation and completed
  diagnostic reports are in their separate evidence commit.

Prepared test_62 cases: missing self FK, renamed FK, additional FK, ON UPDATE
CASCADE, ON DELETE RESTRICT, DEFERRABLE INITIALLY IMMEDIATE, DEFERRABLE INITIALLY
DEFERRED, NOT VALID, and reordered composite columns. Each verifies the correct
native baseline, changes the self FK using the existing private table owner's
authority, expects the native verifier to reject, explicitly rolls back in a
finally block even on DDL failure, and checks the restored baseline afterward.
No temporary public.tenants REFERENCES grant is reinstated. Positive full
cross-schema verification also runs inside the existing fresh/upgrade gates.
These prepared DDL tests and the new catalog query have **not** run on PostgreSQL.

Native gate collection is **76 cases**: 67 prior cases plus 9 FK tamper cases.
The tamper stage is separately authorized; test_62 is not part of the migration
stage or the fresh-only command below. Wrong schema/action/MATCH/enforcement and
inheritance substitutions also have offline fixture coverage; do not infer that
every offline mutation has already been validated by real-server DDL.

## Preservation and separate review follow-ups

Migrations 001–008, db/rls.py, registry/worker security SQL, role/grant definitions,
attestation contract, capsule sources/exporter and uv.lock remain byte-for-byte
identical to the reviewed base. No native database connection, migration, write
diagnostic, grant change, credential change, reset, provider call, push, merge,
deployment or worker enablement was performed for this correction. Offline tests
use their normal isolated temporary SQLite fixtures.

Both recorded private evidence digests were verified before the separate report
commit; raw catalog evidence, diagnostic runners and attestation remain outside
Git:

- downstream-diagnostic.json:
  `998a49374bfb1fb176de159d2aacf549838b01b6807c1587ca0e0b0a914cdfcd`.
- offline-catalog-audit.json:
  `7831080996d436dc256c377cff1e25e2eae9aae90c4acce52dcc07b384e366c5`.

The capsule exporter still pins `4b4074af512483c3727328fee96232b6400bcb1d`.
Its db/__init__.py, knowledge_worker_security.py, knowledge_worker_attestation.py
and dependency sources are unchanged; the verifier is not a capsule source.
**No new capsule version or replacement is required.** Existing installations
and historical reports must be preserved; freshness still requires a new report.

Separate owner-reviewed follow-ups, intentionally not hardened here:

1. CHECK drift coverage: the existing assertion verifies ck_kwb_1–ck_kwb_9 names,
   not exact expressions. The accepted diagnostic captured/reviewed correct
   expressions but did not prove rejection of every semantically changed CHECK.
2. Index drift coverage: the existing assertion requires the tenant/state index
   with expected columns/uniqueness, rather than an exhaustive native definition
   manifest. The diagnostic audited five correct indexes, without establishing
   exhaustive mutation sensitivity of the existing assertion.

These are review/coverage follow-ups, not additional observed native mismatches
or acceptance of changed constraints. Preserve current behavior until separately
scoped and authorized. The historical legacy WITH CHECK distinction remains the
separate follow-up documented in the earlier native verifier correction.

## Validation results

Results below are offline. No PostgreSQL pass is claimed; counts overlap.

- Focused native FK tests plus previous native policy/registry tests:
  **417 passed, 0 failed, 0 skipped** (78 new FK, 339 previous cases).
- Expanded M1/M2/M3-B offline suites, including contracts, embeddings/isolation,
  persistence codecs/models/guards/migrations, SQLite infrastructure and worker
  security/preflight/capsule regressions: **752 passed, 0 failed, 0 skipped**.
- Full Python suite: **1,383 passed, 0 failed, 97 skipped**, 46.00 seconds.
  Skips include the separately gated PostgreSQL cases, including nine new FK
  tamper cases; no native gate ran.
- M3-B PostgreSQL collection: **76 collected, 0 collection errors**, no execution.
- Protected source bytes checked against cf5858c; an AST comparison confirms all
  unrelated verifier branches are unchanged after replacing only the FK block
  and adding its helper. Private raw hashes were reverified unchanged.
- git diff --check passed. All live PostgreSQL flags and operator acknowledgment
  were explicitly set to zero in offline/full runs. No DB-service connection or
  additional diagnostic occurred in this correction.

## Exact owner fresh-migration rerun — after separate native authorization

**Do not execute as part of this implementation approval.** First review the
local FK correction commit and authorize native execution separately. The last
accepted diagnostic and read-only snapshots show both databases empty, with
intact pgvector and no ledger/private schema; this turn did not re-inspect them.
If any other terminal has changed either database since then, stop for separately
authorized pinned read-only inspection before the one-shot fresh gate. No reset
is needed based on the recorded evidence.

Run the following in the owner's existing terminal with its credential variables
still exported. The subshell preserves the parent shell's environment and options,
never prints secrets and stops on any failure. It creates a new administrative
report using the already installed capsule, validates the literal pin, then runs
only test_00 and test_01. It does not run the populated-upgrade or later stages.
Confirm the displayed Git revision is the approved FK correction before proceeding.

```bash
cd /home/venkat/projects/D2C-be02-m3b
git status --short
git log -2 --oneline
```

After confirming that revision and clean worktree, and only with native authority:

```bash
(
  set -euo pipefail
  cd /home/venkat/projects/D2C-be02-m3b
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
print('Fresh pinned attestation validated; no migration executed by this check')
PY
  BE02_M3B_PG=1 BE02_M3B_APPLY=1 M3B_OPERATOR_ACK=1 M3B_STAGE=migration \
    "$M3_PY" -m pytest \
    "$M3_TEST::test_00_operator_attestation_required_before_any_migration" \
    "$M3_TEST::test_01_fresh_rollback_replay_serialized_migration" -q -x
)
```

The gate independently certifies each connection against the literal cluster
pin and requires evidence younger than 15 minutes. Keep prior reports; do not
reuse expired evidence or silently replace an installed capsule. The fresh gate
must still reach its expected injected error, prove rollback, complete serialized
migration/replay and verify final permissions. No expectation was relaxed.

**Stop after this fresh-only result for owner review.** If it passes, the fresh
database contains its intentionally committed migrations; never repeat test_01
against it. If it fails, preserve the failure and inspect state before selecting
any retry; do not reset either database. test_02 requires separate authorization
and freshly validated evidence. Binding/read-only/negative/tamper/lifecycle stages
remain separate, later owner-authorized work.

## Remaining qualification limits

The new SQL and prepared native mutations have not been executed on PostgreSQL.
The accepted diagnostic establishes the expected catalog representation, not a
native pass of this implementation. Full worker-verifier execution after the FK
correction, one-shot rollback/concurrency/replay, populated-upgrade preservation,
authenticated worker behavior, controlled bindings, tamper and lifecycle tests
remain pending. M3-B is unqualified. No M3-C or M4–M9 work is authorized or started.

Stop for owner review before any native execution, push, merge or deployment.
