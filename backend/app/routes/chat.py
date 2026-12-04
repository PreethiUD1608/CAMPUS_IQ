"""Decision-support chat endpoint with message persistence and anonymized QueryLog analytics."""

from __future__ import annotations

import importlib
import json
from datetime import datetime, timezone
from typing import Any, Callable, Generator, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.rag.qa_engine import QAResponse, answer_question

router = APIRouter(prefix="/api/chat", tags=["chat"])


class _ChatFallbackBase(DeclarativeBase):
    """Fallback declarative base when Member C's app.models is not yet present."""


class _FallbackConversation(_ChatFallbackBase):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class _FallbackMessage(_ChatFallbackBase):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_level: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    metadata_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class _FallbackQueryLog(_ChatFallbackBase):
    __tablename__ = "query_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_topic: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    was_answered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class ChatRequest(BaseModel):
    """Request body for POST /api/chat."""

    question: str = Field(..., min_length=1)
    conversation_id: Optional[int] = None
    mode: Literal["qa", "action_plan"] = "qa"
    student_profile: Optional[dict[str, Any]] = None
    document_ids: Optional[list[int]] = None
    top_k: int = Field(default=6, ge=1, le=20)


class ChatResponse(QAResponse):
    """Response body returned by POST /api/chat."""

    conversation_id: int
    message_id: int


def _resolve_chat_models() -> tuple[type[Any], type[Any], type[Any]]:
    try:
        app_models = importlib.import_module("app.models")
        conv_cls = getattr(app_models, "Conversation", _FallbackConversation)
        msg_cls = getattr(app_models, "Message", _FallbackMessage)
        qlog_cls = getattr(app_models, "QueryLog", _FallbackQueryLog)
        return conv_cls, msg_cls, qlog_cls
    except ImportError:
        return _FallbackConversation, _FallbackMessage, _FallbackQueryLog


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


def _build_record(model_cls: type[Any], **fields: Any) -> Any:
    filtered = {k: v for k, v in fields.items() if hasattr(model_cls, k)}
    return model_cls(**filtered)


get_db = _resolve_get_db()


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Answer a campus policy question, persist chat messages, and log anonymized query_topic."""
    if not payload.question.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="question cannot be empty")

    conv_cls, msg_cls, qlog_cls = _resolve_chat_models()

    if payload.conversation_id is not None:
        conversation = db.get(conv_cls, payload.conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversation id={payload.conversation_id} was not found.",
            )
    else:
        conversation = _build_record(conv_cls, title=payload.question.strip()[:120])
        db.add(conversation)
        db.flush()

    user_msg = _build_record(
        msg_cls,
        conversation_id=conversation.id,
        role="user",
        content=payload.question,
    )
    db.add(user_msg)

    qa_result = answer_question(
        db,
        payload.question,
        mode=payload.mode,
        student_profile=payload.student_profile,
        document_ids=payload.document_ids,
        top_k=payload.top_k,
    )

    serialized_meta = json.dumps(
        {
            "status": qa_result.status,
            "evidence_level": qa_result.evidence_level,
            "conflict": qa_result.conflict.model_dump(),
            "action_plan": qa_result.action_plan.model_dump() if qa_result.action_plan else None,
            "escalation": qa_result.escalation.model_dump(),
            "citations": [c.model_dump() for c in qa_result.citations],
            "followups": qa_result.followups,
        }
    )

    assistant_msg = _build_record(
        msg_cls,
        conversation_id=conversation.id,
        role="assistant",
        content=qa_result.answer,
        evidence_level=qa_result.evidence_level,
        metadata_json=serialized_meta,
    )
    db.add(assistant_msg)

    # Anonymized log for Admin Knowledge Gap Analytics (never stores PII).
    query_log = _build_record(
        qlog_cls,
        query_topic=qa_result.query_topic,
        was_answered=qa_result.was_answered,
    )
    db.add(query_log)

    db.commit()
    db.refresh(assistant_msg)

    return ChatResponse(
        conversation_id=conversation.id,
        message_id=assistant_msg.id,
        **qa_result.model_dump(),
    )
