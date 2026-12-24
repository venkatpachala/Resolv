# Self-hosted Postgres files: can they go now that the deployed database is Supabase?

**Status:** question for Venkat. Nothing is deleted in this PR; it only adds this page. Tick a box
or reply in the PR, and the agreed deletions come as a separate PR.

## What changed

- The deployed database moves to **Supabase** (managed Postgres with pgvector, backups included).
  `scripts/supabase_setup.py` (in the Phase 0 PR) builds the tables and tenant row-level security
  there and creates the `d2c_app` login, which cannot bypass row-level security.
- Local development and tests stay on **SQLite**. Before a PR, the same suite also runs on a
  throwaway Postgres in Docker, because SQLite hid a real bug.
- The app's database code (`db/session.py`, `db/migrate.py`, `db/rls.py`) is the same for both: Supabase
  *is* Postgres. Only the hosting and setup files below are specific to running Postgres ourselves.

## Keep: these test the Postgres code path without touching Supabase

| File | Why keep |
|---|---|
| `evaluation/check_postgres.py` + the `postgres` service in `.github/workflows/product-integration.yml` | CI proof that row-level security isolates tenants, using a non-bypass role |
| `docker-compose.yml` → a `postgres-test` service (added in the Phase 0 PR) | Local throwaway Postgres for `scripts/test-postgres.ps1` |
| `Dockerfile`, `.dockerignore` | Build the API image, whichever database it talks to |

## Question 1: delete? (self-hosted database, replaced by Supabase)

| ☐ | File | What it does today | If deleted |
|---|---|---|---|
| ☐ | `compose.production.yml` | App + its own `postgres:16` + migrator | Mentioned in `docs/production-launch.md`; update that page |
| ☐ | `deployments/init-postgres.sh` | Creates `d2c_app` in a self-hosted Postgres | Same job is done by `scripts/supabase_setup.py` |
| ☐ | `docker-compose.yml` → `postgres` service (user/password `d2c`) | Full local stack on Postgres | Local dev is SQLite; the `postgres-test` service stays |
| ☐ | `render.yaml` and `deployments/render.yaml` `databases:` blocks, `deployments/render.paid.yaml` | Render-managed Postgres (free one expires after 30 days) | `DATABASE_URL` becomes a dashboard secret pointing at Supabase |
| ☐ | `deployments/production.env.example`: `POSTGRES_PASSWORD`, `D2C_APP_DB_PASSWORD` | Passwords for the self-hosted database | Replace with `SUPABASE_DATABASE_URL` |

## Question 2: the free VM stack (`deployments/free/`)

It runs Postgres itself (`compose.yml` `db` service), with nightly encrypted dumps
(`backup.sh`, `d2c-backup.service`, `d2c-backup.timer`). It also runs Caddy, Ollama and a watchdog,
and `.github/workflows/free-deploy.yml` and `tests/platform/test_free_deployment.py` depend on it.

- ☐ **A.** Keep the stack, but point it at Supabase: drop the `db` service and the three backup files, and update the workflow and the test.
- ☐ **B.** Retire the whole free VM stack: delete `deployments/free/`, `free-deploy.yml`, `test_free_deployment.py`.
- ☐ **C.** Keep it as is for now.

## Question 3: duplicates at the repo root

`render.yaml` and `fly.toml` at the root are near copies of `deployments/render.yaml` and
`deployments/fly.toml` (2–3 comment lines differ). `SHIP.md` and the build plan point at both.

- ☐ Keep only the `deployments/` copies (Render's blueprint path can be set in the dashboard).
- ☐ Keep only the root copies.

## Who does what

Deployment is Venkat's area, so Venkat decides. Preetam opens the follow-up PR with the agreed
deletions and its test evidence, and does not touch `deployments/` until then.
