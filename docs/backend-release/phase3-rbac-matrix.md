# Phase 3 route authorization inventory

124 method/path registrations, including framework docs/HEAD routes, are enumerated below and in phase3-route-inventory.json. Static mounted assets are public presentation files, not business authorization endpoints. Public widget config/session issuance is intentionally anonymous and tenant-path addressed; this path does not authorize a shopper to read existing customer data.

Private route-family gates: `security/principals.py:7`. Resource predicates remain in the original service/handler: cases/messages/interactions/workflows/approvals require authenticated tenant; customer operations additionally require capability/customer_ref; evidence and knowledge version access require tenant-owned parent resolution. Staff is not global ops. Ops target selection requires a separately authenticated ops session. Missing authentication is401/403 (browser owner redirect303); cross-tenant resource is normally404; invalid state409. DB GUC derives from the credential, not arbitrary JSON/header role values.

The machine inventory includes auth mechanism, allowed roles, tenant derivation, ownership, state requirement, mutation flag, denials, handler file/line and test references for every route. Per-resource business constraints are the handler source of truth. Generic state descriptors do not establish that every allowed-role/negative-state permutation was tested. Anonymous denials are parameterized for87 protected registrations. Positive/private evidence and representative cross-tenant cases are tested; exhaustive per-route positive/cross-tenant/error journeys remain UNVERIFIED rather than inferred from route existence.

| Method/path | Allowed role | Handler |
|---|---|---|
| GET /openapi.json | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1108 |
| HEAD /openapi.json | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1108 |
| GET /swagger | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1123 |
| HEAD /swagger | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1123 |
| GET /docs/oauth2-redirect | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1141 |
| HEAD /docs/oauth2-redirect | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1141 |
| GET /redoc | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1151 |
| HEAD /redoc | anonymous (logout optionally consumes owner cookie) | .venv/lib/python3.12/site-packages/fastapi/applications.py:1151 |
| GET /v1/knowledge/{document_id}/versions | owner / tenant supervisor | gateway/routers/knowledge_versions.py:24 |
| GET /v1/knowledge/{document_id}/active | owner / tenant supervisor | gateway/routers/knowledge_versions.py:33 |
| PUT /v1/knowledge/{document_id}/text | owner / tenant supervisor | gateway/routers/knowledge_versions.py:38 |
| PUT /v1/knowledge/{document_id}/pdf | owner / tenant supervisor | gateway/routers/knowledge_versions.py:51 |
| POST /v1/knowledge/{document_id}/restore | owner / tenant supervisor | gateway/routers/knowledge_versions.py:66 |
| POST /v1/desk/test/sessions | owner / tenant supervisor | gateway/routers/release.py:20 |
| POST /v1/desk/test/sessions/{session_id}/messages | owner / tenant supervisor | gateway/routers/release.py:37 |
| GET /v1/desk/test/sessions/{session_id}/evidence | owner / tenant supervisor | gateway/routers/release.py:46 |
| POST /v1/desk/test/sessions/{session_id}/reset | owner / tenant supervisor | gateway/routers/release.py:56 |
| GET /v1/desk/dashboard | owner / tenant supervisor | gateway/routers/release.py:67 |
| POST /v1/knowledge/text | owner / tenant supervisor | gateway/routers/release.py:91 |
| GET /v1/knowledge/capabilities | owner / tenant supervisor | gateway/routers/release.py:101 |
| POST /v1/desk/activation | owner / tenant supervisor | gateway/routers/release.py:108 |
| POST /v1/desk/order-check-requests | owner / tenant supervisor | gateway/routers/release.py:125 |
| GET /v1/desk/order-check-requests | owner / tenant supervisor | gateway/routers/release.py:148 |
| PUT /v1/desk/setup | owner / tenant supervisor | gateway/routers/release.py:157 |
| GET /v1/approvals | owner / tenant supervisor | gateway/routers/approvals.py:67 |
| POST /v1/approvals/{task_id}/approve | owner / tenant supervisor | gateway/routers/approvals.py:83 |
| POST /v1/approvals/{task_id}/reject | owner / tenant supervisor | gateway/routers/approvals.py:107 |
| GET /v1/workflows/{run_id} | owner / tenant supervisor | gateway/routers/workflows.py:34 |
| GET /v1/cases/{case_id} | owner / tenant supervisor | gateway/routers/cases.py:34 |
| GET /v1/interactions | owner / tenant supervisor | gateway/routers/intelligence.py:47 |
| GET /v1/cases/{case_id}/timeline | owner / tenant supervisor | gateway/routers/intelligence.py:73 |
| GET /v1/analytics/intents | owner / tenant supervisor | gateway/routers/intelligence.py:84 |
| GET /v1/cases/{case_id}/copilot | owner / tenant supervisor | gateway/routers/copilot.py:41 |
| POST /v1/sessions | widget / tenant supervisor | gateway/routers/sessions.py:36 |
| POST /w/{tenant}/session | anonymous (logout optionally consumes owner cookie) | gateway/routers/sessions.py:55 |
| GET /ops | anonymous (logout optionally consumes owner cookie) | gateway/routers/ops.py:21 |
| POST /v1/ops/login | anonymous (logout optionally consumes owner cookie) | gateway/routers/ops.py:28 |
| GET /widget.js | anonymous (logout optionally consumes owner cookie) | gateway/routers/widget.py:12 |
| GET /w/{tenant}/config | anonymous (logout optionally consumes owner cookie) | gateway/routers/widget.py:21 |
| POST /v1/desk/support | owner / tenant supervisor | gateway/routers/desk.py:27 |
| GET /v1/desk/settings | owner / tenant supervisor | gateway/routers/desk.py:65 |
| PUT /v1/desk/settings | owner / tenant supervisor | gateway/routers/desk.py:81 |
| GET /v1/desk/cases | owner / tenant supervisor | gateway/routers/desk.py:145 |
| GET /v1/desk/cases/{case_id} | owner / tenant supervisor | gateway/routers/desk.py:155 |
| POST /v1/desk/cases/{case_id}/reply | owner / tenant supervisor | gateway/routers/desk.py:195 |
| POST /v1/desk/cases/{case_id}/action | owner / tenant supervisor | gateway/routers/desk.py:231 |
| GET /v1/desk/automations | owner / tenant supervisor | gateway/routers/desk.py:260 |
| POST /v1/desk/automations/{action}/toggle | owner / tenant supervisor | gateway/routers/desk.py:272 |
| GET /v1/desk/quality | owner / tenant supervisor | gateway/routers/desk.py:292 |
| GET /v1/desk/setup | owner / tenant supervisor | gateway/routers/desk.py:313 |
| POST /v1/customer/verification | customer capability | gateway/routers/customer.py:54 |
| POST /v1/customer/verification/{challenge_id} | customer capability | gateway/routers/customer.py:97 |
| GET /v1/customer/cases/{case_id}/messages | customer capability | gateway/routers/customer.py:127 |
| POST /v1/customer/cases/{case_id}/evidence | customer capability | gateway/routers/customer.py:136 |
| GET /v1/customer/evidence/{evidence_id} | owner / tenant supervisor | gateway/routers/customer.py:158 |
| GET /v1/customer/session | customer capability | gateway/routers/customer.py:171 |
| POST /v1/customer/cases/{case_id}/handoff | customer capability | gateway/routers/customer.py:178 |
| GET / | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:127 |
| GET /docs | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:132 |
| GET /login | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:137 |
| POST /login | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:144 |
| GET /signup | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:173 |
| POST /signup | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:180 |
| POST /logout | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:213 |
| GET /app | owner | gateway/routers/console.py:222 |
| GET /app/inbox | owner | gateway/routers/console.py:228 |
| GET /app/cases/{case_id} | owner | gateway/routers/console.py:241 |
| GET /app/approvals | owner | gateway/routers/console.py:299 |
| POST /app/approvals/{task_id}/approve | owner | gateway/routers/console.py:327 |
| POST /app/approvals/{task_id}/reject | owner | gateway/routers/console.py:332 |
| GET /app/sandbox | owner | gateway/routers/console.py:337 |
| POST /app/sandbox/send | owner | gateway/routers/console.py:370 |
| POST /app/sandbox/run | owner | gateway/routers/console.py:389 |
| POST /app/sandbox/voice | owner | gateway/routers/console.py:434 |
| GET /app/knowledge | owner | gateway/routers/console.py:456 |
| POST /app/knowledge/upload | owner | gateway/routers/console.py:469 |
| POST /app/knowledge/{snapshot_id}/delete | owner | gateway/routers/console.py:489 |
| POST /app/knowledge/{snapshot_id}/reingest | owner | gateway/routers/console.py:499 |
| POST /app/knowledge/sample | owner | gateway/routers/console.py:509 |
| GET /app/connections | owner | gateway/routers/console.py:519 |
| POST /app/connections/{provider} | owner | gateway/routers/console.py:536 |
| POST /app/connections/{provider}/test | owner | gateway/routers/console.py:551 |
| GET /app/install | owner | gateway/routers/console.py:586 |
| POST /app/install/test-key | owner | gateway/routers/console.py:592 |
| POST /app/install/rotate-test-key | owner | gateway/routers/console.py:603 |
| POST /app/install/purge | owner | gateway/routers/console.py:614 |
| POST /app/install/live-key | owner | gateway/routers/console.py:620 |
| POST /app/install/webhook | owner | gateway/routers/console.py:635 |
| POST /app/install/kill | owner | gateway/routers/console.py:645 |
| POST /app/install/live | owner | gateway/routers/console.py:654 |
| GET /privacy | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:674 |
| POST /privacy/delete | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:679 |
| GET /terms | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:688 |
| GET /pricing | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:693 |
| GET /status | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:698 |
| GET /support | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:703 |
| POST /support | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:708 |
| GET /w/{tenant} | anonymous (logout optionally consumes owner cookie) | gateway/routers/console.py:714 |
| GET /v1/me | owner / tenant supervisor | gateway/routers/control.py:25 |
| POST /v1/chat | customer / permitted tenant credential | gateway/routers/control.py:69 |
| POST /v1/sandbox/run | owner / tenant supervisor | gateway/routers/control.py:159 |
| POST /v1/knowledge | owner / tenant supervisor | gateway/routers/control.py:187 |
| GET /v1/knowledge | owner / tenant supervisor | gateway/routers/control.py:209 |
| DELETE /v1/knowledge/{snapshot_id} | owner / tenant supervisor | gateway/routers/control.py:215 |
| POST /v1/webhooks | owner / tenant supervisor | gateway/routers/control.py:228 |
| GET /v1/webhooks | owner / tenant supervisor | gateway/routers/control.py:239 |
| POST /v1/tenant/kill | owner / tenant supervisor | gateway/routers/control.py:245 |
| POST /v1/tenant/restore | owner / tenant supervisor | gateway/routers/control.py:254 |
| GET /v1/auth/session | owner | gateway/routers/authentication.py:59 |
| POST /v1/auth/forgot-password | anonymous (logout optionally consumes owner cookie) | gateway/routers/authentication.py:66 |
| POST /v1/auth/reset-password | anonymous (logout optionally consumes owner cookie) | gateway/routers/authentication.py:76 |
| POST /v1/auth/password | owner | gateway/routers/authentication.py:83 |
| POST /v1/ops/logout | ops | gateway/routers/authentication.py:93 |
| GET /v1/ops/session | ops | gateway/routers/authentication.py:100 |
| POST /v1/desk/pause | owner / tenant supervisor | gateway/routers/security_operations.py:49 |
| POST /v1/ops/brands/{tenant}/pause | ops | gateway/routers/security_operations.py:57 |
| POST /v1/ops/order-check-requests/{identity}/decision | ops | gateway/routers/security_operations.py:65 |
| GET /metrics | dedicated metrics token | gateway/main.py:388 |
| GET /ready | anonymous (logout optionally consumes owner cookie) | gateway/main.py:399 |
| GET /health | anonymous (logout optionally consumes owner cookie) | gateway/main.py:417 |
| GET /interactions/recent | owner / tenant supervisor | gateway/main.py:440 |
| GET /interactions/conversation/{conversation_id} | owner / tenant supervisor | gateway/main.py:462 |
| POST /chat | customer / permitted tenant credential | gateway/main.py:1119 |
| POST /chat/stream | customer / permitted tenant credential | gateway/main.py:1149 |

Legacy changes: /app/install/live and /app/install/purge deliberately403 after owner authentication; browser consoles cannot turn shared ops passwords into live tool access or destructive purge. Public support/deletion forms collect requests only and do not execute deletion. Do not treat intake receipt as authorized destructive action. Team invitation/membership lifecycle is not implemented.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
