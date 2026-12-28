# Website import engineering audit

The importer reads one explicitly selected public HTTPS page. Production DNS and TLS code is exercised with controlled doubles; the browser fixture injects synthetic DNS/HTTP responses. **No live public website qualification is claimed.**

Verified boundaries:

- HTTPS on port 443; no credentials, fragments or control characters.
- All DNS answers must be public. Private, loopback, link-local, shared, multicast, reserved, mapped, tunnel and NAT64 destinations are rejected.
- Validated address is pinned to the socket. Original hostname is retained for TLS SNI/certificate verification. No environment proxy, cookie, forwarded authentication or script execution.
- Every redirect is revalidated; loops exceed the three-redirect bound. A synthetic DNS change from public to link-local during a same-host redirect is denied.
- Bounded DNS wait with four resolver slots; aggregate network deadline; socket shutdown on deadline.
- Maximum 1 MB body and 100000 readable characters. Declared oversize and actual oversize responses are rejected. Malformed Content-Length and truncated declared bodies are rejected.
- HTML/plain-text only; compressed and non-UTF8 content are rejected explicitly rather than silently corrupted.
- Scripts/styles/frames/templates/SVG and navigation/header/footer/aside/form controls are excluded. Malformed but readable HTML is parsed as text; empty or navigation-only content fails honestly.
- Final URL is retained with immutable source text and digest. Different URLs do not collapse into one source solely because text matches.

Controlled unit/service/browser cases cover valid source, malformed URL/scheme, resolver failure, DNS timeout, network timeout, redirects, response lengths/types, empty/malformed HTML, navigation exclusion, provenance, cancellation/retry, duplicate source and rejected-source preservation of existing publication. No sensitive network service is contacted.

The fixed-length response check prevents accepting a partially delivered policy as complete. Navigation filtering avoids treating menus as policy text. Neither filtering nor owner confirmation proves semantic extraction or resistance to model prompt injection. UTF-8-only scope, no crawling, no authenticated/dynamic pages and no connected Shopify remain explicit limitations. Production egress and parser/process isolation require separate deployment review.
