"""Unit tests for B3 upload route and B4/B5 intelligence modules, chat, policies, and main.py."""

from __future__ import annotations

import io
import json
import pathlib
import sys
import types
from types import SimpleNamespace

import pytest
from fastapi import BackgroundTasks, HTTPException
from pgvector.sqlalchemy import Vector
from sqlalchemy import create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import main
from app.rag.action_engine import ActionPlan, ActionStep, generate_action_plan, should_generate_action_plan
from app.rag.conflict_detector import ConflictResult, ConflictSource, detect_conflicts
from app.rag.document_processor import DocMetadata
from app.rag.policy_comparator import PolicyDiffRow, _GeminiPolicyDiffPayload, compare_policies
from app.rag.qa_engine import EscalationDraft, _GeminiQAPayload, answer_question
from app.routes import chat as chat_route
from app.routes import documents as docs_route
from app.routes import policies as policies_route

SAMPLES_DIR = pathlib.Path(__file__).resolve().parent / "samples"


@compiles(Vector, "sqlite")
def _compile_vector_sqlite(type_, compiler, **kw):
    return "TEXT"


_orig_bind = Vector.bind_processor


def _sqlite_bind_processor(self, dialect):
    if dialect.name == "sqlite":
        return lambda v: str(v) if v is not None else None
    return _orig_bind(self, dialect)


Vector.bind_processor = _sqlite_bind_processor


class _FakeUploadFile:
    def __init__(self, filename: str, data: bytes):
        self.filename = filename
        self._buf = io.BytesIO(data)

    async def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)


def _run_coro(coro):
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value


def _make_sqlite_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    docs_route._StandaloneBase.metadata.create_all(bind=engine)
    chat_route._ChatFallbackBase.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


def test_main_registers_documents_chat_and_policies_routes() -> None:
    schema = main.app.openapi()
    paths = schema["paths"]
    assert "/api/documents" in paths and "post" in paths["/api/documents"]
    assert "/api/chat" in paths and "post" in paths["/api/chat"]
    assert "/api/policies/compare" in paths and "post" in paths["/api/policies/compare"]


def test_upload_document_pipeline_and_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    session_factory = _make_sqlite_session_factory()

    fake_deadlines = types.ModuleType("app.deadlines")
    deadline_calls: list[int] = []

    def _extract_for_document(doc_id: int) -> None:
        deadline_calls.append(doc_id)
        raise RuntimeError("Simulated deadline parser error")

    fake_deadlines.extract_for_document = _extract_for_document
    monkeypatch.setitem(sys.modules, "app.deadlines", fake_deadlines)

    monkeypatch.setattr(
        docs_route,
        "extract_doc_metadata",
        lambda _text: DocMetadata(
            doc_category="circular",
            issue_date="2026-08-15",
            effective_date="2026-09-01",
            supersedes_doc="Circular No. ACAD/2025/14 on Attendance Policy",
        ),
    )
    monkeypatch.setattr(docs_route, "embed_documents", lambda chunks: [[0.01] * 768 for _ in chunks])

    with pytest.raises(HTTPException) as unauth_exc:
        docs_route.require_admin(x_user_role=None)
    assert unauth_exc.value.status_code == 401

    with pytest.raises(HTTPException) as forbid_exc:
        docs_route.require_admin(x_user_role="student")
    assert forbid_exc.value.status_code == 403
    assert docs_route.require_admin(x_user_role="admin") == "admin"

    sample_pdf = (SAMPLES_DIR / "sample_circular.pdf").read_bytes()

    with session_factory() as db:
        with pytest.raises(HTTPException) as bad_ext:
            _run_coro(
                docs_route.upload_document(
                    background_tasks=BackgroundTasks(),
                    file=_FakeUploadFile("notes.txt", b"hello"),
                    db=db,
                    _="admin",
                )
            )
        assert bad_ext.value.status_code == 400

        oversized = b"x" * (20 * 1024 * 1024 + 1)
        with pytest.raises(HTTPException) as too_big:
            _run_coro(
                docs_route.upload_document(
                    background_tasks=BackgroundTasks(),
                    file=_FakeUploadFile("big.pdf", oversized),
                    db=db,
                    _="admin",
                )
            )
        assert too_big.value.status_code == 413

        bg = BackgroundTasks()
        resp = _run_coro(
            docs_route.upload_document(
                background_tasks=bg,
                file=_FakeUploadFile("sample_circular.pdf", sample_pdf),
                db=db,
                _="admin",
            )
        )
        assert resp.status == "processing"
        assert len(bg.tasks) == 1
        bg.tasks[0].func(*bg.tasks[0].args, **bg.tasks[0].kwargs)

        with pytest.raises(HTTPException) as dup_exc:
            _run_coro(
                docs_route.upload_document(
                    background_tasks=BackgroundTasks(),
                    file=_FakeUploadFile("dup.pdf", sample_pdf),
                    db=db,
                    _="admin",
                )
            )
        assert dup_exc.value.status_code == 409

        scanned_pdf = (SAMPLES_DIR / "scanned_empty.pdf").read_bytes()
        bg_scan = BackgroundTasks()
        scan_resp = _run_coro(
            docs_route.upload_document(
                background_tasks=bg_scan,
                file=_FakeUploadFile("scanned_empty.pdf", scanned_pdf),
                db=db,
                _="admin",
            )
        )
        bg_scan.tasks[0].func(*bg_scan.tasks[0].args, **bg_scan.tasks[0].kwargs)

    with session_factory() as s:
        doc = s.get(docs_route._FallbackDocument, resp.id)
        chunks = s.query(docs_route._FallbackChunk).filter_by(document_id=resp.id).all()
        assert doc.status == "indexed"
        assert doc.page_count == 3
        assert doc.doc_category == "circular"
        assert doc.issue_date == "2026-08-15"
        assert doc.effective_date == "2026-09-01"
        assert doc.supersedes_doc == "Circular No. ACAD/2025/14 on Attendance Policy"
        assert len(chunks) == 4
        assert deadline_calls == [resp.id]

        sdoc = s.get(docs_route._FallbackDocument, scan_resp.id)
        assert sdoc.status == "failed"
        assert "Scanned or image-only PDF" in sdoc.error_message


def test_conflict_detector_flags_conflicting_exam_dates_without_guessing() -> None:
    chunks = [
        {
            "document_id": 10,
            "document_name": "Exam_Schedule_Notice_A.pdf",
            "page_number": 1,
            "issue_date": "2026-10-01",
            "effective_date": "2026-10-01",
            "supersedes_doc": None,
            "text": "End-semester Theory Examinations commence on 2026-11-18.",
        },
        {
            "document_id": 11,
            "document_name": "Department_Exam_Memo_B.pdf",
            "page_number": 2,
            "issue_date": "2026-10-05",
            "effective_date": "2026-10-05",
            "supersedes_doc": None,
            "text": "End-semester Theory Examinations commence on 2026-11-25.",
        },
    ]

    expected = ConflictResult(
        detected=True,
        topic="End-semester examination start date",
        sources=[
            ConflictSource(
                document_id=10,
                document_name="Exam_Schedule_Notice_A.pdf",
                issue_date="2026-10-01",
                effective_date="2026-10-01",
                supersedes_doc=None,
                page_number=1,
                excerpt="commence on 2026-11-18",
            ),
            ConflictSource(
                document_id=11,
                document_name="Department_Exam_Memo_B.pdf",
                issue_date="2026-10-05",
                effective_date="2026-10-05",
                supersedes_doc=None,
                page_number=2,
                excerpt="commence on 2026-11-25",
            ),
        ],
        resolution_note=(
            "Neither document explicitly supersedes the other. Confirm the final exam start date "
            "with the Controller of Examinations."
        ),
    )

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            assert "NEVER guess which document wins" in contents
            assert config.response_schema is ConflictResult
            return SimpleNamespace(text=expected.model_dump_json(), parsed=expected)

    result = detect_conflicts(
        "When do end-semester exams start?",
        chunks,
        client=SimpleNamespace(models=FakeModels()),
    )
    assert result.detected is True
    assert len(result.sources) == 2
    assert "Neither document explicitly supersedes" in result.resolution_note

    # Single-document chunks do not invoke Gemini.
    single_doc = detect_conflicts("When do exams start?", [chunks[0]])
    assert single_doc.detected is False


def test_action_engine_internship_registration_checklist() -> None:
    assert should_generate_action_plan("What do I need to do for internship registration?") is True
    assert should_generate_action_plan("Minimum attendance rule?", mode="action_plan") is True
    assert should_generate_action_plan("Minimum attendance rule?", mode="qa") is False

    chunks = [
        {
            "document_name": "Internship_Policy_2026.pdf",
            "page_number": 2,
            "effective_date": "2026-07-01",
            "text": "Semester VI CSE students with CGPA >= 7.0 may apply for summer internships by 2026-05-20.",
        }
    ]
    expected_plan = ActionPlan(
        title="Summer Internship Registration Checklist",
        deadline="2026-05-20",
        responsible_office="Training & Placement Cell",
        steps=[
            ActionStep(
                step_number=1,
                title="Obtain NOC from HoD",
                description="Submit internship offer letter and academic transcript for HoD endorsement.",
                required_docs=["Internship Offer Letter", "Grade Sheet"],
                source_page=2,
                source_document="Internship_Policy_2026.pdf",
            )
        ],
        eligibility_status="missing_info",
        missing_fields=["cgpa"],
    )

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            assert '"department": "CSE"' in contents
            assert config.response_schema is ActionPlan
            return SimpleNamespace(text=expected_plan.model_dump_json(), parsed=expected_plan)

    plan = generate_action_plan(
        "What do I need to do for internship registration?",
        chunks,
        student_profile={"department": "CSE", "semester": 6},
        client=SimpleNamespace(models=FakeModels()),
    )
    assert plan.title == "Summer Internship Registration Checklist"
    assert plan.eligibility_status == "missing_info"
    assert plan.missing_fields == ["cgpa"]
    assert plan.steps[0].source_page == 2


def test_policy_comparator_and_route(monkeypatch: pytest.MonkeyPatch) -> None:
    session_factory = _make_sqlite_session_factory()
    with session_factory() as db:
        old_doc = docs_route._FallbackDocument(
            name="Attendance_Policy_2025.pdf",
            sha256="a" * 64,
            status="indexed",
            page_count=2,
            issue_date="2025-07-01",
            effective_date="2025-08-01",
        )
        new_doc = docs_route._FallbackDocument(
            name="Attendance_Policy_2026.pdf",
            sha256="b" * 64,
            status="indexed",
            page_count=2,
            issue_date="2026-08-15",
            effective_date="2026-09-01",
            supersedes_doc="Attendance_Policy_2025.pdf",
        )
        db.add_all([old_doc, new_doc])
        db.flush()
        db.add_all(
            [
                docs_route._FallbackChunk(
                    document_id=old_doc.id,
                    text="Minimum attendance is 75%. Medical condonation up to 15%.",
                    page_number=1,
                    chunk_index=0,
                    embedding=[0.1] * 768,
                ),
                docs_route._FallbackChunk(
                    document_id=new_doc.id,
                    text="Minimum attendance is 75%. Medical condonation capped at 10%.",
                    page_number=1,
                    chunk_index=0,
                    embedding=[0.2] * 768,
                ),
            ]
        )
        db.commit()
        old_id, new_id = old_doc.id, new_doc.id

    payload = _GeminiPolicyDiffPayload(
        summary="Medical condonation limit tightened from 15% in 2025 to 10% in 2026.",
        diff_rows=[
            PolicyDiffRow(
                parameter="Medical Condonation Cap",
                old_rule="Up to 15%",
                new_rule="Capped at 10%",
                impact_level="high",
                old_page=1,
                new_page=1,
            )
        ],
    )

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            assert "Attendance_Policy_2025.pdf" in contents
            assert "Attendance_Policy_2026.pdf" in contents
            return SimpleNamespace(text=payload.model_dump_json(), parsed=payload)

    with session_factory() as db:
        with pytest.raises(HTTPException) as not_found_exc:
            policies_route.compare_policy_documents(
                policies_route.PolicyCompareRequest(old_document_id=999, new_document_id=new_id),
                db=db,
            )
        assert not_found_exc.value.status_code == 404

        direct = compare_policies(
            db,
            old_id,
            new_id,
            focus_topic="condonation",
            client=SimpleNamespace(models=FakeModels()),
            document_model=docs_route._FallbackDocument,
            chunk_model=docs_route._FallbackChunk,
        )
        assert direct.diff_rows[0].old_rule == "Up to 15%"
        assert direct.diff_rows[0].new_rule == "Capped at 10%"

        monkeypatch.setattr(policies_route, "compare_policies", lambda *args, **kwargs: direct)
        route_resp = policies_route.compare_policy_documents(
            policies_route.PolicyCompareRequest(
                old_document_id=old_id,
                new_document_id=new_id,
                focus_topic="condonation",
            ),
            db=db,
        )
        assert route_resp.summary == direct.summary
        assert len(route_resp.diff_rows) == 1


def test_qa_engine_and_chat_route_scenarios(monkeypatch: pytest.MonkeyPatch) -> None:
    session_factory = _make_sqlite_session_factory()

    # Scenario 1: Normal policy question -> strong evidence + message & anonymized QueryLog saved.
    retrieved_strong = [
        {
            "text": "All undergraduate students must maintain 75% attendance.",
            "document_id": 1,
            "document_name": "sample_circular.pdf",
            "page_number": 1,
            "issue_date": "2026-08-15",
            "effective_date": "2026-09-01",
            "supersedes_doc": "Circular No. ACAD/2025/14",
            "similarity": 0.92,
        }
    ]
    monkeypatch.setattr("app.rag.qa_engine.search", lambda *args, **kwargs: retrieved_strong)

    qa_payload = _GeminiQAPayload(
        answer="Students must maintain at least 75% attendance (sample_circular.pdf, p. 1).",
        evidence_level="strong",
        query_topic="attendance_requirement",
        was_answered=True,
        followups=[
            "What is the medical condonation limit?",
            "How are on-duty leaves counted?",
        ],
        escalation=EscalationDraft(recommended=False),
    )

    class FakeModelsQA:
        def generate_content(self, *, model, contents, config):
            return SimpleNamespace(text=qa_payload.model_dump_json(), parsed=qa_payload)

    fake_client = SimpleNamespace(models=FakeModelsQA())

    with session_factory() as db:
        qa_direct = answer_question(db, "What is the minimum attendance?", llm_client=fake_client)
        assert qa_direct.evidence_level == "strong"
        assert qa_direct.status == "answered"
        assert len(qa_direct.followups) == 2

        monkeypatch.setattr(chat_route, "answer_question", lambda *args, **kwargs: qa_direct)
        resp = chat_route.chat(
            chat_route.ChatRequest(
                question="What is the minimum attendance?",
                student_profile={"department": "CSE", "semester": 2, "name": "Priya"},
            ),
            db=db,
        )
        assert resp.evidence_level == "strong"
        assert resp.conversation_id >= 1

        messages = db.execute(select(chat_route._FallbackMessage)).scalars().all()
        logs = db.execute(select(chat_route._FallbackQueryLog)).scalars().all()
        assert len(messages) == 2
        assert logs[0].query_topic == "attendance_requirement"
        assert logs[0].was_answered is True
        assert "Priya" not in logs[0].query_topic

    # Scenario 2: Missing evidence -> status='not_found', escalation draft, was_answered=False.
    monkeypatch.setattr("app.rag.qa_engine.search", lambda *args, **kwargs: [])
    with session_factory() as db:
        missing_qa = answer_question(
            db,
            "What is the drone parking fee on campus?",
            student_profile={"department": "CSE", "semester": 4},
        )
        assert missing_qa.status == "not_found"
        assert missing_qa.evidence_level == "none"
        assert missing_qa.escalation.recommended is True
        assert missing_qa.was_answered is False
        assert "CSE" in (missing_qa.escalation.recipient_office or "")

    # Scenario 3: Action-plan query triggers action_engine inside answer_question.
    monkeypatch.setattr(
        "app.rag.qa_engine.search",
        lambda *args, **kwargs: [
            {
                "text": "Semester VI students must submit Form IN-01 and NOC to T&P Cell by 2026-05-20.",
                "document_id": 2,
                "document_name": "Internship_Circular_2026.pdf",
                "page_number": 1,
                "issue_date": "2026-04-01",
                "effective_date": "2026-04-10",
                "supersedes_doc": None,
                "similarity": 0.89,
            }
        ],
    )

    class FakeActionAndQAClient:
        class _Models:
            def generate_content(self, *, model, contents, config):
                if config.response_schema is ActionPlan:
                    plan = ActionPlan(
                        title="Internship Registration Checklist",
                        deadline="2026-05-20",
                        responsible_office="Training & Placement Cell",
                        steps=[
                            ActionStep(
                                step_number=1,
                                title="Submit Form IN-01 and NOC",
                                description="Submit Form IN-01 with HoD-endorsed NOC.",
                                required_docs=["Form IN-01", "NOC"],
                                source_page=1,
                                source_document="Internship_Circular_2026.pdf",
                            )
                        ],
                        eligibility_status="eligible",
                        missing_fields=[],
                    )
                    return SimpleNamespace(text=plan.model_dump_json(), parsed=plan)
                qa = _GeminiQAPayload(
                    answer="Follow the steps in the internship checklist (Internship_Circular_2026.pdf, p. 1).",
                    evidence_level="strong",
                    query_topic="internship_registration",
                    was_answered=True,
                    followups=["Where do I get Form IN-01 signed?"],
                    escalation=EscalationDraft(recommended=False),
                )
                return SimpleNamespace(text=qa.model_dump_json(), parsed=qa)

        def __init__(self):
            self.models = self._Models()

    with session_factory() as db:
        action_qa = answer_question(
            db,
            "What do I need to do for internship registration?",
            student_profile={"department": "CSE", "semester": 6},
            llm_client=FakeActionAndQAClient(),
        )
        assert action_qa.action_plan is not None
        assert action_qa.action_plan.title == "Internship Registration Checklist"
        assert action_qa.action_plan.steps[0].required_docs == ["Form IN-01", "NOC"]
        assert action_qa.evidence_level == "strong"

    # Scenario 4: Conflicting exam dates across two documents forces evidence_level='conflicting'.
    monkeypatch.setattr(
        "app.rag.qa_engine.search",
        lambda *args, **kwargs: [
            {
                "text": "End-semester exams start on 2026-11-18.",
                "document_id": 10,
                "document_name": "Exam_Schedule_Notice_A.pdf",
                "page_number": 1,
                "issue_date": "2026-10-01",
                "effective_date": "2026-10-01",
                "supersedes_doc": None,
                "similarity": 0.88,
            },
            {
                "text": "End-semester exams start on 2026-11-25.",
                "document_id": 11,
                "document_name": "Department_Exam_Memo_B.pdf",
                "page_number": 2,
                "issue_date": "2026-10-05",
                "effective_date": "2026-10-05",
                "supersedes_doc": None,
                "similarity": 0.87,
            },
        ],
    )

    class FakeConflictQAClient:
        class _Models:
            def generate_content(self, *, model, contents, config):
                if config.response_schema is ConflictResult:
                    res = ConflictResult(
                        detected=True,
                        topic="End-semester exam start date",
                        sources=[
                            ConflictSource(
                                document_id=10,
                                document_name="Exam_Schedule_Notice_A.pdf",
                                issue_date="2026-10-01",
                                effective_date="2026-10-01",
                                supersedes_doc=None,
                                page_number=1,
                                excerpt="start on 2026-11-18",
                            ),
                            ConflictSource(
                                document_id=11,
                                document_name="Department_Exam_Memo_B.pdf",
                                issue_date="2026-10-05",
                                effective_date="2026-10-05",
                                supersedes_doc=None,
                                page_number=2,
                                excerpt="start on 2026-11-25",
                            ),
                        ],
                        resolution_note="Neither circular supersedes the other; verify with Controller of Examinations.",
                    )
                    return SimpleNamespace(text=res.model_dump_json(), parsed=res)
                qa = _GeminiQAPayload(
                    answer="Two circulars list different exam start dates (2026-11-18 vs 2026-11-25).",
                    evidence_level="conflicting",
                    query_topic="exam_schedule_conflict",
                    was_answered=True,
                    followups=["Which office confirms the official exam timetable?"],
                    escalation=EscalationDraft(
                        recommended=True,
                        recipient_office="Controller of Examinations",
                        subject="Exam Start Date Clarification",
                        body="Please confirm whether exams begin on 2026-11-18 or 2026-11-25.",
                    ),
                )
                return SimpleNamespace(text=qa.model_dump_json(), parsed=qa)

        def __init__(self):
            self.models = self._Models()

    with session_factory() as db:
        conflict_qa = answer_question(
            db,
            "When do end-semester exams start?",
            llm_client=FakeConflictQAClient(),
        )
        assert conflict_qa.conflict.detected is True
        assert conflict_qa.evidence_level == "conflicting"
        assert len(conflict_qa.conflict.sources) == 2
        assert conflict_qa.escalation.recommended is True
