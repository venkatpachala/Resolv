# Phase3A bounded performance baseline

Commands: `uv run --frozen python -m evaluation.profile_phase3a --target staging --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-writes`; local counterpart uses --target local and the private POSTGRES_TEST_ADMIN_URL. Remote profiling began after004 migration and the main hosted security runner passed. Existing30–36s mocked-chat evidence is preserved; no security bypass or runtime rewrite is performed.

| Operation | Local wall s | Supabase wall s | Remote SQL statements | Transactions | Pool checkouts | Remote execute/driver s |
|---|---|---|---|---|---|---|
| authentication_only | 0.075 | 6.095 | 21 | 3 | 3 | 4.891 |
| new_session_chat | 0.164 | 38.348 | 94 | 34 | 34 | 24.890 |
| existing_session_chat | 0.081 | 33.174 | 77 | 30 | 30 | 21.145 |
| dashboard | 0.028 | 9.780 | 33 | 6 | 6 | 7.433 |
| inbox | 0.029 | 9.572 | 30 | 6 | 6 | 7.183 |
| knowledge_retrieval_service | 0.002 | 1.226 | 3 | 1 | 1 | 0.826 |

Evidence: performance-local.json and performance-staging.json; performance-chart.html. Both use identical deterministic graph output, real tenant-authorized retrieval/persistence and per-process pool_size2/max_overflow0. Remote uses PG17.12 verify-full session pooling; local uses disposable PG16.16 without TLS. One observation per operation, not P95/throughput/load evidence. Customer capability is issued before measuring new-session chat; that label measures the first chat/case creation path, not the complete session-issuance API. Knowledge retrieval is a service call, not an invented HTTP endpoint.

The statement counts match across local/remote for these operations. Remote new/existing chat use94/77 statements and34/30 transactions, with24.890/21.145s in SQL execute/driver waits and38.348/33.174s total wall time. These measurements establish substantial execute/driver time and repeated transaction work. They do not isolate network latency, commit/rollback, connection/TLS time or server execution independently and cannot establish one exclusive cause. Acquisition timing is deliberately null because it was not instrumented. Do not interpret null as zero.

P0 Phase4 investigation remains open: measure transaction boundary/connection/network components, query plans under representative load, duplicated authorization work and sequential round trips. Any optimization must retain revocation, tenant context, ownership and transaction guarantees. No Phase4 rewrite has begun. The bounded profiler itself is qualification instrumentation only.
