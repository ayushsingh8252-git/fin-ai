"""Students Phase 2 — Interview Ready report: integrity rules, research
grounding, the streaming pipeline, resume versions and downloads.
All LLM / Tavily / Apollo calls are mocked."""
import io
import json
from datetime import timedelta
from unittest.mock import patch

import fitz
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import models
from app.database import Base, SessionLocal, engine
from app.main import app
from app.services.students import research, store
from app.services.students import text_match as tm
from app.services.students.review import ReportInput, ats_checks, resume_review
from app.services.students.tailor import validate

Base.metadata.create_all(bind=engine)
client = TestClient(app)

RESUME = """Riya Sharma
riya.sharma@example.com | +91 98765 43210 | Bengaluru | github.com/riya
Skills: Python, FastAPI, PostgreSQL, Docker, Git, Redis
Experience
Backend Intern, Acme Payments (Jan 2025 - Jun 2025)
- Built REST APIs with FastAPI serving 12,000 daily requests
- Cut report generation time by 40% using Redis caching
Projects
Resume Parser - Python, FastAPI, PostgreSQL
- Parsed 500 resumes into structured JSON stored in PostgreSQL
Education
B.Tech Computer Science, RV College of Engineering (2021 - 2025), CGPA 8.4
""" + ("Additional coursework in databases, operating systems and computer networks. " * 4)

JD = ("Fin Corp is hiring a Backend Engineer. Must have: Python, FastAPI, PostgreSQL, Docker, AWS, Kubernetes. "
      "Nice to have: Redis, Kafka. You will build REST APIs and own deployments.") * 2

INP = ReportInput(role_title="Backend Engineer", jd_text=JD, resume_text=RESUME,
                  company_name="Fin Corp", company_url="https://fincorp.example")


def _pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(40, 40, 560, 800), text, fontsize=9)
    return doc.tobytes()


# --- text matching --------------------------------------------------------------

def test_aliases_and_word_boundaries():
    norm = tm.normalize("Worked with Postgres, k8s and Node.js; knows Java.")
    assert tm.contains_term(norm, "PostgreSQL")
    assert tm.contains_term(norm, "Kubernetes")
    assert tm.contains_term(norm, "Node.js")
    assert not tm.contains_term(norm, "JavaScript")  # "Java" must not count as JavaScript
    assert tm.contains_term(tm.normalize("C++ and C#"), "c++")


def test_keyword_coverage_is_deterministic():
    cov = tm.keyword_coverage(RESUME, ["Python", "AWS", "Docker", "Kafka"])
    assert cov["matched"] == ["Python", "Docker"]
    assert cov["missing"] == ["AWS", "Kafka"]
    assert cov["percent"] == 50


def test_numbers_supported():
    compact = tm.compact(RESUME)
    assert tm.numbers_supported("Served 12,000 daily requests", compact)
    assert tm.numbers_supported("Cut time by 40%", compact)
    assert not tm.numbers_supported("Cut time by 75%", compact)


# --- Section A integrity --------------------------------------------------------

def test_tailor_validation_strips_invented_facts():
    raw = {
        "name": "Riya Sharma", "headline": "Backend Engineer · Python, FastAPI",
        "summary": "Backend intern who built FastAPI services. Led a team of 15 engineers.",
        "skills": [{"group": "Backend", "items": ["Python", "FastAPI", "Kubernetes", "postgres"]}],
        "experience": [
            {"title": "Backend Intern", "company": "Acme Payments", "dates": "2025", "bullets": [
                {"text": "Built RESTful services with FastAPI handling 12,000 daily requests",
                 "source": "Built REST APIs with FastAPI serving 12,000 daily requests"},
                {"text": "Reduced report latency by 75% with Redis", "source": "Cut report generation time by 40% using Redis caching"},
                {"text": "Architected a Kubernetes platform for microservices", "source": "made up line"},
            ]},
            {"title": "SDE", "company": "Google", "bullets": [{"text": "Built search", "source": ""}]},
        ],
        "projects": [{"name": "Resume Parser", "tech": "Python, FastAPI, Kafka", "bullets": [
            {"text": "Parsed 500 resumes into structured JSON in PostgreSQL", "source": "Parsed 500 resumes into structured JSON stored in PostgreSQL"}]}],
        "education": [{"degree": "B.Tech", "school": "RV College of Engineering", "details": "CGPA 9.9"}],
        "certifications": ["AWS Certified Developer"],
    }
    content, integrity = validate(raw, RESUME)

    skills = content["skills"][0]["items"]
    assert "Kubernetes" not in skills and "Kubernetes" in integrity["skills_removed"]
    assert "postgres" in skills  # alias of PostgreSQL, really in the resume
    assert [e["company"] for e in content["experience"]] == ["Acme Payments"]
    assert "Google" in integrity["entries_removed"]
    bullets = [b["text"] for b in content["experience"][0]["bullets"]]
    assert bullets == ["Built RESTful services with FastAPI handling 12,000 daily requests"]
    assert integrity["bullets_removed"] == 2  # invented 75% + invented Kubernetes line
    assert content["projects"][0]["tech"] == "Python, FastAPI"  # Kafka isn't in the resume
    assert "15 engineers" not in content["summary"] and "FastAPI services" in content["summary"]
    assert content["education"][0]["details"] == ""  # CGPA 9.9 isn't the resume's 8.4
    assert content["certifications"] == []


# --- Section F ------------------------------------------------------------------

def test_resume_review_drops_unverifiable_quotes_and_scores_in_code():
    llm = {
        "fit_score": 72, "fit_reasons": ["Strong FastAPI"], "summary": "Good fit.",
        "pros": [{"point": "FastAPI experience", "quote": "Built REST APIs with FastAPI"},
                 {"point": "Leadership", "quote": "Led a team of 20"}],
        "cons": [{"point": "No AWS", "quote": "", "fix": "Deploy a project on AWS"}],
        "red_flags": [], "top_actions": ["a", "b", "c", "d"],
    }
    kw = {"must_have": ["Python", "AWS"], "nice_to_have": ["Redis"]}
    with patch("app.services.students.review.generate_json", return_value=llm):
        out = resume_review(INP, kw)
    assert out["pros"][0]["quote"] == "Built REST APIs with FastAPI"
    assert out["pros"][1]["quote"] == ""  # not in the resume
    assert out["keywords"]["must_have"]["percent"] == 50
    assert out["ats_score"] is not None and 0 <= out["ats_score"] <= 100
    assert len(out["top_actions"]) == 3


def test_ats_checks_detect_contact_and_sections():
    labels = {c["label"]: c["ok"] for c in ats_checks(RESUME)}
    assert labels["Email address"] and labels["Phone number"] and labels["Education section"]


# --- Section C / D grounding ----------------------------------------------------

def test_questions_only_cite_sources_that_contain_them():
    sources = [{"title": "Fin Corp interview", "url": "https://example.com/fin",
                "raw_content": "Candidates were asked: explain how database indexing works in PostgreSQL."}]
    llm = {"questions": [
        {"question": "Explain how database indexing works in PostgreSQL", "category": "Technical", "source": 1},
        {"question": "Describe a time you handled conflict in a team", "category": "Behavioral / HR", "source": 1},
        {"question": "Why Fin Corp?", "category": "Company-specific", "source": 7},
    ]}
    with patch.object(research, "_question_sources", return_value=sources), \
         patch("app.services.students.research.generate_json", return_value=llm):
        out = research.interview_questions(INP)
    qs = out["questions"]
    assert qs[0]["source"]["url"] == "https://example.com/fin"
    assert qs[1]["source"] is None  # cited, but not in the source text -> AI-predicted
    assert qs[2]["source"] is None  # out-of-range citation
    assert out["seen_online_count"] == 1


def test_resources_links_come_only_from_search_results():
    results = [{"title": "AWS Cloud Practitioner", "url": "https://aws.example/cp", "content": "free course"}]
    llm = {"gaps": [{"skill": "AWS", "quick_win": True, "time_estimate": "1 week",
                     "picks": [{"result": 1, "kind": "certification", "cost": "free"}, {"result": 9}],
                     "resume_line_after": "Deployed [project] on AWS"}]}
    with patch("app.services.students.research.tavily_search_full", return_value=results), \
         patch("app.services.students.research.generate_json", return_value=llm), \
         patch.object(store, "cache_get", return_value=None), patch.object(store, "cache_set"):
        out = research.learning_resources(INP, ["AWS"], [])
    gap = out["gaps"][0]
    assert [r["url"] for r in gap["resources"]] == ["https://aws.example/cp"]
    assert gap["required"] is True and gap["quick_win"] is True


def test_company_intel_needs_company():
    out = research.company_intel(ReportInput(role_title="X", jd_text=JD, resume_text=RESUME))
    assert out["available"] is False


# --- cache ------------------------------------------------------------------------

def test_cache_round_trip_and_empty_results_not_cached():
    calls = []
    def fn():
        calls.append(1)
        return [{"a": 1}]
    assert store.cached("test:key-1", fn) == [{"a": 1}]
    assert store.cached("test:key-1", fn) == [{"a": 1}]
    assert len(calls) == 1
    assert store.cached("test:empty", lambda: []) == []
    assert store.cache_get("test:empty") is None


# --- full API flow ----------------------------------------------------------------

FAKE_SECTIONS = {
    "jd_keywords": {"must_have": ["Python", "AWS"], "nice_to_have": ["Redis"]},
    "tailor_raw": {
        "name": "Riya Sharma", "summary": "Backend intern.",
        "skills": [{"group": "Backend", "items": ["Python", "FastAPI"]}],
        "experience": [{"title": "Backend Intern", "company": "Acme Payments", "bullets": [
            {"text": "Built REST APIs with FastAPI serving 12,000 daily requests",
             "source": "Built REST APIs with FastAPI serving 12,000 daily requests"}]}],
        "projects": [], "education": [], "certifications": [], "achievements": [],
    },
}


def _fake_llm(prompt, system_instruction, *a, **k):
    if "Extract the skills" in system_instruction:
        return FAKE_SECTIONS["jd_keywords"]
    if "rewrite a candidate's resume" in system_instruction:
        return FAKE_SECTIONS["tailor_raw"]
    if "resume reviewer" in system_instruction:
        return {"fit_score": 70, "summary": "ok", "pros": [], "cons": [], "top_actions": ["x"]}
    if "interview coach" in system_instruction:
        return {"questions": [{"question": "Tell me about yourself", "category": "Behavioral / HR", "source": None}]}
    if "learning resources" in system_instruction:
        return {"gaps": []}
    if "job-search outreach" in system_instruction:
        body = ("Hi {first_name},\nI built REST APIs with FastAPI serving 12,000 daily requests at Acme Payments "
                "and would love to talk about the Backend Engineer role.\nBest,\nRiya Sharma")
        return {"emails": [{"style": "direct", "subject": "Backend Engineer application", "body": body}],
                "linkedin": [{"style": "direct", "text": "Hi {first_name}, I build FastAPI services and applied for the Backend Engineer role. Would love to connect!"}]}
    return {"overview": "Fin Corp builds payments software.", "products": [], "recent_developments": [], "talking_points": []}


@pytest.fixture
def mocked_world():
    with patch("app.services.students.review.generate_json", side_effect=_fake_llm), \
         patch("app.services.students.tailor.generate_json", side_effect=_fake_llm), \
         patch("app.services.students.research.generate_json", side_effect=_fake_llm), \
         patch("app.services.students.research.tavily_search_full", return_value=[]), \
         patch("app.services.students.research.apollo_org_enrich", return_value={}), \
         patch("app.services.students.research.fetch_public_page", return_value={"text": "Fin Corp payments"}),          patch("app.services.students.outreach.generate_json", side_effect=_fake_llm),          patch("app.services.students.contacts.tavily_search_full", return_value=[]),          patch("app.services.students.contacts.apollo_org_enrich", return_value={}),          patch("app.services.students.contacts.domain_accepts_mail", return_value=True):
        yield


def _create(**over):
    data = {"role_title": "Backend Engineer", "jd_text": JD, "company_name": "Fin Corp",
            "company_url": "https://fincorp.example", **over}
    return client.post("/api/v1/students/reports", data=data,
                       files={"resume": ("resume.pdf", _pdf_bytes(RESUME), "application/pdf")})


def _stream(report_id):
    events, current = [], {}
    with client.stream("GET", f"/api/v1/students/reports/{report_id}/stream") as r:
        assert r.status_code == 200
        assert r.headers["x-accel-buffering"] == "no"
        for line in r.iter_lines():
            if line.startswith("event:"):
                current = {"event": line.split(":", 1)[1].strip()}
            elif line.startswith("data:"):
                current["data"] = json.loads(line.split(":", 1)[1])
                events.append(current)
                if current["event"] == "done":
                    break
    return events


def test_full_report_flow(mocked_world):
    r = _create()
    assert r.status_code == 201, r.text
    rid = r.json()["id"]

    events = _stream(rid)
    names = [e["data"]["name"] for e in events if e["event"] == "section"]
    assert set(names) == {"keywords", "resume_review", "tailored_resume", "interview_questions", "resources",
                          "company_intel", "hr_contacts", "outreach"}
    assert events[-1]["event"] == "done"

    report = client.get(f"/api/v1/students/reports/{rid}").json()
    assert report["status"] == "complete"
    tailored = report["sections"]["tailored_resume"]
    assert tailored["version"] == 1 and tailored["versions"] == [1]
    assert tailored["coverage_after"]["matched"] == ["Python"]

    # Replaying a finished report streams the saved sections without recomputing.
    with patch("app.services.students.review.generate_json", side_effect=AssertionError("recomputed")):
        assert len([e for e in _stream(rid) if e["event"] == "section"]) == 8

    # A second version is added, the first is kept.
    v2 = client.post(f"/api/v1/students/reports/{rid}/resume-versions")
    assert v2.status_code == 200, v2.text
    assert v2.json()["version"] == 2 and v2.json()["versions"] == [1, 2]

    pdf = client.get(f"/api/v1/students/reports/{rid}/resume/1.pdf")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "Acme Payments" in fitz.open(stream=pdf.content, filetype="pdf")[0].get_text()
    docx = client.get(f"/api/v1/students/reports/{rid}/resume/2.docx")
    assert docx.status_code == 200
    text = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "12,000 daily requests" in text
    assert client.get(f"/api/v1/students/reports/{rid}/resume/9.pdf").status_code == 404


def test_report_rejects_bad_inputs():
    assert _create(jd_text="too short").status_code == 400
    r = client.post("/api/v1/students/reports", data={"role_title": "X", "jd_text": JD},
                    files={"resume": ("resume.pdf", _pdf_bytes("tiny"), "application/pdf")})
    assert r.status_code == 422  # no readable text (e.g. a scanned image)
    r = client.post("/api/v1/students/reports", data={"role_title": "X", "jd_text": JD},
                    files={"resume": ("resume.docx", b"x", "application/octet-stream")})
    assert r.status_code == 400


def test_unknown_and_expired_reports():
    assert client.get("/api/v1/students/reports/not-a-real-id").status_code == 404
    assert client.get(f"/api/v1/students/reports/{'0' * 32}").status_code == 404
    db = SessionLocal()
    try:
        rid = "e" * 32
        db.merge(models.StudentReport(id=rid, role_title="X", jd_text=JD, resume_text=RESUME, sections={},
                                      expires_at=store.utcnow() - timedelta(minutes=1)))
        db.commit()
    finally:
        db.close()
    assert client.get(f"/api/v1/students/reports/{'e' * 32}").status_code == 410
    store.purge_expired()
    assert client.get(f"/api/v1/students/reports/{'e' * 32}").status_code == 404


def test_headline_and_summary_cannot_claim_missing_job_skills():
    raw = {
        "headline": "Backend Engineer · Python, FastAPI, Kubernetes, AWS",
        "summary": "Backend intern who built FastAPI services. Experienced with Kubernetes and AWS deployments.",
        "experience": [{"title": "Backend Intern", "company": "Acme Payments", "bullets": [
            {"text": "Built REST APIs with FastAPI serving 12,000 daily requests",
             "source": "Built REST APIs with FastAPI serving 12,000 daily requests"}]}],
    }
    content, _ = validate(raw, RESUME, ["Python", "FastAPI", "Kubernetes", "AWS"])
    assert content["headline"] == "Backend Engineer · Python, FastAPI"
    assert content["summary"] == "Backend intern who built FastAPI services."


def test_concurrent_section_saves_do_not_drop_each_other():
    """Regression: sections finish at the same time; each save must keep the others."""
    from concurrent.futures import ThreadPoolExecutor
    from app.services.students import pipeline
    rid = "c" * 32
    db = SessionLocal()
    try:
        db.merge(models.StudentReport(id=rid, role_title="X", jd_text=JD, resume_text=RESUME, sections={},
                                      expires_at=store.utcnow() + timedelta(days=1)))
        db.commit()
    finally:
        db.close()
    names = [f"s{i}" for i in range(12)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(lambda n: pipeline.save_section(rid, n, {"ok": n}), names))
    db = SessionLocal()
    try:
        assert set(db.get(models.StudentReport, rid).sections) == set(names)
    finally:
        db.close()


def test_tailor_retries_once_when_education_is_dropped():
    from app.services.students.tailor import tailor_resume
    base = {"experience": [{"title": "Backend Intern", "company": "Acme Payments", "bullets": [
        {"text": "Built REST APIs with FastAPI serving 12,000 daily requests",
         "source": "Built REST APIs with FastAPI serving 12,000 daily requests"}]}]}
    with_edu = {**base, "education": [{"degree": "B.Tech Computer Science", "school": "RV College of Engineering"}]}
    with patch("app.services.students.tailor.generate_json", side_effect=[base, with_edu]) as llm:
        out = tailor_resume(INP, {"must_have": ["Python"], "nice_to_have": []})
    assert llm.call_count == 2
    assert out["content"]["education"][0]["school"] == "RV College of Engineering"


def test_multi_word_skill_backed_by_grouped_resume_line():
    resume = RESUME + "\nCloud: AWS (EC2, S3, IAM, Lambda)\n"
    raw = {"skills": [{"group": "Cloud", "items": ["AWS IAM", "AWS Lambda", "Azure Functions"]}],
           "experience": [{"title": "Backend Intern", "company": "Acme Payments", "bullets": [
               {"text": "Built REST APIs with FastAPI serving 12,000 daily requests",
                "source": "Built REST APIs with FastAPI serving 12,000 daily requests"}]}]}
    content, integrity = validate(raw, resume)
    assert content["skills"][0]["items"] == ["AWS IAM", "AWS Lambda"]
    assert integrity["skills_removed"] == ["Azure Functions"]
