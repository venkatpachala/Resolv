# BE-02.03 M3 worker security boundary: design for owner review

Status: **proposal, documentation only; implementation is not authorized**. Prepared 2026-12-31 against accepted M2 `ee42902c6f418028ace232199e45ed270d14168e`. [M2 owner acceptance](003-m2-acceptance.md) is recorded separately; [original qualification](003-m2-qualification.md) remains unchanged. No database connections, provisioning, migrations or runtime tests were performed for this design.

## 1. Exact roadmap scope and decision

The [approved processing roadmap](003-processing-design.md), section 15, defines M3 as **worker security boundary: bound worker role/policy/lookup design and local provisioning qualification only**. Its gate is independently authenticated PostgreSQL tenant isolation despite forged tenant GUCs, least privilege/helper review and no broad discovery access. M4 introduces job repositories and atomic transitions. M5–M9 own subsequent processing, finalization, lifecycle/purge, providers and rollout work.

This request authorizes the **design portion of M3 only**. A later separately authorized M3 implementation may add the reviewed database boundary, a read-only session adapter and local security qualification. It must not grant graph mutation authority, implement job repositories, claim jobs, renew leases, dispatch providers, enable worker loops or remove any M2 readiness/accounting/immutability guard. Reading synthetic eligible-job metadata is discovery qualification, not scheduling or execution. Public APIs, frontend contracts and current merchant authentication remain unchanged.

Selected design: **one dedicated authenticated database login per tenant/security epoch, a protected login-to-tenant registry, argument-free scope lookup and worker-specific restrictive RLS**. Worker connections never authenticate as the migration owner or shared web runtime, and never switch into those roles. No tenant-switching pool or global queue dispatcher is introduced.

## 2. Evidence reviewed and current mechanism

Repository paths in this document are relative to the repository root unless linked.

| Evidence | Finding relevant to M3 |
| --- | --- |
| [BE-02 ADR](002-knowledge-infrastructure.md), [acceptance](002-acceptance.md), [qualification](002-qualification.md) | Canonical source/history remains authoritative; 006 uses forced tenant-context RLS; worker discovery was deferred. |
| [D0 design](003-processing-design.md), [M1 specification](003-m1-contracts.md), [M1 acceptance](003-m1-acceptance.md), [M2 design](003-m2-schema-design.md) | Tenant authority is outside DTOs; initial architecture selects tenant-bound worker credentials; no global source access or execution authorization from labels/fingerprints. |
| `controlplane/knowledge_processing/{configuration,contracts,protocols,persistence_codec}.py` | Pure immutable contracts, explicit trusted-tenant fingerprint argument, bounded persistence/reconstruction and no identity/DB capability in wire DTOs. |
| `db/knowledge_processing_models.py`, `db/knowledge_processing_guards.py`, `db/migrations_v6.py`, `db/migrations_v7.py` | Exact relational ownership and immutable artifacts; PUBLIC tenant-GUC policies; known web/runtime roles; owner-only graph mutation and unconditional execution/finalization prohibitions. |
| `controlplane/keys.py::authenticate`, `controlplane/http.py` | Bearer digest lookup resolves persisted tenant; owner session resolves canonical account tenant; bearer/session precedence and staff capability checks remain HTTP authority. |
| `identity/security_sessions.py`, `identity/request_auth.py`, `security/principals.py` | Revocable opaque sessions, domain separation and request-local read snapshots; mutable requests resolve persisted authority again. The principal DTO is a verified HTTP snapshot, not a DB credential. |
| `gateway/main.py::_edge_tenant`, `request_context`; `controlplane/tenant_context.py` | Middleware resolves key/owner/customer-session tenant, sets a ContextVar and restores it in finally. ContextVar APIs themselves accept arbitrary internal strings. Body mismatch checks are application authorization, not SQL login binding. |
| `identity/session.py::load_customer_session`, `db/rls.py` | Pre-tenant customer lookup uses another LOCAL GUC and a policy exception. Worker roles must have no customer-session access or inheritance into its credential domain. |
| `db/session.py` | Shared engine/session factory; global ORM `after_begin` hook copies current context into LOCAL `app.tenant_id`. Direct SQLAlchemy Core/raw connections do not automatically receive that ORM hook. PostgreSQL engine pre-pings and rolls back on normal pool return; session statement timeout is initialized on connect. No worker login binding, per-checkout identity assertion or comprehensive role/GUC reset exists. |
| `db/migrations_v4.py`, `db/migrations_v5.py`, `db/models.py` | Security/pre-auth policies intentionally have different authority rules. `tenants` uses `id`, has kill/purge markers and currently is not covered by `db/rls.py` tenant RLS. Worker must not inherit identity/runtime grants. |
| `controlplane/security_controls.py`, `controlplane/purge.py` | Pause updates canonical tenant kill state; purge intent sets kill/purge markers. Current purge is not integrated with 006/007 graphs and removes files before SQL completion. Do not enable workers or invent purge authority here. |
| `tests/platform/test_knowledge_processing_postgres.py`, `test_request_auth.py`, `test_database_timeout.py` | M2 independently authenticates a synthetic shared runtime but deliberately varies its GUC. This qualifies context filtering, not adversarial authenticated tenant binding. Existing tests do not qualify worker pools or session pooler identity preservation. |

### Current strengths and weaknesses

1. **HTTP tenant discovery is credential based.** API keys, owner sessions and customer sessions resolve persisted identities; arbitrary source JSON is not supposed to supply authority. Staff routes still perform role/resource checks. M3 does not label existing HTTP authorization broken merely because the SQL safety net assumes a trusted application process.
2. **GUCs are caller controlled.** A compromised shared SQL client can choose `app.tenant_id`; the current policy has no authenticated-login comparison. Non-superuser/NOBYPASSRLS and missing-context denial are necessary but insufficient. The independently authenticated M2 runtime inherits broad application grants and is unsuitable as a bound worker.
3. **Role membership can expand authority.** SET ROLE changes `current_user`; a SECURITY DEFINER function also changes it. Binding to that value would identify a group/definer instead of the original client. Audit transitive INHERIT/SET/ADMIN memberships, owner membership and default role settings, not only login flags. Existing `venkat -> d2c_test_app` local qualification membership must never be copied to workers.
4. **Pool rollback is incomplete session cleanup.** LOCAL GUC changes normally end at transaction completion; committed session-level GUCs, role/search_path changes and some session objects need stronger reset or connection discard. `pool_pre_ping` tests liveness, not tenant authority. Sharing a physical connection across two authenticated login identities is rejected.
5. **Context lifetime and transaction lifetime differ.** Changing a ContextVar after an ORM transaction begins does not rebind that transaction. Long-lived sessions, lazy loading, threads/async tasks, nested transactions and exception paths can retain stale scope. No Session/Connection or authenticated snapshot may cross a tenant boundary or be shared concurrently.
6. **Snapshot isolation limits revocation.** A binding checked in an MVCC snapshot can remain visible to an in-flight statement, or to a long repeatable-read transaction. Client-settable timeouts are cooperative limits, not protection against a malicious login. Immediate revocation requires operator-controlled connection termination, not only updating a registry row.
7. **Policies and grants differ by table.** Existing permissive policies combine by OR. Adding a permissive worker policy alone does not restrict the PUBLIC tenant policy. RLS also does not secure TRUNCATE, REFERENCES or privileged functions. Views, definer functions, column grants, default privileges and PUBLIC ACLs must be audited alongside tables.

## 3. Threat model and explicit limits

Protected assets: all other tenants' source bytes, normalized/derived text, job/config metadata, vector evidence, credentials and publication history; immutable accepted M1/M2 semantics; integrity of tenant binding and migration authority.

Adversaries: a hostile document/adapter; a compromised one-tenant worker process with arbitrary SQL under its own login; a leaked worker credential; a stale/revoked worker or pooled connection; a caller supplying another tenant/source/job ID; accidental provisioning/policy/grant drift. Two malicious workers for the same tenant are inside the same tenant trust boundary; later fences address stale cooperative writers, not secrecy between processes sharing that tenant's credential.

Trusted components: PostgreSQL authentication/server, controlled schema/provisioning administrators, the narrow binding helper and reviewed ACL verifier. A superuser/BYPASSRLS or compromised schema administrator is outside the RLS threat boundary. SQL injection in the broad shared web runtime is not fixed by this worker-only design. M3 cannot retract already read source data, prevent all resource exhaustion, establish real embedding quality or provide instantaneous revocation without administrative session termination. Catalog role names are not promised secret.

## 4. HLD and authority flow

```mermaid
flowchart TD
    O[Explicit operator provisioning] --> B[Private login-to-tenant registry]
    O --> L[Dedicated one-tenant DB login]
    L --> P[Pool dedicated to login and credential epoch]
    P --> S[READ COMMITTED read-only transaction]
    S --> H[Argument-free authenticated scope helper]
    B --> H
    T[Canonical tenant kill and purge state] --> H
    H --> G[LOCAL tenant context and identity equality checks]
    G --> R[Existing context RLS AND restrictive worker binding RLS]
    R --> D[Bounded source and owned-graph metadata reads]
    D --> X[Close transaction and reset or discard connection]
```

HTTP owner authorization may authorize a future enqueue request; it does not mint a worker login, rewrite a registry entry or issue a database tenant capability. An operator launcher selects one preprovisioned credential from a trusted secret reference. Registry resolution, not launch arguments/JSON/GUCs, determines its tenant. At M3 there is no automatic launcher, credential broker, polling loop or cross-tenant dispatcher.

## 5. LLD: roles, binding and helper

### Role separation

Proposed names are placeholders requiring collision checks before provisioning:

- `resolv_knowledge_reader`: NOLOGIN permission group; no superuser, BYPASSRLS, CREATEDB, CREATEROLE or replication. No membership in existing web/runtime/migration/identity/purge roles.
- Dedicated tenant login: same restrictive flags; operator-generated non-sensitive role name; inherits only the reader group via **INHERIT TRUE, SET FALSE, ADMIN FALSE** on PostgreSQL 18. No direct object ownership or DML grants, and no transitive path to another tenant login or trusted role. Role flags alone do not prove this graph is safe.
- `resolv_knowledge_security_owner`: separate NOLOGIN owner of private registry/schema; trusted provisioning authority only, not a worker membership. Existing migration authority needs only an explicitly reviewed ability to create/transfer these objects.
- `resolv_knowledge_binding_reader`: separate NOLOGIN owner of scope helper; SELECT-only access to registry and only `id`, `killed_at`, `purge_requested_at` on canonical `public.tenants`. It owns no source/artifact tables, has no write/bypass/role-management authority and cannot be SET ROLE'd into by workers or ordinary application roles.
- Existing web runtime roles retain their current grants/policies. `resolv_be02_m2_runtime` remains a historical test identity; it is neither converted nor reused as a bound worker.

Do not put secrets or tenant authority in role names, `application_name`, credential-domain DTO fields, environment-supplied tenant strings or PostgreSQL startup GUCs. An approved secret reference stays outside untrusted processing contracts. Database authentication is mandatory; remote production TLS uses verified server identity. M3's proposed initial connection mode is direct PostgreSQL only, including direct TCP qualification.

### Proposed protected registry

Private schema: `knowledge_security`. Table: `worker_bindings` (new security metadata, not a new source store).

| Column | Proposed type and constraints |
| --- | --- |
| login_oid | OID PRIMARY KEY; actual login role OID captured from `pg_catalog.pg_roles` during operator provisioning. |
| login_name | NAME UNIQUE NOT NULL; must match that OID's current exact role name and approved generated-name profile. |
| tenant_id | VARCHAR(64) NOT NULL; FK to `public.tenants(id)`, NO ACTION on delete/update. New bindings require a real canonical tenant account; no backfill of legacy missing accounts. |
| binding_generation | BIGINT NOT NULL CHECK > 0; fixed at creation for this principal. |
| state | VARCHAR(16), CHECK IN (`active`,`revoked`), NOT NULL. |
| created_at | TIMESTAMP WITHOUT TIME ZONE NOT NULL, explicit UTC server clock. |
| revoked_at | Same timestamp NULL; present iff revoked and >= created_at. |
| provisioned_by, revoked_by | Bounded non-secret operator audit references; revoked_by NULL iff active. |
| reason_code | Bounded allowlisted operational reason; no arbitrary exception/source text. |

Identity/tenant/generation fields are immutable; only active -> revoked is allowed, with terminal revocation metadata. No unrevoking or in-place tenant reassignment. Rotation creates a new login/OID/binding, then revokes the previous one. OID plus exact name prevents casual name-reuse or rename adoption; future restore/OID reuse is not a portable identity guarantee, so restores require NOLOGIN/quarantine and explicit requalification/reprovisioning, never automatic adoption of restored bindings.

Registry is empty on migration; no historical attempt/run ownership is fabricated. No automatic scan of all tenants. Registry table is not in public; PUBLIC and workers have no direct table privileges. ENABLE/FORCE RLS: security owner has an explicit administrative policy; binding-reader SELECT policy filters to the original `session_user` OID/name, with active state. Owner policy permits operator-controlled provisioning/revocation, not arbitrary runtime CRUD. No cascading tenant deletion; future purge must explicitly handle bindings before removing tenant accounts.

### Scope helper contract

Proposed `knowledge_security.worker_scope_v1()` takes **no arguments**, returns at most one `(tenant_id, login_oid, binding_generation)` tuple. It returns no row if binding/tenant eligibility is absent, revoked or inconsistent. It discloses no other login's bindings and cannot insert/update anything.

SECURITY DEFINER is justified only to read otherwise inaccessible registry/lifecycle columns. Dedicated binding-reader owner; static SQL; fully qualified table/catalog references; fixed `search_path=pg_catalog,pg_temp`; trusted built-in functions/operators/types; no dynamic SQL, overloaded user functions, tenant/role arguments or GUC-based authority. PUBLIC EXECUTE is revoked in the creation transaction, with EXECUTE only to the reader group. Workers receive schema USAGE only on `public` and `knowledge_security`, never CREATE or direct registry table access. It is STABLE for statement-snapshot consistency, never IMMUTABLE or LEAKPROOF, and initially PARALLEL UNSAFE pending review. `session_user` identifies the authenticated client; `current_user` inside this helper identifies its owner and is not an identity source. Function source/signature/owner/ACL/security/search_path are acceptance evidence.

The helper joins the caller's OID/name to `pg_roles`, requires an approved login/membership shape and active binding, then checks that exact bound canonical tenant exists with `killed_at IS NULL` and `purge_requested_at IS NULL`. No worker SELECT on `tenants`, owner accounts, security sessions or tenant-pauses is needed. Column-only SELECT for the definer must be re-reviewed if RLS is later added to `tenants`; helpers must fail closed under that drift. This avoids introducing global RLS on a pre-auth lookup table and breaking existing API-key discovery. Absence/denial yields one safe authorization failure, not a binding enumeration oracle.

The helper must not recursively read a worker-protected table. Registry RLS uses only catalogs/session identity; tenant status lookup currently has no RLS/helper recursion. Verify that architecture explicitly. A helper seeing no row must not fall back to `current_setting('app.tenant_id')` or a caller tenant hint.

## 6. Database policies and exact operation envelope

Retain existing PUBLIC tenant-context policies and their expressions. Add one **AS RESTRICTIVE, FOR ALL, TO resolv_knowledge_reader** policy to every existing source/derived relation on which workers receive any column privilege. Both USING and WITH CHECK require the row's `tenant_id` to equal the helper's bound tenant and a nonempty transaction-local tenant GUC equal to that tenant. A missing helper result or context evaluates false. All 14 relations already have ENABLE/FORCE RLS and an applicable PUBLIC permissive policy; the new restrictive policy supplies the missing authenticated bound. Verify this premise per relation. Do not add worker grants to a new relation until both its permissive and restrictive policy composition are reviewed. Restrictive policies alone do not supply positive access.

Protected relations: canonical `knowledge_documents`, `knowledge_versions`, `knowledge_snapshots`, `knowledge_contents`; 006 `knowledge_processing_jobs`, `knowledge_index_runs`, `knowledge_chunks`, `knowledge_embeddings`; all six 007 sidecars. Worker raw reads can inspect only their tenant, including retained historical artifacts where columns are granted. Discovery additionally joins request/state ownership, excludes unowned 006 jobs and checks due/expired metadata; it cannot adopt or modify old rows.

Proposed column-grant envelope (all keys below include the relevant ID and tenant/source/run association columns):

| Object | M3 bound worker | Shared web runtime | Helper owner | Schema/provisioning authority |
| --- | --- | --- | --- | --- |
| Canonical documents/versions/snapshots | SELECT identity, source type/digest, status, revision/active-pointer metadata only | Existing permissions unchanged | None | Existing controlled scope |
| Canonical contents | SELECT ID/tenant, retained PDF bytes, source hash, `chunks_json` for tenant-isolation qualification; reconstructed input still rejected by M1 | Existing permissions unchanged | None | Existing controlled scope |
| 006 jobs/runs/chunks | SELECT identity, scheduling/state/configuration/hash/count metadata; exclude chunk `text_content`, provenance and search representation initially | Existing grants plus M2 guards unchanged | None | Existing controlled schema fixtures |
| 006 embeddings | SELECT identity/model/dimension/timestamp metadata; **no embedding vector column** | Existing grants plus M2 guards unchanged | None | Existing controlled schema fixtures |
| 007 requests/job_state/attempts/builds/reservations | SELECT explicit metadata/configuration/canonical request-policy fields; **no chunk/embedding manifest text or normalized artifact descriptor** on builds initially | Existing SELECT-only grants unchanged | None | Existing controlled schema fixtures |
| 007 binary artifacts | SELECT IDs/config/dimension/input/stored hash/readback-status metadata; **no `float32_le` column** | Existing SELECT-only grants unchanged | None | Existing controlled schema fixtures |
| `tenants` | None | Existing permissions unchanged | SELECT only ID/kill/purge columns | Existing controlled scope |
| Private registry | None | None | SELECT only own caller binding through helper/RLS | Explicit provision/revoke only |
| Scope helper | EXECUTE argument-free | None | Owner, read only | Controlled installation/verification |
| Identity/API keys/customer sessions/commerce/financial/evidence/audit tables | None | Existing permissions unchanged | None | Outside M3 worker scope |
| DML on all source/derived objects; locks needing UPDATE; sequences; TRUNCATE/REFERENCES/TRIGGER; DDL | **Denied** | Existing permissions/guards unchanged | **Denied** | No new data authority from this design |

Implementation must expand these semantic column groups into an exact checked-in column allowlist against current models; review every column, grant no table-wide SELECT shortcut and fail on unknown column grants. Queries select those columns explicitly rather than ORM `SELECT *`. RLS may reference tenant columns without granting unrelated payload columns. Read access to canonical source bytes is intentional: it qualifies the future worker trust boundary, not parsing or provider dispatch. If owner wants metadata-only initial qualification, remove those payload columns and defer their isolation gate; do not silently broaden later.

No grant to PUBLIC, no membership in the broad application role, no schema CREATE/object ownership/database CREATE/role management/replication/server-file/program/monitoring capability. Audit effective privileges including PUBLIC/default grants, views/materialized views/foreign tables and callable SECURITY DEFINER routines. Database TEMP/CONNECT can be inherited through PUBLIC in an existing cluster: M3 does not silently revoke shared defaults. Accept TEMP only with fully qualified trusted helper objects and negative shadowing tests; access to any unrelated database or powerful public routine is an explicit deployment blocker requiring separately reviewed operator remediation. Source SELECT permits data disclosure within the assigned tenant; log/source-content retention and secret transport remain operational responsibilities.

## 7. Session, transaction and service contracts

Proposed interfaces are internal designs, not executable additions or new M1 DTO fields:

```text
WorkerDatabaseConfig(secret_ref, expected_login, expected_database, credential_epoch,
                     explicit_pool_limits, deadlines)  # trusted launcher only
BoundWorkerPrincipal(login_oid, session_user, tenant_id, binding_generation, credential_epoch)
WorkerAuthority.open(config) -> BoundWorkerDatabase
BoundWorkerDatabase.read_transaction() -> ReadOnlyBoundTransaction
ReadOnlyBoundTransaction.principal -> transaction-local verified principal
ReadOnlyBoundTransaction.discover_metadata(limit, after_cursor) -> CandidateMetadata[]
ReadOnlyBoundTransaction.read_source_for_qualification(source_version_id) -> bounded source evidence
WorkerAuthority.verify_security_metadata() -> safe drift report or fail closed
```

No `tenant_id` argument to open/lookup/read APIs grants authority. An optional expected-tenant hint from trusted operator config is equality-only and never overrides resolution. A principal is nonserializable internal state, not a reusable bearer capability or constructor-based trust boundary. Each new transaction resolves authority again. M1 DTO/fingerprint/manifest and binary semantics remain unchanged; source IDs are always resolved under the verified principal and composite source identity.

Transaction sequence for future read-only qualification:

1. Obtain a connection from the pool keyed by server/database/authenticated login/credential epoch. Never change credentials or SET ROLE on an existing connection. Assert configured database/server identity and `session_user=current_user=expected_login` outside helper execution. Verify role/membership/ACL metadata at admission; repeat identity checks on checkout.
2. Start explicit **READ COMMITTED, READ ONLY** transaction before application reads. Resolve argument-free scope; no row means rollback/deny. Set `app.tenant_id` with transaction-local parameterized binding; set local statement/lock deadlines and check expected identity. Do not accept ambient ContextVar authority.
3. Resolve scope again and require equality of login/tenant/generation; if an administrative change races these checks, later restrictive RLS still filters. Missing context/source returns no data; safe errors do not distinguish another tenant's existence. Fully qualify every query. Do not hold transactions over parsing/network calls or yield active sessions to arbitrary adapters.
4. Read bounded candidate IDs/metadata using tenant/request/state ownership joins and explicit fields. Provisional page limit 100 with stable `(available_at,id)` cursor; this is a test setting, not production performance qualification. `FOR UPDATE`, SKIP LOCKED claiming, retries, cancellation and attempt writes remain M4. Two readers may observe the same candidate; discovery does not confer ownership.
5. End transaction before returning any DTO/result. On exception/cancel/disconnect, rollback and close; uncertain reset means invalidate/discard the physical connection. No retry may reuse a transaction-local principal or stale Session. No SQL handle is returned to processing protocols.

The existing global ORM `after_begin` listener copies ambient tenant context. Proposed M3 qualification adapter uses **Core connections on the existing reviewed engine builder**, with its own bound transaction wrapper, so no competing global ORM hook is added. Identity-safe reset/checkout handlers are attached only to worker engines. Future ORM adoption must separately reconcile the global listener and prove no overwrite; existing web/agent/workflow session hooks remain unchanged.

Initial direct connections may use NullPool for a small security reference test and a dedicated bounded QueuePool for pool-lifecycle qualification. Reset must rollback, clear role/session authorization to the original authenticated identity, clear tenant/customer/identity GUCs and session settings/temporary state, and restore reviewed connection deadlines. A full `DISCARD ALL` reset outside a transaction is one candidate, but prepared statements/listeners/driver behavior must be qualified; it must not run inside a transaction or silently skip errors. Checkout verifies the resulting state before work; reset failure discards. One login per pool makes arbitrary GUC residue unable to widen tenant access even if cleanup fails, but fail-closed hygiene remains required.

`DB_CONNECTION_MODE=session` support in the general builder is not worker-pooler qualification. M3 initially rejects both transaction/statement pooling and external session pooling. A later pooler gate must demonstrate that PostgreSQL `session_user` is the real worker login (not a forced shared server user), backend identity persists for the lease, reconnect/reset is correct and sessions cannot cross logins. No proxy assertion/header substitutes for PostgreSQL authenticated identity in this model.

## 8. State invariants, revocation and crash sequences

| Invariant | Enforcement / boundary |
| --- | --- |
| One login binding names exactly one tenant; identity/generation never reassigned | Registry PK/UQ/FK and immutable/revoke-only guards; operator provisioning validates actual role OID/name and membership. |
| Every visible worker row matches authenticated tenant AND current context | Restrictive policies plus existing permissive policies, helper and grants; forged GUC alone cannot authorize. |
| Missing/revoked/misprovisioned binding or killed/purging/missing tenant denies | Helper and next-statement RLS under READ COMMITTED; existing statement snapshot limitation below. |
| No processing graph transition or evidence mutation occurs | No worker DML grants plus unchanged 007 owner/readiness guards, SQL constraints and immutable preimages. |
| No authority cached across transactions/logins/rotations | Dedicated pools, checkout assertions, per-transaction resolution; no shared Session or ContextVar authority. |
| Discovery grants no execution lease | Read-only metadata only; M4 owns atomic claim/fencing/budgets and current-attempt service invariants. |

Provisioning sequence (future owner action only): create roles/login initially NOLOGIN; audit effective role/ACL graph; insert active binding with tenant existence/status checked; validate helper/policy metadata; set credential through approved secret delivery; enable LOGIN last; independently authenticate and qualify both positive and forged-context cases. Partial provisioning remains inaccessible. Do not run CREATE ROLE from application code, auto-create a missing tenant or use passwords in commands/docs/commits.

Rotation: provision a new login/binding/pool; qualify it; stop admitting old work; revoke old binding and disable old LOGIN; dispose old pools and terminate old backend sessions under explicit operator authority. Old/new logins are separate, each permanently bound to the same authorized tenant. Reassignment to another tenant requires another identity, not an UPDATE.

Revocation without termination takes effect for subsequent fresh statement snapshots; a STABLE helper and prepared statements must not cache it across statements. An already running statement can finish using its earlier snapshot. Repeatable-read/serializable snapshots or a hostile client extending its transaction cannot be bounded by mutable client timeouts. For an urgent barrier, operator disables LOGIN, commits revocation, stops connection admission, terminates/cancels all matching backend sessions and verifies none remain; do not report completion while older sessions can run. Worker roles get no `pg_signal_backend` or broad activity visibility. This is a separate operational action, not a hidden M3 application feature.

A pool checkout after revocation fails; a crash returns no authority and the next process must authenticate afresh. Helper errors, serialization/deadlock/reset failures roll back/deny; no fallback to migration/web credentials or unbound discovery. Reconnect under wrong server user is an authorization error. Long reads/overlarge results use bounded adapter admission and deadlines for cooperative processes; server/operator connection/resource limits are required for hostile-client exhaustion protection.

No lifecycle service changes occur in M3. The helper conservatively denies reads when canonical kill/purge markers are visible; it does not implement a linearizable write barrier. Future M4/M7 must coordinate tenant lifecycle, binding revocation, current job fence and writes under compatible locking/transaction boundaries. Read-only M3 supplies no FOR SHARE/UPDATE lock capability. Any later privileged lock/mutation helper needs another security review; do not expand the read helper.

## 9. Immutable artifacts and future purge authority

All accepted requests/config/manifests, original source bytes/history/pointers, float32 preimages/hashes and unowned 006 rows stay unchanged. Workers may not adopt legacy rows, set verified read-back markers, complete builds, mark jobs/attempts succeeded or make runs ready. A passing read-only security test does not enable those transitions.

Purge remains an M7/rollout prerequisite. Future purge must revoke bindings, stop/terminate affected sessions as required, fence job work, safely remove the full deferred ownership graph and handle registry FK retention before tenant deletion. Registry audit references contain no source text/credentials; whether to retain a minimal revoked principal tombstone requires a retention decision. No CASCADE deletion, generic purge GUC, broad DELETE grant, definer mutation function or disabling guard is added in M3. Existing `run_purge()` is not retroactively claimed compatible with the new registry/artifact graph.

## 10. Proposed migration and verification requirements

Candidate revision **008**, name `008_knowledge_worker_security`, is conditional on another origin/registry check immediately before implementation. No migration is created/executed by this design. Preserve files 001–007, all their ledger entries and existing source/derived records.

An authorized additive transactional migration would create the private registry/helper, its guards/RLS/ACLs, explicit worker column grants and 14 restrictive policies. Required NOLOGIN roles must be explicitly operator-provisioned beforehand; migration preflight rejects wrong flags/owners/memberships rather than silently altering cluster identities. No login/password/tenant binding is automatically created or stored in a migration. Worker principals are provisioned separately only for authorized synthetic tenants in a new dedicated qualification database. Existing lab/schema-test/M2 databases must not be reused or altered without new owner authorization.

Important verifier compatibility issue: `verify_knowledge_infrastructure()` in migration 006 and `verify_processing_ownership()` in 007 currently require **exactly one policy** per derived table. Adding restrictive policies would make current latest-schema verification fail. Do not edit those historical files or disable verification. Extend the forward verifier dispatch in `db/migrate.py`: historical target revisions retain their original verifier paths; latest 008 uses a new version-aware verifier that covers the complete 006/007 storage/constraints/grants/guards plus exact old permissive and new restrictive policy metadata and all 008 objects. Preserve every old invariant; no broad exemption such as accepting arbitrary extra policies. Shared structural extraction/copying requires a complete regression matrix before approval. This is an implementation risk and owner-review decision, not work performed here.

Verify effective per-column grants, all relevant inherited/default/PUBLIC privileges, role graph, function owner/body/signature/search_path/volatility, no unexpected overload/definer routine, full policy composition and FORCE flags. Named-check/trigger existence alone is not privileged-DDL attestation. Reject drift at worker admission; shared web startup must understand the selected latest schema without gaining helper or worker privileges. No global `apply_tenant_rls()` policy rewrite should erase worker restrictions; test maintenance/replay paths explicitly.

PostgreSQL DDL uses the existing transaction advisory migration lock and ledger; injected failure must roll back policy/helper/ACL/table changes together. Cluster role provisioning is separately reviewed and not represented as transactional database migration evidence. No downgrade/reset/drop path is automatic. SQLite may store equivalent security metadata only if needed for portable pure tests, but worker authentication/RLS/helper execution is **unsupported and fails closed** on SQLite; it must not emulate a bound worker with a tenant string.

## 11. Alternatives and trade-offs

| Alternative | Assessment |
| --- | --- |
| Shared runtime login plus tenant GUC only | Rejected for worker isolation: arbitrary SQL can select another tenant; repeats M2 limitation. |
| Shared login SET ROLE to per-tenant groups | Rejected initially: shared session_user remains broad, role switch/reset hazards and membership can select another role. |
| Per-tenant login plus protected binding and restrictive RLS | Selected: straightforward independently authenticated denial; operational cost is roles/credentials/pools per tenant/epoch. |
| Global SECURITY DEFINER dispatcher issuing bounded job capabilities | Deferred: could scale discovery but greatly expands privileged service/transaction/fencing design. No broad tenant scan/source access fallback. |
| Signed capability in a GUC | Deferred: requires separate issuer, verification/replay/expiry/revocation design; a plain caller field is not a capability. No custom cryptographic design is proposed. |
| Separate database per tenant | Stronger isolation but major migration/operations change outside approved shared-storage scope. |
| Replace all web RLS/authentication | Outside M3; breaks pre-auth lookup contracts and is unnecessary to qualify the isolated worker boundary. |

Residual costs: registry/helper security complexity; temporary source payload read access within the one bound tenant; role count/pool connection growth; source/config side channels through authorized results; snapshots during revocation; need for a new full latest-schema verifier. Per-tenant process count, pool size and timeouts are provisional local settings, not production-qualified defaults.

## 12. Negative, integration and concurrency acceptance plan

No tests below were executed for this design. Qualification must use a newly owner-provisioned disposable PostgreSQL database and **two separate tenant-bound TCP logins**, plus unbound/revoked/wrong-membership negative principals. Operator/migration setup is distinct from authenticated runtime tests; SET ROLE can supplement but never replace them. Seed original/owned/unowned/ready synthetic rows through controlled owner fixtures while preserving M2 prohibition guards.

| Gate | Required cases and expected evidence |
| --- | --- |
| Authenticated identity | `session_user=current_user` equals each actual login; distinct OIDs; no SET ROLE/SESSION AUTHORIZATION into another login, reader helper owner, security owner, migration/web/identity/purge/monitor roles. Test direct/transitive SET and INHERIT/ADMIN paths and default role settings. |
| Binding admission | Unbound/revoked/renamed/dropped-and-recreated login, wrong OID/name/generation, duplicate tenant assignment, absent/reserved tenant, wrong flags/membership all deny. Revoke-only/immutable registry constraints; no worker registry enumeration or mutation. |
| Forged context | Missing/empty/other-tenant/session-level LOCAL and non-LOCAL GUCs; body/source/request metadata tenant hints; auth-cleanup/customer-session GUCs; RESET/SET ROLE NONE and row_security settings. Every granted relation and explicit join/subquery/CTE/query path returns only bound tenant or denial; guessed other-tenant IDs do not reveal existence. |
| Privilege matrix | Per-column allowlist verified; SELECT * fails where restricted; vector/BYTEA/manifest/chunk payload columns not granted; source reads return only bound tenant. Deny all DML including COPY FROM, INSERT RETURNING, UPSERT, TRUNCATE, FK/trigger/DDL, sequences, locks requiring UPDATE, extension/role creation and server-file/program functions. COPY/exports of permitted columns cannot widen row access. |
| Policy composition | Existing PUBLIC permissive policy plus worker restrictive AND policy on all 14 relations; worker with another applicable permissive policy still cannot widen tenant. No helper recursion; no UPDATE/DELETE leakage from missing WITH CHECK. Existing web/identity policies still operate identically for authorized roles. |
| Helper abuse | Argument spoofing/overload/dynamic function selection absent; PUBLIC/app cannot EXECUTE. Malicious search_path/temp tables/functions/operators do not shadow qualified objects; function owner has no DML or source access. SECURITY DEFINER observes original session_user, not definer/current_role. |
| Pool isolation | Reuse same login pool across transactions with poisoned session GUCs/search_path/role attempt, successful commit, rollback, exception, cancellation, timeout, disconnect/reconnect and reset failure. Verify no context/customer identity residue. Wrong-login checkout discards; pools are never shared across tenants/epochs; fork/thread/task reuse of active connection is rejected. |
| Transaction races | Barriers on two real connections: discover vs revoke; source read vs tenant kill/purge intent; rotation vs checkout; helper lookup vs role change. Current statement may finish, next READ COMMITTED statement denies; REPEATABLE READ negative test demonstrates stale snapshot and operator termination barrier. No claim of instantaneous SQL-only revocation. |
| Prepared statements | Execute prepared scope/read query, revoke binding/kill tenant on another connection, execute again under READ COMMITTED: no stale cached authority. No IMMUTABLE function caching or persistent application principal cache. |
| Ownership/legacy | Read-only discovery excludes unowned 006 jobs; exact 007 joins preserve source/config graph. No adoption, attempt creation, counters, dispatch/readback verification, complete/ready/succeeded transition or source/pointer mutation even with forged authority values. Preserve legacy ready rows/preimages/hashes. |
| Migration | New database fresh install and populated-007 upgrade; snapshot legacy records before/after; injected rollback; replay; two-connection serialized migration; denied prerequisites leave ledger/data intact. All old guards and exact historical verifier tests remain valid. |
| Drift | Drop/relax policy, grant extra column or PUBLIC privilege, add role membership/unsafe helper overload, alter helper owner/search_path/body, disable FORCE or introduce a pooler forced user: verifier/admission rejects; no bypass flags. |
| Regression | Original 87 M1, 105 M2 tests, all repeatable PostgreSQL cases on appropriate fresh fixtures; full Python plus auth/owner/session/tenant/source lifecycle tests; no frontend contract change. Separate tests confirm pure package still imports/runs offline. Historical existing DB gates stay untouched unless explicitly authorized. |

Record exact roles/current_user/session_user, versions, policy/ACL metadata, commands, independent-login outcomes, barrier sequences, original-row hashes and negative results. Keep passwords, raw credential material, source text and endpoint DSNs out of tracked evidence. Fixture teardown rolls back where safe; no existing database is dropped/recreated or silently reset. A test-only worker subprocess must perform bounded reads and exit, never start a scheduling loop. Real providers remain disabled.

## 13. Origin review and synchronization requirements

Fetched origin during this design. `origin/main` is **`825ad7d7ac4418d459e9f3c94b7c8bebc5dbc860`**. Branch is **9 commits ahead / 24 commits behind**, relative to shared base `b3983b0`. Across 22 fetched origin refs, no migration 006/007/008 file was found; local accepted 006/007 remain unpublished. Proposed 008 is available only at this observation and is not reserved.

Compared with that shared base, main changes 26 files, primarily inbox/widget/setup flows and tests. Relevant overlapping security review: `security/principals.py` now preserves the `/app/brand?setup=1` return target, paired with `gateway/owner_ui.py`; signup verification redirects and onboarding/session-return tests also changed. These do not supply database worker binding or change database migrations, but they affect auth regression expectations. No merge/rebase/cherry-pick was performed.

Before implementation/integration: refetch all relevant refs; compare migration registries and grant/auth/session/purge code, not only filenames; re-evaluate 008 availability. Agree an explicit synchronization step with owner, retaining every accepted local commit and immutable migration/data evidence. Qualify the exact resulting integration head, including upstream auth/session-return/registration tests and unchanged API contracts. Current local full-regression evidence does not certify origin's newer combined tree. Do not silently rewrite accepted local history, renumber applied migrations or infer permission to synchronize from this document.

## 14. Proposed implementation inventory and sequential gates

All paths are proposals only; no implementation is included in this request.

| Proposed file | Responsibility |
| --- | --- |
| `db/knowledge_worker_security.py` | Static role/object/column allowlists, helper/policy definitions and privilege verification rules; no secret provisioning. |
| `db/migrations_v8.py` (conditional) | Private registry/helper/restrictive policy and column-grant migration, existing data/guards preserved. |
| `db/knowledge_worker_verification.py` | Latest-schema full structural/security verification, with explicit legacy 006/007 invariants. |
| `db/migrate.py` | Version-aware verifier dispatch/registry only; historical migration files unchanged. |
| `controlplane/knowledge_processing/worker_security.py` | Bound principal and read-only transaction adapter outside pure package import path; no repository/worker loop. |
| `db/knowledge_worker_session.py` | Dedicated worker engine checkout/reset/admission hooks using existing engine builder; no modification of global web ORM authority behavior. |
| `tests/platform/test_knowledge_worker_security.py` | Static allowlist/config/pool fail-closed behavior; no claim of SQLite security. |
| `tests/platform/test_knowledge_worker_security_postgres.py` | Guarded fresh/007 upgrade, separate-login denial, helper/ACL/pool/concurrency qualification. |
| `docs/backend-integration/be-02/003-m3-qualification.md` | Actual evidence only after implementation; operator provisioning/rotation runbook with no credential values. |

Suggested later checkpoints: **M3-A** approve threat model, exact columns/private helper and role/provisioning plan; **M3-B** separately authorize additive schema/metadata verification on a new disposable database; **M3-C** qualify independent-login RLS and read-only session reset, negative/concurrency matrix and full regression; **M3-D** owner security acceptance. Each gate is reviewable; none permits M4 or enables processing. New disposable database/logins require explicit owner provisioning; do not use the lab, schema_test, M2 databases or existing synthetic runtime as substitutes.

Owner decisions requested by this document: accept per-tenant direct logins and read-only initial grant envelope (including tenant-local source-read qualification); approve protected OID/name registry/helper owner separation; approve forward version-aware verification without editing 006/007; accept snapshot-bounded revocation plus explicit operator termination barrier; resolve provisioning/retention/pool resource limits before implementation. External session pooling remains deferred.

## 15. Documentation evidence and references

This pass creates only this proposal and the separate M2 acceptance record. It performs source/ref inspection and document consistency/preservation checks, not new authentication/database qualification. Existing test timings in the acceptance record are owner-reported; original M2 results remain original evidence. Existing databases were not connected to or modified, and all preexisting tracked files, historical migrations, developer database and diagnostic fingerprints are preserved.

PostgreSQL rules informing this proposal were checked against [PostgreSQL 18 row security](https://www.postgresql.org/docs/18/ddl-rowsecurity.html) (policy composition, role applicability and privileged bypass), [SET ROLE](https://www.postgresql.org/docs/18/sql-set-role.html) (session/current identity and membership options) and [CREATE FUNCTION](https://www.postgresql.org/docs/18/sql-createfunction.html) (definer security and safe search_path). [SQLAlchemy 2.0 pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html) distinguishes ordinary rollback-on-return from broader session reset. These references support design choices, not a claim that the proposed implementation has passed qualification.

Stop for owner review. No M3 implementation, migration execution, role provisioning, providers, worker enablement, frontend changes, push, merge or deployment has occurred.
