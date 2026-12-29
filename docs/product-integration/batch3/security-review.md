# Security review

All private reads resolve canonical owner/supervisor identity; all new UI writes require a current owner session and native CSRF proof even in development. Trusted-origin checks remain active. Tenant identity comes from the session; supplied document/version IDs are checked against the tenant. Shopper/ops credentials do not acquire merchant authority. PostgreSQL ENABLE/FORCE RLS and restricted runtime privileges are unchanged. No migration or privilege broadening is introduced.

Sources are untrusted reference data. Display is escaped, website HTML scripts/styles/frames/templates/SVG are stripped, and content does not alter configuration, provider tools or financial permissions. A literal malicious instruction can remain in policy text as data; safe rendering and publication do not imply that model prompt-injection resistance has been proven. Owners must inspect sources. Production parser isolation and independent real-model adversarial evaluation remain future work.

Website restrictions: HTTPS port 443, no credentials/fragments/control characters, all DNS answers public, no multicast/mapped/tunnel/NAT64 ranges, pinned address with original SNI/certificate hostname, per-hop redirect revalidation, three redirects, body/readable-text/deadline bounds, no proxy environment, cookies, forwarded auth or JS. Synthetic tests cover private/mixed DNS, redirect-to-private, content types, redirect exhaustion and pinned TLS transport. Live website interoperability is not qualified. Upstream egress policy is recommended before deployment. The design follows [OWASP SSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html), consulted 2026-12-28.

Import rate limits are persistent (20/hour/tenant). Document PDF bounds are 8 MB, 200 pages, 1 million extracted characters and 5000 chunks. Complex parser execution has no independently qualified process-sandbox guarantee; introducing such infrastructure requires a separate review. No raw source is committed to Git.

Knowledge inputs are excluded from the inherited browser sessionStorage draft helper. Saved drafts reside in tenant-scoped SQL; unsent edits stay in memory. Conflict pages preserve submitted text in escaped HTML for copying. Private responses use no-store; raw tokens and captured email helpers remain outside public routes. Browser evidence records paths/status only.

No hosted database mutation, paid inference, real provider delivery, financial enablement, deployment, push or merge is part of this work.
