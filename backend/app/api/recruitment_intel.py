"""P2 "intelligence layer" endpoints for recruitment (docs/recruitment-roadmap-2026-12.md).

  GET    /recruitment/jobs/{id}/calibration          #29 what past HR decisions say about the scores
  GET    /recruitment/me/preferences                 #23 recruiter memory (own only)
  POST   /recruitment/me/preferences
  DELETE /recruitment/me/preferences/{id}
  GET    /recruitment/me/profile                     #23 habits derived from own decisions
  POST   /recruitment/copilot                        #13 cited Q&A over the pipeline
  POST   /recruitment/applications/{id}/email-drafts #15 AI drafts, held for approval
  GET    /recruitment/applications/{id}/email-drafts
  PUT    /recruitment/email-drafts/{id}
  POST   /recruitment/email-drafts/{id}/send         #15 the human approval step
  POST   /recruitment/email-drafts/{id}/discard
  GET    /recruitment/interview-slots                #16 free/busy-checked open slots
  GET    /recruitment/applications/{id}/memory-search #37 hybrid search over candidate memory

Every route uses the same RBAC + job scoping as api/recruitment.py.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import EmailDraft, User
from ..rate_limit import limiter
from ..services import email_drafts, hiring_feedback, recruiter_memory
from ..services import recruitment_service as rs
from .deps import get_current_user

router = APIRouter(prefix="/recruitment", tags=["recruitment-intelligence"])


# ── #29 learning from decisions ──────────────────────────────────────────

@router.get("/jobs/{job_id}/calibration")
def job_calibration(job_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = rs.get_job_for_user(db, user, job_id, rs.ACTION_VIEW)
    return hiring_feedback.calibration(db, job_id=job.id, current_weights=job.ranking_weights)


# ── #23 recruiter memory ─────────────────────────────────────────────────

class PreferenceIn(BaseModel):
    text: str = Field(..., max_length=recruiter_memory.MAX_TEXT)
    job_id: Optional[str] = None


@router.get("/me/preferences")
def my_preferences(job_id: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rs.require_permission(user, rs.ACTION_ANALYZE)
    return {"preferences": [recruiter_memory.serialize(p) for p in recruiter_memory.list_preferences(db, user.id, job_id)]}


@router.post("/me/preferences", status_code=201)
def add_my_preference(body: PreferenceIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rs.require_permission(user, rs.ACTION_ANALYZE)
    if body.job_id:
        rs.get_job_for_user(db, user, body.job_id, rs.ACTION_VIEW)
    try:
        return recruiter_memory.serialize(recruiter_memory.add_preference(db, user.id, body.text, body.job_id))
    except recruiter_memory.PreferenceError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.delete("/me/preferences/{pref_id}")
def delete_my_preference(pref_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not recruiter_memory.delete_preference(db, user.id, pref_id):
        raise HTTPException(status_code=404, detail="Preference not found.")
    return {"deleted": pref_id}


@router.get("/me/profile")
def my_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rs.require_permission(user, rs.ACTION_ANALYZE)
    return recruiter_memory.observed_profile(db, user.id)


# ── #13 copilot ──────────────────────────────────────────────────────────

class CopilotIn(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    job_id: Optional[str] = None
    application_id: Optional[str] = None


@router.post("/copilot")
@limiter.limit("20/minute")
def copilot(request: Request, body: CopilotIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from ..services import recruitment_copilot

    if not body.question.strip():
        raise HTTPException(status_code=422, detail="Ask a question.")
    app = job = None
    if body.application_id:
        # candidate scope reads interview evidence and memory: same bar as the analysis tabs
        app = rs.get_application_for_user(db, user, body.application_id, rs.ACTION_ANALYZE)
    elif body.job_id:
        job = rs.get_job_for_user(db, user, body.job_id, rs.ACTION_VIEW)
    else:
        rs.require_permission(user, rs.ACTION_VIEW)
    return recruitment_copilot.answer(db, user, body.question, job=job, app=app)


# ── #15 AI-drafted emails, sent by a person ──────────────────────────────

class DraftIn(BaseModel):
    kind: str = Field(..., max_length=40)
    instructions: Optional[str] = Field(default=None, max_length=1000)


class DraftEditIn(BaseModel):
    subject: Optional[str] = Field(default=None, max_length=email_drafts.MAX_SUBJECT)
    body: Optional[str] = Field(default=None, max_length=email_drafts.MAX_BODY)


def _get_draft(db: Session, user: User, draft_id: str, action: str) -> EmailDraft:
    row = db.get(EmailDraft, draft_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Email draft not found.")
    rs.get_application_for_user(db, user, row.application_id, action)  # scoping
    return row


@router.post("/applications/{application_id}/email-drafts", status_code=201)
@limiter.limit("20/minute")
def create_email_draft(request: Request, application_id: str, body: DraftIn, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    app = rs.get_application_for_user(db, user, application_id, rs.ACTION_DECIDE)
    if body.kind not in email_drafts.KINDS:
        raise HTTPException(status_code=422, detail=f"kind must be one of: {', '.join(email_drafts.KINDS)}.")
    try:
        return email_drafts.serialize(email_drafts.draft(db, app, body.kind, user, body.instructions))
    except email_drafts.DraftError as e:
        raise HTTPException(status_code=503, detail=str(e))


@router.get("/applications/{application_id}/email-drafts")
def list_email_drafts(application_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    app = rs.get_application_for_user(db, user, application_id, rs.ACTION_DECIDE)
    rows = (db.query(EmailDraft).filter(EmailDraft.application_id == app.id)
            .order_by(EmailDraft.created_at.desc()).limit(50).all())
    return {"drafts": [email_drafts.serialize(r) for r in rows], "kinds": list(email_drafts.KINDS)}


@router.put("/email-drafts/{draft_id}")
def edit_email_draft(draft_id: str, body: DraftEditIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _get_draft(db, user, draft_id, rs.ACTION_DECIDE)
    try:
        return email_drafts.serialize(email_drafts.edit(db, row, body.subject, body.body))
    except email_drafts.DraftError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/email-drafts/{draft_id}/send")
@limiter.limit("20/minute")
def send_email_draft(request: Request, draft_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _get_draft(db, user, draft_id, rs.ACTION_DECIDE)
    try:
        return email_drafts.serialize(email_drafts.send(db, row, user))
    except email_drafts.DraftError as e:
        raise HTTPException(status_code=409, detail=str(e))


@router.post("/email-drafts/{draft_id}/discard")
def discard_email_draft(draft_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _get_draft(db, user, draft_id, rs.ACTION_DECIDE)
    try:
        return email_drafts.serialize(email_drafts.discard(db, row))
    except email_drafts.DraftError as e:
        raise HTTPException(status_code=409, detail=str(e))


# ── #16 open interview slots ─────────────────────────────────────────────

@router.get("/interview-slots")
def interview_slots(
    emails: str = Query("", max_length=1000, description="Comma-separated attendee calendar emails"),
    days: int = Query(5, ge=1, le=21),
    duration: int = Query(45, ge=15, le=240),
    tz_offset: int = Query(0, ge=-720, le=840, description="Attendees' UTC offset in minutes, e.g. 330 for IST"),
    user: User = Depends(get_current_user),
):
    from ..services import slot_finder

    rs.require_permission(user, rs.ACTION_DECIDE)
    attendees = [e.strip() for e in emails.split(",") if e.strip()][:10]
    return slot_finder.find_open_slots(attendees, days=days, duration_minutes=duration, tz_offset_minutes=tz_offset)


# ── #37 hybrid memory search ─────────────────────────────────────────────

@router.get("/applications/{application_id}/memory-search")
def memory_search(application_id: str, q: str = Query(..., min_length=2, max_length=300),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    from ..memory import hybrid_retrieval, identity

    app = rs.get_application_for_user(db, user, application_id, rs.ACTION_ANALYZE)
    return hybrid_retrieval.search_candidate_memory(f"{identity.CANDIDATE_PREFIX}{app.candidate_id}", q)
