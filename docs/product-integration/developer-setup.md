# Run the V3 auth application locally

> **Current authentication fixture**. Use the [Batch 1B instructions](batch1b/developer-setup.md) for signup verification, recovery and synthetic email capture. The original Batch 1 commands and behaviour below are retained as qualification context.

Use native Windows PowerShell or Linux Bash with Python 3.12 and `uv`. Run from the repository root on `feat/product-integration`. The browser fixture binds to `127.0.0.1:18080`, creates a fresh disposable SQLite database and captures recovery mail in the encrypted outbox. The fixture starts no delivery worker. Use a synthetic address such as `owner@example.test`, and choose a throwaway password of at least eight characters. Keep the generated state file private.

## Linux

```bash
uv sync --frozen
export BROWSER_FIXTURE_STATE_FILE="$(mktemp -d)/resolv-state.json"
printf 'Use this state file in the second terminal: %s\n' "$BROWSER_FIXTURE_STATE_FILE"
uv run --frozen python tests/browser_server.py
```

In a second terminal, set `BROWSER_FIXTURE_STATE_FILE` to the printed **file path**. After submitting the recovery form, open its captured link in the default browser with this command.

```bash
uv run --frozen python tests/browser_fixture_access.py owner@example.test --open
```

## Native Windows

```powershell
uv sync --frozen
$env:BROWSER_FIXTURE_STATE_FILE = Join-Path $env:TEMP "resolv-state-$([guid]::NewGuid()).json"
Write-Output $env:BROWSER_FIXTURE_STATE_FILE
uv run --frozen python tests/browser_server.py
```

In a second PowerShell window, set `$env:BROWSER_FIXTURE_STATE_FILE` to the printed path and run the same `uv run --frozen python tests/browser_fixture_access.py owner@example.test --open` command. `--open` opens the captured link without printing it. It works with the host default browser. On WSL, use native Windows for this manual step if WSL has no default browser configured.

## Pages and checks

1. Open `http://127.0.0.1:18080/` and select **Start free**. The installation screen shows the synthetic test key once.
2. Open `/app/account` on the same origin to change the password or log out. Sign in from `/login`.
3. Open `/forgot-password`, request a link for the synthetic account, then open the captured link using the command above. The reset screen at `/reset-password` needs the email fragment and JavaScript.
4. After reset or password change, authenticate again with the new password. Stop the fixture with Ctrl-C when finished.

For the Chromium suite use Node 22 or newer. Keep the fixture running and export the same state path in the test terminal. On Linux set `E2E_PYTHON` to the full path of `.venv/bin/python`. On PowerShell use `$env:E2E_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path`.

```text
npm --prefix tests/browser-v3 ci --ignore-scripts
cd tests/browser-v3
npx playwright install chromium --only-shell
cd ../..
uv run --frozen python tests/make_browser_pdf.py
npm --prefix tests/browser-v3 test
uv run --frozen pytest tests -q --disable-warnings
```

The tests synthesize their own accounts. PostgreSQL and production-mode container checks require a separate disposable database and are defined in the release workflows. Do not point the fixture, migration runner, or test suite at an existing developer or staging database.
