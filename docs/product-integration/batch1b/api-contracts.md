# Batch 1B authentication API

Use the gateway at the configured application origin. Browser entry points use native forms. JSON callers follow the same lifecycle and preserve cookie state across requests.

| Method and path | Success | Authorization and errors |
| --- | --- | --- |
| `POST /signup` | JSON 202 with `verification_required` and a transient CSRF proof. Native form 303 to `/verify-email`. | Public entry point with origin validation. Invalid input 422, throttled 429, unavailable verification 503. Duplicate addresses receive the same generic pending response. |
| `GET /verify-email` | V3 challenge page. | Pending browser cookie. Absent or unknown state redirects to signup. |
| `POST /v1/auth/verify-email` | JSON 200 and owner cookie, or, for the native form, 303 to `/app`, which opens the setup step the merchant has reached (it was `/app/install`; the console's Install link still opens that page and its one-time key). Clears pending cookie. | Pending cookie and `X-CSRF-Token` for JSON or `_csrf` for the native form. Wrong, expired or exhausted code 400, proof or origin denial 403, throttle 429. |
| `POST /v1/auth/resend-verification` | Generic JSON 200 or 303 to the challenge page. | Same pending proof. Expired flow 400, proof or origin denial 403, cooldown or rate limit 429. |
| `GET /v1/auth/google/start` | Redirect to Google if configured. | Public, rate limited. Unavailable provider returns 503. Merchant return paths are limited to the local console. |
| `GET /v1/auth/google/callback` | 303 to the console or a sanitized login error. | Requires matching unexpired state and browser binding, then a valid provider assertion. Successful responses set the canonical owner cookie. |
| `POST /v1/auth/forgot-password` | Generic recovery acknowledgement. | Public origin-checked entry point, with persistent rate limits. |
| `POST /v1/auth/reset-password` | Password replaced, old sessions revoked and fresh login required. | Requires hashed-record, unexpired single-use reset capability supplied by the caller. |
| `POST /login`, `GET /v1/auth/session`, `POST /logout`, `POST /v1/auth/password` | Existing owner lifecycle and session contract. | Canonical credentials and session-bound proof for authenticated writes. |

The signup response contains no merchant credentials. TEST keys become eligible for one-time reveal in the installation UI after account creation. Example payloads use redacted values and represent synthetic requests. [Runtime OpenAPI](openapi.json) · [Sanitized fixtures](http-fixtures.json)
