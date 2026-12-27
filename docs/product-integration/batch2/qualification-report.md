# Section 2 qualification

Published Section 1 merge `211076af8987524a85d7e7c414c08ff8b2927a0c` was the local baseline. Its full Python suite passed 482 tests. The Section 2 synthetic environments used disposable SQLite or loopback PostgreSQL. The Windows browser connected to the WSL fixture through localhost. No production credentials or external provider calls were used.

| Check | Evidence |
| --- | --- |
| Python regression | 505 passed. New checks cover required fields, invalid values, tenant authority, public projection, partial edit preservation, native-form proof and transaction rollback. |
| Settings authentication | An absent session produced `401 SESSION_REQUIRED`. A valid owner obtained 200 from session and settings, a scoped supervisor obtained 200 from settings, a widget bearer obtained 403, and shopper credentials did not authorize settings. Expired and revoked owner sessions returned 401. The settings detail now identifies both supported credential types. |
| Deterministic release gate | 441 scoped tests and all 10 scenarios passed. Zero unauthorized side effects. Optional HTTP and retrieval goldens remained outside the run. |
| Restricted PostgreSQL 18.7 | Phase 2 and 3, fresh migrations through 005 and Section 2 profile checks passed. Two concurrent disjoint patches both committed. Two edits of one revision produced one success and one conflict. Rollback preserved both name and settings, and a different tenant could neither read nor update the row. |
| Phase 4B | 40/40 runtime checks passed against the disposable database. |
| Actual V3 Chromium | Product, authentication and onboarding suites passed. Covered verified entry, one-time TEST key boundary, V3 Home for complete setup, Save and exit and next-step navigation, committed widget appearance, keyboard discard and mobile layout. |
| Gateway restart | With one explicitly disposable SQLite database, the saved profile, active owner session and next setup step survived an actual process restart. The next step remained correct after logout and a fresh login. |
| Native Windows Chrome | Chrome 158 passed a focused mobile-viewport flow using a verified account, native login, Save and exit, committed settings and policy resume against WSL. A full native Windows Python test run was not executed for Section 2. |
| Shopper fixture | Startup, activation, chat, follow-up, history, resume, handoff, merchant reply and unauthorized access passed. The synthetic profile has a support mailbox, so handoff records a queued notification. The fixture runs without a delivery worker. |
| Dependencies and workflow lint | Python and npm audits reported zero findings. The frozen lock check and Actionlint passed. |

Initial regression runs exposed integration expectations that still treated `/app/inbox` as the default destination or a name-only new profile as ready for Test. The accepted cases now use the V3 entry and complete synthetic contact data. The colour-only preservation test also caught an unnecessary contract ID insertion, which was removed.

The profile has no new schema migration. Logo storage, automatic installation verification, full subsequent setup screens, and provider and financial execution remain outside this release. Section 2 is local for owner review. [Manual acceptance](manual-acceptance-checklist.md) · [Developer setup](developer-setup.md)
