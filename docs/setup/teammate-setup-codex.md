# Resolv teammate setup: a prompt for Codex

Paste everything under **The prompt** into Codex (CLI or IDE), opened in your clone of
`venkatpachala/Resolv`. Codex does the work; you only sign in to accounts in your browser
and paste keys into `.env` in your editor. You end up with the same setup Preetam has,
on your own accounts:

| Your branch | Database | What it's for |
|---|---|---|
| `<NAME>/local-dev` | SQLite on your machine | Writing code, unit tests, evals; tools mocked |
| `<NAME>/main` | Your own Supabase project | Testing with real accounts in test mode (staging) |
| `main` | Production (settled together) | Pushed only when everything is settled |

---

## The prompt

```text
You are setting up the Resolv project (multi-tenant AI customer support for Shopify brands) on my
machine, so that I get exactly the setup my teammate has, but on my own accounts. Work through the
steps below in order. After each step, tell me in one or two lines what you did and what you saw,
then continue. Stop and ask me only where a step says ASK.

RULES (apply to every step)
1. Secrets. Never print, echo, log or repeat a key, token, password, DSN or database URL, and never
   ask me to paste one into this chat. Secrets live only in the git-ignored `.env` at the repo root.
   When I must provide one, tell me the exact `.env` line to fill in, wait until I say "done", then
   check it WITHOUT showing it: say only whether the line exists, its prefix/format, and the result
   of a harmless read-only call. If I paste a secret into the chat anyway, tell me to rotate it.
2. Test mode only. Stripe keys must start `sk_test_`; refuse `sk_live_`. Never create real charges.
3. Git. Never commit `.env`, `data/`, `logs/` or `.dev-pids`. Never push, open a PR, or change a
   branch on GitHub without asking me (ASK). Never commit to `main`.
4. Processes. Stop only processes you started.
5. Sandbox. When a step needs network access or a command outside the workspace (installers,
   Docker, browser sign-in), ask for that permission instead of failing silently.
6. If a check fails, show the error (with secrets hidden), fix the cause, and run the check again.
   Do not mark a step done until its check passes.

STEP 0 · My name and OS
ASK me for a short branch prefix (for example VENKAT). Call it <NAME> below.
Detect the OS. On Windows use PowerShell commands; on macOS/Linux use the bash equivalents given.

STEP 1 · Tools
Check each and report the version. If one is missing, ASK before installing it with the official
installer:
- git, and the GitHub CLI `gh` (run `gh auth status`; if not signed in, run `gh auth login` and let
  me finish in the browser)
- uv (Python is managed by uv; the repo pins 3.12 in `.python-version`)
- Docker Desktop, running (`docker info`) — used only for the Postgres test run
- Node 20+ (only needed for the web app)
- Sentry CLI (`sentry --version`; install from https://cli.sentry.dev if missing)

STEP 2 · Branches
- `git fetch origin --prune`
- Create `<NAME>/local-dev` from `origin/PRITAM.EXE/local-dev` (that branch holds the setup
  scripts: scripts/dev.ps1, scripts/seed_pilot.py, scripts/test-postgres.ps1,
  scripts/supabase_setup.py). Then create `<NAME>/main` from the same commit.
- Check out `<NAME>/local-dev`. Run `uv sync --frozen`.

STEP 3 · .env skeleton
- Copy `.env.example` to `.env` (do not overwrite an existing `.env`; if one exists, add only the
  missing names).
- Generate OPS_SESSION_SECRET yourself with Python `secrets.token_urlsafe(48)` and write it straight
  into `.env` without printing it.
- Keep these values from `.env.example`: DATABASE_URL=sqlite:///./data/local-support.db,
  TOOLS_MODE=mock, LLM_PROVIDER=openai, SUPERVISOR_MODEL / PLANNER_MODEL / QA_MODEL=gpt-4o-mini,
  KNOWLEDGE_EMBEDDINGS=none.
- Confirm with `git check-ignore .env` that `.env` is ignored.

STEP 4 · OpenAI
Tell me: open https://platform.openai.com/api-keys, create a key named "resolv-dev", and put it on
the `OPENAI_API_KEY=` line in `.env`. Wait for "done".
Check: the value starts with `sk-`; GET https://api.openai.com/v1/models with it returns 200
(print the status code only).

STEP 5 · Shopify development store
Tell me: in the Shopify Dev Dashboard (https://dev.shopify.com) create a development store; in its
admin turn on the Bogus Gateway (Settings > Payments > test gateway) and place one test order with
card number 1. Then put the store domain on `SHOPIFY_STORE=` (format `name.myshopify.com`; this is
not a secret). Wait for "done".
Check: the format matches `^[a-z0-9-]+\.myshopify\.com$`. (The app does not call Shopify yet:
TOOLS_MODE=mock returns a test order; live Shopify comes in a later phase.)

STEP 6 · Stripe (test mode)
Tell me: open https://dashboard.stripe.com/test/apikeys (test mode ON), reveal the secret key, and
put it on `STRIPE_SECRET_KEY=`. Wait for "done".
Check: starts with `sk_test_`; GET https://api.stripe.com/v1/balance with it returns 200 and
`livemode` is false (print only the status and livemode).

STEP 7 · Sentry
- Run `sentry auth login` and let me finish in the browser.
- List my orgs (`sentry org list`). ASK which org to use if there is more than one.
- ASK, then create a project named `resolv-api`, platform `python-fastapi`
  (`sentry project create`).
- Read its DSN with `sentry dsn list <org>/resolv-api --json` and write it to `SENTRY_DSN=` in
  `.env` inside a script, so the value never appears in the output.
Check: the value starts with `https://` and ends with `/<number>`. Do NOT send a test error from
the test suite (tests/conftest.py blanks SENTRY_DSN on purpose); if I want proof, send one event
from a throwaway one-line script and confirm it shows in `sentry issue list`.

STEP 8 · Supabase (for <NAME>/main only)
Tell me:
 a. At https://supabase.com/dashboard create a project named `resolv-<name lowercase>` (free plan,
    region ap-south-1 Mumbai). The free plan allows 2 active projects.
 b. Project Settings > Database > Reset database password > "Generate a password" (letters and
    digits only). Copy it.
 c. Click Connect (top bar) > Direct tab > choose "Session pooler". Copy the URI. It looks like
    postgresql://postgres.<ref>:[YOUR-PASSWORD]@aws-0-ap-south-1.pooler.supabase.com:5432/postgres
    (user must be postgres.<ref>, port 5432 — not 6543, and not "Direct connection", which needs IPv6).
 d. Replace [YOUR-PASSWORD] (brackets too) with the password and add a new line to `.env`:
    SUPABASE_ADMIN_URL=<that URI>. Save the file (Ctrl/Cmd+S) and say "done".
Check: the line exists; user is `postgres.<ref>`; host ends `pooler.supabase.com`; port 5432;
a password is present; no `[` or `YOUR` left. If the line is missing, the editor tab is probably
unsaved — tell me to save. After saving, confirm the OTHER names in `.env` are all still present
(editing sometimes replaces a line by accident).
Then run: `uv run --env-file .env python scripts/supabase_setup.py`
Expected output: five lines "1/5 … 5/5". The script turns on pgvector, builds every table and the
tenant row-level security, removes Supabase's web API roles (anon, authenticated) from Resolv's
tables, creates the app login `d2c_app` (cannot bypass row-level security), and writes
`SUPABASE_DATABASE_URL` into `.env`.
Then prove isolation with a throwaway script run against SUPABASE_DATABASE_URL, inside ONE
transaction that you roll back at the end: set_config('app.tenant_id','A',true), insert a row into
`sessions` for tenant A, check it is visible as A, invisible as B and as '' (empty), and that
inserting a row for A while set to B is refused. Report the four results. Nothing is kept.
The app login must never be `postgres`: on Supabase that role has BYPASSRLS.

STEP 9 · Prove the local setup (on <NAME>/local-dev, SQLite)
Run each, compare with the expected result, and report:
 a. Full suite: `uv run pytest tests -q -p no:cacheprovider`
    Expected: about 317 passed, 26 xfailed, 0 failed.
 b. Same suite on Postgres (Docker must be running):
    Windows: `.\scripts\test-postgres.ps1`
    macOS/Linux: `docker compose --profile test up -d --wait postgres-test` then
    `TEST_DATABASE_URL=postgresql+psycopg2://d2c:d2c@127.0.0.1:55432/d2c_test uv run --frozen python -m pytest -q -p no:cacheprovider`
    then `docker compose --profile test rm -sfv postgres-test`.
    (If compose complains about OPS_PASSWORD/OPS_SESSION_SECRET, export any placeholder value for the
    command only.) Expected: about 305 passed, 3 skipped, 26 xfailed.
 c. Refund scenarios: `uv run python -m evaluation.run_scenarios`. Expected: "3 of 3 scenarios passed"
    (approve, reject, approve twice).
 d. One-command start:
    Windows: `.\scripts\dev.ps1` (seeds the test brand, opens API + worker windows, waits for /health).
    macOS/Linux: `uv run --env-file .env python scripts/seed_pilot.py`, then start in the background
    with LOG_FILE=logs/dev.log set: `uv run --env-file .env uvicorn gateway.main:app --host 127.0.0.1 --port 8000`
    and `uv run --env-file .env python -m controlplane.worker`; remember their PIDs.
    Check: GET http://127.0.0.1:8000/ready returns {"ready":true,"db":"ok","worker":"ok"}.
    The seed prints the test brand id (pilot…) and the owner login pilot@example.com / resolv-dev-pass
    (local only, fake).
 e. One real chat: with a cookie jar, POST /w/<brand id>/session with JSON {"customer_ref":"visitor"},
    then POST /v1/chat with {"message":"How many days do I have to return a damaged product?"}.
    Expected: HTTP 200 in about 5 s; the answer cites mamaearth-refund-policy.pdf ("within 2 days of
    delivery").
 f. Trace: `uv run python -m observability.trace` shows that request: rag_prefetch docs=3, two
    external_call lines for gpt-4o-mini with token counts, and `/v1/chat 200`.
 g. Stop what you started (Windows: `.\scripts\dev.ps1 -Stop`; otherwise kill the PIDs you noted).

STEP 10 · Summary
Give me a table: each account (OpenAI, Shopify store, Stripe test, Sentry project, Supabase project)
with its check result, each STEP 9 result, and the two branches. List anything that failed or that
you skipped. ASK before pushing `<NAME>/local-dev` and `<NAME>/main` to GitHub.
```

---

### Notes for whoever runs it

- **Prerequisite:** `PRITAM.EXE/local-dev` on `venkatpachala/Resolv` must contain the setup scripts. It does
  once Preetam's Phase 0 work is pushed there.
- The app does not yet run *against* Supabase: running the API and worker on `<NAME>/main` with
  `DATABASE_URL` set to `SUPABASE_DATABASE_URL` is the next piece of work. Step 8 only prepares and
  proves the database.
- Expected test counts drift as tests are added; what matters is **0 failed**.
