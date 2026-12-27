# Phase4A qualification and owner review

Accepted baseline reproduced:346 full tests,297 scoped tests and10 deterministic scenarios, plus local restricted-role and Supabase004/security checks. Preserved local checkpoint:7cd961ce56696e2d2748ce931a29e4c88aa897e0; accepted d360db6/805e986 remain ancestors. No original developer-database bytes were modified; its preexisting tracked diff remains excluded.

Final application regression:356 full tests PASS;307 scoped tests +10 deterministic scenarios PASS, unauthorized_side_effect=0. Optional HTTP/multi/retrieval gate evaluations remain SKIPPED/NOT EXECUTED. These counts are pytest scopes, not database group counts. Native PostgreSQL checker/security/migration-recovery execution status is recorded in final-postgres-commands.json and final-postgres-security.json; no SQLite substitution.

Hosted execution currently recorded:

| Scope | Run | Status | Groups |
| --- | --- | --- | --- |
| baseline-supabase-security | p3a_2c0df1431309-security.json | PASS | 8 |
| final-supabase-security | p3a_e393a1bb8ad0-security.json | PASS | 8 |
| final-supabase-security-allowlist | p3a_78aea9c17a95-security.json | PASS | 8 |
| final-product-journeys | p2b_007ff9b34a16-qualification.json | PASS | 10 |

If a final hosted scope is absent or INCOMPLETE it is NOT EXECUTED/IN PROGRESS, never inferred from an older baseline. Read the final command/qualification manifests alongside this report. Product/security runners use resolv_app on the pinned project, synthetic invalid-domain accounts, actual RLS/transactions and deterministic graph/model/tools. Worker startup/TEST restart and approval/outbox/quota/knowledge races are distinct from performance observations. No remote DDL or privilege change is applied. Dedicated pool-local/staging probes confirm physical backend reuse, tenant/customer GUC reset, bounded capacity timeout and recovery; normal SQL deadline remains20s. Actual benchmark persistence audits count stored messages/interactions and verify zero TEST notification jobs. A separate PostgreSQL17 Python-process TEST resumption check also passes with a deterministic step boundary.

Implementation includes scoped read authentication, consolidated tenant reads and short UOWs, removal of refresh-only transactions, bounded inbox projection and one-query active retrieval. Existing write authority, CSRF, RLS, provenance, quota, receipt/outbox, approval and lease controls remain. Tests include new revocation/expiry/domain checks, projection equivalence/tenant rejection, rollback injection and value-free profiling.

Performance qualification remains PARTIAL: native fixture overhead is sub-second and measured SQL/transaction reductions are substantial, but remote latency is still well above2–4s and small sample tails/load are not production-qualified. The additional actual compiled-graph policy-answer probe FAILS identically before/after because zero default refund threshold escalates a policy question. That P0 correctness blocker was not hidden, bypassed or altered in a performance phase. Successful fixed-graph synthetic journeys do not certify that full journey.

Remaining bottlenecks: sequential durable security/persistence interactions, pre-ping/driver waits over the remote path, repeated customer authority checks at write boundaries, large-tenant dashboard/corpus hydration not load-qualified, and unqualified deployed-region/network topology. Historical plaintext-key reconciliation and actual frontend integration remain independently open. SMTP/provider execution remains disabled.

## Proposed Phase4B — not implemented

1. Obtain owner decision on the preexisting zero-threshold policy-escalation blocker; add a real compiled-graph deterministic policy journey before declaring policy-answer performance qualified. Keep financial authorization independent.
2. Design turn-scoped customer/context hydration with explicit fresh mutable-authority boundaries; preserve revoke/pause/ownership semantics and lease fencing under concurrent changes.
3. Implement bounded admission, deadlines/cancellation and ownership/fencing qualification as a separate approved runtime slice; never hold DB locks through model/provider waits.
4. Approve a colocated API/worker/database measurement plan before provisioning anything; establish real model-inclusive budgets separately with explicit cost approval.
5. Expand independent load/tail/large-tenant tests and connection-budget planning; no Redis/pool increase without evidence and approval.

Files/source changes and exact commands are indexed under evidence/phase4a; benchmark bodies/raw session IDs are not published. Seven Phase4A reports plus computed JSON/CSV/SVG/HTML are provided. No further phase is authorized by this work.

PHASE4A IMPLEMENTATION: COMPLETE for targeted backend-overhead corrections; full policy-answer journey remains BLOCKED.

PHASE4A PERFORMANCE QUALIFICATION: PARTIAL.

ACTUAL COMPILED-GRAPH POLICY JOURNEY: FAIL — confirmed preexisting blocker.

PRODUCTION READINESS: UNQUALIFIED.

Stopped for owner review; no Phase4B/4C implementation or deployment.

Final verification index: [qualification summary](evidence/phase4a/qualification-summary.json), [preservation](evidence/phase4a/preservation.json), [commands](evidence/phase4a/commands.md), [changed sources](evidence/phase4a/changed-source-inventory.json), [all generated files](evidence/phase4a/file-inventory.json). Tests passed356 full/307 scoped +10 scenarios. Later final-code timings29.795s new/26.827s existing are retained alongside the earlier repeated medians; neither meets the objective. Runtime OpenAPI compatibility PASS; preexisting handoff annotation enrichment remains distinct.
