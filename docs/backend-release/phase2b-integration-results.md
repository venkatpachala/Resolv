# Phase 2B application integration results

Final source evidence: evidence/phase2b/p2b_0b77cbed84e2-qualification.json. All10 qualification groups PASS. These are actual PostgreSQL17.12 operations through the session pooler and real FastAPI ASGI handlers. They are not an externally deployed HTTP/browser/load test. Only probabilistic graph/model output and provider tool/delivery boundaries are doubled.

Command: `uv run --frozen python -m evaluation.qualify_supabase_phase2b --project-ref ivoguqhmqfpjaobhardk --authorize-synthetic-writes`. After correcting the notification fixture, reran affected components with the same command plus `--resume-run p2b_0b77cbed84e2`. Previously executed passing checks are explicitly listed in the resume metadata; their original measurements/results are retained. The before-resume JSON and failing log remain available. Security/catalog checks reran on resume. This is not a claim of one uninterrupted zero-failure initial run.

| Check | Expected | Actual/status | Duration | Evidence/limits |
|---|---|---|---|---|
| restricted_role_schema_data_api_security | Restricted runtime, exact schema, FORCE RLS and no Data API exposure | **PASS**: {"application_startup_schema": "PASS", "role": "NOSUPERUSER NOBYPASSRLS", "rls_tables": 31, "tables": 38, "triggers": 14, "data_api_exposure": "none observed"} | 12.145s | qualification JSON checks.restricted_role_schema_data_api_security |
| synthetic_fixture_seed | Isolated uniquely identified synthetic tenants | **PASS**: {"tenant_count": 2, "api_keys": "hash persisted; raw reveal removed"} | 12.137s | qualification JSON checks.synthetic_fixture_seed |
| tenant_and_parent_isolation | Cross-tenant/missing-context reads/writes denied; valid same-tenant success; internal info protected | **PASS**: {"cross_tenant_read_update_insert": "denied", "orm_and_raw_parent": "denied", "api_auth_role_tenant": "PASS"} | 38.959s | qualification JSON checks.tenant_and_parent_isolation |
| pool_timeout_reset | Same backend reused, GUC cleared and timeout canceled/recovered | **PASS**: {"sqlstate": "57014", "same_backend_reused": true, "tenant_reset": true, "runtime_timeout": "20s", "runtime_pool_size": 2, "max_overflow": 0} | 7.255s | qualification JSON checks.pool_timeout_reset |
| provenance_raw_sql | TEST/LIVE/LEGACY retained; raw mutation rejected; TEST email suppressed | **PASS**: {"persisted_scopes": ["TEST", "LIVE", "LEGACY"], "raw_updates": "denied", "TEST_notification": "not enqueued"} | 22.301s | qualification JSON checks.provenance_raw_sql |
| api_journeys_A_B_D | Real API/profile/setup/activation/shopper/handoff/reply/history/resolution/Test reset | **PASS**: {"A": "profile/knowledge/Test/setup/activation PASS", "B": "shopper/chat/handoff/takeover/reply/history/resolve PASS", "D": "Test evidence/reset/live isolation PASS", "evidence_count": 1} | 159.5s | qualification JSON checks.api_journeys_A_B_D |
| knowledge_journey_C | PDF/text replacement, failed candidate preserves active, restore and active-only retrieval | **PASS**: {"C": "replacement/failed PDF retains active/restore/active-only retrieval PASS", "searchable_pdf": "PASS", "cross_tenant_versions": "404"} | 38.987s | qualification JSON checks.knowledge_journey_C |
| concurrency_and_journey_F | Two independent requests/sessions, exact stored-state and conflict semantics | **PASS**: {"handoff": "one id", "reply": "one message/receipt/outbox, payload conflict409", "rollback": "no partial message/receipt; retry succeeds", "F_order_intake": "one pending row, disabled", "quota": "last slot consumed once", "evidence": "four to five,200/400", "approval": "200/409", "replacement": "200/409,revision2", "concurrency": 2} | 79.559s | qualification JSON checks.concurrency_and_journey_F |
| verified_workflow_journey_E | Persisted challenge confirmed; only mock read-only order tool executes | **PASS**: {"E": "persisted synthetic verification challenge confirmed; mocked read-only order workflow succeeded", "email": "not sent", "provider": "double, one call"} | 51.968s | qualification JSON checks.verified_workflow_journey_E |
| worker_startup_connection_budget | Production validation/schema/heartbeat/scan succeed with bounded pool; delivery held | **PASS**: {"startup": "production validation/schema/heartbeat/tenant scan PASS", "delivery": "held by explicit test double", "application_connections_observed": 2, "database_max_connections": "60", "runtime_pool": 2, "overflow": 0} | 22.016s | qualification JSON checks.worker_startup_connection_budget |

## Journeys and backend contracts

A: Merchant profile and plain-text policy ingest -> actual merchant Test turn -> persisted acceptance/explicit installation skip -> activation. Activation returns financial_actions_enabled=false and order_checks_enabled=false. No widget installation detection is claimed.

B: Public server-created shopper capability -> buffered policy turn -> handoff on existing case -> operator action `claim` (the existing API name for takeover) -> idempotent reply -> customer message retrieval -> resolve. Handoff/contact is not verified identity. Notifications are persisted/queued, not delivered.

C: Replace text policy -> malformed searchable-PDF candidate returns400 without changing revision/active pointer -> restore prior version -> only active authorized content retrieved. A real valid searchable PDF was also parsed/stored/retrieved. Foreign tenant version access returns404.

D: Merchant Test session -> real persisted turn/evidence -> reset expires that exact capability -> old Test entry returns404 -> Test case excluded from live inbox/dashboard and denied through live customer capability. Source test evidence contains one citation with **historical_unstructured** projection and no chunk IDs; complete structured message/document/chunk evidence projection remains a retained limitation. No identifiers were fabricated.

E: Synthetic pre-provisioned verification challenge confirmed through the actual customer endpoint -> verified ownership persisted -> order_status workflow/steps persisted using one deterministic mock order tool. Challenge creation/email/provider acquisition was not qualified. The synthetic tenant's temporary order_status automation flag was reset false; no provider connection/live read was enabled.

F: Concurrent order-check intake/replay produces one pending row and enabled=false. No privileged approval endpoint was introduced or executed to fake an integration.

## Stored-state checks and failures retained

- Source handoff cases use row locks; duplicates return one handoff id/event, conflicting contacts200/409.
- Reply key replay gives one message/receipt/reply email, different payload409. An injected exception after enqueue rolls back the complete transaction. The exact outbox id set is unchanged, preserving the separate legitimate handoff job. Retry stored counts: two operator messages, two receipts, three expected pending jobs (one handoff/two replies), recorded in reply-retry-stored-counts.json.
- Quota last slot consumed once, stored total2. Evidence four->five attachments,200/400. Approval race200/409 with one decision/actor/time; no actual refund workflow executes. Document race200/409, revision2/two versions.
- Additional actual20s cancellation uses pg_sleep(21),57014,20.310s and SELECT1 recovery (runtime-20s-cancellation.json). Engine50ms probe tests pooled cancellation/reset too. These are distinct measurements.
- Actual process restart on PostgreSQL17 retains TEST, forces mock mode despite forged-live workflow input, persists TEST interaction and suppresses email (persisted-test-restart.json). Its step implementation is a deterministic boundary double, not real provider work.
- The worker main --once path runs production validation/schema checks, registers mock tools, writes heartbeat and scans tenants. Dispatch is deliberately held by a test double. Observed app connections2, database max_connections60; no comprehensive pooler quota/load guarantee.

Engineering failures preserved: initial grant-wrapper TypeError; inherited/global default EXECUTE exposure; missing daily_usage sequence USAGE; catalog privilege-query predicate ordering; a LEGACY fixture incorrectly using the new LIVE-session constructor; invalid takeover action instead of claim; and an outbox fixture assuming no handoff notification. Corrections changed provisioning/evaluators, not tenant/provenance security controls or accepted migrations. See attempt logs/JSON, data-api-before-function-correction.json, outbox-count-diagnostic.json and p2b_0b77cbed84e2-before-resume.json.

## Frontend handoff and limitations

No route, DTO or response semantics changed during Phase2B. phase2b-openapi.json exports current contracts. phase2b-response-fixtures.json contains actual synthetic response examples. Existing V3 coverage statuses are retained in capability-manifest.json; new database qualification metadata does not turn PARTIAL frontend workflows into IMPLEMENTED.

Observed buffered chat HTTP turns took roughly30–36s from WSL to the EU database even with graph output doubled. No latency SLA, provider quality, SMTP delivery, actual installation, live Shopify/Stripe, Supabase hosted PITR, external deployment or production qualification is claimed. Security/operations/comprehensive reliability work remains for owner-approved later phases.
