# Resolv V3 integration foundation

The published `feat/product-integration` branch is based on the accepted `feat/backend-release` at `8e51885fa2f935102c22f8116f80a1c051d95a1f`. The V3 source is `PRITAM.EXE/local-dev` at `658f8bedc28ca79a9965f0dbb5ee516b90386e20`. Both remote tips were fetched and matched the reviewed SHAs on 2026-12-26. `origin/main` was `9e754c32464a63b1816df5727124034d6016ff93`.

The canonical application remains `gateway.main:app`. It serves the V3 landing, CSS, fonts, images, and animation code directly. `web/`, the previous TanStack/Nitro application, was removed from this integration branch. Pritam's V3 account screens are integrated in Batch 1. The remaining console, knowledge, and shopper presentation files are preserved for their corresponding batches. Existing gateway-rendered compatibility pages and the canonical widget loader continue to serve their current routes until each V3 replacement passes qualification. The V3 landing FAQ is aligned with the release's disabled provider/financial actions. The design layout and assets retain the source presentation.

The original backend-release worktree stays at the accepted commit with its staged and unstaged CI work and developer database intact. The integration worktree reuses the scoped Python audit and canonical security corrections from that checkpoint. It does not incorporate its obsolete Node frontend patches. The source frontend branch and separate research workspace are outside this integration.

| Evidence | Coverage |
|---|---|
| [Changed files](changed-files.csv) | 853 tip-to-tip rows categorized by presentation, services, backend duplicates, schema, tooling, deployment, documents, and research |
| [Exclusive commits](exclusive-commits.csv) and [per-commit paths](commit-paths.csv) | 117 commits with first-parent file inventory and retain/adapt/already present/defer/exclude dispositions |
| [Candidate route inventory](candidate-routes.csv) | 55 explicit HTTP routes, exact verb/path matches, and integration disposition |
| [Canonical architecture](architecture.md) | Route/service reconciliation and all nine source model decisions |
| [Feature matrix](feature-matrix.csv) | All 69 checklist items. The source status records the original checklist. The integration and qualification columns describe the current product. |
| [Workflow crosswalk](workflow-crosswalk.csv) and [journeys](journeys.md) | Source workflows tied to feature IDs, plus the 15 sequenced acceptance journeys |
| [CI remediation](ci-remediation.md) | Historical failure evidence, isolated baselines, qualification status, and remaining checks |

The plans in [merged-plan.md](source/merged-plan.md) and [workflow-checklist.md](source/workflow-checklist.md) are historical source inputs. Current status belongs to the feature matrix. The visual sources remain available at the pinned frontend commit. [V3 design screens](https://github.com/venkatpachala/Resolv/tree/658f8bedc28ca79a9965f0dbb5ee516b90386e20/docs/product-design/v3/screens)

The current owner review boundary is Batch 1. See the [qualification report](batch1.md), [API contracts](auth-api.md), and [developer setup](developer-setup.md). Batch 2 has not started.
