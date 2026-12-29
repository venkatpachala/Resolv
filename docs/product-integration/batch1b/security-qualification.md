# Batch 1B security qualification

| Boundary | Evidence |
| --- | --- |
| Unverified signup has no merchant authority | API and V3 browser tests deny owner pages and settings before challenge completion. PostgreSQL verifies no owner before completion and TEST-only credentials after it. |
| OTP and persistent abuse limits | API coverage includes incorrect, expired, superseded and replayed codes, exhausted attempts, resend limits and duplicate signup. PostgreSQL checks one same-flow winner and one distinct-flow owner, immutable pending columns and atomic first-window rate accounting. |
| Browser and session separation | Chromium tests use separate owner and shopper contexts, check origin and CSRF denials, and cover session persistence, logout and recovery. Restricted PostgreSQL checks owner and operations separation, concurrent reset consumption and session revocation. |
| Federated account safety | Signed test fixtures cover signature and claim verification. Protocol doubles cover PKCE and callback outcomes. PostgreSQL rejects replay, state mismatch, email collision and duplicate subject ownership. |
| Outbox and provider isolation | Worker tests cover capture, no network while a transaction is open, retry, permanent failure, lease behavior, redacted responses and cleanup. Provider acceptance and inbox receipt are tracked separately. |
| Operations and execution fencing | Dedicated Phase 4B checks use synthetic fixtures and restricted runtime access. |

Local logs and fixtures that contain transient secrets stay in disposable storage. Use the sanitized HTTP fixtures for review. Real email, production proxy logging, real consent and hosted database checks require separate qualification.
