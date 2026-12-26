# Phase4A benchmark results

Actual requests, code modes, source hashes and per-sample wall/CPU/SQL/stage measurements remain in evidence/phase4a/*/benchmark.json. The inventory excludes failed/incomplete runs from comparisons and preserves their status. Warm summaries do not include first-use requests. Concurrency throughput uses successful requests divided by the measured batch wall time, not inverse median latency.

| Environment | Operation | Warm N before/after | P50 before s | P50 after s | SQL before/after | Transactions before/after |
| --- | --- | --- | --- | --- | --- | --- |
| sqlite | new_conversation | 3/3 | 0.109 | 0.087 | 47/40 | 32/26 |
| sqlite | existing_conversation | 3/3 | 0.092 | 0.079 | 40/35 | 28/24 |
| sqlite | knowledge_retrieval | 3/3 | 0.002 | 0.002 | 2/1 | 1/1 |
| sqlite | authentication | 3/3 | 0.038 | 0.015 | 18/4 | 3/1 |
| sqlite | dashboard | 3/3 | 0.042 | 0.026 | 27/12 | 6/3 |
| sqlite | inbox | 3/3 | 0.048 | 0.029 | 42/9 | 6/3 |
| local | new_conversation | 3/3 | 0.142 | 0.12 | 90/77 | 34/28 |
| local | existing_conversation | 3/3 | 0.195 | 0.142 | 77/68 | 30/26 |
| local | knowledge_retrieval | 3/3 | 0.006 | 0.003 | 3/2 | 1/1 |
| local | authentication | 3/3 | 0.037 | 0.012 | 21/5 | 3/1 |
| local | dashboard | 3/3 | 0.081 | 0.021 | 33/15 | 6/3 |
| local | inbox | 3/3 | 0.07 | 0.02 | 48/12 | 6/3 |
| staging | new_conversation | 1/1 | 32.701 | 24.346 | 92/77 | 34/28 |
| staging | existing_conversation | 1/1 | 29.732 | 22.386 | 81/68 | 30/26 |
| staging | knowledge_retrieval | 1/1 | 0.897 | 0.916 | 3/2 | 1/1 |
| staging | authentication | 1/1 | 4.55 | 1.222 | 21/5 | 3/1 |
| staging | dashboard | 1/1 | 10.03 | 4.022 | 33/15 | 6/3 |
| staging | inbox | 1/1 | 10.655 | 3.404 | 42/12 | 6/3 |
| staging-primary | existing_conversation | 2/2 | 32.851 | 23.25 | 79/70 | 30/26 |
| staging-primary | new_conversation | 2/2 | 34.591 | 25.989 | 92/78 | 34/28 |
| staging-final | authentication | 1/1 | 4.55 | 1.232 | 21/5 | 3/1 |
| staging-final | existing_conversation | 1/1 | 29.732 | 26.827 | 81/68 | 30/26 |
| staging-final | new_conversation | 1/1 | 32.701 | 29.795 | 92/77 | 34/28 |

Full eleven-workload matrix includes new/existing conversation, policy/follow-up, human-owned, handoff, merchant Test, authentication, dashboard, inbox and retrieval. SQLite is development mode; native PostgreSQL and Supabase use production application behavior. Initial setup, capability creation and independent verification are not hidden inside a differently named measured operation. Canonical full local matrices run sequentially; earlier concurrent-with-regression exploratory observations remain labeled separately. Minute-window rate-limit insertion and lease cold paths explain small count variations and are not disabled.

Local concurrency1/2/4/8 and conservative staging1/2 use independent conversations and the same bounded pool. Actual requests/errors/p50/p95/max/throughput/pool occupancy are in concurrency-metrics.csv. This is ASGI qualification traffic, not an external load generator or production capacity certification. Small-N P95 is an observed order statistic only; P99 is not reported. Process CPU under concurrent requests is process-wide and not additive per-request CPU.

The Phase3A38.348/33.174s observations and current pilots remain distinct. Later final-code verification measured29.795s new/26.827s existing (one warm sample each), slower than the earlier25.989/23.250s repeated medians. Both are reported; temporal/transport variability prevents attributing a precise latency share to code alone. Initial staging comparisons showed roughly27–33s before and22–25s after; the final tables record actual rerun values rather than replacing historical evidence. Local native overhead is sub-second in these fixtures. Remote overhead remains well above2–4s before actual model execution, so the intended customer-facing SLO is NOT achieved. A2–4s budget has no room for model time on the measured WSL-to-staging path. Local results show feasibility of low overhead in a nearby environment, not a cloud deployment guarantee.

Model inference, GPU execution, real SMTP, Shopify and Stripe are NOT EXECUTED. Double invocation cost and actual SQL/retrieval/persistence are measured. A real compiled-graph policy-answer journey remains blocked by the independently reproduced zero-threshold escalation; it cannot be promoted by successful double-based timings.

Standalone SVG charts and the interactive performance-overview.html are generated from before-after.json, not manually entered values. SQL/transaction/checkouts and all timing components are in CSV/JSON for independent review.

Runtime OpenAPI generated at the accepted checkpoint equals the optimized runtime schema exactly (openapi-runtime-compatibility.json). The older frontend handoff artifact has extra manual authentication/CSRF annotations; its byte mismatch is preexisting enrichment, not a new route/DTO change. Accepted handoff files remain unchanged.

Region: the pinned accepted session-pooler endpoint is aws-1-eu-west-1.pooler.supabase.com:5432, verify-full, PostgreSQL17.12. Official region documentation maps eu-west-1 to Ireland; the official pooler guide says its regional subdomain follows deployment region. No database custom region setting was exposed; independent dashboard/control-plane verification was unavailable. This limitation is explicit. Recommend locating persistent API and workers near the existing database endpoint before assuming the WSL path represents deployed latency, subject to separate infrastructure approval. No region/project/data migration was performed. Sources retrieved2026-12-26: [Supabase regions](https://supabase.com/docs/guides/platform/regions) and [pooler configuration](https://supabase.com/kb/troubleshooting/how-do-i-update-connection-pool-settings-in-my-dashboard-wAxTJ_).
