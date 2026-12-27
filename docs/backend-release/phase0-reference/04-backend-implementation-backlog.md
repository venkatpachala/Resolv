# Phase 1–5 implementation backlog

Venkat owns backend changes; Pritam owns frontend. No implementation authorized until Phase0 acceptance. Existing endpoints must be extended before adding duplicates.

## Phase 1: API contracts

- P0 1.1: V3 1000-character limit differs from backend 8000; configuration and returning-session discovery incomplete. Acceptance: Widget settings, start/return session, send, follow-up, switch, history end-to-end V3 success/error/tenant isolation acceptance test.
- P0 1.2: No dedicated shopper handoff/contact contract or guaranteed email reply delivery. Acceptance: Not covered, human handoff, email and optional order, operator joined/reply/resolution end-to-end V3 success/error/tenant isolation acceptance test.
- P1 1.6: Same buffered API; mobile behavior belongs to frontend. Acceptance: Phone widget presentation end-to-end V3 success/error/tenant isolation acceptance test.
- P0 A1: Form route exists; V3 setup landing and JSON errors need agreement. Acceptance: Signup and duplicate/invalid forms end-to-end V3 success/error/tenant isolation acceptance test.
- P1 A4: Preserve safe return path and search state. Acceptance: Expired session and return to prior page end-to-end V3 success/error/tenant isolation acceptance test.
- P0 B1: Website, logo, hours and full widget profile absent. Acceptance: Brand profile and save/exit setup end-to-end V3 success/error/tenant isolation acceptance test.
- P0 B2: PDF supported; paste/import/coverage contracts missing. Acceptance: Paste/store/PDF, coverage and missing-topic answers end-to-end V3 success/error/tenant isolation acceptance test.
- P0 B3: Test isolation from customer inbox/stats not established. Acceptance: Setup test and fix policy end-to-end V3 success/error/tenant isolation acceptance test.
- P0 B4: Existing live shop control asks ops password; V3 policy go-live must be separate. Acceptance: Install detection, skip, go live end-to-end V3 success/error/tenant isolation acceptance test.
- P0 B5: No versioned setup progress resource. Acceptance: Resume saved setup and step gating end-to-end V3 success/error/tenant isolation acceptance test.
- P0 C1: No complete dashboard aggregate or usage warning response. Acceptance: Dashboard, needs-you, coverage, daily usage 80/100 percent end-to-end V3 success/error/tenant isolation acceptance test.
- P0 C2: Actions exist; durable shopper-email delivery and explicit handoff reason incomplete. Acceptance: Takeover, handback, reply, resolve, failed send end-to-end V3 success/error/tenant isolation acceptance test.
- P0 C4: Desk message projection emits citation null; preserve evidence in storage. Acceptance: Review bot answers and checked sources end-to-end V3 success/error/tenant isolation acceptance test.
- P1 C5: Claim/release/resolve only; explicit reopen semantics missing. Acceptance: Reopen resolved conversation end-to-end V3 success/error/tenant isolation acceptance test.
- P0 D1: PDF ingestion exists; text/store paths absent. Acceptance: Add policy, ingestion status/failure end-to-end V3 success/error/tenant isolation acceptance test.
- P0 D2: Reingestion is not immutable versioned edit/replace. Acceptance: Edit/replace with failure rollback end-to-end V3 success/error/tenant isolation acceptance test.
- P0 D5: No coverage API. Acceptance: Coverage and answer missing topic end-to-end V3 success/error/tenant isolation acceptance test.
- P1 D6: No unanswered lifecycle API. Acceptance: Unanswered list/count, add answer, dismiss end-to-end V3 success/error/tenant isolation acceptance test.
- P0 E1: No proven test-only partition or reset API. Acceptance: Test, reset conversation, suggestions, retrieved text end-to-end V3 success/error/tenant isolation acceptance test.
- P0 E2: Snippet exists; detection endpoint absent; outbound fetch needs SSRF controls. Acceptance: Check installation and report checked URL end-to-end V3 success/error/tenant isolation acceptance test.
- P0 E3: Replace merchant ops-password flow with separate request and ops decision. Acceptance: Request order checks, status, retry, turn off end-to-end V3 success/error/tenant isolation acceptance test.
- P0 F1: Existing schema stores only subset. Acceptance: Widget name/logo/greeting/colour/position/hours settings end-to-end V3 success/error/tenant isolation acceptance test.
- P1 F2: Credential connection is not policy import; disconnect/reimport incomplete. Acceptance: Shopify status/connect/reimport/disconnect end-to-end V3 success/error/tenant isolation acceptance test.
- P1 G2: Stable JSON error envelope and correlation id need contract. Acceptance: 404/500/session error states and retry end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O3.1: No cross-tenant ops listing API. Acceptance: Brand listing/search/filter/drawer and daily cap end-to-end V3 success/error/tenant isolation acceptance test.
- P1 O6.1: Heuristic turn checks differ from saved retrieval evaluation report. Acceptance: Read latest quality report, date, gate and known gaps end-to-end V3 success/error/tenant isolation acceptance test.
## Phase 2: Database and Supabase

- P0 D3: Snapshot storage does not establish restore contract. Acceptance: Version list and restore end-to-end V3 success/error/tenant isolation acceptance test.
- P1 D4: Delete exists; timed undo missing. Acceptance: Delete policy and undo end-to-end V3 success/error/tenant isolation acceptance test.
- P0 F5: Intake/purge is not confirmed complete tenant deletion with audit. Acceptance: Delete brand and terminate account end-to-end V3 success/error/tenant isolation acceptance test.
## Phase 3: Authentication and isolation

- P0 1.4: Five-file count race and limited image validation need review. Acceptance: Photo upload, upload errors, private evidence end-to-end V3 success/error/tenant isolation acceptance test.
- P0 1.5: Mock-only baseline does not qualify SMTP or Shopify; attempt cap implemented. Acceptance: Order verification, wrong/expired code, verified tracking end-to-end V3 success/error/tenant isolation acceptance test.
- P0 A2: Existing owner account login; recovery and full return-to contract incomplete. Acceptance: Login, generic failure, throttling end-to-end V3 success/error/tenant isolation acceptance test.
- P0 A3: No reset token lifecycle or endpoints. Acceptance: Forgot/reset password and expired/used reset link end-to-end V3 success/error/tenant isolation acceptance test.
- P0 F4: Current/new password API absent. Acceptance: Authenticated password change end-to-end V3 success/error/tenant isolation acceptance test.
- P0 G1: Single flag does not distinguish pausing actor or reason. Acceptance: Owner pause/resume, ops-only resume with reason end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O1.1: Login exists without lockout; secure cookie flag absent in this route. Acceptance: Ops login and five-failure/15-minute lockout end-to-end V3 success/error/tenant isolation acceptance test.
- P1 O1.2: Eight-hour signed cookie exists; redirect preservation incomplete. Acceptance: Ops expiry and safe return end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O1.3: No ops logout endpoint. Acceptance: Ops logout end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O3.2: Tenant kill exists but does not satisfy ops pause contract. Acceptance: Pause with reason, actor, audit and owner notification end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O3.3: Actor-specific transition absent. Acceptance: Resume only ops-paused brand and notify end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O5.1: Tenant read API is not cross-tenant authorized masked trace search. Acceptance: Request/case/brand search, timeline, masked trace export end-to-end V3 success/error/tenant isolation acceptance test.
## Phase 4: Concurrency and reliability

- P0 1.3: Buffered completion; idempotent retry and paused contact behavior require qualification. Acceptance: Network/model retry, offline/paused, quota errors end-to-end V3 success/error/tenant isolation acceptance test.
- P1 C3: Owner teammate model undecided; no optimistic version contract. Acceptance: Another teammate replying and ownership conflict end-to-end V3 success/error/tenant isolation acceptance test.
## Phase 5: Durable operations

- P0 F3: Address exists; test/disable and delivery lifecycle contract incomplete. Acceptance: Alert address, send test email, turn alerts off end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O2.1: Readiness/metrics exist; unified authorized ops view and delivery requeue missing. Acceptance: Health/provider/worker/queue/error refresh; failed delivery retry end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O4.1: No intake decision state machine; never share ops password. Acceptance: Order-check checklist, approve or decline with reason end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O4.2: Intake saved; ops processing contract absent. Acceptance: Deletion list, confirmed execution and completion attribution end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O4.3: Intake creation exists; list/close/undo missing. Acceptance: Support list, mark done and undo end-to-end V3 success/error/tenant isolation acceptance test.
- P0 O7.1: Static public template; no incident persistence or ops mutation API. Acceptance: Create/update/resolve incident and public status end-to-end V3 success/error/tenant isolation acceptance test.

Additional cross-cutting backlog:
- P0 Phase 2: ordered incremental migrations, explicit app/migration roles, tenant/FK/index coverage and clean PostgreSQL replay.
- P0 Phase 3: endpoint-by-endpoint cross-tenant denial, CSRF/cookie audit, infra metrics access and masked trace export.
- P0 Phase 4: bounded model queue, deadlines/cancellation, receipt replay, attachment-count race and overlapping operator transitions.
- P0 Phase 5: outbox retry authorization, stale lease fencing, workflow recovery and deletion audit/retention policy.
- P1 Phase 2: migration rollback/restore drill and database pool limits for selected Supabase connection mode.
- P2: teammate invites, true token streaming, automatic install recheck. Major RAG redesign, SLM training, autonomous merchant actions and live payments excluded.

## Exact proposed Phase 1 sequence

1. Freeze JSON DTOs/error envelopes with Pritam and acceptance fixtures for handoff, settings, inbox, setup, dashboard and order-check intake.
2. Extend existing desk/control/session services; expose shopper handoff contact submission with case ownership and idempotency.
3. Persist and expose sandbox/test distinction before dashboard aggregates; verify no inbox/statistics contamination.
4. Add inbox cursor/filter contracts and preserve citations/evidence in merchant detail while hiding shopper chips in frontend.
5. Add versioned setup/profile and usage read contracts; define policy-go-live independently from order-check approval.
6. Specify knowledge paste/import/coverage/version APIs around existing knowledge service; storage invariants land in Phase 2.
7. Qualify frontend fixtures with mocked models and synthetic DB; stop before deploying. Security gates remain prerequisites; new sensitive routes must not ship before Phases 2–3 qualify.
