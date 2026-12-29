# Backend integration and publication audit — 2026-12-29

## Result and scope

No approved backend implementation is missing from the fetched remote main baseline `94f9961028d3855e7887f6ed74d30efe8cfaedaa`. A new implementation merge would duplicate or regress accepted work. The consolidation branch `audit/backend-consolidation` therefore adds only the backend contract exporter and technical handoff/reference documentation. No unpublished frontend implementation is selected, copied, pushed or merged. Existing frontend files already on main are retained unchanged. Section 3D is not started.

The starting integration checkout was clean on `feat/product-knowledge` at `d5c755104312356dc8ce05d3f51963ed606b4d6a`. Fetching all configured remotes and tags revealed that PR #27 had already merged. `git diff d5c7551 origin/main` was empty: the merge changed ancestry, not its source tree. Local `main` was stale and was not reset or overwritten. A separate consolidation branch was created directly from the fetched remote main.

## Commit and implementation reconciliation

| Branch/checkpoint | Actual evidence | Disposition |
|---|---|---|
| `feat/backend-release` / `8e51885` | Entire tip is ancestor of main; PR #23 merged. Main includes `bbdb670` accepted phases 1–4B and subsequent fixes. | Already integrated. |
| `feat/product-integration` / `4261e7e` | Entire tip is ancestor of main; PR #25 merged through `211076a`. | Authentication, shopper handoff and integration corrections already integrated. |
| `feat/product-onboarding` / `fca6fad` | Entire tip is ancestor of main; PR #26 merged at `d384213`. | Brand/settings, setup resume and revision protection already integrated. |
| `feat/product-knowledge` / `d5c7551` | Entire tip is ancestor of main; PR #27 merged at `94f9961`; identical source trees. | All original Section 3 and audit/review/Windows corrections already integrated. |
| `checkpoint/backend-release-e4d20cd` | Nonancestor checkpoint commits; `agents`, `runtime` and `workflows` tree object IDs exactly equal main. Main's DB/security/controlplane changes are later revisions. | Superseded checkpoint, not a missing implementation. Only absent backend-path utility is the old source-archive packager; current GitHub handoff supersedes it. Do not restore stale packaging or overwrite later security/identity code. |
| `feature/support-platform`, P0 policy/workflow branches | Tips are ancestors of main. | Existing core architecture retained. |
| `codex/production-support-integration` | Six unique commits in draft PR #2; compared backend paths against newer main. No backend source path on this branch is absent on main. Older identity/workflow code predates accepted release protections. | Draft/superseded implementation; no blanket merge. |
| `PRITAM.EXE/local-dev` / `e93404b` | Contains main plus 124 unique commits. Compared actual backend source: differences in knowledge embedding telemetry, gateway telemetry/HEAD health, and shared template files. Additional changes span frontend, Render startup, plans and parallel evaluation code. | Unapproved mixed frontend/hosting work, preserved for Pritam. Not selected for publication. |
| `PRITAM.EXE/main-test`, `PRITAM.EXE/cicd` | Open PRs #20/#22 with failing checks, parallel frontend/storage and deployment work. | Incomplete/unapproved; preserved, not integrated. |
| Edge branches / PR #24 | Independent research. Some edge branches have only unique merge topology; `feat/resolv-edge` has separate V2 research commits. | No research merge or modification. |
| Workflow/launch-video branches and open evaluation/UI PRs | Unique work outside approved backend core; open/failing or closed without acceptance. | No integration. |

The audit enumerated every local and fetched remote ref, local stashes and both linked worktrees. There were no stashes in the integration repository. The backend-release worktree contains staged and unstaged changes, including a modified developer database and frontend files; they remain untouched. The independent D2C research checkout also has untracked work and remains untouched. Neither uncommitted worktree state is an accepted integration candidate. [Machine-readable ancestry](audit.json) records exact tips, ahead/behind counts and source tree identities.

Section 3 review corrections preserved on main include website response-length/HTML validation and safe PDF diagnostics (`d6d42e3`), explicit graph abstention (`14528e3`), native race/restart/browser qualification (`157acea`), short Windows fixture IDs (`c7be53d`, `d5c7551`), and source-category/Unicode form bounds (`6a9573c`). No cherry-pick is needed. All earlier meaningful commits remain in history.

## Backend-only changed-file inventory

These are the complete new publication files relative to the baseline:

| File | Purpose |
|---|---|
| `evaluation/export_backend_reference.py` | Isolated backend contract/reference exporter; imports no live provider and uses disposable storage. |
| `docs/backend-integration/README.md` | Consolidated architecture, auth, API/form mapping, startup, manual tests, limits and safe Git handoff. |
| `docs/backend-integration/endpoints.md` | Generated inventory of 150 registered method/path entries. |
| `docs/backend-integration/routes.json` | Machine-readable route/auth-domain/source inventory. |
| `docs/backend-integration/openapi.json` | Generated 126-path, 65-schema runtime API reference. |
| `docs/backend-integration/audit.md` | Reconciliation, scope, qualification and publication boundaries. |
| `docs/backend-integration/audit.json` | Exact ancestry, source identity and sanitized local evidence checksums. |

No existing application service, API contract, DB model, migration, frontend file, test assertion, dependency or workflow is changed. Existing native form adapters depend on templates already published on main. Their review/confirm/cancel and connection workflows are documented as form-based; this audit does not introduce a JSON replacement or copy a frontend dependency from an unpublished branch.

## Current baseline qualification

Every result below was rerun during this audit; previous reports were not reused as current-head qualification. The only new executable is the reference exporter; it was run and its outputs checked for reproducibility, source links and schema completeness. The full existing runtime regression is appropriate because publication makes a claim about the entire accepted backend.

| Check | Result and scope |
|---|---|
| Complete Python | **594 passed**, 9477 existing deprecation warnings. Includes auth/session, offline OAuth, onboarding, ingestion/versioning, retrieval and abstention regressions. |
| Deterministic release gate | **530 passed**, all **10** scenarios, **0 unauthorized side effects**. |
| Restricted native PostgreSQL 18.7 | Six runner modules pass: Phase 2/base RLS, Phase 3 security, Section 1 OTP, Google offline identity, onboarding, knowledge. Fresh disposable cluster/database, restricted non-superuser/non-BYPASSRLS runtime, separate native connections/process races. |
| Knowledge PostgreSQL | All **9** groups pass: RLS, confirmation, retries, deduplication, foreign denial, rollback, retrieval/Test invalidation, conflicting edits, restore/delete/unrelated preservation. |
| Phase 4B | **40/40** local database/fencing checks pass. |
| Actual Chromium | **5 passed**, covering existing product, onboarding, stale two-page edit, knowledge and authentication workflows. No browser implementation was changed. |
| Shopper fixture | Pass: activation/chat/follow-up/history/resume/handoff/reply/unauthorized access with deterministic external IO. |
| Gateway restart | Pass across two actual gateway processes: owner session, active/draft persistence and post-restart confirmation. |
| Frozen lock | `uv lock --check` passes; no dependency/lock change. |
| Python dependency scan | All fully pinned production requirements audited with `pip-audit --disable-pip --no-deps`; no known vulnerabilities. Dependency resolution is unnecessary because the exported lock already lists the transitive requirements. No vulnerability is ignored. |
| Browser dependency scan | npm audit: zero findings. |
| Workflow lint | actionlint v1.7.12 passes. |
| Current backend secret scan | Gitleaks v8.30.1 inspected tracked backend source/tests/workflows. One generic-key match is the pre-existing fixed synthetic configuration at `evaluation/check_postgres_phase2.py:16`, not a credential. Recorded explicitly; no suppression or source change. New publication files receive a separate scan. |
| Initial-main hosted checks | Native Linux/Windows shopper/auth/knowledge/restart, browser, restricted PostgreSQL, containers, backend and release-gate checks succeeded. Deployment was skipped. Head-specific consolidation CI remains a publication prerequisite. |

Two harness issues were corrected without application changes: the first local PostgreSQL invocation used `auditadmin`, whereas the Phase 3 runner deliberately pins `testadmin`; rerunning with the fixture identity passed. The first `uvx pip-audit` selected system Python 3.14, which cannot resolve this Python-3.12 lock. An explicit Python 3.12 scan of the complete pinned requirements passed. A redundant slow pip resolver was stopped after the complete locked-version audit passed; this is not a hidden failed vulnerability finding. Local binary tools were downloaded into disposable audit storage, with release checksums verified. No system-wide install or privileged database change was needed.

HTTP paid-model goldens, live vector/embedding evaluation, public-site interoperability, real delivery, Shopify, financial operations and production latency were **not executed**. Synthetic correctness does not establish these capabilities. No failing application assertion was weakened or skipped. Deprecation warnings remain a maintenance concern.

## Hosted publication and preservation

Publish only this seven-file inventory through a normal PR from the consolidation branch. Use a merge commit to preserve history. Require every applicable CI job to pass and resolve legitimate review findings. Never force-push or bypass protection. At initial inspection main had no branch protection or rulesets; that does not remove the owner's CI requirement. Immediately before merge, re-fetch collaborator changes and recheck deployment opt-in and repository requirements.

The configured GitHub deploy job requires `FREE_DEPLOY_ENABLED=true`. Repository variable listing returned no opt-in; it remains disabled. No workflows or deployment configurations are modified. Local Docker is unavailable; hosted isolated production-mode container smoke provides that qualification. Native Windows backend execution is hosted, distinct from owner Windows Chrome against WSL.

After merge, fetch and verify that the consolidation head and each accepted backend branch tip are ancestors of remote main; verify the seven-file diff contains no unpublished frontend and inspect post-merge checks. Exact PR URL, final commit and CI conclusions belong in the PR/final handoff after they exist, rather than being asserted prospectively in this evidence.

The integration developer DB hash before qualification was `9f468844973cc94490233fd8d124b8211c3adde2fc3028134a0276a04820be7c`. Recheck it and the other worktrees at completion. Fixture databases and captured OTP state stay local and uncommitted. No hosted database, research source, frontend branch, historical evidence or production infrastructure is modified.
