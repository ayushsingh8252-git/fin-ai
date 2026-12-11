"""Recruiter memory (roadmap #23).

Two kinds of memory about how a recruiter works:

  * stated preferences: notes the recruiter saves ("prefer shipped
    production ML", "this role cannot sponsor visas"), optionally per job;
  * observed habits: derived from their own past decisions (how many they
    advanced vs. rejected, their most used reject reasons, the average scores
    of people they advanced). Computed from CandidateActivity on read; nothing
    is guessed or stored about the recruiter beyond their own actions.

`brief()` turns both into a few lines of context for the copilot and AI
email drafts. It is never an input to a candidate's score.
"""
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models import RecruiterPreference
from . import hiring_feedback

MAX_PREFERENCES_PER_USER = 50
MAX_TEXT = 500


class PreferenceError(ValueError):
    pass


def add_preference(db: Session, user_id: str, text: str, job_id: Optional[str] = None) -> RecruiterPreference:
    text = (text or "").strip()
    if not text:
        raise PreferenceError("Preference text cannot be empty.")
    if len(text) > MAX_TEXT:
        raise PreferenceError(f"Keep a preference under {MAX_TEXT} characters.")
    if db.query(RecruiterPreference).filter(RecruiterPreference.user_id == user_id).count() >= MAX_PREFERENCES_PER_USER:
        raise PreferenceError(f"You can save up to {MAX_PREFERENCES_PER_USER} preferences. Delete one first.")
    row = RecruiterPreference(id=str(uuid.uuid4()), user_id=user_id, job_id=job_id, text=text)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def list_preferences(db: Session, user_id: str, job_id: Optional[str] = None) -> List[RecruiterPreference]:
    """General preferences plus, when job_id is given, that job's ones."""
    q = db.query(RecruiterPreference).filter(RecruiterPreference.user_id == user_id)
    if job_id:
        q = q.filter(or_(RecruiterPreference.job_id.is_(None), RecruiterPreference.job_id == job_id))
    return q.order_by(RecruiterPreference.created_at.desc()).all()


def delete_preference(db: Session, user_id: str, pref_id: str) -> bool:
    row = db.get(RecruiterPreference, pref_id)
    if row is None or row.user_id != user_id:  # only your own
        return False
    db.delete(row)
    db.commit()
    return True


def serialize(p: RecruiterPreference) -> Dict[str, Any]:
    return {"id": p.id, "text": p.text, "job_id": p.job_id,
            "created_at": p.created_at.isoformat() if p.created_at else None}


def observed_profile(db: Session, user_id: str) -> Dict[str, Any]:
    records = hiring_feedback.decision_records(db, actor_user_id=user_id)
    advanced = [r for r in records if r["advanced"]]
    rejected = [r for r in records if not r["advanced"]]

    def avg(rows, key):
        vals = [float(r["scores"][key]) for r in rows if isinstance(r["scores"].get(key), (int, float))]
        return round(sum(vals) / len(vals), 1) if vals else None

    return {
        "decisions": len(records),
        "advanced": len(advanced),
        "rejected": len(rejected),
        "top_reject_reasons": list(hiring_feedback.reason_breakdown(records).items())[:3],
        "avg_match_score_advanced": avg(advanced, "match_score"),
        "avg_match_score_rejected": avg(rejected, "match_score"),
        "avg_interview_score_advanced": avg(advanced, "interview_score"),
    }


def brief(db: Session, user_id: str, job_id: Optional[str] = None) -> str:
    """Plain-text context; empty string when there is nothing to say."""
    lines: List[str] = []
    prefs = list_preferences(db, user_id, job_id)[:10]
    if prefs:
        lines.append("Recruiter's stated preferences:")
        lines += [f"- {p.text}" + (" (this job)" if p.job_id else "") for p in prefs]
    prof = observed_profile(db, user_id)
    if prof["decisions"]:
        habit = f"Recruiter's past decisions: {prof['advanced']} advanced, {prof['rejected']} rejected"
        if prof["avg_match_score_advanced"] is not None:
            habit += f"; people they advanced averaged resume match {prof['avg_match_score_advanced']}"
        if prof["top_reject_reasons"]:
            habit += "; most common reject reasons: " + ", ".join(f"{c} ({n})" for c, n in prof["top_reject_reasons"])
        lines.append(habit + ".")
    return "\n".join(lines)
