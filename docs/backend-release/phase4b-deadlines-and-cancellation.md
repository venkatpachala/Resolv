# Phase4B deadlines and cancellation

A server-generated `time.monotonic()` deadline starts in the request middleware and travels through adapters, `ChatCommand`, admission, turn context, `SupportRuntime`, compiled graph boundaries, model invocation, retrieval, workflow steps, tools and final persistence. The default budget is60s (valid operator range0.1–300s); this accommodates the already slow staging path and does not claim the intended2–4s product objective has been met.

Queue time consumes that budget. Every new PostgreSQL turn transaction sets transaction-local statement_timeout to the smaller of the existing configured limit and remaining time. Tenant GUC and statement timeout are initialized in one SQL exchange. Pool acquisition retains its configured bounded timeout; it is not dynamically interruptible. After acquisition, an expired turn is rejected before protected work.

OpenAI calls receive a per-invoke timeout capped by remaining time. Ollama keeps the existing configured synchronous client timeout. Model and tool wrappers check before invocation and after response, and the shared HTTP tool client caps its timeout by remaining time. These are transport/stage bounds, not proof that an SDK retry or blocking extension stops exactly at the absolute deadline. Existing retries can consume additional time; late results cannot pass the final fence.

## Cancellation sources

- Disconnect: adapters supply the ASGI disconnect probe; the service watches it while running and while queued.
- Explicit cancellation: the internal command cancellation event is server-controlled. No new public cancel endpoint was introduced.
- Deadline: cooperative checkpoints mark expiry, including while waiting for a worker-thread result.
- Customer/actor revocation, tenant/assistant pause, verification change, human takeover, case revision change and lease loss: fresh persisted checks reject the next protected execution/persistence boundary.

Synchronous database hydration still occupies the event-loop stage. Disconnect observation can be delayed until that synchronous stage returns. Database statement/pool timeouts and subsequent authority checks remain necessary; this phase does not claim task cancellation can interrupt arbitrary synchronous SQL or provider code.

## Resource ownership and durable outcomes

`run_blocking` drains the worker even if the Python task is cancelled repeatedly. The capacity slot and database leases remain owned during that drain; provider calls may continue until their configured timeout/return. No unbounded detached zombie-call pool is created. A permanently hung native call can retain capacity; operational process recycling/reconciliation remains necessary and is not deployed here.

Before execution, cancellation prevents model work. During execution it prevents subsequent stages and accepted persistence after the call returns. Before final persistence, the fenced transaction rejects stale authority. After durable commit, the receipt remains authoritative even if the HTTP response is lost; a same-key retry can retrieve it subject to current authentication. Cancellation does not undo an already committed response.

External side effects cannot be rolled back by Python cancellation. If a provider may already have acted, the outcome is unknown until reconciliation using the existing provider idempotency/audit/workflow records. A stale result is not committed as a successful chat answer. All qualification calls use deterministic doubles; no live financial, email or provider transport was exercised.

Lease cleanup uses an explicitly marked, owner-conditional infrastructure transaction so it remains possible after expiry/cancellation. Business flush/bulk writes retain their authority fences. Transaction-local tenant/timeout settings reset on rollback/checkin and are tested against PostgreSQL.

## Durable workflow ownership after a request ends

The monotonic HTTP deadline is process-local and is never serialized as a cross-process clock value. Waiting for a human approval is a durable business state, not an open HTTP turn. An independent authorized worker resume retains its existing per-I/O timeouts and obtains a new workflow lease/fence; it does not inherit a dead request's monotonic timestamp. A whole-attempt worker budget remains a deployment/runtime follow-up, not a claim of this chat-turn qualification.

Disconnect/deadline cancellation prevents the current runner from accepting a late chat outcome. It does not silently cancel an already durably created business workflow or delete its outbox job. A later worker may recover that durable workflow only after fresh ownership/pause/policy/approval checks. Persisted business cancellation remains the existing workflow/approval operation; no new public cancellation authority was invented. This distinction avoids promising rollback after a workflow checkpoint or external effect may already exist.

## Cleanup regression discovered during qualification

An actual-graph concurrency8 run and a hosted product runner stalled after completed buffered work. An isolated failing regression proved that an ASGI receive probe can swallow task cancellation inside its own cancel scope. The disconnect watcher now has explicit stop state in addition to task cancellation. The regression and concurrency1/2/4/8 rerun pass; both interrupted runs, their partial data and the denied host-ptrace diagnostic attempt remain preserved. No success is inferred for their incomplete scopes.
