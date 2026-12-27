# Profile persistence and concurrent settings saves

The canonical data model uses the existing tenant account row and tenant configuration JSON. Migration 001–005 and the PostgreSQL role and RLS contracts remain the starting schema. There is no competing profile table or draft table.

| Store | Relevant contents |
| --- | --- |
| `TenantAccountRow` | Tenant identity and committed merchant display name. |
| `PlatformTenantRow.config_json.brand_settings` | Normalized website, configured support contact and hours, timezone, saved presentation values, and the profile display fields. |
| `PlatformTenantRow.config_json.tenant_contract` | Runtime contract used by the established configuration loaders. Profile edits touch only the related explicit values. |
| `PlatformTenantRow.config_json.profile_revision` | Integer revision for the profile write path. Historical rows without the key report zero. |
| `PlatformTenantRow.config_json.profile_schema_version` | Version 2 marks a profile first saved under the new completion rule. An earlier persisted name without this marker retains historical eligibility. |
| Existing setup and knowledge state | Signature-bound Test acceptance, install skip, policy state, activation state and automation settings keep their existing authors and meanings. |

The baseline settings path merged the `brand_settings` dictionary but rebuilt the entire tenant contract using defaults. It also wrote a new policy-pack identifier on a profile-only change. The shared service instead loads the current profile under the serialization lock and uses the DTO’s submitted-field set. A colour update leaves the email, tone, spending limits, versions, connection and approval settings, activation and other sibling keys unchanged. Account name and configuration change together. Explicit cap edits retain the existing floor and pair-ordering constraints and never enable an action.

For PostgreSQL, lock the tenant account before the profile row. The parent lock covers first creation if the tenant has no profile row. A common lock order for whole-JSON writers prevents profile updates from overwriting concurrent setup, activation or automation state. Use the tenant scope and existing restricted runtime PostgreSQL role. SQLite uses an immediate transaction for its serialized write path. SQLite results cannot substantiate PostgreSQL row locks or RLS.

The HTML form sends the revision it read. A revision mismatch after obtaining the lock returns `409` and a reload path. The merchant can inspect current values before submitting again. JSON callers can also send `expected_revision`; legacy callers that omit it retain serialized merge semantics without stale-full-form detection. New fields are additive under the canonical JSON column, with no destructive data rewrite or migration step. A failed transaction rolls back both name and configuration. [Low-level flow](low-level-design.md) · [Qualification results](qualification-report.md)
