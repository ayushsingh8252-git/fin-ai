"""Everything recorded about one application, gathered once.

Ranking (#12), skill verification (#17), the cross-interview consistency
check (#25) and the decision summary (#19) all read from collect(), so they
agree on the facts. Only stored results are used: a stage that has not
happened is simply absent, never filled in.
"""
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from .. import models
from ..models import Application, Candidate


def _interview_results(db: Session, app: Application) -> List[Dict[str, Any]]:
    session_ids = {app.screening_session_id} if app.screening_session_id else set()
    call_ids = set()
    for iv in db.query(models.Interview).filter(models.Interview.application_id == app.id):
        if iv.screening_session_id:
            session_ids.add(iv.screening_session_id)
        if iv.call_record_id:
            call_ids.add(iv.call_record_id)
    rows: List[models.ScreeningResult] = []
    if session_ids:
        rows += db.query(models.ScreeningResult).filter(models.ScreeningResult.session_id.in_(list(session_ids))).all()
    if call_ids:
        rows += db.query(models.ScreeningResult).filter(models.ScreeningResult.call_id.in_(list(call_ids))).all()

    out, seen = [], set()
    for r in sorted(rows, key=lambda r: r.created_at or 0):
        if r.id in seen:
            continue
        seen.add(r.id)
        d = r.details or {}
        transcript = d.get("transcript")
        if transcript is None and r.call_id:
            call = db.get(models.CallRecord, r.call_id)
            transcript = call.transcript if call else None
        out.append({
            "id": r.id,
            "source": r.source or ("telephonic" if r.call_id else "interview"),
            "score": r.jd_match_score,
            "verdict": r.verdict,
            "summary": r.summary,
            "strengths": r.strengths or [],
            "gaps": r.gaps or [],
            "matched_skills": d.get("matched_skills") or [],
            "missing_skills": d.get("missing_skills") or [],
            "competencies": d.get("competencies") or [],
            "transcript": transcript or [],
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return out


def _assessments(db: Session, app: Application) -> List[Dict[str, Any]]:
    if not hasattr(models, "AssessmentSubmission"):
        return []
    rows = (db.query(models.AssessmentSubmission)
            .filter(models.AssessmentSubmission.application_id == app.id)
            .order_by(models.AssessmentSubmission.created_at.asc()).all())
    out = []
    for a in rows:
        ev = a.evaluation or {}
        out.append({
            "id": a.id, "status": a.status, "kind": a.kind, "title": (a.assignment or {}).get("title"),
            "score": a.score, "test_verified": bool(ev.get("test_verified")),
            "signals_used": ev.get("signals_used") or [],
            "demonstrated_skills": ev.get("demonstrated_skills") or [],
            "summary": (ev.get("review") or {}).get("summary"),
            "issues": (ev.get("review") or {}).get("issues") or [],
        })
    return out


def _fraud(db: Session, app: Application) -> Optional[Dict[str, Any]]:
    if not app.fraud_scan_id:
        return None
    scan = db.get(models.FraudScan, app.fraud_scan_id)
    if not scan:
        return None
    r = scan.result or {}
    return {"status": scan.status, "verdict": r.get("verdict"), "risk_score": r.get("risk_score"),
            "key_concerns": r.get("key_concerns") or []}


def collect(db: Session, app: Application) -> Dict[str, Any]:
    cand = db.get(Candidate, app.candidate_id)
    job = db.get(models.Role, app.job_id)
    prov = app.score_provenance or {}
    match_real = (prov.get("match_score") or {}).get("status") not in (None, "not_computed")
    return {
        "application_id": app.id,
        "stage": app.stage,
        "candidate": {
            "id": cand.id if cand else None, "name": cand.name if cand else None,
            "skills": (cand.skills or []) if cand else [],
            "experience_years": cand.experience_years if cand else None,
            "experience_text": cand.experience_text if cand else None,
            "work_history": (cand.work_history or []) if cand else [],
            "summary": cand.summary if cand else None,
        },
        "job": {
            "id": job.id if job else None, "title": job.title if job else None,
            "must_have_skills": (job.must_have_skills or []) if job else [],
            "preferred_skills": (job.preferred_skills or []) if job else [],
            "min_experience_years": job.min_experience_years if job else None,
            "ranking_weights": getattr(job, "ranking_weights", None) if job else None,
        },
        "resume_match": {
            "score": app.match_score if match_real else None,
            "ats_score": app.ats_score if match_real else None,
            "matched_skills": app.matched_skills or [],
            "missing_skills": app.missing_skills or [],
            "recommendation": app.recommendation if match_real else None,
        },
        "interviews": _interview_results(db, app),
        "assessments": _assessments(db, app),
        "fraud": _fraud(db, app),
    }
