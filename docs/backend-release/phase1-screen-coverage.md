# Phase 1 V3 screen coverage

All 206 screen IDs retained from accepted Phase0. Status reflects workflow behavior, not route existence. No frontend edits. OpenAPI describes APIs, not a complete UI acceptance claim. Source index: phase1-source-index.json; new tests: tests/api/test_backend_release.py.

| Workflow | Status | UI actions | Phase1 disposition |
|---|---|---|---|
| 1.1 | PARTIAL | Widget settings, start/return session, send, follow-up, switch, history | Implemented API subset; see contracts and blockers |
| 1.2 | PARTIAL | Not covered, human handoff, email and optional order, operator joined/reply/resolution | Implemented API subset; see contracts and blockers |
| 1.3 | PARTIAL | Network/model retry, offline/paused, quota errors | Implemented API subset; see contracts and blockers |
| 1.4 | UNVERIFIED | Photo upload, upload errors, private evidence | Existing regression coverage; provider/browser qualification pending |
| 1.5 | UNVERIFIED | Order verification, wrong/expired code, verified tracking | Existing regression coverage; provider/browser qualification pending |
| 1.6 | PARTIAL | Phone widget presentation | Implemented API subset; see contracts and blockers |
| A1 | PARTIAL | Signup and duplicate/invalid forms | Implemented API subset; see contracts and blockers |
| A2 | PARTIAL | Login, generic failure, throttling | Implemented API subset; see contracts and blockers |
| A3 | DEFERRED | Forgot/reset password and expired/used reset link | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| A4 | DEFERRED | Expired session and return to prior page | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| A5 | UNVERIFIED | Owner logout | Existing regression coverage; provider/browser qualification pending |
| B1 | PARTIAL | Brand profile and save/exit setup | Implemented API subset; see contracts and blockers |
| B2 | PARTIAL | Paste/store/PDF, coverage and missing-topic answers | Implemented API subset; see contracts and blockers |
| B3 | PARTIAL | Setup test and fix policy | Implemented API subset; see contracts and blockers |
| B4 | PARTIAL | Install detection, skip, go live | Implemented API subset; see contracts and blockers |
| B5 | PARTIAL | Resume saved setup and step gating | Implemented API subset; see contracts and blockers |
| C1 | PARTIAL | Dashboard, needs-you, coverage, daily usage 80/100 percent | Implemented API subset; see contracts and blockers |
| C2 | PARTIAL | Takeover, handback, reply, resolve, failed send | Implemented API subset; see contracts and blockers |
| C3 | DEFERRED | Another teammate replying and ownership conflict | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| C4 | PARTIAL | Review bot answers and checked sources | Implemented API subset; see contracts and blockers |
| C5 | PARTIAL | Reopen resolved conversation | Implemented API subset; see contracts and blockers |
| D1 | PARTIAL | Add policy, ingestion status/failure | Implemented API subset; see contracts and blockers |
| D2 | PARTIAL | Edit/replace with failure rollback | Implemented API subset; see contracts and blockers |
| D3 | DEFERRED | Version list and restore | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| D4 | PARTIAL | Delete policy and undo | Implemented API subset; see contracts and blockers |
| D5 | PARTIAL | Coverage and answer missing topic | Implemented API subset; see contracts and blockers |
| D6 | DEFERRED | Unanswered list/count, add answer, dismiss | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| E1 | PARTIAL | Test, reset conversation, suggestions, retrieved text | Implemented API subset; see contracts and blockers |
| E2 | DEFERRED | Check installation and report checked URL | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| E3 | PARTIAL | Request order checks, status, retry, turn off | Implemented API subset; see contracts and blockers |
| F1 | PARTIAL | Widget name/logo/greeting/colour/position/hours settings | Implemented API subset; see contracts and blockers |
| F2 | PARTIAL | Shopify status/connect/reimport/disconnect | Implemented API subset; see contracts and blockers |
| F3 | PARTIAL | Alert address, send test email, turn alerts off | Implemented API subset; see contracts and blockers |
| F4 | DEFERRED | Authenticated password change | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| F5 | DEFERRED | Delete brand and terminate account | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| G1 | PARTIAL | Owner pause/resume, ops-only resume with reason | Implemented API subset; see contracts and blockers |
| G2 | PARTIAL | 404/500/session error states and retry | Implemented API subset; see contracts and blockers |
| O1.1 | DEFERRED | Ops login and five-failure/15-minute lockout | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O1.2 | DEFERRED | Ops expiry and safe return | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O1.3 | DEFERRED | Ops logout | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O2.1 | DEFERRED | Health/provider/worker/queue/error refresh; failed delivery retry | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O3.1 | DEFERRED | Brand listing/search/filter/drawer and daily cap | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O3.2 | DEFERRED | Pause with reason, actor, audit and owner notification | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O3.3 | DEFERRED | Resume only ops-paused brand and notify | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O4.1 | DEFERRED | Order-check checklist, approve or decline with reason | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O4.2 | DEFERRED | Deletion list, confirmed execution and completion attribution | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O4.3 | DEFERRED | Support list, mark done and undo | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O5.1 | DEFERRED | Request/case/brand search, timeline, masked trace export | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O6.1 | DEFERRED | Read latest quality report, date, gate and known gaps | No Phase1 implementation; retain existing behavior or hide unavailable capability |
| O7.1 | DEFERRED | Create/update/resolve incident and public status | No Phase1 implementation; retain existing behavior or hide unavailable capability |

## Phase2 update

D2/D3/D4 now expose immutable replacement/restore/deactivation; B4/B5 persist Test acceptance and skipped installation. All remain PARTIAL pending PostgreSQL and UI qualification. Accepted Phase1 coverage is archived in evidence/phase2/. See phase2-knowledge-versioning.md for contracts.
