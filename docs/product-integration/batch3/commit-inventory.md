# Local commit inventory

Baseline: `d3842136858bcac45450f13a0a3a3f02fa893e01`. Commits are local only; no shared history was rewritten.

## `7c0bcface6e7a2b47db5e06f467a6b9bd15fa53e`

docs(knowledge): record Section 3 baseline and integration boundaries

Verified baseline: 511 tests; remote/branch and developer database integrity.

Changed files:

- `docs/product-integration/batch3/requirements.md`

## `8ad82a00410a5f6bf870c63771b373f997e69f09`

feat(knowledge): add canonical review drafts and bounded public policy imports

Existing lifecycle and SSRF service checks; subsequent integrated runs include draft isolation and publication.

Changed files:

- `controlplane/knowledge.py`
- `controlplane/knowledge_fetch.py`
- `controlplane/knowledge_review.py`
- `controlplane/knowledge_versions.py`
- `gateway/contracts.py`
- `tests/platform/test_knowledge_fetch.py`

## `ebec14d7f468fe39c60ffdac69db58656dd0c582`

fix(knowledge): retain source provenance and qualify source inventory semantics

Source-provenance, distinct website identity, category inventory, pinned TLS transport and version DTO regressions.

Changed files:

- `controlplane/knowledge.py`
- `controlplane/knowledge_fetch.py`
- `controlplane/knowledge_review.py`
- `gateway/contracts.py`
- `gateway/routers/release.py`
- `tests/platform/test_knowledge_fetch.py`

## `d608e4b298a6633cc6cf6a9ba577e9ddb978a3aa`

feat(knowledge): integrate V3 review, policy history and onboarding adapters

Actual V3 interfaces; API/service security and regression fixtures; final Chromium and Python qualification.

Changed files:

- `gateway/main.py`
- `gateway/routers/console.py`
- `gateway/routers/knowledge_ui.py`
- `resolv/web/static/css/owner.css`
- `resolv/web/static/js/draft.js`
- `resolv/web/templates/_knowledge_import.html`
- `resolv/web/templates/_knowledge_review.html`
- `resolv/web/templates/knowledge.html`
- `resolv/web/templates/knowledge_add.html`
- `resolv/web/templates/knowledge_conflict.html`
- `resolv/web/templates/knowledge_policy.html`
- `resolv/web/templates/knowledge_review.html`
- `resolv/web/templates/setup_policies.html`
- `resolv/web/templates/setup_review.html`
- `security/browser.py`
- `tests/api/test_batch3_knowledge.py`
- `tests/browser-v3/knowledge.mjs`
- `tests/browser-v3/package.json`
- `tests/browser-v3/product.mjs`
- `tests/browser_server.py`
- `tests/knowledge_http_fixture.py`

## `30d6e3a7435b98a0796ddc34f08ca25ca2ccc16b`

fix(knowledge): undo deletion to the exact previously active version

13 focused lifecycle checks, 558-test full suite, restricted PostgreSQL and exact-ID Chromium undo checks.

Changed files:

- `controlplane/knowledge_versions.py`
- `resolv/web/static/css/owner.css`
- `resolv/web/templates/knowledge_policy.html`
- `tests/api/test_batch3_knowledge.py`
- `tests/browser-v3/knowledge.mjs`

## `14276e5e1d9bbc095552c41423e6a1e75bf61c8b`

test(knowledge): qualify PostgreSQL publication races and complete V3 journeys

Five Chromium tests including PDF replacement/error; native restricted PostgreSQL spawned-process races; CI lint.

Changed files:

- `.github/workflows/release-gate.yml`
- `evaluation/check_postgres_batch3.py`
- `tests/browser-v3/knowledge.mjs`

## Final documentation checkpoint

The final documentation commit adds the qualification report, functional/route/design/security documentation, exact manual commands, source/feature/journey reconciliation, OpenAPI, changed-file inventory and evidence checksums. Its own SHA is intentionally obtained from `git log -1` rather than embedded in files it signs. See the final handoff for that SHA.
