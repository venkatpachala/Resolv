# Section 2 reviewed API contracts

[Field mappings and status tables](api-contracts.md) document the full forms and JSON DTOs.

| Method and route | Authority and result |
| --- | --- |
| GET `/v1/auth/session` | Active owner session. Tenant, owner role and session-bound CSRF proof. Expired/revoked is 401. |
| GET and PUT `/v1/desk/settings` | Active owner or supervisor bearer. Read includes `revision`. JSON PUT merges submitted fields, optionally checks `expected_revision`, and returns the committed revision. Browser-cookie writes require the existing proof/origin controls. |
| GET and PUT `/v1/desk/setup` | Same staff authority. GET is derived state. PUT records explicit Test acceptance or installation skip after its prerequisite checks. Conflicts return 409. |
| GET `/v1/desk/dashboard` | Same staff authority. Includes counts, quota and setup projection detailed below. |
| GET `/w/{tenant}/config` | Anonymous. Explicit shopper-facing projection with no private fields; absent tenant 404. |
| GET `/app`, `/app/home`, `/app/setup/{step}` | Owner-only. Entry redirects with 303, home renders HTML, and a future step redirects to the current prerequisite. |
| GET and POST `/app/brand` | Owner-only. GET returns the committed editable projection. POST expects URL-encoded form, native CSRF and exactly one decimal `expected_revision`. Reply is 303 after commit, 403 for origin/proof, 409 for bad or stale revision, 415 for unsupported media, or 422 for field errors. |

JSON unknown fields, malformed bodies and invalid values return a generic 422 envelope that avoids echoing submitted values. Omitted fields leave committed values alone. Native fields use the shared DTO and exclude financial caps. OpenAPI explicitly marks the native form encoding, CSRF and revision requirements and 303/409 responses.

## Dashboard semantics

| Field | Meaning |
| --- | --- |
| `total_live_conversations` | Number of tenant case rows with LIVE provenance. |
| `resolved_conversations` | LIVE cases whose case or operator record is resolved. This is a workflow state. |
| `human_handoff_conversations` | LIVE cases currently escalated or human-owned. A released case can leave this set. |
| `bot_handled_conversations` | Compatibility name for LIVE cases outside that current escalation or ownership set. It does not measure successful answers or resolution. Home labels it as conversations without an active handoff. |
| `needs_you` | Current handoff set minus resolved cases. |
| `daily_usage`, `daily_limit` | UTC-day stored request counter and configured request cap. Legacy counter provenance is unverified. |
| `remaining`, `percentage_consumed`, `warning_state` | Nonnegative cap minus usage, uncapped percentage, and normal below 80%, warning at 80–under 100%, limit reached at 100% or above. |
| `legacy_conversations_excluded`, `test_interactions` | Separate LEGACY cases and TEST interaction rows. Neither is included in LIVE counts. |
| `setup`, `policy_coverage` | Canonical setup state and explicit `not_evaluated` coverage. |

The widget returns committed display name, public support email/hours, timezone, greeting, accent, position, state, buffered delivery and message limit. A tenant pause takes priority over configured policy enablement. This API contract does not qualify the full shopper runtime.
