# V3 authentication screens

The FastAPI gateway serves the existing V3 account layouts, typography, icons, form controls and console shell. The email confirmation screen extends the same account card and uses the existing confirmation artwork. The browser submits native forms to the gateway.

| Screen | Template | Canonical flow |
| --- | --- | --- |
| Registration | `signup.html` | `POST /signup` starts pending registration. The next page asks for mailbox confirmation. |
| Email confirmation | `verify_email.html` | `POST /v1/auth/verify-email` checks the six-digit code. `POST /v1/auth/resend-verification` requests a new code after the cooldown. |
| Login | `login.html` | `POST /login` uses the existing password and session lifecycle. The Google button is available when the gateway enables it. |
| Recovery | `forgot.html`, `reset.html` | The recovery form uses the same generic confirmation for known and unknown accounts. The reset form consumes the token from the URL fragment and returns to login after success. |
| Account settings | `account.html` | The gateway supplies email verification and Google identity status for the signed-in owner. The page retains native password change and logout. |

The confirmation has one labeled input so keyboard navigation, full-code paste and one-time-code autofill work together. The resend timer displays a gateway-provided cooldown. The server owns replay, attempts, expiry and activation. The page displays a masked email and generic queue status while the pending registration is active. It only shows a confirmed result after the gateway accepts the code and issues the owner session.

The account settings page distinguishes verified email from a legacy account without established mailbox ownership. Google login uses the gateway entry point when configured. Turnstile remains outside this batch. Passwords, codes, OAuth tokens and the pending registration cookie stay out of test evidence. Test email capture is restricted to the disposable browser fixture and synthetic addresses.

## Local Chromium qualification

Both browser suites passed against the actual gateway on Linux, using an isolated SQLite fixture and encrypted synthetic mail capture. `npm --prefix tests/browser-v3 test` ran the product and auth suites with an explicit fixture state file and loopback base URL.

- The auth suite exercised V3 signup, masked address, pending-session denial, form proof and origin denials, wrong and expired codes, resend, obsolete code rejection, formatted paste, account creation, verified status, duplicate signup, login, recovery, session revocation and Google unavailable feedback.
- The product suite completed verification at a mobile viewport, then continued through the one-time test key, policy document upload, shopper chat, handoff, merchant reply and case resolution.
- The run captured 31 auth mutation responses and 123 product responses. Both suites recorded zero uncaught page errors. The auth suite also checked that its browser made zero external requests. The desktop and mobile verification screenshots were taken before entering an OTP.

Google consent and real email receipt require the separately approved external checks. [Developer setup](developer-setup.md) · [Manual acceptance](manual-acceptance-checklist.md)
