# Phase4B bounded admission

The existing persistent rate limits and quota checks remain. A new process-local admission controller bounds expensive chat execution before memory/model work. It uses a short threading lock for counters/queues and asynchronous polling while waiting, so it works across the independent event loops used by ASGI qualification clients. It owns no database connection while queued.

| Setting | Default | Meaning |
|---|---:|---|
| CHAT_MAX_CONCURRENT | 4 | Admitted executions per process, including draining cancelled calls |
| CHAT_MAX_WAITING | 16 | Total waiting requests per process |
| CHAT_TENANT_MAX_CONCURRENT | 2 | Per-tenant running limit in that process |
| CHAT_TENANT_MAX_WAITING | 8 | Per-tenant waiting limit |
| CHAT_QUEUE_TIMEOUT_SECONDS | 2 | Queue wait budget, also capped by the turn deadline |
| CHAT_EXECUTION_TIMEOUT_SECONDS | 60 | End-to-end cooperative turn budget, including queue time |

Configuration is bounded and validated. Admission limits are read when the process imports the controller; change them with a controlled process restart. The execution timeout is server configuration, not a client-selected deadline extension.

Per-tenant queues are serviced round-robin among eligible tenants. A tenant already at its running limit is skipped; newcomers cannot jump existing eligible queues. This is best-effort process-local fairness, not a global scheduler or reserved cross-process tenant entitlement. The waiting bounds limit retained request resources in addition to the active limit.

Full queue or queue deadline returns HTTP503 with Retry-After. Existing rate/quota denial remains429. Capability/case contention remains409. Cancelled waiters leave the queue; acquired capacity is released only by its owner and only after outstanding blocking work drains. The buffered product adapter preserves Retry-After. No Redis, paid queue, infrastructure or pool-size increase was added.

Database leases still serialize one capability, one persisted case (across multiple capabilities) and one workflow across processes. Process-local admission does not replace these shared correctness controls. New conversations may durably bootstrap their memory before the case identity becomes available; no second accepted model outcome is allowed for a covered existing case.

Benchmarks use a two-connection pool with no overflow and local request concurrency1/2/4/8. Admission can delay work while short DB stages share that budget. Controlled overload, queue expiry, waiter cancellation, fairness and same-case contention are tested separately from successful-load throughput. These are bounded ASGI experiments, not production capacity tests.
