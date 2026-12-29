# Section 2 low-level design

```mermaid
sequenceDiagram
  participant B as Owner browser
  participant G as FastAPI
  participant P as Profile service
  participant D as PostgreSQL
  B->>G: GET /app/brand with owner cookie
  G->>P: Read the authenticated tenant
  P->>D: Read account and profile projection
  G-->>B: HTML with revision and session proof
  B->>G: POST URL-encoded form with the same revision
  G->>G: Verify owner, origin, CSRF and single decimal revision
  G->>P: Validate and stage only editable fields
  P->>D: Lock tenant row, then profile row
  P->>D: Compare revision and stage name plus JSON
  alt Existing revision matches
    G->>D: Commit
    G-->>B: 303 and optional one-time saved notice
  else Revision stale
    G-->>B: 409 with retained form values
  end
```

The tenant parent lock serializes initial creation even before a profile row exists. A second update reads the row after acquiring the lock. SQLite uses `BEGIN IMMEDIATE` to serialize writers, while PostgreSQL uses row locks under the restricted runtime role. A profile-only write preserves the existing knowledge, setup, financial and authorization structures. Database failure rolls back the account name and configuration together. The public response is composed from committed account and profile rows.

Native styles and preview run after server render. JavaScript reads controls to paint the preview and display dirty state. It never fetches or rewrites the revision. FastAPI’s runtime OpenAPI describes the URL-encoded owner form and revision conflict status, while the JSON API keeps optional revision semantics.
