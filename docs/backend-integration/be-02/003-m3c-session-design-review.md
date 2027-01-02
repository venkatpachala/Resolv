# BE-02.03 M3-C — connection and session-management design review

Status: **C0 architecture approved with owner decisions; C1 pure contracts only
authorized**. See the [controlling C0/C1 decision record](003-m3c-c0-decisions.md).
C2–C4 remain unimplemented and unauthorized. The design body below is the
reviewed proposal; future-tense authorization requests are historical, subject
to that separate decision record.
Presented for detailed owner review on 2027-01-01 against accepted M3-B
implementation `3140a5f73f292be0f3b2402e6f0846386d835468`.
[M3-B owner acceptance](003-m3b-owner-acceptance.md) and final-state verification
are complete. C0 approval and the C1-only authorization are separately recorded;
later implementation checkpoints remain pending decisions. This proposal does not amend accepted M1/M2
contracts or implement M4–M9.

## 1. Scope and relationship to the approved roadmap

The original [M3 design](003-m3-worker-security-design.md) and
[M3-A decisions](003-m3a-decisions.md) place direct authenticated worker sessions,
read-only transaction admission, reset/discard, cancellation and connection
isolation in M3-C. M3-B has qualified the local database security boundary and
credential lifecycle; its test engines and operator certification hooks are not
a production connection/session manager.

Propose implementing only that adapter, after separate approval. Keep metadata
reads bounded and restricted to the existing 14-table projection. No worker loop,
scheduler, source materialization, enqueue, claim, lease, fencing execution,
provider call, embedding, accounting, finalization, purge or serving activation.
The existing web/agent ORM session hooks and frontend/API contracts are unchanged.

The M3-B closure's exact CHECK-expression/index-definition drift and legacy WITH
CHECK follow-ups remain visible. Owner security review must decide their priority
before M3-C implementation; this design does not silently repair them.

## 2. HLD and authority boundaries

```mermaid
flowchart TD
    A[Operator-reviewed trusted worker target] --> B[Secret resolver outside processing DTOs]
    B --> C[Engine dedicated to one login and credential epoch]
    C --> D[Checkout identity and clean-session checks]
    D --> E[READ COMMITTED READ ONLY transaction]
    E --> F[Argument-free scope helper]
    F --> G[Trusted tenant equality and transaction-local GUC]
    G --> H[Bounded metadata projection under restrictive RLS]
    H --> I[Detached immutable result]
    I --> J[Rollback and reset or physical discard]
    J --> C
```

Trusted endpoint configuration is resolved by operator/backend authority, not
source text, a processing request, URL parameter, arbitrary tenant ID or ambient
ContextVar. One credential identity is permanently bound to one tenant/home DB;
rotation creates another login/epoch and another engine. No pool can be rekeyed
to a different login, tenant or generation.

Workers retain no administrative catalog, role-switch, signaling or source-payload
rights. The private helper remains the only allowed application routine. Read
authority is derived from authenticated session identity plus the protected
registry on each transaction/statement snapshot, never cached as a bearer token.

Operator cluster/HBA attestation is a provisioning/qualification boundary. Do not
put postgres credentials or per-query admin callbacks in worker runtime code.
The local pilot trusts the configured local endpoint. Production server identity,
certificate distribution and verify-full TLS require a separate deployment
review; matching a returned port/user name alone is not authenticated server
identity against a malicious endpoint. Poolers/forced shared server users remain
unsupported, including unqualified external session pooling.

## 3. Proposed interfaces — not implemented APIs

| Internal type/interface | Contract |
|---|---|
| `TrustedWorkerTarget` | Operator-resolved exact endpoint/database/login/tenant/credential epoch and validated pilot profile. Not supplied by M1 job/config DTOs. Immutable; representation excludes secrets. |
| `WorkerSecretResolver` | Resolves the one authorized credential from a protected reference. No credential export to manifests, traces, exceptions or persisted processing records. |
| `WorkerSessionFactory` | Owns one engine per target/epoch. Rejects unsupported poolers, shared identity, wrong environment, elevated roles and unknown configuration. |
| `BoundReadTransaction` | Internal read-only metadata facade, tied to one process/thread/task and finite deadline. No raw SQL, connection or cursor exposed to untrusted adapters. |
| `BoundWorkerPrincipal` | Observed login/OID/tenant/generation for that transaction only. Not reusable authorization across transactions or a new untrusted processing DTO. |
| `MetadataReadResult` | Detached immutable allowed fields only, row/byte bounded. No lazy ORM objects that could issue later SQL outside admission. |

Unknown fields and authority overrides fail before connection use. Canonical
models, when needed, must register explicitly on the shared Base at the entry
boundary; do not rely on a previous migration or test. Keep engine/session
imports outside M1's pure package import path. No competing storage or metadata
registry is introduced for KB-02 adapters.

## 4. LLD: lifecycle and transaction sequence

States: `configured → connecting → identity_checked → idle_clean → admitted →
read_transaction → closing → idle_clean`; every uncertain/error state goes to
`discarded`, never directly back to a pool. Shutdown enters `disposed` and stops
admission. No state confers job ownership or an execution lease.

1. Authenticate directly under the dedicated worker login using the trusted
   target. Never retry as owner, migration, web, shared runtime or unbound login.
2. Before handing out a connection, verify expected current/session user,
   database, role OID/flags and supported connection mode, default isolation and
   transaction state. Wrong identity discards the physical connection.
3. Start an explicit READ COMMITTED READ ONLY transaction. Verify it is not
   autocommit or a retained REPEATABLE READ/SERIALIZABLE snapshot.
4. Resolve `worker_scope_v1()` freshly. Require exactly one active, unexpired,
   eligible tenant binding matching the trusted target. Zero/multiple/wrong
   results deny and close. Do not accept an untrusted tenant GUC as authority.
5. Set only transaction-local `app.tenant_id` from that binding. Ensure no
   customer-session/pre-auth authority leaks into the worker context. Use Core
   on the worker engine; do not reuse the web ORM's ambient after_begin listener.
6. Perform only trusted allowlisted metadata projections. Bind values; never
   interpolate untrusted table/column names or accept caller SQL. Enforce row,
   encoded-byte and deadline bounds before releasing detached results.
7. On normal completion, ROLLBACK the read transaction. On error, cancellation
   or disconnect, rollback if possible and discard if state is uncertain. A read
   transaction has no application write commit to retry.
8. Reset, verify clean idle state and return only to the same credential pool.
   No result/iterator/transaction/principal outlives the scope.

RLS remains the independent enforcement layer. Revocation between helper
admission and a later statement is evaluated using that later statement's
snapshot. A statement already running may retain earlier visibility; the adapter
must not claim instantaneous revocation. PostgreSQL's
[READ COMMITTED snapshot model](https://www.postgresql.org/docs/18/transaction-iso.html)
supports this boundary; it does not make an entire multi-statement transaction a
single revocation instant.

## 5. Reset, prepared state and pooling

Start with a NullPool reference path to qualify identity/transaction semantics,
then separately enable a bounded dedicated QueuePool. NullPool itself does not
limit concurrent opens: the reference adapter needs a single-admission gate with
a finite wait before connecting, and closes the physical connection on return.
Normal rollback-on-return
does not establish removal of all session state; SQLAlchemy documents separate
[custom reset schemes](https://docs.sqlalchemy.org/en/20/core/pooling.html#reset-on-return).

Candidate reset protocol: rollback, enter a known idle/autocommit reset context,
run `DISCARD ALL`, restore driver autocommit/isolation and reviewed session
settings, then check identity and clean state before reuse. PostgreSQL requires
[DISCARD ALL outside a transaction](https://www.postgresql.org/docs/18/sql-discard.html).
Its cleanup semantics must be qualified with this exact driver; they are not
provided by the existing M3-B qualification helper or assumed safe here.

Any timeout, failed reset, lost connection, unexpected open transaction, unread
result, wrong identity or inability to prove idle state invalidates/discards the
physical connection. Never swallow reset errors and return it. Account for
prepared SQL, role/session authorization, GUCs/search_path, listeners, advisory
locks and temporary state. No persistent grant or worker TEMP authority is added.

Connections cannot cross process/thread/task ownership. Reject inherited active
handles; a forked process needs newly bootstrapped engines/connections. Dedicated
engine shutdown disposes its own idle resources without interrupting another
tenant. Queue saturation denies/times out; it does not create an overflow pool
under a different identity or enlarge role limits.

## 6. Cancellation, retries, credential lifecycle and revocation

Cancellation may target only the adapter's exact owned DBAPI connection. Do not
expose backend cancellation keys or grant pg_signal_backend/pg_stat_activity to
workers. A race with timeout, task completion or disconnect yields no late result
or pooled connection of uncertain state. Use one cleanup owner, with explicit
idempotent close/discard behavior; do not cancel a newly checked-out user's query.

Initial proposal: no hidden automatic retry. Return a safe classified error;
any later bounded retry must start fresh authentication/admission within the
original deadline. Processing retries and idempotency remain future milestones.
Error reports redact credentials/URLs, payloads and cancellation material.

Rotation remains an explicit operator/control-plane workflow: new immutable
binding/engine, qualified overlap, stop old admission, revoke, disable LOGIN as
required, dispose old pools. The adapter cannot issue/revoke bindings or reset
credentials. It must never repair expiry by extending a role's password validity.

Snapshot-bounded soft revocation and urgent operator barriers remain distinct.
Long-lived or hostile sessions may retain authority until the separately reviewed
NOLOGIN/revoke/termination procedure completes. M3-C cannot promise a global
instantaneous barrier or session signaling it does not possess.

## 7. Provisional bounds and failure behavior

All numbers below are pilot test configurations, not production defaults or
performance-qualified limits:

| Bound | Proposed qualification profile |
|---|---|
| Pool | One connection, max_overflow=0 per login/epoch; never exceed existing two-connection role cap. Independent test probes require explicit coordination. |
| Reads | Up to 100 records and 64 KiB encoded metadata per result; stop on either bound without silently truncating a complete-result claim. |
| DB timeouts | Preserve existing 2s statement / 250ms lock / 5s transaction role settings. Test local admission and cleanup deadlines separately. |
| Transaction/result lifetime | One bounded facade call; no lazy cursor or principal escape. |
| Admission/queue | Finite configured wait; fail on exhaustion. No unbounded background polling or worker scheduler. |

Malicious SQL clients can alter many session settings. These application bounds
control cooperative adapter behavior, not a complete database resource sandbox.
Deployment/operator limits and per-tenant credential/pool scaling remain open.

## 8. Qualification matrix before enabling any adapter

| Area | Required evidence |
|---|---|
| Pure/bootstrap | Unknown config/authority rejected; imports do not connect; canonical registration explicit; no secret in repr/log/error. |
| Independent identity | A/B and unbound logins; wrong database/current/session identity, expiry, disabled/revoked/recreated role and changed membership deny. No SET ROLE surrogate for independent authentication. |
| Transaction authority | Missing/forged GUC, ambient web identity and prior tenant residue fail; READ ONLY and READ COMMITTED verified; no cached binding across transactions. |
| Projection | Existing exact columns only; payload/vector/binary/canonical fields denied; finite result limits and detached data. No new source grants. |
| Reset/reuse | Poisoned GUC/search_path/prepared state; normal return, rollback, exception, timeout, cancellation, network loss and cleanup failure; uncertain state always discarded. |
| Concurrency | Pool admission/cancel/close races with independent connections; credential/tenant separation and no late result leakage. |
| Lifecycle | Bounded rotation/revocation observations; retained-snapshot limitation and operator urgent barrier remain explicit. No historical tombstone reuse. |
| Regression | M1/M2/M3-B, existing auth/knowledge lifecycle, offline full suite, then separately authorized native gates. No paid provider or production DB. |

The current A1–A4 lifecycle fixtures are terminal historical evidence. Do not
reactivate them, change passwords or reuse a one-shot lifecycle stage for M3-C.
Nonmutating B1/unbound checks may use existing valid identities only after explicit
owner approval. Any new identity, mutable lifecycle fixture or disposable database
requires a reviewed provisioning decision before implementation/native testing.

## 9. Small implementation checkpoints proposed for owner review

| Checkpoint | Proposed work | Acceptance gate |
|---|---|---|
| C0 | Approve this design, trusted config, reset protocol and isolated test resources | Owner security review; no code/database changes. |
| C1 | Trusted interfaces/error model and registration boundary | Offline tests; no connection, provider or migration side effects. |
| C2 | Direct-login NullPool read-only reference adapter | Independent native identity/GUC/permission tests after separate execution authorization. |
| C3 | Dedicated pool admission/reset/cancel/discard | Poisoning and concurrency matrix passes; no unknown cleanup state reused. |
| C4 | Security review and owner acceptance | Full regression, native evidence, retained limitations; still no processing worker enablement. |

Proposed files only: `db/knowledge_worker_session.py`,
`controlplane/knowledge_processing/worker_security.py`, separate offline/native
session tests and qualification docs. These files/APIs are **not implemented**
or advertised as runnable by this proposal. No migration or privilege change is
expected; any discovered need must return for review before altering 008.

M3-C acceptance would still not authorize M4 job mutations, source payloads,
providers, purge changes or activation. Purge/lifecycle integration remains a
prerequisite before production worker enablement.

## 10. Decisions awaiting owner review

- Approve the staged NullPool reference then bounded pool approach.
- Approve exact trusted target/secret boundaries and supported local transport;
  defer production TLS/pooler design explicitly.
- Select/qualify the reset protocol; DISCARD ALL is a proposal, not a passed test.
- Decide whether CHECK/index/legacy-policy follow-ups block C1 or a later gate.
- Authorize isolated native resources without altering preserved terminal fixtures.
- Explicitly authorize one implementation checkpoint at a time. No code, database
  query, provisioning, worker execution or deployment follows from this design alone.


## 11. Detailed review packet — proposed implementation inventory

These paths are proposals for a later explicitly authorized checkpoint. No file
listed below is created by this documentation-only presentation.

| Proposed path | Responsibility | First checkpoint |
|---|---|---|
| `controlplane/knowledge_processing/worker_security.py` | Immutable trusted target/principal and safe error types; secret reference protocol, with no database or network effects at import. | C1 |
| `db/knowledge_worker_session.py` | Dedicated engine bootstrap, authenticated admission, read-only facade, cleanup owner and physical discard. Pool/reset/cancel code follows only after C2 acceptance. | C2, then C3 |
| `tests/platform/test_knowledge_worker_session_contracts.py` | Strict authority boundaries, immutable configuration, errors/redaction and clean-process import tests. | C1 |
| `tests/platform/test_knowledge_worker_sessions.py` | Offline DBAPI/engine doubles for lifecycle, bounds, cleanup and cancel races. Such doubles do not qualify PostgreSQL. | C2/C3 |
| `tests/platform/test_knowledge_worker_sessions_postgres.py` | Separately gated independent-login, isolation, projection, reuse and cancellation qualification on reviewed resources. | C2/C3 |
| M3-C implementation/qualification notes under this directory | Versioned commands, synthetic resource inventory, outcomes, limitations and review decisions. | Every checkpoint |

Reuse canonical models/shared Base and the existing argument-free scope helper.
No migrations, registry issuance service, permission expansion or source lifecycle
changes are part of this inventory. Discovery of a missing permission is a review
stop, not permission to broaden the grant matrix.

### Security invariants and explicit negative tests

| ID | Invariant / required positive and negative evidence |
|---|---|
| C-S1 | One immutable login/home DB/tenant/credential epoch per engine. Reject caller tenant overrides, rekeying, ambient web principal and shared/pooler identities. |
| C-S2 | Scope is freshly derived from independently authenticated session identity. Wrong login/OID/generation, zero/multiple scope rows, expiry/revocation and forged GUC must deny. |
| C-S3 | Every admitted read is READ COMMITTED READ ONLY with transaction-local tenant context. Reject autocommit, retained snapshots and unexpected open transaction; no authority cache. |
| C-S4 | Only the existing metadata projection is returned, detached and row/byte bounded. Forbidden columns, caller SQL/identifiers, cursor escape and partial-result success claims fail. |
| C-S5 | One cleanup owner; only a provably clean same-identity session can return to its pool. Reset failure, disconnect, unread result, timeout/cancel or uncertain driver state causes physical discard. |
| C-S6 | Cancellation belongs to the exact checked-out connection/operation. Late cancel cannot reach the next checkout or another tenant; no late result survives deadline/close. |
| C-S7 | Credentials, connection URLs and cancellation material never enter DTOs, persisted manifests, repr/logs or returned errors. Error and cleanup paths receive the same redaction tests. |
| C-S8 | No job mutation, worker loop, source payload access or privileged operator callback exists. RLS and final privilege inventories remain independent of facade checks. |

The initial NullPool path must pass C-S1–C-S4/C-S7–C-S8 using independently
authenticated native connections before pooling is considered. C3 adds complete
C-S5/C-S6 coverage, state poisoning and connection ownership races; an offline
mock pass alone cannot satisfy a native acceptance gate.

### Checkpoint acceptance details

- **C0 review only:** owner decides the trusted configuration authority, secret
  resolution boundary, local transport, helper response checks, reset candidate,
  isolated native fixture plan and priority of outstanding CHECK/index/legacy
  policy security follow-ups. No implementation follows from presentation.
- **C1 pure contracts:** strict configuration and redaction/import tests pass;
  no database/network/provider effects, no migration or connection pool. Owner
  reviews a scoped commit before C2 authorization.
- **C2 reference adapter:** after separately authorized provisioning/execution,
  independent direct-login admission/projection tests and all applicable prior
  regressions pass; all read paths close/rollback and no preserved M3-B fixture
  changes occur. No QueuePool, hidden retry or provider execution is enabled.
- **C3 pooling/cancellation:** after separate approval, poison/reset/discard,
  concurrency, exhaustion, timeout, late-cancel and shutdown tests pass. Any state
  that cannot be verified clean is discarded. The exact driver/reset behavior
  receives native evidence; provisional bounds remain nonproduction settings.
- **C4 security acceptance:** owner reviews implementation inventory, negative
  native matrix, regression results, resource preservation and residual risk.
  This does not authorize M4 or production workers.

No C1–C4 implementation or additional native access is requested by this packet.
The immediate decision is detailed C0 design review. Branch synchronization and
combined upstream regression qualification remain separate publication/integration
work, as described in the [publication preflight](003-m3b-publication-preflight.md).
