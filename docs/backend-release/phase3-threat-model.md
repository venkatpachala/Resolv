# Phase 3 threat model

The working tree is the release baseline, not HEAD alone. Accepted Phase1–2B changes remain on `feat/backend-release`, HEAD `6754fbaa32c168d4b216d61741ccdd0c77ae6722`. Original research, frontend and remote infrastructure are untouched in this phase.

| Asset / attacker | Trust boundary and implemented control | Evidence / limitation |
|---|---|---|
| Merchant credentials / anonymous attacker | Standard PBKDF2-HMAC-SHA256, random salts, bounded input; generic login/recovery; account + peer-IP counters | `identity/accounts.py:19`; old 120k hashes remain readable; new 600k hashes; no blanket historical rewrite |
| Opaque session / stolen or fixed cookie | Random 32-byte token, SHA256 representation, server expiry/revocation and credential fingerprint | `identity/security_sessions.py:25`; issuance replaces caller-provided cookie, no client role/tenant selection |
| Customer capability / another shopper | Server-created capability, persisted customer ownership, tenant predicates and RLS | Existing customer/session tests and local PG Phase2 checks |
| Cookie bearer / hostile site | Session-bound CSRF proof + configured origin; credentialed CORS has exact origins | `security/browser.py:24`, `security/browser.py:59`; frontend must send the new header |
| Tenant supervisor / ops impersonation | Ops-only opaque domain; bearer merchant credentials rejected | `security/principals.py:7`; HTTP ops sessions never receive SQL admin credentials |
| LLM/tool injection | Trusted context overwrites graph authority fields; tool input cannot select role/tenant/verification | `runtime/support_runtime.py:1`, `controlplane/credentials.py:1`; deterministic adversarial tests, not model-quality evaluation |
| Reset token / replay or racing requests | Hash at rest, 30-minute expiry, account lock + conditional single consumption, revoke all sessions | `identity/passwords.py:71`; actual PostgreSQL two contenders: one winner |
| Reset delivery / database snapshot | Existing Fernet/MultiFernet vault, encrypted transient URL, expiry/success/dead payload removal | `identity/passwords.py:42`, `controlplane/outbox.py:1`; key custodian must configure CREDENTIAL_ENCRYPTION_KEYS; real SMTP not qualified |
| Pause/approval / privilege escalation | Distinct ops and merchant pause sources; ops decisions require checklist; approvals do not enable providers | `controlplane/security_controls.py:11`, `controlplane/security_controls.py:28` |
| Logs/evidence / secret leakage | Redaction before formatting, server request IDs, generic unexpected errors, authorized evidence projection | `observability/logging.py:1`, `gateway/errors.py:17`; no production transcript/retention audit claimed |

The runtime database identity is a trusted service principal and can perform necessary global authentication lookups. RLS is not a defense against a stolen service credential choosing another tenant GUC. Merchant/customer HTTP credentials never confer SQL credentials. Global security tables are not exposed by routes.

Residual risks: frontends need CSRF integration; legacy plaintext API-key reveal records require owner-approved reconciliation/rotation; API keys have no automatic expiry; there is one environment-configured ops identity, not teammate lifecycle management; general audit/retention/export policy remains incomplete. Distributed abuse, running workflow cancellation/fencing and remote chat latency remain Phase4 work.

No new cryptographic algorithm is introduced. Password hashing guidance: [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html); browser strategy: [OWASP CSRF](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html). Existing legacy vault reads remain for compatibility; new writes use its Fernet format.


Scope: local synthetic qualification only. Phase3 hosted migration/grants and frontend integration have NOT been executed. Financial/provider/SMTP execution remains disabled.
