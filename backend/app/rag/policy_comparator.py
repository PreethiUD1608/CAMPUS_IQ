"""Policy comparator generating structured diff tables between two indexed documents."""

from __future__ import annotations

import os
from typing import Any, Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .retriever import _resolve_models

INTELLIGENCE_MODEL = os.getenv("GEMINI_INTELLIGENCE_MODEL", "gemini-2.5-flash")

ImpactLevel = Literal["high", "medium", "low", "unchanged"]


class PolicyDiffRow(BaseModel):
    """Single parameter comparison row between an old and new policy document."""

    parameter: str
    old_rule: str
    new_rule: str
    impact_level: ImpactLevel
    old_page: Optional[int] = None
    new_page: Optional[int] = None


class _GeminiPolicyDiffPayload(BaseModel):
    summary: str
    diff_rows: list[PolicyDiffRow] = Field(default_factory=list)


class DocumentSummaryRef(BaseModel):
    """Lightweight document reference returned alongside comparison results."""

    id: int
    name: str
    issue_date: Optional[str] = None
    effective_date: Optional[str] = None


class PolicyComparisonResult(BaseModel):
    """Full policy comparison payload for POST /api/policies/compare."""

    old_document: DocumentSummaryRef
    new_document: DocumentSummaryRef
    focus_topic: Optional[str] = None
    summary: str
    diff_rows: list[PolicyDiffRow] = Field(default_factory=list)


def _load_document_and_chunks(
    db: Session,
    document_id: int,
    *,
    doc_cls: type[Any],
    chunk_cls: type[Any],
) -> tuple[Any, list[Any]]:
    doc = db.get(doc_cls, document_id)
    if doc is None:
        raise LookupError(f"Document id={document_id} was not found.")

    order_cols = [chunk_cls.page_number]
    if hasattr(chunk_cls, "chunk_index"):
        order_cols.append(chunk_cls.chunk_index)

    chunks = (
        db.execute(
            select(chunk_cls)
            .where(chunk_cls.document_id == document_id)
            .order_by(*order_cols)
        )
        .scalars()
        .all()
    )
    if not chunks:
        doc_name = getattr(doc, "name", getattr(doc, "filename", f"id={document_id}"))
        raise ValueError(f"Document '{doc_name}' (id={document_id}) has no indexed chunks to compare.")

    return doc, list(chunks)


def _format_doc_chunks(doc_label: str, doc: Any, chunks: list[Any]) -> str:
    doc_name = getattr(doc, "name", getattr(doc, "filename", "unknown"))
    lines = [
        f"=== {doc_label}: {doc_name} (issue_date={getattr(doc, 'issue_date', None)}, "
        f"effective_date={getattr(doc, 'effective_date', None)}) ==="
    ]
    for chunk in chunks:
        text = getattr(chunk, "text", getattr(chunk, "content", ""))
        lines.append(f"[Page {chunk.page_number}] {text}")
    return "\n".join(lines)


def compare_policies(
    db: Session,
    old_document_id: int,
    new_document_id: int,
    *,
    focus_topic: Optional[str] = None,
    client: Optional[genai.Client] = None,
    model: Optional[str] = None,
    document_model: Optional[type[Any]] = None,
    chunk_model: Optional[type[Any]] = None,
) -> PolicyComparisonResult:
    """Compare two indexed policy documents and return a structured summary + diff table."""
    if old_document_id == new_document_id:
        raise ValueError("old_document_id and new_document_id must refer to different documents.")

    doc_cls, chunk_cls = _resolve_models(document_model, chunk_model)
    old_doc, old_chunks = _load_document_and_chunks(db, old_document_id, doc_cls=doc_cls, chunk_cls=chunk_cls)
    new_doc, new_chunks = _load_document_and_chunks(db, new_document_id, doc_cls=doc_cls, chunk_cls=chunk_cls)

    active_client = client if client is not None else genai.Client()
    active_model = model or INTELLIGENCE_MODEL

    old_text = _format_doc_chunks("OLD POLICY", old_doc, old_chunks)
    new_text = _format_doc_chunks("NEW POLICY", new_doc, new_chunks)
    topic_clause = f"Focus specifically on: {focus_topic}\n" if focus_topic and focus_topic.strip() else ""

    prompt = (
        "Compare the OLD POLICY and NEW POLICY documents and produce structured JSON with:\n"
        "- summary: concise executive summary of key changes\n"
        "- diff_rows: list of parameter-by-parameter comparisons with parameter, old_rule, new_rule, "
        "impact_level (high | medium | low | unchanged), old_page (1-based integer or null), and "
        "new_page (1-based integer or null).\n"
        f"{topic_clause}\n"
        f"{old_text}\n\n{new_text}"
    )

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_GeminiPolicyDiffPayload,
            temperature=0.0,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, _GeminiPolicyDiffPayload):
        payload = parsed
    elif isinstance(parsed, dict):
        payload = _GeminiPolicyDiffPayload.model_validate(parsed)
    else:
        payload = _GeminiPolicyDiffPayload.model_validate_json(response.text)

    return PolicyComparisonResult(
        old_document=DocumentSummaryRef(
            id=old_doc.id,
            name=getattr(old_doc, "name", getattr(old_doc, "filename", "")),
            issue_date=getattr(old_doc, "issue_date", None),
            effective_date=getattr(old_doc, "effective_date", None),
        ),
        new_document=DocumentSummaryRef(
            id=new_doc.id,
            name=getattr(new_doc, "name", getattr(new_doc, "filename", "")),
            issue_date=getattr(new_doc, "issue_date", None),
            effective_date=getattr(new_doc, "effective_date", None),
        ),
        focus_topic=focus_topic.strip() if focus_topic and focus_topic.strip() else None,
        summary=payload.summary,
        diff_rows=payload.diff_rows,
    )
