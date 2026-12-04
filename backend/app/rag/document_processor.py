"""Metadata-aware document extraction, page-bounded sentence chunking, and Gemini metadata extraction."""

from __future__ import annotations

import hashlib
import io
import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, Optional

import docx
import pymupdf
from google import genai
from google.genai import types
from pydantic import BaseModel, field_validator

DEFAULT_CHUNK_SIZE = 700
DEFAULT_CHUNK_OVERLAP = 100
MIN_EXTRACTABLE_CHARS = 50
METADATA_MODEL = os.getenv("GEMINI_METADATA_MODEL", "gemini-2.5-flash")

DocCategory = Literal["regulation", "circular", "notice", "calendar", "syllabus"]
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n{2,}")


class ScannedDocumentError(Exception):
    """Raised when a PDF contains little or no extractable text (likely scanned)."""


class UnsupportedDocumentError(ValueError):
    """Raised when an unsupported document extension is supplied."""


class DocMetadata(BaseModel):
    """Structured metadata extracted from the first two pages of a campus document."""

    doc_category: DocCategory
    issue_date: Optional[str] = None
    effective_date: Optional[str] = None
    supersedes_doc: Optional[str] = None

    @field_validator("issue_date", "effective_date", mode="before")
    @classmethod
    def _validate_iso_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned or cleaned.lower() == "null":
            return None
        if not _ISO_DATE_RE.match(cleaned):
            return None
        # Ensure it is a valid calendar date.
        date.fromisoformat(cleaned)
        return cleaned

    @field_validator("supersedes_doc", mode="before")
    @classmethod
    def _clean_supersedes(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = str(value).strip()
        if not cleaned or cleaned.lower() == "null":
            return None
        return cleaned


@dataclass(frozen=True)
class DocumentChunk:
    """A single text chunk strictly scoped to one 1-based page."""

    text: str
    page_number: int
    chunk_index: int


@dataclass(frozen=True)
class ProcessedDocument:
    """Extracted pages, chunks, hash, and metadata-ready excerpt for a document."""

    filename: str
    sha256: str
    page_count: int
    pages: dict[int, str]
    chunks: list[DocumentChunk]
    first_two_pages_text: str


def compute_sha256(file_bytes: bytes) -> str:
    """Return the hex-encoded SHA-256 digest of raw file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def _normalize_whitespace(text: str) -> str:
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    collapsed = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", collapsed).strip()


def extract_pdf_pages(file_bytes: bytes) -> dict[int, str]:
    """Extract text per 1-based page using PyMuPDF and guard against scanned PDFs."""
    pages: dict[int, str] = {}
    with pymupdf.open(stream=file_bytes, filetype="pdf") as pdf:
        for page_number, page in enumerate(pdf, start=1):
            pages[page_number] = _normalize_whitespace(page.get_text("text"))

    non_ws_chars = sum(len(re.sub(r"\s+", "", text)) for text in pages.values())
    if non_ws_chars < MIN_EXTRACTABLE_CHARS:
        raise ScannedDocumentError(
            f"PDF has only {non_ws_chars} extractable non-whitespace characters; "
            "it appears to be scanned or image-only."
        )
    return pages


def extract_docx_pages(file_bytes: bytes) -> dict[int, str]:
    """Extract paragraphs and table rows from a DOCX document as 1-based page 1."""
    document = docx.Document(io.BytesIO(file_bytes))
    parts: list[str] = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            parts.append(text)

    for table in document.tables:
        table_rows: list[str] = []
        for row in table.rows:
            cells = [re.sub(r"\s+", " ", cell.text).strip() for cell in row.cells]
            non_empty = [c for c in cells if c]
            if non_empty:
                table_rows.append(" | ".join(non_empty))
        if table_rows:
            parts.append("\n".join(table_rows))

    combined = _normalize_whitespace("\n\n".join(parts))
    return {1: combined}


def _split_long_segment(segment: str, max_len: int) -> list[str]:
    """Fallback split on word boundaries when a single sentence exceeds max_len."""
    words = segment.split()
    if not words:
        return []

    pieces: list[str] = []
    current: list[str] = []
    current_len = 0

    for word in words:
        if len(word) > max_len:
            if current:
                pieces.append(" ".join(current))
                current = []
                current_len = 0
            for idx in range(0, len(word), max_len):
                pieces.append(word[idx : idx + max_len])
            continue

        added_len = len(word) + (1 if current else 0)
        if current and current_len + added_len > max_len:
            pieces.append(" ".join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += added_len

    if current:
        pieces.append(" ".join(current))
    return pieces


def split_sentences(text: str, max_sentence_len: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    """Split text into clean sentence-like units, breaking oversized blocks on words."""
    stripped = text.strip()
    if not stripped:
        return []

    raw_parts = [part.strip() for part in _SENTENCE_SPLIT_RE.split(stripped) if part.strip()]
    sentences: list[str] = []
    for part in raw_parts:
        if len(part) <= max_sentence_len:
            sentences.append(part)
        else:
            sentences.extend(_split_long_segment(part, max_sentence_len))
    return sentences


def _select_sentence_overlap(sentences: list[str], overlap_target: int, chunk_size: int) -> list[str]:
    """Select trailing sentences from a chunk for sentence-boundary overlap."""
    if overlap_target <= 0 or not sentences:
        return []

    selected: list[str] = []
    total_len = 0
    for sentence in reversed(sentences):
        sep = 1 if selected else 0
        candidate_len = total_len + len(sentence) + sep
        if candidate_len <= overlap_target:
            selected.append(sentence)
            total_len = candidate_len
        else:
            break

    # If the final sentence alone slightly exceeds overlap_target, retain it if it leaves room to progress.
    if not selected and len(sentences[-1]) < chunk_size - 100 and len(sentences[-1]) <= overlap_target * 2:
        selected.append(sentences[-1])

    selected.reverse()
    return selected


def chunk_page_text(
    text: str,
    page_number: int,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    start_index: int = 0,
) -> list[DocumentChunk]:
    """Chunk text from a single page on sentence boundaries (~chunk_size chars, ~chunk_overlap overlap)."""
    if page_number < 1:
        raise ValueError("page_number must be 1-based (>= 1)")
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and < chunk_size")

    sentences = split_sentences(text, max_sentence_len=chunk_size)
    if not sentences:
        return []

    chunks: list[DocumentChunk] = []
    current_sentences: list[str] = []
    current_len = 0
    chunk_idx = start_index

    for sentence in sentences:
        sep = 1 if current_sentences else 0
        if current_sentences and current_len + sep + len(sentence) > chunk_size:
            chunks.append(
                DocumentChunk(
                    text=" ".join(current_sentences),
                    page_number=page_number,
                    chunk_index=chunk_idx,
                )
            )
            chunk_idx += 1

            overlap_sentences = _select_sentence_overlap(current_sentences, chunk_overlap, chunk_size)
            while overlap_sentences:
                overlap_text_len = sum(len(s) for s in overlap_sentences) + max(0, len(overlap_sentences) - 1)
                if overlap_text_len + 1 + len(sentence) <= chunk_size:
                    break
                overlap_sentences.pop(0)

            current_sentences = list(overlap_sentences)
            current_len = sum(len(s) for s in current_sentences) + max(0, len(current_sentences) - 1)
            sep = 1 if current_sentences else 0

        current_sentences.append(sentence)
        current_len += sep + len(sentence)

    if current_sentences:
        chunks.append(
            DocumentChunk(
                text=" ".join(current_sentences),
                page_number=page_number,
                chunk_index=chunk_idx,
            )
        )

    return chunks


def process_document(
    file_bytes: bytes,
    filename: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> ProcessedDocument:
    """Extract text, SHA-256 hash, and page-bounded chunks from a PDF or DOCX file."""
    if not file_bytes:
        raise ValueError("file_bytes cannot be empty")

    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        pages = extract_pdf_pages(file_bytes)
    elif ext == ".docx":
        pages = extract_docx_pages(file_bytes)
    else:
        raise UnsupportedDocumentError(f"Unsupported file extension '{ext}'. Expected .pdf or .docx.")

    sha256 = compute_sha256(file_bytes)
    chunks: list[DocumentChunk] = []
    for page_number in sorted(pages):
        page_chunks = chunk_page_text(
            pages[page_number],
            page_number=page_number,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            start_index=len(chunks),
        )
        chunks.extend(page_chunks)

    first_two = [pages[p] for p in sorted(pages)[:2] if pages[p]]
    first_two_pages_text = "\n\n".join(first_two)

    return ProcessedDocument(
        filename=filename,
        sha256=sha256,
        page_count=len(pages),
        pages=pages,
        chunks=chunks,
        first_two_pages_text=first_two_pages_text,
    )


def extract_doc_metadata(
    first_two_pages_text: str,
    client: Optional[genai.Client] = None,
    model: Optional[str] = None,
) -> DocMetadata:
    """Extract structured academic document metadata from the first two pages using Gemini JSON output."""
    if not first_two_pages_text or not first_two_pages_text.strip():
        raise ValueError("first_two_pages_text cannot be empty")

    active_client = client if client is not None else genai.Client()
    active_model = model or METADATA_MODEL

    prompt = (
        "Analyze the following excerpt from the first two pages of an academic/campus document "
        "and return structured JSON with:\n"
        "- doc_category: one of regulation | circular | notice | calendar | syllabus\n"
        "- issue_date: document issue/publication date in YYYY-MM-DD format, or null if absent\n"
        "- effective_date: date from which the document takes effect in YYYY-MM-DD format, or null if absent\n"
        "- supersedes_doc: exact title/reference of an older circular or document if explicitly superseded, else null\n\n"
        f"Document text:\n{first_two_pages_text}"
    )

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=DocMetadata,
            temperature=0.0,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, DocMetadata):
        return parsed
    if isinstance(parsed, dict):
        return DocMetadata.model_validate(parsed)
    return DocMetadata.model_validate_json(response.text)
