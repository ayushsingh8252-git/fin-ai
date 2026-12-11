"""Explainable candidate ranking (roadmap #12).

Each candidate's composite score is a weighted mean of the job-related
signals that really exist for them:

  resume_match  the JD match score from resume screening
  interview     the latest AI interview / phone-screen score
  assessment    the best evaluated assessment score

Weights are set per job (Role.ranking_weights) and renormalised over the
signals a candidate actually has, so a missing interview neither counts as
zero nor is silently invented. `coverage` says how many signals were used;
candidates are ordered by composite, then coverage.

Fraud is not blended into the score (a forged resume is not "a bit worse"):
a likely-fraudulent verdict moves the candidate below everyone else and is
stated in the explanation. Nothing about the person beyond job-related
results is used.
"""
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import Application, Role
from . import candidate_evidence

DEFAULT_WEIGHTS = {"resume_match": 0.4, "interview": 0.35, "assessment": 0.25}
SIGNALS = tuple(DEFAULT_WEIGHTS)
LABELS = {"resume_match": "Resume match", "interview": "Interview", "assessment": "Assessment"}


def normalize_weights(weights: Optional[Dict[str, Any]]) -> Dict[str, float]:
    w = {k: float(v) for k, v in (weights or {}).items() if k in SIGNALS and v is not None and float(v) >= 0}
    if not w or sum(w.values()) == 0:
        return dict(DEFAULT_WEIGHTS)
    full = {k: w.get(k, 0.0) for k in SIGNALS}
    total = sum(full.values())
    return {k: round(v / total, 4) for k, v in full.items()}


def signals_for(ev: Dict[str, Any]) -> Dict[str, Optional[float]]:
    interview_scores = [i["score"] for i in ev["interviews"] if i.get("score") is not None]
    assessment_scores = [a["score"] for a in ev["assessments"] if a.get("score") is not None]
    return {
        "resume_match": ev["resume_match"]["score"],
        "interview": interview_scores[-1] if interview_scores else None,
        "assessment": max(assessment_scores) if assessment_scores else None,
    }


def score_application(ev: Dict[str, Any], weights: Dict[str, float]) -> Dict[str, Any]:
    signals = signals_for(ev)
    used = {k: v for k, v in signals.items() if v is not None and weights.get(k, 0) > 0}
    weight_sum = sum(weights[k] for k in used)
    composite = round(sum(weights[k] * v for k, v in used.items()) / weight_sum, 1) if used else None

    reasons: List[str] = []
    for k in SIGNALS:
        v = signals[k]
        if v is None:
            reasons.append(f"{LABELS[k]}: not done yet (not counted).")
        else:
            share = round(100 * weights[k] / weight_sum) if k in used else 0
            reasons.append(f"{LABELS[k]}: {round(v)}/100, {share}% of this score.")
    rm = ev["resume_match"]
    if rm["matched_skills"]:
        reasons.append("Matched skills: " + ", ".join(rm["matched_skills"][:6]) + ".")
    if rm["missing_skills"]:
        reasons.append("Missing skills: " + ", ".join(rm["missing_skills"][:6]) + ".")

    fraud = ev.get("fraud") or {}
    flagged = fraud.get("verdict") == "likely_fraudulent"
    if flagged:
        reasons.insert(0, f"Ranked last: the fraud scan judged the documents likely fraudulent (risk {fraud.get('risk_score')}).")
    elif fraud.get("verdict") == "needs_review":
        reasons.append(f"Fraud scan asks for a manual review (risk {fraud.get('risk_score')}); not used in the score.")

    return {
        "application_id": ev["application_id"],
        "candidate_id": ev["candidate"]["id"],
        "candidate_name": ev["candidate"]["name"],
        "stage": ev["stage"],
        "composite_score": composite,
        "coverage": f"{len(used)}/{len(SIGNALS)}",
        "signals": signals,
        "fraud_flagged": flagged,
        "fraud_verdict": fraud.get("verdict"),
        "explanation": reasons,
    }


def rank_job(db: Session, job: Role, include_rejected: bool = False) -> Dict[str, Any]:
    weights = normalize_weights(getattr(job, "ranking_weights", None))
    q = db.query(Application).filter(Application.job_id == job.id)
    if not include_rejected:
        q = q.filter(Application.stage.notin_(("REJECTED", "WITHDRAWN", "PROCESSING")))
    rows = [score_application(candidate_evidence.collect(db, a), weights) for a in q.all()]
    rows.sort(key=lambda r: (
        r["fraud_flagged"],
        r["composite_score"] is None,
        -(r["composite_score"] or 0),
        -int(r["coverage"].split("/")[0]),
    ))
    for i, r in enumerate(rows, start=1):
        r["rank"] = i if r["composite_score"] is not None else None
    return {"job_id": job.id, "weights": weights, "ranked": rows,
            "unscored": sum(1 for r in rows if r["composite_score"] is None)}
