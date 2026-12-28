# Ingestion and retrieval architecture

Text, PDF and website-derived text share `create_policy_chunks`, `normalize_chunks`, durable `KnowledgeContentRow` and stable `KnowledgeDocumentRow` identities. Website text retains final source URL and source_type=website. PDF retains original bytes and digest; page/clause metadata survives normalization. Text retains original source text and its UTF-8 SHA-256. Website digest identifies derived text, not the original HTTP body; HTML bytes are not archived.

Managed retrieval joins only undeleted tenant-owned documents to their active version, matching tenant content and ingested snapshots. Drafts, failed attempts, superseded content and deleted pointers do not enter the candidate corpus. Citation metadata includes source, page/clause/chunk, snapshot and tenant. A knowledge change changes the canonical signature, invalidating Test acceptance bound to a prior signature.

Retrieval correctness tests use deterministic BM25 and synthetic policies. They prove publication filtering, provenance and tenant isolation, not semantic quality. No external embedding provider, Pinecone qualification or paid LLM evaluation is performed. Existing legacy retrieval fallback behavior is unchanged.

Coverage is explicitly a document inventory: count active published sources using owner-selected category metadata; PDFs and untagged legacy sources count as Other. This is not topic completeness, contradiction detection, retrieval recall or answer accuracy. Empty counts must not change runtime routing guarantees.

Unanswered-question curation remains deferred. A handoff or absent citation alone does not establish missing knowledge: privacy, verification, unsupported actions and provider constraints can cause the same outcome. Canonical conversation evidence is linked through the existing inbox. A future classifier/adjudication/curation lifecycle needs a separate approved design.
