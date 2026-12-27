# Browser cookies and origins

Prefer a same-origin backend proxy or a backend-origin iframe. Session creation
sets host-only `d2c_session`, Path `/`, HttpOnly, Max-Age 43200 (12 hours).
The default SameSite is Lax. Secure is enabled in production or when
`COOKIE_SECURE=1`. Production with `WIDGET_CROSS_SITE_COOKIE=1` uses SameSite=None
and Secure. This flag does not override a browser's third-party-cookie blocking.
Real cross-site iframe/browser acceptance has not been qualified here.

Every browser fetch that relies on the cookie needs `credentials: "include"`.
For mutating shopper calls in production, send `X-Resolv-Widget: 1` and an Origin
matching either the console browser allowlist or `TRUSTED_WIDGET_ORIGINS`.
The browser supplies Origin; frontend code must not try to set it manually.
Production cookie-authenticated mutations without proof or from foreign origins
return 403. The public first session bootstrap can run before a cookie exists;
this is not authorization to call merchant APIs.

Set exact scheme/host/port origins in comma-separated `TRUSTED_WIDGET_ORIGINS`.
Console origins come from `PUBLIC_APP_URL` and `TRUSTED_BROWSER_ORIGINS`.
Wildcard credentials are not supported. Storefront CORS applies to shopper
routes, not desk/ops APIs or the operator evidence download route. Allowed
request headers include Authorization, Content-Type, X-Resolv-Widget and
Idempotency-Key. Allowed methods include GET/POST/PUT/DELETE/OPTIONS. The current
CORS layer does not expose `Retry-After` or `x-request-id` to cross-origin JS;
read those headers only when available, and use JSON error request IDs otherwise.

On allowlisted storefront requests, merchant/ops/CSRF cookies are stripped before
principal discovery. A storefront origin must never gain merchant cookie
authority. Merchant console mutations use their own session-bound CSRF token
and trusted Origin; `X-Resolv-Widget` does not replace that proof.

The session bootstrap also returns the opaque capability in JSON. An integration
that explicitly chooses `Authorization: Session <capability>` can keep it in
memory for cookie-blocked environments; the header takes precedence and uses a
different browser-auth path. Do not put it in localStorage, URLs, logs or source.
This package's client example uses cookies. Prefer the same-origin/iframe
approach and qualify any capability-header fallback in the actual browser.

A 401 requires sign-in/session recovery UX. Opening a new anonymous session
creates a new customer identity and does not restore the previous conversation.
The backend persists conversation data across HTTP clients when the same valid
capability is supplied. It does not provide a public account-based conversation
recovery flow here.
