# Section 2 concurrency review

The reported A→4 and B→5 sequence is consistent with B having loaded the revision 4 form. The owner did not observe B’s original hidden revision. A lost update from an unchanged stale tab was not reproduced against `b305323`.

```mermaid
sequenceDiagram
  participant A as Tab A
  participant B as Tab B
  participant DB as Locked profile row
  A->>DB: Read n
  B->>DB: Read n
  Note over A,B: Each tab edits independently
  A->>DB: POST n
  DB-->>A: Commit n+1, then 303
  B->>DB: POST unchanged n
  DB-->>B: 409, row remains n+1
  B->>DB: Fresh GET
  DB-->>B: Form carries n+1
  B->>DB: POST n+1
  DB-->>B: Commit n+2, then 303
```

The integer lives in `PlatformTenantRow.config_json.profile_revision`. Historical profiles without it read as zero. The same write transaction increments it once with the merged profile and account name. The native HTML form carries it as a hidden field. V3 preview and loading JavaScript leave it alone. The form requires exactly one ASCII decimal revision before central DTO validation. Conflict responses preserve the original stale revision and keep the rejected values available for inspection.

The Chromium regression inspects the POST body and status, checks committed values and revision through the API, repeats the rejected POST and uses a fresh GET to retry. Two separate merchants’ browser contexts confirm the private settings scope. SQLite tests exercise concurrent independent clients. Two spawned PostgreSQL processes share the disposable restricted-role database and race both conflicting and identical submissions. A revision-checked race produces one winner. Disjoint partial writes without a revision both commit and merge under lock. Existing unversioned JSON clients keep that contract.

No migration is required. In PostgreSQL the parent lock serializes first creation and whole-JSON writers. In SQLite the immediate transaction serializes writes across connections. Rollback tests cover account name plus configuration. Stale or rejected updates leave both values and revision unchanged.
