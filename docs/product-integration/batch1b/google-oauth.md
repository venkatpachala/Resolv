# Google merchant sign-in

Resolv uses Authlib's authorization-code client with S256 PKCE and joserfc's signed JWT verification. The gateway requests `openid email` and uses Google's published authorization, token and key endpoints. It exchanges the authorization code server-side and discards provider tokens after validating the ID token. The resulting owner session uses the canonical gateway session ledger and carries merchant authority only. [Google OpenID Connect guide](https://developers.google.com/identity/openid-connect/openid-connect) · [Authlib OAuth client](https://docs.authlib.org/en/stable/oauth2/client/http/index.html) · [joserfc JWT validation](https://jose.authlib.org/en/guide/jwt/) · [OAuth security best practice](https://datatracker.ietf.org/doc/html/rfc9700)

## Configuration

Set the following only after approval to test a Resolv-owned Google Web application client.

| Variable | Required value |
| --- | --- |
| `RESOLV_GOOGLE_OAUTH_ENABLED` | `1` to enable the flow once credentials and origin are configured |
| `RESOLV_GOOGLE_CLIENT_ID` | Client ID from the approved Resolv-owned client |
| `RESOLV_GOOGLE_CLIENT_SECRET` | Server-only secret from the same client |
| `PUBLIC_APP_URL` | Exact serving origin such as `https://app.example.test` |
| `CREDENTIAL_ENCRYPTION_KEYS` | Existing server-only encryption-key configuration for the transient PKCE verifier |

Register the exact redirect URI in the Google Auth Platform client configuration. For the hosted placeholder origin it is `https://app.example.test/v1/auth/google/callback`. An approved local provider test can use `http://127.0.0.1:18080/v1/auth/google/callback` with the matching `PUBLIC_APP_URL`; plaintext HTTP is allowed only for loopback outside production. The application uses its configured origin and fixed callback path. The Google start and callback run in the gateway. They have no dependency on the email worker. The ordinary local browser fixture and CI require no provider client or consent. [Google redirect URI setup](https://developers.google.com/identity/openid-connect/openid-connect#setredirecturi)

## Flow and identity boundaries

1. The signup and login screens point to `GET /v1/auth/google/start` when Google sign-in is configured. The gateway limits starts per source and keeps the return path within the merchant console.
2. The authorization request uses independent random state, nonce, verifier and browser binding. The gateway saves hashes of state, nonce and binding and encrypts the verifier with the existing vault. The browser receives a short-lived `__Host-d2c_google_flow` cookie with Secure, HttpOnly, SameSite=Lax and Path=/ attributes. Browsers enforce the host-only prefix and reject a Domain attribute. The OAuth request expires after ten minutes.
3. `GET /v1/auth/google/callback` matches the state and browser cookie against the unexpired database row. It deletes and claims that row in one statement. This happens before the provider exchange, even when two callbacks arrive together. An expired, replayed or mismatched state cannot authorize the exchange.
4. The gateway validates a Google RS256 signature using Google public keys, an accepted issuer, the registered client audience and authorized party, token times, the saved nonce and a verified email. It looks up returning owners by the stable Google `sub`. No email or Google token is stored as the provider identity key.
5. A new merchant can be created with a Google-authoritative mailbox. This covers a verified Gmail address or a verified address whose domain matches Google's signed Workspace `hd` claim. A Google Account using an external mailbox without that assurance can use Resolv's email-code registration instead. Google explains that a third-party address can have changed owners after the account's original verification. [Google mailbox ownership criteria](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)

The gateway declines an attempt to sign in to an existing password account by matching its email to a Google claim. Linking is deferred. A future link operation must start from the existing owner session, require fresh password proof, carry that authenticated owner ID in a single-use linking request, validate the Google response, show an explicit confirmation, and add the subject only if no competing owner already holds it. Email equality remains insufficient. A Google-only account uses Google account recovery and has no local password-reset or password-change flow.

Provider denial, malformed or expired callback state, invalid signed claims, and token endpoint problems return the owner to a retryable sign-in experience with sanitized feedback. The gateway drops callback query parameters from Uvicorn access logs. Any external proxy configured to log requests must omit the query for this path before a real-provider test. The callback uses a no-store response and no-referrer policy so the code and state do not carry forward. The only session returned is Resolv's normal owner cookie.

## Qualification boundary

The 23 offline protocol and gateway tests passed. The protocol tests exercise the real Authlib exchange against an in-process Google transport double and signed fixture tokens. They cover PKCE, the redirect target, encrypted persisted state, expiry, browser binding, two concurrent consumers, required claims, and provider error handling. Canonical gateway tests also check first and returning sign-ins, account collision denial, the merchant and operations boundary, and fail-closed provider configuration. The restricted-role run also passed against disposable PostgreSQL 18.7. Two concurrent state consumers produced one winner, and two concurrent requests for a single provider subject created one owner. Missing or mismatched state scope, cross-browser state, state replay and existing-email collisions were denied. Run `python -m evaluation.check_postgres_google` after the existing Phase 3 PostgreSQL fixture step to reproduce those checks. There is no real Google callback, consent, external OAuth client or provider credential in this qualification. Real-provider qualification remains blocked pending owner approval, an approved client and the exact configured test origin.
