"""Policy comparison endpoint."""

from __future__ import annotations

import importlib
from typing import Callable, Generator, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.rag.policy_comparator import PolicyComparisonResult, compare_policies

router = APIRouter(prefix="/api/policies", tags=["policies"])


class PolicyCompareRequest(BaseModel):
    """Request payload for comparing two indexed policy documents."""

    old_document_id: int
    new_document_id: int
    focus_topic: Optional[str] = None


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


get_db = _resolve_get_db()


@router.post("/compare", response_model=PolicyComparisonResult)
def compare_policy_documents(
    payload: PolicyCompareRequest,
    db: Session = Depends(get_db),
) -> PolicyComparisonResult:
    """Compare two indexed policies and return an AI change summary and structured diff table."""
    try:
        return compare_policies(
            db,
            old_document_id=payload.old_document_id,
            new_document_id=payload.new_document_id,
            focus_topic=payload.focus_topic,
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
