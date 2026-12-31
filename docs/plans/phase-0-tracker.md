# Phase 0 tracker

Goal: a starting line before any feature. One command runs the product, every request is visible, search quality can't silently drop, and the refund flow's API calls are checked automatically.

Rule: a part is ticked only when its "done when" has been seen working. After every 4 parts we commit; we push after all of Phase 0 is done.

| ✔ | Part | What it gives you | Done when | Status |
|---|---|---|---|---|
| ✅ | 1 · Decisions and accounts | Shopify dev store, Stripe test, Sentry; ownership and frontend agreed with Venkat | Decisions written in the Daily Sync, keys in `.env` | done: 1a to 1d all ticked |
| ✅ | &nbsp;&nbsp;1a · Decisions with Venkat | Ownership of his folders, which frontend, where staging runs | His three answers received | closed by Preetam on 2026-12-24. The answers are not written down; we proceed on the plan's recommendations (`web/` as the frontend, small PRs on his folders with him reviewing, staging decided later) |
| ✅ | &nbsp;&nbsp;1b · Shopify dev store | `sffsefesff.myshopify.com` with the Bogus Gateway and a test order | A paid test order exists | done: order `#1001`, PAID, bogus, ₹1,128.95 (₹749.95 plus shipping), verified through the Shopify connector |
| ✅ | &nbsp;&nbsp;1c · Stripe test key | `STRIPE_SECRET_KEY=sk_test_...` in `.env` | Name present in `.env` | done: key is a test key, a read-only call to Stripe returned HTTP 200 with `livemode: false` |
| ✅ | &nbsp;&nbsp;1d · Sentry DSN | `SENTRY_DSN=...` in `.env` | Name present in `.env` | done: project `resolv-api` (python-fastapi) created in the Sentry org; DSN written to `.env` (not shown anywhere). Nothing sends errors yet, that is Part 5 |
| ✅ | 2 · Quality ratchet | Today's 13 search numbers locked; CI fails if any gets worse | Making a number worse on purpose turns the check red | done: `bdfc9d2` |
| ✅ | 3 · One-command setup | `scripts/dev.ps1` + a seeded test brand with 3 real policies | Fresh start gives a working widget and console | done: `7ca8294` |
| ✅ | 4 · Same tests on Postgres | `scripts/test-postgres.ps1` and a CI job run the whole suite on Postgres | Full suite passes on SQLite and Postgres | done: first run found 4 failures. One was real, an approval test that SQLite never checked (a task row inserted before the run row it points at; fixed with a `flush()` in `tests/platform/test_launch_integration.py`, Venkat's file, one line, flag in the PR). Three were my seed tests, now skipped on Postgres because the script is SQLite-only on purpose, plus a new test that proves it refuses Postgres. Postgres: 282 passed, 3 skipped. SQLite: 285 passed. 26 xfailed on both |
| ✅ | 5 · See every request | One log line per Shopify, Stripe or OpenAI call; Sentry switches on with a key | One chat message can be followed from widget to reply in the log | done: Shopify, Stripe and Gmail already logged through `BaseTool`; added `external_call` lines for OpenAI, Ollama and embeddings (`observability/external.py`), Sentry off unless `SENTRY_DSN` is set (`observability/sentry.py`, scrubs bodies, cookies, emails, keys), `LOG_FILE` set by `dev.ps1`, and `uv run python -m observability.trace` prints one message's journey. Seen live: one question, 16 log lines, 2 model calls, 4.5s. A real test error reached Sentry. Caught and fixed: the test suite was posting its deliberate errors into the real Sentry project |
| ✅ | 6 · API checklist and scenario runner | `docs/api-calls.md` and 3 refund scenarios that print PASS per step | Runner prints PASS for approve, reject, approve twice, in CI | done: the 10-case refund matrix already existed (S006 approve, S010 reject, S009 approve twice are three of them), so I added `evaluation/run_scenarios.py` to print each step, outside call and check, `docs/api-calls.md` (8 tools plus 8 other outside services, with 5 gaps), and a step in `gate.yml`. Breaking S009 on purpose made it exit 1 and name the check |
| ✅ | 7 · Cleanup | Old data removed; leftover code files removed | Tests still pass after the delete | done: old data (`2a9e041`), then 4 dead scripts (`rag/ingest.py`, `ingest_test.py`, `ingest_zepto_full.py`, `setup_pinecone.py`). The plan also listed `ops/index.html`, `widget/index.html` and `frontend/voice.html`, but the ops console, the shopper widget and the voice server all serve them, so they stay. Suite after: 285 passed, 26 xfailed |

## Deployed database: Supabase (added 2026-12-24)

- Project `resolv` (Mumbai, ap-south-1, free plan). Local dev and tests stay on SQLite.
- `scripts/supabase_setup.py` (tests: `tests/scripts/test_supabase_setup.py`) turns on pgvector, builds the 36 tables and tenant row-level security, removes Supabase's web API roles (`anon`, `authenticated`) from every table, and creates the app login `d2c_app` (not a superuser, cannot bypass row-level security). It writes `SUPABASE_DATABASE_URL` into `.env`; no password is printed, and the role password is hashed before it leaves this machine.
- Checked on Supabase: `d2c_app` sees brand A's row only as brand A (0 rows as brand B or with no brand), a cross-brand insert is refused, 0 web API grants, 26 of 36 tables under row-level security (the other 10 are lookup tables: api_keys, owner_accounts, tenants, …), pgvector 0.8.2, Supabase security advisor: 0 issues.
- Not done yet: pointing the deployed API and worker at `SUPABASE_DATABASE_URL` (the hosting setup is Venkat's area).

## Side findings (not Phase 0 work, but pinned)
- New brands escalate every returns or refund question (`0 >= 0` in `orchestration/escalation_policy.py:103`). Pinned as 3 strict xfails in `tests/orchestration/test_new_brand_policy_questions.py`. Waits on Venkat.
- Old `tenants/zepto` and `tenants/otherbrand` are still test fixtures for the refund rule tests. Replace with a neutral test brand later.
- Found by Postgres, not SQLite: `tests/workflows/test_refund_happy.py` and `test_approval_override.py` read workflow steps with no `ORDER BY`. It failed in 2 of 4 full Postgres runs; with the order stated it passed 6 of 6. Production routes already sort.
- `docs/api-calls.md` lists 5 gaps for the Shopify and refund phases: live Shopify identify is a stub, a Shopify order has no Stripe payment id to refund, Gmail send is not retry-safe, mock orders are all the same, Stripe read tools are untested.

## Commit and push points
- Committed, not pushed, in four commits on `feat/postgres-tests` (Parts 1 to 7). Parts 2, 3 and the old-data cleanup are on `PRITAM.EXE/local-dev`. Next: merge `feat/postgres-tests` into `PRITAM.EXE/local-dev`, then push, then a PR to Venkat.
- Files in Venkat's areas this phase touched, to flag in the PR: `tests/platform/test_launch_integration.py` (flush), `tests/workflows/test_refund_happy.py` and `test_approval_override.py` (order by), `.github/workflows/product-integration.yml` and `gate.yml` (new CI steps), `gateway/main.py` and `controlplane/worker.py` (start Sentry), `observability/models.py`, `common/llm.py`, `rag/managed.py`, `controlplane/knowledge.py` (log model calls).
