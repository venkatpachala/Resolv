# Staging on real test accounts

Branch: `PRITAM.EXE/main-test`. This branch is local-dev plus what you need to run Phase 1 against
real accounts in test mode: the Supabase database, Google sign-in, Cloudflare Turnstile and a
tunnel, a Shopify app on a development store, a Stripe test key, and real reset emails. Once a
feature passes here, it can move up to `PRITAM.EXE/main`.

| | local-dev | staging (this guide) |
|---|---|---|
| Database | SQLite file | Supabase Postgres, as the `d2c_app` login (cannot bypass row-level security) |
| Mode | development | production (`APP_ENV=production`): the same start-up rules as the deployed app |
| Tools | mocked (`TOOLS_MODE=mock`) | live (`TOOLS_MODE=live`): Test connection calls Shopify and Stripe |
| Address | http://127.0.0.1:8000 | https through a Cloudflare tunnel (`PUBLIC_APP_URL`) |
| Reset email | printed in the log | sent over SMTP |
| Sentry label | development | staging |
| Settings | `.env` | `.env`, then the staging defaults, then `.env.staging` (git-ignored) |

Nothing here uses live money: Stripe accepts only `sk_test_` keys, and refunds stay off.

## 1. Database: create the new tables on Supabase (once, and again after a schema change)

```powershell
uv run --env-file .env python scripts/supabase_setup.py
```

This now also creates the Phase 1 `resolv_*` tables and the tenant lock on brand profiles. It
gives `d2c_app` a new password and writes it to `SUPABASE_DATABASE_URL` in `.env`. Staging uses
that address as `DATABASE_URL`. The app never changes tables in production mode: if one is
missing it refuses to start and names this script.

## 2. Create .env.staging

```powershell
.\scripts\staging.ps1 -Init
```

This copies `.env.staging.example` and fills in `CREDENTIAL_ENCRYPTION_KEYS` and `METRICS_TOKEN`
with fresh random values. Keep `CREDENTIAL_ENCRYPTION_KEYS`: it seals the stored Shopify and
Stripe tokens, so if you lose it you have to reconnect each store. Fill in the rest below, then
run `.\scripts\staging.ps1 -Check` after each step. It prints `ok`, `fail`, `skip` or `warn`
for each account, and never prints a key.

## 3. Address: Cloudflare tunnel

Install it with `winget install --id Cloudflare.cloudflared`.

- **Quick tunnel** (no domain needed; this is the default): `.\scripts\staging.ps1 -Tunnel` starts
  cloudflared first. It reads the new `https://….trycloudflare.com` address from the tunnel log,
  writes it to `PUBLIC_APP_URL` in `.env.staging`, then checks and starts the app. The address
  changes every time the tunnel starts, so the script prints the three URLs to paste each session:
  - Google, Authorized redirect URI: `<address>/auth/google/callback`
  - Shopify, App URL: `<address>/app/connections`
  - Shopify, Allowed redirection URL: `<address>/app/connections/shopify/callback`

  To set an address by hand: `uv run python scripts/staging.py set-url <address>`, then `-Stop` and start
  again (the app reads its settings when it starts).
- **Named tunnel** (fixed address, needs a domain on Cloudflare): do this once:
  ```powershell
  cloudflared tunnel login
  cloudflared tunnel create resolv-staging
  cloudflared tunnel route dns resolv-staging staging.<your-domain>
  ```
  In `%USERPROFILE%\.cloudflared\config.yml` set `tunnel: resolv-staging`, its
  `credentials-file`, and an ingress rule for `staging.<your-domain>` that points to
  `http://127.0.0.1:8000`. In `.env.staging` set `STAGING_TUNNEL=resolv-staging` and
  `PUBLIC_APP_URL=https://staging.<your-domain>`.

`TRUSTED_PROXY_IPS=127.0.0.1` is already set. cloudflared runs on this machine, so each owner's
own address comes from `CF-Connecting-IP`, and lockouts and sign-up limits count the owner, not
the tunnel.

## 4. Google sign-in

1. Go to Google Cloud console, create a project, open **APIs & Services**, then **OAuth consent screen**.
   Choose External and leave it in Testing. Add your testing Gmail as a test user.
2. Open **Credentials**, then **Create credentials**, then **OAuth client ID**, type **Web application**.
3. Under **Authorized redirect URIs**, add `PUBLIC_APP_URL` + `/auth/google/callback`. The check
   prints the exact value.
4. Put the client ID and secret into `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.

## 5. Cloudflare Turnstile (the bot check on sign up, log in and forgot password)

1. In the Cloudflare dashboard, open **Turnstile**, then **Add widget**. Set the hostname to your
   tunnel host, the mode to Managed. With quick tunnels, enter `trycloudflare.com`: a widget's
   hostname also covers its subdomains, so you don't update it each session. If Cloudflare refuses
   that hostname, use the test keys below.
2. Put the keys into `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY`.

With real keys, a script cannot pass the check, so the scripted sign-up test skips itself and you
sign up by hand. To run that test too, temporarily use Cloudflare's always-pass test keys: site
key `1x00000000000000000000AA`, secret `1x0000000000000000000000000000000AA`.

## 6. Shopify app on your development store

1. In the Shopify Dev Dashboard, open your app's settings. Copy the Client ID into
   `SHOPIFY_API_KEY` and the Client secret into `SHOPIFY_API_SECRET`.
2. App URL: `PUBLIC_APP_URL` + `/app/connections`. Allowed redirection URL: `PUBLIC_APP_URL` +
   `/app/connections/shopify/callback`. The check prints both values.
3. Scopes: `read_orders,read_customers`.
4. `SHOPIFY_API_VERSION=2026-10` is already set. Production mode needs it named, and it must be a
   stable quarterly version less than a year old.

The check cannot prove the secret on its own. The first Connect does that: Shopify signs the
callback with it.

## 7. Stripe (test mode)

`STRIPE_SECRET_KEY` from `.env` is checked with a read-only balance call. Live keys are refused
and never sent. In the product, the owner pastes their own `sk_test_` key on Connections.

## 8. Reset email (SMTP)

For Gmail, turn on 2-Step Verification and create an App password. Then set `SMTP_HOST` to
`smtp.gmail.com`, `SMTP_PORT` to `587`, `SMTP_USERNAME` and `SMTP_FROM` to that Gmail address,
and `SMTP_PASSWORD` to the app password. The check signs in to the mail server and sends nothing.
In production mode, a reset link is never written to the log.

## 9. Run it

```powershell
.\scripts\staging.ps1 -Check     # every line ok (public url may warn until the tunnel is up)
.\scripts\staging.ps1 -Tunnel    # tunnel first, its address saved, then the app; paste the 3 printed URLs
$env:STAGING=1; uv run pytest tests/staging -v
.\scripts\staging.ps1 -Stop
```

`tests/staging` talks to `PUBLIC_APP_URL` over https, the way a browser would:

- health
- the console gate
- the login page options
- `/metrics` needs the token
- a post from another site is refused
- Turnstile is enforced
- Google starts with PKCE and our redirect
- sign up, then brand details, then log out

The sign-up test leaves one `staging-check-…@example.com` account in the staging database.

### By hand, in the browser at PUBLIC_APP_URL

1. Sign up with email and password, passing the Turnstile check.
2. Log out. Then log in with Google using your testing Gmail.
3. Brand details: name, website, support email, hours, colour and a logo. Open the logo's public link.
4. Connections: connect Shopify (approve on your dev store). Paste the Stripe test key. Press
   **Test connection** on both.
5. Forgot password: the email arrives, the link works once, and it expires after an hour.
6. Enter a wrong password 5 times: the account locks for 15 minutes.
7. Account: change the password, then log out.

## 10. Where to look

- `logs\staging.log`: one JSON line per console request (no emails, no keys).
- Sentry: environment **staging**, every trace sampled.
- `/metrics` with `Authorization: Bearer <METRICS_TOKEN>`: `auth_events_total{event,outcome}`.
- Supabase table editor: `resolv_*` tables. Brand profiles are tenant-locked.

## Green flag to move to PRITAM.EXE/main

- `.\scripts\staging.ps1 -Check` reports "staging ready".
- `tests/staging` passes (the sign-up test may skip with real Turnstile keys).
- Every step under "By hand" works.
- No new errors in Sentry (staging), and the full local suite passes on SQLite and on Postgres.

## When it goes wrong

| You see | Do |
|---|---|
| `database setup is not finished (...)` on start | run step 1 again |
| `login … can bypass row-level security` | `SUPABASE_DATABASE_URL` points at the admin login; run step 1 again |
| `SHOPIFY_API_VERSION must be …` | keep `SHOPIFY_API_VERSION` at a quarterly version less than a year old |
| Google says `redirect_uri_mismatch` | the redirect URI in Google must equal `PUBLIC_APP_URL/auth/google/callback` exactly |
| "Please complete the check" on every form | the Turnstile hostname doesn't match your tunnel host |
| Shopify says "That Shopify connection could not be confirmed" | the Allowed redirection URL or `SHOPIFY_API_SECRET` is wrong |
| Signed in, but bounced back to log in | you opened http instead of `PUBLIC_APP_URL` (staging cookies are https-only) |
