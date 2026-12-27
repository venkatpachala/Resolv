# Transactional email delivery

Authentication email uses the existing `delivery_outbox` and `python -m controlplane.worker`. Signup records the challenge and its encrypted message in the same transaction. Recovery records the hashed reset token and its encrypted link in one transaction. A password change queues a security notice when authentication mail is available. SMTP and HTTPS run after the read transaction closes. An authenticated product session, provider capability or shopper notification is never inferred from a queued message.

| `AUTH_EMAIL_MODE` | Behaviour | Configuration |
| --- | --- | --- |
| `disabled` | Default. No authentication mail delivery. Old transient messages expire and are purged. | None |
| `capture` | Synthetic test fixture keeps the encrypted outbox payload for local inspection. No network call. | `APP_ENV=test`, disposable database and a `.test` recipient |
| `smtp_sink` | Local developer inbox. Reports sink acceptance. Plain SMTP is allowed only to an explicitly configured loopback listener with no credentials. | Nonproduction, `AUTH_EMAIL_FROM`, `AUTH_SMTP_HOST=127.0.0.1`, `AUTH_SMTP_PORT=1025`, `.test` recipient |
| `smtp` | Authenticated SMTP relay, with certificate and hostname verification. Use the relay's required `starttls` or `implicit` TLS. | `AUTH_EMAIL_FROM`, `AUTH_SMTP_HOST`, `AUTH_SMTP_PORT`, `AUTH_SMTP_TLS`, `AUTH_SMTP_USERNAME`, `AUTH_SMTP_PASSWORD` |
| `resend` | Resend's transactional HTTPS API with a stable idempotency key per job. | `AUTH_EMAIL_FROM`, `AUTH_RESEND_API_KEY` |

Start the gateway and worker with the same configuration and vault keys. The worker processes the encrypted authentication jobs using the restricted database role. Use a verified sender on a Resolv-owned domain and confirm provider quotas before enabling real traffic. Authentication sender settings are separate from legacy `SMTP_*` customer notification settings. A job binds the configured delivery mode at creation. A capture or sink job cannot later reach a real provider after a mode change. Re-request an unexpired authentication message after changing modes.

## Provider options

Resend's API can accept a stable idempotency key and deduplicate retries within its documented 24-hour window. The selected API path uses a sending-only key, the fixed HTTPS endpoint and a verified sender domain. Configure SPF and DKIM and keep click tracking disabled for authentication links. Account- and plan-specific daily/monthly quotas and request limits apply. [Send Email](https://resend.com/docs/api-reference/emails/send-email) · [Idempotency keys](https://resend.com/docs/dashboard/emails/idempotency-keys) · [Verified domains](https://resend.com/docs/dashboard/domains/introduction) · [Usage limits](https://resend.com/docs/api-reference/rate-limit)

An existing approved SMTP relay avoids a new provider account. Brevo's SMTP relay also works with a verified sender and SMTP-specific credential over implicit TLS. Confirm the host, TLS mode, sender and effective limits with the approved provider. SMTP Message-ID offers correlation but does not guarantee duplicate suppression after an ambiguous network failure. [Brevo SMTP integration](https://developers.brevo.com/docs/smtp-integration) · [Brevo sender and delivery guidance](https://developers.brevo.com/docs/send-a-transactional-email)

## Message state and privacy

- `pending` means the message is queued. It says nothing about receipt.
- `provider_accepted` means the remote API or SMTP relay accepted the submission. No webhook or inbox-confirmation mechanism is qualified in this batch.
- `sink_accepted` means the configured loopback SMTP sink accepted the submission.
- `dead` means the job expired, became obsolete, failed permanently or exhausted its retry budget.

The worker dispatches one message at a time per instance. A per-job database lease coordinates multiple instances. Six delivery attempts and capped exponential backoff handle transient errors, including a bounded `Retry-After` when provided. Stable provider idempotency and a database execution lease mitigate duplicate sending. Messages already in flight may arrive after resend or consumption. Their invalidated code or token remains unusable. The worker purges transient bodies on acceptance, permanent failure, expiry or obsolescence. Raw provider errors, credentials, OTPs and reset tokens are omitted from delivery status and logs.

A missing or invalid transport configuration prevents real delivery. An unavailable mode keeps recovery responses generic and does not claim delivery. The 30-minute reset link uses the configured HTTPS application origin and a URL fragment. Password replacement and previous-session revocation still take effect when an optional security notice cannot be queued.

Real provider acceptance and inbox receipt require separate owner approval and a test recipient. Keep provider keys and credentials in protected server configuration. Configure the approved sender and DNS with the provider, confirm the dashboard event and recipient inbox separately, and record sanitized evidence.

## Deterministic qualification

`python -m pytest tests/platform/test_auth_mail.py -q` passed eight tests against disposable SQLite. The test suite exercises a real loopback SMTP sink and uses in-process HTTPS and verified-TLS SMTP transport doubles for external providers. It verifies no database checkout during HTTPS delivery, stable idempotency after an ambiguous response, bounded retries, permanent rejection, expiry and supersession, capture-mode isolation, and payload erasure. No external service was contacted.

A separate fresh PostgreSQL 18.7 disposable instance accepted verification, then password recovery and its change notice through the actual worker using the restricted `d2c_test_app` role and an HTTPS provider double. The test checked that the normal role scope hid the reserved queue, the worker held no database connection during each provider call, and every accepted message erased its sealed payload. This verifies the database and transport contract in isolation. Real provider acceptance and inbox receipt remain unexecuted.
