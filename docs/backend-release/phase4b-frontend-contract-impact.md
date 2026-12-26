# Phase4B frontend contract impact and streaming proposal

No frontend files changed. The supported chat path remains buffered. `ChatCommand`, turn contexts and internal cancellation handles are not request/response DTO additions. The accepted runtime OpenAPI comparison and its exact outcome are recorded in evidence/openapi-compatibility.json. Existing manually enriched handoff schemas remain untouched.

## Behavioral outcomes for integration review

- Existing successful response shapes and buffered `/chat/stream` behavior remain.
- Admission full/queue expiry:503, existing error envelope, Retry-After:2. The product adapter now preserves that header.
- Existing rate/quota limiting:429.
- Same capability/case contention, stale execution or internal cancellation:409.
- Expired/revoked capability or actor credential at a protected boundary:401; paused/unauthorized scope or expired live verification:403.
- Observed execution deadline expiry:504. Blocking provider/SQL work may delay delivery of that error until it returns or times out.
- Failed graph execution returns a failure instead of accepting an empty graph result as a successful answer.

These are documented runtime behavioral additions even if the generated OpenAPI schema is unchanged. Pritam's integration still requires review before deployment. The frontend should preserve one Idempotency-Key per logical message across ambiguous network retries; never turn every409 into a fresh-key automatic retry or display an uncommitted partial answer as final. Revocation/pause failures require an appropriate authenticated recovery path.

## Proposed future event protocol — not enabled

| Event | Proposed meaning |
|---|---|
| accepted | Authenticated request entered bounded admission; not a completed turn |
| started | Leases/context acquired and execution began |
| partial_response | Optional provisional content only after defined safety/grounding checks; never implies final trust or durable completion |
| completed | Required validation passed and final response/receipt durably committed |
| failed | Execution failed before an accepted outcome; carries stable error code and retry guidance |
| cancelled | Cancellation was accepted before durable completion; does not assert rollback of an external effect |

An eventual envelope should include a server event ID, opaque turn/request correlation, monotonically increasing per-turn sequence, event type, protocol version, timestamp and typed payload. Do not expose raw capability cookies, lease owner tokens, credentials or internal authority objects. Completed should identify the durable response/replay handle. Resume/replay, ordering, duplicate delivery, heartbeat, disconnect, retention and authorization semantics need separate qualification.

Current internal RESPONSE_READY telemetry occurs before final persistence and must not be repurposed as a public completed event. Unsupported/ungrounded content cannot be emitted as a final trusted answer. The safe initial streaming design can emit accepted/started and hold answer text until validation and commit; token streaming requires separate grounding, output-guard, cancellation and persistence qualification.

No SSE/WebSocket/cancel endpoint, token streaming, route schema break or frontend implementation was introduced. This document is the proposed coordination contract, not an approved breaking API release.
