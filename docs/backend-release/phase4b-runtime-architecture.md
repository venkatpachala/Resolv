# Phase4B runtime architecture

Scope: the existing buffered chat path in the independent backend release workspace, branch `feat/backend-release`. Accepted Phase1–3A commits remain ancestors. Accepted Phase4A source and sanitized evidence are preserved at `e001b387f4ef256be60418802d130b15a10e0365`. No new runtime, database migration, frontend implementation, model or research workspace was created.

## Execution sequence

1. Existing browser, credential-domain, CSRF, principal, input and tenant boundaries run. The middleware records a server-generated monotonic deadline.
2. Existing adapters construct `ChatCommand`; customer and actor metadata come from validated server state. Body auth/provenance/roles remain untrusted.
3. `ChatService` validates the customer capability and tenant, obtains bounded process-local admission, and acquires the existing database capability lease. A completed receipt is returned only after fresh authority validation; changed input remains a conflict.
4. The existing gateway hydrates memory and tenant configuration. A second owner-conditional database lease serializes the persisted case across multiple capabilities. Human-owned cases persist the incoming message and bypass the model.
5. The incoming message remains an intentional durable checkpoint. Bounded history and immutable context snapshots feed `SupportRuntime`; models cannot supply identity or financial authority. No finalization transaction is open during graph/model/tool waits.
6. The actual compiled graph runs in a worker thread with context propagation. Existing nodes, identity checks, planner, workflow engine, verifier, HITL and QA remain. Stage boundaries check cancellation/deadlines.
7. Before final persistence, a short transaction locks and revalidates mutable authority and both leases. Assistant message, case projection, interaction and optional success receipt use this one unit of work. All must succeed before a response is accepted.
8. Owner-conditional lease cleanup and capacity release run on all exits. Cancellation during blocking work drains that work before releasing resources.

## Decisions and tradeoffs

Reuse `ChatService`, `SupportRuntime`, `MemoryService`, `InteractionService` and `ExecutionLease` rather than a competing execution framework. `runtime/turn.py` supplies immutable snapshots and a scoped lifecycle handle; `runtime/admission.py` supplies capacity control. SQLAlchemy flush/bulk hooks apply turn and workflow fences to the covered service mutations, including independent workflow recovery.

Final persistence explicitly borrows one session through `persistence_session`; only audited memory/interaction/approval reads use it. It is not a global replacement for `SessionLocal`, and it never spans a provider call. Ordinary service calls retain their existing sessions.

Fences read projected columns rather than refreshing dirty ORM instances. This avoids erasing pending changes. The same transaction holds the authority locks until commit. Own committed workflow case revisions advance the expected revision; external changes invalidate it. A failed or rolled-back checkpoint does not advance the revision.

The conservative tenant-row lock serializes short protected writes within a tenant. This simplifies pause/rotation consistency, but increases contention and statement cost. It is an explicit performance tradeoff, not a claim that all Phase4A latency gains were preserved. Benchmarks separate graph doubles from the actual compiled graph and real retrieval.

## Limits

Admission is per process; database leases provide shared exclusion for covered capability/case/workflow execution, not distributed capacity scheduling. SQLAlchemy hooks are scoped service protections, not protection against arbitrary administrator SQL or code bypassing the service layer. SQLite tests establish development behavior; PostgreSQL proves the recorded lock races.

Database operations are still synchronous and can block their event-loop stage. Statement and pool deadlines bound individual waits; cancellation is cooperative at safe boundaries. No hard real-time HTTP latency guarantee, universally exactly-once provider execution, real model quality, production capacity or frontend integration is asserted.

See the qualification report and machine-readable evidence for exact executed scopes and remaining blockers. Phase4C has not been implemented.

## Source-level review map

| Source | Resulting behavior |
|---|---|
| runtime/chat_command.py | Internal server deadline, disconnect probe, cancellation event and actor snapshot travel with the existing command. |
| runtime/chat_service.py | Owns admission, receipts, trusted capability snapshot, resource lifetime, disconnect watcher and final commit. |
| runtime/turn.py | Immutable snapshots, monotonic checkpoints, authority/lease fencing, drained blocking work and the short finalization UOW. |
| runtime/admission.py | Bounded process-local running/waiting limits and tenant round-robin scheduling. |
| runtime/context.py | Carries trusted execution metadata without adding it to model input or public DTOs. |
| runtime/support_runtime.py | Validates trusted resource scope and propagates stop outcomes around the existing graph. |
| gateway/main.py | Starts the deadline, attaches the case lease, preserves existing hydration/short circuits, and joins final persistence to the fenced UOW. Graph errors and final logging failures cannot become accepted partial responses. |
| controlplane/turns.py | Passes server actor/deadline/disconnect state and preserves Retry-After; imports re for the preexisting amount helper. |
| db/session.py | Scoped flush/bulk fences, transaction-local remaining SQL deadline combined with tenant GUC, and committed own-case revision tracking. |
| memory/service.py | Assistant message/case writes borrow the finalization session when present; ordinary calls keep existing ownership. |
| interactions/service.py | Interaction and approval-state reads join finalization, preserving atomic success with the response/receipt. |
| orchestration/escalation_policy.py | Financial-review predicate distinguishes informational policy explanations from financial-action decisions, preserving zero limits. |
| orchestration/graph.py | Existing nodes/edges remain; wrappers check turn stop state before and after each node. |
| common/llm.py | Deadline-aware invocation helper and OpenAI per-call remaining timeout. |
| orchestration/supervisor.py, orchestration/planner.py, agents/qa.py, rag/reranker.py | Existing model contracts use the invocation helper. |
| rag/managed.py | Retrieval checkpoints and capture of actual returned knowledge-version metadata; ranking algorithm unchanged. |
| tools/base/tool.py, tools/base/http.py | Fresh tool-boundary authority checks, retry-attempt checkpoints and bounded remaining transport timeout. |
| workflows/lease.py | Owner-conditional infrastructure cleanup and independent workflow transaction fence. |
| workflows/engine.py | Step/resume fencing, deadline checkpoints and a real lease for legacy internal restart callers. |
| workflows/tools.py | Callable and registered workflow tools share fresh pre-call and post-return checks. |
| evaluation/profile_baseline.py | Exact accepted Phase4A runtime loading for controlled comparisons without resetting the worktree. |
| evaluation/profile_phase4a.py | Extends the accepted profiler with Phase4B output roots, larger bounded populations, repetitions, exact baseline option and explicit failed-concurrency status. |
| evaluation/check_phase4a_pool.py | Reuses existing physical reset/recovery checks with a Phase4B evidence destination. |
| evaluation/check_phase4b.py | Guarded restricted-role graph, failure/race and cleanup qualification on actual storage. |
| evaluation/report_phase4b.py, evaluation/chart_phase4b.py, evaluation/package_phase4b.py | Deterministic measured summaries, chart, sanitized inventories, preservation and secret/integrity checks. |
| tests/platform/test_phase4b_graph.py | Actual compiled-graph policy/action/approval/provenance/human-ownership regressions. |
| tests/platform/test_phase4b_execution.py | Admission, replay, cancellation/drain, authority races, transactional rollback and watcher cleanup regressions. |
| tests/workflows/test_phase4b_fencing.py | Independent-worker late-result rejection and interrupted step recovery. |

The complete source/docs path and SHA256 inventories are linked from the qualification report. Evaluation-only corrections and all failed/interrupted attempts remain separately recorded.
