# Phase 1 · Brand owner gets in: tracker

**Goal:** a brand owner reaches Resolv through Cloudflare, signs in with Google (or email and
password), fills in brand details, and connects their own Shopify store and Stripe account.
Every part is ticked only when its tests in `tests/phase1/` pass with the `not_built` marker removed.

Branches: build on `PRITAM.EXE/local-dev` (SQLite, mocks). Check the real Google, Shopify and
Stripe test accounts on `PRITAM.EXE/main` (Supabase). Then PR to `main`.

## Workflows in Phase 1 (from the v3 brand-owner screens)

| Flow | v3 screens | In Phase 1 | Missing from the designs |
|---|---|---|---|
| A1 Sign up | A1.02–A1.06 | ✅ | "Continue with Google" button; Turnstile check |
| A2 Log in | A2.01–A2.03 | ✅ | "Continue with Google" button |
| A3 Reset password | A3.01–A3.06 | ✅ (for email-and-password accounts) | — |
| A4 Session expired | A4.01–A4.02 | ✅ | — |
| A5 Log out | A5.01–A5.02 | ✅ | — |
| B1 Brand details | B1.01–B1.02 | ✅ | — |
| B5 Resume setup | B5.01–B5.03 | ✅ checklist state only | — |
| F2 Shopify | F2.01–F2.05 | ✅ | — |
| Stripe card | none | ✅ | a whole card: not connected / connect / connected / key refused |
| F4 Change password | F4.01–F4.03 | ✅ | — |
| G2 Error pages | G2.01–G2.02 | ✅ | — |
| B2–B4, C, D, E, F1, F3, F5, G1 | | later phases | |

## What each part needs (accounts and settings)

| Need | Where | `.env` names |
|---|---|---|
| Google sign-in | Google Cloud project → OAuth consent screen (External, Testing, you as test user) → OAuth client (Web). Redirect URIs: `http://127.0.0.1:8000/auth/google/callback` and the staging one | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` |
| Bot check | Cloudflare → Turnstile widget (Cloudflare's test keys work on localhost) | `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` |
| Real client IP | Cloudflare in front of staging (needs a domain on Cloudflare), or a Cloudflare Tunnel | `TRUSTED_PROXY_IPS` |
| HTTPS callbacks while developing | `cloudflared` tunnel to `127.0.0.1:8000` (Shopify requires an https redirect URL) | `PUBLIC_APP_URL` |
| Shopify connect | Shopify Dev Dashboard → new app → client id and secret, redirect URL `…/app/connections/shopify/callback`, scopes `read_orders,read_customers`; install on the dev store | `SHOPIFY_API_KEY`, `SHOPIFY_API_SECRET` |
| Stripe connect | Nothing new: the owner pastes their test key in the Stripe card (Stripe Connect OAuth comes later) | — |
| Reset email | An SMTP provider (Gmail app password, or Resend); locally the email is printed to the log | `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_USERNAME`, `SMTP_PASSWORD` |
| Encrypted store tokens | Already built (`controlplane/vault.py`) | `CREDENTIAL_ENCRYPTION_KEYS` |

## The contract the tests pin (change the code and the tests together)

| Route or seam | Does |
|---|---|
| `GET /auth/google/start` | Redirect to Google with `state`, `nonce`, PKCE `S256`; short-lived HttpOnly state cookie |
| `GET /auth/google/callback` | Check state, swap the code (`identity.google.exchange_code`), check the claims (`identity.google.check_claims`: issuer, audience, expiry, nonce, verified email), sign in; a new email creates a brand, a known email opens its brand |
| `POST /login` (+ `next`) | Lock after 5 failures in 15 minutes, same answer for known and unknown email; return to `next` only if it's a local `/app/…` path; JSON reply carries `next` |
| `POST /logout` | Ends the session on the server: the old cookie stops working |
| Session expired | `303 /login?next=<the page>` |
| `POST /forgot-password`, `POST /reset-password` | Same answer for any email; link works once, for 1 hour; a reset ends every other session (`identity.password_reset.TOKEN_TTL_SECONDS`) |
| `POST /app/account/password` | Needs the current password |
| Client IP | `CF-Connecting-IP`, believed only from `TRUSTED_PROXY_IPS`; never a raw `X-Forwarded-For` |
| Turnstile | When `TURNSTILE_SECRET_KEY` is set, sign-up needs `cf-turnstile-response`, checked by `identity.turnstile.verify(token, ip)` |
| `POST /app/brand` | Name, https website, https logo; errors name the field; the brand comes from the cookie |
| `GET /app/connections/shopify/start?shop=` / `…/callback` | Shopify OAuth: myshopify address only, HMAC and state checked, code swapped by `controlplane.shopify_oauth.exchange_code`, token sealed |
| Stripe save | `controlplane.connections.verify_stripe_key` must pass; a live key is refused while the brand is in test mode |

## Parts, in build order

Each part ships its backend, its `web/` screen, and flips its tests from xfail to pass.

| ✓ | Part | Builds | Tests that flip |
|---|---|---|---|
| ☐ | 0 · Agree with Venkat | Who owns `identity/` (Notion gives auth to Venkat); removing the scaffold's Grok auth broker from `web/`; the Phase 1 contract above | — |
| ☐ | 1 · Sessions done right | An owner-session table: the cookie carries a session id; logout and password changes revoke it; expiry → `/login?next=`; safe return-to | `test_a_password_sign_in.py` (logout, expiry, return-to, JSON next) |
| ☐ | 2 · Lockout | 5 failures in 15 minutes, counting failures only (production today counts every attempt); identical replies | `test_a_password_sign_in.py` (lockout ×3) |
| ☐ | 3 · Cloudflare edge | Real client IP; Turnstile on sign-up, log-in, forgot-password; tunnel for local HTTPS | `test_cloudflare_edge.py` |
| ☐ | 4 · Google sign-in | OIDC with PKCE through the Google Cloud client; link by verified email | `test_a_google_sign_in.py` |
| ☐ | 5 · Reset and change password | Single-use 1-hour link by email; change password in Account | `test_a3_password_reset.py` |
| ☐ | 6 · Brand details and setup checklist | B1 form; the setup steps' done/not-done state that B5 shows | `test_b1_brand_details.py` |
| ☐ | 7 · Shopify connect | Dev Dashboard app, OAuth, real health check (read the shop name) | `test_f2_store_connections.py` (Shopify) |
| ☐ | 8 · Stripe connect | Verify the key with Stripe (read-only), refuse live keys in test mode, Stripe card | `test_f2_store_connections.py` (Stripe) |

Commit after every 4 parts; push when Phase 1 is complete.

## Frontend pattern

- **One frontend: `web/`** (TanStack Start), as the build plan settled. The FastAPI backend is a
  JSON API and owns every session: it sets the HttpOnly cookie; `web/` never holds a token.
- `web/` reaches the API on the same origin through its proxy (`web/src/lib/d2c/upstream.server.ts`,
  `shouldProxy`). Phase 1 adds `GET /auth/*` and the new `/app/...` routes to that list.
- The scaffold's own sign-in (`web/src/lib/auth/*`, Better Auth through an outside "Grok" broker)
  is replaced by calls to the backend.
- Screens are built from the v3 components and tokens (`docs/product-design/v3/components`).

## Findings while writing the tests

- The sign-up limit can be dodged today: `_client_ip` trusts any `X-Forwarded-For` (fixed in Part 3).
- Logout only deletes the cookie; a copied cookie keeps working for 12 hours (fixed in Part 1).
- In production, the login limit counts every attempt, including correct ones (fixed in Part 2).
- Most Shopify stores take payment through Shopify Payments, so a brand's Stripe account often
  can't refund a Shopify order (build plan, risk 3). Stripe connect is still worth having for
  brands that use Stripe, but Shopify's `refundCreate` stays the main refund path.
