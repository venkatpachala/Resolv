# Phase4B execution fencing and state consistency

## Correctness gap addressed

Previously `ChatService` called `lease.assert_owned()` after the handler had already persisted the assistant/case/interaction. A stale runner could therefore commit before discovering lease loss. The final response and optional idempotency receipt now share a short protected transaction whose locked authority/lease checks precede the writes.

Turn fence lock order is tenant -> actor credential rows where present -> customer capability -> capability lease -> case lease -> case -> current activation/verification data. Case ownership changes use the existing locked CaseRow path; pause/key rotation use the existing tenant lock. The transaction holds those locks through protected persistence, not through model/provider waiting. Separate worker fences use the same tenant/case serialization and their workflow lease/run locks.

Each flush or bulk service mutation in an active scope is fenced once per database transaction. Lease infrastructure operations retain their own owner-conditional CAS. Core projected-column reads avoid clobbering pending ORM changes. Revision expectations advance only after the runner's own successful workflow checkpoint commits; external changes, including takeover followed by release, invalidate a late result.

## Independent workflows

`WorkflowEngine` now binds a scoped `WorkflowFence` for step execution and resumed slot writes. It checks persisted tenant pause, current run cancellation/scope, workflow lease owner/expiry, case/customer scope, human ownership, case revision and verification state. This also applies to the actual step persistence transaction. A legacy internal `_walk(..., lease=None)` obtains the existing persisted lease rather than bypassing fencing; accepted process-restart tests remain intact.

Tools are checked before each attempt and after return. Current policy evaluation, verification, approval fingerprint/CAS and quota/budget code remain. A workflow may have durable earlier checkpoints when a later step is cancelled; recovery starts from those persisted records. This is not whole-workflow rollback or exactly-once external delivery.

## Idempotency and failure windows

Completed same-key/same-body requests replay their original accepted result after fresh credential/capability/pause checks. Changed bodies conflict. Concurrent duplicates contend on the persisted lease. Expired leases can be taken over by a new owner; the old owner cannot commit a later result or delete the successor's lease. A separate case lease covers two capabilities entering the same conversation.

Assistant message, case update, interaction and success receipt are atomic on the covered gateway finalization paths, including identity challenges and human-owned handling. Incoming messages and earlier case/workflow creation remain durable checkpoints. An interrupted finalization rolls back and can be retried. Without an Idempotency-Key, legacy sequential requests retain their existing semantics; no universal deduplication promise is added.

PostgreSQL tests inject lease loss, takeover, revocation, pause, changed verification/case revision, worker interruption and late provider returns. An actual lock test demonstrates that takeover blocks while a finalization transaction owns CaseRow, then succeeds after the accepted outcome commits. Source and test evidence are indexed in the qualification report.

## Residual risks

Tenant-wide short-write serialization and fresh locks add SQL/latency. Disabling an actor by arbitrary SQL without using a common parent lock can race an absent disabled-state row; existing exposed revocation/password flows and the recorded disabled-before-commit cases are qualified, not every administrator interleaving. Raw SQL outside the scoped services is not automatically secured by these Python hooks. External effects in flight still require reconciliation. Real provider execution remains disabled/unqualified, and no financial policy or live approval authority was broadened.
