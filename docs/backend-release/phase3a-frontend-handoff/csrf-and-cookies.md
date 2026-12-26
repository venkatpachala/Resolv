# Cookie and CSRF instructions

Use credentials: include for trusted console fetches. Owner: GET /v1/auth/session; ops: GET /v1/ops/session. Read csrf_token from the correct authenticated domain. For each mutating cookie request send X-CSRF-Token and let the browser supply its configured trusted Origin. d2c_owner/d2c_ops remain HttpOnly, Secure in production, host-only, Path=/, SameSite=Lax. d2c_csrf is readable convenience only; if both domains are active, fetch the proper domain proof rather than assuming that shared cookie still belongs to the intended domain.

On CSRF403 fetch the correct proof and retry only when safe under the endpoint's idempotency contract. Wrong-domain cookies must not be substituted. Do not send mixed Authorization and owner/ops credentials. Configure exact PUBLIC_APP_URL/TRUSTED_BROWSER_ORIGINS; no wildcard credentialed CORS.

Shopper embedding uses TRUSTED_WIDGET_ORIGINS only on shopper routes. Prefer Authorization: Session <capability>; cookie shoppers require X-Resolv-Widget: 1 and an allowed origin on mutations. Explicit cross-site cookie opt-in uses Secure SameSite=None; default is Lax. Storefront CORS never grants owner/ops API access, and owner/ops cookies are stripped before shopper tenant discovery on authorized widget origins.

HTTP/ASGI security tests have executed. Actual browser/frontend integration has NOT executed and remains unqualified.
