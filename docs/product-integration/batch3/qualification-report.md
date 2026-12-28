> Historical owner-review checkpoint `468411f`. See [current engineering audit](engineering-audit.md) for the subsequent review, fixes, reruns and authorized publication.

# Section 3 qualification and owner-review report

**Status: PARTIAL for the complete feature brief; PASS for the implemented deterministic knowledge lifecycle.** This is a local owner-review checkpoint, not production or publication approval. Source remains on `feat/product-knowledge`. No push, merge or deployment was performed.

## Verified baseline and repository state

Accepted Section 2 PR #26 is merged at `d3842136858bcac45450f13a0a3a3f02fa893e01`; its head was `fca6fad8793e5279cfa35b7cec9f04dfa3bdbcc4`, with 14 checks passed and two skipped. Worktree/index were clean before creating the Section 3 branch. The verified source tip remains `658f8bedc28ca79a9965f0dbb5ee516b90386e20`; final remote main remains `d384213`. No unrelated work was reset or copied over. Section 2 history and Pritam's branch are preserved.

Baseline reproduction: 511 Python tests passed. Final reproduction: **558 Python tests passed**, 8,776 deprecation warnings, 26.58 seconds. No test assertion or security limit was weakened to obtain these results.

The developer SQLite file retains SHA-256 `9f468844973cc94490233fd8d124b8211c3adde2fc3028134a0276a04820be7c`. Historical migrations 001–005 and database models are unchanged. The research workspace was not modified. All new database writes used disposable local fixtures. The previous PostgreSQL test database was preserved under `d2c_batch2_preserved_for_batch3` before creating an empty `d2c_test` for migration qualification.

## Implemented behavior

The canonical FastAPI application serves the preserved V3 wizard, source forms, Knowledge list, source review, policy editor and history drawer. Text, PDF and one selected public HTTPS page can become durable review drafts. Drafts do not change live retrieval or accepted Test knowledge signatures. Explicit confirmation publishes an immutable version using the draft's captured revision. Cancellation prevents publication. Editing/PDF replacement retain the active version until confirmation. Restore, deactivate and undo use canonical CAS transitions.

Repeated source submissions are deduplicated using tenant/content/source/provenance/target identity. Confirmation retry does not add versions or increment the revision again. A replay after another version/deletion is rejected. Failed indexing or a transaction fault preserves the prior active knowledge. Two editors cannot silently publish over each other.

Undo now targets the actual version active at deactivation, including after restoring an older version. A dedicated service regression and an actual Chromium exact-ID assertion cover this case. Mobile import tabs wrap within the original console layout; review/history text can wrap without horizontal overflow. Knowledge content is excluded from inherited browser sessionStorage draft restoration.

## Actual qualification results

| Workstream | Status | Executed evidence |
|---|---|---|
| Baseline/source/branch reconciliation | PASS | Merged PR/ref audit, clean initial index, dedicated local feature branch |
| Full Python regression | PASS | `artifacts/batch3/pytest-final-qualified.log`: 558 passed |
| New API/service/SSRF checks | PASS | Source inventory, distinct URL provenance, website JSON type, expired sessions, tenant denial, draft isolation and source bounds; scoped runs retained locally |
| Release gate and ten scenarios | PASS | 494 release-gate tests; final gate report; all ten deterministic scenarios; zero unauthorized side effects; external HTTP/model/retrieval goldens explicitly skipped |
| Fresh PostgreSQL migrations and base RLS | PASS | Empty disposable d2c_test; existing native PostgreSQL 18; `postgres-base.log` |
| Restricted-role Phase 2/3 regressions | PASS | `postgres-phase2.log`, `postgres-phase3.log`, `postgres-security.json` |
| Identity/Google PostgreSQL regressions | PASS | `postgres-batch1b.log`, `postgres-google-qualified.log`; offline/local only |
| Section 2 PostgreSQL regression | PASS | `postgres-batch2.log`; profile merge, stale revision, rollback and isolation |
| Section 3 PostgreSQL concurrency and consistency | PASS | `postgres-knowledge-final.json`: seven check groups, including spawned-process races, deduplication, rollback/retry, RLS denial, retrieval and Test invalidation |
| Phase 4B runtime protections | PASS | `phase4b.log`: all 40 checks passed |
| Actual Chromium regression | PASS | `browser-owner-review.log`: five tests passed; real V3 screens, synthetic isolated storage/transport/models |
| Section 3 desktop/mobile browser workflow | PASS | Text/PDF review/cancel/publication, synthetic website, stale tabs, exact undo, history, restore, foreign tenant, private URL failure, setup resume; narrow list/editor/review/error screens and keyboard focus smoke |
| Shopper fixture | PASS | `shopper.log`: activation/chat/follow-up/history/resume/handoff/reply/denials |
| Python dependency audit | PASS | `python-audit.log`: no known vulnerabilities found |
| npm dependency audit | PASS | `npm-audit.json`: zero vulnerabilities |
| Lockfile / workflow lint / JS syntax | PASS | Frozen lock check, actionlint, node syntax checks |
| Staged/new-range secret scan and hygiene | PASS | Gitleaks redacted reports, explicit staged paths, diff/large-file checks; no historical credential reintroduced |
| Published-source category inventory | PASS | Counts only active published tenant sources; PDFs/untagged sources are Other |
| Semantic topic coverage / rule extraction | NOT EXECUTED | Explicit unavailable state; no claim of semantic completeness or safe routing |
| Unanswered-question classification and curation | NOT EXECUTED | Explicit unavailable state; canonical inbox linked; separate design needed |
| Live website interoperability | NOT EXECUTED | Synthetic DNS/HTTP transport plus pinned TLS transport unit checks; no live sites fetched |
| External embeddings / real model quality | NOT EXECUTED | No paid models, Pinecone or provider calls |
| Native Windows Section 3 runtime/browser | NOT EXECUTED | Cross-platform setup documented; actual run was Linux/WSL with Linux Chromium |
| Hosted PostgreSQL / Supabase | NOT EXECUTED | No remote DDL, grants or data mutation authorized |
| Hosted CI / publication | NOT EXECUTED | Local workflows extended and linted; branch intentionally unpushed |
| Owner manual Section 3 acceptance | NOT EXECUTED | Checklist and exact startup commands provided for review |
| Production readiness | PARTIAL | Deterministic local lifecycle qualified; remaining items below prevent a production claim |

Existing full-suite warnings are reported, not suppressed as security findings. `--disable-warnings` affects presentation only; pass counts and failures remain enforced.

## Failures investigated and corrected

- New form parsing initially used an unsupported FormData context-manager protocol; corrected with an explicit closing async context manager.
- Restore's unpublished-source guard initially changed foreign-ID response behavior; ownership resolution now occurs first, retaining 404 denial.
- Standalone Knowledge imports initially inherited setup flow metadata; corrected to preserve their source flow.
- The first browser run expected login after the authentication suite's intentional source-limit exhaustion. Suite ordering now leaves that adversarial suite last; limits remain intact.
- The knowledge browser fixture omitted the required persisted brand name. Canonical onboarding correctly returned to Brand; the fixture now saves a complete profile.
- Import tabs exceeded the narrow console column. A scoped wrap rule fixes the layout without hiding overflow or removing assertions.
- Website source type was absent from the version response enum; additive website support is covered by an actual JSON contract test.
- Review found ambiguous Undo behavior after restoration of an older version. Canonical deletion metadata and UI labels now select the exact deactivated version.

Interrupted/failed logs remain local and are not presented as passing runs. An empty release-gate report from interruption was explicitly excluded. A stale postmaster PID file was preserved before recovery after verifying no corresponding PostgreSQL process/listener existed.

## Remaining scope and approval boundaries

Automatic structured extraction/conflict review is not connected because Pritam's path depends on a configured model and competing policy store. A future design must preserve exact source quotes, numeric contradictions, immutable provenance and explicit owner adjudication, with separately authorized real-model qualification. This implementation reviews complete source text instead.

Descriptive category counts are not answer coverage. Unanswered curation needs an explicit missing-knowledge classification and adjudication lifecycle; a handoff or absent citation is insufficient evidence. No misleading empty-success inbox or functioning dismissal control is exposed.

Website scope is a single public HTTPS page, without crawling, authenticated content, dynamic JS rendering or connected Shopify. Production deployment should add reviewed egress policy and parser/process isolation. PDF byte/page/text/chunk bounds do not establish a hardened parser sandbox. Large source/history pagination and draft retention/purge policy remain future operational work.

No new database schema was required. Future additional persistence, provider credentials, hosted DDL, external services or model execution must have a separate reviewed proposal and approval. Native Windows, real embedding/retrieval and live website qualification remain unexecuted. See [remaining proposals](remaining-proposals.md) for the concrete approval boundaries.

Use [developer setup](developer-setup.md) and [manual checklist](manual-acceptance-checklist.md). Review [source dispositions](functional-inventory.md), [route crosswalk](frontend-crosswalk.md), [API contracts](api-contracts.md), [executed commands](executed-commands.md), [commit inventory](commit-inventory.md) and [evidence manifest](evidence-manifest.json). Stop at owner review; no subsequent section has begun.
