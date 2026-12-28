# API and native form contracts

Canonical JSON endpoints retain immediate-publication semantics for backwards compatibility. V3 review forms provide an additional explicit-publication workflow; an old API caller is not silently converted to a draft caller.

| Method/path | Input and result |
|---|---|
| GET `/v1/knowledge` | Snapshot list and uploads_open; includes lifecycle status |
| POST `/v1/knowledge` | Multipart PDF, `file`; existing immediate ingestion |
| POST `/v1/knowledge/text` | JSON title (1–128), category, text (1–100000); immediate ingestion |
| GET `/v1/knowledge/capabilities` | PDF/text/versions/restore/replacement available; store_import now true for one reviewed public policy page; semantic coverage not_evaluated |
| GET `/v1/knowledge/{document_id}/active` | Existing VersionedDocument metadata/pointer; not a raw text endpoint |
| GET `/v1/knowledge/{document_id}/versions` | Revision, active pointer and immutable version metadata |
| PUT `/v1/knowledge/{document_id}/text` | Existing JSON text contract plus expected_revision; immediate CAS publication |
| PUT `/v1/knowledge/{document_id}/pdf` | Multipart file and positive expected_revision; failed indexing leaves pointer unchanged |
| POST `/v1/knowledge/{document_id}/restore` | JSON version_id, expected_revision; unpublished/cancelled imports cannot be restored |
| DELETE `/v1/knowledge/{snapshot_id}` | Existing compatibility deactivation, unchanged request shape |
| GET `/v1/desk/setup` | Existing authoritative persisted progress |
| GET `/v1/desk/knowledge/coverage` | Owner-selected category counts of active published sources; semantic_status=not_evaluated |

New HTML forms accept URL-encoded or multipart content with a bounded Content-Length. They return 303 only after the relevant commit. All include `_csrf` and preserve canonical owner authentication. JSON caller access to new UI mutations is not provided. Body limit: PDF 8 MB plus bounded form overhead; text 100000 characters. One file and at most 20 fields are accepted.

`POST /app/knowledge/import` accepts `kind=paste|pdf|link`, optional `name`, `category=returns|refunds|shipping|cancellation|exchange|other`, optional `flow=setup`; paste uses `text`, PDF uses `file`, website uses `link`. PDF replacement also requires `document_id` and `expected_revision`. PDFs use the Other category. One selected public page is fetched, without crawling. A successful response points to the persistent review page.

`POST /app/knowledge/review/{version_id}/confirm` requires the positive `expected_revision` captured in the draft. `cancel` takes only CSRF/optional flow. Confirmation retry is idempotent only while that version is the active version. It cannot resurrect a replaced or deleted policy. Edit/delete/restore require an explicit positive revision. A stale edit returns 409; the V3 conflict page retains submitted text for copying, without persistent browser storage. JSON Accept keeps the standard error contract.

Version state adds `Draft` and `Cancelled` to existing `Active`, `Superseded`, `Failed`, `Deleted`; versioned consumers must recognize these additive states. Draft content is available only to its tenant's authenticated review/editor presentation. Status responses omit raw content. Errors: 403 CSRF/origin; 404 foreign/missing identity; 409 stale/cancelled publication; 413 body bound; 415 unsupported content type; 422 invalid/unreadable source; 429 persistent import rate limit (20/hour/tenant).

Legacy `/app/knowledge/upload`, snapshot delete/reingest/sample actions remain available. The former listing presentation is reachable at `/app/knowledge/legacy`; normal Knowledge navigation serves V3. The legacy upload read is now bounded. No JSON compatibility route or historical migration is removed.


## Engineering-audit outcome correction

No-evidence policy replies now preserve `abstained=true` through canonical graph state, buffered HTTP responses and interaction metadata. `TestTurnResult` and `BufferedChatResponse` accept the additive `disposition=abstained` value. Clients that enumerate dispositions must accept it. This does not create a human handoff or change provider/financial authority. Existing successful answer, handoff, blocked and human-owned outcomes remain unchanged.

PDF identity is determined by validated bytes rather than trusting extension or MIME. Actual PDF bytes with an advisory `.bin`/`.txt` filename can be accepted; non-PDF bytes labeled application/pdf are rejected. Filenames are normalized across slash styles, stripped of control characters and bounded. Password-protected, unreadable/image-only, empty, excessive-page/byte/text PDFs are rejected; no OCR is implemented. Website input is UTF-8/UTF-8 BOM HTML/plain text; compressed or invalid-UTF8 responses fail explicitly.
