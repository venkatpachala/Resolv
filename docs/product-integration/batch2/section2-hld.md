# Section 2 high-level design

The browser renders server-owned state and sends form edits. FastAPI resolves authority before the profile service changes data. The same service handles JSON edits and native forms. PostgreSQL serializes edits across application processes. Widget readers get an explicit public projection.

```mermaid
flowchart LR
  V3["V3 wizard and settings"] --> GW["Canonical FastAPI gateway"]
  API["Staff JSON client"] --> GW
  GW --> AUTH["Owner session or supervisor key plus browser proof"]
  AUTH --> PROFILE["Profile, setup and dashboard projections"]
  PROFILE --> DB["Tenant row, canonical JSON, cases and knowledge"]
  W["Unauthenticated widget"] --> PUBLIC["Public widget allowlist"]
  PUBLIC --> DB
```

Provider configuration and financial authority remain separate. The UI cannot set them. The public support email is an intentionally configured shopper contact distinct from the login address. A committed profile cannot demonstrate legal store ownership or widget installation.

The recommended follow-up is a V3 post-verification handoff into brand setup with a deliberate link to the existing dedicated one-time TEST credential reveal. Keep reveal out of general brand or home reads and maintain the existing credential scope, expiry and consumption. This audit preserves the current installation-first transition and its **Continue setup** link.
