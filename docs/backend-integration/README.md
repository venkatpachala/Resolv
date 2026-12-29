# Canonical Resolv backend: developer handoff

This guide consolidates the accepted backend through Sections 1, 2 and 3. The audit baseline is remote `main` at `94f9961028d3855e7887f6ed74d30efe8cfaedaa` (see [audit evidence](audit.json)). Backend release, authentication, onboarding and knowledge branch tips are all ancestors of that baseline. No new Section 3D functionality is included. This publication adds backend reference tooling and technical documentation only; unpublished frontend work stays on its existing branches.

## Architecture and authority

`gateway.main:app` is the canonical FastAPI ASGI application. `gateway/routers/` exposes authenticated APIs and existing browser adapters. `security/principals.py`, `security/browser.py` and `identity/` enforce separate owner, operator, supervisor, widget and shopper identity domains. Tenant identity comes from trusted credentials, not request JSON or a supplied tenant header. Owners use persistent revocable sessions; shoppers use opaque customer capabilities. Pending registrations do not become owners until verification succeeds.

The compiled graph in `orchestration/graph.py` coordinates Supervisor, Planner, Execution, Verifier and QA. `runtime/` and `controlplane/turns.py` enforce deadlines, cancellation, concurrency and fencing. `workflows/` persists approvals, tool execution and recovery. Financial/provider execution requires the existing policy, mode, tenant and approval gates; publishing a policy never enables financial actions. Mock tools are the default qualification boundary. `controlplane/worker.py` handles durable outbox processing, including encrypted authentication mail. Audit events and metrics are separate from model-quality evaluation.

SQLAlchemy models in `db/models.py` and ordered migrations in `db/migrate.py` own persistence. The five migration versions cover bootstrap, provenance, document integrity, security lifecycle and owner identity. PostgreSQL applies serialized migration locks, restricted application privileges and tenant RLS. Migration credentials and runtime credentials are separate. Production startup verifies schema rather than silently running privileged migrations. SQLite fixtures prove functional behavior; restricted PostgreSQL checks separately prove locking and RLS.

`controlplane/profile.py` owns brand/widget settings and revision conflicts. `controlplane/profile.py::setup` owns persisted setup prerequisites. `controlplane/knowledge.py`, `knowledge_review.py` and `knowledge_versions.py` own source parsing, drafts, immutable snapshots, publication pointers and compare-and-swap revisions. Do not create a second frontend-owned knowledge database or authorization service.

## API contracts and authentication

- [Complete endpoint inventory](endpoints.md): all registered method/path pairs, source handlers, middleware auth domains and schema visibility, including existing native form adapters.
- [Runtime OpenAPI snapshot](openapi.json): request/response DTOs, required fields, validation bounds and schema references. The running server serves `/openapi.json` and `/swagger`.
- [Machine-readable routes](routes.json): suitable for reconciliation with a frontend route map.
- [Section 1 authentication details](../product-integration/batch1b/api-contracts.md), [Section 2 settings contracts](../product-integration/batch2/api-contracts.md), [Section 3 knowledge/form contracts](../product-integration/batch3/api-contracts.md), and [shopper examples](../backend-release/frontend-handoff/shopper/endpoint-reference.md).

OpenAPI is not an authorization oracle: middleware/handlers enforce access even where standard OpenAPI security annotations are absent. Some manually parsed forms and dynamically assembled JSON responses have incomplete generated schemas. The linked section contracts and exact source handler are authoritative for these entries; do not infer an unrestricted response shape or public access from an empty schema. The inventory does not claim exhaustive positive/negative tests for every registered route.

| Caller | Credential | Mutation requirements |
|---|---|---|
| Merchant browser | HttpOnly `d2c_owner` cookie | Obtain `csrf_token` from `GET /v1/auth/session`; send `X-CSRF-Token` for JSON or `_csrf` for native forms. Trusted origin required. |
| Pending signup | Pending-registration cookie and issued proof | Verification/resend require pending CSRF proof; no tenant authority yet. |
| Tenant supervisor | `Authorization: Bearer <supervisor-key>` | Only staff/tenant routes permitting that scope; owner account operations remain owner-only. |
| Widget | Scoped tenant widget bearer | Session bootstrap and specifically allowed tenant entry; no merchant knowledge management authority. |
| Shopper | `Authorization: Session <opaque-capability>` or supported shopper cookie | Resource ownership, expiry and tenant isolation; cannot access merchant management APIs. |
| Operator | Separate `d2c_ops` cookie | Operator CSRF proof and authorized target; owner login is not operator authority. |
| Metrics | Configured metrics bearer | Never expose tenant secrets or use merchant keys as metrics credentials. |

Expired/revoked credentials fail closed. Foreign origins are rejected; cookies are not a replacement for CSRF. Errors generally use 401/403 for identity/proof, 404 for missing/foreign resources, 409 for stale revisions/state, 413 for body limits, 422 for invalid source and 429 for throttling. Read each endpoint contract for exceptions and retry semantics. Preserve cookie state and use `credentials: 'same-origin'` in the merchant browser. Never send API keys, provider secrets or OTPs to a frontend bundle.

## Frontend-to-backend mapping

This table documents already published behavior; it does not publish any additional screens or frontend implementation.

| Frontend workflow | Canonical routes/services |
|---|---|
| Signup, verify, resend | `POST /signup`, `/v1/auth/verify-email`, `/v1/auth/resend-verification`; encrypted auth outbox |
| Login, logout, session | `POST /login`, `POST /logout`, `GET /v1/auth/session` |
| Recovery and account password | `/v1/auth/forgot-password`, `/v1/auth/reset-password`, `/v1/auth/password` |
| Google identity | `/v1/auth/google/start`, `/v1/auth/google/callback`; server-configured offline-qualified OAuth protocol |
| Brand, settings and resume | `GET/PUT /v1/desk/settings`, `GET /v1/desk/setup`; existing `/app/brand`, `/app/home`, `/app/setup/{step}` adapters |
| Widget configuration | `GET /w/{tenant}/config`; allowlisted committed public fields, separate from private owner profile |
| List/import policy | `GET/POST /v1/knowledge`, `POST /v1/knowledge/text`; direct API imports publish immediately for compatibility |
| Reviewed imports | Existing `POST /app/knowledge/import` adapter accepts paste/PDF/link and creates a persistent draft; review/confirm/cancel endpoints are listed in the inventory |
| Edit and publication | `PUT /v1/knowledge/{document_id}/text` or `/pdf`, positive `expected_revision`; UI edits create reviewed drafts |
| History, restore, delete | `/v1/knowledge/{document_id}/versions`, `/active`, `/restore`; compatibility `DELETE /v1/knowledge/{snapshot_id}`; native delete/undo forms require revision and exact target |
| Coverage and unanswered | `/v1/desk/knowledge/coverage` is source-category inventory; unanswered curation is unavailable |
| Test and activation | Existing setup/test endpoints and tenant contracts; knowledge changes invalidate stale Test acceptance |
| Shopper chat and handoff | `/v1/sessions`, `/chat`, `/chat/stream`, `/v1/customer/*`; merchant case actions under `/v1/desk/cases/*` |
| Connections | Existing `/app/connections` save/check adapters backed by `controlplane/connections.py`; see limits below |

**Existing frontend dependency:** reviewed website imports, draft confirmation/cancellation and some connection actions are exposed through already published native HTML/form adapters. They require owner sessions, trusted origins, `_csrf` and sometimes `expected_revision`; they are not new standalone JSON APIs. Their existing response rendering depends on the templates already on main. This audit adds or modifies no template, HTML page, CSS, frontend JavaScript, visual asset, dashboard or widget appearance. Pritam can reuse these contracts or propose additive JSON APIs separately; do not scrape success text or bypass lifecycle guards.

## Knowledge and retrieval behavior

PDF limit is 8 MB and 200 pages; supported text is 1–100000 characters. PDF bytes are validated independently of filename/MIME. Empty, corrupt, encrypted and image-only documents fail; there is no OCR. Website ingestion fetches one selected public HTTPS page with DNS/address/redirect validation, pinned transport and size/time bounds. It neither crawls a store nor synchronizes Shopify policies. Synthetic website tests do not prove interoperability with every public site.

V3 imports create isolated drafts. Only successful confirmation advances the active pointer. Existing direct JSON/PDF API ingestion retains immediate-publication behavior. Historical content is immutable; stale updates return 409. Restore reuses an eligible snapshot; delete preserves history; Undo targets the version actually active at deletion. Publication/indexing failure retains the previous active version. See [transaction/recovery boundaries](../product-integration/batch3/failure-recovery.md).

`rag/managed.py` joins the active nondeleted document pointer to ingested snapshots and durable tenant chunks on each read. Draft, cancelled, superseded, deleted and foreign-tenant evidence is excluded. Lexical BM25 is available without external embedding calls. Optional stored OpenAI `text-embedding-3-small` vectors add dense similarity and reciprocal-rank fusion. Draft publication and legacy/immediate imports have different embedding paths; do not assume dense vectors exist for every source. Legacy Pinecone retrieval is separately opt-in for configured unmanaged reference tenants. No real embedding/reranker/model-quality or 2–4 second production latency claim follows from deterministic fixtures. Missing evidence produces explicit `disposition=abstained`; clients must accept this additive outcome. Existing in-flight materialized evidence may finish after deletion; subsequent reads exclude it.

## Existing Shopify connections and unimplemented capabilities

The backend can validate and encrypt a tenant's canonical `.myshopify.com` domain/token, show redacted connection metadata, and resolve that credential for gated commerce tools. `probe_connection` validates stored/decryptable configuration; its success is not a live Shopify API health check. Tool adapters and mock workflows exist. This audit executes no live Shopify call, synchronization, refund, Stripe operation or outbound authentication email.

Unimplemented or unqualified: continuous Shopify synchronization; automatic structured policy/rule extraction; semantic coverage; automatic conflict adjudication; unanswered-question curation; OCR; crawling; general parser sandboxing; real embedding/reranker/provider quality; hosted latency and financial production readiness. Conflicting policies may both be retrieval candidates; merchants must reconcile them. WhatsApp is explicitly disabled. Google OAuth implementation is offline-protocol qualified here, not a newly executed live account consent flow. External email delivery requires verified sender/provider configuration and a running worker.

## Safe local startup and synthetic OTP

Use Python 3.12, `uv`, and the repository's frozen lock. Run from your own checkout after synchronizing. The fixture starts the real canonical gateway with disposable SQLite, deterministic model doubles, encrypted mail capture and no delivery worker. It does not open the tracked developer database.

```bash
cd /home/venkat/projects/D2C-backend-integration
uv sync --frozen
export BROWSER_FIXTURE_STATE_FILE="$(mktemp -d)/resolv-state.json"
export BROWSER_FIXTURE_PORT=18330
printf '%s\n' "$BROWSER_FIXTURE_STATE_FILE"
uv run --frozen --no-sync python tests/browser_server.py
```

Open `http://127.0.0.1:18330/signup`. In terminal 2, copy the printed path and use the same synthetic address entered in signup:

```bash
export BROWSER_FIXTURE_STATE_FILE='/exact/printed/path/resolv-state.json'
uv run --frozen --no-sync python tests/browser_fixture_access.py owner@example.test --code
# After requesting password recovery, open the captured reset link privately:
uv run --frozen --no-sync python tests/browser_fixture_access.py owner@example.test --open
```

On native Windows PowerShell use `$env:BROWSER_FIXTURE_STATE_FILE = Join-Path $env:TEMP "resolv-$([guid]::NewGuid()).json"`, `$env:BROWSER_FIXTURE_PORT='18330'`, print the state path, then run the same Python commands. In terminal 2 set the identical Windows path. WSL users can open the loopback app in Windows Chrome; the recovery helper delegates the captured link to Windows without logging it. A Windows browser against WSL is distinct from native Windows Python qualification.

For a separately configured gateway, supply a **new disposable** database URL, generated vault/auth secrets and trusted loopback origin; retain mock tools and no live refunds. Apply `uv run --frozen python -m db.migrate` only against that disposable database, then start `uv run --frozen uvicorn gateway.main:app --host 127.0.0.1 --port 18330`. A separately configured `uv run --frozen python -m controlplane.worker` is needed for delivery workflows; do not start it with live provider configuration for fixture tests. Production uses a separate migration role and a restricted TLS-verified runtime role. Full [configuration and email worker instructions](../product-integration/batch1b/developer-setup.md) describe the required secret names and origin settings.

## Manual acceptance for Sections 1, 2 and 3

1. Register a unique synthetic owner, retrieve/verify OTP, resend after cooldown, logout/login, recover/reset password and confirm old sessions stop working. Google stays unavailable without approved client configuration. [Auth checklist](../product-integration/batch1b/manual-acceptance-checklist.md).
2. Save Brand, exit and resume setup; update profile/widget settings; open two tabs at one revision and verify stale save conflicts. Public widget configuration must expose only committed allowlisted fields. [Onboarding checklist](../product-integration/batch2/manual-acceptance-checklist.md).
3. Add text, generated PDF or `https://policies.example.test/returns`; review, cancel or confirm; verify active visibility. Replace text/PDF, inspect history, restore an older version, delete and Undo that exact version. Repeat in two stale tabs and another tenant. Failed website/PDF imports must leave active sources unchanged. Coverage must say source inventory rather than semantic success. [Knowledge checklist](../product-integration/batch3/manual-acceptance-checklist.md).

Owner-reported Windows Chrome/WSL tests included the 36-page Zepto PDF, text/history, restore/delete/exact Undo and setup progression. [Owner evidence](../product-integration/batch3/manual-owner-evidence.md) is separate from automated tests and does not establish extraction accuracy or real-model quality. Use generated synthetic PDFs for reproducible testing; do not publish private policy documents or fixture state.

## Regression commands

```bash
uv run --frozen --no-sync pytest tests -q --disable-warnings
uv run --frozen --no-sync python -m evaluation.release_gate
uv run --frozen --no-sync python -m evaluation.check_shopper_fixture
uv run --frozen --no-sync python -m evaluation.check_section3_restart
uv lock --check
uvx --python 3.12 pip-audit -r requirements.txt
npm --prefix tests/browser-v3 audit
uv run --frozen --no-sync python -m evaluation.export_backend_reference
```

The release gate always runs ten isolated scenarios. HTTP model goldens and live retrieval evaluation require explicit opt-in and are not part of this no-paid-provider audit. For Chromium, keep a fresh fixture running, set its same state path and `E2E_BASE_URL=http://127.0.0.1:18330`, set `E2E_PYTHON` to your absolute `.venv` interpreter, run `uv run --frozen python tests/make_browser_pdf.py`, then `npm --prefix tests/browser-v3 test`. Existing browser dependencies can be installed with `npm --prefix tests/browser-v3 ci --ignore-scripts` and the lockfile's Playwright Chromium installer. The auth abuse test deliberately exhausts a source bucket; restart the fixture before a complete rerun.

Native PostgreSQL runners require a **fresh disposable** `d2c_test` database on loopback port 55432, fixture admin `testadmin`, and a restricted `d2c_test_app` provisioned by the base runner. Never reuse developer/staging/production storage. With `POSTGRES_TEST_ADMIN_URL` set to that disposable database, run in order:

```bash
uv run --frozen python -m evaluation.check_postgres_phase2
uv run --frozen python -m evaluation.check_postgres_phase3
uv run --frozen python -m evaluation.check_postgres_batch1b
uv run --frozen python -m evaluation.check_postgres_google
uv run --frozen python -m evaluation.check_postgres_batch2
uv run --frozen python -m evaluation.check_postgres_batch3
uv run --frozen python -m evaluation.check_phase4b --target local --authorize-synthetic-writes --label unique-local-audit
```

The Phase 4B runner pins the local database/application fixture credential in its source. Hosted `.github/workflows/release-gate.yml` provides the exact disposable PostgreSQL service setup. `.github/workflows/product-integration.yml` runs Linux/Windows scoped fixtures and Chromium; `.github/workflows/free-deploy.yml` builds isolated production-mode containers. Container smoke tests do not deploy the application. GitHub deployment separately requires `FREE_DEPLOY_ENABLED=true`; this audit found that opt-in absent.

## Preserve and synchronize Pritam's branch

Run in **Pritam's own checkout**, not the backend or research worktree. First identify the correct frontend branch and inspect all local changes. Create a uniquely named safety branch for the current committed tip, and stash tracked plus untracked work. Ignored files are not included; preserve any important ignored files separately. Do not run `git clean`, reset or force-push.

```bash
git status --short --branch
git branch --show-current
# Choose a unique name; this preserves the current committed frontend tip.
git branch backup/pritam-before-backend-sync-20261229
git stash push --include-untracked -m "Pritam frontend before canonical backend sync"
git stash list
git fetch origin --tags
# If origin is Pritam's fork, configure/use upstream for venkatpachala/Resolv,
# then fetch upstream and use upstream/main below instead of origin/main.
git merge --no-ff origin/main
# Resolve each conflict preserving frontend work and canonical backend contracts.
# Use git add on individually reviewed files, then git commit if merge paused.
git stash list
# Only if the stash command actually created a new entry: identify that entry,
# then apply it without deleting the saved copy. Replace the example ref as needed.
git stash apply 'stash@{0}'
git status --short --branch
```

Do not apply an unrelated older stash if the initial worktree was clean. Keep the backup branch and stash until the reconciled frontend is tested; `stash apply` can itself conflict. Run the scoped backend/browser suites against disposable data before a normal push of your feature branch. Frontend designs and appearance remain Pritam's responsibility; backend revision/auth/publication guards must survive conflict resolution.

## Section 3D boundary

Stop at the accepted Section 3 core lifecycle. This audit does not implement or authorize Section 3D, additional frontend screens, semantic services, Shopify synchronization, live credentials/providers, infrastructure or production deployment. Missing additive API needs should be specified and reviewed as later work rather than bypassing existing native-form lifecycle contracts.
