# Low-level design

- `controlplane/knowledge.py`: existing parser/chunker/normalizer and SQL persistence; optional `draft=True` stores content with no activation. Text source retains original text for review; PDF review uses extracted normalized chunks. Paid PDF embedding is skipped for review drafts. New PDF filenames are bounded; extracted text, pages, bytes and chunk counts are bounded.
- `controlplane/knowledge_review.py`: tenant-scoped review, cancellation, confirmation, inventory, policy read and descriptive source-category counts. It uses canonical document/version services and SessionLocal, not a second store.
- `controlplane/knowledge_versions.py`: existing CAS pointer transitions. Restore rejects unpublished/cancelled sources and validates document ownership before returning errors.
- `controlplane/knowledge_fetch.py`: HTTPS-only, per-hop public DNS validation, pinned socket, original hostname TLS verification, three redirects, 1 MB body, 100000 readable characters and aggregate time budget. A deadline timer closes the network socket; four bounded resolver slots limit stalled DNS. HTML active elements are removed and text is escaped on presentation.
- `gateway/routers/knowledge_ui.py`: bounded forms and upload read; threadpool execution for blocking parsing/network/database work; authenticated rendering; 303 after commit; actionable 409 form response.
- `rag/managed.py`: unchanged SQL join of active document pointers, ingested snapshots and tenant-scoped chunks. No filesystem index is activated separately.

Idempotency identity includes tenant, content SHA-256, title, source type, source URL, category and target document/revision. Tenant-row locking serializes identical draft imports across processes. Existing active sources can satisfy a repeated submission. Different URLs are not collapsed merely because their text matches. A replacement uses the revision captured when its draft was prepared, rather than trusting a newer revision supplied at confirmation.

Original source content and normalized chunks remain immutable after insertion. Confirmation changes only lifecycle metadata and the active pointer. Cancelled drafts are retained and cannot be restored as published history. There is no automatic garbage collection; a retention proposal requires owner review.
