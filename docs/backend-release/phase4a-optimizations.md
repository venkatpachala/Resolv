# Phase4A optimizations and review inventory

| Source | Change |
| --- | --- |
| identity/request_auth.py | New scoped read snapshots and immutable principal metadata |
| identity/security_sessions.py | Reuse preloaded credential inputs; read snapshots; explicit fresh/revocation invalidation |
| controlplane/http.py | Reuse owner-derived read principal within request |
| gateway/main.py | Request lifetime wrapper; no route or supervisor-contract change |
| config/loaders.py | One joined database config read |
| config/tenant_contract.py | Shared pure contract conversion from already loaded rows |
| memory/service.py | Flush-to-DTO creation; atomic metadata/link UOW |
| interactions/service.py | Flush-to-record conversion before commit |
| rag/managed.py | Avoid existence query when active join succeeds |
| controlplane/inbox_projection.py | Three bounded related-data queries |
| controlplane/inbox.py | Optional batched projection preparation |
| gateway/routers/desk.py | Use batch associations while preserving detail/pagination DTOs |
| evaluation/check_postgres.py | Provision local restricted fixture role before fresh migrations |
| observability/runtime_profile.py | Opt-in value-free profiling and stage accounting |
| evaluation/profile_phase4a.py | Pinned deterministic benchmark matrix |
| evaluation/profile_phase4a_queries.py | Restricted-role query/connection diagnostics |
| evaluation/profile_baseline.py | Read-only accepted-code replay |
| evaluation/summarize_phase4a.py | Computed metrics/tables/charts |
| tests/platform/test_request_auth.py | Lifecycle/domain/expiry and fresh-write coverage |
| tests/platform/test_runtime_persistence.py | Batch equivalence/tenant denial/atomic link rollback |
| tests/platform/test_runtime_profile.py | No sensitive values and isolated instrumentation |

Before/after logical steps are retained as after-auth-local, after-memory-local-attempt2, after-retrieval-local and after-inbox-local. Narrow subsets have different case populations; use them to verify their relevant count changes, not to invent an all-workload latency claim. Canonical sequential matrices use equivalent fixture/corpus/application-mode configurations with declared sample counts.

Safety risks: request snapshots can become stale within an in-flight read (bounded lifetime; sensitive writes fresh); UOW changes can lose intended durability (injected rollback tests and retained checkpoint boundaries); inbox batching can mix tenants or choose incorrect latest rows (selected-page validation, RLS and equivalence tests); retrieval consolidation can incorrectly activate a legacy fallback (empty managed collections still distinguished, lifecycle regressions retained). No broad cache or global expire_on_commit=False switch was used.

A method-only GET snapshot prototype was rejected after auditing the legacy install page's reveal-once side effect. The final four-path allowlist and a new revocation regression keep such GET operations fresh; no historical key was revealed or mutated.

Rejected/deferred experiments: long transactions spanning graph waits; cross-request auth/config caches; removal of persisted quota/lease/provenance controls; disabling pre-ping/RLS; blind indexes; alternate retrieval algorithms; blanket cached customer authority. None was enabled. Initial SessionMemory.status assumption broke seven tests and a benchmark; the existing optional-field contract was restored with getattr, and original tests pass. A test-selection command referenced a nonexistent file, and an early staging wrapper lacked the project import path; attempts are recorded rather than represented as passes.

The compiled-graph zero-threshold escalation failure is reproduced at the accepted checkpoint and in optimized code. It is a separate P0 correctness blocker, not resolved by changing refund thresholds, removing escalation, altering the supervisor contract or weakening financial controls. The four historical plaintext synthetic key-reveal records were neither reconciled, rotated nor revealed.

No migration005, new index, dependency/lock change, frontend change, research modification, paid invocation, live provider/email/financial effect, push/merge or deployment occurred. Accepted checkpoint tree includes unchanged inherited main files; no modified runtime database or credential file was added to the checkpoint.
