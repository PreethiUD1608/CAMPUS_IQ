"""Action plan generator producing profile-aware step-by-step checklists from policy chunks."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Literal, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

INTELLIGENCE_MODEL = os.getenv("GEMINI_INTELLIGENCE_MODEL", "gemini-2.5-flash")

EligibilityStatus = Literal["eligible", "missing_info", "not_eligible", "general"]

_ACTION_INTENT_RE = re.compile(
    r"\b(what do i need to do|how to apply|how do i apply|how do i register|checklist|"
    r"step[s]? to|procedure for|action plan|process for|steps for)\b",
    re.IGNORECASE,
)


class ActionStep(BaseModel):
    """Single ordered step in an action checklist."""

    step_number: int
    title: str
    description: str
    required_docs: list[str] = Field(default_factory=list)
    source_page: Optional[int] = None
    source_document: Optional[str] = None


class ActionPlan(BaseModel):
    """Structured Circular-to-Action checklist with profile-aware eligibility."""

    title: str
    deadline: Optional[str] = None
    responsible_office: str
    steps: list[ActionStep] = Field(default_factory=list)
    eligibility_status: EligibilityStatus = "general"
    missing_fields: list[str] = Field(default_factory=list)


def should_generate_action_plan(question: str, mode: Optional[str] = None) -> bool:
    """Return True when action_plan mode is selected or the query asks for actionable steps."""
    if mode and mode.strip().lower() == "action_plan":
        return True
    return bool(_ACTION_INTENT_RE.search(question or ""))


def _format_chunks_for_action_plan(chunks: list[dict[str, Any]]) -> str:
    return "\n\n---\n\n".join(
        f"[document={chunk.get('document_name')} | page={chunk.get('page_number')} | "
        f"effective_date={chunk.get('effective_date')}]\n{chunk.get('text', '')}"
        for chunk in chunks
    )


def generate_action_plan(
    question: str,
    chunks: list[dict[str, Any]],
    *,
    student_profile: Optional[dict[str, Any]] = None,
    client: Optional[genai.Client] = None,
    model: Optional[str] = None,
) -> ActionPlan:
    """Generate a structured, profile-aware ActionPlan JSON from retrieved policy passages."""
    if not chunks:
        raise ValueError("Cannot generate an action plan without retrieved chunks.")

    active_client = client if client is not None else genai.Client()
    active_model = model or INTELLIGENCE_MODEL
    profile_json = json.dumps(student_profile or {}, ensure_ascii=False)
    passages = _format_chunks_for_action_plan(chunks)

    prompt = (
        "Convert the retrieved college policy passages into a structured ActionPlan JSON checklist.\n"
        "Requirements:\n"
        "- title: clear actionable title.\n"
        "- deadline: explicit submission/registration deadline from the passages, or null.\n"
        "- responsible_office: the office or authority responsible (e.g., Training & Placement Cell, Academic Office).\n"
        "- steps: ordered steps (step_number starting at 1), each with title, description, required_docs, "
        "source_page (integer 1-based page from the passage), and source_document.\n"
        "- eligibility_status: evaluate against student_profile:\n"
        "  * 'eligible' if profile meets stated eligibility rules\n"
        "  * 'not_eligible' if profile clearly fails a rule (e.g., wrong semester/department)\n"
        "  * 'missing_info' if policy specifies an eligibility rule (e.g., minimum CGPA or semester) that is missing "
        "from student_profile; list those missing attribute names in missing_fields\n"
        "  * 'general' if no profile-specific eligibility criteria apply.\n\n"
        f"Student Profile: {profile_json}\n"
        f"User Question: {question}\n\n"
        f"Retrieved Passages:\n{passages}"
    )

    response = active_client.models.generate_content(
        model=active_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ActionPlan,
            temperature=0.0,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, ActionPlan):
        return parsed
    if isinstance(parsed, dict):
        return ActionPlan.model_validate(parsed)
    return ActionPlan.model_validate_json(response.text)
