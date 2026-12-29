# Section 2 security and data boundaries

- Owner pages and mutations derive tenant authority from the persistent owner session. The staff API also accepts the existing supervisor bearer. Shopper session and widget credentials do not qualify. Session expiry, revocation and cross-tenant API/RLS denials are exercised.
- Cookie-authenticated form writes require the canonical origin and CSRF checks. A stale revision is a consistency control after authentication. It does not grant authority.
- Profile values use common server normalization and bounded validation. A bare domain may become HTTPS. HTTP, URL credentials and malformed hosts are rejected. The server stores the website value without fetching it.
- Jinja escapes submitted and persisted strings. The widget preview assigns text via `textContent` and admits only validated hex in style properties. The public JSON is explicitly allowlisted. The support email is a deliberate public contact field. Owner identity, cookies, approval configuration and private limits are excluded.
- Existing PostgreSQL RLS and runtime grants remain intact. Process races, atomic writes and rollback are qualified under `d2c_test_app`. No migration, storage provisioning or remote mutation is involved.
- Synthetic verification uses the local encrypted fixture. The Chromium race assertions inspect POSTs in memory and report only those fields needed for consistency. Logs and browser fixture state remain outside tracked files. Provider-facing delivery and Google consent from Section 1 remain unqualified in live environments.

Logo storage, automatic installation verification, full later V3 policy/Test/install/inbox workflows and longitudinal dashboard metrics remain deferred. The approved financial, order and provider boundaries stay unchanged.
