"""P1 of docs/recruitment-roadmap-2026-12.md: JD generator, decision reasons,
explainable ranking, STAR rubric, assessments + coding evaluator, skill
verification, cross-interview consistency and the decision summary."""
import uuid

import pytest

from app import models
from app.models import Application, CandidateActivity

from tests.test_recruitment_phases import (  # noqa: F401 — fixtures
    SessionFactory, client, db, make_candidate_and_app, make_job, make_user,
)


def _llm(monkeypatch, module, payload):
    """Point a service's generate_json at a canned answer (or raise)."""
    def fake(prompt, system=None, **kw):
        if isinstance(payload, Exception):
            raise payload
        return payload(prompt) if callable(payload) else payload
    monkeypatch.setattr(module, "generate_json", fake)


def _interview(db, app, *, score=80, matched=(), missing=(), transcript=None, competencies=None):
    sid = str(uuid.uuid4())
    db.add(models.ScreeningSession(id=sid, email="alice@example.com", role_title="Backend", status="completed"))
    db.add(models.ScreeningResult(
        id=str(uuid.uuid4()), source="interview", session_id=sid, candidate_name="Alice", jd_match_score=score,
        verdict="Hire", strengths=["Clear on async IO"], gaps=["Little Kubernetes"], summary="Solid backend skills.",
        details={"matched_skills": list(matched), "missing_skills": list(missing),
                 "transcript": transcript or [], "competencies": competencies or []},
    ))
    app.screening_session_id = sid
    db.commit()


# ── #14 JD generator ─────────────────────────────────────────────────────

def test_generate_jd_keeps_recruiter_skills(client, monkeypatch):
    from app.services import jd_generator

    _llm(monkeypatch, jd_generator, {"title": "Senior Backend Engineer", "summary": "Build APIs.",
                                     "responsibilities": ["Design APIs"], "must_have_skills": ["Python"],
                                     "preferred_skills": ["Kafka"], "min_experience_years": "5",
                                     "jd_text": "Overview\nBuild APIs."})
    c, _ = client
    r = c.post("/api/v1/recruitment/jobs/generate-jd", json={"title": "backend eng", "must_have_skills": ["FastAPI"]})
    assert r.status_code == 200
    body = r.json()
    assert body["must_have_skills"] == ["Python", "FastAPI"] and body["min_experience_years"] == 5.0
    assert body["jd_text"].startswith("Overview")


def test_generate_jd_fails_honestly(client, monkeypatch):
    from app.services import jd_generator

    _llm(monkeypatch, jd_generator, RuntimeError("down"))
    c, _ = client
    r = c.post("/api/v1/recruitment/jobs/generate-jd", json={"title": "backend eng"})
    assert r.status_code == 503


# ── #27 decision reasons ─────────────────────────────────────────────────

def test_reject_requires_reason_code_and_snapshots_scores(client, db):
    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="APPLIED")
    url = f"/api/v1/recruitment/applications/{app.id}/stage"
    assert c.post(url, json={"stage": "REJECTED"}).status_code == 422
    assert c.post(url, json={"stage": "REJECTED", "reason_code": "nonsense"}).status_code == 422
    assert c.post(url, json={"stage": "REJECTED", "reason_code": "other"}).status_code == 422  # other needs a note
    r = c.post(url, json={"stage": "REJECTED", "reason_code": "skills_gap", "reason": "No Kafka"})
    assert r.status_code == 200
    act = db.query(CandidateActivity).filter(CandidateActivity.application_id == app.id,
                                             CandidateActivity.event_type == "candidate.rejected").one()
    assert act.payload["reason_code"] == "skills_gap"
    assert act.payload["scores_at_decision"]["match_score"] == 85


def test_bulk_reject_also_requires_reason(client, db):
    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="APPLIED")
    r = c.post("/api/v1/recruitment/bulk/stage", json={"application_ids": [app.id], "stage": "REJECTED"})
    assert r.status_code == 422
    r = c.post("/api/v1/recruitment/bulk/stage", json={"application_ids": [app.id], "stage": "REJECTED", "reason_code": "position_filled"})
    assert r.json()["results"][0]["status"] == "ok"


def test_advance_needs_no_reason(client, db):
    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="APPLIED")
    assert c.post(f"/api/v1/recruitment/applications/{app.id}/stage", json={"stage": "SHORTLISTED"}).status_code == 200


# ── #12 ranking ──────────────────────────────────────────────────────────

def test_ranking_uses_only_real_signals_and_explains(client, db):
    c, user = client
    job = make_job(db, user)
    _, a1 = make_candidate_and_app(db, job, stage="APPLIED", match_score=70)
    _interview(db, a1, score=95)
    _, a2 = make_candidate_and_app(db, job, stage="APPLIED", match_score=90)
    _, a3 = make_candidate_and_app(db, job, stage="APPLIED", match_score=99)
    scan = models.FraudScan(id=str(uuid.uuid4()), filename="r.pdf", file_path="x", content_type="pdf", status="complete",
                            result={"verdict": "likely_fraudulent", "risk_score": 88})
    db.add(scan)
    a3.fraud_scan_id = scan.id
    db.commit()

    body = c.get(f"/api/v1/recruitment/jobs/{job.id}/ranking").json()
    order = [r["application_id"] for r in body["ranked"]]
    # a2: resume only = 90. a1: (0.4*70 + 0.35*95) / 0.75 = 81.7. a3: fraud -> last.
    assert order == [a2.id, a1.id, a3.id]
    second = body["ranked"][1]
    assert second["composite_score"] == 81.7 and second["coverage"] == "2/3"
    assert second["signals"]["assessment"] is None
    assert any("Assessment: not done yet" in e for e in second["explanation"])
    assert any("Interview: 95/100, 47%" in e for e in second["explanation"])
    assert body["ranked"][2]["fraud_flagged"] and "Ranked last" in body["ranked"][2]["explanation"][0]


def test_ranking_weights_per_job(client, db):
    c, user = client
    job = make_job(db, user)
    r = c.put(f"/api/v1/recruitment/jobs/{job.id}/ranking-weights", json={"resume_match": 1, "interview": 3, "assessment": 0})
    assert r.status_code == 200 and r.json()["weights"] == {"resume_match": 0.25, "interview": 0.75, "assessment": 0.0}
    assert c.get(f"/api/v1/recruitment/jobs/{job.id}/ranking").json()["weights"]["interview"] == 0.75


# ── #9 STAR rubric ───────────────────────────────────────────────────────

def test_competencies_need_evidence():
    from app.services.interview_service import coerce_competencies

    out = coerce_competencies([
        {"name": "ownership", "score": 5, "evidence": "I led the migration and cut costs 30%",
         "star": {"situation": True, "task": True, "action": True, "result": True}},
        {"name": "Communication", "score": 4, "evidence": ""},  # no quote -> no score
        {"name": "Made up", "score": 5, "evidence": "x"},
    ])
    by = {c["name"]: c for c in out}
    assert [c["name"] for c in out] == ["Ownership", "Problem solving", "Communication", "Collaboration", "Adaptability"]
    assert by["Ownership"]["score"] == 5 and by["Ownership"]["star"]["result"] is True
    assert by["Communication"]["score"] is None and by["Problem solving"]["score"] is None


# ── #8 coding evaluator ──────────────────────────────────────────────────

GOOD_CODE = '''
def two_sum(nums, target):
    """Return indices of two numbers adding to target."""
    seen = {}
    for i, n in enumerate(nums):
        if target - n in seen:
            return [seen[target - n], i]
        seen[n] = i
    return []


def test_two_sum():
    assert two_sum([2, 7, 11], 9) == [0, 1]
'''


def test_static_analysis_never_executes_code():
    from app.services import code_evaluator

    evil = "import os\nos.remove('should_never_happen')\n"
    res = code_evaluator.static_analysis("python", evil)
    assert res["status"] == "analyzed"  # parsed only
    good = code_evaluator.static_analysis("python", GOOD_CODE)
    assert good["has_tests"] and good["functions"] == 2 and good["score"] >= 80
    bad = code_evaluator.static_analysis("python", "def f(:\n")
    assert bad["status"] == "syntax_error" and bad["score"] == 0


def test_evaluate_without_sandbox_is_not_test_verified(monkeypatch):
    from app.services import code_evaluator

    monkeypatch.setattr(code_evaluator.settings, "CODE_SANDBOX_URL", "", raising=False)
    _llm(monkeypatch, code_evaluator, {"correctness_score": 90, "quality_score": 80, "complexity": {"time": "O(n)"},
                                       "demonstrated_skills": ["Python", "hash maps"], "issues": [], "summary": "Good."})
    res = code_evaluator.evaluate_code("Two sum", GOOD_CODE)
    assert res["execution"]["status"] == "not_executed" and res["test_verified"] is False
    assert res["signals_used"] == ["review", "static"]
    assert res["overall_score"] is not None and res["demonstrated_skills"] == ["Python", "hash maps"]


def test_sandbox_execution_scores_tests(monkeypatch):
    from app.services import code_evaluator

    monkeypatch.setattr(code_evaluator.settings, "CODE_SANDBOX_URL", "http://sandbox", raising=False)
    monkeypatch.setattr(code_evaluator, "_run_in_sandbox",
                        lambda lang, code, stdin: {"run": {"stdout": str(int(stdin) * 2), "code": 0}})
    res = code_evaluator.execute_tests("python", "x", [{"input": "2", "expected_output": "4"},
                                                       {"input": "3", "expected_output": "7"}])
    assert res["status"] == "executed" and res["passed"] == 1 and res["score"] == 50


# ── #7 assessments ───────────────────────────────────────────────────────

def test_assessment_send_submit_evaluate(client, db, SessionFactory, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app as fastapi_app
    from app.services import code_evaluator, email_service, hiring_service

    monkeypatch.setattr(hiring_service, "generate_json", lambda *a, **k: {"title": "Two Sum API", "duration": "48 Hours",
                                                                          "requirements": ["Implement two_sum"], "submission": "Code"})
    emails = []
    monkeypatch.setattr(email_service, "send_assignment_email", lambda *a: emails.append(a) or (True, None))
    monkeypatch.setattr(code_evaluator.settings, "CODE_SANDBOX_URL", "", raising=False)
    _llm(monkeypatch, code_evaluator, {"correctness_score": 85, "quality_score": 75, "demonstrated_skills": ["Python"]})

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="SHORTLISTED")
    r = c.post(f"/api/v1/recruitment/applications/{app.id}/assessments", json={})
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["status"] == "sent" and a["emailed"] is True and "/assessment/" in a["submit_link"]
    token = a["submit_link"].rsplit("/", 1)[-1]

    pub = TestClient(fastapi_app)
    info = pub.get(f"/api/v1/assessments/public/{token}").json()
    assert info["title"] == "Two Sum API" and "score" not in info
    assert pub.post(f"/api/v1/assessments/public/{token}/submit", json={"kind": "code", "content": GOOD_CODE}).status_code == 200
    assert pub.post(f"/api/v1/assessments/public/{token}/submit", json={"kind": "code", "content": "x"}).status_code == 409
    assert pub.get("/api/v1/assessments/public/not-a-real-token-at-all-xx").status_code == 404

    r = c.post(f"/api/v1/recruitment/assessments/{a['id']}/evaluate")
    assert r.status_code == 200
    ev = r.json()
    assert ev["status"] == "evaluated" and ev["score"] is not None
    assert ev["evaluation"]["test_verified"] is False

    # feeds skill verification + ranking
    sv = c.get(f"/api/v1/recruitment/applications/{app.id}/skill-verification").json()
    py = next(s for s in sv["skills"] if s["skill"] == "Python")
    assert py["status"] == "verified" and py["evidence_for"] == ["assessment #1"]


def test_github_url_validation():
    from app.services import assessments

    with pytest.raises(assessments.AssessmentError, match="not a GitHub"):
        assessments.fetch_github_code("https://gitlab.com/a/b")


# ── #17 skill verification / #25 consistency / #19 summary ───────────────

def test_skill_statuses(client, db):
    c, user = client
    job = make_job(db, user)  # requires Python, FastAPI
    cand, app = make_candidate_and_app(db, job, stage="INTERVIEW")  # claims Python, FastAPI, PostgreSQL
    _interview(db, app, matched=["Python"], missing=["PostgreSQL"])
    body = c.get(f"/api/v1/recruitment/applications/{app.id}/skill-verification").json()
    st = {s["skill"]: s["status"] for s in body["skills"]}
    assert st == {"Python": "verified", "FastAPI": "unverified", "PostgreSQL": "contradicted"}
    assert body["required_verified"] == "1/2"


def test_consistency_rules_without_ai(db, monkeypatch):
    from app.services import candidate_evidence, cross_interview
    from tests.test_recruitment_phases import make_user as mu

    user = mu(db)
    job = make_job(db, user)
    cand, app = make_candidate_and_app(db, job, stage="INTERVIEW")
    cand.experience_years = 6
    db.commit()
    _interview(db, app, missing=["PostgreSQL"],
               transcript=[{"role": "candidate", "text": "I have 2 years of experience with backend work."}])
    _llm(monkeypatch, cross_interview, RuntimeError("down"))
    res = cross_interview.check(candidate_evidence.collect(db, app))
    topics = {f["topic"] for f in res["findings"]}
    assert res["status"] == "rules_only"
    assert "Skill: PostgreSQL" in topics and "Years of experience" in topics


def test_consistency_drops_unquoted_ai_findings(db, monkeypatch):
    from app.services import candidate_evidence, cross_interview

    user = make_user(db)
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="INTERVIEW")
    _interview(db, app, transcript=[{"role": "candidate", "text": "I worked at Acme."}])
    _llm(monkeypatch, cross_interview, {"findings": [
        {"topic": "Employer", "quote_a": "Acme 2020", "quote_b": "", "severity": "high"},
        {"topic": "Title", "source_a": "resume", "quote_a": "Lead", "source_b": "interview #1", "quote_b": "I was a junior", "severity": "medium"},
    ]})
    res = cross_interview.check(candidate_evidence.collect(db, app))
    assert [f["topic"] for f in res["findings"]] == ["Title"]


def test_decision_summary_cites_only_real_evidence(client, db, monkeypatch):
    from app.services import cross_interview, decision_summary

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="INTERVIEW")
    _interview(db, app, score=82, matched=["Python"])
    _llm(monkeypatch, cross_interview, {"findings": []})
    _llm(monkeypatch, decision_summary, {"headline": "Good fit.", "recommendation": "Advance",
                                         "strengths": [{"point": "Strong Python", "evidence": ["E1"]},
                                                       {"point": "Invented claim", "evidence": ["E99"]}],
                                         "gaps": [], "risks": [], "open_questions": []})
    body = c.get(f"/api/v1/recruitment/applications/{app.id}/decision-summary").json()
    assert body["generated_by"] == "ai" and body["recommendation"] == "Advance"
    assert [s["point"] for s in body["strengths"]] == ["Strong Python"]
    assert body["evidence"][0]["id"] == "E1"


def test_decision_summary_falls_back_to_rules(client, db, monkeypatch):
    from app.services import cross_interview, decision_summary

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="INTERVIEW")
    _interview(db, app, score=82)
    _llm(monkeypatch, cross_interview, RuntimeError("down"))
    _llm(monkeypatch, decision_summary, RuntimeError("down"))
    body = c.get(f"/api/v1/recruitment/applications/{app.id}/decision-summary").json()
    assert body["generated_by"] == "rules" and body["recommendation"] == "Advance"
