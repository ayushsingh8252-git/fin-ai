"""P2 of docs/recruitment-roadmap-2026-12.md: learning from decisions,
recruiter memory, hiring policy in prompts, copilot, AI email drafts with
human approval, open-slot finding, temporal facts, hybrid memory retrieval,
per-agent memory permissions and specialist agent roles."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app import models
from app.models import CandidateActivity

from tests.test_recruitment_phases import (  # noqa: F401 — fixtures
    SessionFactory, client, db, make_candidate_and_app, make_job, make_user,
)


def _llm(monkeypatch, module, payload, captured=None):
    def fake(prompt, system=None, **kw):
        if captured is not None:
            captured.append(prompt)
        if isinstance(payload, Exception):
            raise payload
        return payload(prompt) if callable(payload) else payload
    monkeypatch.setattr(module, "generate_json", fake)


def _decision(db, job, app, user, to, scores, reason_code=None):
    db.add(CandidateActivity(
        id=str(uuid.uuid4()), candidate_id=app.candidate_id, application_id=app.id, job_id=job.id,
        event_type="candidate.rejected" if to == "REJECTED" else "candidate.shortlisted", actor_type="hr",
        actor_user_id=user.id, summary="decision",
        payload={"from": "APPLIED", "to": to, "reason_code": reason_code, "scores_at_decision": scores},
    ))
    db.commit()


# ── #29 learning from decisions ──────────────────────────────────────────

def test_auc_is_mann_whitney():
    from app.services.hiring_feedback import auc

    assert auc([90, 80], [10, 20]) == 1.0
    assert auc([50], [50]) == 0.5
    assert auc([], [1]) is None


def test_calibration_needs_enough_decisions(client, db):
    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="SHORTLISTED")
    _decision(db, job, app, user, "SHORTLISTED", {"match_score": 90})
    body = c.get(f"/api/v1/recruitment/jobs/{job.id}/calibration").json()
    assert body["decisions"] == 1
    assert body["signals"]["resume_match"]["status"] == "insufficient_data"
    assert body["suggestion"] is None  # never a number from one decision


def test_calibration_measures_signals_and_suggests_without_applying(client, db):
    c, user = client
    job = make_job(db, user)
    # resume match predicts decisions well; interview score does not
    for i in range(5):
        _, a = make_candidate_and_app(db, job, stage="SHORTLISTED")
        _decision(db, job, a, user, "SHORTLISTED", {"match_score": 80 + i, "interview_score": 50 + i * 10})
    for i in range(5):
        _, a = make_candidate_and_app(db, job, stage="REJECTED")
        _decision(db, job, a, user, "REJECTED", {"match_score": 40 + i, "interview_score": 50 + i * 10},
                  reason_code="skills_gap")
    _, high = make_candidate_and_app(db, job, stage="REJECTED")
    _decision(db, job, high, user, "REJECTED", {"match_score": 95}, reason_code="culture_values")

    body = c.get(f"/api/v1/recruitment/jobs/{job.id}/calibration").json()
    rm, iv = body["signals"]["resume_match"], body["signals"]["interview"]
    assert rm["status"] == "computed" and rm["auc"] > 0.8
    assert iv["status"] == "computed" and iv["auc"] == 0.5
    sugg = body["suggestion"]["weights"]
    assert sugg["resume_match"] > sugg["interview"] and sugg["interview"] == 0.0
    assert sugg["assessment"] == body["current_weights"]["assessment"]  # no data -> share kept
    assert body["reject_reasons"]["skills_gap"] == 5
    assert any(o["kind"] == "rejected_despite_high_score" and o["application_id"] == high.id for o in body["overrides"])
    db.refresh(job)
    assert job.ranking_weights is None  # suggestion only


# ── #23 recruiter memory ─────────────────────────────────────────────────

def test_recruiter_preferences_are_private_and_feed_the_brief(client, db):
    from app.services import recruiter_memory

    c, user = client
    job = make_job(db, user)
    r = c.post("/api/v1/recruitment/me/preferences", json={"text": "Prefer shipped production ML", "job_id": job.id})
    assert r.status_code == 201
    pref_id = r.json()["id"]
    assert c.post("/api/v1/recruitment/me/preferences", json={"text": "   "}).status_code == 422
    assert [p["text"] for p in c.get("/api/v1/recruitment/me/preferences").json()["preferences"]] == ["Prefer shipped production ML"]
    assert "Prefer shipped production ML" in recruiter_memory.brief(db, user.id, job.id)

    other = make_user(db)
    assert recruiter_memory.list_preferences(db, other.id) == []
    assert recruiter_memory.delete_preference(db, other.id, pref_id) is False  # not yours
    assert c.delete(f"/api/v1/recruitment/me/preferences/{pref_id}").status_code == 200


def test_recruiter_profile_comes_from_own_decisions(client, db):
    c, user = client
    job = make_job(db, user)
    _, a = make_candidate_and_app(db, job, stage="REJECTED")
    _decision(db, job, a, user, "REJECTED", {"match_score": 40}, reason_code="skills_gap")
    prof = c.get("/api/v1/recruitment/me/profile").json()
    assert prof["decisions"] == 1 and prof["rejected"] == 1
    assert prof["top_reject_reasons"] == [["skills_gap", 1]]


# ── #24 company policy in hiring prompts ─────────────────────────────────

def test_hiring_policies_are_cited_from_uploaded_rules(db):
    from app.services import hiring_policy

    assert hiring_policy.hiring_policies(db) == []
    assert "none uploaded" in hiring_policy.prompt_block([])
    doc = models.Document(id=str(uuid.uuid4()), name="handbook.pdf")
    db.add(doc)
    db.add(models.Rule(id=str(uuid.uuid4()), canonical_rule="All candidates must complete a background check before an offer.",
                       type="RULE", confidence=0.9, document_id=doc.id, page=4))
    db.add(models.Rule(id=str(uuid.uuid4()), canonical_rule="Expense claims within 30 days.", type="RULE",
                       confidence=0.9, document_id=doc.id, page=9))
    db.commit()
    pol = hiring_policy.hiring_policies(db)
    assert len(pol) == 1 and pol[0]["id"] == "P1"
    assert pol[0]["document"] == "handbook.pdf" and pol[0]["page"] == 4
    assert "P1: All candidates must complete" in hiring_policy.prompt_block(pol)


def test_jd_generator_prompt_includes_policy(monkeypatch):
    from app.services import hiring_policy, jd_generator

    pol = [{"id": "P1", "rule_id": "r", "text": "Job ads must list a salary band.", "type": "RULE", "document": "h", "page": 1}]
    monkeypatch.setattr(hiring_policy, "hiring_policies", lambda *a, **k: pol)
    prompts = []
    _llm(monkeypatch, jd_generator, {"jd_text": "Overview", "must_have_skills": []}, prompts)
    out = jd_generator.generate_job_description("Backend Engineer")
    assert "P1: Job ads must list a salary band." in prompts[0]
    assert out["policy_refs"] == pol


# ── #13 copilot ──────────────────────────────────────────────────────────

def test_copilot_job_scope_drops_invented_citations(client, db, monkeypatch):
    from app.services import recruitment_copilot

    c, user = client
    job = make_job(db, user)
    make_candidate_and_app(db, job, stage="APPLIED", match_score=88)
    prompts = []
    _llm(monkeypatch, recruitment_copilot,
         {"answer": "Alice leads [C3].", "citations": ["C3", "C99"], "follow_ups": ["Who to interview?"]}, prompts)
    body = c.post("/api/v1/recruitment/copilot", json={"question": "Who is strongest?", "job_id": job.id}).json()
    assert body["scope"] == "job" and body["generated_by"] == "ai"
    assert body["citations"] == ["C3"] and body["grounded"] is True
    assert any("Alice Walker" in i["text"] for i in body["context"])
    assert "Who is strongest?" in prompts[0]


def test_copilot_fails_honestly_and_keeps_context(client, db, monkeypatch):
    from app.services import recruitment_copilot

    c, user = client
    make_job(db, user)
    _llm(monkeypatch, recruitment_copilot, RuntimeError("down"))
    body = c.post("/api/v1/recruitment/copilot", json={"question": "How is hiring going?"}).json()
    assert body["scope"] == "pipeline" and body["answer"] is None and body["generated_by"] == "none"
    assert body["context"] and "error" in body


def test_copilot_candidate_scope_uses_memory_search(client, db, monkeypatch):
    from app.memory import hybrid_retrieval
    from app.services import recruitment_copilot

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="APPLIED")
    monkeypatch.setattr(hybrid_retrieval, "search_candidate_memory",
                        lambda subject, q, top_k=6: {"results": [{"text": "Built a Kafka pipeline", "source": "screening"}]})
    _llm(monkeypatch, recruitment_copilot, {"answer": "Yes [C1].", "citations": ["C1"]})
    body = c.post("/api/v1/recruitment/copilot", json={"question": "Kafka?", "application_id": app.id}).json()
    assert body["scope"] == "candidate"
    assert any(i["text"] == "Built a Kafka pipeline" for i in body["context"])


# ── #15 AI email drafts, sent by a person ────────────────────────────────

def test_email_draft_is_held_until_a_person_sends_it(client, db, monkeypatch):
    from app.services import email_drafts, email_service

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="REJECTED")
    prompts, sent = [], []
    _llm(monkeypatch, email_drafts, {"subject": "Your application", "body": "Hi Alice, thank you..."}, prompts)
    monkeypatch.setattr(email_service, "_send_email", lambda to, s, b: (sent.append((to, s)) or (True, None)))

    r = c.post(f"/api/v1/recruitment/applications/{app.id}/email-drafts", json={"kind": "rejection"})
    assert r.status_code == 201 and r.json()["status"] == "draft"
    assert sent == []  # drafting never sends
    assert "Do NOT give or hint at a specific reason" in prompts[0]
    draft_id = r.json()["id"]

    assert c.put(f"/api/v1/recruitment/email-drafts/{draft_id}", json={"subject": "Update on your application"}).status_code == 200
    r = c.post(f"/api/v1/recruitment/email-drafts/{draft_id}/send")
    assert r.status_code == 200 and r.json()["status"] == "sent" and r.json()["approved_by"] == user.id
    assert sent == [("alice@example.com", "Update on your application")]
    assert c.post(f"/api/v1/recruitment/email-drafts/{draft_id}/send").status_code == 409  # only once
    act = db.query(CandidateActivity).filter(CandidateActivity.event_type == "candidate.email_sent").one()
    assert act.actor_type == "hr" and act.payload["ai_drafted"] is True


def test_email_draft_records_smtp_failure_and_llm_outage(client, db, monkeypatch):
    from app.services import email_drafts, email_service

    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="SHORTLISTED")
    _llm(monkeypatch, email_drafts, {"subject": "Next steps", "body": "Hi"})
    monkeypatch.setattr(email_service, "_send_email", lambda *a: (False, "SMTP is not configured"))
    d = c.post(f"/api/v1/recruitment/applications/{app.id}/email-drafts", json={"kind": "next_round"}).json()
    r = c.post(f"/api/v1/recruitment/email-drafts/{d['id']}/send").json()
    assert r["status"] == "failed" and "SMTP" in r["error"]

    _llm(monkeypatch, email_drafts, RuntimeError("down"))
    assert c.post(f"/api/v1/recruitment/applications/{app.id}/email-drafts", json={"kind": "follow_up"}).status_code == 503
    assert c.post(f"/api/v1/recruitment/applications/{app.id}/email-drafts", json={"kind": "spam"}).status_code == 422


def test_interviewer_cannot_draft_or_send(client, db, monkeypatch):
    c, user = client
    job = make_job(db, user)
    _, app = make_candidate_and_app(db, job, stage="SHORTLISTED")
    user_row = db.get(models.User, user.id)
    user_row.role = models.INTERVIEWER
    db.commit()
    assert c.post(f"/api/v1/recruitment/applications/{app.id}/email-drafts", json={"kind": "next_round"}).status_code in (403, 404)


# ── #16 open slots ───────────────────────────────────────────────────────

def _utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_free_slots_respect_busy_hours_and_weekends():
    from app.services.slot_finder import free_slots

    # Fri 2026-12-11 09:00 .. Mon 2026-12-14 12:00 UTC
    busy = [(_utc(2026, 12, 11, 9, 0), _utc(2026, 12, 11, 10, 30)), (_utc(2026, 12, 11, 10, 0), _utc(2026, 12, 11, 11, 0))]
    slots = free_slots(busy, _utc(2026, 12, 11, 9, 0), _utc(2026, 12, 14, 12, 0), duration_minutes=60, max_slots=50)
    starts = [s["start"] for s in slots]
    assert starts[0] == "2026-12-11T11:00:00+00:00"  # merged busy block ends 11:00
    assert not any(s.startswith("2026-12-12") or s.startswith("2026-12-13") for s in starts)  # weekend
    assert all(int(s[11:13]) <= 17 for s in starts)
    assert any(s.startswith("2026-12-14T09:00") for s in starts)


def test_free_slots_use_local_working_hours():
    from app.services.slot_finder import free_slots

    # IST (+5:30): 09:00 local is 03:30 UTC
    slots = free_slots([], _utc(2026, 12, 14, 0, 0), _utc(2026, 12, 14, 23, 0), 30, tz_offset_minutes=330, max_slots=1)
    assert slots[0]["start"] == "2026-12-14T03:30:00+00:00"


def test_find_open_slots_reports_not_connected_and_unreadable(monkeypatch):
    from app.agent_tools import registry
    from app.agent_tools.registry import MCPToolError
    from app.services import slot_finder

    monkeypatch.setattr(registry, "ensure_bootstrapped", lambda: None)

    def no_google(*a, **k):
        raise MCPToolError("Google is not connected", code="not_configured")
    monkeypatch.setattr(registry, "call_tool", no_google)
    out = slot_finder.find_open_slots(["a@x.com"])
    assert out["status"] == "not_connected" and out["slots"] == []

    monkeypatch.setattr(registry, "call_tool", lambda *a, **k: {"calendars": {
        "a@x.com": {"busy": [], "errors": None}, "b@x.com": {"busy": [], "errors": [{"reason": "notFound"}]}}})
    out = slot_finder.find_open_slots(["a@x.com", "b@x.com"], now=_utc(2026, 12, 14, 6, 0))
    assert out["status"] == "partial" and out["unchecked"] == ["b@x.com"] and out["slots"]


# ── #35/#36 temporal facts ───────────────────────────────────────────────

def test_consolidation_supersedes_older_facts_per_attribute_and_wording():
    from app.memory.semantic_memory import plan_consolidation

    facts = [
        {"id": "f1", "fact_text": "Expects 20 LPA", "attribute": "salary_expectation", "observed_at": "2026-10-01T00:00:00+00:00"},
        {"id": "f2", "fact_text": "Expects 25 LPA", "attribute": "salary_expectation", "observed_at": "2026-12-01T00:00:00+00:00"},
        {"id": "f3", "fact_text": "Knows Python!", "observed_at": "2026-09-01T00:00:00+00:00"},
        {"id": "f4", "fact_text": "knows python", "observed_at": "2026-11-01T00:00:00+00:00"},
        {"id": "f5", "fact_text": "Lives in Pune", "observed_at": "2026-11-01T00:00:00+00:00"},
    ]
    updates = {u["id"]: u for u in plan_consolidation(facts)}
    assert set(updates) == {"f1", "f3"}
    assert updates["f1"]["superseded_by"] == "f2" and updates["f1"]["valid_to"] == "2026-12-01T00:00:00+00:00"
    assert updates["f3"]["superseded_by"] == "f4"


def test_as_of_returns_what_was_known_then():
    from app.memory.semantic_memory import is_current

    old = {"observed_at": "2026-10-01", "superseded_by": "f2", "valid_to": "2026-12-01"}
    new = {"observed_at": "2026-12-01"}
    assert not is_current(old) and is_current(new)
    assert is_current(old, as_of="2026-11-01") and not is_current(new, as_of="2026-11-01")
    assert is_current({"fact_text": "legacy, no timestamps"})


# ── #37 hybrid retrieval ─────────────────────────────────────────────────

def test_bm25_and_rrf():
    from app.memory.hybrid_retrieval import bm25_rank, rrf_merge

    ranked = bm25_rank("kafka streaming", ["I like cooking", "Built Kafka streaming jobs", "Kafka once"])
    assert ranked[0][0] == 1 and {i for i, _ in ranked} == {1, 2}
    merged = rrf_merge({"semantic": ["a", "b"], "keyword": ["b", "c"]})
    assert merged[0][0] == "b" and merged[0][2] == {"semantic": 2, "keyword": 1}


def test_hybrid_search_merges_semantic_and_keyword(monkeypatch):
    from app.memory import episodic_memory, hybrid_retrieval, identity, semantic_memory

    monkeypatch.setattr(identity, "subject_aliases", lambda s, db=None: ["cand:1", "a@x.com"])
    monkeypatch.setattr(semantic_memory, "retrieve_facts", lambda q, entity_ids=None, top_k=5: [
        {"fact_text": "Worked on payment systems", "agent_type": "screening"}])
    monkeypatch.setattr(episodic_memory, "get_episodes_for_subject", lambda *a, **k: [
        {"session_id": "s1", "agent_type": "telephonic", "ended_at": "2026-12-01", "answer_summary": "Used Stripe webhooks daily",
         "transcript": [{"role": "candidate", "text": "I maintained the Stripe integration"}]}])
    out = hybrid_retrieval.search_candidate_memory("cand:1", "stripe payments")
    texts = [r["text"] for r in out["results"]]
    assert "Worked on payment systems" in texts and "I maintained the Stripe integration" in texts
    assert out["sources"] == {"semantic": "ok", "keyword": "ok"}
    assert all(r["found_by"] for r in out["results"])


def test_hybrid_search_survives_pinecone_outage(monkeypatch):
    from app.memory import episodic_memory, hybrid_retrieval, identity, semantic_memory

    monkeypatch.setattr(identity, "subject_aliases", lambda s, db=None: ["cand:1"])

    def down(*a, **k):
        raise ConnectionError("pinecone")
    monkeypatch.setattr(semantic_memory, "retrieve_facts", down)
    monkeypatch.setattr(episodic_memory, "get_episodes_for_subject", lambda *a, **k: [
        {"session_id": "s1", "agent_type": "screening", "answer_summary": "Kafka expert"}])
    out = hybrid_retrieval.search_candidate_memory("cand:1", "kafka")
    assert out["results"][0]["text"] == "Kafka expert" and out["sources"]["semantic"].startswith("unavailable")


# ── #38 per-agent memory permissions ─────────────────────────────────────

CTX = {
    "subject_id": "cand:1", "global": {"role": None},
    "episodic": [{"agent_type": "screening", "answer_summary": "a", "transcript": [{"t": 1}]},
                 {"agent_type": "fraud", "answer_summary": "b"}],
    "semantic": [{"agent_type": "screening", "fact_text": "x"}, {"agent_type": "fraud", "fact_text": "y"}],
    "graph": {"nodes": []},
}


def test_memory_permissions_per_agent():
    from app.memory.permissions import filter_context

    tel = filter_context("telephonic", CTX)
    assert [e["agent_type"] for e in tel["episodic"]] == ["screening"]
    assert "transcript" not in tel["episodic"][0]
    assert [f["fact_text"] for f in tel["semantic"]] == ["x"]

    fraud = filter_context("fraud", CTX)
    assert fraud["episodic"] is None and fraud["semantic"] is None and fraud["graph"] == {"nodes": []}

    hr = filter_context("recruiter_copilot", CTX)
    assert len(hr["episodic"]) == 2 and "transcript" in hr["episodic"][0]

    for agent in ("student", "some_new_agent", None):
        nothing = filter_context(agent, CTX)
        assert all(nothing[t] is None for t in ("global", "episodic", "semantic", "graph"))
    assert CTX["episodic"][0]["transcript"]  # input untouched


def test_prior_sessions_brief_respects_agent_policy(monkeypatch):
    from app.memory import episodic_memory, orchestrator

    monkeypatch.setattr(episodic_memory, "get_episodes_for_subject", lambda *a, **k: [
        {"session_id": "1", "agent_type": "fraud", "answer_summary": "forged payslip", "role_title": "X"},
        {"session_id": "2", "agent_type": "telephonic", "answer_summary": "said 5 years Python", "role_title": "X"}])
    brief = orchestrator.prior_sessions_brief("a@x.com", agent_type="screening")
    assert "5 years Python" in brief and "forged" not in brief


# ── #1 specialist agent roles ────────────────────────────────────────────

def test_router_picks_specialist_or_generalist():
    from app.agent_tools.agent_roles import GENERALIST, route

    assert route("Find a free slot on the calendar next week")[0] == "scheduler"
    assert route("Analyze this resume against the job and score the fit")[0] == "screener"
    assert route("Send a WhatsApp reminder to the candidate")[0] == "outreach"
    assert route("hello")[0] == GENERALIST


def test_role_tools_are_subsets_of_hr_tools():
    from app.agent_tools import agent_roles
    from app.api.agent import HR_TOOLS

    for name, r in agent_roles.ROLES.items():
        assert r["tools"] <= HR_TOOLS, name
    assert agent_roles.tools_for(agent_roles.GENERALIST, HR_TOOLS) == HR_TOOLS


def test_agent_plan_is_scoped_to_the_routed_role(client, monkeypatch):
    from app.agent_tools import agent_roles, planner
    from app.api.agent import HR_TOOLS

    seen = {}

    def fake_plan(prompt, tools=None, **k):
        seen["tools"], seen["prompt"] = tools, prompt
        return {"steps": []}
    monkeypatch.setattr(planner, "build_plan", fake_plan)
    c, _ = client
    r = c.post("/api/v1/agent/plan", json={"prompt": "Check calendar availability for tomorrow"})
    assert r.status_code == 200 and r.json()["role"] == "scheduler"
    assert seen["tools"] == agent_roles.ROLES["scheduler"]["tools"]
    assert seen["prompt"].startswith("[scheduler role]")

    r = c.post("/api/v1/agent/plan", json={"prompt": "Check calendar", "role": "generalist"})
    assert r.json()["role"] == "generalist" and seen["tools"] == HR_TOOLS
    assert c.post("/api/v1/agent/plan", json={"prompt": "x", "role": "admin"}).status_code == 422
    assert {x["role"] for x in c.get("/api/v1/agent/roles").json()["roles"]} >= {"generalist", "scheduler"}
