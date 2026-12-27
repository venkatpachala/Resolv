# Phase4B turn context and hydration

`TurnContext` is a frozen dataclass containing server turn/request IDs, tenant/customer IDs, persisted customer-capability provenance, memory session/case IDs, actor metadata, capability/case lease identities, an absolute monotonic deadline, immutable tenant configuration, bounded history and observed knowledge-version identifiers. `CapabilitySnapshot` is frozen. Nested configuration/history values are recursively immutable. Graph and body data cannot populate actor/credential authority.

`ChatCommand` adds internal lifecycle fields (deadline, disconnect probe, cancellation event, actor snapshot); these are not request DTOs. The middleware establishes the deadline before tenant discovery, adapters pass it through, and `SupportRuntime` validates its trusted resource scope before and after graph execution. ContextVars propagate through `asyncio.to_thread` and the existing `submit_with_context` RAG/tool executors and reset at the end of a turn.

The turn's handle replaces immutable snapshots as hydration completes. Mutable cancellation/transaction lifecycle belongs to `TurnExecution`, not the snapshot. Knowledge versions record only real retrieved metadata; missing historical identifiers remain missing. No citation or provenance fields are invented.

## Stable data and mutable authority

The gateway reuses its already validated capability snapshot instead of reloading it in `ChatService` and `_execute_chat`. Configuration is loaded once for that turn; durable history remains bounded (six graph-context messages, existing twenty-message session projection where used). There is no lossy summarization or global conversation cache. Cases/workflow context and multi-turn continuation remain in existing persistence.

Snapshots are inputs, not ongoing authorization. The protected write transaction checks current customer capability existence/expiry/scope/provenance; tenant pause; owner revocation, absolute/idle expiry, disabled state and credential fingerprint; API-key revocation/role/mode; case/customer scope, ownership/revision and verification; current live verification proofs; assistant activation; and lease ownership/expiry. Existing workflow policy, approval fingerprint/CAS, quota reservations and tool authorization continue to run at their established sensitive boundaries.

Owner/API credentials are captured only from server-resolved principals. Ordinary customer sessions use their own capability authority. TEST provenance remains persisted-parent derived; a model cannot promote it. Fresh authority is also checked before returning a completed receipt, preventing revocation during admission from being bypassed by replay.

## Consistency and cost

The incoming message and earlier workflow checkpoints remain durable independently of the final response. A failed retry can therefore leave multiple incoming attempts, but the covered idempotent scenarios accept at most one final assistant outcome/receipt. The success receipt joins assistant/case/interaction persistence. Failures swallowed by legacy best-effort logging poison the finalization handle so the enclosing transaction cannot silently accept a partial success.

No ORM session is shared with parallel model/RAG threads. Only the main post-graph finalization borrows one session. Read helpers that inspect pending approval use that same session during finalization, avoiding a second pool checkout while holding authority locks. Measurements show both eliminated repeated reads and the additional fresh fencing cost; see performance results rather than assuming every snapshot reduces total SQL.
