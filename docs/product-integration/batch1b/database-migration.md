# Revision 005 owner identity

Revision `005_owner_identity` adds a nullable `owner_accounts.email_verified_at`, the pending-registration and OAuth-request ledgers, and the federated identity mapping. A stable provider subject selects its mapping. A unique account email and provider identity key arbitrate conflicting transactions. The new tables have forced PostgreSQL RLS. Revisions 001–004 are unchanged.

| Data | Restricted runtime operations |
| --- | --- |
| Pending registration | Exact ID scope for creation, read and consume. Updates are limited to challenge state columns. Expired rows are visible to the bounded cleanup path. |
| OAuth request | Exact state scope for creation, read and consume. Expired rows can be cleaned. |
| Federated identity | Exact provider-derived ID for creation and lookup. Authenticated owners can read their own account's link status. |
| Signup verification outbox | Existing tenant-partitioned policy with a reserved signup-mail scope. A constraint limits that scope to signup-verification mail and reserves the identifier from product tenants, keys and owners. |

## Hosted Supabase proposal

Run a backup and rehearse restore in an isolated synthetic database. Confirm the deployed migration ledger is at 004 and inventory existing grants, runtime ownership, role attributes and restricted connection mode. Provision the existing application role before migration so revision 005 can install its explicit policies. Apply the checked-in migration through the separate migration role. If provisioning order requires installing grants later, use the reviewed `install_identity_privileges` helper for the existing supported runtime role.

Verify grants and forced RLS under the real restricted role after migration. Check that direct access without scope returns no identity rows and that immutable columns reject writes. Verify signup and OAuth concurrency, owner and operations separation and rollback recovery in the hosted test database before considering rollout. The local synthetic restore confirms PostgreSQL schema portability for this revision. Hosted Supabase, managed-pooler behavior and hosted backup remain gated by owner approval.
