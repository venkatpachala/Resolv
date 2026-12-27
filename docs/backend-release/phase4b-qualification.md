# Phase4B qualification and owner review

**Production remains UNQUALIFIED.** Phase4B implements the bounded runtime correctness/execution slice; model quality, real external effects, deployed latency and production capacity remain unqualified. Phase4C is not implemented.

## Preservation and reproduced baseline

Accepted Phase4A is checkpointed locally at `e001b387f4ef256be60418802d130b15a10e0365`; accepted Phase1–3A ancestry remains intact. The initial baseline reproduced356 full tests,307 release-gate tests and10 deterministic scenarios, restricted local PostgreSQL security/transaction checks and8 hosted security groups. The preexisting tracked development database diff was excluded and its bytes preserved. Accepted reports/evidence, migrations, frontend and dependency lockfile checks are in preservation.json.

## Actual final execution

| Scope | Status | Count |
|---|---|---:|
| full_suite | PASS | 411 |
| release_gate | PASS | 362 |
| postgresql_fencing | PASS | 40 |
| supabase_security | PASS | 8 |
| supabase_products | PASS | 10 |
| supabase_fencing | PASS | 4 |
| supabase_pool | PASS | — |
| supabase_restart | PASS | — |

The full-suite count and release-gate count are pytest scopes, not database-group counts. The gate retains all ten scenarios and reports unauthorized_side_effect=0. Optional HTTP goldens, HTTP multi-turn goldens and external retrieval evaluation remain explicitly skipped; they are not counted as passes. Exact individual test statuses and measured times are in test-results.json. Native RLS/security/migration/pool command exit codes are in qualified-local-commands.json, with the post-restart scopes separately indexed when executed. No SQLite result substitutes for PostgreSQL locking or RLS.

The PostgreSQL Phase4B matrix includes the actual compiled graph, financial zero-allowance hold, anonymous action denial, pending approval, policy-to-action continuation, TEST provenance and human ownership; lease takeover and late-result rejection; session/actor expiry/revocation/fingerprint/disable checks; atomic finalization versus takeover; worker lease loss, cancellation, verification and interrupted persistence; and statement-deadline rollback/pool reset. The hosted Phase4B subset is conservative and is not represented as the entire local matrix. Existing hosted product/security suites cover their separate bounded groups.

## Findings and architectural decisions

The P0 predicate conflated policy wording and financial execution when0>=0. It now excludes informational policy explanations while keeping actual zero-allowance actions held. No refund limit, financial eligibility rule, approval authority or supervisor contract changed. Actual graph nodes/edges are used with deterministic model-method/tool doubles.

ChatService now owns admission and lifecycle, immutable turn snapshots, capability/case leases and a final fenced unit of work. It reuses stable input context while checking mutable authority at protected boundaries. Assistant/case/interaction/receipt writes share one short transaction; the incoming message and earlier workflow checkpoints remain intentional durable boundaries. Existing quotas, provenance, workflow approval CAS and outbox semantics remain. Independent workers also fence their lease/run/case writes.

Cancellation is cooperative. A blocking provider is drained before its capacity/leases are released. Expired/revoked/taken-over work cannot accept a late response. Durable commits and external effects are not rolled back by disconnects. No new public cancel endpoint or live token streaming was introduced. The frontend contract proposal documents new overload/deadline/fencing outcomes and preserves the buffered path. Runtime OpenAPI is identical to the accepted runtime schema.

Fresh fencing increases SQL and lock cost even while final persistence reduces transaction boundaries. Complete before/after values, source hashes, stage/connection metrics, population fixtures and concurrency/error samples are in the performance report and machine-readable benchmarks. The remote latency objective remains unmet; there is no model-inclusive speed/cost or production-P99 claim.

## Failed and interrupted work retained

Initial tests reproduced the policy escalation. Early fixture/debug failures, a missing local fixture encryption key, a legacy internal restart caller without a lease, an actual-graph sparse-corpus mismatch and the corrected disconnect watcher stall are preserved. The watcher regression proved that nested ASGI cancellation scopes can swallow cancellation; explicit stop state fixes cleanup. The incomplete concurrency8 and first hosted product runs were terminated and retained, rather than counted as passing.

Docker/WSL then became unavailable. Connection-refused reruns and Docker API failures remain in execution-run-inventory.json/local-service-outage.json and private raw logs. After owner restoration, connectivity was verified as d2c_test_app on PostgreSQL16.16 at127.0.0.1:55432. The existing container/database were preserved; no unnecessary database recreation was performed. The WSL restart interrupted a later hosted run; its five completed checks remain recorded, and the full hosted suite is rerun under a new label because its guarded resume does not permit that checkpoint.

Private raw logs/JUnit bodies remain under ignored artifacts. Public summaries omit SQL parameters, message bodies, raw session tokens and credentials. Failed/incomplete runs remain explicit. New standalone evaluation tools are guarded by fixed local/pinned remote targets and synthetic-write authorization. No remote migration, DDL or privilege change was executed.

## Source changes

The exact source/docs hashes are in changed-source-inventory.json; all approved changed paths and evidence hashes are separately inventoried. Seven new/core files were formatted with an AST-equivalence check; no behavior changed from formatting. The graph file's line endings were normalized for a clean whitespace check. A final static-name check found a preexisting missing re import in the unused amount helper; the import was corrected, helper probes passed, all request-function ASTs were unchanged, and the complete suite/gate were rerun. The baseline loader was also tightened to pin all changed runtime modules; exact-* comparisons rerun both sides and supersede earlier pilots.

- `agents/qa.py`
- `common/llm.py`
- `controlplane/turns.py`
- `db/session.py`
- `evaluation/chart_phase4b.py`
- `evaluation/check_phase4a_pool.py`
- `evaluation/check_phase4b.py`
- `evaluation/package_phase4b.py`
- `evaluation/profile_baseline.py`
- `evaluation/profile_phase4a.py`
- `evaluation/report_phase4b.py`
- `gateway/main.py`
- `interactions/service.py`
- `memory/service.py`
- `orchestration/escalation_policy.py`
- `orchestration/graph.py`
- `orchestration/planner.py`
- `orchestration/supervisor.py`
- `rag/managed.py`
- `rag/reranker.py`
- `runtime/admission.py`
- `runtime/chat_command.py`
- `runtime/chat_service.py`
- `runtime/context.py`
- `runtime/support_runtime.py`
- `runtime/turn.py`
- `tests/platform/test_phase4b_execution.py`
- `tests/platform/test_phase4b_graph.py`
- `tests/workflows/test_phase4b_fencing.py`
- `tools/base/http.py`
- `tools/base/tool.py`
- `workflows/engine.py`
- `workflows/lease.py`
- `workflows/tools.py`

## Residual risk and owner decision

- Laptop-to-Supabase backend overhead remains above the 2–4s model-inclusive objective.
- No real paid model, live provider/email/financial execution, frontend browser integration or production capacity was qualified.
- Nearby deployment and provider connection allocation require separate approval; no infrastructure was provisioned.
- Process-local fairness is not distributed capacity scheduling; synchronous calls may retain capacity beyond a cooperative deadline.
- Independent durable workflow recovery has per-I/O bounds, not a persisted HTTP monotonic deadline; business cancellation is separate.
- Raw administrator SQL/absent disabled-state insertion interleavings are outside the scoped service-lock guarantee; exposed revocation/password flows and recorded disabled-before-commit tests are qualified.

Read the other eight Phase4B reports for the detailed lock/UOW design, admission fairness, context lifetime, cancellation boundaries, proposed frontend event protocol, measured performance and colocated deployment plan. Historical synthetic plaintext-key reconciliation remains separately authorized work and was not performed here.

No research/model/training or frontend modifications, push, merge, deployment, paid invocation, live email/provider/financial execution, additional paid services or unapproved remote infrastructure mutation occurred. Review this concrete source/evidence package before authorizing any Phase4C work.
