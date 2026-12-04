"""Unit tests for backend.app.rag.document_processor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.rag.document_processor import (
    DocMetadata,
    ScannedDocumentError,
    UnsupportedDocumentError,
    chunk_page_text,
    compute_sha256,
    extract_doc_metadata,
    process_document,
)

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"


def test_process_sample_circular_pdf_page_numbers_and_hash() -> None:
    pdf_path = SAMPLES_DIR / "sample_circular.pdf"
    file_bytes = pdf_path.read_bytes()

    result = process_document(file_bytes, pdf_path.name)

    assert result.filename == "sample_circular.pdf"
    assert result.sha256 == hashlib.sha256(file_bytes).hexdigest()
    assert result.sha256 == compute_sha256(file_bytes)
    assert result.page_count == 3
    assert set(result.pages.keys()) == {1, 2, 3}

    # Verify 1-based page numbers are preserved and chunks never cross page boundaries.
    page_1_chunks = [c for c in result.chunks if c.page_number == 1]
    page_2_chunks = [c for c in result.chunks if c.page_number == 2]
    page_3_chunks = [c for c in result.chunks if c.page_number == 3]

    assert len(page_1_chunks) >= 2
    assert len(page_2_chunks) >= 1
    assert len(page_3_chunks) >= 1
    assert all(c.page_number in {1, 2, 3} for c in result.chunks)
    assert [c.chunk_index for c in result.chunks] == list(range(len(result.chunks)))

    # Page 1 text must stay in page 1 chunks; page 2 / page 3 text must not leak across pages.
    assert all("PAGE TWO" not in c.text for c in page_1_chunks)
    assert all("CIRCULAR NO. ACAD/2026/42" not in c.text for c in page_2_chunks)
    assert all("PAGE THREE" not in c.text for c in page_2_chunks)
    assert "PAGE THREE" in page_3_chunks[0].text

    # first_two_pages_text includes pages 1 and 2, and excludes page 3.
    assert "CIRCULAR NO. ACAD/2026/42" in result.first_two_pages_text
    assert "PAGE TWO" in result.first_two_pages_text
    assert "PAGE THREE" not in result.first_two_pages_text


def test_chunk_page_text_sentence_boundaries_and_overlap() -> None:
    sentences = [
        f"Sentence number {i} defines an important academic rule for semester registration."
        for i in range(1, 20)
    ]
    page_text = " ".join(sentences)

    chunks = chunk_page_text(page_text, page_number=4, chunk_size=700, chunk_overlap=100)

    assert len(chunks) >= 2
    for idx, chunk in enumerate(chunks):
        assert chunk.page_number == 4
        assert len(chunk.text) <= 700
        # Every chunk ends cleanly on a sentence boundary.
        assert chunk.text.endswith(".")
        if idx > 0:
            prev_sentences = [s.strip() for s in chunks[idx - 1].text.split(".") if s.strip()]
            curr_sentences = [s.strip() for s in chunk.text.split(".") if s.strip()]
            # Trailing sentence(s) from previous chunk appear at the start of the next chunk.
            assert curr_sentences[0] == prev_sentences[-1]
            overlap_len = len(curr_sentences[0]) + 1
            assert overlap_len <= 120


def test_scanned_pdf_raises_scanned_document_error() -> None:
    scanned_bytes = (SAMPLES_DIR / "scanned_empty.pdf").read_bytes()
    with pytest.raises(ScannedDocumentError):
        process_document(scanned_bytes, "scanned_empty.pdf")


def test_process_sample_docx_extracts_paragraphs_and_tables() -> None:
    docx_path = SAMPLES_DIR / "sample_syllabus.docx"
    file_bytes = docx_path.read_bytes()

    result = process_document(file_bytes, docx_path.name)

    assert result.sha256 == hashlib.sha256(file_bytes).hexdigest()
    assert result.page_count == 1
    assert len(result.chunks) == 1
    assert result.chunks[0].page_number == 1

    extracted = result.pages[1]
    assert "Department of Computer Science - Syllabus 2026" in extracted
    assert "B.Tech Semester V students starting 2026-07-15." in extracted
    assert "CS301 | Database Management Systems | 4" in extracted
    assert "CS302 | Information Retrieval and RAG | 3" in extracted


def test_unsupported_extension_raises() -> None:
    with pytest.raises(UnsupportedDocumentError):
        process_document(b"hello world", "notes.txt")


def test_extract_doc_metadata_matches_sample_circular() -> None:
    file_bytes = (SAMPLES_DIR / "sample_circular.pdf").read_bytes()
    processed = process_document(file_bytes, "sample_circular.pdf")

    captured: dict[str, object] = {}

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            # Verify the sample circular text containing issue/effective dates and supersession is passed.
            assert "Issue Date: 2026-08-15" in contents
            assert "Effective Date: 2026-09-01" in contents
            assert "Circular No. ACAD/2025/14 on Attendance Policy" in contents
            payload = {
                "doc_category": "circular",
                "issue_date": "2026-08-15",
                "effective_date": "2026-09-01",
                "supersedes_doc": "Circular No. ACAD/2025/14 on Attendance Policy",
            }
            return SimpleNamespace(
                text=json.dumps(payload),
                parsed=DocMetadata(**payload),
            )

    fake_client = SimpleNamespace(models=FakeModels())
    metadata = extract_doc_metadata(processed.first_two_pages_text, client=fake_client)

    assert metadata.doc_category == "circular"
    assert metadata.issue_date == "2026-08-15"
    assert metadata.effective_date == "2026-09-01"
    assert metadata.supersedes_doc == "Circular No. ACAD/2025/14 on Attendance Policy"
    assert captured["config"].response_mime_type == "application/json"
    assert captured["config"].response_schema is DocMetadata


def test_doc_metadata_normalizes_null_and_invalid_dates() -> None:
    meta = DocMetadata(
        doc_category="notice",
        issue_date="null",
        effective_date="not-a-date",
        supersedes_doc="  ",
    )
    assert meta.doc_category == "notice"
    assert meta.issue_date is None
    assert meta.effective_date is None
    assert meta.supersedes_doc is None
