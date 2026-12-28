# Local Section 2 developer setup

Use Python 3.12 and uv from the integration checkout. The fixture owns a temporary SQLite database and encrypted synthetic mail capture. The browser and helper must share the same state file path.

## Linux and WSL

```bash
cd /home/venkat/projects/D2C-backend-integration
uv sync --frozen
export BROWSER_FIXTURE_STATE_FILE="$(mktemp -d)/resolv-onboarding-state.json"
export BROWSER_FIXTURE_PORT=18320
printf '%s\n' "$BROWSER_FIXTURE_STATE_FILE"
uv run --frozen python tests/browser_server.py
```

## Native Windows PowerShell

Run from the integration checkout.

```powershell
uv sync --frozen
$env:BROWSER_FIXTURE_STATE_FILE = Join-Path $env:TEMP "resolv-onboarding-$([guid]::NewGuid()).json"
$env:BROWSER_FIXTURE_PORT = '18320'
Write-Output $env:BROWSER_FIXTURE_STATE_FILE
uv run --frozen python tests/browser_server.py
```

Open `http://127.0.0.1:18320/`. In a second terminal set `BROWSER_FIXTURE_STATE_FILE` to the exact path printed in the first terminal, then run the local synthetic OTP reader.

```text
uv run --frozen python tests/browser_fixture_access.py owner@example.test --code
```

For Chromium, generate the synthetic policy PDF, set `E2E_BASE_URL=http://127.0.0.1:18320` in the test terminal and use the same fixture state file. Install the browser tooling with Node 22 or later if needed.

```text
npm --prefix tests/browser-v3 ci --ignore-scripts
npm --prefix tests/browser-v3 exec -- playwright install chromium --only-shell
uv run --frozen python tests/make_browser_pdf.py
npm --prefix tests/browser-v3 test
```

Windows Chrome can access the WSL listener using localhost forwarding. Use a unique fixture path and synthetic data. Stop the fixture with Ctrl+C after the manual run. Its database is disposable. [Manual checklist](manual-acceptance-checklist.md) · [Batch 1B email fixture setup](../batch1b/developer-setup.md)

## Owner-review audit

After starting the fixture, share the state-file path with the test terminal and run the onboarding suite alone with `node --test tests/browser-v3/onboarding.mjs` from the repository root in either shell. Set `E2E_BASE_URL` to `http://127.0.0.1:18320` using the shell’s environment syntax. The test uses the repository’s frozen Python environment and the locally installed Chromium runner.

[Two-tab manual retest](manual-acceptance-checklist.md#deterministic-two-tab-retest) · [Concurrency review](section2-concurrency-review.md)
