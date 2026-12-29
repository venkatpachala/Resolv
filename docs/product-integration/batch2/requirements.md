# Section 2 acceptance requirements

| Area | Acceptance condition |
| --- | --- |
| Entry and resume | A verified owner can enter brand setup, save and exit, sign in again, and resume at the next persisted prerequisite. A completed setup opens V3 home. A safe explicit return path is honored. |
| Profile | A completed profile has a trimmed, nonblank brand name, a valid HTTPS website with no embedded credentials, and a valid support email. A supported bare domain normalizes to HTTPS. Explicit non-HTTPS schemes are rejected. Saving a website causes no fetch or ownership verification. |
| Optional settings | Support hours and communication tone have bounded text values. Timezone accepts valid IANA names. Greeting, accent and position retain their canonical limits, defaults and allowed values. |
| Settings surface | The V3 Brand & widget menu opens the existing settings design. A merchant can edit store details, timezone, communication tone and widget settings. The form exposes progress, field errors, save outcomes and an explicit discard action. Keyboard and narrow viewport behavior are tested in a real browser. |
| Commit and resume | A successful save updates the canonical tenant profile atomically. Save and exit commits a valid profile and returns to home. Typed values in an invalid or abandoned form remain unsaved. The server derives resume from committed state after reload, login and restart. |
| Concurrent edits | Updates merge submitted fields into current state while preserving sibling configuration. Stale complete forms get a conflict and a reload path. Partial appearance changes preserve support, tone, refund policy, workflow and knowledge versions, and protections around activation. Failure leaves the committed profile intact and does not show a successful save. |
| Owner and staff authority | A current owner session or authorized supervisor credential can read canonical settings with the existing permission rules. The browser uses the owner cookie and session-bound native form proof. Anonymous, expired, revoked, shopper and widget authority cannot access private settings. Tenant identity is derived from credentials. |
| Public widget config | A separate allowlisted projection shows committed shopper-facing fields. Unsaved preview stays in the browser. Text stays text, inline colour is restricted to six-digit hex, and position is an enum. Private account details, credentials and business limits stay outside the public response. |
| Onboarding and activation | Brand, active policy availability, Test acceptance for the active knowledge revision, and install-or-skip state come from the canonical read model. A skip is shown as a skip. An incomplete profile or other missing prerequisite cannot grant activation or financial authority. |
| Installation key | Existing one-time key disclosure stays at the explicit installation boundary. Brand and home requests never consume or reveal it. |
| Logo | Keep upload, replacement and removal unavailable and explain the storage reason. Any follow-up requires owner approval and separate validation, persistence and public-serving qualification. |

Existing merchants keep the historical eligibility decision described in the persistence and state machine documents. Presentation distinguishes an older account’s activation eligibility from missing details on its Brand & widget screen. Reference tenants use their versioned YAML configuration.

Qualification covers disposable SQLite API tests, actual Chromium navigation, local restricted-role PostgreSQL transactions and isolation, the full Python suite, release gate and all ten scenarios, all Phase 4B checks, dependency and secret scans, and platform checks where available. Record blocked or unexecuted environments alongside actual outcomes. [Qualification report](qualification-report.md)

The approval boundary is a local Section 2 branch. Hosted database changes, deployment, live providers, financial execution, and implementation of subsequent batches require separate approval.
