# Phase3A populated security recovery

PASS: targeted synthetic security export and isolated restore into d2c_phase3a_restore_d8144d49 in the existing local PostgreSQL17.12 container on127.0.0.1:55433. The old Phase2B restore database and staging source are not overwritten. A new restricted restore role is scoped to the new database; existing restore-role passwords/credentials are unchanged.

Command: `uv run --frozen python -m evaluation.recover_phase3a_security --project-ref ivoguqhmqfpjaobhardk --run-id p3a_b6e7c2a0d4af --authorize-synthetic-restore`. Evidence: evidence/phase3a/populated-security-recovery.json. The schema archive is 160763 bytes and targeted security data 24945 bytes, both owner-only and ignored. Schema export took 20.619s; restore/import took 0.83s. Hashes are recorded in the evidence, not secret values.

| Restored table | Rows |
|---|---|
| tenants | 2 |
| owner_accounts | 2 |
| security_sessions | 15 |
| password_resets | 4 |
| auth_locks | 1 |
| security_audit | 36 |
| tenant_pauses | 2 |
| delivery_outbox | 3 |

Source-owned schema objects are restored; provider-owned helpers are filtered out. Schema/ledger, exact selected counts, owner-reset relationships, FORCE RLS, missing-context pause denial and NOSUPERUSER/NOBYPASSRLS are verified. Source runtime policies are cloned for a dedicated local restricted role; privileges remain column-scoped. Append-only audit rejects restricted-role deletion and an owner-side UPDATE triggers the immutable protection. Revoked sessions and consumed tokens remain invalid.

A pending encrypted reset payload decrypts with its separately held synthetic fixture key and fails with an unrelated synthetic key. No source deployment encryption key or raw cookie/reset token is placed in the export. The fixture key is retained separately in owner-only ignored test configuration; this is a deliberate synthetic key-dependency drill, not a production key backup design.

## Required recovery release gate

An older database snapshot cannot know revocations occurring after its timestamp. Never start production using only a restored backup and old credentials. Keep APIs/workers offline, verify schema and isolation, reconcile an authoritative revocation journal or revoke all restored sessions/reset tokens, invalidate pending reset delivery, rotate deployment proof/credential keys as needed and rotate/reconcile API/provider credentials under owner authorization. Require fresh sign-in and controlled credential distribution before releasing traffic. No claim is made that restoring a backup automatically preserves later revocations.

This drill demonstrates the gate in the isolated database: an otherwise active restored owner session is valid before the gate, then all restored sessions/reset tokens are marked revoked/used and reset payloads suppressed; all captured session capabilities are denied afterward. No such revocation or key change was performed against staging's historical credentials.

Limitations: targeted Phase3 security records plus full application schema, not a full business-data or object-storage DR drill; real SMTP/providers/browser not tested; no production secrets exported; retention and backup key custody remain owner decisions.
