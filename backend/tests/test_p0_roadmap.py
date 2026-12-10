"""P0 of docs/recruitment-roadmap-2026-12.md: one memory key per person,
episodic memory without Postgres, interviewer memory context, multi-format
resumes, the fraud-scan wrapper, real workflows with approval, the hiring
funnel and erase-everywhere governance."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import models
from app.config import settings
from app.database import SessionLocal
from app.memory import episodic_db, episodic_memory, identity, orchestrator, semantic_memory
from app.models import Application, Candidate, CandidateActivity, Role, User, HR_ADMIN, RECRUITER

from tests.test_recruitment_phases import (  # noqa: F401 — fixtures
    SessionFactory, client, db, make_candidate_and_app, make_job, make_user,
)


# ── Memory: identity + episodic fallback ─────────────────────────────────

@pytest.fixture(autouse=True, scope="module")
def _main_tables():
    """Memory code uses the app's main DB (conftest's temp SQLite)."""
    from app.database import engine

    models.Base.metadata.create_all(bind=engine)


@pytest.fixture()
def main_db_episodic(monkeypatch):
    """Episodic memory with no Postgres: everything goes to the main DB."""
    monkeypatch.setattr(settings, "EPISODIC_DATABASE_URL", "")
    monkeypatch.setattr(episodic_db, "_available", False)
    monkeypatch.setattr(semantic_memory, "store_fact", lambda *a, **k: False)
    monkeypatch.setattr(semantic_memory, "retrieve_facts", lambda *a, **k: [])


def _main_candidate(email: str, phone: str) -> Candidate:
    from app.services.recruitment_service import normalize_email, normalize_phone

    s = SessionLocal()
    try:
        cand = Candidate(id=str(uuid.uuid4()), name="Memory Person", email=email,
                         email_key=normalize_email(email), phone=phone, phone_key=normalize_phone(phone))
        s.add(cand)
        s.commit()
        s.refresh(cand)
        s.expunge(cand)
        return cand
    finally:
        s.close()


def test_email_and_phone_resolve_to_one_candidate_key():
    tag = uuid.uuid4().hex[:8]
    cand = _main_candidate(f"Mem.{tag}@Example.com", "+91 98765 4" + tag[:4].translate(str.maketrans("abcdef", "123456")))
    key_by_email = identity.resolve_subject(f"mem.{tag}@example.com")
    key_by_phone = identity.resolve_subject(cand.phone)
    assert key_by_email == key_by_phone == f"cand:{cand.id}"
    aliases = identity.subject_aliases(key_by_email)
    assert aliases[0] == f"cand:{cand.id}" and cand.email in aliases and cand.phone_key in aliases


def test_unknown_contact_resolves_to_normalized_value():
    assert identity.resolve_subject("Nobody.Here@Example.com") == "nobody.here@example.com"


def test_episodes_survive_without_postgres_and_join_across_agents(main_db_episodic):
    tag = uuid.uuid4().hex[:8]
    phone = "98" + str(int(tag, 16))[-8:]
    cand = _main_candidate(f"join.{tag}@example.com", phone)
    assert episodic_db.episodic_backend() == "main_db"

    # Phone screen keyed by phone, interview keyed by email, no Redis state.
    orchestrator.end_session(f"call-{tag}", scores={"communication_score": 71}, summary="Discussed Kafka migration.",
                             transcript_override=[], subject_id=phone, agent_type="telephonic", role_title="Backend")
    orchestrator.end_session(f"int-{tag}", scores={"overall_score": 80}, summary="Strong system design.",
                             transcript_override=[], subject_id=cand.email, agent_type="screening", role_title="Backend")

    episodes = episodic_memory.get_episodes_for_subject(f"cand:{cand.id}")
    assert {e["session_id"] for e in episodes} == {f"call-{tag}", f"int-{tag}"}
    assert all(e["subject_id"] == f"cand:{cand.id}" for e in episodes)

    brief = orchestrator.prior_sessions_brief(cand.email, exclude_session_id=f"int-{tag}")
    assert "telephonic" in brief and "Kafka" in brief and "communication 71" in brief
    assert "system design" not in brief  # the current session is excluded


def test_interviewer_prompt_gets_prior_sessions(main_db_episodic, monkeypatch):
    from app.api import interview as interview_api

    tag = uuid.uuid4().hex[:8]
    email = f"ctx.{tag}@example.com"
    s = SessionLocal()
    s.add(models.ScreeningSession(id=f"sess-{tag}", email=email, role_title="Backend", status="invited"))
    s.commit()
    s.close()
    orchestrator.end_session(f"old-{tag}", scores={}, summary="Mentioned leading a team of five.",
                             transcript_override=[], subject_id=email, agent_type="telephonic", role_title="Backend")
    ctx = interview_api._with_memory_context(f"sess-{tag}", "Python, 4 years")
    assert ctx.startswith("Python, 4 years") and "team of five" in ctx
    assert interview_api._with_memory_context(None, "x") == "x"


def test_scorecard_has_no_made_up_score():
    card = orchestrator.schedule_candidate_interview(f"c-{uuid.uuid4().hex[:6]}", "No Interview Yet", None, "ai")
    assert card["ai_interview_score"] is None and card["ai_interview_score_is_real"] is False


# ── Multi-format resumes ─────────────────────────────────────────────────

def test_upload_content_checks_per_format():
    from app.api.recruitment import _content_matches_extension as ok

    assert ok(".pdf", b"%PDF-1.7 ...")
    assert ok(".docx", b"PK\x03\x04rest")
    assert ok(".png", b"\x89PNG\r\n\x1a\nrest")
    assert ok(".jpg", b"\xff\xd8\xffrest")
    assert not ok(".docx", b"MZ\x90\x00 renamed exe")
    assert not ok(".png", b"%PDF-1.7")


def test_docx_resume_text_is_extracted(tmp_path):
    from docx import Document
    from app.services.hiring_service import extract_resume_text

    path = tmp_path / "cv.docx"
    d = Document()
    d.add_paragraph("Priya Sharma — Senior Python Engineer")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Skills", "FastAPI, Kafka"
    d.save(path)
    text, method = extract_resume_text(str(path))
    assert method == "docx" and "Priya Sharma" in text and "FastAPI, Kafka" in text


def test_image_and_scanned_pdf_resumes_use_ocr(tmp_path, monkeypatch):
    from app.services import fraud_ocr, hiring_service

    monkeypatch.setattr(fraud_ocr, "extract_text", lambda path, kind: (f"OCR text from {kind}", {}))
    img = tmp_path / "cv.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\n")
    assert hiring_service.extract_resume_text(str(img)) == ("OCR text from image", "image_ocr")

    monkeypatch.setattr(hiring_service, "parse_pdf", lambda path: [{"text": " "}])
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    assert hiring_service.extract_resume_text(str(pdf)) == ("OCR text from pdf", "pdf_ocr")


def test_fraud_content_type():
    from app.services.recruitment_service import fraud_content_type as ft

    assert ft("a.pdf") == "pdf" and ft("a.JPG") == "image" and ft("a.docx") is None


def test_run_scan_sync_drains_the_generator(monkeypatch):
    from app.services import fraud_orchestrator

    async def fake(scan_id, path, kind):
        yield {"type": "step", "step": {}}
        yield {"type": "complete", "overall": {"verdict": "likely_genuine", "scan": scan_id}}

    monkeypatch.setattr(fraud_orchestrator, "run_scan", fake)
    assert fraud_orchestrator.run_scan_sync("s1", "x.pdf", "pdf") == {"verdict": "likely_genuine", "scan": "s1"}

    async def failing(scan_id, path, kind):
        yield {"type": "error", "message": "boom"}

    monkeypatch.setattr(fraud_orchestrator, "run_scan", failing)
    with pytest.raises(RuntimeError, match="boom"):
        fraud_orchestrator.run_scan_sync("s2", "x.pdf", "pdf")


# ── Workflows ────────────────────────────────────────────────────────────

@pytest.fixture()
def sync_workflows(SessionFactory, monkeypatch):
    from app.services import workflow_engine as wf

    monkeypatch.setattr(wf, "SessionLocal", SessionFactory)
    monkeypatch.setattr(wf, "dispatch_run", lambda run_id: wf.execute_run(run_id))
    return wf


def test_screening_campaign_really_sends_invites_after_approval(client, db, sync_workflows, monkeypatch):
    from app.services import email_service

    sent = []
    monkeypatch.setattr(email_service, "send_invite_email", lambda email, role, link, when=None: sent.append(email) or True)
    c, user = client
    job = make_job(db, user)
    cand, application = make_candidate_and_app(db, job, stage="SHORTLISTED")

    run = c.post("/api/v1/recruitment/workflows/runs", json={"template_id": "screening_campaign", "job_id": job.id}).json()
    run = c.get(f"/api/v1/recruitment/workflows/runs/{run['id']}").json()
    assert run["status"] == "awaiting_approval" and sent == []

    run = c.post(f"/api/v1/recruitment/workflows/runs/{run['id']}/approve", json={"approved": True}).json()
    run = c.get(f"/api/v1/recruitment/workflows/runs/{run['id']}").json()
    assert run["status"] == "completed"
    assert sent == ["alice@example.com"]
    assert run["results"]["send_invites"]["emails_sent"] == 1
    db.refresh(application)
    assert application.screening_session_id


def test_rejecting_at_approval_cancels_the_run(client, db, sync_workflows):
    c, user = client
    job = make_job(db, user)
    _, application = make_candidate_and_app(db, job, stage="APPLIED", match_score=95)
    run = c.post("/api/v1/recruitment/workflows/runs", json={"template_id": "auto_shortlist", "job_id": job.id}).json()
    res = c.post(f"/api/v1/recruitment/workflows/runs/{run['id']}/approve", json={"approved": False, "note": "not now"})
    assert res.json()["status"] == "cancelled"
    db.refresh(application)
    assert application.stage == "APPLIED"
    assert c.post(f"/api/v1/recruitment/workflows/runs/{run['id']}/approve", json={"approved": True}).status_code == 409


def test_failed_run_resumes_from_the_failed_step(client, db, sync_workflows, monkeypatch):
    wf = sync_workflows
    c, user = client
    job = make_job(db, user)
    make_candidate_and_app(db, job, stage="APPLIED", match_score=95)

    calls = {"n": 0}
    real = wf._ACTIONS["queue_scans"]

    def flaky(*a):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("scanner restarting")
        return real(*a)

    monkeypatch.setitem(wf._ACTIONS, "queue_scans", flaky)
    run = c.post("/api/v1/recruitment/workflows/runs", json={"template_id": "auto_shortlist", "job_id": job.id}).json()
    run = c.get(f"/api/v1/recruitment/workflows/runs/{run['id']}").json()
    assert run["status"] == "failed" and "scanner restarting" in run["error"]
    assert [s["status"] for s in run["steps"]][:2] == ["completed", "failed"]

    run = c.post(f"/api/v1/recruitment/workflows/runs/{run['id']}/resume").json()
    run = c.get(f"/api/v1/recruitment/workflows/runs/{run['id']}").json()
    assert run["status"] == "awaiting_approval"
    assert calls["n"] == 2  # filter step was not re-run; only the failed one


# ── Funnel ───────────────────────────────────────────────────────────────

def test_hiring_funnel_counts_conversion_and_days(client, db):
    c, user = client
    job = make_job(db, user)
    now = datetime.now(timezone.utc)
    stages = ["APPLIED", "SHORTLISTED", "INTERVIEW", "REJECTED"]
    for i, stage in enumerate(stages):
        cand, a = make_candidate_and_app(db, job, stage=stage)
        cand.source = "bulk_upload"
        a.created_at = now - timedelta(days=10)
        path = {"SHORTLISTED": ["SHORTLISTED"], "INTERVIEW": ["SHORTLISTED", "INTERVIEW"], "REJECTED": ["REJECTED"]}.get(stage, [])
        prev = "APPLIED"
        for j, to in enumerate(path):
            db.add(CandidateActivity(id=str(uuid.uuid4()), candidate_id=cand.id, application_id=a.id, job_id=job.id,
                                     event_type="candidate.stage_changed", actor_type="hr", summary="moved",
                                     payload={"from": prev, "to": to}, created_at=now - timedelta(days=8 - 3 * j)))
            prev = to
    db.commit()

    body = c.get("/api/v1/recruitment/analytics/funnel?days=90").json()
    assert body["has_data"] and body["total_applications"] == 4
    by = {s["stage"]: s for s in body["stages"]}
    assert by["APPLIED"]["reached"] == 4
    assert by["SHORTLISTED"]["reached"] == 2
    assert by["INTERVIEW"]["reached"] == 1
    assert by["SHORTLISTED"]["conversion_from_previous"] == 0.5
    assert by["APPLIED"]["avg_days_in_stage"] == 2.0  # applied 10 d ago, moved 8 d ago
    assert by["SHORTLISTED"]["avg_days_in_stage"] == 3.0
    assert body["rejected"] == 1 and body["bottleneck"]["stage"]


# ── Governance ───────────────────────────────────────────────────────────

def test_erase_candidate_everywhere(client, db, monkeypatch, tmp_path):
    from app.memory import graph_memory
    from app.services import memory_governance

    monkeypatch.setattr(semantic_memory, "delete_facts_for_entities", lambda keys: 0)
    c, user = client
    job = make_job(db, user)
    cand, application = make_candidate_and_app(db, job, stage="APPLIED")
    resume = tmp_path / "r.pdf"
    resume.write_bytes(b"%PDF-1.4")
    cand.resume_file_path = str(resume)
    db.add(CandidateActivity(id=str(uuid.uuid4()), candidate_id=cand.id, application_id=application.id,
                             job_id=job.id, event_type="x", actor_type="hr", summary="s"))
    db.commit()
    graph_memory.add_node(f"candidate:cand:{cand.id}", "candidate", "x")

    cand_id, app_id = cand.id, application.id
    r = c.delete(f"/api/v1/recruitment/candidates/{cand_id}/erase?scope=memory")
    assert r.status_code == 200 and r.json()["memory"]["graph_nodes"] == 1
    db.expire_all()
    assert db.get(Candidate, cand_id) is not None

    r = c.delete(f"/api/v1/recruitment/candidates/{cand_id}/erase?scope=all")
    assert r.status_code == 200
    rec = r.json()["records"]
    assert rec["candidates"] == 1 and rec["applications"] == 1 and rec["activities"] == 1 and rec["files_deleted"] == 1
    db.expire_all()
    assert db.get(Candidate, cand_id) is None and db.get(Application, app_id) is None
    assert not resume.exists()
    assert c.delete(f"/api/v1/recruitment/candidates/{cand_id}/erase").status_code == 404


def test_erase_is_admin_only(SessionFactory, db):
    from fastapi.testclient import TestClient
    from app.api import deps
    from app.database import get_db
    from app.main import app

    recruiter = make_user(db, role=RECRUITER)

    def _db():
        s = SessionFactory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[deps.get_current_user] = lambda: recruiter
    try:
        r = TestClient(app).delete(f"/api/v1/recruitment/candidates/{uuid.uuid4()}/erase")
        assert r.status_code == 403
    finally:
        app.dependency_overrides.clear()
