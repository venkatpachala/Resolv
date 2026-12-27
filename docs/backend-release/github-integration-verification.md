# Backend GitHub integration verification

Published base: `9e754c32464a63b1816df5727124034d6016ff93` (`main`). Accepted
local source checkpoint: `e4d20cd6cd16c50591bef2899c58baf3be2ccaae`.
The accepted checkpoints remain in local Git; their raw evidence/history is not
merged into this integration branch. New commits port reviewed source onto the
published base, beginning with removal of the embedded OAuth value.

## Preservation and source scope

All 42 source/dependency changes added to published main since `6754fba` were
retained. One inherited Edge validator subsequently receives a separate regression
fix described below. The original published ancestry and collaborator attribution
remain intact. Pritam's newer `PRITAM.EXE/cicd` branch was inspected and left
untouched; its unmerged changes are not implicitly incorporated. No main merge,
shared rewrite, force-push, provider contact or deployment is authorized here.

The integration includes backend Phases 1–4B, migrations 001–004, security and
tenant isolation, bounded runtime/fencing, regression/evaluation tools, shopper
fixture, buffered API contracts/OpenAPI/examples, OAuth source remediation, and
release-gate database isolation. The published Torch dependency and lockfile are
retained. No archive handoff tooling, raw evidence logs, runtime databases, private
archives, research datasets or model weights are introduced by these changes.
Inherited historical repository material is not claimed to have been purged.

The original development database and accepted backups are hash-verified unchanged
through this integration. Two files received whitespace-only cleanup with AST
equivalence checked. Qualification tools now create missing output directories on
a fresh clone; generated backend evidence is ignored by Git.

## Executed checks

| Check | Result |
|---|---|
| `uv sync --frozen` on preserved main lockfile | PASS |
| Full integrated pytest suite | PASS: 439 tests |
| Release gate | PASS: 375 tests and all 10 scenarios; unauthorized side effects 0 |
| Published Edge contract/validation tests | PASS: 21 tests after inherited regression fix |
| OAuth offline configuration/fallback checks | PASS: 8 checks |
| Shopper HTTP/compiled-graph journey | PASS in current full suite |
| New-source/new-commit secret and exclusion review | PASS: no genuine new secret; reviewed scanner candidates below |

Optional HTTP goldens, multi-turn HTTP goldens and external retrieval evaluation
remain explicitly skipped. Actual Pritam browser integration, live providers,
email/refunds, deployed latency and production capacity remain unqualified.
Historical phase qualification documents are retained as historical reports; this
integration summary distinguishes current executions from reused evidence.

Untouched main reproduces 10 failures in its Edge validation tests: the tests
accept pending action, active case type or history as conversation context, while
the implementation accepted only active intent and emitted a mismatched error.
The separate fix honors those existing tests. Authentication alone remains
insufficient; same-intent and unknown-intent switches remain rejected. No test
assertion is removed, relaxed or skipped.

## PostgreSQL qualification

The existing local port 55432 refuses connections and Docker Desktop's API is
unavailable, so no fresh native PostgreSQL pass is claimed for this integration.
The accepted restricted-role Phase 4B evidence passes 40 checks as `d2c_test_app`.
Its retained report SHA256 is
`c9f4b2cd0e7c8b5bbfe11529c6399a5ddde8c3e047d4b8a9fb3d429742cbb63e`.
The integration review verifies 97 relevant Python source files against the
qualified checkpoint, with only AST-equivalent whitespace cleanup, and no version
changes to previously locked dependencies. The checks cover native execution
fencing, graph behavior, mutable authority, worker failure/restart and SQL timeout
boundaries. This evidence is reused rather than relabeled as a new run.

The branch CI adds a fresh disposable PostgreSQL 16 service, runs the migration,
RLS/API/security qualification tools, then the 40-check Phase 4B runner. These
jobs contain only synthetic fixture credentials. Their actual result must be read
from GitHub Actions after publication, not inferred from the local historical pass.

## OAuth and secret review

The shared broker credential was already published in main's ancestry. Ownership
and invalidation are unconfirmed; the owner explicitly acknowledged that history.
This release removes the value from current source without claiming that shared
history is fully remediated. No replacement OAuth credential is introduced.

Source and new-commit Gitleaks scans produce two reviewed false positives: prose
in `phase2a-supabase-results.md` and the explicit disposable test signing key in
`evaluation/check_postgres_phase2.py`. No finding is suppressed with a broad
allowlist. A separate byte scan checks every blob written by the new commits for
the removed credential. The affected frontend source and lockfile match the
accepted production-build/TypeScript/client-boundary evidence; eight offline
configuration checks are rerun here. No live credential validation is performed.

## CI and release boundary

The release-gate workflow now runs full regressions, dependency auditing, the
release gate and isolated PostgreSQL checks on `feat/backend-release` pushes.
The deployment workflow still triggers on main/manual invocation and guards its
deploy job to main. This branch publication does not authorize or trigger a
deployment. CI state is reported from the actual published SHA.

See `frontend-handoff/shopper/README.md` for exact fetch/startup commands, endpoint
references, browser cookie requirements and remaining shopper limitations.
