# Section 3 developer setup: Linux, WSL and Windows

Use the integration checkout on `feat/product-knowledge`, Python 3.12 and its existing frozen uv environment. Do not run against the tracked developer database. The fixture launches the actual canonical `gateway.main:app` with Pritam's V3 screens, disposable SQLite, encrypted synthetic email capture and deterministic model doubles. It does not send emails or call paid models. Its website transport supports one synthetic policy URL only.

## Linux / WSL

```bash
cd /home/venkat/projects/D2C-backend-integration
export BROWSER_FIXTURE_STATE_FILE="$(mktemp -d)/section3-state.json"
export BROWSER_FIXTURE_PORT=18330
printf '%s\n' "$BROWSER_FIXTURE_STATE_FILE"
uv run --frozen --no-sync python tests/browser_server.py
```

Open `http://127.0.0.1:18330/signup` in Chrome. Keep the printed fixture path for terminal 2:

```bash
cd /home/venkat/projects/D2C-backend-integration
export BROWSER_FIXTURE_STATE_FILE='/exact/path/printed/by/terminal1/section3-state.json'
uv run --frozen --no-sync python tests/browser_fixture_access.py owner@example.test --code
```

Use a unique synthetic `@example.test` address. Read the OTP only in your local terminal; do not place it in evidence. Verify, continue from the one-time key reveal to Brand setup, save required brand/site/support fields, then enter Policies. Already configured merchants can use `/app/knowledge` directly.

## Native Windows PowerShell

From the Windows integration checkout with its existing Python environment:

```powershell
$env:BROWSER_FIXTURE_STATE_FILE = Join-Path $env:TEMP "section3-$([guid]::NewGuid()).json"
$env:BROWSER_FIXTURE_PORT = '18330'
Write-Output $env:BROWSER_FIXTURE_STATE_FILE
uv run --frozen --no-sync python tests/browser_server.py
```

In another terminal set the same state path, then:

```powershell
$env:BROWSER_FIXTURE_STATE_FILE = 'C:\exact\printed\section3-state.json'
uv run --frozen --no-sync python tests/browser_fixture_access.py owner@example.test --code
```

Alternatively run the WSL server and visit its localhost URL using native Windows Chrome. This does not qualify a native Windows Python backend. If no environment exists, install the frozen dependencies as a separate setup step only after checking disk space. No Node application server is used.

## Source fixtures and browser suites

```bash
uv run --frozen --no-sync python tests/make_browser_pdf.py
export E2E_BASE_URL=http://127.0.0.1:18330
export E2E_EVIDENCE_DIR="$PWD/artifacts/batch3/manual-browser"
export E2E_PYTHON="$PWD/.venv/bin/python"
# Same BROWSER_FIXTURE_STATE_FILE as the running server.
npm --prefix tests/browser-v3 test
```

Existing `node_modules` and Chromium are reused. If absent, browser dependency installation is a separate setup operation. In PowerShell use `$env:E2E_BASE_URL='http://127.0.0.1:18330'`, `$env:E2E_PYTHON=(Resolve-Path .venv/Scripts/python.exe).Path`, and `$env:E2E_EVIDENCE_DIR=(Join-Path $PWD 'artifacts/batch3/manual-browser')`.

The auth browser suite deliberately exhausts the source login rate limit. It runs last. Restart the disposable fixture before a complete rerun; do not weaken/reset production security controls. Stopping the fixture removes its disposable database and state file. Server-saved drafts are not deleted by ordinary refresh, logout or login while it runs.

Synthetic website URL: `https://policies.example.test/returns`. It exercises the real parser, review and publication lifecycle through a deterministic DNS/HTTP transport double. `https://127.0.0.1/private` must be rejected. Live websites require separately approved local configuration and interoperability qualification; no real website is fetched by this fixture.

Use [the manual checklist](manual-acceptance-checklist.md) for each control and [API contracts](api-contracts.md) for corresponding backend requests. Existing JSON API smoke checks can be executed from DevTools in an authenticated same-origin page:

```javascript
await fetch('/v1/knowledge/capabilities').then(r => r.json())
await fetch('/v1/knowledge').then(r => r.json())
await fetch('/v1/desk/setup').then(r => r.json())
await fetch('/v1/desk/knowledge/coverage').then(r => r.json())
```

Mutating APIs require the session-bound CSRF header; use the actual UI forms for this manual review. Never paste owner cookies, API keys or OTPs into shared reports.


## Final engineering-audit regression commands

```bash
TMPDIR=/dev/shm uv run --frozen --no-sync pytest -q --disable-warnings
TMPDIR=/dev/shm uv run --frozen --no-sync pytest tests/api/test_batch3_knowledge.py tests/api/test_batch3_engineering_audit.py tests/platform/test_knowledge_fetch.py -q
TMPDIR=/dev/shm uv run --frozen --no-sync python -m evaluation.check_section3_restart
```

`TMPDIR=/dev/shm` is optional on Linux/WSL and must be omitted on native Windows. The restart runner creates its own disposable database and starts two actual gateway processes; it never opens the developer database. Native Windows CI runs the scoped knowledge tests and this restart runner in addition to the existing shopper/authentication fixtures.
