"""Admin-only document upload and background indexing route."""

from __future__ import annotations

import importlib
import logging
from pathlib import Path
from typing import Any, Callable, Generator, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Header,
    HTTPException,
    UploadFile,
    status,
)
from pgvector.sqlalchemy import Vector
from pydantic import BaseModel
from sqlalchemy import ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.rag.document_processor import (
    ScannedDocumentError,
    compute_sha256,
    extract_doc_metadata,
    process_document,
)
from app.rag.embeddings import EMBEDDING_DIMENSIONS, embed_documents

logger = logging.getLogger(__name__)

MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx"}
_READ_CHUNK_BYTES = 1024 * 1024  # 1 MB

router = APIRouter(prefix="/api/documents", tags=["documents"])


class _StandaloneBase(DeclarativeBase):
    """Fallback declarative base when app.models is not present."""


class _FallbackDocument(_StandaloneBase):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="processing")
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    doc_category: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    issue_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    effective_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    supersedes_doc: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class _FallbackChunk(_StandaloneBase):
    __tablename__ = "document_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS), nullable=False)


class DocumentUploadResponse(BaseModel):
    """Response returned immediately when a document upload is queued for indexing."""

    id: int
    name: str
    sha256: str
    status: str


def _resolve_models() -> tuple[type[Any], type[Any]]:
    try:
        app_models = importlib.import_module("app.models")
        doc_cls = getattr(app_models, "Document", _FallbackDocument)
        chunk_cls = getattr(
            app_models,
            "Chunk",
            getattr(app_models, "DocumentChunk", _FallbackChunk),
        )
        return doc_cls, chunk_cls
    except ImportError:
        return _FallbackDocument, _FallbackChunk


def _resolve_get_db() -> Callable[[], Generator[Session, None, None]]:
    try:
        app_db = importlib.import_module("app.database")
        db_dep = getattr(app_db, "get_db", None)
        if callable(db_dep):
            return db_dep
    except ImportError:
        pass

    def _missing_db() -> Generator[Session, None, None]:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database session dependency (app.database.get_db) is not configured.",
        )

    return _missing_db


def _resolve_session_factory(db: Session) -> sessionmaker[Session]:
    try:
        app_db = importlib.import_module("app.database")
        session_local = getattr(app_db, "SessionLocal", None)
        if session_local is not None:
            return session_local
    except ImportError:
        pass

    bind = db.get_bind()
    return sessionmaker(autocommit=False, autoflush=False, bind=bind)


def _resolve_deadlines_module() -> Optional[Any]:
    for module_name in ("app.services.deadlines", "app.deadlines", "deadlines"):
        try:
            module = importlib.import_module(module_name)
            if callable(getattr(module, "extract_for_document", None)):
                return module
        except ImportError:
            continue
    return None


def _get_admin_dependency() -> Callable[..., Any]:
    for module_name in ("app.auth", "app.dependencies", "app.routes.auth"):
        try:
            mod = importlib.import_module(module_name)
            for attr in ("require_admin", "get_current_admin", "get_admin_user"):
                dep = getattr(mod, attr, None)
                if callable(dep):
                    return dep
        except ImportError:
            continue

    def _fallback_require_admin(
        x_user_role: Optional[str] = Header(default=None, alias="X-User-Role"),
    ) -> str:
        if x_user_role is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Admin authentication required.",
            )
        if x_user_role.strip().lower() != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin privileges required.",
            )
        return "admin"

    return _fallback_require_admin


get_db = _resolve_get_db()
require_admin = _get_admin_dependency()


async def _read_validated_upload(file: UploadFile) -> tuple[str, bytes]:
    filename = Path(file.filename or "").name
    ext = Path(filename).suffix.lower()
    if not filename or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid file type. Only .pdf and .docx files are allowed.",
        )

    chunks: list[bytes] = []
    total_bytes = 0
    while True:
        part = await file.read(_READ_CHUNK_BYTES)
        if not part:
            break
        total_bytes += len(part)
        if total_bytes > MAX_FILE_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="File exceeds maximum allowed size of 20 MB.",
            )
        chunks.append(part)

    file_bytes = b"".join(chunks)
    if not file_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    return filename, file_bytes


def _set_optional_attr(obj: Any, names: tuple[str, ...], value: Any) -> None:
    for name in names:
        if hasattr(obj, name):
            setattr(obj, name, value)
            return


def _index_document_task(
    *,
    document_id: int,
    file_bytes: bytes,
    filename: str,
    session_factory: sessionmaker[Session],
) -> None:
    """Background task that processes, embeds, indexes, and extracts deadlines."""
    doc_cls, chunk_cls = _resolve_models()
    session: Session = session_factory()

    try:
        doc = session.get(doc_cls, document_id)
        if doc is None:
            logger.error("Document id=%s not found for background indexing.", document_id)
            return

        processed = process_document(file_bytes, filename)
        metadata = extract_doc_metadata(processed.first_two_pages_text)

        chunk_texts = [chunk.text for chunk in processed.chunks]
        vectors = embed_documents(chunk_texts) if chunk_texts else []

        for chunk, vector in zip(processed.chunks, vectors):
            chunk_kwargs: dict[str, Any] = {
                "document_id": document_id,
                "page_number": chunk.page_number,
                "embedding": vector,
            }
            if hasattr(chunk_cls, "text"):
                chunk_kwargs["text"] = chunk.text
            elif hasattr(chunk_cls, "content"):
                chunk_kwargs["content"] = chunk.text
            if hasattr(chunk_cls, "chunk_index"):
                chunk_kwargs["chunk_index"] = chunk.chunk_index

            session.add(chunk_cls(**chunk_kwargs))

        _set_optional_attr(doc, ("status",), "indexed")
        _set_optional_attr(doc, ("page_count",), processed.page_count)
        _set_optional_attr(doc, ("doc_category",), metadata.doc_category)
        _set_optional_attr(doc, ("issue_date",), metadata.issue_date)
        _set_optional_attr(doc, ("effective_date",), metadata.effective_date)
        _set_optional_attr(doc, ("supersedes_doc",), metadata.supersedes_doc)
        _set_optional_attr(doc, ("error_message", "error"), None)
        session.commit()

        try:
            deadlines_mod = _resolve_deadlines_module()
            if deadlines_mod is not None:
                deadlines_mod.extract_for_document(document_id)
            else:
                logger.info(
                    "deadlines.extract_for_document not available; skipping deadline extraction for document id=%s.",
                    document_id,
                )
        except Exception as deadline_exc:  # noqa: BLE001 - deadline errors must never fail indexing
            logger.warning(
                "Deadline extraction failed for document id=%s: %s",
                document_id,
                deadline_exc,
            )

    except ScannedDocumentError as exc:
        session.rollback()
        doc = session.get(doc_cls, document_id)
        if doc is not None:
            _set_optional_attr(doc, ("status",), "failed")
            _set_optional_attr(
                doc,
                ("error_message", "error"),
                f"Scanned or image-only PDF cannot be indexed: {exc}",
            )
            session.commit()
    except Exception as exc:  # noqa: BLE001 - persist readable indexing failure
        session.rollback()
        logger.exception("Failed to index document id=%s", document_id)
        doc = session.get(doc_cls, document_id)
        if doc is not None:
            _set_optional_attr(doc, ("status",), "failed")
            _set_optional_attr(
                doc,
                ("error_message", "error"),
                f"Indexing failed: {exc}",
            )
            session.commit()
    finally:
        session.close()


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: Any = Depends(require_admin),
) -> DocumentUploadResponse:
    """Validate and queue a PDF/DOCX document for metadata-aware RAG indexing (admin only)."""
    filename, file_bytes = await _read_validated_upload(file)
    file_hash = compute_sha256(file_bytes)

    doc_cls, _ = _resolve_models()
    hash_col = getattr(doc_cls, "sha256", getattr(doc_cls, "file_hash", None))
    existing = db.execute(select(doc_cls).where(hash_col == file_hash)).scalar_one_or_none()
    if existing is not None:
        existing_name = getattr(existing, "name", getattr(existing, "filename", filename))
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate document: '{existing_name}' already exists with the same SHA-256 hash.",
        )

    doc_kwargs: dict[str, Any] = {"status": "processing"}
    if hasattr(doc_cls, "name"):
        doc_kwargs["name"] = filename
    elif hasattr(doc_cls, "filename"):
        doc_kwargs["filename"] = filename
    if hasattr(doc_cls, "sha256"):
        doc_kwargs["sha256"] = file_hash
    elif hasattr(doc_cls, "file_hash"):
        doc_kwargs["file_hash"] = file_hash

    doc = doc_cls(**doc_kwargs)
    db.add(doc)
    db.commit()
    db.refresh(doc)

    session_factory = _resolve_session_factory(db)
    background_tasks.add_task(
        _index_document_task,
        document_id=doc.id,
        file_bytes=file_bytes,
        filename=filename,
        session_factory=session_factory,
    )

    doc_name = getattr(doc, "name", getattr(doc, "filename", filename))
    return DocumentUploadResponse(
        id=doc.id,
        name=doc_name,
        sha256=file_hash,
        status=doc.status,
    )
