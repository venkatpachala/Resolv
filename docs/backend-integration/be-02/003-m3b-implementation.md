# BE-02.03 M3-B implementation and local qualification

Date: 2026-12-31. Branch/check-out: `feat/be-02-m3b-integration`, `/home/venkat/projects/D2C-be02-m3b`.

**M3-B code and portable checks are complete for owner review. PostgreSQL security qualification is NOT complete.** No cluster was provisioned/started; no role created/altered, PostgreSQL database connected to, or PostgreSQL migration executed in this pass. All 57 new PostgreSQL gates are prepared and unexecuted. M3-C has not begun.

Separate evidence: [M3-A owner acceptance](003-m3a-acceptance.md), [reviewed specification](003-m3a-security-specification.md), [synchronization/commit inventory](003-m3b-synchronization.md), [precise owner provisioning proposal](003-m3b-provisioning.md). Original M2/M3-A design and historical qualification records are unchanged.

## 1. Synchronization and preserved history

Reviewed/fetched origin/main `825ad7d7ac4418d459e9f3c94b7c8bebc5dbc860` was merged without conflicts into a new isolated branch at **`3832f3634232b691cc99f001cdd93ec5325917cd`**. Before any M3-B implementation, the combined suite passed **913 / 21 PostgreSQL-gated skips in 57.65s**. Legitimate upstream authentication/session-return/onboarding/inbox/widget changes remain intact. No unrelated frontend/backend contract code was edited by M3-B.

Reviewed documentation is separately committed: `5aaa4781b06e2bfa46b3e9a6a24e46dbd5950276` and `5550612261c6f4027e383155dbfb266a0054e35a`. Backup `backup/be02-accepted-before-m3b` protects the latter. Accepted implementation SHAs remain ancestors. Original checkout remains on its original branch at the documentation tip with only the diagnostic untracked. No rebase/forced history rewrite or remote publication.

Origin was rechecked before implementation and final reporting: 008 absent across all 22 fetched origin refs; main stayed at the reviewed tip. Local migration registry now includes `008_knowledge_worker_security`; this is not a remote number reservation.

## 2. Review findings resolved in implementation

### A. Explicit ownership transitions

`db/migrations_v8.py` rejects superuser/BYPASSRLS or SET-ROLE-simulated migration identities. Entry `current_user` must equal `session_user`, own all 14 public relations, use the new port/database names, and have INHERIT FALSE / SET TRUE private-owner memberships. Private roles must be explicitly preprovisioned NOLOGIN/NOINHERIT and have no parents.

Entry migration owner creates the private schema AUTHORIZATION the private owner. It **SET LOCAL ROLEs to that owner before private-schema REVOKE/GRANT**, resets to entry identity for public-schema/public-table grants and temporary REFERENCES(id), then switches explicitly for registry/guard creation. Helper creation uses the helper owner with temporary CREATE granted/revoked by the schema owner. Public policies and column grants run as the public-table owner. Temporary REFERENCES and CREATE privileges are revoked. Transaction failure rolls everything back, including LOCAL role state. No superuser workaround; the operator's separate privileged lifecycle/attestation steps never execute the migration.

### B. Repeated rotations

Registry namespace supports bounded numeric identities beyond a1/a2; the exact pilot manifest provisions f/u a1–a4 and b1–b4 plus unbound negative logins. The prepared suite qualifies generations **1, 2, 3 and 4**, preserving old revoked rows. New identities require explicit provisioning; the fixture does not CREATE ROLE, reset passwords, delete registry rows or silently extend HBA. Further identities beyond this manifest require reviewed manifest/provisioning updates; the naming suffix is not tenant authority or necessarily the generation.

Bindings have immutable OID/name/tenant/home/generation/expiry/predecessor/issuance metadata; uniqueness is tenant+generation, not tenant alone. One new generation references the immediately preceding identity; at most two active per tenant. Rotation uses another login and permits controlled overlap. Revocation is terminal; expired-but-active rows still occupy capacity until revoked. No in-place unrevoking/tenant reassignment, no fabricated history.

### C. Issuance isolation and concurrency

Registry DML requires **SERIALIZABLE**; weaker isolation is rejected with SQLSTATE 25001. INSERT takes a per-tenant advisory transaction lock, checks retained maximum generation and active count, then relies on immediate tenant+generation uniqueness and SERIALIZABLE conflict handling. UPDATE can only revoke an active immutable row; it cannot increase active count.

Reasoned invariant: two stale issuers cannot both create the same next unique generation; an issuer that misses a committed newer generation collides or aborts serialization. Revoke-only updates reduce active count; no other DML can reactivate rows. The advisory lock serializes normal issuers; SSI/UQ checks cover stale snapshots rather than assuming a lock refreshes a SERIALIZABLE snapshot. Retry, if needed, is the whole operator provisioning transaction under a new snapshot, never continuation of a failed statement/savepoint.

**Empirical PostgreSQL proof remains blocked by provisioning.** Prepared barriers cover simultaneous generation-2 issuance, third-active rejection, stale REPEATABLE READ rejection, reuse/gaps, revocation-versus-rotation and generations 3/4. Outcomes accept only one commit or explicit constraint/serialization/authority rejection; no run is reported passed from collection alone.

### D. Purge and immutable tombstones

`worker_bindings.tenant_id -> tenants.id` is NO ACTION, immediate. Any retained binding, active **or revoked**, blocks DELETE/tenant-key reassignment with FK SQLSTATE 23503. Registry DELETE/TRUNCATE and reactivation are guarded against; an expired/revoked row is not automatically removable. Prepared tests assert exact 23503 before and after all A bindings are revoked.

Updating existing tenant kill/purge-intent fields does not change the referenced key and remains possible; helper then denies new statement scopes. Existing `run_purge()` does not delete the tenant account today, so this FK is not a claim that its intent update newly fails. That service still has the separately documented derived-graph/file-cleanup gaps. It was not changed or newly qualified.

Future M7 must explicitly choose between retaining a minimal tenant tombstone and reviewed archival/removal of non-content binding audit history with scoped purge authority. It must handle predecessor FKs, the derived ownership graph, revocation/termination and canonical source deletion order. No cascade, FK weakening, purge GUC, deletion service or production cleanup was introduced. Purge remains a worker-production blocker.

### E. Administrative verification boundary

`verify_worker_security()` inspects real **database-local** catalogs, required structures, grants, definitions and role metadata. It does not read HBA/control-system administrative catalogs and does not certify cluster readiness. No HBA/admin grants go to worker, helper or normal runtime.

`db.knowledge_worker_attestation` provides a separately invoked, read-only operator collector pinned to new port 55433 and postgres peer authentication. It records safe system identity, exact HBA rules, role/membership shape and complete current-database CONNECT/CREATE/TEMP privilege matrix for all pilot identities. `validate_attestation()` requires complete, nonduplicated evidence <=15 minutes old and an independently pinned system identifier. `require_pilot_evidence()` requires both local schema verification and that operator evidence. Missing evidence blocks qualification. The JSON is trusted operator-delivered evidence, not a signed/self-authenticating capability and not an ongoing monitor.

Normal PostgreSQL PUBLIC access to large-object routines can otherwise mutate payload storage through SELECT. The new-database provisioning proposal therefore revokes those routine capabilities from PUBLIC/worker while preserving former PUBLIC-derived legacy-role execution explicitly. Latest verification requires effective denial for the group and each home-database worker, and no large objects. This privileged prerequisite is operator-owned; migration 008 does not execute as superuser or silently harden another cluster. No general resource/CPU sandbox is claimed.

## 3. Exact implementation inventory

| File | Responsibility |
| --- | --- |
| `db/knowledge_worker_security.py` | Frozen 14-table column allowlist; registry, immutable/revoke-only/serializable guards, scope helper and restrictive policy SQL; explicit pilot identity manifest and denied large-object routines. No connections/worker/provider imports. |
| `db/migrations_v8.py` | Preflight, explicit role transitions, transactional private registry/helper/policies/column grants; no role provisioning, backfill or data mutation. SQLite ledger-only unsupported capability. |
| `db/knowledge_worker_verification.py` | Forward 006/007 structural/grant parity; exact original+restrictive policies, registry/schema/PK/FK/UQ/check/index/trigger/function security, effective per-column/routine/schema privileges for group and all home pilot logins; default privilege checks. |
| `db/knowledge_worker_attestation.py` | Separate privileged read-only collector, pure evidence validator and qualification evidence gate; no automatic connection during import or normal schema verification. |
| `db/migrate.py` | Register 008; select latest PostgreSQL verifier; preserve historical <=007 verifier dispatch and SQLite storage verification. |
| `tests/platform/test_knowledge_worker_security.py` | 27 portable/static/SQLite/evidence/verification checks, including source-AST historical verifier parity, actual populated legacy preservation, rollback/replay/concurrency and policy-drift denial. |
| `tests/platform/test_knowledge_worker_security_postgres.py` | 57 prepared, explicit opt-in PostgreSQL fresh/upgrade/authentication/negative/concurrency/preservation/tamper gates. Operator lifecycle action needs separate acknowledgment; no passwords or role creation. |
| `tests/platform/test_knowledge_processing_migration.py` | Pin original 007 tests to 007, retaining assertions. |
| `tests/platform/test_knowledge_processing_postgres.py` | Pin original 007 PostgreSQL gates to 007; not executed against preserved databases. |
| `docs/backend-integration/be-02/003-m3a-acceptance.md` | Separate owner acceptance/authorization in documentation-only commit. |
| `docs/backend-integration/be-02/003-m3b-synchronization.md` | Exact merge/upstream/commit inventory and preservation record. |
| `docs/backend-integration/be-02/003-m3b-provisioning.md` | Unexecuted owner-only collision/cluster/HBA/roles/defaults/credentials/attestation/execution instructions. |
| This document | Five review refinements, parity matrix, actual test evidence, limitations and next boundary. |

The migration diff is reproducible from the isolated checkout:

```bash
git diff 3832f3634232b691cc99f001cdd93ec5325917cd HEAD -- db/migrate.py db/migrations_v8.py db/knowledge_worker_security.py db/knowledge_worker_verification.py db/knowledge_worker_attestation.py
```

A review copy was also generated at `/tmp/resolv-m3b-migration.diff`. It contains only the migration/definition/verifier/attestation changes. Historical migrations 001–007 are byte-for-byte unchanged. No existing source/publication/version/float32 manifest/hash is rewritten.

## 4. Historical verifier invariant parity matrix

The forward structural verifier functions are source copies of the historical functions with only their function name and policy-check block changed. An executed AST parity test verifies every remaining branch is identical. Real catalogs are queried; there is no filtered/fake catalog adapter, verification DDL, policy removal or broad extra-policy exemption.

| Historical invariant | Forward enforcement / prepared negative evidence |
| --- | --- |
| 006 pgvector presence/version/public namespace | Original `require_pgvector`; missing/unsupported extension gate retained. |
| 006 tenant/source candidate index | Same unique column tuple check; prepared DROP INDEX CASCADE tamper is rolled back. |
| 006 columns and nullability | Same four-table required-column/nullability checks; prepared nullable parser-version mutation. |
| 006 FK/UQ/check inventories | Same exact composite targets and RESTRICT actions, UQ columns/check names; prepared FK, idempotency UQ and mode-check drops. |
| 006 stored representations | Same persisted generated text representation, TSVECTOR/to_tsvector, unbounded VECTOR and vector-check inventory; prepared generated-expression/type tampering. |
| 006 known runtime flags/grants | Same non-super/non-bypass role prerequisite, CRUD/no extra grants/no ownership inheritance. `resolv_app` is explicitly provisioned as a new-cluster permission qualifier; upgrade test snapshots old grants before/after 008. |
| 006 RLS | Same ENABLE/FORCE and original PUBLIC/ALL tenant expression; exactly one approved restrictive policy added, not ignored. Prepared FORCE/policy mutation and executed pure policy-drift tests. |
| 007 five candidate indexes | Original name/unique/exact-column checks; prepared candidate rename. |
| 007 sidecar columns/FKs/UQs/checks | Same six-table column/nullability inventory and deferred initially-deferred NO ACTION composite integrity; prepared nullable worker-login, UQ and request-FK mutations. |
| 007 partial unique indexes | Same required running/succeeded tenant/job indexes and historical predicate checks; prepared partial-index rename. |
| 007 runtime/grants/constraints | Same SELECT-only recognized-runtime envelope, forced RLS and validated native constraints; prepared UPDATE grant drift. |
| 007 guard metadata | Same enabled trigger inventory, SECURITY INVOKER owner/search_path checks and guard counts; prepared disabled trigger and SECURITY DEFINER mutation. Existing 007 runtime guard tests remain intact. |
| 007 RLS | Original policy preserved; only exact original+restrictive set allowed. Restrictive policy alias deparsing is narrowly normalized; roles/cmd/permissive flag/both predicates checked. |
| 001–005/base/SQLite | Base ordered-ledger/table/column checks remain; historical migration/verifier code unchanged. SQLite 008 emits no security SQL/registry and retains real 006/007 SQLite storage/guard checks; worker capability explicitly rejects SQLite. |

New private definitions additionally verify registry types/PK/UQs/FKs/validated named checks/index, ownership/FORCE policies, exact helper bodies/signatures/owners/search_path/volatility/ACLs, guard events, schema/default privileges and effective allowlists. Original named-check/guard-metadata checks are not full semantic attestation against malicious privileged DDL. Some new check verification is likewise inventory-level; no claim that a schema administrator is an adversary this verifier fully defeats. PostgreSQL reflection/normalization and all real-catalog mutations remain unexecuted gates.

## 5. Actual commands and results

Executed from the isolated checkout using existing frozen interpreter `PY=/home/venkat/projects/D2C-backend-integration/.venv/bin/python`. No dependency/lockfile changes or downloads. Test conftest routes application DB access to temporary SQLite and disables paid calls. The untracked owner diagnostic remains solely in the original checkout and is not included in these test counts.

```bash
$PY -m pytest -q
```

- Before M3-B changes: **913 passed, 21 skipped, 57.65s**.
- Final post-implementation: **940 passed, 78 skipped, 53.17s**. Skips = 21 existing explicit PostgreSQL gates + 57 new gates. Existing datetime deprecation warnings remain (11,370 warnings); no warning-free claim.

```bash
$PY -m pytest tests/platform/test_knowledge_processing_contracts.py tests/platform/test_knowledge_processing_embeddings.py tests/platform/test_knowledge_processing_isolation.py -q
$PY -m pytest tests/platform/test_knowledge_processing_persistence_codec.py tests/platform/test_knowledge_processing_models.py tests/platform/test_knowledge_processing_guards.py tests/platform/test_knowledge_processing_migration.py -q
$PY -m pytest tests/platform/test_knowledge_worker_security.py tests/platform/test_knowledge_worker_security_postgres.py -q
$PY -m pytest tests/platform/test_knowledge_worker_security_postgres.py --collect-only -q
```

- M1: **87 passed, 1.43s**.
- M2: **105 passed, 4.54s**; historical revision assertions preserved.
- M3-B focused: **27 passed, 57 skipped, 2.31s**.
- Prepared PostgreSQL collection: **57 cases**, all collected without DB connections. Collection is not execution or security qualification.
- Python compilation, whitespace, documentation links/fences, 14-table column identifier checks and preservation checks passed.

Portable checks exercised real temporary SQLite fresh/006-populated upgrade through 007/008, replay, injected ledger rollback and two-connection serialization. SQLite execution of 008 is deliberately a security no-op, not PostgreSQL migration execution. Original migrations and developer DB were not applied to or opened by tests.

No PostgreSQL connection, SQL syntax/server execution, independently authenticated M3 worker, HBA rule, rotation concurrency, native registry FK/trigger/helper or PostgreSQL fresh/upgrade gate is reported passed here. Earlier accepted M2 evidence is retained separately, not reused as M3 qualification.

## 6. Local implementation/test commits

| Exact SHA | Scope |
| --- | --- |
| `8b4577dd6444467002abee3137fbd2e4d422ea84` | Security definitions, 008, latest verifier and separate attestation mechanism. |
| `96e4c715417ba97415ee467c7142614ee0fd3489` | Portable tests, prepared PG suite, historical 007 fixture pinning. |
| `869f8ddda5885475fad0f07d72c6b329ce6740b0` | Direct per-login routine/schema privilege verification. |
| `077a717bbaf2329b35f3596ade0bdcf291600899` | Denied large-object catalog capability prerequisite and prepared negative tests. |
| `56b7cc67ac8968df2d552f17cd99b4d93b1a2347` | Exact native tenant-FK denial assertions after revocation (full SHA in synchronization record). |

Documentation/synchronization commits are separately inventoried in the synchronization record. The final report-containing documentation commit is identified by final HEAD in the handoff. Nothing was pushed/merged remotely or deployed.

## 7. Remaining risks and proposed next boundary

- Owner provisioning and PostgreSQL execution are blocking, not waived by portable tests. SQL definitions, role transitions, reflection/deparser differences, catalog routine ACL prerequisites, native isolation/SSI behavior and independently authenticated denial require the prepared gates on the dedicated cluster. Server feedback may require another small reviewed fix.
- Cluster/HBA evidence is trusted and time bounded, not continuous enforcement monitoring. Database ACLs, role memberships, function grants and HBA implement actual denial; operators must preserve them. A privileged administrator can replace the boundary.
- Revocation is snapshot bounded. Existing statements/old snapshots and already read metadata cannot be withdrawn; urgent revocation requires NOLOGIN, committed registry revoke, pool admission stop and operator termination/drain. Mutable client timeouts alone do not constrain a hostile client.
- Pilot credentials/connections/pool/discovery numbers remain provisional, not production capacity defaults. Namespace/role/pool growth, revocation of old LOGIN identities, resource exhaustion and repeated qualification database needs are operational costs. Never reset immutable tombstones to rerun tests.
- Source payloads, `chunks_json`, vectors/BYTEA, canonical payloads/manifests, worker DML and all execution transitions remain unavailable. Runtime authentication-to-tenant binding applies only to the new dedicated reader; the broad shared web SQL login's preexisting GUC trust model is not redesigned.
- Canonical source lifecycle/publication remains authoritative; derived artifacts, ready/unowned rows, original float32 preimages and hash semantics remain unchanged. Purge/lifecycle integration is still mandatory before any production worker.
- No production, hosted database, pooling middleware, remote TLS, Windows/container or real-provider qualification. No worker/session adapter/polling, enqueue/claim/lease/fencing execution, embedding/provider dispatch, accounting, finalization, purge implementation, activation, frontend contract changes, M3-C or M4–M9.

Proposed next steps, each needing owner authorization: (1) review M3-B/provisioning proposal; (2) owner provisions dedicated resources and separately authorizes migration/negative/concurrency gate execution; (3) review actual PostgreSQL evidence and any fixes; (4) only then consider **M3-C read-only bound session/transaction adapter and pool reset/cancellation/identity tests**, with separate acceptance before M4. M3-C is a proposal, not implemented by the prepared B gate suite.

Stop for owner review before provisioning, PostgreSQL execution or next milestone.
