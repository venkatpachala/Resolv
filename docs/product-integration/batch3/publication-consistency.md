# Versioning and publication consistency

Document revision is the concurrency token. A draft stores its base revision in immutable content JSON. The UI submits that token on confirmation; the service verifies it against both the draft and current document. Activation uses a conditional SQL UPDATE on tenant/document/revision. One competing publication succeeds; the other returns 409. Old snapshot supersession and the pointer update commit together.

Initial imports and confirmations take the canonical tenant-account lock. This serializes deduplication and repeated confirmation across worker processes; no process-local dictionary or thread is the source of truth. Existing direct API edits/restores still use CAS. Unrelated profile settings are not rewritten by a knowledge import.

A failed transaction after a provisional pointer update rolls back pointer, revision and status. A parser/indexing failure leaves existing active content available. SQL-backed retrieval does not require a separately updated in-memory or pickle index. Deletion clears the active pointer; undo restores an eligible published version using the current revision. Cancellation cannot be reversed through the restore endpoint.

Confirmation retries cause no extra revision increment while the same version remains active. Replaying an old confirmation after replacement/deactivation returns conflict rather than resurrecting it. Backwards-compatible DELETE still uses its historical request shape; new V3 delete requires a revision. Historical evidence is not rewritten.

Local restricted-role PostgreSQL qualification includes independent spawned-process import and publication races, rollback injection, foreign SQL read/write denial, restore/deletion retrieval checks and Test-signature invalidation. SQLite coverage is reported separately and is not PostgreSQL concurrency evidence.

Undo selects the version that was actually active at the last deactivation. Snapshot lifecycle metadata retains one current `deleted` marker per document; older deletion markers become `superseded` during the next successful deactivation. This also handles deleting after restoration of an older version. Other historical versions remain available as explicitly labeled restores. No immutable source/version content is changed. Browser qualification asserts the exact restored ID, not merely that deleted=false.
