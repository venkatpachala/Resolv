# M3-B final local-pilot qualification report — owner accepted

Audited implementation: **3140a5f73f292be0f3b2402e6f0846386d835468**,
`feat/be-02-m3b-integration`. Evidence reviewed 2027-01-01.

Status: all planned owner-run stages are reported successful, with the available
logs reconciled below. The subsequently authorized final live-state inspection
**passed on both pilot databases** on 2027-01-01; see the
[execution results](003-m3b-final-state-results.md). **Owner acceptance was explicitly recorded on 2027-01-01** in the
[separate acceptance record](003-m3b-owner-acceptance.md). This report qualifies neither production readiness nor M3-C implementation.

## 1. Evidence provenance and Git preservation

The initial worktree was clean and HEAD matched the expected implementation.
The accepted BE-02.02, M1, M2, synchronization merge, M3-B correction and fixture
commits are ancestors, preserved without rewriting. The synchronization merge
is `3832f3634232b691cc99f001cdd93ec5325917cd`.

[The derived evidence index](003-m3b-closure-evidence-index.json) records:

- All 83 current collected case identities and exact passed/skipped/failed
  identities in 13 available qualification logs, with their implementation SHAs.
- SHA256 and byte size for **58 private evidence files**, without copying raw
  logs/catalogs, attestation, credentials or diagnostic runners into Git.
- Seven private hashes already recorded in historical reports, now confirmed
  against their unchanged files. Newly computed hashes are observations at
  audit time, not proof of independently signed/authentic evidence.
- All evidence implementation SHAs resolve and are ancestors of the audited
  implementation. Passed test-function bodies in the selected logs match current
  bodies; shared setup/runtime corrections across revisions remain documented.
- Exact byte preservation: migrations 001–007 against accepted M2 `ee42902`;
  migration 008 against corrected `8573076`; immutable capsule source modules
  and uv lock against `4b4074a`. No history or existing evidence was modified.

The original checkout remains untouched with its preexisting untracked
`tests/api/test_be02_embedding_baseline.py`, SHA256
`c762f2d5f3f03526017294b8d892653f177d764a70a9a1341097343668e5d636`.
The initial closure audit was file-only. The subsequent explicitly authorized
read-only inspection is recorded separately below. No new remote sync,
publication, CI success, deployment or production state is asserted.

## 2. Implemented boundary and inventory

Migration 008 adds the protected `knowledge_security.worker_bindings` registry,
immutable/revoke-only guards, argument-free worker scope helper, restrictive
policies and the 14-table column SELECT allowlist. Existing canonical sources,
M1 contracts, M2 artifacts and lifecycle services remain authoritative.

| Implementation area | Canonical files and responsibilities |
|---|---|
| Security definitions | `db/knowledge_worker_security.py`: registry, helper/guard SQL, roles, exact columns, private home-database identities and denied large-object routines. |
| Migration | `db/migrations_v8.py`: prerequisite checks, explicit owner transitions, transactional temporary schema USAGE and final removal; no data backfill or execution. |
| Lifecycle dispatch | `db/migrate.py`: ordinary target 007, explicit opt-in 008, ordered/serialized lifecycle and version-aware verification. |
| Native verifier | `db/knowledge_worker_verification.py`: historical storage/grant parity; exact policy families; native registry attributes/FKs; helper/guard ownership, signatures, ACLs, role/column/default privileges; standalone canonical registration. |
| Administrative evidence | `db/knowledge_worker_attestation.py`: separate operator-only pinned HBA/role/database evidence and freshness validation. |
| Operator isolation | `evaluation/prepare_m3b_attestor.py`: minimal immutable Git export, pinned wheels, isolated imports; no credential or complete application export. |
| Qualification harness | `tests/knowledge_worker_pg_preflight.py`, `tests/knowledge_worker_upgrade.py`, `tests/knowledge_worker_hba_assertions.py`: pinned backend certification, staged gates, guarded upgrade evidence/locks, strict HBA startup evidence. These are test helpers, not production worker services. |
| Native tests | `tests/platform/test_knowledge_worker_security_postgres.py`: all 83 collected identities; initialization occurs independently at each accepted stage. |
| Offline regressions | Worker security/preflight/capsule, native policy/registry/FK fixture checks, upgrade-resume, standalone/stage initialization and HBA tests; exact inventory in appendix/index. |
| Integration support | CI history depth/pgvector prerequisites, restricted fixture grants, same-major PG16 container images and operator fresh-volume extension setup. Not production deployment qualification. |

The complete **51-path** change inventory since synchronization is in the appendix
and index with content hashes. This is the current M3-B delta, not a claim that
all reused M1/M2/backend functionality was implemented in M3-B. It contains no
new frontend implementation. New closure documentation is separate from that
implementation inventory.

## 3. Tenant-binding security architecture

- Dedicated local cluster: port **55433**, pinned identifier
  **7725449361572733740**. Final observation independently confirmed PostgreSQL
  18.7 / pgvector 0.8.1 on both dedicated pilot databases.
- Each worker authenticates independently with one immutable home-database
  login, OID/name binding, tenant, generation and expiry. Tenant GUC alone is
  never worker authority. Querying another tenant's GUC returns no matching rows.
- Reader group plus two private NOLOGIN/NOINHERIT owners separate registry
  administration from the read-only SECURITY DEFINER helper. SET membership for
  the migration identity is explicit; workers cannot inherit ownership or SET
  into those owners. Normal application permissions are preserved.
- Existing permissive tenant policies remain unchanged. Exactly one restrictive
  worker-bound policy is added to each of 14 relations; ENABLE/FORCE RLS remain.
  Four legacy A/B policy families and ten A/A families are verified exactly.
- Only reviewed metadata columns are readable. PDF, chunks_json, source text,
  provenance payloads, vectors, canonical requests/manifests and binary artifacts
  remain denied. No table-wide SELECT shortcut or source-payload workflow exists.
- HBA home-database admission and CONNECT ACLs are separately checked. The
  explicit startup-rejection assertion validates host/login/database and every
  diagnostic line; it does not count a generic failed connection as an HBA pass.
- Registry issuance requires SERIALIZABLE, monotonic generation, immutable
  predecessor bindings, at most two active credentials, valid role metadata and
  eligible tenant state. Tombstones are retained; no reassignment/unrevoking.

## 4. Native qualification matrix

These are owner executions, audited from available files except the fresh row.
They are not new agent-run native tests. Attestation repeats across stages and
is not counted repeatedly as unique coverage.

| Stage/evidence | Implementation | Actual summary |
|---|---|---|
| Fresh migration (owner report; transcript unavailable in supplied evidence) | `127df48` | 2 passed in 4.21s |
| `bindings.hCXZvK7I/pytest.txt` | `f0ddb32b` | 2 passed, 16 warnings in 2.14s |
| `lifecycle.dzaaqOqY/pytest.txt` | `3140a5f7` | 6 passed, 77 deselected in 3.37s |
| `negative-stage-init.KnXc2fNF/pytest.txt` | `3140a5f7` | 22 passed in 3.19s |
| `post-revocation.VontSkwy/negative.txt` | `3140a5f7` | 21 passed, 61 skipped, 1 deselected in 2.14s |
| `post-revocation.VontSkwy/read-only.txt` | `3140a5f7` | 8 passed, 75 skipped in 3.76s |
| `read-only-hba.obtUgfaB/pytest.txt` | `2f7327eb` | 8 passed in 3.43s |
| `tamper.UHfzvN7W/pytest.txt` | `3140a5f7` | 40 passed, 43 skipped in 9.13s |
| `upgrade-fixture.Y4FZIZJd/pytest.txt` | `f0ddb32b` | 7 passed, 36 warnings in 9.06s |
| `upgrade-resume.RLEyySlL/pytest.txt` | `f0ddb32b` | 2 passed, 8 warnings in 3.31s |

An additional earlier successful tamper log, `tamper.CEuPT6eM`, records
40 passed / 43 deselected in 7.63s at 3140a5f. It covers the same identities;
keep it as corroboration, not 40 additional unique passes. The lifecycle log
also records **77 deselected**, omitted in the owner's abbreviated result.

### Exact 83-case reconciliation

| Category | Current collection identities | Evidence interpretation |
|---|---:|---|
| Common administrative attestation | 1 | Passed repeatedly; unique count remains one. |
| Fresh migration | 1 | Owner-reported pass at 127df48; function and authority-assertion bodies unchanged. No raw fresh transcript found, so this is not upgraded to log-audited evidence. |
| Original populated upgrade `test_02` | 1 | **Superseded**, not successfully rerun. It requires a new empty DB and failed during the original fixture transaction. |
| Guarded upgrade resumption `test_03` | 1 | Logged pass from verified committed empty 006; preserves populated 007→008 assertions. It does not falsify an empty-to-upgrade rerun. |
| Rollback-only fixture integrity | 6 | All six logged; saved pre/post states compare equal and commit-attempt arrays are empty. |
| Initial bindings | 1 | Logged pass; fixtures/bindings preserved. |
| Read-only | 7 | Logged pass, plus attestation separately counted. |
| Negative security | 21 | Logged pre-revocation pass, plus attestation separately counted. |
| Lifecycle | 5 | Logged pass, plus attestation separately counted. |
| Tamper | 39 | Logged pass, plus attestation separately counted. |
| **Total** | **83** | **81 distinct logged passes + 1 owner-reported fresh case + 1 superseded original upgrade case**. |

Therefore there are **82 applicable case identities** with successful evidence
(81 log-audited, one owner-reported), not 83 uniquely logged passes. No skip,
deselection or duplicate attestation is promoted to a unique success. Evidence
was collected across accepted implementation versions, not in one final-head
one-shot run. Do not rerun preserved one-shot databases to make the arithmetic
look uniform. Supplying the saved fresh transcript, if available, would improve
provenance without repeating the gate.

## 5. Migration and source preservation

The fresh pass covers rollback, advisory-lock serialization, replay and native
verification. Historical migration files remain immutable. Upgrade fixture
failure left committed 006 and rolled back its rows; guarded resumption verified
that exact empty-006 state with independent administrative all-tenant evidence
and locks, seeded with per-tenant deferred-check flushing, applied 007 and
performed injected-008 rollback plus successful schema upgrade.

All six saved rollback regression artifacts independently compare before==after,
record logical equality true, and show no COMMIT attempt. The resumption artifacts
retain admission, populated-007 baseline and success records. No source records,
active document pointers, content hashes, PDF bytes, chunks_json or historical
versions were rewritten by migration 008. This does not enable index readiness,
processing execution or serving activation.

## 6. Lifecycle, revocation and post-revocation evidence

Lifecycle tests cover simultaneous generation-two issuance (one success),
third-active denial, stale isolation/generation reuse rejection, revocation versus
rotation, generations 3/4, immutable tombstones and denial of reactivation.
Prepared statements re-evaluate scope on a new READ COMMITTED snapshot after
revocation. The deliberate REPEATABLE READ case demonstrates the retained-snapshot
limitation, followed by pinned operator NOLOGIN and exact-backend termination.
The worker receives no backend signaling privilege.

The authorized final observation confirmed fresh tenant A generations 1–4
retained as revoked tombstones; B1 remains active. A1–A3 retain LOGIN while A4
is NOLOGIN: LOGIN flags are distinct from binding state. The upgrade registry
is empty and all nine upgrade identities are NOLOGIN. No role reactivation,
credential reset or new worker authentication occurred. Exact observations and
limitations are in the [final-state results](003-m3b-final-state-results.md).

Post-revocation read-only repeats all eight cases. Post-revocation negative
reports 21 passed, 61 skipped and one deselected. The explicitly omitted case is
`test_20...[a1-m3-tenant-a]`: its original positive-visibility expectation is no
longer suitable after A1 revocation. The B1 positive-control case remains. Do
not claim an independently repeated A1 test or all 22 negative cases at that
post-revocation checkpoint. Lifecycle denial observations and retained tombstone
assertions remain the actual revocation evidence.

## 7. Tamper and historical failure trail

The 39 distinct tamper cases test policy/index/column/FK/check/guard/grant drift,
native NAME versus varchar/text/domain/typmod/nullability/column inventory and
nine FK mutation variants. Expected rejection and transaction rollback passed.
Post-revocation schema verification then passed. These cases do not prove
exhaustive CHECK-expression/index-definition mutation sensitivity.

Every earlier investigation/correction remains unchanged:

- Registry policy syntax and preflight budgets: [preflight corrections](003-m3b-preflight-corrections.md).
- Private-home operator launch: [isolated capsule](003-m3b-attestation-operator-environment.md).
- Temporary policy-construction authority: [schema-USAGE correction](003-m3b-policy-construction-correction.md).
- Original policy families/native NAME reflection: [diagnostic](003-m3b-native-verifier-diagnostic.md) and [correction](003-m3b-native-verifier-correction.md).
- Cross-schema FK reflection: [diagnostic](003-m3b-retention-fk-native-diagnostic.md) and [native correction](003-m3b-native-fk-verifier-correction.md).
- Deferred fixture tenant context: [investigation](003-m3b-upgrade-fixture-investigation.md) and [guarded correction](003-m3b-upgrade-fixture-correction.md).
- Standalone registration: [correction](003-m3b-standalone-verifier-initialization.md).
- Missing startup SQLSTATE: [strict HBA assertion](003-m3b-hba-startup-error-correction.md).
- Independent negative-stage registration: [stage correction](003-m3b-native-stage-initialization.md).

The available standalone/HBA/stage failure transcripts are hashed in the index,
as are private rollback diagnostics and the additional successful tamper run.
No historical failure is erased, regenerated or reclassified as an original pass.

## 8. Offline evidence and closure checks

Latest implementation-stage full offline suite at 3140a5f: **1,556 passed,
104 gated skips, zero final failures**, 57.71s. Expanded: 975 passed / 104 skips;
focused initialization: 35 passed. These original logs remain available and their
summaries were inspected; the full suite was not rerun for documentation closure.

The initial closure pass performed file/log/hash/ancestry/source-preservation
audits and offline native **collection only**: 83 cases, 0.44s. The subsequent
owner-authorized final-state inspection generated fresh administrative attestation
and ran both existing schema/security verifiers as independently authenticated
venkat. Both exact 001–008 ledgers, registry/tombstones, effective privilege
matrices and all fourteen RLS inventories passed. Before/after logical snapshots
matched per database; every observer ended in ROLLBACK with zero commit attempts.
The [results and evidence hashes](003-m3b-final-state-results.md) describe the
read-only safeguards and diagnostic transport. No pytest stage or offline suite
was rerun for this documentation update; no paid provider was called. These
observations add no unique collected cases.

## 9. Limitations and security follow-ups

- Local pilot database boundary only. No production, hosted database, pooler,
  HA/failover/restore/OID-remapping, Windows worker transport or production TLS
  qualification is established by these results.
- M3-C connection/session admission, complete pool reset, cancellation and
  poisoned-session isolation are **not implemented or qualified**. Existing
  qualification engines/certification hooks are not a production session manager.
- Snapshot-bounded revocation is explicit; no instantaneous SQL-only guarantee
  for existing statements or retained snapshots. Urgent barriers require reviewed
  operator action; no automatic live operation is added by this report.
- Registry CHECK verification currently checks named inventory, not every exact
  expression. Index validation is not an exhaustive native-definition manifest.
  Preserve these separate security follow-ups; do not silently harden them now.
- Legacy A/B WITH CHECK distinction remains a separate security review item.
  Correct verification is not acceptance of an arbitrary policy change.
- Purge integration is absent: immutable binding tombstones/FKs and derived graphs
  can block tenant deletion. No CASCADE or tombstone removal is authorized.
  Purge/worker lifecycle integration is required before production worker enablement.
- Per-tenant credentials, local role limits and timeouts are provisional pilot
  settings, not scale, latency, hostile-client resource isolation or SLA results.
- No processing worker, job discovery loop, enqueue/claim/lease/fencing execution,
  source payload access, embeddings/provider dispatch, budget accounting,
  readiness/finalization, serving-index activation, Shopify or financial execution.
- Final live-state inspection passed; explicit owner acceptance is recorded separately.
  The fresh transcript gap and post-revocation A1 exclusion remain visible.

## 10. Owner actions and next boundary

The owner accepted the completed [final-state results](003-m3b-final-state-results.md)
and qualification report; see the [acceptance record](003-m3b-owner-acceptance.md).
The [historical draft](003-m3b-owner-acceptance-draft.md) remains preserved.
The authorized observation is complete and provides no authority to repeat it.
The [M3-C design](003-m3c-session-design-review.md) is a proposal only. Accepting
M3-B does not authorize implementing it or M4–M9, publication or deployment.

## Appendix: complete M3-B path inventory since accepted synchronization

Statuses are relative to synchronization merge 3832f363, not an instruction to
copy a branch or replace upstream frontend files. Content hashes are in the index.

| Change | Path |
|---|---|
| M | `.github/workflows/free-deploy.yml` |
| M | `.github/workflows/gate.yml` |
| M | `.github/workflows/product-integration.yml` |
| M | `.github/workflows/release-gate.yml` |
| M | `compose.production.yml` |
| A | `db/knowledge_worker_attestation.py` |
| A | `db/knowledge_worker_security.py` |
| A | `db/knowledge_worker_verification.py` |
| M | `db/migrate.py` |
| A | `db/migrations_v8.py` |
| M | `deployments/free/compose.yml` |
| M | `deployments/init-postgres.sh` |
| A | `docs/backend-integration/be-02/003-m3b-attestation-operator-environment.md` |
| A | `docs/backend-integration/be-02/003-m3b-hba-startup-error-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-implementation.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-fk-verifier-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-stage-initialization.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-verifier-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-verifier-diagnostic.md` |
| A | `docs/backend-integration/be-02/003-m3b-policy-construction-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-pr40-corrections.md` |
| A | `docs/backend-integration/be-02/003-m3b-preflight-corrections.md` |
| A | `docs/backend-integration/be-02/003-m3b-provisioning.md` |
| A | `docs/backend-integration/be-02/003-m3b-retention-fk-investigation.md` |
| A | `docs/backend-integration/be-02/003-m3b-retention-fk-native-diagnostic.md` |
| A | `docs/backend-integration/be-02/003-m3b-standalone-verifier-initialization.md` |
| A | `docs/backend-integration/be-02/003-m3b-synchronization.md` |
| A | `docs/backend-integration/be-02/003-m3b-upgrade-fixture-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-upgrade-fixture-investigation.md` |
| M | `evaluation/check_postgres.py` |
| M | `evaluation/check_postgres_phase3.py` |
| A | `evaluation/prepare_m3b_attestor.py` |
| A | `tests/knowledge_worker_hba_assertions.py` |
| A | `tests/knowledge_worker_pg_preflight.py` |
| A | `tests/knowledge_worker_upgrade.py` |
| M | `tests/platform/test_knowledge_processing_migration.py` |
| M | `tests/platform/test_knowledge_processing_postgres.py` |
| A | `tests/platform/test_knowledge_worker_attestor_capsule.py` |
| A | `tests/platform/test_knowledge_worker_hba_assertions.py` |
| A | `tests/platform/test_knowledge_worker_initialization.py` |
| A | `tests/platform/test_knowledge_worker_native_foreign_keys.py` |
| A | `tests/platform/test_knowledge_worker_native_policies.py` |
| A | `tests/platform/test_knowledge_worker_native_registry.py` |
| A | `tests/platform/test_knowledge_worker_preflight_corrections.py` |
| A | `tests/platform/test_knowledge_worker_security.py` |
| A | `tests/platform/test_knowledge_worker_security_postgres.py` |
| A | `tests/platform/test_knowledge_worker_stage_initialization.py` |
| A | `tests/platform/test_knowledge_worker_upgrade_resume.py` |
| A | `tests/platform/test_migration_pilot_opt_in.py` |
| M | `tests/platform/test_phase2_migrations.py` |
| A | `tests/platform/test_postgres_ci_prerequisites.py` |
