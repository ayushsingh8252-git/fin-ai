"""Students Phase 1: safe public URL fetching, per-client rate-limit key,
mock-interview practice coaching, and the /students/job-context endpoint."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.database import Base, engine
from app.main import app
from app.rate_limit import client_ip
from app.services import web_service
from app.services.practice_coaching import _qa_pairs, generate_practice_coaching
from app.services.web_service import PageFetchError, assert_public_url, fetch_public_page

Base.metadata.create_all(bind=engine)
client = TestClient(app)

JD = (
    "Fin Corp is hiring a Backend Engineer (Python). Responsibilities: build FastAPI services, "
    "design PostgreSQL schemas, own CI/CD. Requirements: 2+ years Python, SQL, Docker, AWS. "
) * 3


# --- safe public fetching ----------------------------------------------------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1/",
    "http://localhost:8000/health",
    "http://169.254.169.254/latest/meta-data/",
    "http://10.0.0.5/",
    "http://192.168.1.10/",
    "http://[::1]/",
    "ftp://example.com/file",
    "file:///etc/passwd",
    "https://example.com:6379/",
])
def test_assert_public_url_rejects_internal_and_odd_urls(url):
    with pytest.raises(PageFetchError):
        assert_public_url(url)


def test_private_url_never_reaches_tavily():
    with patch.object(web_service, "tavily_extract") as extract:
        with pytest.raises(PageFetchError):
            fetch_public_page("http://169.254.169.254/latest/meta-data/")
    extract.assert_not_called()


def test_fetch_public_page_falls_back_to_tavily_extract():
    with patch.object(web_service, "assert_public_url"), \
         patch.object(web_service, "_fetch_public_direct", side_effect=ConnectionError("blocked")), \
         patch.object(web_service, "tavily_extract", return_value={"title": "Job", "text": JD}):
        page = fetch_public_page("jobs.example.com/123")
    assert page["method"] == "tavily_extract"
    assert page["url"] == "https://jobs.example.com/123"


def test_fetch_public_page_uses_extract_when_direct_is_an_empty_js_shell():
    with patch.object(web_service, "assert_public_url"), \
         patch.object(web_service, "_fetch_public_direct", return_value={"title": "App", "text": "Loading..."}), \
         patch.object(web_service, "tavily_extract", return_value={"title": "Job", "text": JD}):
        assert fetch_public_page("https://jobs.example.com/1")["method"] == "tavily_extract"


def test_fetch_public_page_gives_paste_hint_when_everything_fails():
    with patch.object(web_service, "assert_public_url"), \
         patch.object(web_service, "_fetch_public_direct", side_effect=ConnectionError()), \
         patch.object(web_service, "tavily_extract", return_value=None):
        with pytest.raises(PageFetchError, match="Paste the text"):
            fetch_public_page("https://jobs.example.com/1")


# --- rate-limit client key ---------------------------------------------------

def _request(peer: str, real_ip: str | None = None) -> Request:
    headers = [(b"x-real-ip", real_ip.encode())] if real_ip else []
    return Request({"type": "http", "client": (peer, 5555), "headers": headers, "method": "GET", "path": "/"})


def test_client_ip_trusts_x_real_ip_only_from_internal_proxy():
    assert client_ip(_request("172.18.0.5", "203.0.113.9")) == "203.0.113.9"
    # A direct internet client can't pick its own bucket by sending the header.
    assert client_ip(_request("8.8.8.8", "203.0.113.9")) == "8.8.8.8"
    assert client_ip(_request("172.18.0.5", "not-an-ip")) == "172.18.0.5"
    assert client_ip(_request("172.18.0.5")) == "172.18.0.5"


# --- practice coaching -------------------------------------------------------

HISTORY = [
    {"role": "interviewer", "text": "Hi, please introduce yourself."},
    {"role": "candidate", "text": "I'm Riya, I built a FastAPI service for invoices."},
    {"role": "interviewer", "text": "How did you scale it?"},
    {"role": "interviewer", "text": "Sorry — how did you scale that service?"},
    {"role": "candidate", "text": "We added Redis caching and it got faster."},
]


def test_qa_pairs_pair_each_answer_with_the_question_right_before_it():
    pairs = _qa_pairs(HISTORY)
    assert [p["question"] for p in pairs] == [
        "Hi, please introduce yourself.", "Sorry — how did you scale that service?",
    ]
    assert pairs[1]["answer"] == "We added Redis caching and it got faster."


def test_coaching_quotes_come_from_transcript_not_the_llm():
    llm_out = {
        "technical_accuracy_score": 140,  # clamped
        "answer_structure_score": "55",
        "confidence_from_wording": "Hedged on results.",
        "per_question": [
            {"index": 2, "star_score": 40, "what_worked": "Named Redis.", "what_was_missing": "A metric.",
             "stronger_answer": "I cut p95 latency by [your metric] by adding Redis.",
             "question": "INVENTED QUESTION", "answer": "INVENTED ANSWER"},
        ],
        "knowledge_gaps": [{"skill": "AWS", "evidence": "never came up"}, {"skill": ""}],
        "practice_next": ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6"],
    }
    with patch("app.services.practice_coaching.generate_json", return_value=llm_out):
        c = generate_practice_coaching(HISTORY, "Backend Engineer", JD, ["Python"])

    assert c["technical_accuracy_score"] == 100
    assert c["answer_structure_score"] == 55
    assert len(c["per_question"]) == 2
    assert c["per_question"][1]["question"] == "Sorry — how did you scale that service?"
    assert c["per_question"][1]["answer"] == "We added Redis caching and it got faster."
    assert c["per_question"][1]["star_score"] == 40
    assert c["per_question"][0]["star_score"] is None  # LLM skipped pair 1 — no made-up score
    assert c["knowledge_gaps"] == [{"skill": "AWS", "evidence": "never came up"}]
    assert len(c["practice_next"]) == 5


def test_coaching_returns_none_on_llm_failure_or_no_answers():
    with patch("app.services.practice_coaching.generate_json", side_effect=RuntimeError("down")):
        assert generate_practice_coaching(HISTORY) is None
    assert generate_practice_coaching([{"role": "interviewer", "text": "Hi"}]) is None


def test_evaluate_practice_mode_attaches_coaching():
    fake_eval = {"summary": "ok", "strengths": [], "areas_for_improvement": [], "overall_score": 70}
    fake_coaching = {"per_question": [{"question": "q", "answer": "a", "what_worked": "w",
                                       "what_was_missing": "m", "stronger_answer": "s"}]}
    with patch("app.api.interview.generate_evaluation", return_value=dict(fake_eval)), \
         patch("app.api.interview.generate_practice_coaching", return_value=fake_coaching) as coach:
        r = client.post("/api/v1/interview/evaluate", json={
            "history": HISTORY, "role_title": "Backend Engineer", "mode": "practice",
        })
    assert r.status_code == 200, r.text
    assert r.json()["coaching"]["per_question"][0]["stronger_answer"] == "s"
    coach.assert_called_once()


def test_evaluate_without_practice_mode_skips_coaching():
    with patch("app.api.interview.generate_evaluation", return_value={"summary": "ok"}), \
         patch("app.api.interview.generate_practice_coaching") as coach:
        r = client.post("/api/v1/interview/evaluate", json={"history": HISTORY})
    assert r.status_code == 200
    assert "coaching" not in r.json()
    coach.assert_not_called()


# --- /students/job-context ---------------------------------------------------

def test_job_context_with_pasted_jd_keeps_visitor_text():
    llm = {"role_title": "Backend Engineer", "company_name": "Fin Corp", "jd_clean": "short", "company_summary": ""}
    with patch("app.api.students.generate_json", return_value=llm):
        r = client.post("/api/v1/students/job-context", json={"jd_text": JD})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["role_title"] == "Backend Engineer"
    assert body["company_name"] == "Fin Corp"
    assert body["jd_source"] == "pasted"
    assert body["jd_text"] == JD.strip()


def test_job_context_requires_a_jd():
    r = client.post("/api/v1/students/job-context", json={"company_url": "https://example.com"})
    assert r.status_code == 400


def test_job_context_rejects_internal_jd_link():
    r = client.post("/api/v1/students/job-context", json={"jd_url": "http://169.254.169.254/latest"})
    assert r.status_code == 422
    assert "public website" in r.json()["detail"]


def test_job_context_bad_company_url_is_a_warning_not_an_error():
    llm = {"role_title": "Backend Engineer", "company_name": "", "jd_clean": "", "company_summary": ""}
    with patch("app.api.students.generate_json", return_value=llm):
        r = client.post("/api/v1/students/job-context", json={"jd_text": JD, "company_url": "http://10.0.0.1"})
    assert r.status_code == 200
    assert any("Company website" in w for w in r.json()["warnings"])


# --- Langfuse/LangChain tracing must never break the LLM call ----------------

def test_langchain_kwargs_fall_back_when_callback_handler_cannot_import():
    import sys
    from app.services import llmops

    llmops._CALLBACK_HANDLER_UNAVAILABLE = False
    try:
        # None in sys.modules makes `from langfuse.langchain import ...` raise ImportError,
        # the same failure langfuse>=4.18 raises without the full `langchain` package.
        with patch.object(llmops, "get_langfuse", return_value=object()), \
             patch.dict(sys.modules, {"langfuse.langchain": None}):
            assert llmops.langchain_invoke_kwargs("trace-123") == {}
            assert llmops.langchain_invoke_kwargs("trace-456") == {}  # cached, no re-import
    finally:
        llmops._CALLBACK_HANDLER_UNAVAILABLE = False
