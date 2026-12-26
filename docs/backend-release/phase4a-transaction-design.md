# Phase4A transaction and unit-of-work design

## Request authority

identity/request_auth.py:40 establishes a separate ContextVar lifetime for each request, including exception cleanup and worker-thread context propagation. An immutable principal records actor/tenant/domain/session digest/role/read capabilities. Only audited GET/HEAD endpoints /v1/auth/session, /v1/ops/session, /v1/desk/dashboard and /v1/desk/cases can reuse verified session/principal data. All other GET routes stay fresh by default; /app/install is a sensitive reveal-once consumer despite its GET method. Every subsequent hit checks the stored expiry boundary. No raw cookie is retained as a cache key, no client tenant/role is authoritative and no cross-request cache exists.

identity/security_sessions.py:49 retains absolute/idle expiry, revoked status, account disable state, current credential fingerprint and tenant association. Redundant reads use already loaded objects rather than removing checks. Mutating requests do not use snapshots; password/reset/intake/pause services retain their existing locked/current authority checks. Explicit fresh lookup discards earlier snapshots, and revocation invalidates any matching request entry. A read authorized in flight is not retroactively cancelled; cancellation/fencing is Phase4B. Tests cover revocation, expiry, domains, disabled accounts, sensitive writes and cleanup.

## Persistence boundaries

- Capability/session/case creation: flush generated values, construct return DTO, commit, return; no transaction is left open for a post-commit refresh.
- Session metadata + case link: one short UOW at memory/service.py:439; mismatched persisted tenant/customer is rejected. Earlier case creation remains a separate durable checkpoint.
- Incoming and outgoing messages, updated case state and interaction log retain current durable boundaries. This phase does not collapse all chat persistence into one long transaction or promise crash-atomic entire turns.
- Merchant reply/receipt/outbox and customer handoff/contact/outbox remain their existing transactional slices. Approval/version CAS, quota updates, append-only security audit and TEST provenance enforcement are preserved.
- Tenant config uses one short read UOW; memory/history remain bounded and durable. RAG closes its read session before ranking/evidence construction. The model/tool boundary does not borrow an open transaction from these services.

Only profiled policy-path observations are claimed; unobserved rendering/dense/reranker/tool phases are not filled with invented measurements. JSON rendering is separately instrumented in final verification; baseline serializer coverage is recorded in per-run stages.

Graph pool observations and a separate250ms simulated-model-wait probe verify zero checked-out connections at the policy graph boundary. This is measured on the profiled policy path, not proof every future tool/workflow path releases all resources. Connection-hold totals may overlap concurrent operations; do not add them to wall time.

SQLAlchemy expiration behavior is not disabled globally. Rows are converted at the appropriate transaction boundary rather than introducing stale ORM objects across requests. Production tenant GUC remains transaction-local; rolled-back/reused connections are qualified by actual restricted-role tests.

## Pool/timeout budget

Runtime configuration retains verify-full TLS/session pooling, DB_POOL_SIZE=2, DB_MAX_OVERFLOW=0, connection/pool deadlines and20s statement timeout. Dedicated local production-behavior benchmarks allow plaintext only to the fixed loopback test service; the app behavior remains production. Pool acquisition includes waits, ping and connection setup. DBAPI rollback counts include no-op resets; active rollback events are separate. Interaction proxies are not network packet counts.

Budget formula:2×(API processes + worker processes), plus explicitly reserved provider/admin/migration headroom. The observed server max_connections=60 is not proof of the pooler's per-role allowance or all available application capacity. Staging loads are capped at concurrency2 with a two-connection pool. No pool-size increase, Redis, paid service or remote schema/grant change.
