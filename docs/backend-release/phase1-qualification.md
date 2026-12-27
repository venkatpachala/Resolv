# Phase 1 qualification — PARTIAL / UNQUALIFIED

## Independent workspace and preflight

/home/venkat/projects/D2C-backend-release is an independent canonical clone, feature branch feat/backend-release, base 6754fbaa32c168d4b216d61741ccdd0c77ae6722. Live upstream main was verified unchanged from accepted Phase0 SHA. Target directory was absent before clone. Original /home/venkat/projects/D2C was only read for sanitized audit references; no branch/index/ML code/dependency/environment/artifact changes made there. No .env, credentials, model files or customer DB copied. Independent .venv installed 94 canonical locked packages; canonical pyproject.toml/uv.lock unchanged.

Audited original HEAD vs upstream main has no changes under the audited backend source directories (evidence/phase1-reconciliation-original.txt empty). Essential audited capabilities retained. PR2 head differs in documented later integration/deployment/doc/frontend changes (evidence/phase1-reconciliation-pr2.txt); it was not merged. Read accepted Phase0 matrix, manifest and backlog, and retained sanitized copies under phase0-reference/. Design reference remains separate detached PR8 head c8be4209f00fad31cf5904b1ff4e399b04e779b2. No PR8 merge into backend or main.

## Actual commands and results

| Check | Result |
|---|---|
| uv sync --frozen | Success; independent .venv, 94 packages, canonical lock unchanged |
| Preflight uv run --frozen pytest -q -rs | 185 passed, 2685 warnings, 11.08 s; zero failures/skips/xfails/xpasses reported |
| Preflight deterministic release gate | PASS; see preflight gate log; HTTP goldens/multi/retrieval skipped |
| Final full suite | 207 passed, 2985 warnings, 5.28 s; zero failures/skips/xfails/xpasses reported |
| Final release gate | 158 scoped tests passed, 2019 warnings, 3.93 s; S001–S010 PASS; unauthorized_side_effect=0 |
| Git diff --check | Passed |
| OpenAPI export | Exported phase1-openapi.json with isolated in-memory database URL |
| PostgreSQL integration | NOT EXECUTED: Docker reports unavailable WSL integration; no qualified dedicated PostgreSQL instance |
| SMTP/Shopify/provider delivery, paid model evaluation | NOT EXECUTED |
| HTTP goldens, multi-turn HTTP goldens, retrieval evaluation | SKIPPED, not counted as passes |

Logs under evidence/phase1-*.log. Test fixtures force synthetic temporary DB/mock tools and prohibit paid model invokes. Release gate parent used fresh temporary SQLite, mock tools, LIVE_REFUNDS_ENABLED=0, dummy model credential, no Pinecone credential, no embeddings, HTTP eval flags disabled. All external model/provider IO in new tests uses deterministic doubles; queued email is not sent. New release-gate artifact retained in evaluation/reports/. No production infrastructure, push or merge occurred. Full suite includes no Resolv Edge tests, because that separate research workspace was neither copied nor altered.

## Implemented slices and evidence

- Profile/setup safe config: test_profile_setup_and_safe_config. Stored fields survive new SQL sessions; full restart/browser journey not certified.
- Handoff/inbox/reply/resolve: test_handoff_reply_resolution_and_duplicate_safety; no identity grant from contact; same logical reply uses receipt; test_queued_reply_is_not_reported_delivered inspects pending jobs.
- Tenant/staff boundaries: test_tenant_and_role_boundaries and parameterized test_new_merchant_routes_require_staff. Basic auth present from first implementation; not a complete security assessment.
- Pagination: test_stable_pagination_and_cursor_scope; created_at/id ordering avoids duplicates after new insertion; no claim of snapshot pagination.
- Test provenance/mock/no notifications/reset: test_test_provenance_isolation_reset_and_no_delivery and test_test_workflow_and_message_provenance_survives_new_session. Fresh SQL session verifies persistence, not process crash recovery. No destructive LIVE reset.
- Text/activation/quota/intake: test_text_activation_usage_and_order_intake. Existing retriever reads normalized SQL chunks; capability flags remain disabled for missing lifecycle/provider paths.
- Migration: test_provenance_migration_upgrade_is_replay_safe covers synthetic old schema/data and replay. Existing test_pilot_migration_applies_once covers fresh ledger replay. PostgreSQL actual migration unexecuted.
- Evidence: test_structured_evidence_never_crosses_tenant verifies available snapshot/chunk projection; historical strings explicitly unstructured.

## Known limitations / remaining Phase1 work

This is a reviewable partial implementation, not completion of every requested vertical slice or a production qualification:

1. Setup is server-derived and persistent via profile/policy data but cannot complete: installation detection unavailable, test acceptance prerequisite not fully defined; no complete wizard journey. Logo path unsupported.
2. Existing extended desk replies/list/detail and buffered Test metadata retain partially untyped legacy DTOs. OpenAPI and additive error handler do not yet normalize all direct JSONResponse/legacy errors. Unexpected provider failure behavior requires further audit.
3. Test provenance has synthetic coverage, but every legacy transport/worker resume and PostgreSQL isolation needs qualification. Existing LEGACY cases are exposed as such in merchant inbox and excluded from LIVE dashboard. Historical daily usage is unverified; no retroactive relabeling. No full process restart/worker failure simulation.
4. Structured evidence only exists where server prefetched-doc metadata was persisted. Missing/deleted snapshots and historical string citations cannot supply exact excerpts. No invention of identifiers. Evidence approval and Test API mapping still need Pritam review.
5. Notifications are atomically queued with business changes but actual SMTP delivery unqualified. Handoff replay returns originally queued notification status; merchant detail deliveries is authoritative current outbox status. Legacy replies without Idempotency-Key remain non-idempotent. Cross-process SQLite races/fencing remain unqualified.
6. Knowledge edit/replacement/version listing/restore, semantic coverage and store import disabled/unimplemented. Text reingest refuses without deleting existing content. Text uses sparse retrieval; embedding parity and ingestion worker status remain unqualified.
7. Policy activation never grants live tools. Pending order-check intake exists, but approval/decline/cancel transitions and authoritative provider qualification are unavailable. Merchant intake records do not imply provider capability. No financial execution enabled.
8. Dashboard metrics are all-time LIVE case counts with explicitly current-state definitions, not customer satisfaction or historical handoff outcomes. Zero-limit config retains existing effective minimum=1 quota behavior. Large-tenant aggregation/load unqualified.
9. Shopper handoff plus merchant reply chain covered; all six complete requested product journeys are not yet certified (wizard/install and full provider approval remain blocked). Public session/continuation legacy regression coverage retained; new browser integration not executed. Ops and password recovery remain later authorized work, not secretly implemented.

## Recommended Phase2 tasks (not started)

Run migration 002 and RLS tests against dedicated PostgreSQL and chosen Supabase connection mode; verify app/migration roles, grants, default provenance and transaction boundaries. Modernize remaining legacy migration repairs into versioned migrations. Add composite tenant constraints, state checks, indexes and concurrent idempotency/handoff/intake tests. Define retention for contact/evidence and LEGACY reconciliation without assuming live origin. Establish immutable policy versions/restore and approved setup lifecycle schema. Qualify pool limits/TLS/backups/restore. Complete outstanding Phase1 contract work before treating the phase as complete.

Owner acceptance required before any Phase2, push, merge or deployment.
