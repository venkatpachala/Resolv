# Verified shopper endpoints

Verified against `gateway/routers/widget.py`, `sessions.py`, `customer.py`,
`control.py`, `gateway/contracts.py`, `gateway/errors.py`, `identity/session.py`,
`security/browser.py`, and the Phase 4B runtime on 2026-12-26.

| Method and route | Request | Success body | Authentication |
|---|---|---|---|
| GET `/w/{tenant}/config` | Path tenant; no body | `WidgetConfig` below | Public |
| POST `/w/{tenant}/session` | JSON `{customer_ref: string, tenant_id?: string|null}` | `{session_id: string, tenant_id: string}`; sets cookie | Public session bootstrap |
| GET `/v1/customer/session` | No body | `{session_id: string, tenant_id: string, expires_at: string}` | Customer capability |
| POST `/v1/chat` | JSON `{message: string}`; optional ignored legacy fields described below | `BufferedChatResponse` below | Customer capability for shopper use |
| GET `/v1/customer/cases/{case_id}/messages` | Path case ID; no body | `{items: [{id: integer, role: string, text: string}]}` | Owning customer's capability |
| POST `/v1/customer/cases/{case_id}/handoff` | JSON `{email: string, order_number?: string|null}` | `HandoffResult` below | Owning customer's capability |

Customer capability means the `d2c_session` HttpOnly cookie or
`Authorization: Session <opaque-capability>`. A Session header takes precedence
over the cookie. A merchant Bearer key is not a shopper credential and must not
be shipped to browsers. Merchant Test sessions cannot be used at the public
shopper chat entry point; TEST cases cannot be read through customer routes.

`WidgetConfig` has string fields `tenant_id`, `display_name`, `support_email`,
`support_hours`, `timezone`, `greeting`, `accent_colour`; `position` is
`bottom_right|bottom_left`; `state` is `active|paused|not_active`;
`answer_delivery` is `buffered`; `max_message_characters` is 1000.
Unknown tenant is 404. A paused tenant still has public config with state paused.

Session creation requires `customer_ref` syntactically, but replaces the supplied
label with a random `visitor_*` identity. A caller cannot select another
customer's memory key. A mismatching body `tenant_id` is 400. A missing body
field/type error is 422. Missing/paused tenant is 404; empty sanitized tenant is
400; creation rate limit is 429 (30 per peer per fixed 60-second window).
The handler sanitizes path tenant characters; clients should use the exact
identifier returned by config, not rely on alias/sanitization behavior.

Current-session lookup returns 401 for absent/expired/invalid capability. The
expiration is an ISO UTC string. It returns the capability itself, which is
sensitive: do not log responses or place them in URLs. There is no public refresh
or customer session-list API in this handoff. Reuse the valid capability rather
than creating one on every message.

`BufferedChatResponse` requires `response: string`,
`disposition: human_owned|handoff|blocked|answered`, and defaults
`answer_delivery: buffered`. `case_id`, `session_id`, `request_id` may be null;
additional legacy response fields are allowed, including citations and tenant ID.
Treat response fields as optional unless required by that schema. Shopper
messages must contain 1–1000 nonblank characters. Raw OpenAPI's `ChatBody`
advertises a broader 8000-character merchant limit; the customer path applies
the additional 1000-character validation. The body also accepts `customer_ref`,
`tenant_id`, `auth_level`, `verified`, `verified_customer`, `verified_order_ids`;
these cannot grant authority or switch the shopper's tenant/customer. Do not send
them in widget requests.

Chat supports `Idempotency-Key` up to 128 characters. Reuse the same key only when
retrying the same submitted message; different input with the same key is 409.
Concurrent chat for the same session/case can return 409. Missing capability is
401; paused tenant, an explicitly disabled policy assistant, or forbidden TEST
session is 403; invalid shopper input is
422; peer/session/quota rate limiting is 429; bounded capacity/provider
failure can return 503 and an execution deadline can return 504.
Mutable-authority/lease conflicts can return 409 and
expiry during execution can return 401. Honor `Retry-After` when present; it is
not guaranteed on every 429/409/503. A non-2xx response is not a delivered answer.

Message history is ordered by increasing database message ID, has no cursor or
pagination in this route, and returns only ID/role/text. It does not return tool
payloads, timestamps, delivery status or a guaranteed complete evidence view.
Unknown/foreign-customer/foreign-tenant/TEST case is 404; missing capability is
401. Retain the returned chat case ID in frontend state; the current-session
endpoint does not list conversations.

`HandoffInput` rejects extra fields, strips whitespace, validates email with the
source regex `^[^\s@]+@[^\s@]+\.[^\s@]+$` (3–256 characters), and allows an
optional 1–64-character order number matching `^[\w #./-]+$`.
`HandoffResult` has strings `id`, `case_id`, `created_at`, fixed
`status: human_owned`, and `notification_status` in
`unavailable|queued|delivered|failed`. This handler creates `unavailable` or
`queued`; it does not assert delivery. Repeating the same normalized contact/order
pair returns the same handoff; changing it afterward or using a resolved case
returns 409. A case identifier longer than 64 characters is 422; invalid contact
is 422; foreign/missing/TEST case is 404; absent capability is 401.
Pause explicitly blocks chat/session creation, while these customer history and
handoff handlers do not themselves check the tenant pause state.

Errors generally use:

```json
{"detail":"Request validation failed","error":{"code":"INVALID_REQUEST","message":"Request validation failed","request_id":"synthetic-request-id","retryable":false}}
```

Mappings are 400 `INVALID_OPERATION`, 401 `SESSION_REQUIRED`, 403 `FORBIDDEN`,
404 `NOT_FOUND`, 409 `CONFLICT`, 413 `PAYLOAD_TOO_LARGE`, 422 `INVALID_REQUEST`,
429 `RATE_LIMITED`, 503 `UNAVAILABLE`; other statuses use `REQUEST_FAILED`.
504 currently uses generic `REQUEST_FAILED`, with `retryable: false` in the
shared envelope. The shared envelope marks only 429 and 503 retryable. Request IDs may be empty
for early middleware rejection. Early browser-security errors have their own
shape (CSRF uses `CSRF_FAILED`; shopper-origin rejection can be detail-only).
CORS preflight rejection can be plain text. Handle status first, then parse an
optional error object; do not assume every error matches OpenAPI.

`openapi.json` is exported as-is. Config/chat/current-session/handoff have named
response models. Public session creation and customer messages lack typed
response models and have generic response schemas. Authentication and some
middleware/runtime errors are incompletely represented by generated OpenAPI;
the source-verified details above fill those gaps without changing the API.

Merchant reply used by the journey is POST `/v1/desk/cases/{case_id}/reply`, with
an operator credential and JSON `{body: string}` plus optional Idempotency-Key.
This is a desk operation, never a widget call. The shopper retrieves the persisted
reply through the customer messages endpoint.
