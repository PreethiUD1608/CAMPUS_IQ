"""Conflict detector comparing retrieved chunks across distinct campus documents."""

from __future__ import annotations

import os
from typing import Any, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

INTELLIGENCE_MODEL = os.getenv("GEMINI_INTELLIGENCE_MODEL", "gemini-2.5-flash")


class ConflictSource(BaseModel):
    """One side of a detected policy conflict."""

    document_id: int
    document_name: str
    issue_date: Optional[str] = None
    effective_date: Optional[str] = None
    supersedes_doc: Optional[str] = None
    page_number: int
    excerpt: str


class ConflictResult(BaseModel):
    """Structured conflict detection outcome."""

    detected: bool = False
    topic: Optional[str] = None
    sources: list[ConflictSource] = Field(default_factory=list)
    resolution_note: Optional[str] = None


def _format_chunks_for_conflict_check(chunks: list[dict[str, Any]]) -> str:
    sections: list[str] = []
    for chunk in chunks:
        sections.append(
            f"[doc_id={chunk.get('document_id')} | name={chunk.get('document_name')} | "
            f"page={chunk.get('page_number')} | issue_date={chunk.get('issue_date')} | "
            f"effective_date={chunk.get('effective_date')} | "
            f"supersedes_doc={chunk.get('supersedes_doc')}]\n"
            f"{chunk.get('text', '')}"
        )
    return "\n\n---\n\n".join(sections)


def detect_conflicts(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    client: Optional[genai.Client] = None,
    model: Optional[str] = None,
) -> ConflictResult:
    """Detect conflicts across chunks from distinct documents using metadata & Gemini JSON."""
    if not chunks:
        return ConflictResult(detected=False)

    distinct_doc_ids = {c.get("document_id") for c in chunks if c.get("document_id") is not None}
    if len(distinct_doc_ids) < 2:
        return ConflictResult(detected=False)

    active_client = client if client is not None else genai.Client()
    active_model = model or INTELLIGENCE_MODEL
    formatted_passages = _format_chunks_for_conflict_check(chunks)

    prompt = (
        "You are verifying whether campus policy documents contain conflicting rules, dates, or fees.\n"
        "Inspect the retrieved passages from distinct documents below.\n"
        "Rules:\n"
        "1. Set detected=true ONLY when two or more distinct documents share a topic relevant to the question "
        "but state differing dates, fees, thresholds, deadlines, or rules.\n"
        "2. Compare issue_date, effective_date, and supersedes_doc carefully.\n"
        "3. NEVER guess which document wins unless one document's supersedes_doc explicitly supersedes the other. "
        "If neither explicitly supersedes the other, explain both positions in resolution_note and advise verifying "
        "with the issuing office.\n"
        "4. If one document explicitly supersedes the other, still report the conflict if both appear in retrieved "
        "sources and note the explicit supersession in resolution_note.\n\n"
        f"Question: {question}\n\n"
        f"Retrieved Passages:\n{formatted_passages}"
    )

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ConflictResult,
            temperature=0.0,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, ConflictResult):
        return parsed
    if isinstance(parsed, dict):
        return ConflictResult.model_validate(parsed)
    return ConflictResult.model_validate_json(response.text)
