"""pgvector cosine-distance retriever for metadata-aware campus document chunks."""

from __future__ import annotations

from typing import Any, Optional, Sequence

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Integer, String, Text, literal_column, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .embeddings import EMBEDDING_DIMENSIONS, embed_query


class _RagBase(DeclarativeBase):
    """Standalone declarative base used when no external app.models is present."""


class Document(_RagBase):
    """Document metadata table definition compatible with pgvector retrieval."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    doc_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    issue_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    effective_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    supersedes_doc: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)


class DocumentChunkModel(_RagBase):
    """Chunk text and 768-dim pgvector embedding table definition."""

    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)


def _resolve_models(
    document_model: Optional[type[Any]] = None,
    chunk_model: Optional[type[Any]] = None,
) -> tuple[type[Any], type[Any]]:
    if document_model is not None and chunk_model is not None:
        return document_model, chunk_model

    try:
        from app import models as app_models  # type: ignore[import-not-found]

        resolved_doc = document_model or getattr(app_models, "Document", Document)
        resolved_chunk = chunk_model or getattr(
            app_models,
            "DocumentChunk",
            getattr(app_models, "Chunk", DocumentChunkModel),
        )
        return resolved_doc, resolved_chunk
    except ImportError:
        return document_model or Document, chunk_model or DocumentChunkModel


def build_search_query(
    query_embedding: list[float],
    *,
    top_k: int = 6,
    document_ids: Optional[Sequence[Any]] = None,
    document_model: Optional[type[Any]] = None,
    chunk_model: Optional[type[Any]] = None,
):
    """Build the SQLAlchemy SELECT statement ordering by pgvector cosine distance."""
    doc_cls, chunk_cls = _resolve_models(document_model, chunk_model)

    chunk_text_col = getattr(chunk_cls, "text", getattr(chunk_cls, "content", None))
    doc_name_col = getattr(doc_cls, "name", getattr(doc_cls, "filename", None))
    cosine_dist = chunk_cls.embedding.cosine_distance(query_embedding)
    similarity_expr = (literal_column("1") - cosine_dist).label("similarity")

    stmt = (
        select(
            chunk_text_col.label("text"),
            doc_cls.id.label("document_id"),
            doc_name_col.label("document_name"),
            chunk_cls.page_number.label("page_number"),
            doc_cls.issue_date.label("issue_date"),
            doc_cls.effective_date.label("effective_date"),
            doc_cls.supersedes_doc.label("supersedes_doc"),
            similarity_expr,
        )
        .join(doc_cls, chunk_cls.document_id == doc_cls.id)
        .order_by(cosine_dist)
        .limit(top_k)
    )

    if document_ids is not None:
        stmt = stmt.where(doc_cls.id.in_(list(document_ids)))

    return stmt


def search(
    db: Session,
    question: str,
    top_k: int = 6,
    document_ids: Optional[Sequence[Any]] = None,
    *,
    embedding_client: Optional[Any] = None,
    document_model: Optional[type[Any]] = None,
    chunk_model: Optional[type[Any]] = None,
) -> list[dict[str, Any]]:
    """Search pgvector chunks by cosine similarity and return chunk + document metadata."""
    if not question or not question.strip():
        raise ValueError("question cannot be empty")
    if top_k <= 0:
        raise ValueError("top_k must be positive")
    if document_ids is not None and len(document_ids) == 0:
        return []

    query_embedding = embed_query(question, client=embedding_client)
    stmt = build_search_query(
        query_embedding,
        top_k=top_k,
        document_ids=document_ids,
        document_model=document_model,
        chunk_model=chunk_model,
    )

    rows = db.execute(stmt).mappings().all()
    return [
        {
            "text": row["text"],
            "document_id": row["document_id"],
            "document_name": row["document_name"],
            "page_number": row["page_number"],
            "issue_date": row["issue_date"],
            "effective_date": row["effective_date"],
            "supersedes_doc": row["supersedes_doc"],
            "similarity": float(row["similarity"]),
        }
        for row in rows
    ]
