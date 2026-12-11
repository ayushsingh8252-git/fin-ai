"""Candidate emails written by the AI, sent only by a person (roadmap #15).

draft()   the LLM writes subject + body from job-related facts only (name,
          job title, stage, the recruiter's instructions). Stored as status
          "draft". Nothing is sent.
send()    a signed-in recruiter approves (optionally after editing) and the
          email goes out through the real SMTP path (email_service). The
          result is recorded honestly: "sent", or "failed" with the reason.

Rejection drafts never state the internal reject reason: those codes are for
the audit trail, not for the candidate. When the LLM is unavailable draft()
raises instead of producing a template that looks AI-written.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from ..models import Application, Candidate, EmailDraft, Role, User
from . import email_service, recruiter_memory
from .llm_service import generate_json_resilient as generate_json

KINDS = {
    "next_round": "Invite the candidate to the next step of the process.",
    "rejection": "Tell the candidate, kindly and briefly, that the company will not move forward. Do NOT give or hint at a specific reason.",
    "follow_up": "Follow up with the candidate (e.g. a reminder or a request for information).",
    "offer_note": "A warm note that an offer is being prepared. Do NOT state salary or terms; the formal offer follows separately.",
    "custom": "Write the email the recruiter's instructions describe.",
}

DRAFT_SYSTEM_INSTRUCTION = """You write short, professional emails from a recruiter to a job candidate.
Use ONLY the facts given. Never invent dates, salaries, names of people, links or company details that were not given; if a detail is needed but missing, write a placeholder in square brackets like [interview date].
Never mention age, gender, ethnicity, religion, disability, family status, health or anything not job-related.
Return ONLY a JSON object: {"subject": "<subject line>", "body": "<plain-text email body, signed as 'The Hiring Team'>"}
Keep the body under 180 words."""

MAX_SUBJECT = 200
MAX_BODY = 8000


class DraftError(Exception):
    pass


def draft(db: Session, app: Application, kind: str, user: User, instructions: Optional[str] = None) -> EmailDraft:
    if kind not in KINDS:
        raise DraftError(f"Unknown email type {kind!r}.")
    cand = db.get(Candidate, app.candidate_id)
    job = db.get(Role, app.job_id)
    if cand is None or job is None:
        raise DraftError("Candidate or job not found.")
    facts = [
        f"Purpose: {KINDS[kind]}",
        f"Candidate first name: {(cand.name or '').split()[0] if cand.name else '[candidate name]'}",
        f"Job title: {job.title}",
        f"Current stage: {app.stage}",
    ]
    if instructions and instructions.strip():
        facts.append(f"Recruiter's instructions: {instructions.strip()[:1000]}")
    prefs = recruiter_memory.brief(db, user.id, job.id)
    if prefs:
        facts.append("Tone/style context from the recruiter's saved preferences (apply only where relevant to an email):\n" + prefs)
    try:
        out = generate_json("\n".join(facts), DRAFT_SYSTEM_INSTRUCTION)
    except Exception as e:
        raise DraftError(f"The AI service could not write the email right now ({type(e).__name__}).") from e
    subject = str((out or {}).get("subject") or "").strip() if isinstance(out, dict) else ""
    body = str((out or {}).get("body") or "").strip() if isinstance(out, dict) else ""
    if not subject or not body:
        raise DraftError("The AI service returned an empty email. Try again.")
    row = EmailDraft(id=str(uuid.uuid4()), application_id=app.id, candidate_id=app.candidate_id, job_id=app.job_id,
                     kind=kind, to_email=cand.email, subject=subject[:MAX_SUBJECT], body=body[:MAX_BODY],
                     status="draft", created_by=user.id)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def edit(db: Session, row: EmailDraft, subject: Optional[str], body: Optional[str]) -> EmailDraft:
    if row.status != "draft":
        raise DraftError(f"This email is already {row.status} and can no longer be edited.")
    if subject is not None:
        if not subject.strip():
            raise DraftError("Subject cannot be empty.")
        row.subject = subject.strip()[:MAX_SUBJECT]
    if body is not None:
        if not body.strip():
            raise DraftError("Body cannot be empty.")
        row.body = body.strip()[:MAX_BODY]
    db.commit()
    db.refresh(row)
    return row


def send(db: Session, row: EmailDraft, user: User) -> EmailDraft:
    """The human approval step. Only a draft can be sent, and only once."""
    from . import recruitment_service as rs

    if row.status not in ("draft", "failed"):
        raise DraftError(f"This email is already {row.status}.")
    if not row.to_email:
        raise DraftError("This candidate has no email address on file.")
    ok, error = email_service._send_email(row.to_email, row.subject, row.body)
    row.approved_by = user.id
    row.status = "sent" if ok else "failed"
    row.error = None if ok else error
    if ok:
        row.sent_at = datetime.now(timezone.utc)
    rs.record_activity(
        db, candidate_id=row.candidate_id, application_id=row.application_id, job_id=row.job_id,
        event_type="candidate.email_sent" if ok else "candidate.email_failed",
        summary=f"{user.name or user.email} {'sent' if ok else 'tried to send'} an email: {row.subject}",
        actor_type=rs.ACTOR_HR, actor_user_id=user.id,
        payload={"draft_id": row.id, "kind": row.kind, "ai_drafted": True, "error": error},
    )
    db.commit()
    db.refresh(row)
    return row


def discard(db: Session, row: EmailDraft) -> EmailDraft:
    if row.status == "sent":
        raise DraftError("A sent email cannot be discarded.")
    row.status = "discarded"
    db.commit()
    db.refresh(row)
    return row


def serialize(row: EmailDraft) -> Dict[str, Any]:
    return {"id": row.id, "application_id": row.application_id, "kind": row.kind, "to_email": row.to_email,
            "subject": row.subject, "body": row.body, "status": row.status, "error": row.error,
            "created_by": row.created_by, "approved_by": row.approved_by,
            "sent_at": row.sent_at.isoformat() if row.sent_at else None,
            "created_at": row.created_at.isoformat() if row.created_at else None}
