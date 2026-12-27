# Phase4B performance results

All measurements use deterministic model/tool behavior, real persistence and the declared database role. Actual compiled-graph runs use real nodes/edges; graph doubles are separate. Paid inference, live provider/mail/financial execution and production capacity testing were not performed.

| Environment | Operation | Warm N before/after | P50 seconds | Observed P95 seconds | Mean SQL | Mean transactions |
|---|---|---:|---:|---:|---:|---:|
| local | existing_conversation | 10/10 | 0.100 → 0.103 | 0.136 → 0.108 | 68 → 95 | 26 → 24 |
| local | inbox | 10/10 | 0.018 → 0.021 | 0.021 → 0.023 | 12 → 12 | 3 → 3 |
| local | new_conversation | 10/10 | 0.140 → 0.125 | 0.208 → 0.134 | 79 → 114 | 28 → 26 |
| local | policy_question | 10/10 | 0.085 → 0.107 | 0.098 → 0.140 | 68 → 95 | 26 → 24 |
| local-pilot | existing_conversation | 10/10 | 0.105 → 0.137 | 0.121 → 0.203 | 68 → 95 | 26 → 24 |
| local-pilot | inbox | 10/10 | 0.021 → 0.022 | 0.022 → 0.028 | 12 → 12 | 3 → 3 |
| local-pilot | new_conversation | 10/10 | 0.121 → 0.161 | 0.134 → 0.183 | 79 → 114 | 28 → 26 |
| local-pilot | policy_question | 10/10 | 0.104 → 0.127 | 0.108 → 0.145 | 68 → 95 | 26 → 24 |
| population | existing_conversation | 5/5 | 0.099 → 0.159 | 0.137 → 0.178 | 68 → 95 | 26 → 24 |
| population | inbox | 5/5 | 0.026 → 0.038 | 0.029 → 0.045 | 12 → 12 | 3 → 3 |
| population | policy_question | 5/5 | 0.102 → 0.153 | 0.145 → 0.176 | 68.8 → 95 | 26 → 24 |
| population-pilot | existing_conversation | 5/5 | 0.093 → 0.130 | 0.095 → 0.150 | 68 → 95 | 26 → 24 |
| population-pilot | inbox | 5/5 | 0.024 → 0.032 | 0.027 → 0.035 | 12 → 12 | 3 → 3 |
| population-pilot | policy_question | 5/5 | 0.090 → 0.129 | 0.096 → 0.182 | 68 → 95 | 26 → 24 |
| staging | existing_conversation | 2/2 | 25.907 → 32.224 | 27.432 → 35.814 | 70 → 97 | 26 → 24 |
| staging | new_conversation | 2/2 | 27.560 → 30.606 | 28.897 → 31.498 | 79 → 114 | 28 → 26 |

`local`/`population` owner runs are the final sequential comparison when available. `local-pilot`/`population-pilot` are earlier completed experiments and retain their exact source hashes; some overlapped database qualification and predate the disconnect-cleanup correction. Do not promote them to final current-code measurements. `controlled-*` and first `resumed-*` connection-refused attempts remain failed; Docker/WSL recovery is recorded separately. Source versions and corpus hashes are explicit in benchmark-run-inventory.json.

Cold/first-use requests are separate from warm samples; no OS/database cache eviction is claimed. P95 is an observed small-sample order statistic, not a production tail guarantee. No P99 estimate is reported. Per-process CPU under concurrency includes concurrent process work and is not additive per-request CPU.

## Architecture cost

Reusing the validated turn capability removes repeated reads. Final message/case/interaction/receipt persistence uses one short transaction rather than separate commits. However, fresh tenant, credential, capability, case, verification and lease fencing add SQL statements and locks; the measured latency can increase even while transactions decrease. Tenant-GUC and remaining statement-timeout setup share one SQL statement to avoid an extra round trip per transaction. These safety checks were not disabled to manufacture a faster benchmark.

The zero-threshold correctness fix allows the actual graph to reach grounded QA. An early actual-graph corpus mismatch correctly abstained and remains failed; subsequent matching-corpus results are separately identified. The actual graph and graph-double data must never be pooled as equivalent model quality.

## Measurements and scope

request-metrics.json/csv contain each sample's wall/process-CPU/SQL/transaction/checkouts/connection-hold measurements. Raw benchmark.json preserves stage timing, driver/commit/rollback/pool/ORM counters and normalized query fingerprints. Inclusive spans overlap and must not be summed; exclusive spans subtract nested work. Connection-hold sums can overlap concurrent requests and are not added to wall time.

Turn hydration, queue wait, finalization/persistence, cleanup and graph spans are separately instrumented. Failure-injection results include isolated cleanup-stage profiles where collected; those whole-scenario profiles include fixture setup/assertion reads and are not combined with API-only latency. Non-executed stage measurements are unavailable, never fabricated zeros.

Successful local concurrency runs use1/2/4/8 clients, five requests per client:5/10/20/40 requests per level. Error rates and successful requests per batch second are in concurrency-results.json. Process-local admission, database leases, two connections and zero overflow remain enabled. Queue/overload/timeout behavior is separately asserted. These are bounded ASGI runs, not internet-facing production capacity.

Population fixtures contain300 additional cases with eight synthetic messages each, plus300 preexisting messages in each of three measured conversations. Inbox pages are100 by default, and bounded history remains six graph messages/twenty session projection messages. The benchmark preserves actual response pagination and persistence. This is a larger bounded fixture, not a claim about million-message tenants.

The final2–4s model-inclusive objective remains unmet on the laptop-to-Supabase path. Local sub-second fixture overhead cannot establish that objective remotely or with real inference. Additional short transactions, serial authority exchanges, transport/driver waits, colocated topology and provider behavior remain material limits.

## Proposed colocated measurement — no provisioning performed

The accepted session-pooler endpoint is aws-1-eu-west-1.pooler.supabase.com:5432 (verify-full TLS, restricted resolv_app). Its regional subdomain indicates the existing Ireland/eu-west-1 deployment; no independent dashboard/control-plane region confirmation was available in this phase. Keep that limitation explicit. No region migration, new project, grant, schema or infrastructure change was made.

After separate owner approval, place one persistent API process and one worker near that existing endpoint, initially with deterministic models/tools and notifications disabled. Retain two connections per process and zero overflow:2×(1 API+1 worker)=4 application connections. Heartbeats share those pools. Reserve separately approved diagnostic/admin headroom; an illustrative two-connection reserve totals6, not an assumption that the provider grants that budget. Verify the actual pooler/per-role limit before deployment; observed server max_connections is not available application headroom.

Measure the same frozen synthetic workload and corpus from laptop-to-staging, local PostgreSQL16, and the proposed nearby API/worker. Record fresh/pooled connectivity, driver/SQL/commit/rollback/acquisition/hold stages, request queueing, CPU, errors and frontend transport separately. Keep TLS certificate validation, transaction-local tenant/deadline context, restricted role, bounded workers/admission and conservative staging concurrency1/2. Start with one worker execution slot; do not increase pools to mask serial exchanges. Real model-inclusive work needs separate cost approval.

Rollback should stop admission, drain owned executions, preserve receipts/workflow/outbox checkpoints and return to the reviewed application revision without database rollback (no migration added). Do not replay ambiguous external actions; reconcile idempotency/provider state. A forced process loss requires lease expiry/recovery and fresh persisted authority. The accepted Phase4A revision contains the documented policy bug and remains unqualified for production; rollback is a controlled staging procedure, not a production release recommendation.

No colocated host was provisioned, deployed or billed. This proposal is the measurement scope for owner review before any Phase4C implementation or infrastructure action.

## Final measured request stages

These are per-request means from successful warm new-conversation samples. Inclusive spans nest and overlap; do not add them. Exclusive spans remove their instrumented children. Full existing-conversation and other stage records are in stage-metrics.csv.

| Run | Stage | Observed N | Inclusive seconds | Exclusive seconds |
|---|---|---:|---:|---:|
| exact-after | db.commit | 10 | 0.0143 | 0.0143 |
| exact-after | db.execute | 10 | 0.0642 | 0.0642 |
| exact-after | db.rollback | 10 | 0.0021 | 0.0021 |
| exact-after | pool.acquire | 10 | 0.0056 | 0.0056 |
| exact-after | turn.begin_finalization | 10 | 0.0060 | 0.0000 |
| exact-after | turn.cleanup | 10 | 0.0026 | 0.0007 |
| exact-after | turn.context_hydration | 10 | 0.0000 | 0.0000 |
| exact-after | turn.persistence | 10 | 0.0019 | 0.0001 |
| exact-after | turn.queue_wait | 10 | 0.0000 | 0.0000 |
| exact-graph | db.commit | 10 | 0.0145 | 0.0145 |
| exact-graph | db.execute | 10 | 0.0666 | 0.0666 |
| exact-graph | db.rollback | 10 | 0.0021 | 0.0021 |
| exact-graph | orchestration.compiled_graph | 10 | 0.0120 | 0.0059 |
| exact-graph | pool.acquire | 10 | 0.0061 | 0.0061 |
| exact-graph | turn.begin_finalization | 10 | 0.0068 | 0.0000 |
| exact-graph | turn.cleanup | 10 | 0.0029 | 0.0008 |
| exact-graph | turn.context_hydration | 10 | 0.0000 | 0.0000 |
| exact-graph | turn.persistence | 10 | 0.0020 | 0.0001 |
| exact-graph | turn.queue_wait | 10 | 0.0000 | 0.0000 |
| exact-after-staging | db.commit | 2 | 2.0319 | 2.0319 |
| exact-after-staging | db.execute | 2 | 22.1729 | 22.1729 |
| exact-after-staging | db.rollback | 2 | 2.1525 | 2.1525 |
| exact-after-staging | pool.acquire | 2 | 4.1431 | 4.1431 |
| exact-after-staging | turn.begin_finalization | 2 | 1.5146 | 0.0000 |
| exact-after-staging | turn.cleanup | 2 | 0.7564 | 0.0022 |
| exact-after-staging | turn.context_hydration | 2 | 0.0001 | 0.0001 |
| exact-after-staging | turn.persistence | 2 | 0.1709 | 0.0003 |
| exact-after-staging | turn.queue_wait | 2 | 0.0000 | 0.0000 |

The staging samples spend most recorded time in SQL execution/driver waits, pool acquisition and transaction calls. This does not isolate physical network delay from driver/pooler/server costs. Process CPU and high-water RSS are available in request-metrics.csv; RSS is process-wide, not per-request allocation.

## Supplemental native cancellation cleanup

Each row is one injected synthetic cancellation with real PostgreSQL. `lease.release` measures the owner-conditional release transactions, including the capability lease outside `TurnExecution.close`. The smaller `turn.cleanup` span alone does not describe all resource-release cost. Fixture/assertion reads are included in whole-scenario profiles and are not mixed with API-only latency.

| Case | Lease releases | Total measured lease-release seconds |
|---|---:|---:|
| test_cancelled_turn_releases_both_owned_leases | 2 | 0.00533 |
| test_task_cancel_drains_blocking_provider | 1 | 0.00902 |
| test_repeated_task_cancellation_still_drains_worker | 1 | 0.00480 |

## Conditional latency budget

The observed local new-conversation median backend overhead is 0.125s with deterministic graph output. Subtracting that observation from the2–4s objective leaves approximately 1.88–3.88s for frontend transport, model inference and tools in an otherwise equivalent environment. This arithmetic is not a deployed or tail-latency budget. The measured laptop-to-Supabase backend path alone exceeds the complete objective and leaves no positive inference budget. Colocated measurement is required before assigning a real service SLO.
