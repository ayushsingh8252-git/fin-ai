"""Students Phase 3 — HR contacts (rule-based confidence, guessed-vs-published
emails) and outreach messages (integrity + copy-paste readiness)."""
from unittest.mock import patch

import pytest

from app.services.students import contacts as ct
from app.services.students import outreach as ot
from app.services.students.review import ReportInput

RESUME = """Riya Sharma | riya@example.com | +91 98765 43210
Skills: Python, FastAPI, PostgreSQL, Docker
Backend Intern, Acme Payments — Built REST APIs with FastAPI serving 12,000 daily requests.
B.Tech Computer Science, RV College of Engineering, CGPA 8.4""" + " filler text for length." * 20
JD = "Backend Engineer at Fin Corp. Must have Python, FastAPI, AWS, Kubernetes." * 3
INP = ReportInput(role_title="Backend Engineer", jd_text=JD, resume_text=RESUME,
                  company_name="Fin Corp", company_url="https://fincorp.example")


def hit(title, content="", url="https://www.linkedin.com/in/x"):
    return {"title": title, "content": content, "url": url}


# --- contact confidence (rule-based) -----------------------------------------

def test_confidence_rules():
    high = ct.score_contact(hit("Priya Mehta - Talent Acquisition Lead - Fin Corp | LinkedIn"), "Fin Corp")
    assert high["confidence"] == "high" and high["kind"] == "hr" and high["name"] == "Priya Mehta"

    medium = ct.score_contact(hit("Arjun Rao - Senior Recruiter | LinkedIn", "Hiring at Fin Corp, Bengaluru"), "Fin Corp")
    assert medium["confidence"] == "medium"

    low = ct.score_contact(hit("Neha Gupta | LinkedIn", "Recruiter. Previously worked with Fin Corp clients."), "Fin Corp")
    assert low["confidence"] == "low"

    hm = ct.score_contact(hit("Karan Shah - Engineering Manager - Fin Corp | LinkedIn"), "Fin Corp")
    assert hm["kind"] == "hiring_manager" and hm["confidence"] == "high"


def test_contacts_that_never_mention_the_company_or_an_hr_role_are_dropped():
    assert ct.score_contact(hit("Priya Mehta - Recruiter - Other Co | LinkedIn"), "Fin Corp") is None
    # "hr" inside "through"/"Shree" must not count as an HR role.
    assert ct.score_contact(hit("Shree Iyer - Software Engineer - Fin Corp | LinkedIn", "Went through payments work"), "Fin Corp") is None


# --- emails ------------------------------------------------------------------

def test_guessed_email_uses_learned_pattern_and_is_labelled_guessed():
    g = ct.guess_emails("Priya Mehta, PHR", "fincorp.example", "first.last")
    assert g["best_guess"] == "priya.mehta@fincorp.example"
    assert g["status"] == "guessed" and "pattern" in g["basis"]
    g2 = ct.guess_emails("Priya Mehta", "fincorp.example", None)
    assert g2["best_guess"] == "priya.mehta@fincorp.example"
    assert "not confirmed" in g2["basis"]
    assert ct.guess_emails("", "fincorp.example", None) is None


def test_published_emails_show_generic_addresses_but_never_personal_ones():
    hits = [{"title": "Careers", "url": "https://fincorp.example/careers",
             "content": "Write to careers@fincorp.example or rahul.verma@fincorp.example. Also hr@fincorp.example. Vendor: x@other.com"}]
    with patch.object(ct, "tavily_search_full", return_value=hits):
        published, pattern = ct._published_emails("fincorp.example")
    emails = [p["email"] for p in published]
    assert emails == ["careers@fincorp.example", "hr@fincorp.example"]
    assert all("rahul" not in e for e in emails)  # personal address only teaches the pattern
    assert pattern == "first.last"
    assert published[0]["source_url"] == "https://fincorp.example/careers"


def test_hr_contacts_section_end_to_end():
    people = [hit("Priya Mehta - Talent Acquisition - Fin Corp | LinkedIn", url="https://www.linkedin.com/in/priya"),
              hit("Random Person | LinkedIn", "nothing relevant", url="https://www.linkedin.com/in/random")]
    with patch.object(ct, "_search_people", return_value=people), \
         patch.object(ct, "_published_emails", return_value=([], None)), \
         patch.object(ct, "apollo_org_enrich", return_value={"phone": "+91 80 1234 5678"}), \
         patch.object(ct, "domain_accepts_mail", return_value=True), \
         patch.object(ct.store, "cache_get", return_value=None), patch.object(ct.store, "cache_set"):
        out = ct.hr_contacts(INP)
    assert out["available"] and out["company_phone"] == "+91 80 1234 5678"
    assert [c["name"] for c in out["contacts"]] == ["Priya Mehta"]
    assert out["contacts"][0]["email"]["status"] == "guessed"


def test_no_email_guess_when_domain_has_no_mail_server():
    people = [hit("Priya Mehta - Recruiter - Fin Corp | LinkedIn")]
    with patch.object(ct, "_search_people", return_value=people), \
         patch.object(ct, "_published_emails", return_value=([], None)), \
         patch.object(ct, "apollo_org_enrich", return_value={}), \
         patch.object(ct, "domain_accepts_mail", return_value=False), \
         patch.object(ct.store, "cache_get", return_value=None), patch.object(ct.store, "cache_set"):
        out = ct.hr_contacts(INP)
    assert out["contacts"][0]["email"] is None and out["domain_accepts_mail"] is False


def test_contacts_need_a_company():
    assert ct.hr_contacts(ReportInput(role_title="X", jd_text=JD, resume_text=RESUME))["available"] is False


# --- outreach ------------------------------------------------------------------

GOOD_BODY = ("Hi {first_name},\nI'm Riya, a backend developer applying for the Backend Engineer role. At Acme Payments I built "
             "REST APIs with FastAPI serving 12,000 daily requests. I'd value a short chat about the team.\nBest,\nRiya Sharma")


def test_outreach_integrity_and_readiness():
    llm = {
        "emails": [
            {"style": "direct", "subject": "Backend Engineer — Riya Sharma", "body": GOOD_BODY},
            {"style": "value", "subject": "Fin Corp payments",
             "body": GOOD_BODY + "\nI also scaled systems to 5 million users and run Kubernetes clusters daily."},
            {"style": "advice", "subject": "Quick question", "body": "Hi [Name], " + GOOD_BODY},  # stray placeholder
            {"style": "direct", "subject": "dup", "body": GOOD_BODY},  # duplicate style ignored
        ],
        "linkedin": [
            {"style": "direct", "text": "Hi {first_name}, I build FastAPI services (12,000 daily requests at Acme Payments) and applied for Backend Engineer. Would love to connect!"},
            {"style": "value", "text": "x" * 400},  # too long
        ],
    }
    with patch.object(ot, "generate_json", return_value=llm):
        out = ot.outreach(INP, {"must_have": ["Python", "Kubernetes", "AWS"], "nice_to_have": []}, None)

    styles = [e["style"] for e in out["emails"]]
    assert styles == ["direct", "value"]  # advice dropped for its [Name] placeholder
    value = out["emails"][1]["body"]
    assert "5 million" not in value and "Kubernetes" not in value  # invented number / missing skill removed
    assert "12,000 daily requests" in value
    assert [n["style"] for n in out["linkedin"]] == ["direct"]
    assert out["linkedin"][0]["chars"] <= ot.LINKEDIN_MAX


def test_outreach_raises_when_nothing_usable():
    with patch.object(ot, "generate_json", return_value={"emails": [], "linkedin": []}):
        with pytest.raises(ValueError):
            ot.outreach(INP, {"must_have": [], "nice_to_have": []}, None)


def test_emails_always_get_greeting_and_signed_sign_off():
    assert ot.candidate_name(RESUME) == ""  # first line has a | and email, not just a name
    assert ot.candidate_name("Riya Sharma\nriya@example.com") == "Riya Sharma"
    framed = ot.frame_email("At Acme I built REST APIs. Could we chat?\nBest,\nRiya Sharma", "Riya Sharma")
    assert framed == "Hi {first_name},\n\nAt Acme I built REST APIs. Could we chat?\n\nBest regards,\nRiya Sharma"
    framed2 = ot.frame_email("Hi {first_name}, I'm Riya and I build APIs. Could we chat?", "Riya Sharma")
    assert framed2.startswith("Hi {first_name},\n\nI'm Riya") and framed2.endswith("Riya Sharma")


def test_quantity_words_need_support_like_digits():
    from app.services.students import text_match as tm
    compact = tm.compact(RESUME)
    assert not tm.numbers_supported("Serves thousands of requests daily", compact)
    assert tm.numbers_supported("Serves 12,000 daily requests", compact)


def test_tailor_retries_after_malformed_response():
    from app.services.students.tailor import tailor_resume
    good = {"experience": [{"title": "Backend Intern", "company": "Acme Payments", "bullets": [
        {"text": "Built REST APIs with FastAPI serving 12,000 daily requests",
         "source": "Built REST APIs with FastAPI serving 12,000 daily requests."}]}],
        "education": [{"degree": "B.Tech Computer Science", "school": "RV College of Engineering"}]}
    with patch("app.services.students.tailor.generate_json", side_effect=[["not", "a", "dict"], good]) as llm:
        out = tailor_resume(INP, {"must_have": ["Python"], "nice_to_have": []})
    assert llm.call_count == 2 and out["content"]["experience"]
