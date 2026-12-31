# Phase 1 · Brand owner gets in: tracker

**Goal:** a brand owner reaches Resolv through Cloudflare, signs in with Google (or email and
password), fills in brand details, and connects their own Shopify store and Stripe account.
Every part is ticked only when its tests in `tests/phase1/` pass.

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

## Where Phase 1 lives

All Phase 1 code is new, in `resolv/`. The older folders (`gateway/`, `identity/`, `controlplane/`,
`web/`, …) are legacy and are not edited without Venkat's agreement; `resolv/` reuses them by import.

```
resolv/
  app.py            the app: new routes first, then the legacy app mounted at "/"
  config.py         settings read from .env (cookie names, PUBLIC_APP_URL, what is configured)
  models.py         new tables: resolv_owner_sessions, resolv_attempts, resolv_password_resets,
                    resolv_oauth_states, resolv_brand_profiles (tenant-locked on Postgres)
  mail.py           reset emails: SMTP when set, a local log copy otherwise (never in production)
  auth/             sessions, lockout, Cloudflare edge (client IP, Turnstile), accounts, Google, reset
  brand/profile.py  brand details and the setup checklist
  connections/      Shopify OAuth, Stripe key check, "Test connection"
  web/              routes, Jinja templates, and the v3 CSS copied into static/css
```

Run it: `scripts/dev.ps1` (it now starts `resolv.app:app`), or
`uv run --env-file .env uvicorn resolv.app:app --port 8000`.

## The contract the tests pin (change the code and the tests together)

| Route or seam | Does |
|---|---|
| Cookie `resolv_session` | A random id; the server keeps the session (`resolv.auth.sessions`), 12 hours, revoked on log out, reset and password change |
| The gate on every `/app…` page | No session → `303 /login?next=<page>` for a page, `401` for JSON. A good session also opens the legacy `/app` pages: the gate hands the legacy app a fresh legacy owner pass on each request; the browser never stores one |
| Cross-site POST | Refused (`403`) when the `Origin` header is another site |
| `POST /signup` | 8+ character password, used email refused; 30 per network per hour; Turnstile when on; lands on `/app/brand` |
| `POST /login` (+ `next`) | Locked after 5 failures in 15 minutes (`resolv.auth.limits`), same answer for known and unknown email; a good log-in clears failures; `next` only if a local `/app…` path, else `/app`; JSON reply carries `next` |
| `POST /logout` | Ends the session on the server |
| `GET /auth/google/start` / `…/callback` | 404 when not configured. State (single use, 10 minutes), nonce, PKCE `S256`, HttpOnly state cookie; code swapped by `resolv.auth.google.exchange_code`; claims checked by `resolv.auth.google.check_claims` (issuer, audience, expiry, nonce, verified email); a new email creates a brand → `/app/brand`, a known email opens its brand |
| `POST /forgot-password`, `POST /reset-password` | Same answer for any email; link works once, for 1 hour (`resolv.auth.reset.TOKEN_TTL_SECONDS`); a reset ends every session; email through `resolv.mail.send` |
| `POST /app/account/password` | Needs the current password; keeps this session, ends the others |
| Client IP | `CF-Connecting-IP`, believed only from `TRUSTED_PROXY_IPS`; never `X-Forwarded-For` (`resolv.auth.edge.client_ip`) |
| Turnstile | When `TURNSTILE_SECRET_KEY` is set: sign-up, log-in and forgot-password need `cf-turnstile-response`, checked by `resolv.auth.edge.verify(token, ip)` |
| `GET /app` | Home with the setup checklist: brand, Shopify, Stripe (optional), policies |
| `POST /app/brand` | Brand name (required, ≤128), website (required; `mybrand.com` is accepted and stored as `https://mybrand.com`), support email (required), support hours (optional, ≤80), logo upload (PNG, JPG or SVG up to 1 MB, checked by its bytes; SVG with script refused), brand colour (swatch or hex, default `#0F0F0F`). Errors name the field and the form keeps what was typed; the brand comes from the session |
| `GET /brand/{brand id}/logo` | The logo, public (the widget shows it); `nosniff` and a sandbox CSP so an SVG can never run script |
| `GET /metrics` | `auth_events_total{event, outcome}` for signup, login, lockout (started, refused), reset, logout, google, password_change, shopify_connect, stripe_connect, bot_check. Token-protected in production (`METRICS_TOKEN`) |
| `GET /app/connections/shopify/start?shop=` / `…/callback` | 503 when not configured. myshopify address only; HMAC, state, same brand and same shop checked; code swapped by `resolv.connections.shopify.exchange_code`; token sealed |
| `POST /app/connections/stripe` | `resolv.connections.stripe.verify_key` must pass; a live key, or a test key whose account reports live mode, is refused while the brand is in test mode |
| `POST /app/connections/{shopify,stripe}/test` | Stored credential check; with `TOOLS_MODE=live` also a read-only call (Shopify shop name, Stripe account) |

## Parts, in build order

| ✓ | Part | Built in | Tests |
|---|---|---|---|
| ☑ | 0 · Agree with Venkat | Settled 2026-12-24: Preetam's decisions stand without Venkat's sign-off | — |
| ☑ | 1 · Sessions done right | `resolv/auth/sessions.py`, the gate in `resolv/app.py` | `test_a_password_sign_in.py`, `test_b5_home_and_gate.py` |
| ☑ | 2 · Lockout | `resolv/auth/limits.py` (counts failures only, kept in the database) | `test_a_password_sign_in.py` |
| ☑ | 3 · Cloudflare edge | `resolv/auth/edge.py`; Turnstile on sign-up, log-in, forgot-password. Not yet: a tunnel for local HTTPS | `test_cloudflare_edge.py` |
| ☑ | 4 · Google sign-in | `resolv/auth/google.py`, `resolv/web/auth_routes.py` | `test_a_google_sign_in.py` |
| ☑ | 5 · Reset and change password | `resolv/auth/reset.py`, `resolv/mail.py`, Account page | `test_a3_password_reset.py` |
| ☑ | 6 · Brand details and setup checklist | `resolv/brand/profile.py`, Brand and Home pages: every field of the design's brand step | `test_b1_brand_details.py`, `test_b5_home_and_gate.py` |
| ☑ | 9 · Watch | `resolv/metrics.py`: `auth_events_total` on `/metrics` | `test_watch_metrics.py` |
| ☑ | 7 · Shopify connect | `resolv/connections/shopify.py`, `health.py`, Connections page | `test_f2_store_connections.py` |
| ☑ | 8 · Stripe connect | `resolv/connections/stripe.py`, the Stripe card | `test_f2_store_connections.py` |

Ticked = built and passing on `PRITAM.EXE/local-dev`: 120 Phase 1 tests on SQLite and on Postgres
(`scripts/test-postgres.ps1 tests/phase1`), with the 317 legacy tests still passing.
Real accounts are checked on `PRITAM.EXE/main-test` (Supabase; see `docs/setup/staging-real-accounts.md` on that branch): a Google OAuth client, a Turnstile
widget, a Shopify Dev Dashboard app and a tunnel for its https callback, an SMTP sender.

## Staging on real accounts (PRITAM.EXE/main-test)

| Done | What | Where | Tests |
|---|---|---|---|
| ☑ | Supabase setup also creates the `resolv_*` tables and the brand-profile tenant lock | `scripts/supabase_setup.py` | `tests/scripts/test_supabase_setup.py` |
| ☑ | Production-mode start only checks the schema, never changes it (the `d2c_app` login can't) | `resolv/app.py` `check_schema` | `tests/phase1/test_staging_start.py` |
| ☑ | `/metrics` lists `auth_events_total` from the first scrape, not after the first event | `resolv/app.py` | `test_watch_metrics.py` |
| ☑ | Settings merge (`.env`, staging defaults, `.env.staging`), `init`, account checks, `serve` | `scripts/staging.py`, `scripts/staging.ps1`, `.env.staging.example` | `tests/scripts/test_staging.py` |
| ☑ | Staging errors reach Sentry as **staging**, not production | `observability/sentry.py` (`SENTRY_ENVIRONMENT`) | `tests/observability/test_sentry_setup.py` |
| ☐ | Live run on the real accounts (you) | `docs/setup/staging-real-accounts.md` | `tests/staging` with `STAGING=1` |

Built and passing: 456 tests on SQLite, and Phase 1 + scripts + Sentry (169) on Postgres. The live
suite was dry-run in-process against the production-mode app, where all 8 checks pass. That dry run
found two things, both fixed: production mode needs `SHOPIFY_API_VERSION` named, and the sign-in
counter was missing from `/metrics` until the first event. The last row is ticked after the guide's
green flag holds on your accounts.

## Frontend pattern

- **Phase 1 pages are server-rendered** by the new app (Jinja templates in `resolv/web/templates`)
  with the v3 CSS (tokens and components) copied into `resolv/web/static/css`. One origin, no build
  step, and the backend owns every session (HttpOnly cookie; no token in the browser).
- The v3 class names are used as designed (`auth-card`, `console`, `side`, `settings`, `subnav`,
  `conn`, `checklist`, `banner`, `field`, `btn`), so the pages match the v3 screens.
- `web/` (Venkat's TanStack scaffold) is legacy and is left alone. If the team moves the owner
  console to `web/` later, these routes already answer JSON for every action.

## Rulings made while building

- New package `resolv/` instead of editing legacy folders: the user's rule. Cost if wrong: two
  places hold auth code until legacy `identity/` login is retired.
- The legacy app is mounted under the new one, and legacy `/app` pages are opened with a legacy
  pass made fresh from the Resolv session on each request. Cost if wrong: legacy API routes outside
  `/app` still accept an old `d2c_owner` cookie, but nothing hands one out any more.
- Lockout counts failures per email in the database (`resolv_attempts`), so it holds across workers.
- `TOOLS_MODE=live` decides whether "Test connection" calls Shopify or Stripe.
- In production with no `SMTP_HOST`, a reset email is not logged (it would put the link in logs).

## Findings while writing the tests

- The legacy sign-up limit can be dodged: `_client_ip` trusts any `X-Forwarded-For` (the new app fixes it in Part 3).
- Legacy logout only deletes the cookie; a copied cookie keeps working for 12 hours (the new app fixes it in Part 1).
- In production, the legacy login limit counts every attempt, including correct ones (the new app fixes it in Part 2).
- Most Shopify stores take payment through Shopify Payments, so a brand's Stripe account often
  can't refund a Shopify order (build plan, risk 3). Stripe connect is still worth having for
  brands that use Stripe, but Shopify's `refundCreate` stays the main refund path.
