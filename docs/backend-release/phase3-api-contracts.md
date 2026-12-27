# Phase 3 frontend security contracts

Machine-readable schema: phase3-openapi.json. Representative safe fixtures: phase3-response-fixtures.json. New security responses have Pydantic DTOs; legacy console form/JSON login behavior is retained. OpenAPI marks auth domains, but runtime checks remain authoritative.

| V3 | Method / route | Input / principal | Success / UI behavior |
|---|---|---|---|
| A1 | POST /signup | Public form or JSON email/password, validated bounded values |201 JSON or303 console; fresh owner cookie; duplicate signup does not leave orphan tenant |
| A2 | POST /login | Public form or JSON email/password |200 JSON or303 /app/inbox; new server session, invalid credentials401 |
| A3 | POST /v1/auth/forgot-password | JSON email |200 generic message whether account exists;429 bounded limits;503 unavailable config |
| A3 | POST /v1/auth/reset-password | JSON token32–128 chars,password8–256 |200 ok/login_required;400 invalid/expired/used; login explicitly required |
| A4 | GET /v1/auth/session | Owner cookie | owner/tenant_id/csrf_token;401 expired/revoked/disabled |
| A5 | POST /logout | Owner cookie + production CSRF |303 /; stored session revoked; replay denied |
| F4 | POST /v1/auth/password | Owner cookie + production CSRF, current_password/new_password |200 ok/login_required; clears cookie/revokes sessions;400 wrong current password |
| G1 | POST /v1/desk/pause | Owner/supervisor; JSON paused/reason code | paused/source + both capabilities false;403 ops pause cannot be overridden |
| O1.1 | POST /v1/ops/login | JSON username/password; no merchant credential substitution |200 legacy role=supervisor wire label, distinct d2c_ops cookie;401 generic, Retry-After during lock;429 source rate |
| O1.2 | GET /v1/ops/session | Ops cookie | role=ops/actor_id/csrf_token;401 invalid or expired |
| O1.3 | POST /v1/ops/logout | Ops cookie + production CSRF |200 ok; server revocation |
| O3 | POST /v1/ops/brands/{tenant}/pause | Ops cookie + CSRF; explicit authorized target; paused/reason | Same safe pause DTO;404 absent tenant |
| O4.1 | POST /v1/ops/order-check-requests/{identity}/decision | Ops cookie + CSRF + X-Ops-Tenant; status/reason/checklist | id/status/enabled=false/provider_qualification_required=true;409 conflict or incomplete checklist |

Pause/decision reason is one of merchant_request, security_review, support_request, provider_pending, policy_review, other. Unknown input fields are rejected on the new DTOs. Do not include arbitrary customer secrets in reason fields. Approval checklist requires owner_contact_verified, scope_reviewed, provider_remains_disabled true; an approval does not qualify Shopify or authorize refunds.

Error envelope retains legacy detail and adds error.code/message/request_id/retryable. Typical codes: INVALID_OPERATION400, SESSION_REQUIRED401, FORBIDDEN403, NOT_FOUND404, CONFLICT409, INVALID_REQUEST422, RATE_LIMITED429, UNAVAILABLE503. The browser CSRF rejection uses CSRF_FAILED; historical browser errors are not all unified envelopes. Retry-After is authoritative for lock/rate delays when supplied; do not blindly retry mutations. Decision replay is payload/state-aware; password reset deliberately becomes invalid after success.

## Required frontend coordination / breaking behavior

Production owner/ops cookie mutations require Origin plus X-CSRF-Token; retrieve the correct domain proof first. Existing templates/frontend have not been edited or browser-qualified with this header. Old stateless cookies require login. Shared ops-password merchant fallback and repeated key reveal were removed. Widget credentials no longer invoke staff/provider/sandbox-promotion APIs. Private evidence downloads remain staff-only. A3 requires login after reset, intentionally differing from the original V3 auto-login illustration; Venkat's reset->login qualification journey is used. No /reset-password frontend page was built: Pritam must implement a trusted fragment-token form, remove token from location state, and submit the JSON endpoint without logging it.

Configure PUBLIC_APP_URL to a trusted HTTPS console origin, TRUSTED_BROWSER_ORIGINS exact origins and TRUSTED_WIDGET_ORIGINS authorized stores. Cookie Session capability embedding and Authorization: Session embedding are distinct, documented in phase3-session-security.md. Reset links never derive from request Host. Financial actions, real order checks and SMTP remain unavailable. Responses describe persisted/queued status only, never claimed delivery.

Implementation: `gateway/routers/authentication.py:1`, `gateway/routers/security_operations.py:1`, `security/browser.py:24`. Tests: tests/api/test_phase3_security.py, test_phase3_route_boundaries.py, and actual PG evidence/phase3/postgres-security.json.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
