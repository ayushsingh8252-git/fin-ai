"""Recruiter copilot across the pipeline (roadmap #13).

A question-answering assistant over the recruiter's own data, scoped by
where they are:

  candidate  that application's evidence (resume match, interviews,
             assessments, skill check, consistency, fraud) + hybrid search over
             the candidate's memory (memory/hybrid_retrieval.py)
  job        the job's explainable ranking, its funnel and what recruiters'
             past decisions say about the scores (hiring_feedback)
  pipeline   open jobs and the overall funnel

Every context item is numbered (C1, C2...). The model must cite them; ids it
did not receive are dropped, and an answer citing nothing is flagged
`grounded: false`. The recruiter's saved preferences (#23) and the company's
hiring policy (#24) are added as context. It reads; it never moves a
candidate or sends anything.
"""
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import Application, Role, User
from . import hiring_feedback, hiring_policy, recruiter_memory
from . import recruitment_service as rs
from .llm_service import generate_json_resilient as generate_json

COPILOT_SYSTEM_INSTRUCTION = """You are a recruiting copilot answering a recruiter's question from numbered context items.
Use ONLY the context. Cite the ids you rely on, like [C2]. If the context does not contain the answer, say what is missing instead of guessing.
You recommend; the recruiter decides. Never suggest using age, gender, ethnicity, religion, disability, family status or anything not job-related.
Return ONLY a JSON object: {"answer": "<concise answer, under 180 words, with [C#] citations inline>", "citations": ["C1"], "follow_ups": ["<a useful next question>"]}"""

MAX_ITEMS = 40


class _Ctx:
    def __init__(self) -> None:
        self.items: List[Dict[str, str]] = []

    def add(self, source: str, text: str) -> None:
        if text and len(self.items) < MAX_ITEMS:
            self.items.append({"id": f"C{len(self.items) + 1}", "source": source, "text": text[:700]})


def _candidate_context(ctx: _Ctx, db: Session, app: Application, question: str) -> None:
    from . import candidate_evidence, cross_interview, decision_summary, ranking, skill_verification
    from ..memory import hybrid_retrieval, identity

    ev = candidate_evidence.collect(db, app)
    skills = skill_verification.verify(ev)
    consistency = cross_interview.check(ev)
    ranked = ranking.score_application(ev, ranking.normalize_weights(ev["job"].get("ranking_weights")))
    ctx.add("candidate", f"{ev['candidate'].get('name') or 'Candidate'} applied for {ev['job'].get('title')}; current stage {ev['stage']}.")
    for e in decision_summary.build_evidence(ev, skills, consistency, ranked):
        ctx.add(e["source"], e["text"])
    if app.candidate_id:
        found = hybrid_retrieval.search_candidate_memory(f"{identity.CANDIDATE_PREFIX}{app.candidate_id}", question, top_k=5)
        for r in found.get("results", []):
            ctx.add(f"memory: {r.get('source')}", r["text"])


def _job_context(ctx: _Ctx, db: Session, job: Role) -> None:
    from . import ranking
    from .recruitment_analytics import hiring_funnel

    ctx.add("job", f"Job: {job.title}. Must-have skills: {', '.join(job.must_have_skills or []) or 'none listed'}.")
    rk = ranking.rank_job(db, job)
    w = rk["weights"]
    ctx.add("ranking", f"Ranking weights: resume match {w['resume_match']:.0%}, interview {w['interview']:.0%}, assessment {w['assessment']:.0%}. "
                       f"{rk['unscored']} candidate(s) have no score yet.")
    for r in rk["ranked"][:12]:
        score = "no score" if r["composite_score"] is None else f"composite {r['composite_score']} ({r['coverage']} signals)"
        flag = "; FRAUD FLAG" if r["fraud_flagged"] else ""
        ctx.add("ranking", f"#{r['rank'] or '-'} {r['candidate_name'] or 'Unnamed'} [{r['stage']}]: {score}{flag}. "
                           + " ".join(r["explanation"][:3]))
    _funnel_items(ctx, hiring_funnel(db, days=180, job_id=job.id))
    cal = hiring_feedback.calibration(db, job_id=job.id, current_weights=job.ranking_weights)
    for sig, e in cal["signals"].items():
        if e.get("status") == "computed":
            ctx.add("past decisions", f"{sig}: separated advanced from rejected candidates with AUC {e['auc']} over "
                                      f"{e['decisions']} decisions (advanced avg {e['avg_advanced']}, rejected avg {e['avg_rejected']}).")
    if cal["reject_reasons"]:
        ctx.add("past decisions", "Reject reasons so far: " + ", ".join(f"{k} ({v})" for k, v in cal["reject_reasons"].items()))


def _funnel_items(ctx: _Ctx, funnel: Dict[str, Any]) -> None:
    if not funnel.get("has_data"):
        ctx.add("funnel", "No applications in this period.")
        return
    parts = []
    for s in funnel.get("stages", []):
        conv = s.get("conversion_from_previous")
        parts.append(f"{s['stage']} {s['reached']}" + (f" ({conv:.0%})" if isinstance(conv, (int, float)) else ""))
    ctx.add("funnel", f"Funnel (last {funnel['period_days']} days, {funnel['total_applications']} applications): " + ", ".join(parts) + ".")
    b = funnel.get("bottleneck")
    if b:
        ctx.add("funnel", f"Slowest stage: {b.get('stage') if isinstance(b, dict) else b}.")


def _pipeline_context(ctx: _Ctx, db: Session, user: User) -> None:
    from sqlalchemy import func
    from .recruitment_analytics import hiring_funnel

    jobs = db.query(Role).filter(rs.visible_jobs_filter(user)).limit(25).all()
    counts = dict(db.query(Application.job_id, func.count(Application.id))
                  .filter(Application.job_id.in_([j.id for j in jobs]))
                  .group_by(Application.job_id).all()) if jobs else {}
    for j in jobs:
        ctx.add("jobs", f"Job {j.title}: {counts.get(j.id, 0)} application(s).")
    if rs.has_permission(user, rs.ACTION_VIEW_ANALYTICS):
        _funnel_items(ctx, hiring_funnel(db, days=90))


def answer(db: Session, user: User, question: str, job: Optional[Role] = None,
           app: Optional[Application] = None) -> Dict[str, Any]:
    question = (question or "").strip()
    ctx = _Ctx()
    scope = "candidate" if app else "job" if job else "pipeline"
    if app is not None:
        _candidate_context(ctx, db, app, question)
    elif job is not None:
        _job_context(ctx, db, job)
    else:
        _pipeline_context(ctx, db, user)

    job_for_prefs = job.id if job else (app.job_id if app else None)
    prefs = recruiter_memory.brief(db, user.id, job_for_prefs)
    title = job.title if job else (db.get(Role, app.job_id).title if app else "")
    policies = hiring_policy.hiring_policies(db, extra_terms=[title or ""], limit=4)
    base = {"scope": scope, "question": question, "context": ctx.items, "policy_refs": policies,
            "used_recruiter_preferences": bool(prefs)}

    prompt = "Context:\n" + "\n".join(f"{i['id']} [{i['source']}]: {i['text']}" for i in ctx.items)
    if prefs:
        prompt += "\n\n" + prefs
    prompt += "\n\n" + hiring_policy.prompt_block(policies) + f"\n\nRecruiter's question: {question}"
    try:
        r = generate_json(prompt, COPILOT_SYSTEM_INSTRUCTION)
        if not isinstance(r, dict) or not str(r.get("answer") or "").strip():
            raise ValueError("empty answer")
    except Exception as e:
        return {**base, "generated_by": "none", "answer": None, "grounded": False, "citations": [], "follow_ups": [],
                "error": f"The AI service could not answer right now ({type(e).__name__}). The context it would have used is listed."}
    valid = {i["id"] for i in ctx.items} | {p["id"] for p in policies}
    citations = [c for c in (r.get("citations") or []) if isinstance(c, str) and c in valid]
    return {**base, "generated_by": "ai", "answer": str(r["answer"]).strip()[:2000],
            "citations": citations, "grounded": bool(citations),
            "follow_ups": [str(f)[:200] for f in (r.get("follow_ups") or []) if f][:3]}
