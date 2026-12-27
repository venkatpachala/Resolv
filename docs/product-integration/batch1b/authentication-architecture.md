# Merchant authentication architecture

FastAPI serves the integrated V3 pages and owns merchant authentication. Password sign-in, OTP completion and Google sign-in all issue the existing persisted owner session. Session lookup verifies the owner, tenant, current credential digest, expiry and revocation. Operations and shopper credentials remain separate.

Password signup creates a pending record and an encrypted verification message. OTP completion commits the owner, tenant, two TEST credentials and session together. The onboarding screen owns the existing one-time test-key reveal. Historical owners retain password sign-in and show their mailbox as unverified. Batch 1B adds no forced migration for these accounts.

Signup and recovery use the existing browser origin boundary. Verification and resend additionally use an independent pending-cookie proof. Authenticated writes retain the existing owner-session CSRF proof. Google uses a separate browser-bound, single-use OAuth request and joins the owner lifecycle only after verification of the Google assertion. Credential recovery and password change revoke existing sessions. The worker handles delivery using its own restricted database sessions.

- [Email verification](email-verification.md)
- [Google OIDC and account linking](google-oauth.md)
- [Revision 005 and role grants](database-migration.md)
- [HTTP contracts](api-contracts.md)
