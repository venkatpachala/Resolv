# Run the Batch 1B authentication flow locally

Use Python 3.12 and `uv` from the `feat/product-integration` checkout. The quality fixture creates disposable storage and binds only to `127.0.0.1:18080`. It captures authentication mail in the encrypted outbox for synthetic `@example.test` recipients. Use a throwaway password. Keep the fixture state file private because it identifies the disposable database and contains its transient encryption key.

## Linux and WSL

```bash
uv sync --frozen
export BROWSER_FIXTURE_STATE_FILE="$(mktemp -d)/resolv-state.json"
printf '%s\n' "$BROWSER_FIXTURE_STATE_FILE"
uv run --frozen python tests/browser_server.py
```

## Native Windows PowerShell

```powershell
uv sync --frozen
$env:BROWSER_FIXTURE_STATE_FILE = Join-Path $env:TEMP "resolv-state-$([guid]::NewGuid()).json"
Write-Output $env:BROWSER_FIXTURE_STATE_FILE
uv run --frozen python tests/browser_server.py
```

## Inspect synthetic mail

Open `http://127.0.0.1:18080/` and choose **Start free**. Submit `owner@example.test`, a synthetic brand name and a throwaway password. The next page asks for a six-digit code. The second terminal must use the same checkout and the exact `BROWSER_FIXTURE_STATE_FILE` file path printed by the first terminal. Use `export BROWSER_FIXTURE_STATE_FILE=/path/from/first/terminal` in Bash or `$env:BROWSER_FIXTURE_STATE_FILE = 'C:\path\from\first\terminal'` in PowerShell.

```text
uv run --frozen python tests/browser_fixture_access.py owner@example.test --code
```

The command shows the current synthetic code only in your local terminal. Enter it on the verification page. Keep test codes out of screenshots and shared logs. The gateway issues the owner session only after verification succeeds. Once you reach the installation screen, open `/app/account` to check the verified status.

After submitting **Forgot password**, open the captured link in the default browser without printing it.

```text
uv run --frozen python tests/browser_fixture_access.py owner@example.test --open
```

From WSL, `--open` uses PowerShell to hand the link to the Windows default browser. Set Google Chrome as the Windows default browser to exercise this flow in native Chrome. The helper sends the link directly to the browser and prints no token.

Chrome removes the fragment as the reset form opens. Keep that tab open while setting the password. Refreshing the cleaned URL shows the request-link message because the code was held only in the previous page. To continue before consumption or expiry, run `--open` again. You can also paste the original complete link into the same tab if you already have it. The form reappears even when Chrome reuses the current document. Use the complete original link for retries and avoid putting it into shell commands, screenshots or shared logs.

Stop the fixture with Ctrl+C to clean up its state. The fixture mails remain local captures throughout this procedure.

## Run the Chromium suite

Use Node 22 or newer. Keep the fixture running in the first terminal and set `BROWSER_FIXTURE_STATE_FILE` in the test terminal. If the checkout's Python environment is at the standard `.venv` path the browser runner finds it automatically. Otherwise point `E2E_PYTHON` at its absolute interpreter path.

```text
npm --prefix tests/browser-v3 ci --ignore-scripts
cd tests/browser-v3
npx playwright install chromium --only-shell
cd ../..
uv run --frozen python tests/make_browser_pdf.py
npm --prefix tests/browser-v3 test
```

When both suites share a fixture, start a fresh fixture before a rerun so source rate windows and captured mail belong to that run. [Manual acceptance sequence](manual-acceptance-checklist.md)

## Run a separately configured gateway and worker

After owner approval, point both processes at the same disposable or approved database and vault configuration. Apply approved migrations with the separate migration role before startup. Keep `DATABASE_URL` set to the restricted application role and any `MIGRATION_DATABASE_URL` in the migration process. Keep `TOOLS_MODE=mock` and `LIVE_REFUNDS_ENABLED=0` for authentication qualification. Set `OPS_SESSION_SECRET`, `AUTH_VERIFICATION_SECRET`, and `CREDENTIAL_ENCRYPTION_KEYS` in protected configuration, and set `PUBLIC_APP_URL` and `TRUSTED_BROWSER_ORIGINS` to the actual application origin. The standalone authentication fixture supplies separate disposable values automatically.

With the approved variables loaded in both terminals, start the processes from the checkout.

```text
uv run --frozen uvicorn gateway.main:app --host 127.0.0.1 --port 18080
uv run --frozen python -m controlplane.worker
```

For a local SMTP sink, use `AUTH_EMAIL_MODE=smtp_sink`, a loopback `AUTH_SMTP_HOST`, the sink's `AUTH_SMTP_PORT`, and a synthetic `AUTH_EMAIL_FROM` and recipient. This mode needs an already running local sink and leaves provider credentials empty. For real verified delivery use `AUTH_EMAIL_MODE=smtp` or `resend` and the approved `AUTH_EMAIL_FROM`. SMTP also takes `AUTH_SMTP_HOST`, `AUTH_SMTP_PORT`, `AUTH_SMTP_TLS`, `AUTH_SMTP_USERNAME` and `AUTH_SMTP_PASSWORD`. The Resend option uses `AUTH_RESEND_API_KEY`. All secrets stay on the server. The provider requires sender/domain verification and account-specific quotas. [Delivery modes, sender requirements and worker states](email-delivery.md)

For the approved Google client, configure `RESOLV_GOOGLE_OAUTH_ENABLED=1`, `RESOLV_GOOGLE_CLIENT_ID` and `RESOLV_GOOGLE_CLIENT_SECRET` on the gateway. Register the exact `PUBLIC_APP_URL` plus `/v1/auth/google/callback` as the redirect URI. Examples are `http://127.0.0.1:18080/v1/auth/google/callback` for an approved loopback client and `https://resolv.example.test/v1/auth/google/callback` as a hosted configuration placeholder. Hosted callbacks use HTTPS at the configured application origin. Configure the actual origin behind the approved proxy. Use a separate Resolv-owned client for each approved environment. [Google setup and linking rules](google-oauth.md)

## Troubleshooting

- **Fixture state missing**. The variable points to a file created by the running fixture. Copy the full path from the first terminal and run the helper before stopping the fixture. An existing state file path is refused. Use a unique filename per fixture.
- **No captured code**. Use the same `@example.test` email that you entered when registering. A verified account or a duplicate registration may have no queued verification code. Request another code after the cool-down if the pending registration still exists.
- **Invalid code**. A resend replaces the previous challenge. Use the newest captured code. If the registration has expired, restart signup.
- **Recovery says check your email**. The response is generic. Confirm the synthetic outbox with the helper. In a real configuration, check worker status and provider acceptance separately from inbox receipt.
- **Google button disabled**. Verify the feature flag, both server-side client values and the application origin for the gateway. Local capture works without them.
