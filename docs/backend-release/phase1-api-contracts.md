# Phase 1 frontend contract handoff

Checkout: /home/venkat/projects/D2C-backend-release, branch feat/backend-release. Machine artifact: phase1-openapi.json. Fixture artifact: phase1-response-fixtures.json. Pritam should integrate these additive contracts, not duplicate the existing REST APIs. Buffered responses only. No frontend code was changed.

## Authentication and errors

Merchant: existing d2c_owner HttpOnly cookie or tenant supervisor bearer; customer: opaque d2c_session cookie (Session authorization accepted by existing resolution). New merchant endpoints require staff role and derive tenant from credentials. Customer handoff verifies case tenant/customer ownership. Global operations authority is never granted by merchant role.

Errors preserve legacy `detail` and add `{error:{code,message,request_id,retryable}}`. Codes map 400 INVALID_OPERATION, 401 SESSION_REQUIRED, 403 FORBIDDEN, 404 NOT_FOUND, 409 CONFLICT, 413 PAYLOAD_TOO_LARGE, 422 INVALID_REQUEST, 429 RATE_LIMITED, 503 UNAVAILABLE. Validation errors omit submitted input. Known static signup configuration message retained for compatibility; other 5xx HTTPException text sanitized. Legacy handlers returning JSONResponse directly retain legacy errors; raw provider exception paths are not fully normalized. Do not assume every older route emits the new envelope.

## Implemented and extended endpoints

| Workflow | Method/path | Request | Result / UI mapping |
|---|---|---|---|
| B1 F1 | GET/PUT /v1/desk/settings | Existing brand_name/tone/support_email/refund caps plus website_url, support_hours, timezone, widget_greeting <=140, widget_accent_colour hex, widget_position bottom_left/right | GET roundtrips profile; PUT existing {ok:true}; persistent config. HTTPS URL is stored, never fetched. Unknown timezone, whitespace brand name, invalid email rejected. Logos unavailable. |
| B5 | GET /v1/desk/setup | None | Server-derived current_step/profile_saved/policies_available/completed/blockers. Never trust client completion. Install/test qualification blocks final completion. Save settings is save-and-exit; resume recomputes prerequisites after restart. |
| 1.1 1.3 | GET /w/{tenant}/config | Public path tenant | Safe branding/contact fields only, state active/paused/not_active, answer_delivery=buffered, max_message_characters=1000. No secrets or internal config. |
| 1.1 | POST /w/{tenant}/session; GET /v1/customer/session | Existing session body; discovery uses cookie | Existing server-generated session; discovery returns session_id,tenant_id,expires_at. 401 when expired. Existing public POST starts a new random customer journey; GET discovers existing without creating another. |
| 1.1 | POST /v1/chat | message | Customer input 1–1000 nonblank characters; internal/legacy limit retained. Additive answer_delivery/disposition. Stored citations preserved; exact legacy Sources suffix removed from v1 presentation text. Human-owned branch preserved. |
| 1.2 C2 | POST /v1/customer/cases/{case_id}/handoff | email; optional order_number <=64 | id,case_id,status=human_owned,created_at,notification_status. Same case/contact replay safe; changed contact or resolved case 409. Case marked escalated/human_owned; contact does not verify identity. LIVE notification to configured support address queued atomically; otherwise unavailable. |
| C1 C2 C5 | GET /v1/desk/cases | limit 1–500, filter all/needs_you/bot_handled/resolved, cursor | items,next_cursor,sort. Stable immutable created_at DESC + id DESC; cursor tied to tenant/filter. New inserts do not duplicate earlier page. TEST excluded; LEGACY explicitly labeled. Sorting change from updated_at is documented breaking ordering semantics; client must refresh page 1 for activity updates. |
| C2 C4 | GET /v1/desk/cases/{case_id} | None | Existing conversation/messages plus handoff, evidence, deliveries. Handoff email is merchant-only PII. Historical citation strings marked historical_unstructured; chunks empty unless authorized stored association exists. Delivery status queued/delivered/failed reflects outbox, not inference. |
| C2 C5 | POST /v1/desk/cases/{case_id}/action | action claim/release/resolve/reopen | Existing {ok,status}; resolved cases require reopen before reply/claim/release; release/reopen clears sticky escalation. Actor audit retained. |
| C2 | POST /v1/desk/cases/{case_id}/reply | body <=4000 nonblank; optional Idempotency-Key header <=128 | Existing ok/status plus reply_status=persisted,message_id,email_status. Receipt/message/outbox commit together. Reused key+different body 409; same key replay does not duplicate. LIVE handoff contact receives queued email; no actual delivery claim. |
| B3 E1 | POST /v1/desk/test/sessions | None | Typed session capability, server TEST provenance, random reference. |
| B3 E1 | POST /v1/desk/test/sessions/{session_id}/messages | message <=1000 nonblank | Existing buffered chat metadata + disposition, forces mock tools and TEST persistence scope, no live quota or notification. 404 for wrong tenant/non-test/expired session. |
| E1 | GET .../evidence; POST .../reset | None | Evidence items; reset expires selected test capability and returns fresh session. Does not delete LIVE data or old evidence. |
| C1 | GET /v1/desk/dashboard | None | LIVE cases only: total, resolved, human-handoff, bot-handled, needs-you. Daily existing quota, limit, remaining, percentage, warning_state. TEST interactions separately counted; LEGACY cases excluded. |
| B2 D1 | POST /v1/knowledge/text | title <=128, category returns/refunds/shipping/cancellation/exchange/other, text <=100000 nonblank | Typed KnowledgeDocument; existing chunking/normalization/durable retrieval pipeline. Successful add doesn't replace/delete active documents. Text input uses sparse retrieval; dense-embedding parity remains unqualified. |
| D1 D2 D5 | GET /v1/knowledge/capabilities | Merchant auth | pdf/text true; store_import/versions/restore false; coverage not_evaluated; replacement unavailable. Hide unavailable controls. Existing PDF upload/deletion retained. |
| B4 E3 | POST /v1/desk/activation | enabled boolean | Requires saved profile + ingested policy to activate. Policy flag only; order_checks_enabled=false,financial_actions_enabled=false. Paused policy blocks customer chat; dedicated Test path stays available. Not equivalent to full setup qualification. |
| E3 | POST/GET /v1/desk/order-check-requests | No client tenant/state | Pending intake id/status/enabled=false; repeated submission returns same request. Lists own tenant only. Ops approval/decline/cancel lifecycle unavailable; cannot enable providers/tools. |

## Dashboard definitions

Counts are all-time persisted LIVE cases, not a day window and not distinct shoppers. Resolved means case.status=resolved or OperatorCaseRow.resolved. Human-handoff means current escalated or human-owned flag; it is not historical ever-handed-off. Needs-you excludes resolved cases. Bot-handled means current neither escalated nor human-owned; it does not imply successful resolution. Daily quota is UTC DailyUsageRow requests and existing daily_request_cap (minimum effective limit 1). Remaining floors at 0; percentage=100*usage/effective limit; zero records -> zero. Below80 normal,80–<100 warning,>=100 limit_reached. Historical counter attribution remains unverified. Coverage not_evaluated, never a semantic completeness score.

## Limits and integration instructions

Use request IDs to report errors. Retain client drafts through retry. Generate a fresh Idempotency-Key per logical merchant reply and reuse it only for retries. Cursor is pagination position, not a snapshot or authorization capability. Notifications queued do not mean delivered; refresh merchant detail for outbox status. No new public URL fetch, installation probe, logo storage, reset-password, knowledge version/restore, provider approval or live finance capability is implied.

Tests: tests/api/test_backend_release.py covers new service slices and denial paths; existing regression suite covers legacy chat/workflow/verification behavior. Full six product journeys are not yet qualified end-to-end (setup/install and complete order approval remain blocked). See phase1-qualification.md.
