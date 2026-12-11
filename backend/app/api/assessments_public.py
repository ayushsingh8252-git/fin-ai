"""Candidate-facing assessment link: /api/v1/assessments/public/{token}.

No sign-in, like the screening interview link: the unguessable token
(secrets.token_urlsafe(24)) is the credential. A candidate can read the
assignment and submit once. Nothing about scores or other candidates is
ever returned here.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import models
from ..database import get_db
from ..rate_limit import limiter
from ..services import assessments

router = APIRouter(prefix="/assessments/public", tags=["assessments-public"])


def _by_token(db: Session, token: str) -> "models.AssessmentSubmission":
    row = db.query(models.AssessmentSubmission).filter(models.AssessmentSubmission.token == token).first() if len(token) >= 20 else None
    if row is None:
        raise HTTPException(status_code=404, detail="This assessment link is not valid.")
    return row


@router.get("/{token}")
@limiter.limit("30/minute")
def get_public_assessment(request: Request, token: str, db: Session = Depends(get_db)):
    row = _by_token(db, token)
    job = db.get(models.Role, row.job_id)
    a = row.assignment or {}
    return {
        "role_title": job.title if job else None,
        "title": a.get("title"), "duration": a.get("duration"), "requirements": a.get("requirements") or [],
        "submission": a.get("submission"),
        "status": "submitted" if row.status in ("submitted", "evaluated") else "open",
    }


class PublicSubmitIn(BaseModel):
    kind: str = Field(..., pattern="^(github|code)$")
    content: str = Field(..., min_length=1, max_length=60000)
    language: Optional[str] = Field(None, max_length=20)


@router.post("/{token}/submit")
@limiter.limit("5/minute")
def submit_public_assessment(request: Request, token: str, body: PublicSubmitIn, db: Session = Depends(get_db)):
    row = _by_token(db, token)
    try:
        assessments.record_submission(db, row, body.kind, body.content, body.language)
    except assessments.AssessmentError as e:
        raise HTTPException(status_code=409 if "already" in str(e) else 422, detail=str(e))
    return {"status": "submitted", "message": "Thanks — your submission was received."}
