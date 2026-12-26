# Phase 3 session security

`identity/security_sessions.py:25` and `identity/security_sessions.py:46` implement opaque persistent sessions. Only SHA256 token representations are stored. Owner account association and credential fingerprints are revalidated; last-seen refresh is conditional on an unrevoked row. Password reset/change and logout revoke sessions. Login rechecks the owner password under an account lock before issuance, preventing stale verified credentials from issuing a post-reset session. Ops password environment changes invalidate the old credential fingerprint on lookup.

| Domain | Absolute lifetime | Idle lifetime | Cookie policy |
|---|---|---|---|
| Owner | 12 hours | 30 minutes | Secure in production, HttpOnly, SameSite=Lax, Path=/, host-only |
| Ops | 8 hours | 30 minutes | Secure in production, HttpOnly, SameSite=Lax, Path=/, host-only |
| Shopper | Existing persisted customer-session expiry | Existing customer policy | Default Lax/HttpOnly/host-only; explicit WIDGET_CROSS_SITE_COOKIE=1 permits Secure SameSite=None; Session authorization header preferred |

Old stateless owner/ops cookies are rejected; rollout requires login. Logout deletes the browser cookie and revokes its stored representation, so replay fails. Disabled accounts are represented by persistent disabled-state records, checked on every authenticated lookup; no public account-disable administration API is invented. Revocation does not retroactively cancel an operation already authorized/in flight; fencing is Phase4.

CSRF contract (`security/browser.py:24`): production cookie-authenticated mutations require trusted Origin and X-CSRF-Token. Obtain session-bound proof from GET /v1/auth/session or /v1/ops/session; readable d2c_csrf is a convenience, not the authentication credential. Both domains share the convenience cookie name, so request the appropriate domain proof when both are active. Secret session cookies remain HttpOnly. Bearer/capability clients avoid ambient-cookie CSRF, but owner/ops endpoints do not accept bearer substitution. Login/signup reject explicit foreign origins and cross-site Fetch Metadata. Development allows proof omission only for local compatibility, while foreign origins remain denied.

Shopper embedding uses TRUSTED_WIDGET_ORIGINS only for shopper paths, never owner/ops. Cookie-based shopper mutations additionally require X-Resolv-Widget: 1 and an allowed origin in production. Do not use wildcard credentialed CORS. Proxy deployment must preserve real peer identity or supply an explicitly reviewed trusted-proxy layer; direct arbitrary X-Forwarded-For is not trusted by auth limiting.

Frontend behavior: owner/ops API 401 means discard local auth UI state and redirect to a fixed login screen; browser owner routes return303 /login?expired=1. Never use an arbitrary return URL. 403 CSRF_FAILED means fetch the correct session proof and retry only if the operation's idempotency semantics allow it. Existing HTML frontend/templates were not modified; their production mutation forms need coordinated CSRF support before release.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
