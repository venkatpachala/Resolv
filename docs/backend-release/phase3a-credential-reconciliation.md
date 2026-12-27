# Phase3A credential reconciliation

Read-only audit against pinned resolv-staging. Commands: `uv run --frozen python -m evaluation.reconcile_phase3a_keys --project-ref ivoguqhmqfpjaobhardk`. Evidence: evidence/phase3a/key-audit.json and key-audit-detailed.json. No raw keys, verifier hashes or encrypted reveal payloads are included in these reports.

Initial audit:16 records,4 plaintext reveal values,12 empty; all4 plaintext values match their stored verifier hashes, remain active, and exceed the ten-minute reveal window. Detailed metadata identifies the four records as historical TEST widget keys belonging to synthetic p2b_ tenants. No real-customer credential scope was found in these records. Later runs create additional independently identified synthetic encrypted keys; counts are snapshots, not a stable total during qualification.

The old raw values remain recoverable to someone with sufficient database access, even though the application will no longer reveal them after ten minutes. Their verifier remains usable until revoked because keys currently have no automatic expiration. API access still enforces key mode, role and tenant. An expired reveal window does not revoke a key. Fresh keys use the existing Fernet vault and compare-and-swap one-time reveal; actual hosted proof is recorded separately in the security runner.

The diagnostic second audit cannot decrypt four new run-scoped encrypted reveals with the normal staging vault key. These were deliberately written by the Phase3A security fixture using a separately retained synthetic encryption key. They are not historical credential corruption; their provenance is the private run fixture and the Phase3A synthetic accounts. Do not mix fixture keys with application deployment key rotation.

## Non-destructive proposed reconciliation — NOT EXECUTED

1. Confirm the four metadata IDs/tenants against the owner-approved scope; identify any actual installation consumer before changing a key, even for a synthetic tenant.
2. Obtain separate owner approval for precisely identified rotation/revocation and removal of stale reveal material. Phase3A authorization does not grant this operation.
3. For each approved tenant/key class, issue a new encrypted one-time credential through the authorized owner service; deliver it privately to the approved consumer and confirm its tenant/role/mode. Never log it or put it in a report.
4. Coordinate cutover, rotate/revoke the old key transactionally, and verify old-key rejection and new-key positive authorization. Record only IDs/timestamps/actor, never raw values.
5. Clear stale plaintext reveal storage only after the approved rotation/cutover is verified. Preserve non-sensitive audit evidence.

No existing key was rotated, revoked or cleaned up by this reconciliation audit. Synthetic keys newly created solely for qualification have their own lifecycle and do not change the four historical records. Automatic key-expiry policy and long-lived credential retention remain owner decisions.
