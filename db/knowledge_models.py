"""Canonical derived knowledge artifacts. Source and serving authority stay separate."""
from datetime import datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger, CheckConstraint, Computed, DateTime, ForeignKeyConstraint, Index,
    Integer, JSON, String, Text, UniqueConstraint, column, text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base
from db.knowledge_types import JSONKind, SHA256Valid, SearchText, VectorLength

REVISION = "006_knowledge_infrastructure"
TABLES = ("knowledge_processing_jobs", "knowledge_index_runs", "knowledge_chunks", "knowledge_embeddings")
ERROR_CODES = ("source_invalid", "parser_failed", "chunker_failed", "embedding_failed",
               "configuration_invalid", "lease_expired", "internal_error")


def _scope_checks(prefix):
    return (
        CheckConstraint("length(id) BETWEEN 1 AND 64", name=f"ck_{prefix}_id"),
        CheckConstraint("length(tenant_id) BETWEEN 1 AND 64", name=f"ck_{prefix}_tenant"),
    )


def _source_fk(prefix):
    return ForeignKeyConstraint(
        ["tenant_id", "source_version_id"], ["knowledge_versions.tenant_id", "knowledge_versions.id"],
        name=f"fk_{prefix}_source", ondelete="RESTRICT", onupdate="RESTRICT",
    )


class KnowledgeProcessingJobRow(Base):
    __tablename__ = "knowledge_processing_jobs"
    __table_args__ = (
        *_scope_checks("kpj"), _source_fk("kpj"),
        UniqueConstraint("tenant_id", "job_type", "idempotency_key", name="uq_kpj_idempotency"),
        CheckConstraint("state IN ('queued','running','succeeded','failed','cancelled')", name="ck_kpj_state"),
        CheckConstraint("length(job_type) BETWEEN 1 AND 32 AND length(idempotency_key) BETWEEN 1 AND 128", name="ck_kpj_operation"),
        CheckConstraint("attempt_count >= 0 AND attempt_count = CAST(attempt_count AS INTEGER) AND fence_generation >= 0 AND fence_generation = CAST(fence_generation AS BIGINT)", name="ck_kpj_counters"),
        CheckConstraint("(state = 'running' AND lease_owner IS NOT NULL AND length(lease_owner) > 0 AND lease_expires_at IS NOT NULL AND fence_generation > 0 AND attempt_count > 0) OR (state <> 'running' AND lease_owner IS NULL AND lease_expires_at IS NULL)", name="ck_kpj_lease"),
        CheckConstraint("error_code IS NULL OR error_code IN " + str(ERROR_CODES), name="ck_kpj_error_code"),
        CheckConstraint("state <> 'failed' OR error_code IS NOT NULL", name="ck_kpj_failed_error"),
        Index("ix_kpj_tenant_queue", "tenant_id", "state", "available_at"),
        Index("ix_kpj_tenant_source", "tenant_id", "source_version_id"),
        {"info": {"introduced_in": REVISION}},
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    source_version_id: Mapped[str] = mapped_column(String(64))
    job_type: Mapped[str] = mapped_column(String(32))
    state: Mapped[str] = mapped_column(String(16), server_default="queued")
    idempotency_key: Mapped[str] = mapped_column(String(128))
    attempt_count: Mapped[int] = mapped_column(Integer, server_default="0")
    available_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))
    lease_owner: Mapped[Optional[str]] = mapped_column(String(64))
    lease_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    fence_generation: Mapped[int] = mapped_column(BigInteger, server_default="0")
    error_code: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"), onupdate=datetime.utcnow)


class KnowledgeIndexRunRow(Base):
    __tablename__ = "knowledge_index_runs"
    __table_args__ = (
        *_scope_checks("kir"), _source_fk("kir"),
        UniqueConstraint("tenant_id", "id", "source_version_id", name="uq_kir_source_scope"),
        UniqueConstraint("tenant_id", "id", "embedding_config_fingerprint", "embedding_dimensions", name="uq_kir_embedding_config"),
        CheckConstraint("state IN ('building','ready','failed')", name="ck_kir_state"),
        CheckConstraint("length(parser_version) > 0 AND length(chunker_version) > 0", name="ck_kir_processors"),
        CheckConstraint(SHA256Valid(column("configuration_fingerprint")), name="ck_kir_config_hash"),
        CheckConstraint("expected_chunk_count >= 0 AND expected_chunk_count = CAST(expected_chunk_count AS INTEGER) AND expected_embedded_chunk_count >= 0 AND expected_embedded_chunk_count = CAST(expected_embedded_chunk_count AS INTEGER) AND expected_embedded_chunk_count <= expected_chunk_count", name="ck_kir_counts"),
        CheckConstraint("(mode = 'sparse' AND embedding_provider IS NULL AND embedding_model IS NULL AND embedding_dimensions IS NULL AND embedding_config_fingerprint IS NULL AND expected_embedded_chunk_count = 0) OR (mode = 'hybrid' AND embedding_provider IS NOT NULL AND length(embedding_provider) > 0 AND embedding_model IS NOT NULL AND length(embedding_model) > 0 AND embedding_dimensions BETWEEN 1 AND 16000 AND embedding_dimensions = CAST(embedding_dimensions AS INTEGER) AND embedding_dimensions IS NOT NULL AND embedding_config_fingerprint IS NOT NULL AND expected_embedded_chunk_count = expected_chunk_count)", name="ck_kir_mode"),
        CheckConstraint(column("embedding_config_fingerprint").is_(None) | SHA256Valid(column("embedding_config_fingerprint")), name="ck_kir_embedding_hash"),
        CheckConstraint("(state = 'ready' AND ready_at IS NOT NULL AND expected_chunk_count > 0) OR (state <> 'ready' AND ready_at IS NULL)", name="ck_kir_readiness_metadata"),
        Index("ix_kir_tenant_source", "tenant_id", "source_version_id", "created_at"),
        {"info": {"introduced_in": REVISION}},
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    source_version_id: Mapped[str] = mapped_column(String(64))
    parser_version: Mapped[str] = mapped_column(String(64))
    chunker_version: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(16))
    embedding_provider: Mapped[Optional[str]] = mapped_column(String(128))
    embedding_model: Mapped[Optional[str]] = mapped_column(String(128))
    embedding_dimensions: Mapped[Optional[int]] = mapped_column(Integer)
    embedding_config_fingerprint: Mapped[Optional[str]] = mapped_column(String(64))
    configuration_fingerprint: Mapped[str] = mapped_column(String(64))
    expected_chunk_count: Mapped[int] = mapped_column(Integer, server_default="0")
    expected_embedded_chunk_count: Mapped[int] = mapped_column(Integer, server_default="0")
    state: Mapped[str] = mapped_column(String(16), server_default="building")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))
    ready_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class KnowledgeChunkRow(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        *_scope_checks("kch"),
        ForeignKeyConstraint(["tenant_id", "index_run_id", "source_version_id"],
            ["knowledge_index_runs.tenant_id", "knowledge_index_runs.id", "knowledge_index_runs.source_version_id"],
            name="fk_kch_index_source", ondelete="RESTRICT", onupdate="RESTRICT"),
        UniqueConstraint("tenant_id", "index_run_id", "id", name="uq_kch_embedding_parent"),
        UniqueConstraint("tenant_id", "index_run_id", "ordinal", name="uq_kch_order"),
        CheckConstraint("ordinal >= 0 AND ordinal = CAST(ordinal AS INTEGER) AND token_count >= 0 AND token_count = CAST(token_count AS INTEGER)", name="ck_kch_counters"),
        CheckConstraint("length(trim(text_content)) > 0", name="ck_kch_text"),
        CheckConstraint(SHA256Valid(column("content_sha256")), name="ck_kch_content_hash"),
        CheckConstraint("(page_start IS NULL AND page_end IS NULL) OR (page_start IS NOT NULL AND page_end IS NOT NULL AND page_start >= 1 AND page_end >= page_start AND page_start = CAST(page_start AS INTEGER) AND page_end = CAST(page_end AS INTEGER))", name="ck_kch_pages"),
        CheckConstraint("(offset_basis = 'unavailable' AND offset_start IS NULL AND offset_end IS NULL) OR (offset_basis = 'normalized_text_codepoints' AND offset_start IS NOT NULL AND offset_end IS NOT NULL AND offset_start >= 0 AND offset_end > offset_start AND offset_start = CAST(offset_start AS BIGINT) AND offset_end = CAST(offset_end AS BIGINT))", name="ck_kch_offsets"),
        CheckConstraint(JSONKind(column("section_path")) == "array", name="ck_kch_sections"),
        CheckConstraint(JSONKind(column("source_provenance")) == "object", name="ck_kch_provenance"),
        Index("ix_kch_tenant_source", "tenant_id", "source_version_id"),
        {"info": {"introduced_in": REVISION}},
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    source_version_id: Mapped[str] = mapped_column(String(64))
    index_run_id: Mapped[str] = mapped_column(String(64))
    ordinal: Mapped[int] = mapped_column(Integer)
    text_content: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str] = mapped_column(String(64))
    token_count: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[Optional[int]] = mapped_column(Integer)
    page_end: Mapped[Optional[int]] = mapped_column(Integer)
    offset_start: Mapped[Optional[int]] = mapped_column(BigInteger)
    offset_end: Mapped[Optional[int]] = mapped_column(BigInteger)
    offset_basis: Mapped[str] = mapped_column(String(32), server_default="unavailable")
    section_path: Mapped[list] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), default=list)
    source_provenance: Mapped[dict] = mapped_column(JSON().with_variant(JSONB(), "postgresql"), default=dict)
    search_vector: Mapped[str] = mapped_column(Text().with_variant(TSVECTOR(), "postgresql"),
        Computed(SearchText(column("text_content")), persisted=True))


class KnowledgeEmbeddingRow(Base):
    __tablename__ = "knowledge_embeddings"
    __table_args__ = (
        *_scope_checks("kem"),
        ForeignKeyConstraint(["tenant_id", "index_run_id", "chunk_id"],
            ["knowledge_chunks.tenant_id", "knowledge_chunks.index_run_id", "knowledge_chunks.id"],
            name="fk_kem_chunk_scope", ondelete="RESTRICT", onupdate="RESTRICT"),
        ForeignKeyConstraint(["tenant_id", "index_run_id", "model_config_fingerprint", "dimensions"],
            ["knowledge_index_runs.tenant_id", "knowledge_index_runs.id", "knowledge_index_runs.embedding_config_fingerprint", "knowledge_index_runs.embedding_dimensions"],
            name="fk_kem_run_config", ondelete="RESTRICT", onupdate="RESTRICT"),
        UniqueConstraint("tenant_id", "chunk_id", "model_config_fingerprint", name="uq_kem_chunk_model"),
        CheckConstraint("dimensions BETWEEN 1 AND 16000 AND dimensions = CAST(dimensions AS INTEGER)", name="ck_kem_dimensions"),
        CheckConstraint(SHA256Valid(column("model_config_fingerprint")), name="ck_kem_config_hash"),
        CheckConstraint(VectorLength(column("embedding")) == column("dimensions"), name="ck_kem_vector_length"),
        CheckConstraint("public.vector_norm(embedding) > 0", name="ck_kem_vector_nonzero").ddl_if(dialect="postgresql"),
        CheckConstraint(JSONKind(column("embedding")) == "array", name="ck_kem_json_array").ddl_if(dialect="sqlite"),
        Index("ix_kem_tenant_run", "tenant_id", "index_run_id"),
        {"info": {"introduced_in": REVISION}},
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64))
    index_run_id: Mapped[str] = mapped_column(String(64))
    chunk_id: Mapped[str] = mapped_column(String(64))
    model_config_fingerprint: Mapped[str] = mapped_column(String(64))
    dimensions: Mapped[int] = mapped_column(Integer)
    embedding: Mapped[list] = mapped_column(Vector().with_variant(JSON(), "sqlite"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=text("CURRENT_TIMESTAMP"))
