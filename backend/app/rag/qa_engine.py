"""End-to-end RAG QA engine combining retrieval, conflict detection, action plans, and escalation."""

from __future__ import annotations

import json
import os
from typing import Any, Literal, Optional, Sequence

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .action_engine import ActionPlan, generate_action_plan, should_generate_action_plan
from .conflict_detector import ConflictResult, detect_conflicts
from .retriever import search

INTELLIGENCE_MODEL = os.getenv("GEMINI_INTELLIGENCE_MODEL", "gemini-2.5-flash")
MIN_EVIDENCE_SIMILARITY = 0.35

EvidenceLevel = Literal["strong", "partial", "conflicting", "none"]


class EvidenceCitation(BaseModel):
    """Retrieved source passage metadata returned for the Evidence Explorer."""

    document_id: int
    document_name: str
    page_number: int
    issue_date: Optional[str] = None
    effective_date: Optional[str] = None
    supersedes_doc: Optional[str] = None
    is_superseded: bool = False
    passage: str
    similarity: float


class EscalationDraft(BaseModel):
    """Structured escalation email draft when policy evidence is missing or ambiguous."""

    recommended: bool = False
    recipient_office: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None


class _GeminiQAPayload(BaseModel):
    answer: str
    evidence_level: EvidenceLevel
    query_topic: str
    was_answered: bool
    followups: list[str] = Field(default_factory=list)
    escalation: EscalationDraft = Field(default_factory=EscalationDraft)


class QAResponse(BaseModel):
    """Complete decision-support QA response."""

    answer: str
    status: Literal["answered", "not_found"]
    evidence_level: EvidenceLevel
    conflict: ConflictResult = Field(default_factory=ConflictResult)
    action_plan: Optional[ActionPlan] = None
    escalation: EscalationDraft = Field(default_factory=EscalationDraft)
    citations: list[EvidenceCitation] = Field(default_factory=list)
    followups: list[str] = Field(default_factory=list)
    query_topic: str
    was_answered: bool


def _infer_superseded_names(chunks: list[dict[str, Any]]) -> set[str]:
    superseded: set[str] = set()
    for chunk in chunks:
        ref = chunk.get("supersedes_doc")
        if ref:
            superseded.add(str(ref).strip().lower())
    return superseded


def _build_citations(chunks: list[dict[str, Any]]) -> list[EvidenceCitation]:
    superseded_refs = _infer_superseded_names(chunks)
    citations: list[EvidenceCitation] = []
    for chunk in chunks:
        doc_name = str(chunk.get("document_name", ""))
        doc_name_lower = doc_name.lower()
        is_superseded = any(
            ref in doc_name_lower or doc_name_lower in ref for ref in superseded_refs if ref
        )
        citations.append(
            EvidenceCitation(
                document_id=int(chunk["document_id"]),
                document_name=doc_name,
                page_number=int(chunk["page_number"]),
                issue_date=chunk.get("issue_date"),
                effective_date=chunk.get("effective_date"),
                supersedes_doc=chunk.get("supersedes_doc"),
                is_superseded=is_superseded,
                passage=str(chunk.get("text", "")),
                similarity=float(chunk.get("similarity", 0.0)),
            )
        )
    return citations


def _build_missing_evidence_response(
    question: str,
    student_profile: Optional[dict[str, Any]],
) -> QAResponse:
    dept = (student_profile or {}).get("department") or "Academic"
    semester = (student_profile or {}).get("semester")
    sem_note = f" (Semester {semester})" if semester else ""
    recipient = f"Office of the Head of Department ({dept})" if dept != "Academic" else "Office of Academic Affairs"

    escalation = EscalationDraft(
        recommended=True,
        recipient_office=recipient,
        subject=f"Policy Clarification Request: {question[:80]}",
        body=(
            f"Dear {recipient},\n\n"
            f"I could not find an official published circular or regulation addressing the following query"
            f"{sem_note}:\n\"{question}\"\n\n"
            "Could you please clarify the applicable rule or share the relevant circular?\n\n"
            "Thank you."
        ),
    )

    return QAResponse(
        answer=(
            "I could not find sufficient evidence in the indexed college policies or circulars to answer "
            "this question reliably. You can escalate this query to the relevant department office using the "
            "draft below."
        ),
        status="not_found",
        evidence_level="none",
        conflict=ConflictResult(detected=False),
        action_plan=None,
        escalation=escalation,
        citations=[],
        followups=[
            "Which official office issues circulars on this topic?",
            "Can an administrator upload the latest circular covering this policy?",
        ],
        query_topic="unanswered_policy_query",
        was_answered=False,
    )


def answer_question(
    db: Session,
    question: str,
    *,
    mode: str = "qa",
    student_profile: Optional[dict[str, Any]] = None,
    document_ids: Optional[Sequence[Any]] = None,
    top_k: int = 6,
    embedding_client: Optional[Any] = None,
    llm_client: Optional[genai.Client] = None,
    model: Optional[str] = None,
    document_model: Optional[type[Any]] = None,
    chunk_model: Optional[type[Any]] = None,
) -> QAResponse:
    """Run retrieval, conflict check, optional action plan, QA synthesis, and escalation."""
    if not question or not question.strip():
        raise ValueError("question cannot be empty")

    chunks = search(
        db,
        question,
        top_k=top_k,
        document_ids=document_ids,
        embedding_client=embedding_client,
        document_model=document_model,
        chunk_model=chunk_model,
    )

    max_similarity = max((float(c.get("similarity", 0.0)) for c in chunks), default=0.0)
    if not chunks or max_similarity < MIN_EVIDENCE_SIMILARITY:
        return _build_missing_evidence_response(question, student_profile)

    active_client = llm_client if llm_client is not None else genai.Client()
    active_model = model or INTELLIGENCE_MODEL

    conflict = detect_conflicts(question, chunks, client=active_client, model=active_model)
    action_plan: Optional[ActionPlan] = None
    if should_generate_action_plan(question, mode=mode):
        action_plan = generate_action_plan(
            question,
            chunks,
            student_profile=student_profile,
            client=active_client,
            model=active_model,
        )

    citations = _build_citations(chunks)
    passages_text = "\n\n---\n\n".join(
        f"[{c.document_name} | p.{c.page_number} | issue={c.issue_date} | effective={c.effective_date} | "
        f"supersedes={c.supersedes_doc} | sim={c.similarity:.3f}]\n{c.passage}"
        for c in citations
    )

    prompt = (
        "Answer the student/faculty question strictly from the retrieved campus policy passages.\n"
        "Return structured JSON with:\n"
        "- answer: clear, concise answer citing document names and page numbers\n"
        "- evidence_level: one of strong | partial | conflicting | none\n"
        "  (use 'conflicting' if conflict_detected is true; 'none' if passages do not actually answer the question)\n"
        "- query_topic: short 2-4 word snake_case or title topic without any student PII (e.g. 'internship_registration')\n"
        "- was_answered: true if the passages answer the question, false if evidence is missing\n"
        "- followups: 2 or 3 grounded follow-up questions directly answerable from the retrieved context\n"
        "- escalation: set recommended=true with recipient_office, subject, and body if evidence_level is 'none', "
        "'partial', or unresolved conflict; otherwise recommended=false.\n\n"
        f"Student Profile (do not include PII in query_topic): {json.dumps(student_profile or {}, ensure_ascii=False)}\n"
        f"Conflict Detected: {conflict.detected} (resolution_note={conflict.resolution_note})\n"
        f"Question: {question}\n\n"
        f"Retrieved Passages:\n{passages_text}"
    )

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_GeminiQAPayload,
            temperature=0.0,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, _GeminiQAPayload):
        qa_payload = parsed
    elif isinstance(parsed, dict):
        qa_payload = _GeminiQAPayload.model_validate(parsed)
    else:
        qa_payload = _GeminiQAPayload.model_validate_json(response.text)

    evidence_level: EvidenceLevel = qa_payload.evidence_level
    if conflict.detected and evidence_level != "none":
        evidence_level = "conflicting"

    status_value: Literal["answered", "not_found"] = (
        "not_found" if evidence_level == "none" or not qa_payload.was_answered else "answered"
    )
    followups = qa_payload.followups[:3]

    escalation = qa_payload.escalation
    if status_value == "not_found" and not escalation.recommended:
        escalation = _build_missing_evidence_response(question, student_profile).escalation

    return QAResponse(
        answer=qa_payload.answer,
        status=status_value,
        evidence_level=evidence_level,
        conflict=conflict,
        action_plan=action_plan,
        escalation=escalation,
        citations=citations,
        followups=followups,
        query_topic=qa_payload.query_topic.strip() or "general_policy_query",
        was_answered=status_value == "answered",
    )
