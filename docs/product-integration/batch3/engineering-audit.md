# Final Section 3 engineering audit and publication qualification

Starting checkpoint: `468411f` on `feat/product-knowledge`. The seven accepted Section 3 commits are preserved. The branch includes accepted Section 1 (`211076a`) and Section 2 (`d384213`) ancestry. Initial worktree/index were clean; fetched main remained `d384213`. Developer database SHA-256 remains `9f468844973cc94490233fd8d124b8211c3adde2fc3028134a0276a04820be7c`. Historical source, migrations, backups and the independent research workspace were not modified.

**Core lifecycle and deterministic local qualification: PASS.** Semantic extraction/coverage, unanswered curation, live websites, real embeddings/model quality and production readiness remain separately limited. Publication through a normal PR is authorized; hosted CI and merge verification are recorded separately when completed.

## Confirmed defects and changes

| Finding | Root cause | Correction and regression evidence |
|---|---|---|
| Partial website response could be accepted | Response body was bounded but not checked against declared Content-Length | Reject invalid, oversized or incomplete lengths; controlled transport tests |
| Navigation could become policy text | Active-tag filter omitted navigation/header/footer/aside/form controls | Exclude irrelevant sections; synthetic unit and actual V3 assertions |
| Malformed encoding could be silently changed | Website decoding used replacement characters | Explicit UTF-8/UTF-8 BOM scope; reject invalid encoding honestly |
| PDF parser details could reach logs and error metadata | Third-party warnings and caught exception text can include source fragments | Emit generic parser diagnostic events and safe failure reasons; injected private marker stays absent from logs/errors |
| Cross-platform filenames and protected PDFs lacked explicit policy | POSIX basename handling did not strip Windows separators; encryption was implicit | Normalize slash styles/control characters; reject encrypted PDFs explicitly |
| Null text could fail differently across SQL engines | Input validation allowed NUL before serialization/storage | Service-level rejection before insertion |
| Missing-evidence reply was labeled answered | QA returned abstained but graph state did not declare it, and the HTTP wrapper discarded it | Preserve abstention state and metadata; additive disposition=abstained; real compiled-graph tests |
| Expanded independent tests interfered through a shared source rate bucket | Many merchant fixtures used the same TestClient host within one limit window | Distinct synthetic client addresses per independent merchant fixture; production and adversarial rate limits remain unchanged |

The source review also confirmed that conflict adjudication is not implemented, existing in-flight retrievals can complete from materialized immutable evidence, and native website/model quality is not established by synthetic transport. These are documented limits rather than disguised as successful evaluations.

## Final local qualification

| Workstream | Status | Actual result |
|---|---|---|
| Starting checkpoint reproduction | PASS | 558 tests passed before changes |
| Complete Python regression | PASS | **594 passed**, 9477 deprecation warnings, 30.46 seconds |
| Release gate | PASS | **530 tests passed**, all **10** scenarios, **0** unauthorized side effects |
| Fresh migrations and restricted base RLS | PASS | New isolated native PostgreSQL 18 database/cluster in temporary RAM-backed storage; runtime is non-superuser/non-BYPASSRLS |
| Section 1/2 PostgreSQL regressions | PASS | Phase 2, Phase 3, OTP, Google offline identity and onboarding checks rerun |
| Section 3 PostgreSQL | PASS | **9** check groups; separate spawned processes; publication/import/edit/restore-delete races, rollback, isolation, unrelated-document preservation and Test invalidation |
| Phase 4B | PASS | **40/40** local checks |
| Actual V3 Chromium | PASS | **5** tests; existing product/auth/onboarding and expanded knowledge workflow |
| Website workflow | PASS, synthetic scope | Valid page/redirect; timeout, empty/nav-only, unsupported type, loop and private-address errors; provenance, duplicate/cancel/retry, unchanged publication on failure |
| Document boundaries | PASS | Valid Unicode/text/PDF; whitespace/length/NUL; invalid/corrupt/blank/image-only/encrypted/oversized/201-page PDFs; advisory filename/MIME content checks; controlled extraction/embedding failure |
| Retrieval and real graph | PASS, deterministic scope | Active/draft/superseded/deleted/restored/foreign facts, citations, same-retriever refresh, no-evidence abstention, signature-keyed cache helper and in-flight boundary |
| Gateway restart | PASS | Two actual gateway processes; owner session/active/draft persistence and correct post-restart publication |
| Shopper fixture | PASS | Real graph/persistence with only provider/model IO doubled |
| Dependency audits | PASS | Python no known vulnerabilities; npm zero findings |
| Frozen lock / actionlint / secret scan | PASS | Existing dependencies reused; no suppression of vulnerability findings; staged and publication-range scans |
| Owner manual Windows Chrome → WSL | OWNER OBSERVED | Reported 36-page PDF, text/history/restoration/delete/exact undo and setup progression; see separate evidence |
| Native Windows backend CI | PENDING | Expanded scoped knowledge tests and actual restart runner included in Windows job |
| Container/production-mode smoke CI | PENDING | Existing hosted container workflow retained; local Docker daemon unavailable |
| Live provider/model/embedding/website/latency | NOT EXECUTED | No paid/live calls or production latency claim |
| Hosted DDL, production deployment | NOT EXECUTED | Explicitly unauthorized; no remote schema/data changes |

An initial expanded suite failed because shared test source limits were reached; the final independent fixture run passes. Failed/intermediate logs remain ignored local evidence. The prior checkpoint evidence manifest was retained, not relabeled as current-head qualification.

## Frontend and contracts

All enabled V3 controls use canonical services: onboarding/listing, text/PDF/single-page website source, failure rendering, immutable draft review/cancel/confirm, replacement, history, restore, delete/exact undo and setup progress. Existing two-page Chromium test loads the same policy revision, confirms page A, then submits page B without refresh. It asserts HTTP 409, retained unsaved text and the first successful active version. PDF replacement/error and website failure states compare real HTTP responses with persisted read models.

Coverage remains an owner-selected published-source inventory with semantic_status=not_evaluated. Unanswered curation is explicitly unavailable. No hardcoded semantic success or unimplemented functional control is exposed. [Crosswalk](frontend-crosswalk.md), [API reference](api-contracts.md), [website security](website-import-security.md) and [failure recovery](failure-recovery.md) describe the exact scopes.

## Publication and safety boundary

Before publication, the actual main-branch deployment workflow was inspected. Deployment requires main plus `vars.FREE_DEPLOY_ENABLED == 'true'` and the free-production environment. Repository variable listing succeeded with no configured FREE_DEPLOY_ENABLED, so the opt-in evaluates false. The workflow itself is unchanged. No production deployment or hosted migration is authorized. Recheck this condition immediately before merge.

Main branch protection endpoint reported no branch protection and branch rules returned an empty list. This does not waive the owner's requirement that every applicable hosted check pass. The branch will be pushed normally, reviewed through a PR and merged with a merge commit preserving individual history only after CI and review requirements permit it. No force push or history rewrite is allowed.

## Commit inventory and remaining limits

The original seven commits remain documented in [commit inventory](commit-inventory.md). New implementation commits:

- `d6d42e3`: website response/HTML bounds, filename/encryption/input validation and safe PDF diagnostics, with transport regressions.
- `14528e3`: preserve real-graph abstention and add ingestion/retrieval/failure tests.
- `157acea`: native PostgreSQL races, restart runner, V3 website/error workflows, native platform CI and isolated test client addresses.

The documentation checkpoint adds current owner evidence, audit matrix, website/recovery details, API outcome compatibility and exact commands. It does not mark pending hosted results as passed.

No OCR, semantic conflict detector, automatic extraction/curation, crawler, live vector-service atomicity, parser sandbox or production latency target is claimed. Conflicting published policies can both be retrieval candidates under the current contract; owners must adjudicate them. Deletion excludes subsequent reads, while a read already materialized before deletion may finish with its original source. No Section 4 work has begun.

Use [developer setup](developer-setup.md), [manual checklist](manual-acceptance-checklist.md), [manual evidence](manual-owner-evidence.md), [audit summary](engineering-audit-summary.json) and [local evidence checksums](engineering-audit-evidence.json).

## PR #27 review and native Windows CI remediation

The initial hosted Windows jobs both failed with `ValueError: the environment variable is longer than 32767 characters` while pytest assigned `PYTEST_CURRENT_TEST`. Default parameter IDs included the full oversized PDF/text fixtures. Commit `c7be53d` supplies short descriptive IDs for those cases while retaining the same oversized bytes/text and assertions. Collection verifies all 19 engineering-audit test IDs are at most 121 characters. Linux success was not treated as native Windows success; hosted reruns remain required.

Two valid review findings are corrected in `6a9573c`:

- Text edits now inherit the active source category. A shipping-policy edit remains Shipping after draft confirmation rather than moving into Other. The test verifies unchanged category counts before and after publication.
- Native form parsers now accommodate the maximum UTF-8 representation of 100000 codepoints. Multipart fields allow 400000 bytes; URL-encoded fields allow percent-encoding overhead. The same bounds apply during native CSRF parsing and route parsing. The overall request limit, file limit and service-level 100000-character check remain enforced. Regressions cover 60000 Japanese characters, 100000 four-byte characters, URL-encoded edits and rejection of 100001 characters.

Logs for the two Windows jobs were read using the GitHub API after the PR log tool reported it could not reach GitHub. The relevant failure was confirmed in each job; redundant transfer of the enormous auto-generated parameter-ID output was stopped. Raw logs remain ignored local evidence.

Follow-up local qualification after the review fixes: 594 full-suite tests and 530 release-gate tests passed; all ten scenarios passed with zero unauthorized side effects. Native Windows remains pending the updated hosted run.

### Complete portable-ID collection check

The next Windows run exposed a second oversized default ID in `tests/platform/test_knowledge_fetch.py::test_content_bounds`, after the engineering-audit parameter IDs had been fixed. Both jobs again reported the 32767-character environment-variable limit; 82 other scoped cases passed before pytest's setup/teardown errors.

That website response-size case now has a short explicit ID. A cross-platform collection hook rejects any node ID longer than 1024 UTF-16 units with an actionable message before execution, preventing Linux-only success from hiding this Windows limit. Full-suite collection verifies **all 594 IDs**, with a maximum of **251 UTF-16 units**. A synthetic 1025-unit name is rejected by the guard. All oversized source/response inputs and existing rejection assertions remain unchanged; no tests are skipped. The scoped website/ingestion regression run passes 57 tests. Native Windows success still requires the updated hosted run.
