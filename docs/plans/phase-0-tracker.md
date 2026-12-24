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
| ☐ | 5 · See every request | One log line per Shopify, Stripe or OpenAI call; Sentry switches on with a key | One chat message can be followed from widget to reply in the log | to do |
| ☐ | 6 · API checklist and scenario runner | `docs/api-calls.md` and 3 refund scenarios that print PASS per step | Runner prints PASS for approve, reject, approve twice, in CI | to do |
| ◐ | 7 · Cleanup | Old data removed; leftover code files removed | Tests still pass after the delete | old data removed (`2a9e041`); code files left |

## Side findings (not Phase 0 work, but pinned)
- New brands escalate every returns or refund question (`0 >= 0` in `orchestration/escalation_policy.py:103`). Pinned as 3 strict xfails in `tests/orchestration/test_new_brand_policy_questions.py`. Waits on Venkat.
- Old `tenants/zepto` and `tenants/otherbrand` are still test fixtures for the refund rule tests. Replace with a neutral test brand later.

## Commit and push points
- Parts 2, 3 and the old-data cleanup are committed on `PRITAM.EXE/local-dev` (not pushed).
- Next commit: after Part 4, 5, 6 and 7 are done. Push after that, when Phase 0 is complete.
