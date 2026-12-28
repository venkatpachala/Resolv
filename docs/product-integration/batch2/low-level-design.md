# Section 2 low-level design

The gateway remains the only application entry point. The owner-HTML path renders templates from the integrated `resolv/web/templates` directory. JSON clients keep the existing desk endpoints, with additive revision metadata. Both write paths enter the canonical profile service.

| Component | Responsibility |
| --- | --- |
| `gateway/routers/console.py` and `gateway/owner_ui.py` | Resolve the owner cookie and use safe console return paths. The default merchant entry uses persisted progress. Owner pages set no-store and render session-bound CSRF proof. |
| `gateway/routers/onboarding.py` | Render private brand and setup pages. Map submitted field names to the settings DTO. Require the viewed revision, invoke the canonical service in a tenant-bound database session and redirect only after commit. Redisplay validation or stale errors with no successful save. |
| `gateway/contracts.py` | Validate the same normalized setting values for API and HTML. Represent settings revision, explicit setup state, and the public widget projection as separate contracts. |
| `controlplane/profile.py` | Read and lock canonical settings, merge current data, preserve business-owned configuration and calculate resume state. |
| `gateway/routers/desk.py` and `gateway/routers/release.py` | Keep the owner/supervisor principal gate and existing setup mutations. Share profile, state and dashboard reads with the V3 pages. |
| `gateway/routers/widget.py` | Project committed shopper-facing configuration from the requested tenant. The route derives response fields from an allowlist with no owner-session requirement. |
| V3 templates and shared JavaScript | Render the console, wizard, form state, and private preview. Render text as text and apply CSS colour only from a validated shape. Keep logo controls unavailable. |

## Profile mutation

1. Browser middleware validates the trusted origin and native `_csrf` proof, then the owner route derives the tenant from the current persisted owner session. The API accepts the existing authorized owner/supervisor paths and expects the header proof on cookie writes.
2. The HTML adapter maps source form fields to a typed request. The DTO validates only submitted values. An HTML submission carries the exact profile revision the merchant edited.
3. One tenant-scoped transaction acquires the canonical locks, loads the current row and checks the expected revision. The transaction updates the profile and the tenant name together and persists a new profile revision.
4. Commit precedes the success redirect and owner-bound, short-lived save notification. A query flag alone does not establish a saved state. Validation and conflict responses leave stored values intact. The unsaved form can show a preview of attempted text, while the public widget keeps serving committed values.

The explicit install screen retains its existing key reveal. The setup steps for policies, Test and installation show existing status and entry points. A link into compatibility functionality does not advance the state by itself. [State transitions](onboarding-state-machine.md) · [API details](api-contracts.md)
