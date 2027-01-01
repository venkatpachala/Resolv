# M3-B acceptance publication preflight and M3-C review handoff

Prepared 2027-01-01 after explicit [owner acceptance](003-m3b-owner-acceptance.md).
**Preflight only: no push, merge, rebase, deployment, PostgreSQL connection,
qualification rerun or M3-C implementation occurred.**

## 1. Repository, refs and preserved history

- Checkout: `/home/venkat/projects/D2C-be02-m3b`.
- Branch: `feat/be-02-m3b-integration`.
- Origin fetch/push: `https://github.com/venkatpachala/Resolv.git`.
- Initial clean HEAD: `3a8e0edae9b16aca7d99e082bfe1829075f36dd5`.
- Owner acceptance documentation committed separately as
  `88ff6aa1c457b657d2ac4d1dfa70da9a8354c9b5`.
- Fetched origin/main: `9cb2f437a8dd6ea1074e17e8ebbfd690f6971fcd`.
- Fetched publication branch: `70c6aa9f4e4ad0583a38c2be6b2693feed5888e5`.
- Their merge base with this branch is the publication branch tip above. It is
  an ancestor, so the reviewed existing history admits a normal non-force branch
  push after separate authorization and a new fetch/race check.
- At the acceptance commit: **15 unpublished commits**, **20 commits on main
  absent locally**, 32 outgoing paths and 20 upstream-only paths. The final
  documentation commit containing this report adds one outgoing path (this file)
  and updates the existing M3-C design. Its exact SHA is supplied in the handoff;
  it is also intended for any subsequently authorized publication.

Accepted BE-02.02/M1/M2/M3-B commits and synchronization merge
`3832f3634232b691cc99f001cdd93ec5325917cd` remain ancestors. No history was rewritten.
The frozen source-preservation inventory was rehashed; historical migrations
001–007, the accepted 008 correction and pinned capsule sources are unchanged.
The original diagnostic file remains unchanged. No developer/pilot database or
research checkout was accessed by this preflight.

## 2. Exact existing commits intended for later branch publication

All fifteen commits below are absent from both fetched main and the remote
integration branch. Keep their individual history, plus the documentation-only
commit containing this preflight/design presentation. Nothing is pushed now.

| Exact SHA | Responsibility / commit summary |
|---|---|
| `8573076805e271ea190cb8a854a96c77d9d9b2ff` | fix(knowledge): scope policy-construction schema authority to migration |
| `912dab9799b2a51f2dbe9dc9897684005bede839` | docs(be02): preserve rollback-only native verifier evidence |
| `a118dc76013bee393993ac6638c555fda3b2a100` | fix(be02): verify exact historical policy families for all knowledge tables |
| `cf5858c33cda3ba2f2372400a44b23dfd51d97a3` | fix(be02): verify registry column identities through native PostgreSQL catalogs |
| `cf1d5fc99f1206c0ae9d2eb30c7f9d6a9d936f0b` | docs(be02): preserve native retention FK diagnostic and rollback evidence |
| `127df48a28b40e63a133df7093576662fbe80f50` | fix(be02): verify registry retention foreign keys by native catalog identity |
| `eaca69733a9792bb8a26170fce5c0b386bfc503f` | docs(be02): preserve populated upgrade fixture root cause and state |
| `dec92365e87c9cbe3e8706bb362fa5bd41a9ad8e` | test(be02): flush deferred document checks before changing fixture tenant |
| `f0ddb32bc5b0236377c6af0c86bab4dd220ccdad` | test(be02): guard empty-006 upgrade resumption and stage rollback regressions |
| `463b6e6f94accec30a8d57f91f4a57ca06c41844` | fix(be02): register canonical models before standalone worker verification |
| `2f7327ebbd5b1fbe443f0493cd03b22afadbc975` | test(be02): validate explicit HBA startup rejection without SQLSTATE |
| `3140a5f73f292be0f3b2402e6f0846386d835468` | test(be02): initialize canonical models before independent native stages |
| `ce1fe8ae2bdd9e0803da116e956b508e0202095f` | docs(be02): reconcile M3-B qualification and prepare closure review |
| `3a8e0edae9b16aca7d99e082bfe1829075f36dd5` | docs(knowledge): record authorized M3-B final-state verification |
| `88ff6aa1c457b657d2ac4d1dfa70da9a8354c9b5` | docs(be02): record final M3-B owner acceptance |

Migrations 006/007, M1/M2 contracts, original M3-B security definitions and the
prior synchronization merge are already on origin/main through the original
PR #40 history. This is publication of accepted subsequent corrections and
qualification documentation, not a fresh competing schema implementation.

## 3. Upstream integration and migration numbering

All **23 fetched origin refs** were inspected for migration files and numbered
SQL entries. Only main, origin/HEAD and the integration branch contain 006–008;
no 009+ definition or independent reuse of 006/007/008 was found. Historical
006/007 blobs match exactly. Upstream registry/models and historical migration
files have no new changes since the common ancestor.

008 differs between local and main, but this is the already accepted
`8573076805e271ea190cb8a854a96c77d9d9b2ff` transaction-bound schema-USAGE correction:
private owner grants USAGE to SESSION_USER only for policy construction, then
revokes it before completion. It is not a new competing use of revision 008.
The local migration file remains identical to that reviewed implementation.
No new migration, backfill or registry number is proposed by this preflight.

Upstream main includes frontend PRs #37/#38/#39/#41. Its changes include the
merchant knowledge UI's metadata listing/error/resume behavior, dashboard counts,
inbox client/presentation behavior, owner asset version and README. Some upstream
changes are Python route adapters and API tests, not merely static assets.
Their exact current path inventory appears below.

**Zero changed-path overlap** exists between the two sides since their common
ancestor. No textual conflict is indicated by this path comparison. This is not
an executed merge or proof of combined runtime/API compatibility. Main is not an
ancestor of this branch; do not replace main or reset/rebase accepted history.
After separate authorization, reconcile main using a reviewed merge commit and
run combined authentication/knowledge/UI/backend regressions in isolated fixtures.
No synchronization or integration-result claim is made here.

## 4. CI, Compose and deployment review

Current branch CI/Compose/deployment files are **byte-identical to fetched main**.
No new such difference is included among the unpublished commits. Historical
changes since synchronization were inspected separately:

| Existing change | Reviewed operational effect |
|---|---|
| free-deploy/gate/release-gate checkout history | Full Git history for pinned operator capsule tests; no worktree-source fallback. |
| product-integration/release-gate PostgreSQL services | Same-major PG16 image with pgvector 0.8.1; CI fixture administrator installs extension before migrations. |
| production/free Compose database images | pgvector-enabled PG16 image. This is not native PG18 pilot qualification or an instruction to recreate existing volumes. |
| deployments/init-postgres.sh | Operator-only extension prerequisite on fresh volumes; existing volumes do not rerun initialization. |
| Ordinary db.migrate / production session path | Default revision remains 007; 008 requires explicit pilot target. Production startup remains verification-only. |

All four workflows were inspected. A push to this integration branch matches
none of their push-branch filters. A future PR may trigger tests; a branch push
alone must not be represented as fresh hosted CI qualification. The sole deployment
job requires refs/heads/main, FREE_DEPLOY_ENABLED=true and the free-production
environment. No workflow dispatch or repository-variable change occurred; the
variable/environment live state was not inspected. Main merge/deployment is not
authorized by this report. Paid goldens remain separately opt-in.

Static configuration review does not prove a production deployment, existing-volume
upgrade or container smoke. No Docker services were started, no Compose command
with operator environment secrets was run and no hosted checks were dispatched.

## 5. Sensitive-file, history and scope audit

The first history scan covered **all 51 introduced blob versions in the fifteen
unpublished commits**, including intermediate versions, plus all **1,036 tracked
HEAD paths**. Targeted patterns covered private keys, common GitHub/cloud/provider
tokens, literal PostgreSQL credential URLs and password literals. It found **zero
pattern matches** in those introduced blobs. No introduced blob exceeds 1 MiB.
Outgoing paths contain only backend security/migration corrections, tests and
technical documentation; **no unpublished frontend implementation** is included.

No new .env, disposable database/dump, attestation JSON, credentials, raw private
logs, wheel, venv, operator capsule, research artifact or model weight is in the
outgoing inventory. The tracked closure JSON is a derived hash/case index, not a
raw catalog/attestation export. Historical raw evidence remains private outside Git.
The final staged documentation is checked again before the local commit.

**Legacy hygiene finding:** `data/d2c_agent.db` is already tracked, 753,664 bytes,
blob `031ecfbf1a616fbfd56fd76ddd5568058bc35c1f`, identical on local HEAD,
origin/main and the remote integration branch. It is not introduced or changed by
any outgoing commit. Its contents were not opened or qualified here. Do not claim
the whole repository is free of tracked database files. Removing historical data
or rewriting remote history needs a separate owner review; this preflight neither
changes it nor publishes a new copy.

No dedicated gitleaks/detect-secrets executable is installed in PATH. The targeted
scan and explicit inventory review are useful evidence, not an exhaustive secret
scanner or GitGuardian incident resolution. No remote GitGuardian/CI green status
is claimed. No candidate sensitive material was found in outgoing content that
would require disclosure or remediation before a later authorization decision.

## 6. Actual portable validation during this preflight

| Executed check | Result |
|---|---|
| test_migration_pilot_opt_in.py + test_postgres_ci_prerequisites.py | **5 passed in 1.92s**, no skips/failures; temporary SQLite/portable checks only. |
| uv lock --check --offline | Passed with Python 3.12.16, 194 packages resolved. |
| bash -n deployments/init-postgres.sh | Passed; syntax only, no provisioning. |
| git diff --check / staged whitespace | Passed. |
| History/ref/migration/source-preservation and sensitive-file audit | As recorded above; read-only Git/filesystem inspection. |

No PostgreSQL query or qualification stage ran. No full regression suite was
rerun for documentation-only acceptance/preflight work. The accepted prior
implementation-stage result remains **1,556 passed / 104 gated skips**; it is not
relabeled as a fresh preflight run. Actionlint, container builds, combined latest-
main tests and hosted CI were not executed in this turn.

## 7. Owner review and next safe boundary

Review this inventory and the [M3-C design packet](003-m3c-session-design-review.md).
Its C0 decision covers interfaces, security invariants, tests and separate C1–C4
acceptance gates. M3-B acceptance does not approve C0 or implement C1.

Any later publication should refetch, require the expected remote ancestor,
review new upstream changes, repeat the outgoing/staged sensitive-file check,
and use only a normal branch push after explicit owner authorization. No main
merge or deployment is implied. No new native rerun is justified by the present
preflight: no security/runtime discrepancy was found, and main integration remains
unperformed. Additional PostgreSQL execution would require its own specific scope.

## Appendix A — outgoing file inventory at acceptance commit

The following 32 paths plus this preflight document form the intended final
33-path branch delta. The M3-C path is documentation only.

| Status | Path |
|---|---|
| M | `db/knowledge_worker_verification.py` |
| M | `db/migrations_v8.py` |
| A | `docs/backend-integration/be-02/003-m3b-closure-evidence-index.json` |
| A | `docs/backend-integration/be-02/003-m3b-final-qualification.md` |
| A | `docs/backend-integration/be-02/003-m3b-final-state-results.md` |
| A | `docs/backend-integration/be-02/003-m3b-final-state-verification-plan.md` |
| A | `docs/backend-integration/be-02/003-m3b-hba-startup-error-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-fk-verifier-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-stage-initialization.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-verifier-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-native-verifier-diagnostic.md` |
| A | `docs/backend-integration/be-02/003-m3b-owner-acceptance-draft.md` |
| A | `docs/backend-integration/be-02/003-m3b-owner-acceptance.md` |
| A | `docs/backend-integration/be-02/003-m3b-policy-construction-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-retention-fk-investigation.md` |
| A | `docs/backend-integration/be-02/003-m3b-retention-fk-native-diagnostic.md` |
| A | `docs/backend-integration/be-02/003-m3b-standalone-verifier-initialization.md` |
| A | `docs/backend-integration/be-02/003-m3b-upgrade-fixture-correction.md` |
| A | `docs/backend-integration/be-02/003-m3b-upgrade-fixture-investigation.md` |
| A | `docs/backend-integration/be-02/003-m3c-session-design-review.md` |
| A | `tests/knowledge_worker_hba_assertions.py` |
| M | `tests/knowledge_worker_pg_preflight.py` |
| A | `tests/knowledge_worker_upgrade.py` |
| A | `tests/platform/test_knowledge_worker_hba_assertions.py` |
| A | `tests/platform/test_knowledge_worker_initialization.py` |
| A | `tests/platform/test_knowledge_worker_native_foreign_keys.py` |
| A | `tests/platform/test_knowledge_worker_native_policies.py` |
| A | `tests/platform/test_knowledge_worker_native_registry.py` |
| M | `tests/platform/test_knowledge_worker_security.py` |
| M | `tests/platform/test_knowledge_worker_security_postgres.py` |
| A | `tests/platform/test_knowledge_worker_stage_initialization.py` |
| A | `tests/platform/test_knowledge_worker_upgrade_resume.py` |

## Appendix B — upstream-only path inventory

These files are deliberately not copied, overwritten or reverted during this
operation. Existing branch ancestry preserves the previously merged frontend
history; the newer main changes below await a separately authorized integration.

| Status | Path |
|---|---|
| M | `README.md` |
| M | `gateway/owner_ui.py` |
| M | `gateway/routers/knowledge_ui.py` |
| M | `resolv/web/static/css/owner.css` |
| M | `resolv/web/static/css/workspace.css` |
| M | `resolv/web/static/js/client.js` |
| M | `resolv/web/static/js/inbox.js` |
| M | `resolv/web/static/js/ui.js` |
| M | `resolv/web/templates/_drop.html` |
| M | `resolv/web/templates/_knowledge_import.html` |
| M | `resolv/web/templates/home.html` |
| M | `resolv/web/templates/inbox.html` |
| M | `resolv/web/templates/knowledge.html` |
| A | `resolv/web/templates/knowledge_error.html` |
| M | `resolv/web/templates/knowledge_policy.html` |
| M | `tests/api/test_batch3_knowledge.py` |
| A | `tests/api/test_case_route_owner.py` |
| A | `tests/api/test_dashboard_page.py` |
| M | `tests/browser-v3/knowledge.mjs` |
| M | `tests/browser-v3/product.mjs` |
