# Resolv QA project context

Repository observations for the developer-workflow setup; team details and hosted
environment access have not been supplied. Scope is the existing tests and push
feedback, without new product requirements.

## Product

Multi-tenant commerce support platform. Critical flows: owner signup/login;
policy PDF upload/removal; cited customer chat; identity-bound order access;
operator takeover/reply/resolution; policy/approval-gated refunds; durable worker
recovery and delivery.

## Tech Stack

Python 3.12+, FastAPI, LangGraph, SQLAlchemy; SQLite for local tests, PostgreSQL for
production isolation; Redis and optional Pinecone. Frontend: React 19, TypeScript,
TanStack Start/Router and Vite in web/. CI uses Python 3.12 and Node 22.
Deployment manifests exist; no running hosted deployment was verified.

## Test Stack

Pytest 9.1.1 and pytest-asyncio 1.4.0, configured in pyproject.toml, under tests/.
Node's built-in test runner through web/scripts/test.mjs plus TypeScript checks.
Playwright browser journeys in web/scripts/support-e2e.mjs (dependency ^1.62.0).
PostgreSQL integration: evaluation.check_postgres. Scenario gate:
evaluation.release_gate. No configured coverage threshold was observed.

## CI/CD

GitHub Actions. push-checks adds parallel Python tests and frontend checks/build
on pushes, plus actionlint; pytest XML retained 7 days. Existing pull request
checks run product browser journeys, PostgreSQL isolation, release scenarios and
dependency audit. Nightly gate uses model/retrieval secrets. Browser evidence is
uploaded by the existing product-integration workflow. No deployment changes.

## Environments

Documented development: API localhost:8000, frontend localhost:8080 and a separate
worker. Test persistence is isolated; model calls are replaced with doubles.
PostgreSQL 16 CI tests complement SQLite tests. Staging and production URLs and
credentials were not supplied or verified.

## Quality Goals

Existing financial invariant: 0 unauthorized Stripe creates. New push jobs have
10-minute test/build timeouts and 5-minute syntax timeout. Coverage percentage,
flake rate and production latency goals are not configured or established here.
No retries or invented quarantine suite were added.

## Risk Areas

Planning estimates on a 1-5 impact/likelihood scale, not measured incident rates.

| Area | Impact | Likelihood | Score | Business impact |
| --- | --- | --- | --- | --- |
| Refund authorization/idempotency | 5 | 3 | 15 | Unauthorized or duplicated money movement |
| Tenant/session isolation | 5 | 3 | 15 | Cross-brand customer data exposure |
| Policy retrieval/citations | 4 | 3 | 12 | Unsupported promises or incorrect eligibility |
| Worker recovery/operator takeover | 4 | 3 | 12 | Lost replies, repeated work or unresolved cases |

## Team

Headcount, QA ratio and delivery process are unknown. For this setup Preetam is
the local developer; no repository ownership or administrator access is assumed.
Working pipeline shape: existing integration jobs plus focused push feedback.

## Conventions

Python test_*.py under tests/, frontend *.test.mjs and selected *.test.ts files
through the existing runner. Read web/AGENTS.md before frontend changes.
Use short-lived feature branches and reviewed pull requests to main. Keep test
fixtures isolated and mock external providers. Continue existing browser selector
patterns when editing journeys; no new selector standard was introduced.
