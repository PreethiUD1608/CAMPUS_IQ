"""Unit tests for backend.app.rag.retriever."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.rag.embeddings import EMBEDDING_DIMENSIONS
from app.rag.retriever import build_search_query, search


def test_build_search_query_uses_pgvector_cosine_distance_and_filters() -> None:
    query_vec = [0.1] * EMBEDDING_DIMENSIONS
    stmt = build_search_query(query_vec, top_k=6, document_ids=[10, 20])

    compiled = str(
        stmt.compile(
            dialect=postgresql.dialect(),
            compile_kwargs={"literal_binds": False},
        )
    )

    assert "document_chunks.embedding <=>" in compiled
    assert "1 - (document_chunks.embedding <=>" in compiled
    assert "AS similarity" in compiled
    assert "documents.id IN" in compiled
    assert "ORDER BY document_chunks.embedding <=>" in compiled
    assert "LIMIT" in compiled


def test_search_returns_expected_fields_and_similarity(monkeypatch: pytest.MonkeyPatch) -> None:
    expected_vec = [0.25] * EMBEDDING_DIMENSIONS
    monkeypatch.setattr("app.rag.retriever.embed_query", lambda q, client=None: expected_vec)

    fake_rows = [
        {
            "text": "All undergraduate students must maintain 75 percent attendance.",
            "document_id": 1,
            "document_name": "sample_circular.pdf",
            "page_number": 1,
            "issue_date": "2026-08-15",
            "effective_date": "2026-09-01",
            "supersedes_doc": "Circular No. ACAD/2025/14 on Attendance Policy",
            "similarity": 0.9123,
        },
        {
            "text": "Every student enrolled in a laboratory course must complete 80 percent of experiments.",
            "document_id": 1,
            "document_name": "sample_circular.pdf",
            "page_number": 2,
            "issue_date": "2026-08-15",
            "effective_date": "2026-09-01",
            "supersedes_doc": "Circular No. ACAD/2025/14 on Attendance Policy",
            "similarity": 0.845,
        },
    ]

    executed_stmts = []

    class FakeResult:
        def mappings(self):
            return SimpleNamespace(all=lambda: fake_rows)

    class FakeSession:
        def execute(self, stmt):
            executed_stmts.append(stmt)
            return FakeResult()

    results = search(FakeSession(), "What is the attendance rule?", top_k=6, document_ids=[1])

    assert len(executed_stmts) == 1
    assert len(results) == 2
    assert results[0] == {
        "text": "All undergraduate students must maintain 75 percent attendance.",
        "document_id": 1,
        "document_name": "sample_circular.pdf",
        "page_number": 1,
        "issue_date": "2026-08-15",
        "effective_date": "2026-09-01",
        "supersedes_doc": "Circular No. ACAD/2025/14 on Attendance Policy",
        "similarity": 0.9123,
    }
    assert results[1]["page_number"] == 2
    assert results[1]["similarity"] == 0.845


def test_search_edge_cases() -> None:
    class NeverCalledSession:
        def execute(self, stmt):
            raise AssertionError("DB should not be queried for empty document_ids")

    assert search(NeverCalledSession(), "Any rule?", document_ids=[]) == []

    with pytest.raises(ValueError):
        search(NeverCalledSession(), "   ")

    with pytest.raises(ValueError):
        search(NeverCalledSession(), "Any rule?", top_k=0)
