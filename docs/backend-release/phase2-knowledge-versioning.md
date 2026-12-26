# Knowledge versions and setup contracts

Stable KnowledgeDocumentRow owns title, tenant, revision, deletion state and active_version_id. KnowledgeVersionRow references the immutable snapshot identity and records document, source type, digest and creation time. Existing snapshot status supplies lifecycle: ingested/Active, superseded/Superseded, error/Failed, deleted/Deleted. Parsing remains synchronous; Uploaded/Processing are not falsely advertised as durable async states.

PDF/text still use existing chunking, normalization and SQL retrieval. register/activate in controlplane/knowledge_versions.py flush candidate content/version, then compare-and-swap the document revision and active pointer. Failed parsing records a failed PDF version and leaves old active content unchanged; validation-rejected input need not create a version. Competing stale revisions return 409; losing transactions roll back candidate rows. Restore activates prior retained valid content without rewriting it; delete deactivates and retains version bytes for evidence. Text versions also support edit/restore through the same service. Retrieval joins the tenant-scoped active document pointer; superseded/deleted versions are not searched.

New APIs (merchant auth throughout):
- GET /v1/knowledge/{document_id}/versions and /active -> VersionedDocument.
- PUT /v1/knowledge/{document_id}/text -> VersionEdit with expected_revision.
- PUT /v1/knowledge/{document_id}/pdf -> file + expected_revision multipart.
- POST /v1/knowledge/{document_id}/restore -> version_id + expected_revision.
- Existing DELETE /v1/knowledge/{snapshot_id} now deactivates its document, retaining historical bytes. This retention change is documented for Pritam; existing id/status response remains.

Initial ingestion returns additive document_id. Existing /v1/knowledge listing remains snapshot-oriented; use versions/active for lifecycle. Coverage remains not_evaluated; store import remains disabled. Missing/deleted historical bytes are not reconstructed. PDF/text source identifiers are real snapshot metadata, not fabricated document evidence.

PUT /v1/desk/setup accepts explicit merchant Test acceptance and installation skip only. It requires profile, active knowledge and a persisted TEST interaction before acceptance; stores actor/time and knowledge collection signature. Knowledge changes invalidate old acceptance. Installation skipped is never verified. Activation now requires all server prerequisites, independent of Shopify/Stripe. This stricter 409 precondition is an intentional contract change requested in Phase2; Pritam must submit setup acceptance/skip before activation. Detection remains unavailable. Existing policy-active state is reported separately from setup completeness.

Executed tests cover text replace/conflict/restore/delete/retrieval, PDF failed/successful replacement, retained history, cross-tenant version access, immutable content, persisted setup and changed-knowledge invalidation. Genuine parallel replacement and PostgreSQL restart remain unexecuted.
