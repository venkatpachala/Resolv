# Shopper developer handoff on GitHub

Repository: https://github.com/venkatpachala/Resolv

Integration branch: `feat/backend-release`. This branch contains accepted backend
Phases 1–4B, migrations, regression/evaluation tools, shopper APIs, OAuth source
remediation, and the release-gate storage isolation fix. Phase 4C is outside scope.
The published `main` ancestry and its Resolv Edge additions remain intact.

## Fetch and run

For a new checkout:

```bash
git clone --branch feat/backend-release https://github.com/venkatpachala/Resolv.git Resolv-backend
cd Resolv-backend
uv sync --frozen
uv run --frozen python -m evaluation.shopper_fixture
```

To preserve an existing frontend checkout and its current work:

```bash
git fetch origin
git worktree add --detach ../Resolv-backend-review origin/feat/backend-release
cd ../Resolv-backend-review
uv sync --frozen
uv run --frozen python -m evaluation.shopper_fixture
```

Use Python 3.12 and `uv`. The fixture listens only on
`http://127.0.0.1:8000` and seeds tenant `shopper_demo`. `--port 18090` selects an
alternate unprivileged port. It creates fresh private synthetic storage in a
temporary directory on each startup. It does not use the tracked development
database. Stop with Ctrl-C; use one running fixture for a shopper session.

Startup saves brand settings, ingests a return policy, runs merchant Test through
the actual compiled graph, accepts Test, skips installation and activates policy
answers. Model-method doubles are deterministic; retrieval and persistence are
real. Provider/mail IO is prohibited. The main branch's Torch dependency is
retained; this fixture does not load a model or qualify model answer quality.

The terminal prints the path to a private `merchant.json` fixture file. Keep that
file server-side. It contains a synthetic local operator capability for the desk
reply API. Never put it in widget code. Shopper endpoints use their own customer
session and require no merchant key or Grok OAuth login.

Frontend origins `http://127.0.0.1:8080` and `http://localhost:8080` are allowed by
the fixture. Keep hostnames consistent where possible, use credentialed fetch,
and read `browser-sessions.md` for production cookie/origin requirements.

## Endpoint and client references

- `endpoint-reference.md`: all six source-verified shopper routes, schemas,
  authentication, input bounds and error responses.
- `openapi.json`: current generated OpenAPI, including documented schema gaps.
- `examples.json`: sanitized HTTP request/response examples with capability values replaced.
- `browser-sessions.md`: cookie/session reuse, CORS, origin proof and limitations.
- `client.mjs`: a cookie-based frontend API client without embedded credentials.

Render returned text as text rather than HTML. Retain the chat case ID for history
and handoff. Reuse a valid session; opening a new anonymous session creates a new
customer identity. Use a new idempotency key per submission and reuse it only for
retries of the same input.

## Local tests

```bash
uv run --frozen pytest tests/api/test_shopper_handoff.py tests/evaluation/test_release_gate_isolation.py -q
uv run --frozen pytest tests -q --disable-warnings
EVAL_HTTP=0 EVAL_HTTP_MULTI=0 uv run --frozen python -m evaluation.release_gate
```

The release gate always creates disposable scenario storage in a fresh subprocess
before importing database code, even if application/migration URLs are inherited.
Direct scenario calls reject the development database and symlink aliases. Do not
point other evaluation tools at real customer data. Native PostgreSQL checks need
a separately provisioned disposable database; see `github-integration-verification.md`
two directories above for fresh versus reused evidence.

## Current limitations

Responses are **buffered**. Show a pending indicator until final JSON arrives.
True token streaming, a public cancellation API and installation detection are
not implemented. Cooperative disconnect/deadline handling does not guarantee
immediate provider termination or rollback. Installation skip is a recorded skip.

Handoff contact data is not identity verification. Policy activation does not
enable order checks or financial actions. Email can be unavailable or queued;
queued does not mean delivered. Real providers/email/refunds, deployed latency,
production capacity and actual frontend-browser integration remain unqualified.

The previously published shared OAuth credential's ownership and invalidation
remain unconfirmed. The owner acknowledged that historical exposure; this branch
removes it from current source and adds no replacement credential. Shared history
has not been rewritten or declared fully remediated. No deployment is authorized.
