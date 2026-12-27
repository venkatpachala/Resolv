# Batch 1 qualification and release record

The accepted foundation `750baaae877b42c556e6d539aee8d1c4a2c7080a` was published on `feat/product-integration`. All 86 Pritam V3 presentation files were accounted for at the pinned source `658f8bedc28ca79a9965f0dbb5ee516b90386e20`. The retired Node app was removed in the foundation and the gateway compatibility routes remain available. The previously acknowledged preview credential was already in published `main`; the clean new range passed secret scanning. The historical decision is recorded in the [security remediation report](../backend-release/security-remediation.md).

The foundation release gate passed the Python tests, audit and all ten scenarios. It also passed PostgreSQL, restricted-role RLS and Phase 4B fencing. The standalone product integration workflow passed Chromium, PostgreSQL and both native shopper fixtures. The first free-host run surfaced a Windows cleanup race when removing a forwarded child log and a `verify-full` failure during migration. [Foundation release gate](https://github.com/venkatpachala/Resolv/actions/runs/51995958916) · [Foundation product integration](https://github.com/venkatpachala/Resolv/actions/runs/51995958983) · [Foundation container workflow](https://github.com/venkatpachala/Resolv/actions/runs/51995959091)

The Windows runner now drains a subprocess pipe and joins its reader after shutdown. The next native Windows check passed. The free-host TLS remediation provisions a host-local trust anchor for the `db` hostname and mounts it read-only into worker, migrator, and gateway. The next container run established TLS and completed startup, then exposed the missing Phase 3 RLS policy for the free-host `d2c_app` role at signup. The migration-first deployment now installs the existing Phase 3 policy model for that specific role and narrows the write privileges on auth and migration metadata. The original 001–004 migration chain stays intact. [TLS and Windows rerun](https://github.com/venkatpachala/Resolv/actions/runs/51996990041)

| Check | Batch 1 evidence |
|---|---|
| Actual V3 Chromium | Pass. Registration, duplicate and invalid input, login and network/account rate limits, refresh, confirmation and logout, expired and revoked sessions, safe return, equal recovery screen for known/unknown emails, expired/used/invalid reset, two simultaneous submissions, password change, origin and missing-proof denial, and merchant/shopper isolation. Desktop/mobile and keyboard checks passed. |
| Encrypted recovery capture | Pass. The browser suite obtained links from the synthetic encrypted outbox. Tokens were hashed in the reset table and the outbox payload was erased on consumption. No recovery credentials are in browser evidence or the repository. |
| Native PostgreSQL | PostgreSQL 18.7 was run locally with a disposable database. Migration/RLS and restricted-role security passed including a single winner in concurrent native-form reset. Phase 4B passed all 40 checks. Hosted CI uses PostgreSQL 16. |
| Local production-mode database smoke | Pass with verified TLS, isolated PostgreSQL, separate runtime/migration roles, and lookup of the worker heartbeat. Signup, role denials, V3 landing/assets and data access passed. The hosted Docker build and migration-first startup also passed. |
| M08 OAuth and Turnstile | Explicitly disabled and absence of provider UI/network requests checked. Provider qualification requires a separate decision. |

Feature-by-feature API, actual V3 browser and PostgreSQL results are tracked in the [matrix](feature-matrix.csv). The [API contract](auth-api.md) and [local startup commands](developer-setup.md) cover the canonical form and JSON interfaces. The protected V3 account settings page keeps unqualified brand deletion and provider controls outside this batch. Compatibility inbox, knowledge and shopper flows continue to carry the accepted Phase 1–4B regressions.

## Hosted qualification

All required jobs passed on the Batch 1 implementation checkpoint `c584083d385e367b159c9902fdcb4f9bf184cd95` on 2026-12-26.

| Workflow | Result |
|---|---|
| [Release gate](https://github.com/venkatpachala/Resolv/actions/runs/51997926655) | 444 Python tests passed. The Python audit found zero known vulnerabilities. All ten deterministic scenarios passed with zero unauthorized side effects. Fresh PostgreSQL 16 migrations, restricted-role RLS/auth and all 40 Phase 4B checks passed. |
| [Product integration](https://github.com/venkatpachala/Resolv/actions/runs/51997926686) | V3 Chromium journeys, the npm audit, PostgreSQL integration, and the native Linux and Windows shopper fixtures passed. The sanitized auth evidence captured 26 mutation responses and zero uncaught page errors. |
| [Free-host CI](https://github.com/venkatpachala/Resolv/actions/runs/51997926698) | The production image built, migrations completed over verified PostgreSQL TLS, and the production-mode smoke passed using the restricted runtime role. The deployment job was skipped on the integration branch. |

A later native Windows run exposed a timing assumption in the shopper session limit test. Its requests crossed a wall-clock minute boundary, creating two buckets before the test expected a 429. The test now controls the limiter's clock and checks both rejection in the full bucket and admission in the next window. [Windows failure evidence](https://github.com/venkatpachala/Resolv/actions/runs/51999751971)

Chromium coverage includes desktop and mobile viewports and targeted keyboard checks. PostgreSQL auth qualification uses restricted-role HTTP and database checks. Test databases and recovery delivery were synthetic. Google OAuth and Turnstile remain unavailable. The review boundary is the end of Batch 1.
