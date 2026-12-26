# OAuth source remediation and acknowledged historical exposure

The shared Grok preview OAuth credential was already present in published `main`
through ancestor `f8e4bfb025308318cb639c5a21f5682c50e6c2ae`. Its owner and
invalidation remain unconfirmed. The owner has acknowledged this existing exposure
and authorized a normal backend branch publication with clean new source content.
This does not establish that the credential is invalid or that shared history is
fully remediated. No shared history is rewritten.

The first integration commit removes the embedded credential fallback, reads the
OAuth pair exclusively from server environment variables, rejects partial
configuration, and retains the server-only module boundary. An explicit guard
prevents missing authentication configuration from selecting a development user.
It does not disable authentication, bypass login, or introduce a replacement
OAuth credential. No live credential validation or provider contact is performed.

The offline checks are reproducible with Node 24 (or a compatible Node release):

```bash
node web/scripts/check-oauth-remediation.mjs
```

Production build, TypeScript and client-import rejection were qualified for these
exact source files in the accepted local checkpoint. The integration verification
records source equality and fresh source/commit scanning separately from the
known historical exposure. Confidential credentials must never use VITE-prefixed
variables, browser props/storage, URLs, examples or logs.
