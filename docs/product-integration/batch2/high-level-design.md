# Section 2 source audit and high-level design

## Baseline and source inventory

The Section 1 release on main is the authoritative starting point. Its merged support includes Phase 1 tenant controls, Phase 2 PostgreSQL/RLS and versioning, Phase 3 session and authorization boundaries, Phase 4 performance and fencing, and Batch 1/1B owner authentication. This design keeps those shared paths in the gateway. [Integration architecture](../architecture.md) · [Section 1](../section1.md) · [Batch 1B](../batch1b/qualification-report.md) · [Phase 4B](../../backend-release/phase4b-qualification.md)

| Pinned V3 source | Existing behavior | Reuse or adaptation |
| --- | --- | --- |
| `setup_brand.html`, `_wizard.html`, `_brand_fields.html` | Brand step, shared form fields, four-step navigation. Save and exit was a link. | Render persisted state and make Save and exit a real form submission. Retain field layout and branding. |
| `brand.html`, `_console.html`, `ui.js` | Brand settings, live preview and save bar. The integrated Section 1 menu disabled Brand & widget. | Enable the menu, add timezone and tone in the existing style, wire source controls to canonical values, and keep draft preview separate from persistence. |
| `home.html`, `app_routes.py` | Source home calculates non-escalated counts and a daily percentage from its own case data. Section 1 canonical `/app` redirected to the inbox. | Reuse the home layout with canonical LIVE counts and independently recorded resolution. Display the setup checklist and appropriate continuation. |
| `resolv/brand/profile.py` | Source profile normalizes website and colour and supports upload, replacement and removal through its own storage model. | Retain the UX vocabulary. Validate and persist through the canonical profile. Logo needs a separately reviewed storage design. |
| `resolv/brand/setup.py`, `draft.js` | Source setup and browser drafts carry UI state independently from accepted backend progress. | Persist the completed profile through the canonical service. Derive resume from server state. Discard abandons unsaved edits. |

## Request paths

| Interaction | Section 1 path | Section 2 path |
| --- | --- | --- |
| Default login | Owner session issued, then default console/inbox entry. | Owner session issued, then `/app` dispatches to the persisted onboarding step or V3 home. |
| Initial verification | Session and test credentials are created, then `/app/install` is the explicit reveal route. | Preserve the explicit reveal boundary. The install screen and Home navigation lead into setup. |
| Brand settings | V3 link disabled. JSON settings API available. | `GET /app/brand` renders the existing template, and `POST /app/brand` adapts a standard form into the same service as JSON settings. |
| Setup | `GET /v1/desk/setup` reports canonical progress. The existing `PUT /v1/desk/setup` in the release router records explicit Test acceptance or installation skip. | The wizard and home use the read model. A brand save changes the profile only. The existing Test and install mutation remains in its canonical route. |
| Dashboard | `GET /v1/desk/dashboard` reports LIVE-only case counts, separate TEST/legacy indicators, and canonical setup. | The V3 home shares this read projection server-side, without an internal HTTP call. |
| Widget appearance | `GET /w/{tenant}/config` reads a public projection. | Keep the endpoint and enforce a deliberately public allowlist. The existing V3 widget client consumes its shopper-facing fields when that client is served. |

The baseline’s `401 SESSION_REQUIRED` with “api key required” comes from the shared principal error when neither an owner cookie nor a suitable bearer credential resolves. The source accepts owner-cookie GET requests by deriving a tenant-scoped supervisor principal, and a supervisor bearer remains supported. Verify real status codes separately for absent, valid, expired, revoked, supervisor, and shopper/widget credentials before concluding that session-to-settings resolution failed. The HTML adapter uses the already authenticated owner session and never needs a staff key in script.

## Persistence and consistency

The baseline profile PUT merges submitted form values under `brand_settings`, but reconstructs `tenant_contract` with DTO defaults and a new policy-pack value. A partial appearance save can therefore overwrite accepted limits, tone or other contract fields. Activation, Test/skip writes and automation toggles also write the full `PlatformTenantRow.config_json` object. Preserving sibling fields during concurrent writes requires a shared serialization boundary and a current read under that lock, as well as a stale-submission check for browser forms.

Use `TenantAccountRow` for the name and `PlatformTenantRow.config_json` for the existing settings, runtime contract and setup scopes. Make the profile write and projected name update one transaction. Reuse the current tenant context and PostgreSQL RLS. The browser carries a profile revision and proof, never a tenant ID. Preserve versioned YAML for reference tenants. Existing installation and workflow controls continue to own activation and key reveal. [Persistence details](profile-persistence.md)

Dashboard labels describe the aggregation actually available. `total_live_conversations` is all-time and excludes TEST and legacy cases. `resolved_conversations` is a separate count. A case without a human handoff is insufficient evidence of a resolution. Policy coverage is unavailable where the existing read model reports it unevaluated. No new measurement should be implied in the layout.
