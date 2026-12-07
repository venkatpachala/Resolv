# Resolv: start here in Cursor

## Purpose

Resolv is a multi-tenant AI support platform for commerce brands. A brand owner
uploads policy documents, customers ask questions through an embedded widget,
and operators can take over cases. Sensitive workflows such as refunds require
identity checks, policy eligibility and approvals.

## Read first

1. `docs/product-system.md`: current product boundaries, journeys and Windows setup.
2. `gateway/main.py`: FastAPI application and route wiring.
3. `orchestration/graph.py`: support graph and agent flow.
4. `web/src/`: operator UI and frontend routes; read `web/AGENTS.md` first.
5. `docs/production-launch.md`: remaining launch requirements.

The root README includes historical architecture and benchmarks. Prefer the
product-system document for the current SQL-backed upload/retrieval path.

## Working boundaries

- Python owns customer support data; the frontend talks to the API.
- `controlplane/` manages owners, brand configuration, knowledge and workers.
- `identity/`, `policy/`, `security/` and `workflows/` enforce sensitive actions.
- `db/` handles persistence; production relies on PostgreSQL tenant isolation.
- `tests/` and `web/scripts/` contain the existing test suites.
- Mock tools are the development default. Keep live financial operations disabled.

## This setup

- Local folder: `C:\Users\preet\OneDrive\Desktop\Resolv`.
- Remote: `https://github.com/venkatpachala/Resolv.git`.
- Base commit: `5c4b224` on `main` at clone time.
- Working branch: `chore/developer-workflow`.
- Workflow additions are initially uncommitted; inspect current Git status.
- `CONTRIBUTING.md` describes checking, committing and pushing.
- `scripts/check.ps1` and the Cursor task run local checks without pushing.
- No app secrets or live service configuration have been created.

## Continue the discussion

Suggested first message in Cursor:

> Read docs/CURSOR_HANDOFF.md and docs/product-system.md. Explain the actual path
> from a customer message to a policy-grounded reply, including when a human takes
> over. Identify the relevant files and help me choose one small improvement.
> Discuss it with me before changing application behavior.

Opening the project in Cursor does not transfer this chat's history. This note
carries the relevant project context into that discussion.

## Setup verification

Backend: 149 passed. Frontend: 252 passed, 4 optional template tests skipped.
TypeScript, production build, workflow syntax and task/script parsing passed.
Two test fixtures now use directory junctions on Windows to avoid requiring
administrator symbolic-link permissions. Workflow changes are still uncommitted.

