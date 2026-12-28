# Section 2 API and form contracts

| HTTP route | Credential and input | Response |
| --- | --- | --- |
| `GET /app` | Active owner cookie | `303` to the first unfinished setup step or `/app/home`. Missing or expired session follows the existing login path. |
| `GET /app/home` | Active owner cookie | Private V3 dashboard HTML. Uses the canonical dashboard and setup projections. |
| `GET /app/brand` | Active owner cookie | Private V3 settings HTML. `?setup=1` selects the onboarding form. The form contains the current profile revision and native session proof. |
| `POST /app/brand` | Active owner cookie, trusted browser origin and native `_csrf`. URL-encoded form with `expected_revision`. | `303` only after a committed save. The wizard’s Save and exit goes to home. Invalid input gets `422`, missing or stale form revision gets `409`, and proof/origin rejection gets `403`. The settings success notice is backed by a short-lived server-signed cookie from the committed write. No file upload is available. |
| `GET /app/setup/{step}` | Active owner cookie | Private setup HTML for policies, Test or install. Requests beyond the current prerequisite redirect to the persisted step. |
| `GET /v1/desk/settings` | Active owner cookie or authorized supervisor bearer | Existing settings JSON plus integer `revision`. An absent or rejected principal gets `401`; a widget bearer lacks the supervisor role and gets `403`. |
| `PUT /v1/desk/settings` | Same authority, JSON body, session-bound `X-CSRF-Token` and trusted origin for browser cookie writes | Partial update returns `{"ok":true,"revision":n}` after commit. Omitted fields are preserved. `expected_revision` is optional for existing API callers and checked under lock when provided. `409` reports a stale revision or immutable YAML tenant, `422` invalid fields and `400` an invalid ordering of explicit refund caps. |
| `GET /v1/desk/setup` | Active owner cookie or authorized supervisor bearer | Authoritative read model with profile, policy availability, Test acceptance, installation state, blockers and assistant activation. |
| `PUT /v1/desk/setup` | Existing desk authorization and proof rules. JSON with explicit `accept_test` or `skip_installation` | Existing canonical setup mutation in the release router, separate from profile save. Test acceptance requires a profile, active knowledge and a persisted merchant TEST interaction. A skip is recorded explicitly. |
| `GET /v1/desk/dashboard` | Active owner cookie or authorized supervisor bearer | Existing dashboard JSON, with separately labeled LIVE, TEST, handoff and resolution data where available. |
| `GET /w/{tenant}/config` | Public, no owner credential | Allowlisted committed shopper configuration or `404` for an unavailable tenant. No revision, profile form fields, account attributes, provider credentials, or private business limits. |

The source form names map as follows.

| Source field | Canonical field |
| --- | --- |
| `name` | `brand_name` |
| `website` | `website_url` |
| `colour` | `widget_accent_colour` |
| `greeting` | `widget_greeting` |
| `position` with `left` or `right` | `widget_position` with `bottom_left` or `bottom_right` |

The same validation trims text, accepts HTTPS or a valid host without a scheme and persists the canonical HTTPS URL without fetching it. Website limit is 2,048 characters. Support email is a single validated mailbox up to 254 characters, hours up to 256, timezone is a valid IANA name up to 64, tone is up to 256, brand name is 1–128, and greeting is 1–140. Accent is a six-digit hex colour, and position is limited to the two canonical values. Brand name is required for a completed profile. Website and shopper support email must also be present for a new profile to advance setup. Support hours, tone, timezone and widget appearance can use existing defaults or valid optional input.

The public response includes tenant ID, display name, the configured shopper-facing support contact, support hours, timezone, greeting, validated accent, position, and effective assistant state. It retains the existing buffered delivery and message-limit fields. `support_email` is the explicitly supplied brand contact and is distinct from the privately authenticated owner email. Public responses reflect database state after a commit. [Widget preview and browser behavior](frontend-integration.md)
