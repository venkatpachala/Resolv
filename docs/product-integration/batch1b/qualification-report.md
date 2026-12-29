# Batch 1B qualification

The accepted remote base remains `cec8b51ff2dd55c02a81dadecf593db012b87b37`. Batch 1B is local on `feat/product-integration` for owner review. The accepted baseline reproduced 444 Python tests, ten deterministic scenarios with zero unauthorized effects, restricted-role PostgreSQL checks and all 40 Phase 4B checks. The previously published baseline had 12 successful hosted jobs. [Baseline hosted release gate](https://github.com/venkatpachala/Resolv/actions/runs/52000132444) · [Baseline product integration](https://github.com/venkatpachala/Resolv/actions/runs/52000132503) · [Baseline container CI](https://github.com/venkatpachala/Resolv/actions/runs/52000132460)

| Workstream | Status | Result |
| --- | --- | --- |
| Backend implementation | PASS | 479 Python tests on Python 3.12.16. The release gate passed 415 scoped tests and 10/10 scenarios with zero unauthorized side effects. |
| Email verification and local capture | PASS | Pending registration, expiry, resend, proof, single use and concurrent ownership. V3 recovery used a captured reset link and the canonical session lifecycle. |
| Local SMTP sink | PASS | A synthetic message reached a loopback SMTP listener. The worker recorded sink acceptance and purged its sealed payload. |
| Real email receipt | BLOCKED | Requires owner-approved sender, provider configuration and recipient. Provider doubles tested acceptance and rejection. |
| Google OIDC offline | PASS | Signed fixtures, Authlib exchange double, callback tests and restricted PostgreSQL subject/state checks. |
| Real Google consent and callback | BLOCKED | Requires an approved Resolv-owned Web application client, exact origin and test account. |
| Actual V3 Chromium | PASS | Both V3 suites passed on Linux/WSL using Chromium, including mobile verification and the merchant-to-shopper journey. |
| Restricted-role PostgreSQL | PASS | PostgreSQL 18.7 fresh install, Phase 2 and 3, Phase 4B 40/40, first-window quota accounting, OTP/outbox and Google concurrency. Accepted 004 archive upgraded to 005 after DDL rollback. Concurrent migration, replay and isolated dump/restore passed. |
| Hosted Supabase | NOT EXECUTED | Owner approval and dedicated hosted qualification target required. |
| Native Windows | BLOCKED | Native Python 3.12.12 ran, but offline setup lacked the locked Windows Torch wheel. Batch 1's hosted Windows result belongs to the baseline. |
| Linux shopper fixture | PASS | Complete shopper journey including chat, follow-up, history, resume, handoff, merchant reply and unauthorized access. |
| Container build and production-mode smoke | BLOCKED | Docker Desktop's Linux daemon was unavailable. The CI contract checks mail-disabled signup and approved internal provisioning for the synthetic legacy-login check. |
| Hosted CI | NOT EXECUTED | Workflows updated and linted locally. The owner requested review before push. |
| Dependency audits, lockfile, workflow lint and new Git range scan | PASS | Pinned Python requirements and npm browser tooling reported zero findings. Lockfile check, Actionlint and Gitleaks on the Batch 1B range passed. |
| Production readiness | BLOCKED | External delivery, Google consent, hosted database and Batch 1B CI remain open. |

## Reproduction and evidence

- `uv run --frozen pytest tests -q --disable-warnings` runs the full regression on disposable SQLite.
- `TOOLS_MODE=mock OPS_PASSWORD=test-ops-password OPS_SESSION_SECRET=test-session-secret-that-is-at-least-32-characters uv run --frozen python -m evaluation.release_gate` runs the scope and all ten scenarios. Optional HTTP and retrieval goldens were skipped in the deterministic run.
- After provisioning the dedicated local `d2c_test` instance on port 55432, run `python -m evaluation.check_postgres_phase2`, `python -m evaluation.check_postgres_phase3`, `python -m evaluation.check_postgres_batch1b` and `python -m evaluation.check_postgres_google` using the frozen environment and its disposable admin URL. These scripts use the fixture's restricted role for the assertions. Run `python -m evaluation.check_phase4b --target local --authorize-synthetic-writes --label batch1b-final` against the same fixture.
- Use the documented loopback server and `npm --prefix tests/browser-v3 test`. The auth run used Chromium with an explicit local state file. The independent shopper exercise is `uv run --frozen python -m evaluation.check_shopper_fixture`.
- `pip-audit -r requirements.txt --no-deps --disable-pip` checks the pinned requirements. The Batch 1B identity dependencies resolve to Authlib 1.10.0, httpx2 2.18.2 and joserfc 1.8.0. `npm --prefix tests/browser-v3 audit --audit-level=low` reported no browser-tooling findings. `uv lock --check` and Actionlint passed.
- Local execution evidence is under the ignored `artifacts/batch1b/` directory. Logs include `pytest-final.log`, `gate-final.log`, `npm-audit.log`, `pip-audit.log` and `gitleaks-range.log`. The final browser and fresh PostgreSQL logs are under `browser-final.6C28Nu/` and `fresh-pg.7qomLD/`.

The first scoped gate run exposed import-order ambiguity between two files named `conftest.py`. The shared helpers now live in an explicit test module. The first disposable PostgreSQL pass exposed a first-window quota race in the previous read-then-insert approach. The new atomic upsert is exercised by concurrent restricted-role requests and preserves the quota ceiling.

The historical exposed OAuth credential retains its existing documented status. The Batch 1B scan covers only new commits. Development and historical migration files were left intact. No provider credential was configured for the local tests.

[Developer setup](developer-setup.md) · [Manual owner checklist](manual-acceptance-checklist.md) · [Migration proposal](database-migration.md)

## Manual recovery follow-up

The fresh-tab reset worked. Refreshing after fragment cleanup correctly discarded the in-memory token. Reopening the complete link in that document left the form hidden because a fragment-only navigation did not rerun the reset initializer. The Chromium regression reproduced that failure before the fix and now completes the existing concurrent reset test through the recovered form. Native Windows Chrome 158.0.8127.110 also passed fresh link, clean refresh, same-tab reopening and reset submission against the WSL fixture.

The WSL helper now passes the complete link to the Windows browser launcher over stdin. Tests check fragment preservation across WSL interop, no token in the launcher command and a sanitized error on failure. The revised tree passed 481 Python tests and both Chromium journeys. [Manual retest instructions](developer-setup.md)
