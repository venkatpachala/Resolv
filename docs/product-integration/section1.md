# Section 1 source release

Section 1 integrates the accepted Phase 1–4B backend with Pritam’s V3 templates in the canonical FastAPI gateway. It includes merchant authentication and account security, PostgreSQL integrity and restricted roles, shopper/merchant handoff, runtime concurrency and fencing, and the Batch 1B authentication and recovery work. Section 2 is outside this release.

## Reconciliation and publication range

The prepublication fetch found `origin/main` at `9e754c32464a63b1816df5727124034d6016ff93`, an ancestor of the integration branch. Pritam’s source ref remained at `658f8bedc28ca79a9965f0dbb5ee516b90386e20`. The previously published integration baseline was `cec8b51ff2dd55c02a81dadecf593db012b87b37`. Batch 1B ended at `e79d2652d4b935892e46f142d714ad6ef601701e`, followed by recovery fix `08e3c701b1ab1689c4ef971904822be1c7aad38c`. No conflict resolution or branch-history rewrite was needed.

[Ordered commit inventory with changed paths and test coverage](section1-commit-inventory.txt)

## Qualification

| Check | Result |
| --- | --- |
| Owner manual observations | Owner reported registration, OTP verification, account activation, login, logout, password recovery and password change passed. Earlier observations included denying unverified merchant access, rejecting a wrong OTP and displaying verified email in V3 account settings. |
| Full Python regression | 482 passed after the browser review corrections. Covers API expiry and replay, password reset/session revocation, signed Google fixtures and provider doubles, local mail capture and loopback SMTP acceptance. |
| Deterministic release gate | 417 scoped tests and all ten scenarios passed. Zero unauthorized side effects. Optional HTTP and retrieval goldens were outside this run. |
| PostgreSQL 18.7 | Fresh 001–005, 004-to-005 upgrade, restricted-role RLS, concurrent OTP, atomic rate limits, reset and Google callback concurrency passed. Phase 4B passed 40/40. |
| V3 Chromium and Linux shopper fixture | Both actual browser suites and the Linux fixture passed, covering same-document recovery and shopper chat, history, handoff and merchant reply. |
| Native Windows Chrome | Previously qualified on the same runtime source at `08e3c70` against a WSL fixture, including full-link navigation, refresh, same-tab reopen, and reset. The native Windows Python fixture is a separate hosted job. |
| Dependencies and lint | Locked Python dependency and npm audits reported zero vulnerabilities. Lockfile check and Actionlint passed. |
| Publication scan | Eight new implementation commits after `cec8b51` had no Gitleaks findings. Review of the full merge range identified two generic patterns in already published source. One is prose about synthetic outbox/provenance/knowledge tests. The other is a value assigned by a disposable PostgreSQL test runner as its local session-signing fixture. The previously exposed Grok preview credential has the documented historical status. |
| Containers and hosted CI | The local Docker Desktop daemon was unavailable. Windows Python, Docker image build, migration-first startup and hosted integration are publication checks in GitHub Actions. |

## Setup and external ownership

From the checkout, install with `uv sync --frozen`. Use the documented disposable fixture and a synthetic `@example.test` account to exercise OTP and recovery on Linux, WSL or native Windows. Use the same fixture state path in the gateway and helper terminals. [Developer setup and commands](batch1b/developer-setup.md) · [Manual sequence](batch1b/manual-acceptance-checklist.md)

- Pritam owns configuration and live qualification of the Resolv Google client, consent and signup/login. Google remains disabled until the gateway has the approved client, exact origin and feature flag. [Google OIDC setup](batch1b/google-oauth.md)
- Pritam owns the verified sender/domain, transactional provider configuration and inbox receipt checks for signup and recovery. Provider acceptance, local SMTP sink acceptance and real inbox receipt are separate outcomes. [Email delivery setup](batch1b/email-delivery.md)
- Hosted migration 005 and any runtime grant changes require separate owner approval. They use the migration role and the existing restricted application role. [Migration proposal and role requirements](batch1b/database-migration.md)
- Source release does not qualify live providers, hosted Supabase or production operation. The production CI deploy step and paid evaluations require separate opt-ins.

## Publication review corrections

Commit `fa7a20029a6e43867e49d9200e310f131b2bbefe` adds the shopper proof header to the widget template served by the canonical gateway and scopes shopper proof enforcement to shopper routes. Production-mode regression coverage verifies merchant recovery with a shopper cookie, foreign-origin rejection and missing shopper proof denial. Both V3 Chromium suites passed after these corrections.

The hosted backend run then exposed a deadline test whose 80 ms budget could expire before its blocking worker started. The test now controls the turn clock, advances it beyond the deadline after worker startup, and verifies that admission capacity remains occupied until the worker drains. It retains the 504, empty-capacity and zero-persistence assertions. The focused execution suite passed 32 tests. [Hosted failure evidence](https://github.com/venkatpachala/Resolv/actions/runs/52108203114/job/161124838888)

Hosted checks on the final publication commit must finish before merge. The production deployment opt-in remains absent. The PR contains the final hosted status and merge record. [Section 1 pull request](https://github.com/venkatpachala/Resolv/pull/25)
